"""Step 2: bring the search index up to date with a folder of documents.

    docker compose up -d qdrant                              # starts the database (Qdrant)
    .venv/bin/python scripts/02_connector.py                 # all three datasets; the first run takes the longest
    .venv/bin/python scripts/02_connector.py german          # only one
    .venv/bin/python scripts/02_connector.py german --force  # also if more than half of the files are gone

The folder data/share/<dataset>/ stands in for a company's shared drive. The first run fills it with the documents of
step 1, one file each. After that, change files there and run again: only the differences are processed. New and changed
enterprise files are also labelled, because only labelled documents can be found in the app.
Exit code 1 if a file could not be read or labelled.
"""

import argparse
import json
import sys
from dataclasses import asdict
from datetime import datetime, timezone

from mittelrag import ROOT
from mittelrag.connector import label, sync
from mittelrag.data import DATA, read_jsonl
from mittelrag.index import SETTINGS, open_index

LABELLED = {"enterprise"}  # the only dataset with roles


def fill_share(name: str):
    """Write each document as data/share/<dataset>/<source>/<document id>.md, with the title in the first line."""
    folder = DATA / "share" / name
    if folder.exists():
        return
    part = DATA / "share" / f"{name}.part"  # renamed when complete, so a broken run leaves no half-filled folder
    for doc in read_jsonl(DATA / name / "docs.jsonl"):
        file = part / doc["source"] / f"{doc['id']}.md"
        file.parent.mkdir(parents=True, exist_ok=True)
        text = doc["text"] if doc["text"].startswith(doc["title"]) else f"{doc['title']}\n\n{doc['text']}"
        file.write_text(text, encoding="utf-8")
    part.rename(folder)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("datasets", nargs="*", help="enterprise, wix, german (default: all)")
    parser.add_argument("--force", action="store_true", help="delete even if more than half of the files are gone")
    args = parser.parse_args()
    if unknown := set(args.datasets) - set(SETTINGS):
        parser.error(f"unknown dataset: {', '.join(unknown)}")
    failed = False
    for name in args.datasets or SETTINGS:
        fill_share(name)
        idx = open_index(name)
        report = sync(DATA / "share" / name, idx, args.force)
        counts = {k: len(v) if isinstance(v, list) else v for k, v in report.items()}
        print(name, counts, flush=True)
        for path in report["failed"]:
            print("  could not be read:", path)
        failed |= bool(report["failed"])
        if name in LABELLED:
            labels = label(DATA / "share" / name, idx)
            for path, needs in labels["labelled"].items():
                print(f"  label {' + '.join(needs)}: {path}")
            for path in labels["failed"]:
                print("  could not be labelled, stays hidden:", path)
            if labels["left"]:
                print(f"  {len(labels['left'])} documents have no label and are hidden: run scripts/03_policy_tagging.py")
            failed |= bool(labels["failed"])
        if counts["new"] or counts["changed"] or counts["deleted"]:
            now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M%SZ")
            folder = ROOT / "runs" / "02_connector" / f"{now}_{name}"
            folder.mkdir(parents=True)
            record = {"dataset": name, "date": now, **asdict(SETTINGS[name]), **counts}
            (folder / "record.json").write_text(json.dumps(record, indent=2) + "\n")
    sys.exit(failed)


if __name__ == "__main__":
    main()
