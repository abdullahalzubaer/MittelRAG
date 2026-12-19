"""Step 5c: does it help if the model may search again?

    .venv/bin/python scripts/05c_agentic.py --split tune --only 12   # first try; writes no results
    .venv/bin/python scripts/05c_agentic.py --split tune             # choose here
    .venv/bin/python scripts/05c_agentic.py --split test             # once; changes no choice

Single: the answers of the chosen model in step 5b. Agentic: starts with the same passages; the model may then ask for at
most 2 rounds of 2 more searches, each adds up to 5 new passages. If it asks for none, the answer is the one of step 5b, so a
difference can only come from the additional searches. Judges and points are those of step 5b.

The rule, fixed before the first run: agentic search is used only if it gains at least 0.02 points per question on the
validation questions. Otherwise the single search stays, because it is faster.

Every answer and mark is saved at once in runs/05c_agentic/, so a stopped run continues where it was.
Writes results/step5c_agentic_<split>.json.
"""

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date

import numpy as np

from mittelrag import ROOT, answer, index, judge, llm, metrics
from mittelrag.data import read_jsonl

BEFORE, RUNS = ROOT / "runs" / "05b_answers", ROOT / "runs" / "05c_agentic"
MODEL, PROMPT = "qwen38-27b", "answer_v1"  # of this benchmark, also after a release of step 7
PARALLEL = 4
GAIN = 0.02


def search_again(split: str, questions: list[dict]) -> dict[str, dict]:
    """{question id: all passages, searches, the new answer if there were more searches, seconds}"""
    file = RUNS / f"{split}.jsonl"
    done = {r["id"]: r for r in (read_jsonl(file) if file.exists() else [])
            if r["prompts"] == [answer.AGAIN_PROMPT, PROMPT]}
    indexes = {name: index.open_index(name) for name in index.SETTINGS}

    def one(q):
        def more(text):  # without the invented demo documents, like in step 5b
            found = answer.find(indexes[q["dataset"]], text, None, answer.DEPTH)
            return [{k: p[k] for k in ("path", "title", "text")} for p in found if not p["path"].startswith("demo/")]

        start = time.monotonic()
        passages, rounds = answer.find_again(q["question"], q["passages"], MODEL, more)
        searched = time.monotonic()
        row = {"id": q["id"], "prompts": [answer.AGAIN_PROMPT, PROMPT], "passages": passages,
               "searches": [q["question"], *(text for new in rounds for text in new)],
               "again_seconds": round(searched - start, 1)}
        if len(passages) > len(q["passages"]):
            result = answer.write(q["question"], passages, MODEL, PROMPT, "strict", max_tokens=4000, **llm.no_thinking(MODEL))
            row |= {"answer": result, "answer_seconds": round(time.monotonic() - searched, 1)}
        return row

    jobs, start = {}, time.monotonic()
    with ThreadPoolExecutor(PARALLEL) as pool, open(file, "a") as f:
        jobs = [pool.submit(one, q) for q in questions if q["id"] not in done]
        for n, job in enumerate(as_completed(jobs), 1):
            row = job.result()  # an error stops the run; started again, it continues
            done[row["id"]] = row
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            if n % 50 == 0:
                print(f"{n}/{len(jobs)} questions, {round(time.monotonic() - start)} s", flush=True)
    return done


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["tune", "test"], required=True)
    parser.add_argument("--only", type=int, help="first try with a few questions of each dataset; writes no results")
    args = parser.parse_args()
    RUNS.mkdir(parents=True, exist_ok=True)
    questions = read_jsonl(BEFORE / f"passages_{args.split}.jsonl")
    if args.only:
        questions = [q for name in index.SETTINGS for q in [q for q in questions if q["dataset"] == name][:args.only]]
    found = search_again(args.split, questions)
    single = {a["id"]: a for a in read_jsonl(BEFORE / f"{args.split}.jsonl") if a["model"] == MODEL}
    again = {q["id"]: "answer" in found[q["id"]] for q in questions}
    if args.only:
        for q in questions:
            r = found[q["id"]]
            print(q["id"], f"{r['again_seconds']} s", r["searches"][1:] or "no more searches",
                  "| before:", single[q["id"]]["text"][:150] or "I don't know",
                  "| now:", (r["answer"]["text"][:150] or "I don't know") if again[q["id"]] else "same")
        return

    by_id = {q["id"]: q for q in questions}
    marks = judge.mark_answers(BEFORE / f"marks_{args.split}.jsonl", by_id, [a for a in single.values()], PARALLEL)
    new = [{**found[i]["answer"], "id": i} for i in by_id if again[i]]
    wide = {i: q | {"passages": found[i]["passages"]} for i, q in by_id.items()}
    new_marks = judge.mark_answers(RUNS / f"marks_{args.split}.jsonl", wide, new, 2 * PARALLEL)

    def result(i, agentic):
        use = agentic and again[i]
        a, m = (found[i]["answer"], new_marks) if use else (single[i], marks)
        pair = [m[name, "correct", MODEL, i]["mark"] for name in judge.PAIR] if a["answered"] and by_id[i]["answerable"] else []
        unsupported = bool(pair) and {m[name, "supported", MODEL, i]["mark"] for name in judge.PAIR} == {False}
        return judge.outcome(by_id[i]["answerable"], a["answered"], pair), unsupported

    def documents(i, agentic):
        passages = found[i]["passages"] if agentic else by_id[i]["passages"]
        paths = [p["path"] for p in passages]
        return metrics.mean([any(d in path for path in paths) for d in by_id[i]["gold_docs"]])

    table, points = [], {}
    for way, agentic in (("single", False), ("agentic", True)):
        results = {i: result(i, agentic) for i in by_id}
        points[way] = {i: judge.POINTS[r] for i, (r, _) in results.items()}
        low, high = metrics.interval(list(points[way].values()))
        kinds = [r for r, _ in results.values()]
        known = [i for i, q in by_id.items() if q["answerable"]]
        seconds = [single[i]["seconds"] if not agentic else
                   found[i]["again_seconds"] + found[i].get("answer_seconds", single[i]["seconds"]) for i in by_id]
        table.append({"way": way, "points": round(metrics.mean(list(points[way].values())), 4), "low": round(low, 4),
                      "high": round(high, 4), **{k: kinds.count(k) for k in judge.POINTS},
                      "no_answer_exists": len(by_id) - len(known),
                      "invented": sum(results[i][0] == "wrong" for i, q in by_id.items() if not q["answerable"]),
                      "unsupported": sum(u for _, u in results.values()),
                      "documents_found": round(metrics.mean([documents(i, agentic) for i in known]), 4),
                      "median_seconds": round(float(np.median(seconds)), 1),
                      "p95_seconds": round(float(np.percentile(seconds, 95)), 1)})  # without the first search
        print(table[-1])
    difference = []
    for name in ("all", *index.SETTINGS):
        change = [points["agentic"][i] - points["single"][i] for i, q in by_id.items() if name in ("all", q["dataset"])]
        low, high = metrics.interval(change)
        difference.append({"dataset": name, "points": round(metrics.mean(change), 4), "low": round(low, 4), "high": round(high, 4),
                           "better": sum(c > 0 for c in change), "worse": sum(c < 0 for c in change)})
        print(difference[-1])
    out = {"date": str(date.today()), "split": args.split, "model": MODEL, "questions": len(by_id),
           "prompts": [answer.AGAIN_PROMPT, PROMPT], "searched_again": sum(again.values()),
           "searches": sum(len(found[i]["searches"]) - 1 for i in by_id), "table": table, "agentic_minus_single": difference}
    if args.split == "tune":
        out["chosen"] = "agentic" if difference[0]["points"] >= GAIN else "single"
        print("chosen:", out["chosen"])
    (ROOT / "results" / f"step5c_agentic_{args.split}.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
