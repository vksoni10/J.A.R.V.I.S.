"""Combining and ordering search results.

Where JARVIS uses it: merging keyword and meaning-based (vector) search results, ranking
retrieved document chunks, and giving recent items a boost in the unified search.

Reciprocal Rank Fusion (RRF) merges several ranked lists without needing their scores to be
comparable: an item earns 1 / (k + rank) from each list it appears in, so being near the top of
several lists beats being first in just one. The usual k is 60.

Complexity (n = total entries across lists): RRF and score combination O(n log n); top_k
O(n log k).
"""

from __future__ import annotations

import heapq
from collections.abc import Hashable, Iterable, Mapping, Sequence


def reciprocal_rank_fusion[K: Hashable](
    rankings: Sequence[Sequence[K]],
    *,
    k: int = 60,
    weights: Sequence[float] | None = None,
) -> list[tuple[K, float]]:
    """Merge ranked lists (best first) into one list of (item, score), best first.

    Ties are broken by the best rank the item reached in any list, then by which was seen first,
    so the result is always the same for the same input.
    """
    if weights is not None and len(weights) != len(rankings):
        raise ValueError("give exactly one weight per ranking")
    scores: dict[K, float] = {}
    best_rank: dict[K, int] = {}
    first_seen: dict[K, int] = {}
    for list_index, ranking in enumerate(rankings):
        weight = 1.0 if weights is None else weights[list_index]
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + weight / (k + rank)
            best_rank[item] = min(best_rank.get(item, rank), rank)
            first_seen.setdefault(item, len(first_seen))
    ordered = sorted(scores, key=lambda item: (-scores[item], best_rank[item], first_seen[item]))
    return [(item, scores[item]) for item in ordered]


def min_max_normalize[K: Hashable](scores: Mapping[K, float]) -> dict[K, float]:
    """Rescale scores to the range 0..1 so scores from different sources can be added.
    If every score is equal they all become 1.0."""
    if not scores:
        return {}
    low, high = min(scores.values()), max(scores.values())
    if high == low:
        return dict.fromkeys(scores, 1.0)
    return {key: (value - low) / (high - low) for key, value in scores.items()}


def combine_scores[K: Hashable](
    score_maps: Sequence[Mapping[K, float]], weights: Sequence[float] | None = None
) -> list[tuple[K, float]]:
    """Weighted sum of normalised scores from several sources, best first. An item missing from
    a source counts as 0 there."""
    if weights is not None and len(weights) != len(score_maps):
        raise ValueError("give exactly one weight per score map")
    totals: dict[K, float] = {}
    for index, scores in enumerate(score_maps):
        weight = 1.0 if weights is None else weights[index]
        for key, value in min_max_normalize(scores).items():
            totals[key] = totals.get(key, 0.0) + weight * value
    order = {key: position for position, key in enumerate(totals)}
    return sorted(totals.items(), key=lambda pair: (-pair[1], order[pair[0]]))


def recency_weight(age_seconds: float, half_life_seconds: float) -> float:
    """1.0 for something brand new, 0.5 after one half-life, 0.25 after two, and so on."""
    if half_life_seconds <= 0:
        raise ValueError("half_life_seconds must be positive")
    return 0.5 ** (max(0.0, age_seconds) / half_life_seconds)


def top_k[K: Hashable](items: Iterable[tuple[K, float]], k: int) -> list[tuple[K, float]]:
    """The k highest-scoring (item, score) pairs, best first, without sorting everything."""
    if k <= 0:
        return []
    return heapq.nlargest(k, items, key=lambda pair: pair[1])
