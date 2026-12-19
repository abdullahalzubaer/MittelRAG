import pytest

from mittelrag import llm, metrics, search


def hit(path, position=0):
    return {"path": path, "position": position, "title": path, "text": f"text of {path}", "score": 1.0}


def test_merge_prefers_what_both_searches_found():
    merged = search.merge([hit("a"), hit("b")], [hit("c"), hit("b")])
    assert [h["path"] for h in merged] == ["b", "a", "c"]
    assert [h["path"] for h in search.merge([hit("a", 0)], [hit("a", 1)])] == ["a", "a"]  # two passages stay two


def test_rerank_sorts_only_the_first_passages(monkeypatch):
    monkeypatch.setattr(llm, "rerank", lambda model, query, texts: [0.1, 0.9])
    assert [h["path"] for h in search.rerank("question", [hit("a"), hit("b"), hit("c")], first=2)] == ["b", "a", "c"]
    assert search.rerank("question", []) == []


def test_measures():
    assert metrics.recall(["a", "x", "b"], ["a", "b"], k=2) == 0.5
    assert metrics.first_hit(["x", "a"], ["a"]) == 0.5
    assert metrics.first_hit(["x"], ["a"]) == 0
    low, high = metrics.interval([0.0, 1.0] * 50)
    assert low == pytest.approx(0.4, abs=0.03) and high == pytest.approx(0.6, abs=0.03)
