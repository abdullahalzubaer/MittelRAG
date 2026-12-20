import pytest
from fastapi.testclient import TestClient

from mittelrag import answer, chat, llm, service

client = TestClient(service.app)
TURN = {"question": "When is the canteen open?", "answer": "From 11:15 [1]."}


def reply(monkeypatch, text):
    """A model with this reply; returns the list of the prompts that it got."""
    asked = []

    def model(name, messages, **options):
        asked.append(messages[0]["content"])
        return {"text": text, "finish": "stop", "output_tokens": 5}
    monkeypatch.setattr(llm, "chat", model)
    return asked


@pytest.fixture
def fake(monkeypatch):
    """A service without database; returns the questions that were searched, with their role."""
    searched = []

    def ask(idx, question, role, **options):
        searched.append((question, role))
        return {"question": question, "role": role, "text": f"secret of {role}", "answered": True, "cited": [], "passages": [],
                "model": "m", "rounds": [], "seconds": {"search": 0, "answer": 0}}
    monkeypatch.setattr(service, "collection", lambda: None)
    monkeypatch.setattr(answer, "ask", ask)
    return searched


def ask(question, role="hr", **more):
    return client.post("/ask", json={"question": question, "role": role, **more})


def test_first_question_is_never_changed(fake, monkeypatch):
    monkeypatch.setattr(llm, "chat", lambda *args, **options: pytest.fail("the model was asked"))
    result = ask("What does she earn?").json()
    assert fake == [("What does she earn?", "hr")] and not result["follow_up"]


def test_follow_up_is_completed_before_the_search(fake, monkeypatch):
    first = ask("What does Anna earn?").json()
    asked = reply(monkeypatch, '{"question": "Does Anna get a bonus?"}')
    result = ask("And a bonus?", previous=first["id"]).json()
    assert fake[-1] == ("Does Anna get a bonus?", "hr")
    assert (result["question"], result["typed"], result["follow_up"]) == ("Does Anna get a bonus?", "And a bonus?", True)
    assert "What does Anna earn?" in asked[0] and "secret of hr" in asked[0]


def test_another_role_or_document_cannot_continue_a_chat(fake, monkeypatch):
    first = ask("What does Anna earn?").json()
    asked = reply(monkeypatch, '{"question": "Does Anna get a bonus?"}')
    assert ask("And a bonus?", "employee", previous=first["id"]).status_code == 409
    assert ask("And a bonus?", document="uploads/a.md", previous=first["id"]).status_code == 409
    assert ask("And a bonus?", previous="unknown").status_code == 409
    assert not asked and len(fake) == 1  # no model saw the conversation, and nothing was searched


def test_rating_does_not_end_the_chat(fake, monkeypatch, tmp_path):
    monkeypatch.setattr(service, "FEEDBACK", tmp_path / "feedback.jsonl")
    first = ask("What does Anna earn?").json()
    client.post("/feedback", json={"id": first["id"], "good": True})
    reply(monkeypatch, '{"question": "Does Anna get a bonus?"}')
    assert ask("And a bonus?", previous=first["id"]).status_code == 200


@pytest.mark.parametrize("text", ["no JSON", "{}", '{"question": 5}', '{"question": ""}', '{"question": "' + "x" * 2000 + '"}'])
def test_unreadable_reply_keeps_the_question(monkeypatch, text):
    reply(monkeypatch, text)
    assert chat.complete("And on Friday?", [TURN], "m") == "And on Friday?"


def test_only_the_last_turns_are_kept():
    chats = chat.Chats()
    chats.add("a", "hr", None, [TURN | {"question": str(n)} for n in range(10)])
    assert [t["question"] for t in chats.turns("a", "hr", None)] == ["7", "8", "9"]
