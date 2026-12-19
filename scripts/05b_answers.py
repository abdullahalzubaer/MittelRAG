"""Step 5b, part 1: six language models answer the same questions with the same passages.

    .venv/bin/python scripts/05b_answers.py --split tune     # 180 validation questions
    .venv/bin/python scripts/05b_answers.py --split test     # 420 test questions, once

Every answer is saved at once in runs/05b_answers/<split>.jsonl, so a stopped run continues where it was. The passages
are in passages_<split>.jsonl: they are searched only once, so a difference between two models is not due to the search.
"""

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from mittelrag import ROOT, answer, index, llm
from mittelrag.data import DATA, read_jsonl

MODELS = ["gpt-oss-120b", "deepseek-ai/DeepSeek-V4-Flash-0731", "Qwen/Qwen3.6-35B-A3B-FP8",
          "ibm-granite/granite-4.1-3b", "qwen38-27b", "gemma4-31b-it"]
RUNS = ROOT / "runs" / "05b_answers"
PROMPT = "answer_v1"  # of this benchmark, also after a release of step 7
PARALLEL = 4  # requests per model at the same time


def passages(split: str) -> dict[str, dict]:
    """{question id: question with its 10 passages}, without the invented demo documents."""
    file = RUNS / f"passages_{split}.jsonl"
    if not file.exists():
        rows = []
        for name in index.SETTINGS:
            idx = index.open_index(name)
            questions = [q for q in read_jsonl(DATA / name / "questions.jsonl") if q["split"] == split]

            def add(q, name=name, idx=idx):
                found = [p for p in answer.find(idx, q["question"], None, answer.DEPTH)
                         if not p["path"].startswith("demo/")][:answer.PASSAGES]
                return q | {"dataset": name, "passages": [{k: p[k] for k in ("path", "title", "text")} for p in found]}

            with ThreadPoolExecutor(PARALLEL) as pool:
                rows += pool.map(add, questions)
        file.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    return {r["id"]: r for r in read_jsonl(file)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["tune", "test"], required=True)
    args = parser.parse_args()
    RUNS.mkdir(parents=True, exist_ok=True)
    questions, file = passages(args.split), RUNS / f"{args.split}.jsonl"
    print(f"passages for {len(questions)} questions", flush=True)
    done = {(r["model"], r["id"]) for r in (read_jsonl(file) if file.exists() else []) if r["prompt"] == PROMPT}

    def one(model, q):
        start = time.monotonic()
        result = answer.write(q["question"], q["passages"], model, PROMPT, "strict", max_tokens=4000, **llm.no_thinking(model))
        return {"id": q["id"], "dataset": q["dataset"], "prompt": PROMPT, **result,
                "seconds": round(time.monotonic() - start, 1)}

    start, pools = time.monotonic(), {m: ThreadPoolExecutor(PARALLEL) for m in MODELS}
    jobs = {pools[m].submit(one, m, q): (m, i) for m in MODELS for i, q in questions.items() if (m, i) not in done}
    failed = []
    with open(file, "a") as f:
        for n, job in enumerate(as_completed(jobs), 1):
            if job.exception():  # run the script again: only the missing answers are asked for
                failed.append((*jobs[job], repr(job.exception())[:150]))
            else:
                f.write(json.dumps(job.result(), ensure_ascii=False) + "\n")
                f.flush()
                done.add(jobs[job])
            if n % 100 == 0:
                left = {m: sum((m, i) not in done for i in questions) for m in MODELS}
                print(f"{n}/{len(jobs)}, {round(time.monotonic() - start)} s, still open: {left}", flush=True)
    print(f"done, failed: {len(failed)}", *failed[:10], sep="\n")


if __name__ == "__main__":
    main()
