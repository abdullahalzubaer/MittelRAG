import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from mittelrag import policy


@pytest.fixture
def model_says(monkeypatch, tmp_path):
    """Replaces the model: one function from the question to the reply. Kept answers go to a temporary file."""
    monkeypatch.setattr(policy, "KEPT", tmp_path / "answers.jsonl")
    monkeypatch.setattr(policy, "_kept", {})
    asked = []

    def set_reply(reply):
        def chat(model, messages, **options):
            asked.append(messages[0]["content"])
            text = reply(asked[-1]) if callable(reply) else reply
            return {"text": text if isinstance(text, str) else json.dumps(text), "seconds": 1}
        monkeypatch.setattr(policy, "chat", chat)
        return asked
    return set_reply


@pytest.mark.parametrize(("text", "label"), [
    ("Please pay Lena, IBAN DE89 3704 0044 0532 0130 00.", "personal"),
    ("Please pay Lena, IBAN DE88 3704 0044 0532 0130 00.", None),  # wrong check number: not an IBAN
    ("The order number is AB12 3456 7890 1234.", None),
    ("user admin, password Sommer!2026x", "confidential"),
    ("Your password must be at least twelve characters long.", None),
    ("Passwort bitte alle 90 Tage ändern.", None),
    ("VERTRAULICH: Der Gewinn sinkt.", "confidential"),
    ("Schulung: So erkennen Sie vertrauliche Unterlagen.", None),
    ("We treat your data as confidential.", None),
    ("Eva Brandt, geboren am 03.07.1988", "personal"),
    ("Write to info@musterwerk.example or call 030 23125 100.", None),  # could be the customer service
])
def test_rules(text, label):
    found = policy.by_rules(text)
    assert (found["labels"] if found else None) == (label and [label])


def test_rule_saves_the_model_call(model_says):
    asked = model_says("{}")
    assert policy.first_look("API_KEY=abc123", "any")["by"] == "rule"
    assert not asked


@pytest.mark.parametrize("reply", ["I think it is public.", {"labels": ["secret"]}, {"labels": []}, {"label": "public"}, ""])
def test_after_an_error_only_the_managing_director_can_read_it(model_says, reply):
    model_says(reply)
    labels = policy.by_model("text", "any")["labels"]
    assert [role for role in policy.ROLES if policy.may_read(role, labels)] == ["managing director"]


def test_same_question_is_asked_once(model_says, monkeypatch):
    asked = model_says({"labels": ["internal"], "reason": ""})
    policy.by_model("text", "any")
    monkeypatch.setattr(policy, "_kept", {})  # like a new start of the program: the file is read again
    assert policy.by_model("text", "any")["labels"] == ["internal"]
    assert len(asked) == 1


def tag_one(passages):
    with ThreadPoolExecutor(1) as pool:
        return policy.tag_documents([passages], "any", pool)[0]


def test_second_look_takes_back_an_alarm_and_finds_a_missed_one(model_says):
    def reply(question):
        if "Alarms of the first check" in question:
            return {"alarms": [{"passage": 1, "label": "confidential", "keep": False}],
                    "missed": [{"passage": 2, "label": "personal", "reason": "salary"}]}
        return {"labels": ["confidential" if "plan" in question.split("<passage>")[1] else "internal"], "reason": ""}
    model_says(reply)
    result = tag_one(["A project plan.", "Lena earns 8,000."])
    assert (result["needs_first"], result["needs"]) == (["confidential"], ["personal"])


def test_second_look_cannot_take_back_a_rule(model_says):
    model_says({"alarms": [{"passage": 1, "label": "confidential", "keep": False}], "missed": []})
    assert tag_one(["API_KEY=abc123"])["needs"] == ["confidential"]


def test_failed_second_look_keeps_all_alarms(model_says):
    model_says(lambda q: "?" if "Alarms of the first check" in q else {"labels": ["confidential", "personal"]})
    assert tag_one(["Mark is dismissed."])["needs"] == ["confidential", "personal"]
    model_says(lambda q: "?" if "Alarms of the first check" in q else {"labels": ["internal"]})
    assert tag_one(["Nothing special."])["needs"] == ["confidential", "personal"]  # the first look can have missed something


def test_alarm_taken_back_does_not_make_a_document_public(model_says):
    model_says(lambda q: {"alarms": [{"passage": 1, "label": "confidential", "keep": False}], "missed": []}
               if "Alarms of the first check" in q else {"labels": ["confidential"]})
    assert tag_one(["A project plan."])["needs"] == ["internal"]


@pytest.mark.parametrize(("labels", "needed"), [
    (["public", "public"], ["public"]),
    (["public", "internal"], ["internal"]),
    (["internal", "confidential", "public"], ["confidential"]),
    (["personal", "internal", "confidential"], ["confidential", "personal"]),
])
def test_document_gets_the_strictest_label(labels, needed):
    assert policy.needs(labels) == needed


@pytest.mark.parametrize(("true", "given", "kind"), [
    (["internal"], ["internal"], "correct"),
    (["confidential", "personal"], ["personal"], "leak"),
    (["personal"], ["confidential", "personal"], "too strict"),
    (["confidential"], ["personal"], "wrong group"),
    (["internal"], ["public"], "leak"),
    (["public"], ["internal"], "too strict"),
])
def test_mistake(true, given, kind):
    assert policy.mistake(true, given) == kind
