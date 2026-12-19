"""Benchmark A: which search finds the correct documents?

    .venv/bin/python scripts/04a_search_benchmark.py --vectors        # once: embeddings of the second model, ~20 minutes
    .venv/bin/python scripts/04a_search_benchmark.py --split tune     # choose the method here
    .venv/bin/python scripts/04a_search_benchmark.py --split test     # once, for the report

Compares keyword search, search by meaning with two embedding models, both together, and both with a reranker, on the
questions that have an answer. Writes results/step4_search_<split>.json and, per question, runs/04a_search/<split>.jsonl.
"""

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from functools import partial
from pathlib import Path

import numpy as np

from mittelrag import ROOT, index, llm, metrics, search
from mittelrag.data import DATA, read_jsonl

SECOND_MODEL = "octen-embedding-8b"  # its model card: "- " in front of passages, same text as Qwen before questions
VECTORS, RUNS = DATA / "vectors", ROOT / "runs" / "04a_search"
DEPTH = 100  # passages per search
BATCH, PARALLEL = 64, 8
TIMED = 10  # questions per dataset, one after another, to measure the time


def all_passages(idx: index.Index) -> list[dict]:
    """Every passage of the dataset in a fixed order, without the invented demo documents of step 3."""
    rows, offset = [], None
    while True:
        points, offset = idx.client.scroll(idx.name, limit=5000, offset=offset, with_payload=["path", "position",
                                                                                             "title", "text"])
        rows += [p.payload for p in points if not p.payload["path"].startswith("demo/")]
        if offset is None:
            return sorted(rows, key=lambda r: (r["path"], r["position"]))


def make_vectors():
    VECTORS.mkdir(exist_ok=True)
    for name in index.SETTINGS:
        file = VECTORS / f"{name}_{SECOND_MODEL}.npy"
        if file.exists():
            continue
        texts = ["- " + index.with_title(p["title"], p["text"]) for p in all_passages(index.open_index(name))]
        parts, start = [texts[i:i + BATCH] for i in range(0, len(texts), BATCH)], time.monotonic()
        vectors = np.zeros((len(texts), 4096), dtype=np.float16)
        with ThreadPoolExecutor(PARALLEL) as pool:
            for i, rows in enumerate(pool.map(lambda part: llm.embed(SECOND_MODEL, part), parts)):
                vectors[i * BATCH:i * BATCH + len(rows)] = rows
                if i % 100 == 0:
                    print(f"{name}: {i * BATCH}/{len(texts)}, {round(time.monotonic() - start)} s", flush=True)
        np.save(file, vectors)


class SecondModel:
    """Search by meaning with the second embedding model: compares the question with every passage, in memory."""

    def __init__(self, name: str, passages: list[dict]):
        self.passages, self.vectors = passages, np.load(VECTORS / f"{name}_{SECOND_MODEL}.npy").astype(np.float32)
        assert len(self.vectors) == len(passages), "the documents have changed: delete the file and make it again"

    def __call__(self, question: str) -> list[dict]:
        scores = self.vectors @ np.array(llm.embed(SECOND_MODEL, [index.QUERY.format(question)])[0], dtype=np.float32)
        best = np.argpartition(-scores, DEPTH)[:DEPTH]
        return [self.passages[i] | {"score": float(scores[i])} for i in best[np.argsort(-scores[best])]]


def searches(idx: index.Index, second: SecondModel, split: str, question: str) -> dict[str, dict]:
    """{method: passages found}, and the seconds of every part."""
    seconds = {}

    def timed(part, function, *args):
        start = time.monotonic()
        result = function(*args)
        seconds[part] = time.monotonic() - start
        return [h for h in result if not h["path"].startswith("demo/")]

    words = timed("words", index.keyword_search, idx, question, DEPTH)
    qwen = timed("qwen", index.embedding_search, idx, question, DEPTH)
    octen = timed("octen", second, question)
    both_qwen, both_octen = search.merge(words, qwen), search.merge(words, octen)
    found = {"words": words, "meaning, Qwen 4B": qwen, "meaning, Octen 8B": octen,
             "both, Qwen 4B": both_qwen, "both, Octen 8B": both_octen,
             "both, Qwen 4B, reranker": timed("reranker", search.rerank, question, both_qwen),
             "both, Octen 8B, reranker": search.rerank(question, both_octen)}
    if split == "tune":  # does the server need the template from the reranker's model card?
        found["both, Qwen 4B, reranker with template"] = search.rerank(question, both_qwen, with_template=True)
    return {"found": found, "seconds": seconds}


def differences(rows: list[dict]) -> list[dict]:
    """Recall of the chosen search minus every other one, question by question, with its interval."""
    recall = {(r["method"], r["question"]): r["recall"] for r in rows}
    result = []
    for method in dict.fromkeys(r["method"] for r in rows if r["method"] != search.CHOSEN):
        for name in [*index.SETTINGS, "all"]:
            change = [r["recall"] - recall[method, r["question"]] for r in rows
                      if r["method"] == search.CHOSEN and name in (r["dataset"], "all")]
            low, high = metrics.interval(change)
            result.append({"than": method, "dataset": name, "recall": round(metrics.mean(change), 4),
                           "low": round(low, 4), "high": round(high, 4)})
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--vectors", action="store_true")
    parser.add_argument("--split", choices=["tune", "test"])
    args = parser.parse_args()
    if args.vectors:
        return make_vectors()

    rows, seconds = [], []
    for name in index.SETTINGS:
        idx = index.open_index(name)
        second = SecondModel(name, all_passages(idx))
        questions = [q for q in read_jsonl(DATA / name / "questions.jsonl")
                     if q["split"] == args.split and q["answerable"]]
        seconds += [searches(idx, second, args.split, q["question"])["seconds"] for q in questions[:TIMED]]
        with ThreadPoolExecutor(PARALLEL) as pool:
            results = list(pool.map(partial(searches, idx, second, args.split), [q["question"] for q in questions]))
        for q, result in zip(questions, results, strict=True):
            for method, hits in result["found"].items():
                docs = list(dict.fromkeys(Path(h["path"]).stem for h in hits))[:10]
                rows.append({"dataset": name, "question": q["id"], "type": q["type"], "method": method, "found": docs,
                             "recall": metrics.recall(docs, q["gold_docs"]),
                             "first_hit": metrics.first_hit(docs, q["gold_docs"])})
        print(f"{name}: {len(questions)} questions", flush=True)

    RUNS.mkdir(parents=True, exist_ok=True)
    (RUNS / f"{args.split}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    table = []
    for method in dict.fromkeys(r["method"] for r in rows):
        for name in [*index.SETTINGS, "all"]:
            chosen = [r for r in rows if r["method"] == method and name in (r["dataset"], "all")]
            recalls = [r["recall"] for r in chosen]
            low, high = metrics.interval(recalls)
            table.append({"method": method, "dataset": name, "questions": len(chosen),
                          "recall": round(metrics.mean(recalls), 4), "low": round(low, 4), "high": round(high, 4),
                          "mrr": round(metrics.mean([r["first_hit"] for r in chosen]), 4)})
    parts = {part: round(float(np.median([s[part] for s in seconds])), 3) for part in seconds[0]}
    result = {"date": str(date.today()), "split": args.split, "measure": "recall@10 and MRR@10, documents",
              "median_seconds": parts, "table": table, "chosen": search.CHOSEN, "chosen_minus_other": differences(rows)}
    (ROOT / "results" / f"step4_search_{args.split}.json").write_text(json.dumps(result, indent=1) + "\n")

    print(f"\n{'recall@10 / MRR':42}" + "".join(f"{n:>16}" for n in [*index.SETTINGS, "all"]))
    for method in dict.fromkeys(t["method"] for t in table):
        print(f"{method:42}" + "".join(f"{t['recall']:>9.3f} /{t['mrr']:>5.2f}" for t in table if t["method"] == method))
    print("median seconds per part:", parts)


if __name__ == "__main__":
    main()
