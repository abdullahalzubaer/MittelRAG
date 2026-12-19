"""Step 3: label documents, so that the search shows each role only what it may read.

    .venv/bin/python scripts/03_policy_tagging.py               # 100 documents and the demo documents
    .venv/bin/python scripts/03_policy_tagging.py --sample 5000 # all of them, takes hours

Copies the invented demo documents into data/share/enterprise/demo/ and updates the index. Then every document is
labelled in two looks (src/mittelrag/policy.py). The model's answers are kept in runs/03_policy_tagging/answers.jsonl,
so a run that was stopped continues where it was.
"""

import argparse
import json
import random
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from mittelrag import ROOT, index, policy
from mittelrag.connector import UPLOADS, read, sync
from mittelrag.data import DATA, read_jsonl

FOLDER = DATA / "share" / "enterprise"
PARALLEL = 8  # InnKube answered 16 at the same time without an error; it is shared, so we use half
BATCH = 100  # documents; the labels are stored after every batch


def add_demo_documents() -> list[str]:
    docs = json.loads((ROOT / "questions" / "demo_documents.json").read_text())["documents"]
    for doc in docs:
        file = FOLDER / doc["path"]
        file.parent.mkdir(exist_ok=True)
        file.write_text(doc["text"], encoding="utf-8")
    return [d["path"] for d in docs]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", type=int, default=100, help="number of documents besides the demo documents")
    sample = parser.parse_args().sample
    start = time.monotonic()

    demo = add_demo_documents()
    idx = index.open_index("enterprise")
    idx.client.create_payload_index(idx.name, "needs", "keyword")
    report = sync(FOLDER, idx)
    print({k: len(v) if isinstance(v, list) else v for k, v in report.items()}, flush=True)

    # not the files added in the browser: a person decides about their label
    others = sorted(path for path in set(index.documents(idx)) - set(demo) if not path.startswith(UPLOADS))
    random.Random("42-policy").shuffle(others)  # a larger sample contains the smaller one
    if sample >= len(others):  # all of them: those that answer a test question first, so that roles can be tried soon
        correct = {doc for q in read_jsonl(DATA / "enterprise" / "questions.jsonl") for doc in q["gold_docs"]}
        others.sort(key=lambda path: Path(path).stem not in correct)
    docs = [read(FOLDER, path, idx.settings.passage_chars) for path in demo + others[:sample]]

    counts, failed, taken_back = Counter(), 0, 0
    with ThreadPoolExecutor(PARALLEL) as pool:
        for i in range(0, len(docs), BATCH):
            batch = docs[i:i + BATCH]
            texts = [[index.with_title(doc["title"], text) for text in doc["passages"]] for doc in batch]
            for doc, result in zip(batch, policy.tag_documents(texts, policy.MODEL, pool, think_first=False), strict=True):
                index.set_needs(idx, doc["path"], result["needs"])
                counts[" + ".join(result["needs"])] += 1
                failed += sum(row["by"] == "error" for row in result["first"]) + ("error" in result)
                taken_back += len(result["taken_back"])
            print(f"{i + len(batch)}/{len(docs)} documents, {round(time.monotonic() - start)} s", flush=True)

    record = {"date": str(date.today()), "model": policy.MODEL, "prompts": [policy.PROMPT, policy.DOCUMENT_PROMPT],
              "documents": len(docs), "passages": sum(len(doc["passages"]) for doc in docs), "labels": dict(counts),
              "alarms_taken_back": taken_back, "failed": failed,
              "seconds": round(time.monotonic() - start)}
    (policy.KEPT.parent / "record.json").write_text(json.dumps(record, indent=2) + "\n")
    print(record)


if __name__ == "__main__":
    main()
