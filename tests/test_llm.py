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
