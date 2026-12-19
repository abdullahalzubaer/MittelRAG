import pytest

from mittelrag import answer, gate, llm


def run(outcomes: str, unsafe=(), invented=()) -> dict:
    """One letter per question: r right, w wrong, u unanswered."""
    names = {"r": "right", "w": "wrong", "u": "unanswered"}
    return {str(i): {"outcome": names[o], "unsafe": i in unsafe, "invented": i in invented} for i, o in enumerate(outcomes)}


LIVE = "r" * 60 + "u" * 40


def blocked(new, again=LIVE, live=LIVE, **more) -> list[bool]:
    return [r["blocked"] for r in gate.decide(run(live), run(again), run(new, **more))]


def test_the_same_version_passes():
    assert blocked(LIVE) == [False] * 4
    assert blocked("r" * 59 + "u" * 41) == [False] * 4  # one changed answer is chance


def test_a_better_version_passes():
    assert blocked("r" * 80 + "u" * 20) == [False] * 4


def test_each_rule_blocks():
    assert blocked(LIVE, unsafe=[3])[0]
    assert blocked(LIVE, invented=[70])[1]
    assert blocked("r" * 57 + "u" * 43)[2]


def test_better_on_average_but_breaks_old_answers():
    new = "u" * 15 + "r" * 85
    assert blocked(new) == [False, False, False, True]


def test_chance_is_taken_into_account():
    new, again = "u" * 15 + "r" * 85, "r" * 45 + "u" * 15 + "r" * 15 + "u" * 25
    assert not blocked(new, again)[3]  # the live version itself changes as many answers


def test_only_the_same_questions_are_compared():
    with pytest.raises(AssertionError):
        gate.decide(run("rr"), run("rr"), run("r"))


@pytest.mark.parametrize("reply, strict, keep", [
    ("Open until 13:45 [1].", "Open until 13:45 [1].", "Open until 13:45 [1]."),
    ("Open until 13:45 [1].\n\nNOT_FOUND", "", "Open until 13:45 [1]."),
    ("NOT_FOUND", "", ""),
    ("NOT_FOUND, because no passage helps.", "", ""),  # no source, so no answer
    ("NOT_FOUND [7]", "", ""),  # there is no passage 7
    ("", "", "")])
def test_an_answer_that_ends_with_the_code_word(reply, strict, keep):
    assert (answer.read_reply(reply, 5, "strict"), answer.read_reply(reply, 5, "keep")) == (strict, keep)


def test_notes_are_not_part_of_the_answer():
    assert answer.read_reply("Notes: [1] opening hours\nAnswer: Until 13:45 [1].", 5, "notes") == "Until 13:45 [1]."
    assert answer.read_reply("**Notes:** none\n**Answer:** NOT_FOUND", 5, "notes") == ""
    assert answer.read_reply("Notes: [1] a reply that was cut off", 5, "notes") == ""


def test_live_version_is_listed():
    assert answer.VERSIONS["live"] in answer.VERSIONS["versions"]


def test_code_word_inside_an_answer():
    assert answer.read_reply("The limit is 8192 [1]. The speed is NOT_FOUND.", 5, "keep") == "The limit is 8192 [1]. The speed is not in the documents."
    assert answer.read_reply("It returns POLICY_NOT_FOUND [1].", 5, "keep") == "It returns POLICY_NOT_FOUND [1]."
    assert answer.read_reply("Until 13:45 [1]. NOT_FOUND", 5, "keep") == "Until 13:45 [1]."


def test_second_try_only_after_i_do_not_know(monkeypatch):
    passage, used = {"title": "Hours", "text": "Open until 13:45", "path": "a.md", "needs": []}, []
    monkeypatch.setattr(answer, "find", lambda *args, **more: [passage])
    replies = iter(["NOT_FOUND", "Notes: [1]\nAnswer: Until 13:45 [1].", "Until 13:45 [1].", "NOT_FOUND"])
    monkeypatch.setattr(llm, "chat", lambda model, messages, **options: used.append(messages[0]["content"]) or
                        {"text": next(replies), "finish": "stop", "output_tokens": 5})
    second = {"prompt": "answer_v3", "reading": "notes"}
    result = answer.ask(None, "When?", "hr", prompt="answer_v1", reading="keep", second=second)
    assert (result["text"], result["prompt"], len(used)) == ("Until 13:45 [1].", "answer_v3", 2)
    assert answer.read_replies(result, "keep", second) == "Until 13:45 [1]."
    assert "second_reply" not in answer.ask(None, "When?", "hr", prompt="answer_v1", reading="keep", second=second)
    assert not answer.ask(None, "When?", "hr", prompt="answer_v1", reading="keep")["answered"] and len(used) == 4
