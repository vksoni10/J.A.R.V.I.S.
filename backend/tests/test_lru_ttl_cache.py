"""Tests for the LRU + TTL cache."""

import random
from collections import OrderedDict

import pytest

from app.algorithms.lru_ttl_cache import LruTtlCache


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def test_the_least_recently_used_entry_is_evicted_first() -> None:
    cache: LruTtlCache[str, int] = LruTtlCache(3)
    for key, value in [("a", 1), ("b", 2), ("c", 3)]:
        cache.set(key, value)
    cache.set("d", 4)
    assert cache.keys() == ["d", "c", "b"] and cache.get("a") is None
    assert cache.stats.evictions == 1


def test_reading_an_entry_protects_it_from_eviction() -> None:
    cache: LruTtlCache[str, int] = LruTtlCache(3)
    for key, value in [("a", 1), ("b", 2), ("c", 3)]:
        cache.set(key, value)
    assert cache.get("a") == 1  # a is now the most recently used
    cache.set("d", 4)  # so b is evicted, not a
    assert cache.keys() == ["d", "a", "c"] and "b" not in cache


def test_overwriting_updates_the_value_and_counts_as_use() -> None:
    cache: LruTtlCache[str, int] = LruTtlCache(2)
    cache.set("a", 1)
    cache.set("b", 2)
    cache.set("a", 10)
    cache.set("c", 3)
    assert cache.get("a") == 10 and cache.get("b") is None and len(cache) == 2


def test_peek_and_contains_do_not_count_as_use() -> None:
    cache: LruTtlCache[str, int] = LruTtlCache(2)
    cache.set("a", 1)
    cache.set("b", 2)
    assert cache.peek("a") == 1 and "a" in cache
    cache.set("c", 3)  # a was only peeked at, so it is still the oldest
    assert "a" not in cache and cache.stats.hits == 0 and cache.stats.misses == 0


def test_entries_expire_after_their_time_to_live() -> None:
    clock = Clock()
    cache: LruTtlCache[str, int] = LruTtlCache(10, ttl_seconds=60, clock=clock)
    cache.set("a", 1)
    clock.advance(59)
    assert cache.get("a") == 1
    clock.advance(2)
    assert cache.get("a") is None
    assert cache.stats.expirations == 1 and len(cache) == 0


def test_each_entry_can_have_its_own_lifetime() -> None:
    clock = Clock()
    cache: LruTtlCache[str, int] = LruTtlCache(10, ttl_seconds=60, clock=clock)
    cache.set("short", 1, ttl=5)
    cache.set("default", 2)
    cache.set("long", 3, ttl=600)
    clock.advance(10)
    assert cache.peek("short") is None and cache.peek("default") == 2
    clock.advance(100)
    assert cache.peek("default") is None and cache.peek("long") == 3


def test_a_cache_without_a_default_lifetime_keeps_entries_unless_told_otherwise() -> None:
    clock = Clock()
    cache: LruTtlCache[str, int] = LruTtlCache(10, clock=clock)
    cache.set("forever", 1)
    cache.set("brief", 2, ttl=5)
    clock.advance(10_000)
    assert cache.peek("forever") == 1 and cache.peek("brief") is None


def test_overwriting_resets_the_lifetime_and_can_remove_it() -> None:
    clock = Clock()
    cache: LruTtlCache[str, int] = LruTtlCache(10, clock=clock)
    cache.set("a", 1, ttl=10)
    clock.advance(8)
    cache.set("a", 2, ttl=10)  # a fresh 10 seconds
    clock.advance(8)
    assert cache.peek("a") == 2
    cache.set("a", 3)  # no lifetime at all now
    clock.advance(10_000)
    assert cache.peek("a") == 3 and cache.purge_expired() == 0


def test_purging_removes_only_expired_entries_and_reports_how_many() -> None:
    clock = Clock()
    cache: LruTtlCache[int, int] = LruTtlCache(10, clock=clock)
    for key in range(5):
        cache.set(key, key, ttl=10 + key)  # expire at 10, 11, 12, 13, 14 seconds
    clock.advance(12)
    assert cache.purge_expired() == 3
    assert cache.keys() == [4, 3]
    assert cache.stats.expirations == 3


def test_a_full_cache_drops_expired_entries_before_live_ones() -> None:
    clock = Clock()
    cache: LruTtlCache[str, int] = LruTtlCache(2, clock=clock)
    cache.set("old", 1)  # this is the least recently used...
    cache.set("brief", 2, ttl=5)
    cache.get("old")  # ...no longer: now "brief" is the least recently used
    clock.advance(10)  # and "brief" has expired
    cache.set("new", 3)
    assert cache.peek("old") == 1 and cache.peek("new") == 3
    assert cache.stats.evictions == 0 and cache.stats.expirations == 1


def test_deleting_an_entry_leaves_no_stale_expiry_behind() -> None:
    clock = Clock()
    cache: LruTtlCache[str, int] = LruTtlCache(10, clock=clock)
    cache.set("a", 1, ttl=5)
    assert cache.delete("a") is True and cache.delete("a") is False
    clock.advance(100)
    assert cache.purge_expired() == 0 and cache.stats.expirations == 0


def test_get_or_set_only_computes_once_and_can_cache_none() -> None:
    cache: LruTtlCache[str, object] = LruTtlCache(5)
    calls = []

    def compute() -> object:
        calls.append(1)
        return None

    assert cache.get_or_set("k", compute) is None
    assert cache.get_or_set("k", compute) is None
    assert len(calls) == 1


def test_statistics() -> None:
    cache: LruTtlCache[str, int] = LruTtlCache(2)
    cache.set("a", 1)
    cache.get("a")
    cache.get("a")
    cache.get("missing")
    stats = cache.stats
    assert (stats.hits, stats.misses, stats.size) == (2, 1, 1)


def test_clear_and_reuse() -> None:
    cache: LruTtlCache[str, int] = LruTtlCache(2, ttl_seconds=10)
    cache.set("a", 1)
    cache.clear()
    assert len(cache) == 0 and cache.keys() == []
    cache.set("b", 2)
    assert cache.get("b") == 2


def test_invalid_settings_are_refused() -> None:
    with pytest.raises(ValueError):
        LruTtlCache(0)
    with pytest.raises(ValueError):
        LruTtlCache(5, ttl_seconds=0)
    with pytest.raises(ValueError):
        LruTtlCache(5).set("a", 1, ttl=-1)


def test_matches_a_simple_reference_model_under_random_use() -> None:
    """Compares the cache with an obviously-correct (but slow) version, step by step."""
    rng = random.Random(2026)
    clock = Clock()
    cache: LruTtlCache[int, int] = LruTtlCache(6, ttl_seconds=30, clock=clock)
    ref: OrderedDict[int, tuple[int, float]] = (
        OrderedDict()
    )  # key -> (value, expires_at); last = newest

    def ref_purge() -> None:
        for key in [k for k, (_, exp) in ref.items() if exp <= clock.now]:
            del ref[key]

    for step in range(5000):
        action = rng.choice(["set", "set", "get", "get", "delete", "wait"])
        key = rng.randrange(12)
        if action == "set":
            ttl = rng.choice([None, 5, 20, 50])
            cache.set(key, step, ttl)
            lifetime = 30 if ttl is None else ttl
            if key in ref:
                del ref[key]
            else:
                if len(ref) >= 6:
                    ref_purge()
                if len(ref) >= 6:
                    ref.popitem(last=False)  # evict the least recently used
            ref[key] = (step, clock.now + lifetime)
        elif action == "get":
            expected = None
            if key in ref:
                value, expires = ref[key]
                if expires <= clock.now:
                    del ref[key]
                else:
                    ref.move_to_end(key)
                    expected = value
            assert cache.get(key) == expected
        elif action == "delete":
            assert cache.delete(key) == (key in ref)
            ref.pop(key, None)
        else:
            clock.advance(rng.choice([1, 3, 10]))
        if step % 50 == 0:
            ref_purge()
            assert cache.keys() == list(reversed(ref))
