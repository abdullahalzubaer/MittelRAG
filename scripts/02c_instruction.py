"""Step 2, a finding: how much does the instruction in front of the question change the search by meaning?

    .venv/bin/python scripts/02c_instruction.py     # after 02_connector.py; about 1 minute

Uses the tune questions that have an answer. Recall@10: share of the correct documents among the first 10 documents.
Keyword search needs no instruction and is the comparison. Writes results/step2_instruction.json.
"""

import json
from pathlib import Path

from mittelrag import ROOT, index
from mittelrag.data import DATA, read_jsonl

VARIANTS = {"own words": "Instruct: Given a question, retrieve passages that answer the question\nQuery: {}",
            "no instruction": "{}",
            "from the documentation": index.QUERY}


def recall(search, idx, questions) -> float:
    shares = []
    for q in questions:
        paths = dict.fromkeys(Path(hit["path"]).stem for hit in search(idx, q["question"], 100))
        shares.append(len(set(list(paths)[:10]) & set(q["gold_docs"])) / len(q["gold_docs"]))
    return round(sum(shares) / len(shares), 3)


def main():
    results = []
    for name in index.SETTINGS:
        idx = index.open_index(name)
        questions = [q for q in read_jsonl(DATA / name / "questions.jsonl") if q["split"] == "tune" and q["answerable"]]
        row = {"dataset": name, "documents": len(index.documents(idx)), "passages": idx.client.count(name).count,
               "questions": len(questions), "keyword search": recall(index.keyword_search, idx, questions)}
        for variant, text in VARIANTS.items():
            index.QUERY = text
            row[variant] = recall(index.embedding_search, idx, questions)
        results.append(row)
        print(row, flush=True)
    (ROOT / "results" / "step2_instruction.json").write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
