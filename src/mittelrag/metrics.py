"""Measures for the benchmarks, with 95 % intervals."""

import random


def recall(found: list[str], correct: list[str], k: int = 10) -> float:
    """Share of the correct documents that are among the first k documents found."""
    return len(set(found[:k]) & set(correct)) / len(correct)


def first_hit(found: list[str], correct: list[str], k: int = 10) -> float:
    """1 if the first document is correct, 1/2 if the second is the first correct one, and so on; 0 after place k.
    The mean over all questions is the MRR (mean reciprocal rank)."""
    return next((1 / place for place, doc in enumerate(found[:k], 1) if doc in correct), 0.0)


def mean(values: list[float]) -> float:
    return sum(values) / len(values)


def interval(values: list[float], n: int = 2000, seed: int = 42) -> tuple[float, float]:
    """95 % bootstrap interval of the mean: draw the questions again with replacement n times and leave out the lowest
    and the highest 2.5 % of the means. For the difference of two methods, give the difference per question."""
    rng = random.Random(seed)
    means = sorted(mean(rng.choices(values, k=len(values))) for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n) - 1]
