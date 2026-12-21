"""Step 5a, part 1: can a language model judge whether an answer is supported by the passages?

    .venv/bin/python scripts/05a_judge_supported.py --split tune     # choose the two judges here
    .venv/bin/python scripts/05a_judge_supported.py --split test     # once, for the report
    .venv/bin/python scripts/05a_judge_supported.py --split test --reference   # two closed models, paid; changes no choice

Three models evaluate answers from RAGTruth that have human annotations; similarity with a threshold is the baseline.

The rule, fixed before the first run:
1. Measure: balanced agreement, the mean of the agreement on supported and on unsupported answers. A judge that always
   says "supported" gets 50 %.
2. The best model on the validation answers is the main judge, the second best the second judge. Qwen is tried with and
   without reasoning (added after a first try with 12 answers); only its better version counts.
3. Less than 2 points apart counts as equal; then the faster one is better.
4. If the main judge is not better than the baseline, stop and discuss.
After the first validation run all judges raised too many false alarms, so the prompt was changed once (v2, the same for
all); the rule is applied to the run with v2. Results with v1: results/step5a_supported_tune_v1.json.

Every reply is saved at once in runs/05a_judge/supported_<split>.jsonl, so a stopped run continues where it was.
Writes results/step5a_supported_<split>.json.
"""

import argparse
import json
import random
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date

import numpy as np

from mittelrag import ROOT, judge, metrics
from mittelrag.data import ragtruth_answers, read_jsonl

RUNS = ROOT / "runs" / "05a_judge"
PER_MARK = 75  # supported and unsupported answers each; the test part has only 150 questions
PARALLEL = 8  # requests per judge at the same time
SEED = 42


def sample(split: str) -> list[dict]:
    """75 supported and 75 unsupported answers, each to another question. Validation comes from RAGTruth's training
    part, test from its test part, so no question is in both."""
    rng = random.Random(SEED)
    rows = [a for a in ragtruth_answers() if a["part"] == {"tune": "train", "test": "test"}[split]]
    rng.shuffle(rows)
    chosen, used = [], set()
    for wanted in (False, True):  # unsupported first: fewer questions have such an answer
        count = 0
        for a in rows:
            if a["supported"] == wanted and a["question_id"] not in used and count < PER_MARK:
                chosen.append(a)
                used.add(a["question_id"])
                count += 1
        assert count == PER_MARK
    return chosen


def collect(split: str, answers: list[dict], judges: list[str]) -> dict:
    """{(method, answer id): reply} for the judges and the baseline. Replies that are already saved are reused."""
    RUNS.mkdir(parents=True, exist_ok=True)
    file = RUNS / f"supported_{split}.jsonl"
    done = {(r["method"], r["id"]): r for r in (read_jsonl(file) if file.exists() else [])
            if r["prompt"] in (judge.SUPPORTED_PROMPT, None)}

    def one(method, a):
        if method == "similarity":
            return {"scores": judge.similarity_supported(a["passages"], a["answer"]), "prompt": None}
        reply = judge.supported(method, a["question"], a["passages"], a["answer"])
        return reply | {"prompt": judge.SUPPORTED_PROMPT}

    start, pools = time.monotonic(), {m: ThreadPoolExecutor(PARALLEL) for m in [*judges, "similarity"]}
    jobs = {pools[m].submit(one, m, a): (m, a["id"]) for m in pools for a in answers if (m, a["id"]) not in done}
    with open(file, "a") as f:
        for n, job in enumerate(as_completed(jobs), 1):
            method, answer_id = jobs[job]
            done[method, answer_id] = {"method": method, "id": answer_id, **job.result()}
            f.write(json.dumps(done[method, answer_id]) + "\n")
            f.flush()
            if n % 50 == 0:
                left = {m: sum((m, a["id"]) not in done for a in answers) for m in pools}
                print(f"{n}/{len(jobs)}, {round(time.monotonic() - start)} s, still open: {left}", flush=True)
    return done


def balanced(human: list[bool], marks: list[bool | None]) -> dict:
    """An unreadable reply (None) counts as a wrong mark."""
    agree = {h: [float(m == h) for x, m in zip(human, marks, strict=True) if x == h] for h in (True, False)}
    rng = random.Random(SEED)
    draws = sorted(np.mean([metrics.mean(rng.choices(agree[h], k=len(agree[h]))) for h in agree]) for _ in range(2000))
    return {"agreement": round((metrics.mean(agree[True]) + metrics.mean(agree[False])) / 2, 4),
            "low": round(float(draws[50]), 4), "high": round(float(draws[1949]), 4),
            "errors_found": round(metrics.mean(agree[False]), 4),  # share of the unsupported answers
            "false_alarms": round(1 - metrics.mean(agree[True]), 4),  # share of the supported answers
            "unreadable": marks.count(None)}


def together(human: list[bool], first: list[bool | None], second: list[bool | None]) -> dict:
    """Both judges together, as in the results: a mark counts only where the two agree; the other answers are uncertain."""
    agreed = [i for i, (x, y) in enumerate(zip(first, second, strict=True)) if x == y and x is not None]
    pairs = [(human[i], first[i]) for i in agreed]

    def kappa(rows):
        count = [sum(1 for h, m in rows if (h, m) == want) for want in ((True, True), (True, False), (False, True), (False, False))]
        return metrics.kappa(*count)
    rng = random.Random(SEED)
    draws = sorted(kappa(rng.choices(pairs, k=len(pairs))) for _ in range(2000))
    return {"judged": len(agreed), "uncertain": len(human) - len(agreed), **balanced([h for h, _ in pairs], [m for _, m in pairs]),
            "kappa": round(kappa(pairs), 4), "kappa_low": round(draws[50], 4), "kappa_high": round(draws[1949], 4)}


def best_threshold(human: list[bool], scores: list[float]) -> float:
    return max(sorted(set(scores)), key=lambda t: balanced_fast(human, scores, t))


def balanced_fast(human: list[bool], scores: list[float], threshold: float) -> float:
    h, m = np.array(human), np.array(scores) >= threshold
    return (m[h].mean() + (~m[~h]).mean()) / 2


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["tune", "test"], required=True)
    parser.add_argument("--only", type=int, help="first try with a few answers of each kind; writes no results")
    parser.add_argument("--reference", action="store_true", help="also the two closed models")
    args = parser.parse_args()
    judges = [*judge.JUDGES, *(judge.REFERENCE if args.reference else {})]
    answers = sample(args.split)
    if args.only:
        answers = answers[:args.only] + answers[-args.only:]
    human = [a["supported"] for a in answers]

    done = collect(args.split, answers, judges)
    replies = {name: [done[name, a["id"]] for a in answers] for name in judges}
    scores = [done["similarity", a["id"]]["scores"] for a in answers]

    table, marks = [], {name: [r["mark"] for r in replies[name]] for name in judges}
    for name in judges:
        table.append({"judge": name, **balanced(human, marks[name]),
                      "median_seconds": round(float(np.median([r["seconds"] for r in replies[name]])), 1)})
    old = ROOT / "results" / "step5a_supported_tune.json"
    for name in scores[0]:  # the threshold is chosen on the validation answers, like the judges
        values = [s[name] for s in scores]
        threshold = (best_threshold(human, values) if args.split == "tune" else
                     next(r["threshold"] for r in json.loads(old.read_text())["table"] if r["judge"] == name))
        marks[name] = [v >= threshold for v in values]
        table.append({"judge": name, **balanced(human, marks[name]), "threshold": threshold})

    for r in sorted(table, key=lambda r: -r["agreement"]):
        print(f"{r['judge']:38} agreement {r['agreement']:.3f} [{r['low']:.3f}, {r['high']:.3f}]  "
              f"errors found {r['errors_found']:.2f}  false alarms {r['false_alarms']:.2f}  "
              f"unreadable {r['unreadable']}  {r.get('median_seconds', '')}")
    if args.only:
        return
    minus = []
    for name, values in marks.items():
        if name != judge.MAIN:  # answer by answer; both kinds of answers are equally many, so the mean is balanced
            change = [float(a == h) - float(b == h) for a, b, h in zip(marks[judge.MAIN], values, human, strict=True)]
            low, high = metrics.interval(change)
            minus.append({"than": name, "agreement": round(metrics.mean(change), 4), "low": round(low, 4),
                          "high": round(high, 4)})
    result = {"date": str(date.today()), "split": args.split, "prompt": judge.SUPPORTED_PROMPT, "answers": len(answers),
              "measure": "balanced agreement with human marks (RAGTruth, question answering)", "table": table,
              "reference_usd": round(sum(r.get("cost") or 0 for name in judges for r in replies[name]), 2),
              "main": judge.MAIN, "second": judge.SECOND, "main_minus_other": minus,
              "together": together(human, marks[judge.MAIN], marks[judge.SECOND])}
    (ROOT / "results" / f"step5a_supported_{args.split}.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
