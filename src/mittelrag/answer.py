"""From a question to an answer with sources: search, put the passages into the prompt, ask the model.

Two ways: single (one search) and agentic (the model reads what was found and may search again, at most twice).
Both write the answer with the same prompt, so a comparison shows only the effect of the additional searches.
"""

import json
import re
import time

from mittelrag import ROOT, index, llm, search

MODEL = "qwen38-27b"  # temporary, until the benchmark of the language models (step 5)
PROMPT, AGAIN_PROMPT = "answer_v1", "search_again_v1"
PASSAGES = 10  # passages that the model gets
DEPTH = 50  # passages that each search finds before they are merged and sorted again
NOT_FOUND = "NOT_FOUND"
ROUNDS = 2  # agentic: how often the model may ask for more searches
NEW_PASSAGES = 5  # agentic: passages added per search


def find(idx: index.Index, question: str, role: str | None, k: int = PASSAGES) -> list[dict]:
    """The k best passages that the role may read."""
    merged = search.merge(index.keyword_search(idx, question, DEPTH, role),
                          index.embedding_search(idx, question, DEPTH, role))
    return search.rerank(question, merged, DEPTH)[:k]


def numbered(passages: list[dict]) -> str:
    return "\n\n".join(f"[{i}] {p['title']}\n{p['text']}" for i, p in enumerate(passages, 1))


def new_searches(question: str, searches: list[str], passages: list[dict], model: str) -> list[str]:
    """What the model wants to search for next; nothing if it has enough or its reply is unreadable."""
    content = (ROOT / "prompts" / f"{AGAIN_PROMPT}.md").read_text().format(
        question=question, searches="\n".join(f"- {s}" for s in searches), passages=numbered(passages) or "none")
    reply = llm.chat(model, [{"role": "user", "content": content}], max_tokens=4000, **llm.no_thinking(model))["text"]
    try:
        wanted = json.loads(re.search(r"\{.*\}", reply, re.DOTALL)[0])["searches"]
        return [s for s in wanted if isinstance(s, str) and s.strip() and s not in searches][:2]
    except (ValueError, KeyError, TypeError):
        return []


def find_again(idx: index.Index, question: str, role: str | None, model: str) -> tuple[list[dict], list[str]]:
    """Agentic search: the passages, and all searches that were made. Every search has the same role filter."""
    searches, passages = [question], find(idx, question, role)
    for _ in range(ROUNDS):
        wanted = new_searches(question, searches, passages, model)
        if not wanted:
            break
        for text in wanted:
            searches.append(text)
            known = {(p["path"], p["position"]) for p in passages}
            passages += [p for p in find(idx, text, role, DEPTH) if (p["path"], p["position"]) not in known][:NEW_PASSAGES]
    return passages, searches


def same_sources(text: str) -> str:
    """gpt-oss names its sources as 【2】 or 【2†L1-L4】. Written as [2], they work like those of the other models, and
    the judge cannot recognise the model by them."""
    return re.sub(r"【(\d+)(?:†[^】]*)?】", r"[\1]", text)


def cited(text: str, count: int) -> list[int]:
    """The passage numbers named in an answer, in order. Numbers that do not exist are left out."""
    numbers = [int(n) for group in re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", text) for n in group.split(",")]
    return [n for n in dict.fromkeys(numbers) if 1 <= n <= count]


def write(question: str, passages: list[dict], model: str = MODEL, prompt: str = PROMPT, **options) -> dict:
    """The model's answer from the given passages. answered is False if they do not contain it."""
    if not passages:  # nothing that this role may read fits: no need to ask a model
        return {"text": "", "answered": False, "cited": [], "model": model}
    content = (ROOT / "prompts" / f"{prompt}.md").read_text().format(passages=numbered(passages), question=question)
    reply = llm.chat(model, [{"role": "user", "content": content}], **options)
    text = same_sources(reply["text"].strip())
    answered = bool(text) and NOT_FOUND not in text
    return {"text": text if answered else "", "answered": answered, "cited": cited(text, len(passages)),
            "model": model, "finish": reply["finish"], "output_tokens": reply["output_tokens"]}


def ask(idx: index.Index, question: str, role: str | None, model: str = MODEL, agentic: bool = False) -> dict:
    """Question in, answer with its passages and the seconds of both parts out."""
    start = time.monotonic()
    passages, searches = find_again(idx, question, role, model) if agentic else (find(idx, question, role), [question])
    searched = time.monotonic()
    result = write(question, passages, model, max_tokens=4000, **llm.no_thinking(model))
    return result | {"question": question, "role": role, "passages": passages, "searches": searches,
                     "seconds": {"search": round(searched - start, 1), "answer": round(time.monotonic() - searched, 1)}}
