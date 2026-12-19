"""Step 6, part 4: how often does the fast, approximate search of the database miss the document that should be first?

    .venv/bin/python scripts/06d_exact_search.py     # about 1 minute

Found through the two demo questions that failed. Asks the 20 demo questions (and "When is lunch served?") for every role that
may read the document, and the normal validation questions without a role, each with the approximate and with the exact
search. Writes results/step6_exact_search.json.
"""

import json
import time
from datetime import date

from mittelrag import ROOT, index, llm, metrics, policy
from mittelrag.data import DATA, read_jsonl

DEPTH = 50


def main():
    idx = index.open_index("enterprise")
    docs = json.loads((ROOT / "questions" / "demo_documents.json").read_text())["documents"]
    lunch = next(d for d in docs if d["path"] == "demo/canteen_hours.md") | {"question": "When is lunch served?"}
    cases = [(d["question"], [d["path"]], role, d["language"]) for d in [*docs, lunch] for role in policy.ROLES
             if policy.may_read(role, d["needs"])]
    cases += [(q["question"], q["gold_docs"], None, "normal") for q in read_jsonl(DATA / "enterprise" / "questions.jsonl")
              if q["split"] == "tune" and q["answerable"]]
    texts = list(dict.fromkeys(q for q, *_ in cases))
    vectors = dict(zip(texts, llm.embed(idx.settings.embedding_model, [index.QUERY.format(t) for t in texts]), strict=True))
    table, missed = [], []
    for kind in ("de", "en", "normal"):
        part, row = [c for c in cases if c[3] == kind], {}
        for way, exact in (("approximate", False), ("exact", True)):
            found, start = [], time.monotonic()
            for question, gold, role, _ in part:
                paths = [h["path"] for h in index.nearest(idx, vectors[question], DEPTH, role, exact=exact)]
                found.append(metrics.mean([any(g in p for p in paths) for g in gold]))
                if kind != "normal" and not found[-1]:
                    missed.append([way, question, role])
            row |= {way: round(metrics.mean(found), 4), f"{way}_ms": round(1000 * (time.monotonic() - start) / len(part), 1)}
        table.append({"questions": {"de": "demo, German document", "en": "demo, English document"}.get(kind, kind), "cases": len(part), **row})
        print(table[-1])
    print(*missed, sep="\n")
    (ROOT / "results" / "step6_exact_search.json").write_text(json.dumps(
        {"date": str(date.today()), "depth": DEPTH, "table": table, "missed": missed}, indent=1) + "\n")


if __name__ == "__main__":
    main()
