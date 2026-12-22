import json

import httpx
import pytest
from fastapi.testclient import TestClient

from mittelrag import answer, index, llm, service

client = TestClient(service.app)
PASSAGE = {"path": "a.md", "position": 0, "title": "Kantine", "text": "Die Kantine ist von 11 bis 13 Uhr geöffnet.",
           "needs": ["internal"], "score": 1.0}


@pytest.fixture
def fake(monkeypatch):
    monkeypatch.setattr(service, "collection", lambda: None)
    monkeypatch.setattr(answer, "find", lambda idx, question, role, **only: [PASSAGE])


def reply(monkeypatch, text):
    monkeypatch.setattr(llm, "chat", lambda *args, **options: {"text": text, "finish": "stop", "output_tokens": 5})


def test_answer_with_source(fake, monkeypatch):
    reply(monkeypatch, "From 11 to 13 [1], see also [7].")
    result = client.post("/ask", json={"question": "When is it open?", "role": "employee"}).json()
    assert result["answered"] and result["cited"] == [1]  # there is no passage 7
    assert result["passages"][0]["german"] and not result["german"]


def test_not_found(fake, monkeypatch):
    reply(monkeypatch, "NOT_FOUND")
    result = client.post("/ask", json={"question": "Who won?", "role": "employee"}).json()
    assert not result["answered"] and result["text"] == ""


def test_no_readable_passage_asks_no_model(monkeypatch):
    monkeypatch.setattr(llm, "chat", lambda *args, **options: pytest.fail("the model was asked"))
    assert not answer.write("question", [])["answered"]


@pytest.mark.parametrize("body", [{"question": "When?", "role": "boss"}, {"question": "When?"},
                                  {"question": "x" * 2000, "role": "hr"}])
def test_wrong_input_is_refused(body):
    assert client.post("/ask", json=body).status_code == 422


def test_models_down(fake, monkeypatch, tmp_path):
    def down(*args, **options):
        raise httpx.ConnectError("no internet")
    monkeypatch.setattr(llm, "chat", down)
    stored = tmp_path / "saved.json"
    stored.write_text(json.dumps({"date": "2026-12-19", "answers": [
        {"question": "When is it open?", "role": "hr", "text": "From 11 [1]."}]}))
    monkeypatch.setattr(service, "SAVED", stored)
    result = client.post("/ask", json={"question": "when is it open?", "role": "hr"}).json()
    assert result["saved"] == "2026-12-19"
    other = client.post("/ask", json={"question": "When is it open?", "role": "employee"})
    assert other.status_code == 503  # never the answer of another role


def test_page_and_results():
    assert "MittelRAG" in client.get("/").text
    assert {"tagging", "judge", "correct"} <= client.get("/results").json().keys()


def test_agentic_search_stops_and_keeps_the_role(monkeypatch):
    rounds = []

    def find(idx, question, role, k=10, path=None, **more):
        rounds.append((question, role))
        return [PASSAGE | {"text": f"text {len(rounds)}"}]
    monkeypatch.setattr(answer, "find", find)
    reply(monkeypatch, '{"searches": ["other words"]}')
    result = answer.ask(None, "question", "hr", agentic=True)
    assert result["rounds"] == [["other words"]] and not result["last_round"]  # the same search is not repeated
    assert len(result["passages"]) == 2
    assert {role for _, role in rounds} == {"hr"}  # more searches never mean more rights
    reply(monkeypatch, "I would search again")
    assert answer.ask(None, "question", "hr", agentic=True)["rounds"] == []


def test_agentic_search_has_a_limit(monkeypatch):
    monkeypatch.setattr(answer, "find", lambda idx, question, role, k=10, path=None, **more: [PASSAGE | {"text": question}])
    count = iter(range(100))  # a model that is never satisfied
    monkeypatch.setattr(llm, "chat", lambda *args, **options: {"text": f'{{"searches": ["{next(count)}", "{next(count)}"]}}',
                                                              "finish": "stop", "output_tokens": 5})
    result = answer.ask(None, "question", "hr", agentic=True)
    assert result["rounds"] == [["0", "1"], ["2", "3"]] and result["last_round"]


def test_the_page_can_choose_one_search(fake, monkeypatch):
    ways = []
    monkeypatch.setattr(answer, "ask", lambda *args, agentic, path, second: ways.append(agentic) or {"question": "When?", "text": "", "answered": False, "passages": [], "seconds": {}})
    for choice in ({}, {"agentic": False}):
        client.post("/ask", json={"question": "When?", "role": "hr"} | choice)
    assert ways == [True, False]  # agentic is the standard


def test_sources_of_gpt_oss_are_recognised():
    text = answer.same_sources("Open until 13:45【2】, Fridays until 13:00【3†L1-L4】.")
    assert text == "Open until 13:45[2], Fridays until 13:00[3]." and answer.cited(text, 5) == [2, 3]


def test_only_rated_answers_are_saved(fake, monkeypatch, tmp_path):
    monkeypatch.setattr(service, "FEEDBACK", tmp_path / "feedback.jsonl")
    reply(monkeypatch, "From 11 to 13 [1].")
    rated, unrated = (client.post("/ask", json={"question": q, "role": "hr"}).json() for q in ("When open?", "Private?"))
    assert not service.FEEDBACK.exists()  # asking alone writes nothing
    vote = {"id": rated["id"], "good": False, "reason": "incomplete"}
    assert client.post("/feedback", json=vote).status_code == 200
    assert client.post("/feedback", json=vote).status_code == 404  # only once
    assert client.post("/feedback", json=vote | {"reason": "a text of any kind"}).status_code == 422
    text = service.FEEDBACK.read_text()
    row = json.loads(text)
    assert (row["question"], row["role"], row["reason"], row["sources"]) == ("When open?", "hr", "incomplete", ["a.md"])
    assert "Private?" not in text and unrated["id"] in service.RECENT


def test_the_translated_question_is_searched_with_the_same_rights(monkeypatch):
    searched = []
    for way in ("keyword_search", "embedding_search"):
        monkeypatch.setattr(index, way, lambda idx, text, k, role, path: searched.append((text, role, path)) or [])
    reply(monkeypatch, '{"german": "Wann offen?", "english": "When open?"}')
    result = answer.ask(None, "When open?", "hr", path="a.md", translate=True)
    assert result["translation"] == "Wann offen?"
    assert searched == [("When open?", "hr", "a.md")] * 2 + [("Wann offen?", "hr", "a.md")] * 2
    reply(monkeypatch, "no JSON")
    assert answer.translated("When open?") == ""  # then only the question is searched


def test_the_database_searches_exactly():
    class Client:
        def query_points(self, *args, search_params, **options):
            self.exact = search_params.exact
            return type("Found", (), {"points": []})
    idx = index.Index(Client(), "enterprise", index.SETTINGS["enterprise"])
    index.nearest(idx, [0.0], 5, "hr")
    assert idx.client.exact  # the approximate search skipped documents as soon as a role was chosen (step 6)


def test_about_counts_the_documents(monkeypatch):
    monkeypatch.setattr(service, "collection", lambda: None)
    monkeypatch.setattr(index, "documents", lambda idx: {"slack/a.md": "1", "slack/b.md": "2", "demo/c.md": "3"})
    result = client.get("/about").json()
    assert [(s["name"], s["documents"]) for s in result["sources"]] == [("Slack", 2), ("Demo documents", 1)]
    assert {q["role"] for q in result["questions"]} <= {"all", "employee", "hr", "management", "managing director"}
    assert all(s["source"] and s["text"] for s in result["samples"]) and all(q["answer"] for q in result["benchmark_questions"])
