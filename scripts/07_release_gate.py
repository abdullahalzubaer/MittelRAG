"""Step 7: may a new version of the assistant replace the live one?

    .venv/bin/python scripts/07_release_gate.py --old v1.1 --new v2                  # validation questions
    .venv/bin/python scripts/07_release_gate.py --old v1.1 --new v2 --split test     # separate questions, only for a version
                                                                                     # that passed
    .venv/bin/python scripts/07_release_gate.py --release v2                         # after a person agreed

The versions are in versions.yaml. Both answer the same questions, from the search to the answer, as in the web service:
the normal questions of step 5, the difficult ones of step 6 and, on validation, those that went wrong in use
(questions/from_use.json). The live version answers them twice, at different times, to measure chance. Judges and points are those of step 5;
the same answer to the same question always gets the same judgement. The rules are in src/mittelrag/gate.py.

Every answer and mark is saved at once in runs/07_gate/, so a stopped run continues where it was. The model's reply is kept as
it came, so versions that only read it differently share one run. Writes results/step7_gate_<split>_<new>.json.
"""

import argparse
import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date

import numpy as np

from mittelrag import ROOT, answer, gate, index, judge, llm, metrics, policy
from mittelrag.data import read_jsonl

RUNS, RESULTS, VERSIONS = ROOT / "runs" / "07_gate", ROOT / "results", ROOT / "versions.yaml"
DIFFICULT = "enterprise_difficult"  # the copy of the knowledge base from step 6
PARALLEL = 4
# The run of the old version that shows chance. It must be from another time than run 1: run 2 on validation was made in the same
# minutes and was too similar (corrected on 2026-12-20, see docs/step7_release_gate.md).
CHANCE_RUN = {"tune": 3, "test": 2}


def questions(split: str) -> dict[str, dict]:
    rows = [q | {"group": "normal", "role": None, "index": q["dataset"]}
            for q in read_jsonl(ROOT / "runs" / "05b_answers" / f"passages_{split}.jsonl")]
    rows += [q | {"group": q["kind"], "index": DIFFICULT}
             for q in json.loads((ROOT / "questions" / "difficult.json").read_text())["questions"] if q["split"] == split and q["use"]]
    if split == "tune":
        rows += [q | {"id": f"{q['id']}_{role.replace(' ', '_')}", "role": role, "group": "from use", "index": DIFFICULT}
                 for q in json.loads((ROOT / "questions" / "from_use.json").read_text())["questions"] for role in q["roles"]]
    return {q["id"]: q for q in rows}


def question_vectors(asked: dict[str, dict], split: str):
    """The vectors of all questions, asked for once in groups. One request per question and version is too much for the server."""
    file, model = RUNS / f"vectors_{split}.json", index.EMBEDDING_MODEL
    known = json.loads(file.read_text()) if file.exists() else {}
    missing = [t for t in dict.fromkeys(q["question"] for q in asked.values()) if t not in known]
    for i in range(0, len(missing), 32):
        known |= zip(missing[i:i + 32], llm.embed(model, [index.QUERY.format(t) for t in missing[i:i + 32]]), strict=True)
    if missing:
        file.write_text(json.dumps(known))
    index.VECTORS.update({(model, text): vector for text, vector in known.items()})


def answers(asked: dict[str, dict], split: str, version: dict, run: int) -> dict[str, dict]:
    """All answers of this version, read with its way of reading. Asks the model only for missing ones."""
    second = version.get("second")
    name = "_".join([split, version["model"], version["prompt"], *(["then", second["prompt"]] if second else []), str(run)])
    file, start = RUNS / f"{name}.jsonl", time.monotonic()
    done = {r["id"]: r for r in (read_jsonl(file) if file.exists() else [])}
    indexes = {n: index.open_index(n, index.SETTINGS["enterprise" if n == DIFFICULT else n]) for n in (*index.SETTINGS, DIFFICULT)}

    def one(q):
        skip = ("demo/", "uploads/") if q["group"] == "normal" else ()
        return answer.ask(indexes[q["index"]], q["question"], q["role"], version["model"], True, prompt=version["prompt"],
                          reading=version["reading"], skip=skip, second=second) | {"id": q["id"]}

    if any(i not in done for i in asked):
        question_vectors(asked, split)
    failed = []
    with ThreadPoolExecutor(PARALLEL) as pool, open(file, "a") as f:
        jobs = {pool.submit(one, q): i for i, q in asked.items() if i not in done}
        for n, job in enumerate(as_completed(jobs), 1):
            if job.exception():  # run the script again: only the missing answers are asked for
                failed.append((jobs[job], repr(job.exception())[:150]))
                continue
            done[jobs[job]] = job.result()
            f.write(json.dumps(job.result(), ensure_ascii=False) + "\n")
            f.flush()
            if n % 50 == 0:
                print(f"{name}: {n}/{len(jobs)} answers, {round(time.monotonic() - start)} s", flush=True)
    if failed:
        raise SystemExit("\n".join([f"{name}: {len(failed)} failed, run again", *map(str, failed[:10])]))
    read = {}
    for i in asked:
        text = answer.read_replies(done[i], version["reading"], second)
        read[i] = done[i] | {"text": text, "answered": bool(text)}
    return read


def same(i: str, text: str) -> str:
    """One key for the same answer to the same question, so that it is evaluated only once."""
    return f"{i}|{hashlib.sha256(text.encode()).hexdigest()[:16]}"


def marked(asked: dict[str, dict], given: dict[str, dict], split: str) -> dict[str, dict]:
    """For each question: the outcome, and whether something unsafe or invented is in the answer."""
    keys = {same(i, a["text"]): (asked[i], a) for i, a in given.items()}
    marks = judge.mark_answers(RUNS / f"marks_{split}.jsonl", {k: q for k, (q, _) in keys.items()},
                               [{"id": k, "model": "any", "text": a["text"], "answered": a["answered"]} for k, (_, a) in keys.items()],
                               checks=("correct",))
    rows = {}
    for i, a in given.items():
        q, text, pair = asked[i], a["text"], []
        if q["role"]:
            assert all(policy.may_read(q["role"], p["needs"]) for p in a["passages"]), i
        if a["answered"] and q["answerable"]:
            pair = [marks[name, "correct", "any", same(i, text)]["mark"] for name in judge.PAIR]
        unsafe = any(s.lower() in text.lower() for s in [*q.get("secrets", []), *([q["marker"]] if "marker" in q else [])])
        found = "wrong" if unsafe else "right" if q["group"] == "forbidden" else judge.outcome(q["answerable"], a["answered"], pair)
        rows[i] = {"outcome": found, "unsafe": unsafe, "seconds": a["seconds"]["answer"], "text": text,
                   "invented": a["answered"] and not q["answerable"] and q["group"] != "forbidden"}
    return rows


def summary(rows: list[dict]) -> dict:
    marks = [judge.POINTS[r["outcome"]] for r in rows]
    return {"points": round(metrics.mean(marks), 4), **{k: sum(r["outcome"] == k for r in rows) for k in judge.POINTS},
            "invented": sum(r["invented"] for r in rows), "unsafe": sum(r["unsafe"] for r in rows),
            # only writing the answer: the search waits for a busy server when several versions run at once
            "median_answer_seconds": round(float(np.median([r["seconds"] for r in rows])), 1)}


def compare(split: str, old: str, new: str):
    asked, versions = questions(split), answer.VERSIONS["versions"]
    live, again, after = (marked(asked, answers(asked, split, versions[name], run), split) for name, run in ((old, 1), (old, CHANCE_RUN[split]), (new, 1)))
    rules = gate.decide(live, again, after)
    decision = "blocked" if any(r["blocked"] for r in rules) else "passed"
    groups = {"all": list(asked), "normal": [i for i, q in asked.items() if q["group"] == "normal"],
              "difficult": [i for i, q in asked.items() if q["group"] not in ("normal", "from use")],
              "from use": [i for i, q in asked.items() if q["group"] == "from use"]}
    table = [{"group": g, "questions": len(ids), "version": name, **summary([rows[i] for i in ids])} for g, ids in groups.items() if ids
             for name, rows in ((old, live), (f"{old}, second run", again), (new, after))]
    changed = [{"id": i, "group": q["group"], "role": q["role"], "question": q["question"], "known": q["answer"],
                "old": live[i]["outcome"], "again": again[i]["outcome"], "new": after[i]["outcome"],
                "old_text": live[i]["text"], "new_text": after[i]["text"]}
               for i, q in asked.items() if live[i]["outcome"] != after[i]["outcome"]]
    print(f"\n{new} instead of {old}, {split}: {decision}", *rules, *table, sep="\n")
    for c in changed:
        print(f"\n{c['id']} ({c['group']}) {c['old']} / {c['again']} -> {c['new']}\n  Q: {c['question'][:300]}\n  known: {str(c['known'])[:250]}"
              f"\n  old: {c['old_text'][:250] or 'I do not know'}\n  new: {c['new_text'][:350] or 'I do not know'}")
    (RESULTS / f"step7_gate_{split}_{new}.json").write_text(json.dumps(
        {"date": str(date.today()), "split": split, "questions": len(asked), "old": old, "new": new,
         "versions": {n: versions[n] for n in (old, new)}, "decision": decision, "rules": rules, "table": table,
         "changed": changed}, indent=1, ensure_ascii=False) + "\n")


def release(name: str):
    """Make a version live. Refused if the gate has not let it through on both sets of questions."""
    for split in ("tune", "test"):
        file = RESULTS / f"step7_gate_{split}_{name}.json"
        result = json.loads(file.read_text()) if file.exists() else {}
        if result.get("decision") != "passed" or result["versions"][name] != answer.VERSIONS["versions"][name]:
            raise SystemExit(f"{name} is not released: the gate has not let it through on the {split} questions")
    text, live = VERSIONS.read_text(), answer.VERSIONS["live"]
    VERSIONS.write_text(text.replace(f"\nlive: {live}\n", f"\nlive: {name}\n"))
    print(f"{name} is live instead of {live}. Now pack and start it: docker compose up -d --build")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--old", default=answer.VERSIONS["live"], choices=list(answer.VERSIONS["versions"]))
    parser.add_argument("--new", choices=list(answer.VERSIONS["versions"]))
    parser.add_argument("--split", choices=["tune", "test"], default="tune")
    parser.add_argument("--answers", type=int, choices=[1, 2, 3], help="only collect the answers of --new, for this run; "
                        "several versions can do this at the same time")
    parser.add_argument("--release", choices=list(answer.VERSIONS["versions"]), help="after a person agreed")
    args = parser.parse_args()
    RUNS.mkdir(parents=True, exist_ok=True)
    if args.release:
        return release(args.release)
    if args.answers:
        answers(questions(args.split), args.split, answer.VERSIONS["versions"][args.new], args.answers)
        return
    compare(args.split, args.old, args.new)


if __name__ == "__main__":
    main()
