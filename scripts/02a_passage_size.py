"""Step 2, a choice: how long should a passage be, and do stemming and leaving out filler words help?

Keyword search on the tune questions.

    .venv/bin/python scripts/02a_passage_size.py      # a few minutes, no model needed

Recall@10: share of the correct documents among the first 10 documents. Writes results/step2_passage_size.json.
"""

import json
import re

import bm25s
import Stemmer

from mittelrag import ROOT
from mittelrag.connector import split
from mittelrag.data import DATA, read_jsonl
from mittelrag.index import stems, with_title

LANGUAGES = {"enterprise": "english", "wix": "english", "german": "german"}
SIZES = [800, 1500, 3000, 10**6]  # the last one: whole documents


def plain(text, language):
    return re.findall(r"\w+", text.lower())


def with_filler(text, language):
    return Stemmer.Stemmer(language).stemWords(plain(text, language))


VARIANTS = {"plain words": plain, "stemming": with_filler, "stemming, no filler words": stems}


def recall(docs, questions, size, language, words) -> tuple[int, float]:
    passages = [(d["id"], with_title(d["title"], p)) for d in docs for p in split(d["text"], size)]
    search = bm25s.BM25()
    search.index([words(text, language) for _, text in passages], show_progress=False)
    queries = [words(q["question"], language) for q in questions]
    hits = search.retrieve(queries, k=100, show_progress=False).documents
    shares = []
    for q, row in zip(questions, hits, strict=True):
        first10 = list(dict.fromkeys(passages[i][0] for i in row))[:10]
        shares.append(len(set(first10) & set(q["gold_docs"])) / len(q["gold_docs"]))
    return len(passages), round(sum(shares) / len(shares), 3)


def main():
    results = []
    for name, language in LANGUAGES.items():
        docs = read_jsonl(DATA / name / "docs.jsonl")
        questions = [q for q in read_jsonl(DATA / name / "questions.jsonl") if q["split"] == "tune" and q["answerable"]]
        for size in SIZES:
            for variant, words in VARIANTS.items():
                n, r = recall(docs, questions, size, language, words)
                results.append({"dataset": name, "questions": len(questions), "passage_chars": size,
                                "words": variant, "passages": n, "recall_at_10": r})
                print(results[-1], flush=True)
    (ROOT / "results" / "step2_passage_size.json").write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
