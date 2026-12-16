"""Checks on the built data. Skipped if scripts/01_data.py has not been run."""

import hashlib
import json

import pytest

from mittelrag import ROOT

DATA = ROOT / "data"
DATASETS = ["enterprise", "wix", "german"]
pytestmark = pytest.mark.skipif(not (DATA / "german" / "docs.jsonl").exists(), reason="data not built")


def load(name, part):
    return [json.loads(line) for line in (DATA / name / f"{part}.jsonl").read_text().splitlines()]


@pytest.mark.parametrize("name", DATASETS)
def test_questions_fit_documents(name):
    ids = [d["id"] for d in load(name, "docs")]
    assert len(ids) == len(set(ids))
    questions = load(name, "questions")
    assert len({q["id"] for q in questions}) == len(questions)
    for q in questions:
        assert set(q["gold_docs"]) <= set(ids)               # every correct document can be found
        assert bool(q["gold_docs"]) == q["answerable"]       # and only answerable questions have one


@pytest.mark.parametrize("name", DATASETS)
def test_tune_and_test_do_not_overlap(name):
    questions = load(name, "questions")
    tune = {q["question"] for q in questions if q["split"] == "tune"}
    test = {q["question"] for q in questions if q["split"] == "test"}
    assert tune and test and not tune & test


def test_removed_german_passages_are_gone():
    raw = [json.loads(line) for line in (DATA / "raw" / "german" / "germanrag.jsonl").read_text().splitlines()]
    correct = {r["question"]: r["contexts"][r["positive_ctx_idx"]] for r in raw if r["positive_ctx_idx"] >= 0}
    texts = {d["text"] for d in load("german", "docs")}
    for q in load("german", "questions"):
        assert (correct[q["question"]] in texts) == q["answerable"]


@pytest.mark.parametrize("name", DATASETS)
def test_files_match_manifest(name):
    entry = json.loads((DATA / "manifest.json").read_text())["datasets"][name]
    for part in ("docs", "questions"):
        assert hashlib.sha256((DATA / name / f"{part}.jsonl").read_bytes()).hexdigest() == entry[f"{part}_sha256"]
