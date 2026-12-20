"""Combining searches: merge two result lists, and let a second model (a reranker) sort the best passages again."""

import logging
from time import monotonic

import httpx

from mittelrag import llm
from mittelrag.index import with_title

# The text that Qwen3-Reranker was trained with, from its model card. Our server seems to add it already: with it, the
# results were worse (scripts/04a_search_benchmark.py, split tune), so it is only used there.
RERANK_QUERY = ('<|im_start|>system\nJudge whether the Document meets the requirements based on the Query and the '
                'Instruct provided. Note that the answer can only be "yes" or "no".<|im_end|>\n<|im_start|>user\n'
                '<Instruct>: Given a web search query, retrieve relevant passages that answer the query\n'
                '<Query>: {}\n')
RERANK_PASSAGE = '<Document>: {}<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n'
RERANKER = "qwen3-reranker-4b"
CHOSEN = "both, Qwen 4B, reranker"  # decided on the validation questions, see PROGRESS.md; built in answer.find
RANK_CONSTANT = 60  # the usual value of reciprocal rank fusion: the first places count more, but not everything

# The web service sets a limit, because a person is waiting: if the reranker does not reply in time, the search goes on without
# it, and does not ask it again for a while. Benchmarks have no limit: they must never measure another search unnoticed.
LIMIT_S = None
PAUSE_S = 60
pause = {"until": 0.0}


def merge(*lists: list[dict]) -> list[dict]:
    """One list from several (reciprocal rank fusion): a passage gets 1 / (60 + place) points from each list.

    Only the places count, because BM25 scores and embedding similarities cannot be compared.
    """
    points, hits = {}, {}
    for results in lists:
        for place, hit in enumerate(results, 1):
            key = (hit["path"], hit["position"])
            points[key] = points.get(key, 0) + 1 / (RANK_CONSTANT + place)
            hits.setdefault(key, hit)
    return [hits[key] | {"score": round(points[key], 5)} for key in sorted(points, key=lambda k: -points[k])]


def rerank(question: str, hits: list[dict], first: int = 50, with_template: bool = False) -> list[dict]:
    """Sort the first passages again. The reranker reads question and passage together, so it is more exact than an
    embedding, but too slow for all passages. The others keep their order behind them.
    If it is too slow or down (see LIMIT_S), the passages keep the order of merge and are marked with "not_reranked"."""
    query, passage = (RERANK_QUERY, RERANK_PASSAGE) if with_template else ("{}", "{}")
    texts = [passage.format(with_title(h["title"], h["text"])) for h in hits[:first]]
    if not texts:
        return hits
    unsorted = [h | {"not_reranked": True} for h in hits]
    if LIMIT_S and monotonic() < pause["until"]:
        return unsorted
    try:
        scores = llm.rerank(RERANKER, query.format(question), texts, LIMIT_S)
    except httpx.HTTPError as exc:
        if not LIMIT_S:
            raise
        pause["until"] = monotonic() + PAUSE_S
        logging.getLogger(__name__).warning("reranker: %s, searching without it for %s s", type(exc).__name__, PAUSE_S)
        return unsorted
    order = sorted(range(len(texts)), key=lambda i: -scores[i])
    return [hits[i] | {"score": round(scores[i], 4)} for i in order] + hits[first:]
