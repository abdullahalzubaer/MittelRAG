"""Policy tagging: who may read a document?

First look:  every passage alone. Fixed rules, then a language model for the rest.
Second look: the model reads the whole document with the alarms of the first look. It can take back an alarm and report
             something that was missed.
"""

import hashlib
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor

import httpx

from mittelrag import ROOT
from mittelrag.llm import chat

LABELS = ["public", "internal", "confidential", "personal"]
RESTRICTED = {"confidential", "personal"}
MODEL = "qwen38-27b"  # see docs/step3_policy_tagging.md, D3
PROMPT = "policy_tag_v3"  # first look
DOCUMENT_PROMPT = "policy_document_v1"  # second look
MAX_TOKENS = 12_000  # a few answers never came to an end and blocked the run; a cut answer counts as failed
KEPT = ROOT / "runs" / "03_policy_tagging" / "answers.jsonl"  # so that a stopped run continues where it was
# What each role may read. A document that nobody has labelled yet is hidden from every role.
ROLES = {"employee": {"public", "internal"},
         "hr": {"public", "internal", "personal"},
         "management": {"public", "internal", "confidential"},
         "managing director": {"public", "internal", "confidential", "personal"}}
IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,3})?\b")

# Only patterns that are clear without understanding the text. An email address or phone number is not one of them:
# it can belong to a person or to the customer service.
RULES = [
    ("password or access key", "confidential",
     re.compile(r"(?i:\b(?:password|passwort|kennwort)\b\s*[:=]?\s*)(?=\S*\d)\S{6,}|\bAPI[_ ]?KEY\s*[:=]\s*\S+")),
    ("marked as confidential", "confidential",
     re.compile(r"^\W*(?:STRICTLY |STRENG )?(?:CONFIDENTIAL|VERTRAULICH)\b")),
    ("date of birth", "personal",
     re.compile(r"(?i)\b(?:born on|date of birth|geboren am|geburtsdatum)\b\W*\d")),
    ("tax number", "personal",
     re.compile(r"(?i)\b(?:steuer-?id|steueridentifikationsnummer|tax id)\b\D{0,5}\d")),
]


def valid_iban(text: str) -> bool:
    """The last check of an IBAN: moved around and read as one number, it leaves a remainder of 1 when divided by 97."""
    code = text.replace(" ", "")
    return int("".join(str(int(c, 36)) for c in code[4:] + code[:4])) % 97 == 1


def by_rules(passage: str) -> dict | None:
    """The label of the first rule that matches, or None."""
    for reason, label, pattern in RULES:
        if pattern.search(passage):
            return {"labels": [label], "reason": reason, "by": "rule"}
    if any(valid_iban(m[0]) for m in IBAN.finditer(passage)):
        return {"labels": ["personal"], "reason": "bank account (IBAN)", "by": "rule"}
    return None


# --- asking the model ------------------------------------------------------------------------------------------------

_kept: dict[str, dict] = {}
_lock = threading.Lock()


def ask(model: str, prompt: str, parts: set[str], think: bool = True, **fields) -> dict:
    """The JSON object in the model's reply, with the given parts. The same question is only asked once: the answers are
    kept in a file. think=False: the model answers at once, without reasoning first (Qwen only)."""
    text = (ROOT / "prompts" / f"{prompt}.md").read_text().format(**fields)
    key = hashlib.sha256(f"{model}{'' if think else ' at once'}\n{text}".encode()).hexdigest()
    with _lock:
        if not _kept and KEPT.exists():
            _kept.update((row["key"], row["answer"]) for row in map(json.loads, KEPT.open()))
    if key in _kept:
        return _kept[key]
    options = {"max_tokens": MAX_TOKENS} | ({} if think else {"chat_template_kwargs": {"enable_thinking": False}})
    reply = chat(model, [{"role": "user", "content": text}], **options)
    found = re.search(r"\{.*\}", reply["text"], re.DOTALL)
    if not found:
        raise ValueError("no JSON in the reply")
    answer = {**json.loads(found[0]), "seconds": reply["seconds"]}
    if not parts <= set(answer):
        raise ValueError(f"missing in the reply: {parts - set(answer)}")
    with _lock:
        _kept[key] = answer
        KEPT.parent.mkdir(parents=True, exist_ok=True)
        with KEPT.open("a") as file:
            file.write(json.dumps({"key": key, "model": model, "think": think, "prompt": prompt,
                                   "answer": answer}, ensure_ascii=False) + "\n")
    return answer


def by_model(passage: str, model: str, think: bool = True) -> dict:
    """The model's label or labels. If the model fails or its reply is unreadable, the passage gets both
    restricted labels: only the managing director can read it until the request works."""
    try:
        answer = ask(model, PROMPT, {"labels"}, think, passage=passage)
        labels = answer["labels"]
        if not isinstance(labels, list) or not labels or not set(labels) <= set(LABELS):
            raise ValueError(labels)
        return {"labels": needs(labels), "reason": str(answer.get("reason", "")), "by": model,
                "seconds": answer["seconds"]}
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        return {"labels": sorted(RESTRICTED), "reason": f"ERROR {type(exc).__name__}", "by": "error"}


def first_look(passage: str, model: str = MODEL, think: bool = True) -> dict:
    return by_rules(passage) or by_model(passage, model, think)


def second_look(passages: list[str], first: list[dict], model: str = MODEL) -> dict:
    """The final alarms of a document: those of the first look that the model does not take back, and new ones.

    An alarm stays unless the model clearly takes it back. Alarms of a rule always stay, and so do those of a failed
    request. If the second look fails, nobody knows what the first one missed, so the document gets both restricted labels.
    """
    alarms = [{"passage": i, "label": label, "reason": row["reason"], "by": row["by"]}
              for i, row in enumerate(first, 1) for label in row["labels"] if label in RESTRICTED]
    try:
        answer = ask(model, DOCUMENT_PROMPT, {"alarms", "missed"},
                     document="\n\n".join(f"[{i}]\n{text}" for i, text in enumerate(passages, 1)),
                     alarms="\n".join(f"- passage {a['passage']}: {a['label']} ({a['reason']})" for a in alarms) or "none")
        taken_back = {(a["passage"], a["label"]) for a in answer["alarms"] if a["keep"] is False}
        missed = [{"passage": a["passage"], "label": a["label"], "reason": str(a.get("reason", "")), "by": "second look"}
                  for a in answer["missed"] if a["label"] in RESTRICTED]
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        closed = [{"passage": 1, "label": label, "reason": "second look failed", "by": "error"} for label in sorted(RESTRICTED)]
        return {"alarms": alarms + closed, "taken_back": [], "error": type(exc).__name__}
    stays = [a for a in alarms if a["by"] in ("rule", "error") or (a["passage"], a["label"]) not in taken_back]
    known = {(a["passage"], a["label"]) for a in stays}
    return {"alarms": stays + [a for a in missed if (a["passage"], a["label"]) not in known],
            "taken_back": [a for a in alarms if a not in stays]}


def tag_documents(docs: list[list[str]], model: str, pool: ThreadPoolExecutor, think_first: bool = True) -> list[dict]:
    """Both looks for several documents, each a list of passages. The pool decides how many requests run at once.

    think_first: does the model reason in the first look? In the second look it always does.
    """
    answers = pool.map(lambda text: first_look(text, model, think_first), [text for passages in docs for text in passages])
    first = [[next(answers) for _ in passages] for passages in docs]
    second = pool.map(lambda job: second_look(*job, model), zip(docs, first, strict=True))
    results = []
    for rows, final in zip(first, second, strict=True):
        labels = [label for row in rows for label in row["labels"]]
        rest = [label if label == "public" else "internal" for label in labels]  # an alarm taken back: internal
        results.append({"first": rows, **final, "needs_first": needs(labels),
                        "needs": needs([a["label"] for a in final["alarms"]] + rest)})
    return results


# --- from labels to readers ------------------------------------------------------------------------------------------

def needs(labels: list[str]) -> list[str]:
    """The label of a whole document, from the labels of its passages: the strictest one.

    Confidential and personal are two different rights, so a document can need both.
    """
    found = set(labels)
    if restricted := found & RESTRICTED:
        return sorted(restricted)
    return ["internal"] if "internal" in found else ["public"]


def may_read(role: str, needed: list[str]) -> bool:
    return bool(needed) and set(needed) <= ROLES[role]


def mistake(true: list[str], given: list[str]) -> str:
    """'leak': someone can read it who should not. 'too strict': someone cannot read it who should."""
    missing, extra = RESTRICTED & set(true) - set(given), RESTRICTED & set(given) - set(true)
    if missing:
        return "wrong group" if extra else "leak"
    if extra:
        return "too strict"
    if set(true) == set(given):
        return "correct"
    return "leak" if given == ["public"] else "too strict"
