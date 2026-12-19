"""From a question to an answer with sources: search, put the passages into the prompt, ask the model.

Two ways: single (one search) and agentic (the model reads what was found and may search again, at most twice). The
service uses agentic, chosen in step 5c.
Both write the answer with the same prompt, so a comparison shows only the effect of the additional searches.
"""

import difflib
import json
import re
import time

from mittelrag import ROOT, index, llm, search

MODEL = "qwen38-27b"  # chosen in step 5b
PROMPT, AGAIN_PROMPT, TRANSLATE_PROMPT = "answer_v1", "search_again_v1", "translate_question_v2"
PASSAGES = 10  # passages that the model gets
DEPTH = 50  # passages that each search finds before they are merged and sorted again
NOT_FOUND = "NOT_FOUND"
ROUNDS = 2  # agentic: how often the model may ask for more searches
NEW_PASSAGES = 5  # agentic: passages added per search


def find(idx: index.Index, question: str, role: str | None, k: int = PASSAGES, path: str | None = None,
         translation: str = "") -> list[dict]:
    """The k best passages that the role may read; with a path, only from this document. With a translation, this text is
    searched too, so that documents in the other language are found."""
    texts = [question, translation] if translation else [question]
    merged = search.merge(*(look(idx, text, DEPTH, role, path) for text in texts
                            for look in (index.keyword_search, index.embedding_search)))
    return search.rerank(question, merged, DEPTH)[:k]


def translated(question: str, model: str = MODEL) -> str:
    """The question in the other language (German or English), for a second search. Empty if the reply is unreadable."""
    content = (ROOT / "prompts" / f"{TRANSLATE_PROMPT}.md").read_text().format(question=question)
    reply = llm.chat(model, [{"role": "user", "content": content}], max_tokens=1000, **llm.no_thinking(model))["text"]
    try:
        both = json.loads(re.search(r"\{.*\}", reply, re.DOTALL)[0])
        return min((both["german"], both["english"]),  # the version that is less like the question
                   key=lambda text: difflib.SequenceMatcher(None, question.lower(), text.lower()).ratio())
    except (ValueError, KeyError, TypeError, AttributeError):
        return ""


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


def find_again(question: str, passages: list[dict], model: str, search_for) -> tuple[list[dict], list[list[str]]]:
    """Agentic search: starts with the passages of the first search; search_for(text) finds more, best first. Returns all
    passages and the additional searches of each round. Stops if the model wants no new search, at the latest after
    ROUNDS rounds."""
    searches, passages, rounds = [question], list(passages), []
    for _ in range(ROUNDS):
        wanted = new_searches(question, searches, passages, model)
        if not wanted:
            break
        rounds.append(wanted)
        for text in wanted:
            searches.append(text)
            known = {(p["path"], p["text"]) for p in passages}
            passages += [p for p in search_for(text) if (p["path"], p["text"]) not in known][:NEW_PASSAGES]
    return passages, rounds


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


def ask(idx: index.Index, question: str, role: str | None, model: str = MODEL, agentic: bool = False,
        path: str | None = None, translate: bool = False) -> dict:
    """Question in, answer with its passages and the seconds of both parts out. With a path, only about this document.
    With translate, the first search also uses the question in the other language."""
    start = time.monotonic()
    translation = translated(question, model) if translate else ""
    passages, rounds = find(idx, question, role, path=path, translation=translation), []
    if agentic and (passages or not path):  # a document that the role may not read stays empty: no need to search again
        passages, rounds = find_again(question, passages, model, lambda text: find(idx, text, role, DEPTH, path))
    searched = time.monotonic()
    result = write(question, passages, model, max_tokens=4000, **llm.no_thinking(model))
    return result | {"question": question, "role": role, "passages": passages, "agentic": agentic,
                     "rounds": rounds, "translation": translation, "last_round": len(rounds) == ROUNDS,
                     "seconds": {"search": round(searched - start, 1), "answer": round(time.monotonic() - searched, 1)}}
