"""Calls to the models in endpoints.yaml. All endpoints speak the OpenAI API, so plain HTTP is enough."""

import logging
import os
import time

import httpx
import yaml
from dotenv import load_dotenv

from mittelrag import ROOT

TIMEOUT_S = 300  # some models reason before they answer
CONNECT_S = 5  # but the connection itself is there quickly, or not at all
RETRY_STATUS = {429, 500, 502, 503, 504}  # busy or temporarily down: worth another try
MAX_TRIES = 7
# Tries if there is no connection or the server is down. A long run waits about two minutes; the web service sets this lower,
# because a person is waiting for the saved answer. A busy server (429) says how long to wait, so there all tries are used.
TRIES_IF_DOWN = MAX_TRIES
MAX_WAIT_S = 60
# The university servers keep answers and send them again for the same request. Then a repeated run is not a new measurement.
FRESH = {"cache": {"no-cache": True}}


def get_model(name: str) -> dict:
    """Endpoint settings of a listed model. An unlisted model is an error, so no model is used unnoticed."""
    cfg = yaml.safe_load((ROOT / "endpoints.yaml").read_text())
    if name not in cfg["models"]:
        raise KeyError(f"Model '{name}' is not listed in endpoints.yaml")
    entry = cfg["models"][name]
    return {"name": name, "kind": entry["kind"], "endpoint": entry["endpoint"], **cfg["endpoints"][entry["endpoint"]]}


def post(model: str, path: str, body: dict, limit: float | None = None) -> dict:
    """POST to the model's endpoint; waits and tries again when the server is busy. With a limit in seconds, there is only one try."""
    load_dotenv(ROOT / ".env")
    m = get_model(model)
    key = os.environ.get(m["token_env"])
    if not key:
        raise RuntimeError(f"{m['token_env']} is not set in .env")
    for attempt in range(1, MAX_TRIES + 1):
        wait, problem = min(2**attempt, MAX_WAIT_S), "no connection"
        try:
            r = httpx.post(m["base_url"] + path, json={"model": model, **body}, timeout=limit or httpx.Timeout(TIMEOUT_S, connect=CONNECT_S),
                           headers={"Authorization": f"Bearer {key}"})
        except httpx.TransportError as exc:
            if limit or attempt >= TRIES_IF_DOWN or isinstance(exc, httpx.ReadTimeout):  # it would take as long again
                raise
        else:
            if limit or r.status_code not in RETRY_STATUS or attempt >= (MAX_TRIES if r.status_code == 429 else TRIES_IF_DOWN):
                r.raise_for_status()
                return r.json()
            problem = f"status {r.status_code}"
            if r.headers.get("retry-after", "").isdigit():  # the server says how long to wait
                wait = min(int(r.headers["retry-after"]) + 1, MAX_WAIT_S)
        logging.getLogger(__name__).warning("%s: %s, next try in %s s", model, problem, wait)  # explains slow answers
        time.sleep(wait)
    raise AssertionError("unreachable")


def chat(model: str, messages: list[dict], **options) -> dict:
    """One answer: text, token counts, seconds and the model name that the server reports."""
    start = time.monotonic()
    fixed = {} if get_model(model).get("plain") else {"temperature": 0, **FRESH}
    body = {"messages": messages, **fixed, **options}
    r = post(model, "/chat/completions", body)
    usage = r.get("usage") or {}
    return {"text": r["choices"][0]["message"]["content"] or "", "finish": r["choices"][0]["finish_reason"],
            "served_model": r.get("model"), "input_tokens": usage.get("prompt_tokens"),
            "output_tokens": usage.get("completion_tokens"), "cost": usage.get("cost"), "seconds": round(time.monotonic() - start, 2)}


def no_thinking(model: str) -> dict:
    """Options that make a Qwen or DeepSeek model answer at once, without reasoning first. Other models do not know
    them."""
    name = model.lower()
    if "qwen" in name:
        return {"chat_template_kwargs": {"enable_thinking": False}}
    return {"chat_template_kwargs": {"thinking": False}} if "deepseek" in name else {}


def embed(model: str, texts: list[str]) -> list[list[float]]:
    """One vector per text, in the same order."""
    data = post(model, "/embeddings", {"input": texts, **FRESH})["data"]
    return [d["embedding"] for d in sorted(data, key=lambda d: d["index"])]


def rerank(model: str, query: str, texts: list[str], limit: float | None = None) -> list[float]:
    """One relevance score (0 to 1) per text, in the same order."""
    results = post(model, "/rerank", {"query": query, "documents": texts, **FRESH}, limit)["results"]
    return [r["relevance_score"] for r in sorted(results, key=lambda r: r["index"])]
