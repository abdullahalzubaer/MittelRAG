"""Documents added in the browser. The model suggests a label, a person decides.

add      the file goes into the folder and the index, hidden from everyone
suggest  the same two looks as for all other documents (policy.py), but the label is only a suggestion
confirm  a person confirms or changes it; now the document can be found
"""

import hashlib
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from mittelrag import connector, index, policy
from mittelrag.connector import UPLOADS

MAX_PASSAGES = 100  # about 25 pages; the model has to read all of it at once
LABELS = {"public": ["public"], "internal": ["internal"], "confidential": ["confidential"], "personal": ["personal"],
          "confidential + personal": ["confidential", "personal"]}


class Refused(ValueError):
    """The file cannot be added; the message is for the user."""


class NameTaken(Exception):
    """Another document has this name; the user decides whether to replace it."""


def names(name: str) -> tuple[str, str]:
    """The name as the user wrote it, and a simple path inside the folder for uploads, whatever the browser sends.

    The code at the end of the path comes from the user's name, so "Report 1.pdf" and "report_1.pdf" stay two files.
    """
    name = unicodedata.normalize("NFC", Path(name.replace("\\", "/")).name)
    file = Path(name)
    if file.suffix.lower() not in connector.FILE_TYPES:
        raise Refused("Please choose a text, Markdown, Word (.docx) or PDF file.")
    plain = unicodedata.normalize("NFKD", file.stem).encode("ascii", "ignore").decode().lower()
    plain = re.sub(r"[^a-z0-9]+", "_", plain)[:60].strip("_") or "document"
    return name, f"{UPLOADS}{plain}_{hashlib.sha256(name.encode()).hexdigest()[:6]}{file.suffix.lower()}"


def add(folder: Path, idx: index.Index, name: str, raw: bytes, replace: bool = False) -> dict:
    """Store a file and its passages. It has no label yet, so no role can find it.

    The same file again changes nothing and keeps its label ("unchanged"). Another file with the same name replaces the old
    one only if the user wants it, and then it has no label, because its content can be more secret.
    """
    name, path = names(name)
    try:
        doc = connector.document(path, raw, idx.settings.passage_chars)
    except ValueError as exc:
        raise Refused("This file cannot be read. Text must be saved as UTF-8, and a Word or PDF file must not be protected.") from exc
    if not doc["passages"]:
        raise Refused("No text found. Scanned pages are only pictures and cannot be read.")
    if len(doc["passages"]) > MAX_PASSAGES:
        raise Refused(f"This document is too long: {len(doc['passages'])} passages, at most {MAX_PASSAGES}.")
    old = index.describe(idx, path)
    if old and old["sha256"] == doc["sha256"]:
        return old | {"unchanged": True}
    if old and not replace:
        raise NameTaken(f'There is already another document with the name {name} ("{old["title"]}").')
    embedded = connector.embed(idx, [doc])  # first, because it can fail; until here nothing has changed
    index.add(idx, embedded, connector.now())
    index.set_note(idx, path, {"file_name": name})
    file = folder / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(raw)
    return index.describe(idx, path) | {"unchanged": False}


def suggest(folder: Path, idx: index.Index, path: str) -> dict:
    """The label that the model suggests, with its reasons."""
    doc = connector.read(folder, path, idx.settings.passage_chars)
    with ThreadPoolExecutor(connector.LABEL_PARALLEL) as pool:
        result = policy.tag_documents([[index.with_title(doc["title"], text) for text in doc["passages"]]], policy.MODEL, pool,
                                      think_first=False)[0]
    if "error" in result or any(row["by"] == "error" for row in result["first"]):
        raise RuntimeError("the model could not suggest a label")
    reasons = [{"passage": a["passage"], "label": a["label"], "reason": a["reason"], "rule": a["by"] == "rule"} for a in result["alarms"]]
    if not reasons:  # nothing restricted: the reason of the passage that decided
        n, row = next((n, row) for n, row in enumerate(result["first"], 1)
                      if result["needs"][0] in row["labels"] or set(row["labels"]) & policy.RESTRICTED)
        if not set(row["labels"]) & policy.RESTRICTED:
            reasons = [{"passage": n, "label": result["needs"][0], "reason": row["reason"], "rule": row["by"] == "rule"}]
    taken_back = [{"passage": a["passage"], "label": a["label"], "reason": a["reason"]} for a in result["taken_back"]]
    index.set_note(idx, path, {"suggestion": {"needs": result["needs"], "reasons": reasons, "taken_back": taken_back}})
    return index.describe(idx, path)


def confirm(idx: index.Index, path: str, label: str) -> dict:
    """The decision of a person. The suggestion stays, so one can see later how often it was changed."""
    index.set_needs(idx, path, LABELS[label])
    return index.describe(idx, path)


def remove(folder: Path, idx: index.Index, path: str):
    index.remove(idx, [path])
    (folder / path).unlink(missing_ok=True)


def all_uploads(folder: Path, idx: index.Index) -> list[dict]:
    """Newest first."""
    files = sorted((folder / UPLOADS).glob("*"), key=lambda file: -file.stat().st_mtime)
    return [doc for file in files if (doc := index.describe(idx, UPLOADS + file.name))]
