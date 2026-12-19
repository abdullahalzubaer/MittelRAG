"""The judge, without calling a model."""

import numpy as np

from mittelrag import judge, llm


def replies(monkeypatch, *texts):
    waiting = list(texts)
    monkeypatch.setattr(llm, "chat", lambda *a, **k: {"text": waiting.pop(0), "seconds": 1.0, "finish": "stop"})


def test_reads_the_mark_also_with_text_around_it(monkeypatch):
    replies(monkeypatch, 'Here: ```json\n{"unsupported": ["x"], "supported": false}\n```')
    assert judge.supported("gpt-oss-120b", "q", "p", "a")["mark"] is False


def test_asks_again_after_an_unreadable_reply(monkeypatch):
    replies(monkeypatch, "I think so", '{"reason": "same", "correct": true}')
    result = judge.correct("gpt-oss-120b", "q", "k", "a")
    assert result["mark"] is True and result["seconds"] == 2.0


def test_unreadable_twice_is_no_mark(monkeypatch):
    replies(monkeypatch, "", '{"correct": "maybe"}')
    assert judge.correct("gpt-oss-120b", "q", "k", "a")["mark"] is None


def test_weakest_sentence_shows_an_invented_statement(monkeypatch):
    vectors = {"The canteen opens at eleven.": [1, 0], "It serves free champagne daily.": [0, 1]}
    monkeypatch.setattr(llm, "embed", lambda model, texts: [vectors.get(t, [1, 0.2]) for t in texts])
    scores = judge.similarity_supported("The canteen opens at eleven.",
                                        "The canteen opens at eleven. It serves free champagne daily.")
    assert scores["similarity, weakest sentence"] == 0 and scores["similarity, whole"] > 0.9
    assert np.isclose(judge.similarity(["The canteen opens at eleven."], ["The canteen opens at eleven."])[0, 0], 1)
