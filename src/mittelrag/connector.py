"""The connector: makes the index equal to a folder by handling only new, changed and deleted files."""

import hashlib
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from mittelrag import index, llm

FILE_TYPES = {".md", ".txt"}
BATCH = 128      # passages per embedding request
PARALLEL = 2     # requests at the same time; the university endpoints allow only a few
MAX_DELETED = 0.5


class TooManyDeleted(Exception):
    """Most files are gone: probably the folder is not connected, so nothing is deleted."""


def split(text: str, size: int) -> list[str]:
    """Cut a text into passages of at most `size` characters: between paragraphs, else lines, sentences or words."""
    pieces = []
    for part in re.split(r"\n\s*\n", text.strip()):
        while len(part) > size:
            cut = max(part.rfind("\n", 0, size), part.rfind(". ", 0, size) + 1)
            if cut < size // 2:
                cut = part.rfind(" ", 0, size)
            if cut <= 0:
                cut = size
            pieces.append(part[:cut].strip())
            part = part[cut:].strip()
        pieces.append(part)
    passages = []
    for piece in filter(None, pieces):
        if passages and len(passages[-1]) + 2 + len(piece) <= size:
            passages[-1] += "\n\n" + piece
        else:
            passages.append(piece)
    return passages


def read(folder: Path, path: str, size: int) -> dict:
    """A file as document: title (first line), passages and checksum."""
    raw = (folder / path).read_bytes()
    text = raw.decode("utf-8-sig").strip()
    title = text.split("\n")[0].lstrip("# ").strip()[:200]
    return {"path": path, "sha256": hashlib.sha256(raw).hexdigest(), "title": title, "passages": split(text, size)}


def compare(folder: Path, known: dict[str, str]) -> dict[str, list[str]]:
    """Compare the folder with the index, by checksum: a file's date can change without a new content."""
    result = {"new": [], "changed": [], "deleted": [], "unchanged": [], "failed": [], "skipped": []}
    seen = set()
    for file in sorted(folder.rglob("*")):
        if file.is_symlink() or not file.is_file():  # a link could lead out of the folder
            continue
        path = file.relative_to(folder).as_posix()
        if file.suffix.lower() not in FILE_TYPES:
            result["skipped"].append(path)
            continue
        seen.add(path)
        try:
            checksum = hashlib.sha256(file.read_bytes()).hexdigest()
        except OSError:
            result["failed"].append(path)
            continue
        kind = "new" if path not in known else "unchanged" if known[path] == checksum else "changed"
        result[kind].append(path)
    result["deleted"] = sorted(set(known) - seen)
    return result


def batches(docs):
    """Groups of documents with about BATCH passages together."""
    group, n = [], 0
    for doc in docs:
        group.append(doc)
        n += len(doc["passages"])
        if n >= BATCH:
            yield group
            group, n = [], 0
    if group:
        yield group


def sync(folder: Path, idx: index.Index, force: bool = False) -> dict:
    """One update. Returns the paths per kind of change, and the number of passages and seconds.

    If the embedding model fails, the finished documents stay, and the next run continues with the others.
    """
    start = time.monotonic()
    if not folder.is_dir():
        raise FileNotFoundError(f"{folder} does not exist")
    known = index.documents(idx)
    report = compare(folder, known)
    if known and len(report["deleted"]) > MAX_DELETED * len(known) and not force:
        raise TooManyDeleted(f"{len(report['deleted'])} of {len(known)} files are gone; nothing was changed. "
                             "If this is right, run again with --force")

    index.remove(idx, report["deleted"])  # first, because it must happen even if the embedding model is down

    def documents():
        for path in report["new"] + report["changed"]:
            try:
                doc = read(folder, path, idx.settings.passage_chars)
            except (OSError, UnicodeDecodeError):
                report["failed"].append(path)  # stays as it was in the index; tried again in the next run
                continue
            if doc["passages"]:
                yield doc
            else:  # an empty file: nothing to find, and an old version must go
                index.remove(idx, [path])
                report["skipped"].append(path)

    def embed(group):
        texts = [index.with_title(d["title"], p) for d in group for p in d["passages"]]
        vectors = iter([v for i in range(0, len(texts), BATCH)
                        for v in llm.embed(idx.settings.embedding_model, texts[i:i + BATCH])])
        return [(d, [next(vectors) for _ in d["passages"]]) for d in group]

    report["embedded_passages"] = 0
    groups = list(batches(documents()))
    with ThreadPoolExecutor(PARALLEL) as pool:
        for i in range(0, len(groups), PARALLEL):
            for group in pool.map(embed, groups[i:i + PARALLEL]):
                index.add(idx, group, datetime.now(timezone.utc).isoformat(timespec="seconds"))
                report["embedded_passages"] += sum(len(vectors) for _, vectors in group)
    not_done = set(report["failed"] + report["skipped"])
    for kind in ("new", "changed"):
        report[kind] = [p for p in report[kind] if p not in not_done]
    report["seconds"] = round(time.monotonic() - start, 1)
    return report
