"""Step 5b, part 2: two judges evaluate the answers of 05b_answers.py, and the rule below chooses the language model.

    .venv/bin/python scripts/05b_judge.py --split tune     # all six models; choose here
    .venv/bin/python scripts/05b_judge.py --split test     # all six models, once; changes no choice

The rule, fixed before the first evaluation:
1. Each question gives a model points:
   +1  right: both judges call the answer correct, or the model says "I don't know" and there is no answer
    0  uncertain (the judges disagree or a reply is unreadable), or "I don't know" although there is an answer
   -1  wrong: both judges call the answer not correct, or the model answers a question that has no answer
   In a company a wrong answer is worse than none, so it costs a point. The benchmark CRAG (2024) counts this way too.
2. The model with the highest mean on the validation questions is chosen.
3. Less than 2 points (0.02) apart counts as equal; then the model with fewer unsupported answers is better.
4. Self-preference: two judges are also candidates. If the first place changes when only the other judge counts, stop and
   discuss.
Result of rule 4: the first place did change, but neither judge put its own model first or was kinder to it than to the
others. After the discussion, the model of rules 2 and 3 was kept (CHOSEN), before the test questions were run.

Every reply is saved at once in runs/05b_answers/marks_<split>.jsonl, so a stopped run continues where it was.
Writes results/step5b_answers_<split>.json.
"""

import argparse
import json
from datetime import date

import numpy as np

from mittelrag import ROOT, judge, metrics
from mittelrag.data import read_jsonl

RUNS = ROOT / "runs" / "05b_answers"
JUDGES, POINTS, outcome = judge.PAIR, judge.POINTS, judge.outcome
PROMPT = "answer_v1"
EQUAL = 0.02
CHOSEN = "qwen38-27b"  # on the validation questions


def ranking(table: list[dict]) -> list[str]:
    """Rules 2 and 3: all models less than EQUAL behind the best one are sorted by unsupported answers."""
    rows = sorted(table, key=lambda r: -r["points"])
    near = [r for r in rows if rows[0]["points"] - r["points"] < EQUAL]
    return [r["model"] for r in sorted(near, key=lambda r: r["unsupported"])] + [r["model"] for r in rows[len(near):]]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["tune", "test"], required=True)
    args = parser.parse_args()
    questions = {q["id"]: q for q in read_jsonl(RUNS / f"passages_{args.split}.jsonl")}
    answers = [a for a in read_jsonl(RUNS / f"{args.split}.jsonl") if a["prompt"] == PROMPT]
    models = sorted({a["model"] for a in answers})
    assert len(answers) == len(models) * len(questions), "an answer is missing or double"
    done = judge.mark_answers(RUNS / f"marks_{args.split}.jsonl", questions, answers)

    def marks(a, check, names=JUDGES):
        return [done[name, check, a["model"], a["id"]]["mark"] for name in names]

    table, points, alone = [], {}, {name: {} for name in JUDGES}
    for model in models:
        mine = {a["id"]: a for a in answers if a["model"] == model}
        judged = [a for a in mine.values() if a["answered"] and questions[a["id"]]["answerable"]]

        def results(names, mine=mine):
            return {i: outcome(q["answerable"], mine[i]["answered"],
                               marks(mine[i], "correct", names) if q["answerable"] and mine[i]["answered"] else [])
                    for i, q in questions.items()}

        found = results(JUDGES)
        points[model] = {i: POINTS[o] for i, o in found.items()}
        for name in JUDGES:
            alone[name][model] = round(metrics.mean([POINTS[o] for o in results([name]).values()]), 4)
        low, high = metrics.interval(list(points[model].values()))
        row = {"model": model, "points": round(metrics.mean(list(points[model].values())), 4), "low": round(low, 4),
               "high": round(high, 4), **{o: list(found.values()).count(o) for o in POINTS},
               "no_answer_exists": sum(not q["answerable"] for q in questions.values()),
               "no_answer_noticed": sum(not mine[i]["answered"] for i, q in questions.items() if not q["answerable"]),
               "judged": len(judged),
               # "I don't know" although there is an answer, but a correct document was among the passages: the model was too careful
               "silent_with_document": sum(not a["answered"] and questions[a["id"]]["answerable"] and any(
                   d in p["path"] for d in questions[a["id"]]["gold_docs"] for p in questions[a["id"]]["passages"]) for a in mine.values()),
               # an answer counts as unsupported only if both judges say so
               "unsupported": round(metrics.mean([set(marks(a, "supported")) == {False} for a in judged]), 4),
               "median_seconds": round(float(np.median([a["seconds"] for a in mine.values()])), 1),
               "points_by_dataset": {d: round(metrics.mean([points[model][i] for i, q in questions.items()
                                                            if q["dataset"] == d]), 4)
                                     for d in dict.fromkeys(q["dataset"] for q in questions.values())}}
        row["judges_alone"] = {name: alone[name][model] for name in JUDGES}
        row["called_correct_by"] = {n: round(metrics.mean([marks(a, "correct", [n])[0] is True for a in judged]), 4)
                                    for n in JUDGES}
        table.append(row)
    order = ranking(table)
    table.sort(key=lambda r: order.index(r["model"]))
    minus = []
    for model in [m for m in order if m != CHOSEN]:  # question by question
        change = [points[CHOSEN][i] - points[model][i] for i in questions]
        low, high = metrics.interval(change)
        minus.append({"than": model, "points": round(metrics.mean(change), 4), "low": round(low, 4),
                      "high": round(high, 4)})

    for r in table:
        print(json.dumps(r))
    print(*minus, sep="\n")
    result = {"date": str(date.today()), "split": args.split, "questions": len(questions), "answer_prompt": PROMPT,
              "judge_prompts": judge.CHECKS, "judges": JUDGES, "measure": "points per question: right +1, wrong -1, else 0",
              "chosen": CHOSEN, "table": table, "chosen_minus_other": minus,
              "best_by_one_judge": {name: max(alone[name], key=alone[name].get) for name in JUDGES},
              "judge_unreadable": sum(r["mark"] is None for r in done.values()),
              "judge_median_seconds": {f"{name}, {check}": round(float(np.median(
                  [r["seconds"] for k, r in done.items() if k[:2] == (name, check)])), 1)
                  for name in JUDGES for check in judge.CHECKS}}
    (ROOT / "results" / f"step5b_answers_{args.split}.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
