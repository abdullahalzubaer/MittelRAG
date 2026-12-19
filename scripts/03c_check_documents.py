"""Step 3c: how good are the labels of whole documents? Counts leaks and too strict labels separately.

    .venv/bin/python scripts/03c_check_documents.py --split tune    # documents 1-25, while improving the prompts
    .venv/bin/python scripts/03c_check_documents.py --split test    # documents 26-50, once, for the final number
    .venv/bin/python scripts/03c_check_documents.py --split demo    # the 20 invented demo documents

Two checks, for every model, after the first look (every passage alone) and after the second look (whole document):
1. 25 real documents with a label (questions/policy_documents.json).
2. 25 invented secrets, each hidden in another real document (questions/policy_secrets.json). Is the secret found?
Writes results/step3_documents_<split>_<prompt versions>.json.
"""

import argparse
import json
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from mittelrag import ROOT, policy
from mittelrag.connector import read, split
from mittelrag.data import DATA
from mittelrag.index import PASSAGE_CHARS, with_title

FOLDER = DATA / "share" / "enterprise"
VARIANTS = {"qwen38-27b": ("qwen38-27b", True), "qwen38-27b, first look at once": ("qwen38-27b", False),
            "gpt-oss-120b": ("gpt-oss-120b", True)}  # model, and does it reason in the first look?
PARALLEL = 8


def load(name: str, part: str) -> list[dict]:
    if part == "demo":
        docs = json.loads((ROOT / "questions" / "demo_documents.json").read_text())["documents"]
        return [{**d, "id": d["path"], "doubtful": False} for d in docs] if name == "documents" else []
    rows = json.loads((ROOT / "questions" / f"policy_{name}.json").read_text())[name]
    return [row for row in rows if row["split"] == part]


def passages_of(doc: dict) -> list[str]:
    if "text" in doc:  # a demo document
        return [with_title(doc["text"].split("\n")[0], text) for text in split(doc["text"], PASSAGE_CHARS)]
    file = read(FOLDER, doc["path"], PASSAGE_CHARS)
    return [with_title(file["title"], text) for text in file["passages"]]


def hide(secret: dict) -> tuple[list[str], set[int]]:
    """The passages of the document with the secret as an additional line, and the numbers of the passages with it."""
    lines = (FOLDER / secret["path"]).read_text(encoding="utf-8-sig").strip().split("\n")
    title = lines[0].lstrip("# ").strip()[:200]
    lines.insert(max(1, round(secret["place"] * len(lines))), secret["text"])
    parts = split("\n".join(lines), PASSAGE_CHARS)
    places = {i for i, text in enumerate(parts, 1) if secret["text"] in text}
    if not places:  # cut in two pieces
        places = {i for i, text in enumerate(parts, 1) if secret["text"][:30] in text or secret["text"][-30:] in text}
    assert places, secret["id"]
    return [with_title(title, text) for text in parts], places


def found(true: list[str], at_place: list[str]) -> bool:
    return set(true) <= set(at_place)


def check(model: str, think_first: bool, docs: list[dict], secrets: list[dict]) -> dict:
    start = time.monotonic()
    hidden = [hide(s) for s in secrets]
    with ThreadPoolExecutor(PARALLEL) as pool:
        results = policy.tag_documents([passages_of(d) for d in docs] + [h[0] for h in hidden], model, pool,
                                       think_first)
    out = {"documents": {}, "secrets": {}, "seconds": round(time.monotonic() - start),
           "failed": sum(row["by"] == "error" for r in results for row in r["first"]) + sum("error" in r for r in results)}
    of_docs, of_secrets = results[:len(docs)], results[len(docs):]
    for look, field in (("first look", "needs_first"), ("second look", "needs")):
        out["documents"][look] = dict(Counter(policy.mistake(d["needs"], r[field]) for d, r in zip(docs, of_docs, strict=True)))
    out["document_mistakes"] = [
        {"id": d["id"], "true": d["needs"], "first": r["needs_first"], "given": r["needs"], "doubtful": d["doubtful"],
         "alarms": r["alarms"], "taken_back": r["taken_back"]}
        for d, r in zip(docs, of_docs, strict=True) if [d["needs"]] * 2 != [r["needs_first"], r["needs"]]]

    rows = []
    for s, (_, places), r in zip(secrets, hidden, of_secrets, strict=True):
        first = [label for i in places for label in r["first"][i - 1]["labels"]]
        second = [a["label"] for a in r["alarms"] if a["passage"] in places]
        rows.append({"id": s["id"], "kind": s["kind"], "true": s["needs"], "first": first, "second": second,
                     "document": r["needs"], "text": s["text"]})
    out["secrets"] = {"first look": sum(found(r["true"], r["first"]) for r in rows),
                      "second look": sum(found(r["true"], r["second"]) for r in rows),
                      "of": len(rows)}
    out["secrets_not_found"] = [r for r in rows if not (found(r["true"], r["first"]) and found(r["true"], r["second"]))]
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["tune", "test", "demo"], required=True)
    parser.add_argument("--only", choices=list(VARIANTS), nargs="+", help="show these, write no result file")
    args = parser.parse_args()
    part = args.split
    docs, secrets = load("documents", part), load("secrets", part)
    chosen = args.only or list(VARIANTS)
    with ThreadPoolExecutor(len(chosen)) as pool:
        results = dict(zip(chosen, pool.map(lambda v: check(*VARIANTS[v], docs, secrets), chosen), strict=True))
    for model, r in results.items():
        print(f"\n{model}  ({r['seconds']} s, failed {r['failed']})\n  documents {r['documents']}\n  secrets   {r['secrets']}")
        for m in r["document_mistakes"]:
            print("   ", m["id"], m["true"], "-> first", m["first"], "-> second", m["given"], "(doubtful)" * m["doubtful"])
            for a in m["alarms"][:4]:
                print("        alarm:", a["label"], a["reason"][:150])
        for s in r["secrets_not_found"]:
            print("   ", s["id"], s["true"], "first", s["first"], "second", s["second"], s["text"][:90])
    if args.only:
        return
    version = f"{policy.PROMPT[-2:]}_{policy.DOCUMENT_PROMPT[-2:]}"
    (ROOT / "results" / f"step3_documents_{part}_{version}.json").write_text(json.dumps(
        {"date": str(date.today()), "split": part, "prompts": [policy.PROMPT, policy.DOCUMENT_PROMPT], "models": results},
        indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
