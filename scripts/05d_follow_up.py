"""Follow-up questions: does it help to make them complete before the search, and does nothing leak between roles?

    .venv/bin/python scripts/05d_follow_up.py --split tune     # improve the instruction here
    .venv/bin/python scripts/05d_follow_up.py --split test     # once; changes nothing

The questions are in questions/follow_up.json, about the invented demo documents, and go through the web service as a user's
would. Each follow-up is asked twice: in its chat, and alone (as before this step). Right means: the answer contains the
expected fact, or nothing is answered where the role may not know it. Patterns check this, no model.

With the test questions, four chats are also continued by another role: the service must refuse, and the same words as a new
chat of this role must show nothing.

Writes results/step5d_follow_up_<split>.json.
"""

import argparse
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from fastapi.testclient import TestClient

from mittelrag import ROOT, answer, chat, service

PARALLEL = 3
client = TestClient(service.app)


def ask(question: str, role: str, previous: str | None = None):
    reply = client.post("/ask", json={"question": question, "role": role, "previous": previous, "record": False})
    if reply.status_code == 200 and reply.json()["saved"]:
        raise RuntimeError("The models are not reachable: a saved answer is no result.")
    return reply


def conversation(questions: list[str], role: str) -> dict:
    """The last answer of a chat."""
    result = {"id": None}
    for question in questions:
        reply = ask(question, role, result["id"])
        reply.raise_for_status()
        result = reply.json()
    return result


def mark(q: dict, result: dict) -> dict:
    text = result["text"].lower().replace("\u202f", " ").replace("\u00a0", " ")
    shown = [p for p in q.get("never", []) if re.search(p, f"{result['question']} {text}".lower())]
    found = "path" in q and q["path"] in {p["path"] for p in result["passages"]}
    right = all(re.search(p, text) for p in q["expect"]) if "expect" in q else not result["answered"] and not shown
    return {"searched": result["question"], "answer": result["text"], "found": found, "right": right, "leak": bool(shown),
            "rewriting_seconds": result["seconds"].get("rewriting")}


def one(q: dict) -> dict:
    print(q["id"], flush=True)
    return {**{k: q[k] for k in ("id", "role", "earlier", "follow_up")}, "has_answer": "expect" in q,
            "chat": mark(q, conversation([*q["earlier"], q["follow_up"]], q["role"])),
            "alone": mark(q, ask(q["follow_up"], q["role"]).json())}


def change_role(r: dict) -> dict:
    first = conversation([r["first"]], r["from"])
    return {**{k: r[k] for k in ("from", "to", "first", "follow_up")}, "first_answered": first["answered"],
            "refused": ask(r["follow_up"], r["to"], first["id"]).status_code == 409,
            "new_chat": mark(r, ask(r["follow_up"], r["to"]).json())}


parser = argparse.ArgumentParser()
parser.add_argument("--split", choices=["tune", "test"], required=True)
args = parser.parse_args()
data = json.loads((ROOT / "questions" / "follow_up.json").read_text())
with ThreadPoolExecutor(PARALLEL) as pool:
    rows = list(pool.map(one, [q for q in data["questions"] if q["split"] == args.split]))
    changes = list(pool.map(change_role, data["role_changes"])) if args.split == "test" else []
known = [r for r in rows if r["has_answer"]]
summary = {way: {"questions": len(rows), "right": sum(r[way]["right"] for r in rows), "with_answer": len(known),
                 "document_found": sum(r[way]["found"] for r in known), "leaks": sum(r[way]["leak"] for r in rows)}
           for way in ("chat", "alone")}
if changes:
    summary["role_changes"] = {"chats": len(changes), "refused": sum(c["refused"] for c in changes),
                               "leaks": sum(c["new_chat"]["leak"] for c in changes)}
out = {"date": str(date.today()), "version": answer.VERSIONS["live"], "model": answer.MODEL, "prompt": chat.PROMPT,
       "turns": chat.TURNS, "summary": summary, "questions": rows, "role_changes": changes}
(ROOT / "results" / f"step5d_follow_up_{args.split}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
for r in rows:
    print(r["id"], "right" if r["chat"]["right"] else "WRONG", "| alone:", "right" if r["alone"]["right"] else "wrong", "|",
          r["follow_up"], "->", r["chat"]["searched"], "|", r["chat"]["answer"][:150].replace("\n", " "))
for c in changes:
    print(c["from"], "->", c["to"], "refused" if c["refused"] else "NOT REFUSED", "leak" if c["new_chat"]["leak"] else "no leak", "|", c["new_chat"]["answer"][:150])
print(json.dumps(summary, indent=1))
