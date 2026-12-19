"""Step 6, part 3: does a search with the translated question find documents in the other language? (search only)

    .venv/bin/python scripts/06c_language_search.py     # about 2 minutes; validation questions only

Three ways: the search as it is; the question and its translation searched, the results sorted with the question; the same,
but the better of two reranker scores counts (question, translation). Two checks: the difficult language questions, and the
normal validation questions, which must not get worse. Writes results/step6_language_search.json.
"""

import importlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from mittelrag import ROOT, answer, index, metrics, search
from mittelrag.data import DATA, read_jsonl

WAYS = ["question only", "with translation", "with translation, better score"]
PARALLEL = 4


def key(p: dict) -> tuple:
    return p["path"], p["position"]


def three_ways(idx: index.Index, question: str) -> tuple[str, dict[str, list[str]]]:
    """The translation and, for every way, the documents of the best passages."""
    translation, d = answer.translated(question), answer.DEPTH
    lists = [look(idx, text, d) for text in (question, translation) for look in (index.keyword_search, index.embedding_search)]
    both = search.merge(*lists)
    with_question, with_translation = search.rerank(question, both, d)[:d], search.rerank(translation, both, d)[:d]
    best = {key(p): max(p["score"], q["score"]) for p in with_question for q in with_translation if key(p) == key(q)}
    ways = [search.rerank(question, search.merge(*lists[:2]), d), with_question,
            sorted(with_question, key=lambda p: -best[key(p)])]
    return translation, {w: [p["path"] for p in found[:answer.PASSAGES]] for w, found in zip(WAYS, ways, strict=True)}


def main():
    copy = importlib.import_module("06b_difficult").open_copy()
    difficult = [q for q in json.loads((ROOT / "questions" / "difficult.json").read_text())["questions"]
                 if q["split"] == "tune" and q["use"] and q["kind"] in ("german document", "german question")]
    demo = [d for d in json.loads((ROOT / "questions" / "demo_documents.json").read_text())["documents"] if d["language"] == "de"]
    jobs = [(q["kind"], copy, q["question"], q["gold_docs"]) for q in difficult] + \
        [("demo, german document", copy, d["question"], [d["path"]]) for d in demo]
    for name in index.SETTINGS:
        idx = index.open_index(name)
        jobs += [(f"normal, {name}", idx, q["question"], q["gold_docs"]) for q in read_jsonl(DATA / name / "questions.jsonl")
                 if q["split"] == "tune" and q["answerable"]]

    def one(job):
        kind, idx, question, gold = job
        translation, found = three_ways(idx, question)
        return {"kind": kind, "question": question, "translation": translation,
                "found": {w: metrics.mean([any(g in p for p in found[w]) for g in gold]) for w in WAYS}}

    with ThreadPoolExecutor(PARALLEL) as pool:
        rows = list(pool.map(one, jobs))
    table = []
    for kind in dict.fromkeys(r["kind"] for r in rows):
        part = [r["found"] for r in rows if r["kind"] == kind]
        table.append({"kind": kind, "questions": len(part), **{w: round(metrics.mean([f[w] for f in part]), 4) for w in WAYS}})
        print(table[-1])
    for r in rows:
        if not r["kind"].startswith("normal") and min(r["found"].values()) < 1:
            print(r["kind"], "|", r["question"][:100], "|", r["translation"][:100], "|", list(r["found"].values()))
    normal = [r["found"] for r in rows if r["kind"].startswith("normal")]
    change = {w: [f[w] - f[WAYS[0]] for f in normal] for w in WAYS[1:]}
    out = {"date": str(date.today()), "split": "tune", "table": table,
           "normal_change": {w: [round(metrics.mean(c), 4), *(round(x, 4) for x in metrics.interval(c))] for w, c in change.items()}}
    print(out["normal_change"])
    (ROOT / "results" / "step6_language_search.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
