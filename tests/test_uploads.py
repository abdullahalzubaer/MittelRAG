"""Documents added in the browser, with an invented model and Qdrant in memory."""

import base64
import io
import re

import httpx
import pypdf
import pytest
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

from mittelrag import answer, connector, index, policy, service, uploads

client = TestClient(service.app)
LETTER = "Salary letter\n\nJana Vogt earns 4,100 euro a month."


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(connector.llm, "embed", lambda model, texts: [[1.0, 0.5] for _ in texts])
    db = index.open_index("test", index.Settings("english", "fake", 200, 10), QdrantClient(":memory:"))
    monkeypatch.setattr(service, "collection", lambda: db)
    monkeypatch.setattr(service, "FOLDER", tmp_path)
    monkeypatch.setattr(answer.search, "rerank", lambda question, hits, depth: hits)

    def tag(docs, model, pool, think_first):
        alarm = {"passage": 1, "label": "personal", "reason": "names a salary", "by": model}
        return [{"first": [{"labels": ["personal"], "reason": "names a salary", "by": model}], "alarms": [alarm],
                 "taken_back": [], "needs": ["personal"]} for _ in docs]
    monkeypatch.setattr(policy, "tag_documents", tag)
    return db, tmp_path


def send(name, text=LETTER, **more):
    content = base64.b64encode(text if isinstance(text, bytes) else text.encode()).decode()
    return client.post("/documents", json={"name": name, "content": content} | more)


def can_find(db, role, path=None):
    return bool(answer.find(db, "What does Jana Vogt earn?", role, path=path))


def test_hidden_until_a_person_confirms(app):
    db, folder = app
    doc = send("Salary Letter (Vögt).md").json()
    assert doc["name"] == "Salary Letter (Vögt).md"  # on the page: the name that the person gave
    assert doc["path"].startswith("uploads/salary_letter_vogt_") and doc["needs"] == [] and (folder / doc["path"]).exists()
    path = {"path": doc["path"]}
    suggestion = client.post("/documents/suggest", json=path).json()["suggestion"]
    assert suggestion["needs"] == ["personal"] and suggestion["reasons"][0]["reason"] == "names a salary"
    assert not any(can_find(db, role) for role in policy.ROLES)  # a suggestion alone gives nobody access
    assert connector.label(folder, db)["labelled"] == {}  # and the connector does not decide in place of the person

    assert client.post("/documents/label", json=path | {"label": "personal"}).json()["needs"] == ["personal"]
    assert [role for role in policy.ROLES if can_find(db, role)] == ["hr", "managing director"]
    client.post("/documents/label", json=path | {"label": "confidential + personal"})
    assert [role for role in policy.ROLES if can_find(db, role)] == ["managing director"]

    client.post("/documents/remove", json=path)
    assert client.get("/documents").json() == [] and not (folder / doc["path"]).exists()
    assert client.post("/documents/label", json=path | {"label": "public"}).status_code == 404


def test_same_name(app):
    db, folder = app
    path = {"path": send("letter.md").json()["path"]}
    client.post("/documents/label", json=path | {"label": "public"})
    again = send("letter.md").json()
    assert again["unchanged"] and again["needs"] == ["public"]  # the same file again keeps its label

    assert send("Letter.md", LETTER + " Two.").status_code == 200  # nearly the same name is another file

    reply = send("letter.md", LETTER + " New.")
    assert reply.status_code == 409 and "Salary letter" in reply.json()["detail"]
    assert can_find(db, "employee") and (folder / path["path"]).read_text() == LETTER  # nothing changed without a yes
    new = send("letter.md", LETTER + " New.", replace=True).json()
    assert new["needs"] == [] and not new["unchanged"] and not can_find(db, "managing director")  # hidden again


def test_question_about_one_document(app):
    db, _ = app
    for name in ("one.md", "two.txt"):
        client.post("/documents/label", json={"path": send(name).json()["path"], "label": "personal"})
    one, two = (uploads.names(name)[1] for name in ("one.md", "two.txt"))
    assert {p["path"] for p in answer.find(db, "Jana Vogt", "hr")} == {one, two}
    assert {p["path"] for p in answer.find(db, "Jana Vogt", "hr", path=one)} == {one}
    assert not can_find(db, "employee", one)  # naming the document gives no right to read it


@pytest.mark.parametrize("name, text", [("photo.png", "x"), ("empty.md", " "), ("old.txt", "Gr\xfc\xdfe".encode("latin-1")),
                                        ("broken.pdf", "this is no PDF"),
                                        ("broken.docx", "this is no Word file"), ("old.doc", "x"), ("long.txt", "A short line.\n\n" * 3000)])
def test_refused_with_a_reason(app, name, text):
    reply = send(name, text)
    assert reply.status_code == 422 and isinstance(reply.json()["detail"], str)
    assert client.get("/documents").json() == []


def test_scanned_pdf_is_refused(app):
    writer, file = pypdf.PdfWriter(), io.BytesIO()
    writer.add_blank_page(200, 200)
    writer.write(file)
    assert "Scanned" in send("scan.pdf", file.getvalue()).json()["detail"]


@pytest.mark.parametrize("path", ["demo/salary_anna_huber.md", "uploads/../demo/x.md", "/etc/passwd"])
def test_only_uploads_can_be_changed(app, path):
    for action in ("suggest", "remove"):
        assert client.post(f"/documents/{action}", json={"path": path}).status_code == 422
    name, safe = uploads.names("../../etc/pass wd.TXT")
    assert name == "pass wd.TXT" and re.fullmatch(r"uploads/pass_wd_[0-9a-f]{6}\.txt", safe)
    assert uploads.names("..\\..\\x.md")[0] == "x.md" and uploads.names("日本.md")[1].startswith("uploads/document_")


def test_models_down(app, monkeypatch):
    _, folder = app

    def down(*args, **options):
        raise httpx.ConnectError("no internet")
    path = {"path": send("one.md").json()["path"]}
    monkeypatch.setattr(policy, "tag_documents", down)
    assert client.post("/documents/suggest", json=path).status_code == 503
    assert client.post("/documents/label", json=path | {"label": "internal"}).status_code == 200  # a person can still decide
    monkeypatch.setattr(connector.llm, "embed", down)
    assert send("two.md").status_code == 503 and len(list((folder / "uploads").iterdir())) == 1
