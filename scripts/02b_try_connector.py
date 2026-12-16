"""Step 2, the check: add, change and delete one file among 5,000, and see what the search finds.

    .venv/bin/python scripts/02b_try_connector.py     # after 02_connector.py; a few seconds

Uses the enterprise folder and removes its own file at the end. Writes results/step2_connector.json.
"""

import json
import time

from mittelrag import ROOT
from mittelrag.connector import sync
from mittelrag.data import DATA
from mittelrag.index import embedding_search, keyword_search, open_index

FOLDER, PATH = DATA / "share" / "enterprise", "google_drive/travel_costs.md"
QUESTION = "How much does the company refund for one hotel night in Passau?"
POLICY = "Travel costs: hotel nights in Passau\n\nThe company refunds at most {} euro for one hotel night in Passau."


def main():
    index, file = open_index("enterprise"), FOLDER / PATH
    sync(FOLDER, index)
    steps = [("nothing changed", lambda: None),
             ("file added (110 euro)", lambda: file.write_text(POLICY.format(110))),
             ("file changed (140 euro)", lambda: file.write_text(POLICY.format(140))),
             ("file deleted", file.unlink)]
    results = []
    try:
        for step, change in steps:
            change()
            report = sync(FOLDER, index)
            row = {"step": step, "seconds": report["seconds"],
                   **{k: len(report[k]) for k in ("new", "changed", "deleted", "unchanged")},
                   "embedded_passages": report["embedded_passages"]}
            print(f"\n{step}: {row['new']} new, {row['changed']} changed, {row['deleted']} deleted, "
                  f"{row['unchanged']} unchanged, {row['seconds']} s")
            for name, search in {"keyword": keyword_search, "embedding": embedding_search}.items():
                start = time.monotonic()
                hits = search(index, QUESTION, 10)
                row[name] = {"first": hits[0]["path"], "seconds": round(time.monotonic() - start, 3),
                             "file_found": any(h["path"] == PATH for h in hits),
                             "old_text_found": any("110 euro for one hotel" in h["text"] for h in hits)}
                print(f"  {name:9} first result: {hits[0]['title'][:60]!r} -> {hits[0]['text'][-60:]!r}")
            results.append(row)
    finally:
        file.unlink(missing_ok=True)
        sync(FOLDER, index)

    for name in ("keyword", "embedding"):
        added, changed, deleted = (r[name] for r in results[1:])
        assert added["first"] == changed["first"] == PATH, f"{name}: file not found"
        assert not changed["old_text_found"] and not deleted["old_text_found"], f"{name}: old version still found"
        assert not deleted["file_found"], f"{name}: deleted file still found"
    print("\nOK: new text found, old text and deleted file not found.")
    (ROOT / "results" / "step2_connector.json").write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
