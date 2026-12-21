"""A language model evaluates answers: are they supported by the passages, and do they agree with the known answer?

The judge is never told which model wrote an answer. The cheap comparison method (baseline) is similarity: the meaning
of two texts as vectors, with a threshold.
"""

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np

from mittelrag import ROOT, answer, llm
from mittelrag.data import read_jsonl

SUPPORTED_PROMPT, CORRECT_PROMPT = "judge_supported_v2", "judge_correct_v1"
EMBEDDING = "Qwen/Qwen3-Embedding-4B"
MAX_TOKENS = 6000  # enough to reason first; cuts off a reply that never ends
# name in the results: model and options. DeepSeek's reasoning did not end within 6,000 tokens for 9 of the first 12
# answers, so it judges without reasoning. gpt-oss always reasons.
JUDGES = {
    "gpt-oss-120b": ("gpt-oss-120b", {}),
    "DeepSeek-V4-Flash": ("deepseek-ai/DeepSeek-V4-Flash-0731", {"chat_template_kwargs": {"thinking": False}}),
    "Qwen3.6-35B": ("Qwen/Qwen3.6-35B-A3B-FP8", {"chat_template_kwargs": {"enable_thinking": False}}),
    "Qwen3.6-35B, reasoning": ("Qwen/Qwen3.6-35B-A3B-FP8", {}),
}
# closed models, paid: not candidates, only to see how much better a strong closed model is on the same test answers
REFERENCE = {"Claude Sonnet 5.5": ("anthropic/claude-sonnet-5.5", {}),
             "Claude Haiku 5.5": ("anthropic/claude-haiku-5.5", {})}
MAIN, SECOND = "gpt-oss-120b", "Qwen3.6-35B, reasoning"  # chosen on the validation answers of step 5a
PAIR = (MAIN, SECOND)
CHECKS = {"correct": CORRECT_PROMPT, "supported": SUPPORTED_PROMPT}  # what both judges say about each answer
POINTS = {"right": 1, "uncertain": 0, "unanswered": 0, "wrong": -1}


def mark(name: str, prompt: str, key: str, **texts) -> dict:
    """The judge's reply as JSON, with its yes/no mark under "mark". None if the reply is unreadable twice."""
    content = (ROOT / "prompts" / f"{prompt}.md").read_text().format(**texts)
    model, options = (JUDGES | REFERENCE)[name]
    seconds = cost = 0.0
    for _ in range(2):
        reply = llm.chat(model, [{"role": "user", "content": content}], max_tokens=MAX_TOKENS, **options)
        seconds += reply["seconds"]
        cost += reply.get("cost") or 0
        try:
            found = json.loads(re.search(r"\{.*\}", reply["text"], re.DOTALL)[0])
            if isinstance(found[key], bool):
                return found | {"mark": found[key], "seconds": round(seconds, 2), "cost": cost}
        except (ValueError, KeyError, TypeError):
            pass
    return {"mark": None, "seconds": round(seconds, 2), "cost": cost, "finish": reply["finish"]}


def supported(name: str, question: str, passages: str, text: str) -> dict:
    """Does everything in the answer come from the passages?"""
    return mark(name, SUPPORTED_PROMPT, "supported", question=question, passages=passages, answer=text)


def correct(name: str, question: str, known: str, text: str) -> dict:
    """Does the answer say the same as the known correct answer?"""
    return mark(name, CORRECT_PROMPT, "correct", question=question, known=known, answer=text)


def mark_answers(file: Path, questions: dict[str, dict], answers: list[dict], parallel: int = 8,
                 checks: tuple[str, ...] = tuple(CHECKS)) -> dict:
    """{(judge, check, model, question id): reply}, the checks by both judges. Only answers to questions that have a known
    answer need a judge. Every reply is saved at once in file, so a stopped run continues where it was."""
    done = {(r["judge"], r["check"], r["model"], r["id"]): r for r in (read_jsonl(file) if file.exists() else [])
            if r["prompt"] == CHECKS[r["check"]]}
    todo = [a for a in answers if a["answered"] and questions[a["id"]]["answerable"]]

    def one(name, check, a):
        q, text = questions[a["id"]], answer.same_sources(a["text"])
        if check == "correct":
            return correct(name, q["question"], q["answer"], text)
        return supported(name, q["question"], answer.numbered(q["passages"]), text)

    start, pools = time.monotonic(), {name: ThreadPoolExecutor(parallel) for name in PAIR}  # requests per judge at once
    jobs = {pools[name].submit(one, name, check, a): (name, check, a["model"], a["id"])
            for name in PAIR for check in checks for a in todo if (name, check, a["model"], a["id"]) not in done}
    failed = []
    with open(file, "a") as f:
        for n, job in enumerate(as_completed(jobs), 1):
            key = jobs[job]
            if job.exception():  # run the script again: only the missing marks are asked for
                failed.append((*key, repr(job.exception())[:150]))
            else:
                done[key] = dict(zip(("judge", "check", "model", "id"), key, strict=True)) | {
                    "prompt": CHECKS[key[1]], **job.result()}
                f.write(json.dumps(done[key], ensure_ascii=False) + "\n")
                f.flush()
            if n % 100 == 0:
                left = {name: sum((name, c, a["model"], a["id"]) not in done for c in checks for a in todo) for name in PAIR}
                print(f"{n}/{len(jobs)}, {round(time.monotonic() - start)} s, still open: {left}", flush=True)
    if failed:
        raise SystemExit("\n".join([f"{len(failed)} failed, run again", *map(str, failed[:10])]))
    return done


def outcome(answerable: bool, answered: bool, marks: list[bool | None]) -> str:
    """Right, wrong, uncertain or unanswered, from the "correct" judgements of both judges."""
    if not answered:
        return "unanswered" if answerable else "right"
    if not answerable:
        return "wrong"
    return {(True,): "right", (False,): "wrong"}.get(tuple(set(marks)), "uncertain")


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [p.strip() for p in parts if len(p.strip()) > 15] or [text]


def similarity(left: list[str], right: list[str]) -> np.ndarray:
    """Cosine similarity of every text on the left (rows) with every text on the right (columns)."""
    vectors = np.array(llm.embed(EMBEDDING, left + right), dtype=float)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors[:len(left)] @ vectors[len(left):].T


def similarity_supported(passages: str, text: str) -> dict[str, float]:
    """Baseline, two ways: the whole answer against the whole passages, and the answer's least similar sentence."""
    return {"similarity, whole": float(similarity([text], [passages])[0, 0]),
            "similarity, weakest sentence": float(similarity(sentences(text), sentences(passages)).max(axis=1).min())}
