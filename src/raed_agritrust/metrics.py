"""Ranking metrics for the frozen retrieval evaluation protocol.

These are the operational definitions used in project reports, so each one is
restated in its own docstring and nothing here is left implicit.

The project acceptance figure Hit@5 is the MEAN of ``hit_at_k(..., 5)`` over
answerable queries. It is a per-query indicator, not the share of relevant items
inside the top five; the latter is ``precision_at_k``. The two must never be
reported under the same name.

Duplicate handling: the protocol defines recall and precision over the SET
intersection of the relevant set and the top-k window, so a chunk id repeated in
a ranking counts once, at its first position. The same rule is applied to nDCG.
Without it a duplicated id would push recall and nDCG above 1.0. The evaluation
harness additionally rejects a retriever that returns duplicate ids outright;
these functions stay safe when called on their own.

Nothing in this module imports a third-party package, and no function reads the
clock or an unseeded random source, so every value here is reproducible.
"""

from __future__ import annotations

import math
import random


def hit_at_k(ranked_ids: list[str], relevant: set[str], k: int) -> float:
    """1.0 when at least one of the first k ranked ids is relevant, else 0.0.

    This is a per-query indicator. Aggregate it with ``mean`` over answerable
    queries to obtain the reported Hit@k.
    """
    _require_non_negative_k(k)
    return 1.0 if any(item in relevant for item in ranked_ids[:k]) else 0.0


def recall_at_k(ranked_ids: list[str], relevant: set[str], k: int) -> float:
    """Share of the relevant set recovered inside the first k ranked ids.

    The numerator is a set intersection, so an id repeated inside the window
    counts once. The result can never exceed 1.0.
    """
    _require_non_negative_k(k)
    if not relevant:
        raise ValueError("recall is undefined for an empty relevant set")
    found = sum(1 for item in _unique_top_k(ranked_ids, k) if item in relevant)
    return found / len(relevant)


def precision_at_k(ranked_ids: list[str], relevant: set[str], k: int) -> float:
    """Share of the first k positions that hold a relevant, distinct chunk id.

    The numerator counts distinct relevant ids in the window; the denominator is
    ``min(k, len(ranked_ids))``. An empty ranking yields 0.0.
    """
    _require_non_negative_k(k)
    if not ranked_ids[:k]:
        return 0.0
    found = sum(1 for item in _unique_top_k(ranked_ids, k) if item in relevant)
    return found / min(k, len(ranked_ids))


def mrr_at_k(ranked_ids: list[str], relevant: set[str], k: int) -> float:
    """Reciprocal rank of the first relevant id inside the first k, else 0.0."""
    _require_non_negative_k(k)
    for position, item in enumerate(ranked_ids[:k], start=1):
        if item in relevant:
            return 1.0 / position
    return 0.0


def ndcg_at_k(ranked_ids: list[str], relevance: dict[str, float], k: int) -> float:
    """Normalised discounted cumulative gain with graded relevance.

    ``gain(id) = 2 ** rel - 1`` for ``rel = relevance.get(id, 0.0)``, discounted
    by ``log2(position + 1)``. A duplicated id contributes only at its first
    position. The ideal ranking sorts the judged ids by descending gain. When no
    judged id carries positive gain the ideal DCG is zero and this returns 0.0
    rather than raising.
    """
    _require_non_negative_k(k)
    actual = _dcg(_unique_top_k(ranked_ids, k), relevance)
    ideal_ids = sorted(
        (item for item, gain in relevance.items() if gain > 0.0),
        key=lambda item: (-relevance[item], item),
    )
    ideal = _dcg(ideal_ids[:k], relevance)
    if ideal == 0.0:
        return 0.0
    return actual / ideal


def mean(values: list[float]) -> float:
    """Arithmetic mean; rejects an empty input rather than returning zero."""
    if not values:
        raise ValueError("mean requires at least one value")
    return math.fsum(values) / len(values)


def bootstrap_mean_ci(
    values: list[float],
    *,
    seed: int = 42,
    iterations: int = 2000,
    confidence: float = 0.95,
) -> tuple[float, float]:
    """Percentile bootstrap interval for the mean, deterministic for a given seed.

    Resamples ``len(values)`` observations with replacement ``iterations`` times
    using ``random.Random(seed)`` and returns the interval between the linearly
    interpolated order statistics at ``alpha/2`` and ``1 - alpha/2``.

    This is an interval estimate, not a significance test. The project reports it
    alongside the point metric because the topic requirements state point targets
    without stating whether an interval bound must also clear the target.
    """
    _require_ci_inputs(values, iterations, confidence)
    rng = random.Random(seed)
    size = len(values)
    means = []
    for _ in range(iterations):
        total = 0.0
        for _ in range(size):
            total += values[rng.randrange(size)]
        means.append(total / size)
    means.sort()
    alpha = (1.0 - confidence) / 2.0
    return _percentile(means, alpha), _percentile(means, 1.0 - alpha)


def paired_bootstrap_delta(
    a: list[float],
    b: list[float],
    *,
    seed: int = 42,
    iterations: int = 2000,
    confidence: float = 0.95,
) -> tuple[float, float]:
    """Percentile interval for the paired mean difference ``a - b``.

    Each iteration draws one set of indices and applies it to both lists, so the
    interval reflects the pairing. This is an interval estimate for a difference,
    NOT a p-value, and it does not by itself establish that one configuration is
    better. Swapping the two inputs negates the interval bounds.
    """
    if len(a) != len(b):
        raise ValueError("paired inputs must have the same length")
    _require_ci_inputs(a, iterations, confidence)
    rng = random.Random(seed)
    size = len(a)
    deltas = []
    for _ in range(iterations):
        total = 0.0
        for _ in range(size):
            index = rng.randrange(size)
            total += a[index] - b[index]
        deltas.append(total / size)
    deltas.sort()
    alpha = (1.0 - confidence) / 2.0
    return _percentile(deltas, alpha), _percentile(deltas, 1.0 - alpha)


def _unique_top_k(ranked_ids: list[str], k: int) -> list[str]:
    """First occurrence of every id inside the top-k window, order preserved."""
    seen: set[str] = set()
    window: list[str] = []
    for item in ranked_ids[:k]:
        if item not in seen:
            seen.add(item)
            window.append(item)
    return window


def _dcg(ids: list[str], relevance: dict[str, float]) -> float:
    total = 0.0
    for position, item in enumerate(ids, start=1):
        gain = relevance.get(item, 0.0)
        if gain > 0.0:
            total += (2.0 ** gain - 1.0) / math.log2(position + 1)
    return total


def _percentile(sorted_values: list[float], fraction: float) -> float:
    """Linearly interpolate between order statistics of an ascending list."""
    if fraction <= 0.0:
        return sorted_values[0]
    if fraction >= 1.0:
        return sorted_values[-1]
    position = fraction * (len(sorted_values) - 1)
    lower = int(math.floor(position))
    upper = min(lower + 1, len(sorted_values) - 1)
    weight = position - lower
    return sorted_values[lower] * (1.0 - weight) + sorted_values[upper] * weight


def _require_non_negative_k(k: int) -> None:
    if k < 0:
        raise ValueError("k must be non-negative")


def _require_ci_inputs(values: list[float], iterations: int, confidence: float) -> None:
    if not values:
        raise ValueError("at least one observation is required")
    if iterations < 1:
        raise ValueError("iterations must be at least 1")
    if not 0.0 < confidence < 1.0:
        raise ValueError("confidence must lie strictly between 0 and 1")
