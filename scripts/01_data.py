"""Step 1: download three public datasets and build one common format for documents and questions.

    .venv/bin/python scripts/01_data.py        # about 3 minutes and 9 GB memory, plus 1.4 GB download the first time

Writes data/<dataset>/docs.jsonl, data/<dataset>/questions.jsonl and data/manifest.json (versions, counts, checksums).
Datasets: enterprise (EnterpriseRAG-Bench, 5,000 documents), wix (WixQA, real questions), german (GermanRAG).
"""

import hashlib
import json
import random

import bm25s
import pandas as pd
import Stemmer

from mittelrag import ROOT
from mittelrag.data import DATA, SOURCES, download, german_passages, read_jsonl

SEED = 42
TUNE_SHARE = 0.3  # questions for choosing prompts and settings; the rest is only for the final comparison

# EnterpriseRAG-Bench: 200 of 500 questions, mostly from types where keyword search does not already find everything
ENTERPRISE_TYPES = {"semantic": 60, "project_related": 40, "basic": 25, "completeness": 20, "conflicting_info": 20,
                    "info_not_found": 20, "constrained": 15}
ENTERPRISE_DOCS = 5000
NEIGHBOURS = 8  # similar documents added per correct document
GERMAN_ANSWERABLE, GERMAN_UNANSWERABLE = 150, 50
CHECKED = ROOT / "questions" / "german_unanswerable.json"  # from scripts/01b_check_unanswerable.py


def question(qid, kind, text, answer, gold_docs, facts=(), answerable=True) -> dict:
    return {"id": qid, "type": kind, "question": text, "answer": answer, "facts": list(facts),
            "gold_docs": list(dict.fromkeys(gold_docs)), "answerable": answerable}


def enterprise(rng: random.Random) -> tuple[list[dict], list[dict]]:
    """200 questions, their documents, documents similar to those, and random ones up to 5,000."""
    q_path, d_path = download("enterprise")
    table = pd.read_parquet(q_path)
    questions = []
    for kind, n in ENTERPRISE_TYPES.items():
        rows = table[table.question_type == kind].sort_values("question_id").to_dict("records")
        for r in rng.sample(rows, n):
            questions.append(question(r["question_id"], kind, r["question"], r["gold_answer"],
                                      r["expected_doc_ids"], r["answer_facts"], kind != "info_not_found"))

    docs = pd.read_parquet(d_path).drop_duplicates("doc_id")
    docs = docs[docs.content.str.strip() != ""].reset_index(drop=True)
    row_of = {doc_id: i for i, doc_id in enumerate(docs.doc_id)}
    gold = sorted({row_of[d] for q in questions for d in q["gold_docs"]})

    # Similar documents make the search realistic: with random ones only, keyword search finds nearly everything.
    # They are chosen by similarity to the correct document, not to the question, so keyword search is not
    # put at a disadvantage. Questions without an answer have no correct document: there, by the question.
    stemmer = Stemmer.Stemmer("english")

    def tokens(texts):
        return bm25s.tokenize(texts, stopwords="en", stemmer=stemmer, show_progress=False)

    index = bm25s.BM25()
    index.index(tokens((docs.title.fillna("") + " " + docs.content.str[:1500]).tolist()), show_progress=False)
    seeds = [f"{docs.title[i]} {docs.content[i][:500]}" for i in gold]
    seeds += [q["question"] for q in questions if not q["answerable"]]
    hits = index.retrieve(tokens(seeds), k=NEIGHBOURS, show_progress=False).documents
    chosen = set(gold) | {int(i) for row in hits for i in row}
    print(f"enterprise: {len(gold)} correct documents, {len(chosen) - len(gold)} similar ones, rest random")
    while len(chosen) < ENTERPRISE_DOCS:
        chosen.add(rng.randrange(len(docs)))
    rows = docs.loc[sorted(chosen)]
    return [{"id": r.doc_id, "source": r.source_type, "title": r.title or "", "text": r.content}
            for r in rows.itertuples()], questions


def wix(rng: random.Random) -> tuple[list[dict], list[dict]]:
    """All 200 expert-written questions and all articles."""
    q_path, d_path = download("wix")
    questions = [question(f"wix_{i:03d}", "multi_article" if len(r["article_ids"]) > 1 else "single_article",
                          r["question"], r["answer"], r["article_ids"]) for i, r in enumerate(read_jsonl(q_path))]
    docs = [{"id": r["id"], "source": r["article_type"], "title": r["title"], "text": r["contents"]}
            for r in read_jsonl(d_path)]
    return docs, questions


def german(rng: random.Random) -> tuple[list[dict], list[dict]]:
    """200 questions over all passages. For 50 of them the correct passage is removed, so no answer remains.

    GermanRAG's own unanswerable questions cannot be used here: almost all of them are answered by another passage
    of the dataset, which a search over all passages would find. Removing the correct passage is often not enough
    either, so only questions are used that two LLMs found unanswerable (01b_check_unanswerable.py).
    """
    passages, correct = german_passages()
    candidates = json.loads(CHECKED.read_text())["candidates"]
    unanswerable = [c["question"] for c in candidates if not any(c["answerable"].values())][:GERMAN_UNANSWERABLE]
    assert len(unanswerable) == GERMAN_UNANSWERABLE, "not enough checked questions: raise CANDIDATES in 01b"
    answerable = rng.sample(sorted(set(correct) - {c["question"] for c in candidates}), GERMAN_ANSWERABLE)
    questions = [question(f"ger_{i:03d}", "answerable", q, correct[q]["answer"], [correct[q]["passage"]])
                 for i, q in enumerate(answerable)]
    questions += [question(f"ger_{i:03d}", "passage_removed", q,
                           "Mit den gegebenen Informationen ist diese Frage nicht zu beantworten.", [],
                           answerable=False) for i, q in enumerate(unanswerable, GERMAN_ANSWERABLE)]
    removed = {correct[q]["passage"] for q in unanswerable}
    docs = [{"id": i, "source": "wikipedia", "title": text.split("\n")[0], "text": text}
            for i, text in passages.items() if i not in removed]
    return docs, questions


def split(questions: list[dict], rng: random.Random):
    """Mark 30 % of each question type as `tune`, the rest as `test`."""
    for kind in sorted({q["type"] for q in questions}):
        group = [q for q in questions if q["type"] == kind]
        tune = {q["id"] for q in rng.sample(group, round(len(group) * TUNE_SHARE))}
        for q in group:
            q["split"] = "tune" if q["id"] in tune else "test"


def write(path, rows: list[dict]) -> str:
    """Write JSON lines; returns the checksum."""
    text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return hashlib.sha256(text.encode()).hexdigest()


def words(docs: list[dict]) -> dict:
    """Words per document: mean and standard deviation."""
    counts = pd.Series([len(d["text"].split()) for d in docs])
    return {"mean": round(counts.mean(), 1), "sd": round(counts.std(), 1)}


def main():
    manifest = {"seed": SEED, "datasets": {}}
    for name, build in {"enterprise": enterprise, "wix": wix, "german": german}.items():
        rng = random.Random(f"{SEED}-{name}")  # own random numbers per dataset: changing one does not change others
        docs, questions = build(rng)
        split(questions, rng)
        types = pd.Series([q["type"] for q in questions]).value_counts().to_dict()
        manifest["datasets"][name] = {
            "repo": SOURCES[name][0], "revision": SOURCES[name][1], "docs": len(docs), "words_per_doc": words(docs),
            "questions": len(questions),
            "tune": sum(q["split"] == "tune" for q in questions), "test": sum(q["split"] == "test" for q in questions),
            "unanswerable": sum(not q["answerable"] for q in questions), "types": types,
            "docs_sha256": write(DATA / name / "docs.jsonl", docs),
            "questions_sha256": write(DATA / name / "questions.jsonl", questions)}
        print(name, {k: v for k, v in manifest["datasets"][name].items() if "sha" not in k})
    (DATA / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
