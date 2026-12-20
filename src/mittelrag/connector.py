"""The connector: makes the index equal to a folder by handling only new, changed and deleted files."""

import hashlib
import io
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import pypdf

from mittelrag import index, llm, policy, word

FILE_TYPES = {".md", ".txt", ".pdf", ".docx"}
UPLOADS = "uploads/"  # files added in the browser: a person confirms their label, so they are not labelled here
BATCH = 128      # passages per embedding request
PARALLEL = 2     # requests at the same time; the university endpoints allow only a few
MAX_DELETED = 0.5
LABEL_PARALLEL = 8
MAX_LABELS = 100  # documents labelled in one update; more take hours and have their own script (step 3)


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


def text_of(raw: bytes, file_type: str) -> str:
    """The text of a file. A scanned PDF has none. ValueError if it cannot be read."""
    if file_type not in (".pdf", ".docx"):
        return raw.decode("utf-8-sig").strip()
    try:
        if file_type == ".docx":
            return word.text_of(raw)
        pages = [page.extract_text() for page in pypdf.PdfReader(io.BytesIO(raw)).pages]
    except Exception as exc:  # a broken file can fail in many ways
        raise ValueError(f"{file_type} file not readable ({type(exc).__name__})") from exc
    return "\n\n".join(pages).replace("\0", "").strip()


def read(folder: Path, path: str, size: int) -> dict:
    """A file as document: title (first line), passages and checksum."""
    return document(path, (folder / path).read_bytes(), size)


def document(path: str, raw: bytes, size: int) -> dict:
    text = text_of(raw, Path(path).suffix.lower())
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


def embed(idx: index.Index, docs: list[dict]) -> list[tuple[dict, list[list[float]]]]:
    """Documents with one embedding per passage."""
    texts = [index.with_title(d["title"], p) for d in docs for p in d["passages"]]
    vectors = iter([v for i in range(0, len(texts), BATCH)
                    for v in llm.embed(idx.settings.embedding_model, texts[i:i + BATCH])])
    return [(d, [next(vectors) for _ in d["passages"]]) for d in docs]


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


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
            except (OSError, ValueError):
                report["failed"].append(path)  # stays as it was in the index; tried again in the next run
                continue
            if doc["passages"]:
                yield doc
            else:  # an empty file: nothing to find, and an old version must go
                index.remove(idx, [path])
                report["skipped"].append(path)

    report["embedded_passages"] = 0
    groups = list(batches(documents()))
    with ThreadPoolExecutor(PARALLEL) as pool:
        for i in range(0, len(groups), PARALLEL):
            for group in pool.map(lambda docs: embed(idx, docs), groups[i:i + PARALLEL]):
                index.add(idx, group, now())
                report["embedded_passages"] += sum(len(vectors) for _, vectors in group)
    not_done = set(report["failed"] + report["skipped"])
    for kind in ("new", "changed"):
        report[kind] = [p for p in report[kind] if p not in not_done]
    report["seconds"] = round(time.monotonic() - start, 1)
    return report


def label(folder: Path, idx: index.Index) -> dict:
    """Label the documents that have no label yet: new ones, changed ones, and those that failed before.

    If the language model fails, the document stays without a label and so hidden, and the next update tries again.
    """
    start = time.monotonic()
    paths = [path for path in index.without_label(idx) if not path.startswith(UPLOADS)]
    report = {"labelled": {}, "failed": [], "left": []}
    if len(paths) > MAX_LABELS:
        return report | {"left": paths, "seconds": 0.0}
    docs = []
    for path in paths:
        try:
            docs.append(read(folder, path, idx.settings.passage_chars))
        except (OSError, ValueError):
            report["failed"].append(path)
    texts = [[index.with_title(doc["title"], text) for text in doc["passages"]] for doc in docs]
    with ThreadPoolExecutor(LABEL_PARALLEL) as pool:
        results = policy.tag_documents(texts, policy.MODEL, pool, think_first=False)
    for doc, result in zip(docs, results, strict=True):
        if "error" in result or any(row["by"] == "error" for row in result["first"]):
            report["failed"].append(doc["path"])
            continue
        index.set_needs(idx, doc["path"], result["needs"])
        report["labelled"][doc["path"]] = result["needs"]
    return report | {"seconds": round(time.monotonic() - start, 1)}
