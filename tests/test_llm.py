import httpx
import pytest

from mittelrag import llm


def test_unlisted_model_is_an_error():
    with pytest.raises(KeyError):
        llm.get_model("some-unknown-model")


def test_busy_server_is_tried_again(monkeypatch):
    answers = [503, 429, 200]

    class Reply:
        def __init__(self, code):
            self.status_code = code
            self.headers = {"retry-after": "5"}

        def raise_for_status(self):
            assert self.status_code == 200

        def json(self):
            return {"ok": True}

    monkeypatch.setenv("innkube_api", "x")
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: Reply(answers.pop(0)))
    assert llm.post("gemma4-31b-it", "/x", {}) == {"ok": True} and not answers


@pytest.mark.parametrize("limit", [2, 7])
def test_no_connection_is_given_up_after_the_limit(monkeypatch, limit):
    """Two tries for a person at the web page, seven for a long run."""
    tries = []

    def unreachable(*_, **__):
        tries.append(1)
        raise httpx.ConnectError("no internet")
    monkeypatch.setattr(llm.httpx, "post", unreachable)
    monkeypatch.setattr(llm.time, "sleep", lambda _: None)
    monkeypatch.setattr(llm, "TRIES_IF_DOWN", limit)
    monkeypatch.setenv("innkube_api", "test")
    with pytest.raises(httpx.ConnectError):
        llm.post("qwen38-27b", "/x", {})
    assert len(tries) == limit
