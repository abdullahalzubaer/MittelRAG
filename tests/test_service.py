import json

import httpx
import pytest
from fastapi.testclient import TestClient

from mittelrag import answer, llm, service

client = TestClient(service.app)
PASSAGE = {"path": "a.md", "position": 0, "title": "Kantine", "text": "Die Kantine ist von 11 bis 13 Uhr geöffnet.",
           "needs": ["internal"], "score": 1.0}


@pytest.fixture
def fake(monkeypatch):
    monkeypatch.setattr(service, "collection", lambda: None)
    monkeypatch.setattr(answer, "find", lambda idx, question, role: [PASSAGE])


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


def test_agentic_search_stops(monkeypatch):
    rounds = []

    def find(idx, question, role, k=10):
        rounds.append((question, role))
        return [PASSAGE | {"position": len(rounds)}]
    monkeypatch.setattr(answer, "find", find)
    reply(monkeypatch, '{"searches": ["other words"]}')
    passages, searches = answer.find_again(None, "question", "hr", "model")
    assert searches == ["question", "other words"] and len(passages) == 2  # the same search is not repeated
    assert {role for _, role in rounds} == {"hr"}  # more searches never mean more rights
    reply(monkeypatch, "I would search again")
    assert answer.find_again(None, "question", "hr", "model")[1] == ["question"]


def test_sources_of_gpt_oss_are_recognised():
    text = answer.same_sources("Open until 13:45【2】, Fridays until 13:00【3†L1-L4】.")
    assert text == "Open until 13:45[2], Fridays until 13:00[3]." and answer.cited(text, 5) == [2, 3]
