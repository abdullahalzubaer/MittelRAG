"""Step 3a: which model labels the passages best? Compares the models on the labelled texts.

    .venv/bin/python scripts/03a_compare_taggers.py --split tune    # while improving the rules and the prompt
    .venv/bin/python scripts/03a_compare_taggers.py --split test    # once, for the final comparison

Every text is labelled by the rules and by each model, so that we also see what the rules add.
Writes results/step3_taggers_<split>_<prompt version>.json.
"""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from mittelrag import ROOT, policy
from mittelrag.llm import get_model

MODELS = ["ibm-granite/granite-4.1-3b", "qwen38-27b", "gpt-oss-120b"]
PARALLEL = 8  # requests at the same time per endpoint


def count(texts: list[dict], labels: list[list[str]]) -> dict:
    kinds = [policy.mistake([t["label"]], label) for t, label in zip(texts, labels, strict=True)]
    return {k: kinds.count(k) for k in ("correct", "leak", "wrong group", "too strict")}


def ask_all(texts: list[dict]) -> dict[str, list[dict]]:
    """Every model labels every text. The endpoints work at the same time, each with at most PARALLEL requests."""
    pools = {get_model(m)["endpoint"]: ThreadPoolExecutor(PARALLEL) for m in MODELS}
    jobs = {m: [pools[get_model(m)["endpoint"]].submit(policy.by_model, t["text"], m) for t in texts] for m in MODELS}
    return {m: [job.result() for job in jobs[m]] for m in MODELS}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["tune", "test"], required=True)
    split = parser.parse_args().split
    texts = [t for t in json.loads((ROOT / "questions" / "policy_texts.json").read_text())["texts"]
             if t["split"] == split]

    rules = [policy.by_rules(t["text"]) for t in texts]
    found = [(t, r) for t, r in zip(texts, rules, strict=True) if r]
    out = {"date": str(date.today()), "split": split, "texts": len(texts), "prompt": policy.PROMPT,
           "rules": {"labelled": len(found), "correct": sum([t["label"]] == r["labels"] for t, r in found)}, "models": {}}
    print(f"{len(texts)} texts; rules: {out['rules']}")

    for model, answers in ask_all(texts).items():
        both = [r or a for r, a in zip(rules, answers, strict=True)]
        seconds = sorted(a["seconds"] for a in answers if "seconds" in a)
        out["models"][model] = {
            "model only": count(texts, [a["labels"] for a in answers]),
            "rules, then model": count(texts, [b["labels"] for b in both]),
            "failed": sum(a["reason"].startswith("ERROR") for a in answers),
            "median_seconds": seconds[len(seconds) // 2] if seconds else None,
            "mistakes": [{"id": t["id"], "true": t["label"], "given": b["labels"], "by": b["by"], "reason": b["reason"],
                          "error": policy.mistake([t["label"]], b["labels"])}
                         for t, b in zip(texts, both, strict=True) if [t["label"]] != b["labels"]]}
        row = out["models"][model]
        print(f"\n{model}  (failed {row['failed']}, {row['median_seconds']} s)")
        print("  model only:       ", row["model only"])
        print("  rules, then model:", row["rules, then model"])
        for m in row["mistakes"]:
            print("   ", m["id"], f"{m['true']} -> {m['given']} ({m['error']}): {m['reason']}")
    (ROOT / "results" / f"step3_taggers_{split}_{policy.PROMPT[-2:]}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
