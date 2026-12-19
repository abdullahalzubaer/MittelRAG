"""Step 1b: find German questions that really have no answer once their correct passage is removed.

For each candidate question: take the 15 best passages by BM25 and the 15 best by dense retrieval (without the correct
one) and ask two LLMs whether one of them answers it. 01_data.py uses only questions where both say no.

    .venv/bin/python scripts/01b_check_unanswerable.py      # writes questions/german_unanswerable.json
"""

import json
import random
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import bm25s
import httpx
import numpy as np
import Stemmer

from mittelrag import ROOT
from mittelrag.data import german_passages
from mittelrag.llm import chat, embed

CANDIDATES, TOP = 100, 15
PARALLEL = 2  # requests at the same time; more than this hit the rate limit of NHR@FAU
CHECKERS = ["gemma4-31b-it", "deepseek-ai/DeepSeek-V4-Flash-0731"]  # two model families
EMBEDDER = "Qwen/Qwen3-Embedding-4B"
PROMPT = "check_unanswerable_v1"
OUT = ROOT / "questions" / "german_unanswerable.json"


def unit_vectors(texts: list[str]) -> np.ndarray:
    parts = [texts[i:i + 32] for i in range(0, len(texts), 32)]
    with ThreadPoolExecutor(PARALLEL) as pool:
        vectors = np.array([v for part in pool.map(lambda p: embed(EMBEDDER, p), parts) for v in part], "float32")
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def check(model: str, prompt: str) -> dict:
    """The model's verdict. An unreadable reply or an error counts as answerable, so the question is not used."""
    try:
        text = chat(model, [{"role": "user", "content": prompt}])["text"]
        reply = json.loads(re.search(r"\{.*\}", text, re.DOTALL)[0])
        return {"answerable": reply["answerable"] is not False, "quote": reply.get("quote") or ""}
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        return {"answerable": True, "quote": f"ERROR {type(exc).__name__}"}


def main():
    passages, correct = german_passages()
    ids, texts = list(passages), list(passages.values())
    questions = random.Random("42-german-unanswerable").sample(sorted(correct), CANDIDATES)

    stemmer = Stemmer.Stemmer("german")
    index = bm25s.BM25()
    index.index(bm25s.tokenize(texts, stopwords="de", stemmer=stemmer, show_progress=False), show_progress=False)
    words = bm25s.tokenize(questions, stopwords="de", stemmer=stemmer, show_progress=False)
    by_words = index.retrieve(words, k=TOP + 1, show_progress=False).documents
    instruct = "Instruct: Given a question, retrieve passages that answer it\nQuery: "
    by_meaning = np.argsort(-(unit_vectors([instruct + q for q in questions]) @ unit_vectors(texts).T), axis=1)

    template = (ROOT / "prompts" / f"{PROMPT}.md").read_text()

    def run(n: int) -> dict:
        q = questions[n]
        found = [[int(i) for i in hits if ids[int(i)] != correct[q]["passage"]][:TOP]
                 for hits in (by_words[n], by_meaning[n][:TOP + 1])]
        shown = list(dict.fromkeys(found[0] + found[1]))
        prompt = template.format(question=q, passages="\n\n".join(f"[{k}] {texts[i]}" for k, i in enumerate(shown)))
        verdicts = {m: check(m, prompt) for m in CHECKERS}
        return {"question": q, "answerable": {m: v["answerable"] for m, v in verdicts.items()},
                "quotes": {m: v["quote"][:300] for m, v in verdicts.items() if v["answerable"]}}

    with ThreadPoolExecutor(PARALLEL) as pool:
        rows = list(pool.map(run, range(CANDIDATES)))
    OUT.write_text(json.dumps({"date": str(date.today()), "checkers": CHECKERS, "prompt": PROMPT, "candidates": rows},
                              indent=1, ensure_ascii=False) + "\n")
    votes = [sum(r["answerable"].values()) for r in rows]
    errors = sum(q.startswith("ERROR") for r in rows for q in r["quotes"].values())
    print(f"{CANDIDATES} candidates: {votes.count(0)} unanswerable for both, {votes.count(1)} disputed, "
          f"{votes.count(2)} answerable for both; {errors} failed calls")


if __name__ == "__main__":
    main()
