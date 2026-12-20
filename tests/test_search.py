import httpx
import pytest

from mittelrag import llm, metrics, search


def hit(path, position=0):
    return {"path": path, "position": position, "title": path, "text": f"text of {path}", "score": 1.0}


def test_merge_prefers_what_both_searches_found():
    merged = search.merge([hit("a"), hit("b")], [hit("c"), hit("b")])
    assert [h["path"] for h in merged] == ["b", "a", "c"]
    assert [h["path"] for h in search.merge([hit("a", 0)], [hit("a", 1)])] == ["a", "a"]  # two passages stay two


def test_rerank_sorts_only_the_first_passages(monkeypatch):
    monkeypatch.setattr(llm, "rerank", lambda model, query, texts, limit: [0.1, 0.9])
    assert [h["path"] for h in search.rerank("question", [hit("a"), hit("b"), hit("c")], first=2)] == ["b", "a", "c"]
    assert search.rerank("question", []) == []


def test_slow_reranker_is_left_out(monkeypatch):
    asked = []

    def slow(url, timeout, **options):
        asked.append(timeout)
        raise httpx.ReadTimeout("too slow")
    monkeypatch.setattr(httpx, "post", slow)
    monkeypatch.setattr(llm, "get_model", lambda name: {"token_env": "TEST_KEY", "base_url": ""})
    monkeypatch.setenv("TEST_KEY", "x")
    monkeypatch.setattr(search, "pause", {"until": 0.0})
    monkeypatch.setattr(search, "LIMIT_S", 3)
    for _ in range(2):  # the second time, the slow server is not even asked
        found = search.rerank("question", [hit("a"), hit("b")])
        assert [h["path"] for h in found] == ["a", "b"] and all(h["not_reranked"] for h in found)
    assert asked == [3]
    monkeypatch.setattr(search, "LIMIT_S", None)
    with pytest.raises(httpx.ReadTimeout):  # a benchmark stops instead of measuring another search
        search.rerank("question", [hit("a")])


def test_measures():
    assert metrics.recall(["a", "x", "b"], ["a", "b"], k=2) == 0.5
    assert metrics.first_hit(["x", "a"], ["a"]) == 0.5
    assert metrics.first_hit(["x"], ["a"]) == 0
    low, high = metrics.interval([0.0, 1.0] * 50)
    assert low == pytest.approx(0.4, abs=0.03) and high == pytest.approx(0.6, abs=0.03)
