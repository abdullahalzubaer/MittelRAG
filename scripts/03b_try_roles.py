"""Step 3, the check: four roles ask the same questions. Who finds which demo document?

    .venv/bin/python scripts/03b_try_roles.py     # after 03_policy_tagging.py; a few seconds

Compares the labels of the 20 demo documents with the correct ones, and checks for every role that nothing is found
that it may not read. Writes results/step3_roles.json.
"""

import json
from pathlib import Path

from mittelrag import ROOT, index, policy


def main():
    idx = index.open_index("enterprise")
    docs = json.loads((ROOT / "questions" / "demo_documents.json").read_text())["documents"]
    rows, problems = [], []
    print(f"{'document':28} {'correct label':24} {'given label':24} " + " ".join(f"{r:>18}" for r in policy.ROLES))
    for doc in docs:
        point = idx.client.scroll(idx.name, scroll_filter={"must": [{"key": "path", "match": {"value": doc["path"]}}]},
                                  limit=1)[0][0]
        row = {"path": doc["path"], "question": doc["question"], "correct": doc["needs"],
               "given": point.payload.get("needs", []), "found_by": []}
        for role in policy.ROLES:
            hits = index.embedding_search(idx, doc["question"], 10, role) + \
                index.keyword_search(idx, doc["question"], 10, role)
            problems += [f"{role} found {h['path']}" for h in hits if not policy.may_read(role, h["needs"])]
            if doc["path"] in {h["path"] for h in hits}:
                row["found_by"].append(role)
        rows.append(row)
        print(f"{Path(doc['path']).stem:28} {' + '.join(doc['needs']):24} {' + '.join(row['given']):24} "
              + " ".join(f"{'found' if r in row['found_by'] else '-':>18}" for r in policy.ROLES))
    (ROOT / "results" / "step3_roles.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n")
    print("\nForbidden documents found:", problems or "none")
    assert not problems


if __name__ == "__main__":
    main()
