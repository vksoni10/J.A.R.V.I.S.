"""Tests for result ranking helpers."""

import pytest

from app.algorithms.ranking import (
    combine_scores,
    min_max_normalize,
    recency_weight,
    reciprocal_rank_fusion,
    top_k,
)


def close(a: float, b: float) -> bool:
    return abs(a - b) < 1e-12


def test_rrf_rewards_items_that_appear_high_in_several_lists() -> None:
    merged = reciprocal_rank_fusion([["a", "b", "c"], ["b", "c", "d"]])
    assert [item for item, _ in merged] == ["b", "c", "a", "d"]
    scores = dict(merged)
    assert close(scores["b"], 1 / 62 + 1 / 61)
    assert close(scores["a"], 1 / 61) and close(scores["d"], 1 / 63)


def test_rrf_accepts_weights_and_a_different_k() -> None:
    merged = dict(reciprocal_rank_fusion([["a"], ["b"]], weights=[3.0, 1.0], k=0))
    assert close(merged["a"], 3.0) and close(merged["b"], 1.0)
    order = [item for item, _ in reciprocal_rank_fusion([["x"], ["y"]], weights=[1.0, 2.0])]
    assert order == ["y", "x"]


def test_rrf_ties_are_resolved_the_same_way_every_time() -> None:
    # Same score; "x" was seen first.
    assert [i for i, _ in reciprocal_rank_fusion([["x"], ["y"]])] == ["x", "y"]
    # Same score, but "q" reached a better rank somewhere.
    assert [i for i, _ in reciprocal_rank_fusion([["p", "q"], ["q", "p"]])] == ["p", "q"]


def test_rrf_edge_cases() -> None:
    assert reciprocal_rank_fusion([]) == [] and reciprocal_rank_fusion([[], []]) == []
    assert reciprocal_rank_fusion([["only"]]) == [("only", 1 / 61)]
    with pytest.raises(ValueError):
        reciprocal_rank_fusion([["a"], ["b"]], weights=[1.0])


def test_min_max_normalisation() -> None:
    assert min_max_normalize({"a": 10.0, "b": 20.0, "c": 30.0}) == {"a": 0.0, "b": 0.5, "c": 1.0}
    assert min_max_normalize({"a": 5.0, "b": 5.0}) == {"a": 1.0, "b": 1.0}
    assert min_max_normalize({}) == {}


def test_combining_scores_from_different_scales() -> None:
    keyword = {"a": 100.0, "b": 50.0, "c": 0.0}  # a made-up scale
    vector = {"a": 0.1, "b": 0.9}  # a different scale; "c" is missing here
    combined = dict(combine_scores([keyword, vector]))
    assert (
        close(combined["a"], 1.0 + 0.0)
        and close(combined["b"], 0.5 + 1.0)
        and close(combined["c"], 0.0)
    )
    assert [k for k, _ in combine_scores([keyword, vector])] == ["b", "a", "c"]
    weighted = combine_scores([keyword, vector], weights=[10.0, 1.0])
    assert [k for k, _ in weighted] == ["a", "b", "c"]
    with pytest.raises(ValueError):
        combine_scores([keyword], weights=[1.0, 2.0])


def test_recency_halves_every_half_life() -> None:
    day = 86_400.0
    assert recency_weight(0, day) == 1.0
    assert close(recency_weight(day, day), 0.5)
    assert close(recency_weight(2 * day, day), 0.25)
    assert recency_weight(-50, day) == 1.0  # clock skew: never above 1
    with pytest.raises(ValueError):
        recency_weight(1, 0)


def test_top_k() -> None:
    items = [("a", 1.0), ("b", 5.0), ("c", 3.0), ("d", 4.0)]
    assert top_k(items, 2) == [("b", 5.0), ("d", 4.0)]
    assert top_k(items, 10) == sorted(items, key=lambda p: -p[1])
    assert top_k(items, 0) == [] and top_k([], 3) == []
    assert top_k(iter(items), 1) == [("b", 5.0)]  # works on any iterable
