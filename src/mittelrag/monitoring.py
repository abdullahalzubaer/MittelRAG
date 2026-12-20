"""What went wrong while the assistant was used, and what a person decided about it.

Saved on this computer only, without names:
    problems.jsonl           questions that got no answer, a slow one, or failed: time, question, role, reason. Kept for 30 days
    questions_per_day.json   how many questions were asked, only the number
    feedback.jsonl           ratings, written by the service
    decisions.jsonl          "fine as it is", or a new test question with the right answer
Questions that were answered in time are not saved.
"""

import json
from collections import Counter
from datetime import datetime, timedelta
from threading import Lock

from mittelrag import ROOT

FOLDER = ROOT / "runs" / "09_monitoring"  # git-ignored
KEEP_DAYS = 30
SLOW_S = 20  # in step 5c, 95 % of the test questions took less than 17.4 seconds
NO_ANSWER, SLOW, FAILED, RATED = "no answer", "slow", "not reachable", "thumbs down"
lock = Lock()


def rows(name: str) -> list[dict]:
    file = FOLDER / name
    return [json.loads(line) for line in file.read_text().splitlines()] if file.exists() else []


def write(name: str, new: list[dict], mode: str = "a"):
    FOLDER.mkdir(parents=True, exist_ok=True)
    with open(FOLDER / name, mode) as file:
        file.writelines(json.dumps(row, ensure_ascii=False) + "\n" for row in new)


def per_day() -> dict[str, int]:
    file = FOLDER / "questions_per_day.json"
    return json.loads(file.read_text()) if file.exists() else {}


def first_day() -> str:
    return (datetime.now() - timedelta(days=KEEP_DAYS)).isoformat(timespec="seconds")


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def record(question: str, role: str, seconds: float, answered: bool, reachable: bool = True):
    """Count the question; save its text only if something went wrong. Older problems are deleted."""
    reasons = [FAILED] if not reachable else [NO_ANSWER] * (not answered) + [SLOW] * (seconds >= SLOW_S)
    with lock:
        counts = {day: n for day, n in per_day().items() if day >= first_day()[:10]}
        today = now()[:10]
        FOLDER.mkdir(parents=True, exist_ok=True)
        (FOLDER / "questions_per_day.json").write_text(json.dumps(counts | {today: counts.get(today, 0) + 1}))
        old = [row for row in rows("problems.jsonl") if row["time"] >= first_day()]
        write("problems.jsonl", old + [{"time": now(), "question": question, "role": role, "reason": reason} for reason in reasons], "w")


def same(question: str) -> str:
    """One key for "When is lunch?" and "when is  lunch"."""
    return " ".join(question.lower().split()).rstrip("?!. ")


def decided(problem: dict, decisions: list[dict]) -> bool:
    """A decision covers what happened before it. "Fine as it is" also covers later questions without an answer in the same role,
    for example if this role must not know it."""
    return any(same(d["question"]) == same(problem["question"]) and problem["role"] in d["roles"] and
               (problem["time"] <= d["time"] or (d["decision"] == "fine" and problem["reason"] == NO_ANSWER)) for d in decisions)


def overview() -> dict:
    """The numbers of the last 30 days, and the problems that nobody has decided about, the most frequent first."""
    feedback = [row for row in rows("feedback.jsonl") if row["time"] >= first_day()]
    problems = [row for row in rows("problems.jsonl") if row["time"] >= first_day()]
    problems += [{"time": f["time"], "question": f["question"], "role": f["role"], "reason": RATED, "detail": f["reason"]}
                 for f in feedback if not f["good"]]
    decisions, groups = rows("decisions.jsonl"), {}
    for p in sorted(problems, key=lambda p: p["time"]):
        if not decided(p, decisions):
            groups.setdefault(same(p["question"]), []).append(p)
    waiting = [{"question": group[-1]["question"], "last": group[-1]["time"], "roles": list(dict.fromkeys(p["role"] for p in group)),
                "reasons": Counter(p["reason"] for p in group), "details": sorted({p["detail"] for p in group if p.get("detail")})}
               for group in groups.values()]
    return {"days": KEEP_DAYS, "slow_from": SLOW_S, "asked": sum(n for day, n in per_day().items() if day >= first_day()[:10]),
            "counts": {reason: sum(p["reason"] == reason for p in problems) for reason in (NO_ANSWER, SLOW, FAILED, RATED)},
            "thumbs_up": sum(f["good"] for f in feedback),
            "waiting": sorted(waiting, key=lambda w: (sum(w["reasons"].values()), w["last"]), reverse=True),
            "test_questions": [d for d in decisions if d["decision"] == "test question"][::-1]}


def decide(question: str, decision: str, answer: str | None = None) -> bool:
    """Save what a person decided, for the roles that had the problem. False if nothing is waiting under this question."""
    with lock:
        found = next((w for w in overview()["waiting"] if same(w["question"]) == same(question)), None)
        if found:
            write("decisions.jsonl", [{"time": now(), "question": found["question"], "roles": found["roles"], "decision": decision,
                                       "answer": answer}])
    return found is not None
