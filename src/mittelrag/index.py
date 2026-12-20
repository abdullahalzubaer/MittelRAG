"""The search index: one Qdrant collection per dataset. Every passage is one point with two vectors and its text.

    meaning   2,560 numbers from the embedding model, for dense retrieval
    words     word number and weight, for the keyword search (BM25)

Both are in the same point, so a deleted document disappears from both searches at once.
"""

import os
import re
import uuid
import zlib
from collections import Counter
from dataclasses import asdict, dataclass

import Stemmer
from bm25s.stopwords import STOPWORDS_EN, STOPWORDS_GERMAN
from qdrant_client import QdrantClient
from qdrant_client import models as m

from mittelrag import llm, policy

URL = os.environ.get("QDRANT_URL", "http://localhost:6333")  # in Docker, the database has another address
FILLER = {"english": set(STOPWORDS_EN), "german": set(STOPWORDS_GERMAN)}
K1, B = 1.2, 0.75  # BM25's usual values: how much repeated words and the passage length count
POINTS_PER_REQUEST = 256
EXACT = True  # see nearest(); only a benchmark switches it off
# Exactly the text from the model card of Qwen3-Embedding: with our own wording, the search found far fewer documents
# (docs/step2_connector.md, D8). Only the question gets it, not the passages.
QUERY = "Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery:{}"

VECTORS: dict[tuple[str, str], list[float]] = {}  # (model, question): vectors that a benchmark got in advance, many at once


@dataclass(frozen=True)
class Settings:
    language: str
    embedding_model: str
    passage_chars: int
    average_words: int  # words per passage, without filler words; BM25 compares each passage with it


EMBEDDING_MODEL = "Qwen/Qwen3-Embedding-4B"
PASSAGE_CHARS = 800  # see docs/step2_connector.md, D4
SETTINGS = {  # last number: average words per passage, measured on our documents
    "enterprise": Settings("english", EMBEDDING_MODEL, PASSAGE_CHARS, 86),
    "wix": Settings("english", EMBEDDING_MODEL, PASSAGE_CHARS, 80),
    "german": Settings("german", EMBEDDING_MODEL, PASSAGE_CHARS, 48),
}


@dataclass(frozen=True)
class Index:
    client: QdrantClient
    name: str
    settings: Settings


def open_index(name: str, settings: Settings | None = None, client: QdrantClient | None = None) -> Index:
    """Open or create an index. Other settings than the ones it was built with are an error: results would be mixed."""
    settings = settings or SETTINGS[name]
    client = client or QdrantClient(URL, timeout=60)
    if not client.collection_exists(name):
        size = len(llm.embed(settings.embedding_model, ["How long is a vector of this model?"])[0])
        client.create_collection(
            name, metadata=asdict(settings),
            vectors_config={"meaning": m.VectorParams(size=size, distance=m.Distance.COSINE,
                                                      datatype=m.Datatype.FLOAT16)},  # half the memory
            sparse_vectors_config={"words": m.SparseVectorParams(modifier=m.Modifier.IDF)})  # rare words count more
        client.create_payload_index(name, "path", m.PayloadSchemaType.KEYWORD)  # finds a document's passages quickly
    built_with = client.get_collection(name).config.metadata
    if built_with != asdict(settings):
        raise ValueError(f"'{name}' was built with {built_with}, not {asdict(settings)}: delete it to build a new one")
    return Index(client, name, settings)


# --- words -----------------------------------------------------------------------------------------------------------

def stems(text: str, language: str) -> list[str]:
    """Words in their basic form ('Rechnungen' = 'Rechnung'), without filler words and single letters."""
    words = [w for w in re.findall(r"\w+", text.lower()) if w not in FILLER[language] and (len(w) > 1 or w.isdigit())]
    return Stemmer.Stemmer(language).stemWords(words)


def word_number(word: str) -> int:
    """A fixed number per word, so no word list has to be kept. Two words rarely get the same one."""
    return zlib.crc32(word.encode())


def word_vector(text: str, settings: Settings) -> m.SparseVector:
    """The BM25 weight of every word in a passage: higher if the word is repeated or the passage is short."""
    words = stems(text, settings.language)
    length = K1 * (1 - B + B * len(words) / settings.average_words)
    weights = {}
    for word, n in Counter(words).items():
        number = word_number(word)
        weights[number] = weights.get(number, 0) + n * (K1 + 1) / (n + length)
    return m.SparseVector(indices=list(weights), values=list(weights.values()))


def with_title(title: str, text: str) -> str:
    """Later passages of a document often do not say what it is about, so the title is put in front."""
    return text if text.startswith(title) else f"{title}\n{text}"


# --- changes ---------------------------------------------------------------------------------------------------------

def documents(index: Index) -> dict[str, str]:
    """{path: checksum} of all documents. A document that was only stored in part gets an empty checksum."""
    found, offset = {}, None
    while True:
        points, offset = index.client.scroll(index.name, limit=10_000, offset=offset,
                                             with_payload=["path", "position", "sha256"])
        for p in points:
            found.setdefault(p.payload["path"], "")
            if p.payload["position"] == 0:
                found[p.payload["path"]] = p.payload["sha256"]
        if offset is None:
            return found


def remove(index: Index, paths: list[str]):
    """Remove documents with all their passages."""
    if paths:
        index.client.delete(index.name, wait=True, points_selector=m.Filter(
            must=[m.FieldCondition(key="path", match=m.MatchAny(any=paths))]))


def add(index: Index, docs: list[tuple[dict, list[list[float]]]], now: str):
    """Add documents with their embeddings, replacing old versions.

    The first passage of each document is stored last. If the program stops in between, the document has no
    first passage, and the next run sees that it is incomplete.
    """
    remove(index, [doc["path"] for doc, _ in docs])
    points = []
    for doc, vectors in docs:
        for i, (text, vector) in enumerate(zip(doc["passages"], vectors, strict=True)):
            points.append(m.PointStruct(
                id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{doc['path']}#{i}")),
                vector={"meaning": vector, "words": word_vector(with_title(doc["title"], text), index.settings)},
                payload={"path": doc["path"], "position": i, "title": doc["title"], "text": text,
                         "sha256": doc["sha256"], "indexed_at": now}))
    points.sort(key=lambda p: -p.payload["position"])
    for i in range(0, len(points), POINTS_PER_REQUEST):
        index.client.upsert(index.name, points[i:i + POINTS_PER_REQUEST], wait=True)


def set_note(index: Index, path: str, note: dict):
    """Store a note with a document. A changed document loses it with its old passages."""
    index.client.set_payload(index.name, note, wait=True, points=m.Filter(must=[of_document(path)]))


def set_needs(index: Index, path: str, needed: list[str]):
    """Store which rights a reader needs. Without this note a document is hidden from every role."""
    set_note(index, path, {"needs": needed})


def of_document(path: str) -> m.FieldCondition:
    return m.FieldCondition(key="path", match=m.MatchValue(value=path))


def describe(index: Index, path: str) -> dict | None:
    """Title, number of passages, label and suggested label of one document, or None if it is not in the index."""
    points, _ = index.client.scroll(index.name, m.Filter(must=[of_document(path)]), limit=1000,
                                    with_payload=["title", "file_name", "sha256", "needs", "suggestion"])
    if not points:
        return None
    note = points[0].payload
    return {"path": path, "name": note.get("file_name") or path.split("/")[-1], "title": note["title"], "sha256": note["sha256"], "passages": len(points),
            "needs": note.get("needs", []),
            "suggestion": note.get("suggestion")}


def without_label(index: Index) -> list[str]:
    """Paths of the documents that nobody can find yet, because they have no label."""
    paths, offset = set(), None
    while True:
        points, offset = index.client.scroll(
            index.name, m.Filter(must=[m.IsEmptyCondition(is_empty=m.PayloadField(key="needs"))]),
            limit=5000, offset=offset, with_payload=["path"])
        paths |= {p.payload["path"] for p in points}
        if offset is None:
            return sorted(paths)


# --- search ----------------------------------------------------------------------------------------------------------

def readable(role: str | None, path: str | None = None) -> m.Filter | None:
    """The filter for a role: the document is labelled and needs no right that the role does not have. With a path, only
    this document is searched, with the same rights.

    The database applies it during the search, so a forbidden passage never leaves it. None = no role, everything is
    searched: only for the evaluation, never for a user.
    """
    only = [of_document(path)] if path else []
    if role is None:
        return m.Filter(must=only) if only else None
    allowed = policy.ROLES[role]
    return m.Filter(must=[*only, m.FieldCondition(key="needs", match=m.MatchAny(any=sorted(allowed)))],
                    must_not=[m.FieldCondition(key="needs", match=m.MatchAny(any=sorted(set(policy.LABELS) - allowed)))])


def passages(points) -> list[dict]:
    return [{"path": p.payload["path"], "position": p.payload["position"], "title": p.payload["title"],
             "text": p.payload["text"], "needs": p.payload.get("needs", []), "score": round(p.score, 4)} for p in points]


def keyword_search(index: Index, question: str, k: int = 10, role: str | None = None,
                   path: str | None = None) -> list[dict]:
    """The k best passages by shared words (BM25). Every word of the question has weight 1."""
    numbers = sorted({word_number(w) for w in stems(question, index.settings.language)})
    if not numbers:
        return []
    query = m.SparseVector(indices=numbers, values=[1.0] * len(numbers))
    return passages(index.client.query_points(index.name, query, using="words", limit=k,
                                                query_filter=readable(role, path)).points)


def nearest(index: Index, vector: list[float], k: int, role: str | None = None, path: str | None = None,
            exact: bool | None = None) -> list[dict]:
    """The k passages whose embeddings are closest to a vector.

    The exact search (EXACT) compares the vector with every readable passage. The usual approximate search skips most of them and is made for
    millions of passages. Here it saved 7 to 8 ms but did not find the German price list among the English documents, although it is
    the best match (docs/step6_difficult.md).
    """
    return passages(index.client.query_points(index.name, vector, using="meaning", limit=k, query_filter=readable(role, path),
                                              search_params=m.SearchParams(exact=EXACT if exact is None else exact)).points)


def embedding_search(index: Index, question: str, k: int = 10, role: str | None = None,
                     path: str | None = None) -> list[dict]:
    """Dense retrieval: the k passages whose embeddings are closest to the question."""
    model = index.settings.embedding_model
    vector = VECTORS.get((model, question)) or llm.embed(model, [QUERY.format(question)])[0]
    return nearest(index, vector, k, role, path)
