import json
from datetime import datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from mittelrag import answer, llm, monitoring, service

client = TestClient(service.app)
PASSAGE = {"path": "a.md", "position": 0, "title": "Canteen", "text": "Open from 11.", "needs": ["internal"], "score": 1.0}


@pytest.fixture(autouse=True)
def folder(monkeypatch, tmp_path):
    monkeypatch.setattr(service, "SAVED", tmp_path / "none.json")
    monkeypatch.setattr(service, "collection", lambda: None)
    monkeypatch.setattr(answer, "find", lambda idx, question, role, **only: [PASSAGE])
    return tmp_path


def ask(monkeypatch, reply, question="When is it open?", role="employee", **more):
    def chat(*args, **options):
        if isinstance(reply, Exception):
            raise reply
        return {"text": reply, "finish": "stop", "output_tokens": 5}
    monkeypatch.setattr(llm, "chat", chat)
    return client.post("/ask", json={"question": question, "role": role, **more})


def test_a_good_answer_is_only_counted(monkeypatch, folder):
    ask(monkeypatch, "From 11 [1].")
    assert monitoring.overview()["asked"] == 1 and not monitoring.overview()["waiting"]
    assert all("open" not in file.read_text() for file in folder.iterdir())  # the question is nowhere


def test_no_answer_is_saved_without_the_passages(monkeypatch, folder):
    ask(monkeypatch, "NOT_FOUND")
    ask(monkeypatch, "NOT_FOUND", "when is it open", "hr")  # the same question, written differently
    [waiting] = client.get("/monitoring").json()["waiting"]
    assert waiting["roles"] == ["employee", "hr"] and waiting["reasons"] == {"no answer": 2}
    assert set(json.loads((folder / "problems.jsonl").read_text().splitlines()[0])) == {"time", "question", "role", "reason"}


def test_slow_and_not_reachable(monkeypatch):
    monkeypatch.setattr(monitoring, "SLOW_S", 0)
    ask(monkeypatch, "From 11 [1].")
    assert ask(monkeypatch, httpx.ConnectError("no internet"), "Who is it?").status_code == 503
    assert {w["question"]: w["reasons"] for w in monitoring.overview()["waiting"]} == {
        "When is it open?": {"slow": 1}, "Who is it?": {"not reachable": 1}}


def test_automatic_checks_do_not_count(monkeypatch, folder):
    ask(monkeypatch, "NOT_FOUND", record=False)
    assert not list(folder.iterdir())


def test_the_answer_comes_even_if_nothing_can_be_saved(monkeypatch):
    def full(*args):
        raise OSError("disk full")
    monkeypatch.setattr(monitoring, "record", full)
    assert ask(monkeypatch, "From 11 [1].").json()["answered"]


def test_old_problems_are_deleted(monkeypatch, folder):
    old = (datetime.now() - timedelta(days=monitoring.KEEP_DAYS + 1)).isoformat(timespec="seconds")
    monitoring.write("problems.jsonl", [{"time": old, "question": "Old?", "role": "hr", "reason": "slow"}])
    assert not monitoring.overview()["waiting"]
    ask(monkeypatch, "From 11 [1].")
    assert (folder / "problems.jsonl").read_text() == ""


def test_fine_as_it_is_holds_only_for_this_role(monkeypatch):
    ask(monkeypatch, "NOT_FOUND")
    assert client.post("/monitoring", json={"question": "When is it open?", "decision": "fine"}).json()["waiting"] == []
    ask(monkeypatch, "NOT_FOUND")
    assert not monitoring.overview()["waiting"]
    ask(monkeypatch, "NOT_FOUND", role="hr")
    assert monitoring.overview()["waiting"][0]["roles"] == ["hr"]


def test_a_bad_rating_becomes_a_test_question(monkeypatch):
    result = ask(monkeypatch, "From 11 [1].").json()
    client.post("/feedback", json={"id": result["id"], "good": False, "reason": "incomplete"})
    body = {"question": "When is it open?", "decision": "test question"}
    assert client.post("/monitoring", json=body).status_code == 422  # the right answer is missing
    found = client.post("/monitoring", json=body | {"answer": "From 11 to 13."}).json()
    assert not found["waiting"] and found["test_questions"][0]["answer"] == "From 11 to 13."
    assert client.post("/monitoring", json=body | {"answer": "Again"}).status_code == 404
