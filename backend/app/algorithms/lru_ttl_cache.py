"""A cache that evicts the least recently used entries and lets old entries expire.

Where JARVIS uses it: remembering web search results, embeddings and API answers for a while, so
repeated questions are instant and free, without letting memory grow forever.

How it works: a dictionary finds an entry in O(1); a doubly linked list keeps entries in order of
use (most recent at the front), so the least recently used one is always at the back; and a
priority queue ordered by expiry time lets expired entries be removed without scanning everything.

Complexity (n = entries):
    get, set, delete, peek, contains ... O(1)   (set and delete with a TTL: O(log n))
    purge_expired ...................... O(k log n) to remove k expired entries
    space .............................. O(n)

Not thread-safe: use it from one thread (JARVIS's event loop).
"""

from __future__ import annotations

import time
from collections.abc import Callable, Hashable
from dataclasses import dataclass
from typing import Any

from app.algorithms.priority_queue import PriorityQueue

_MISSING: Any = object()


class _Node:
    __slots__ = ("expires_at", "key", "next", "prev", "value")

    def __init__(self, key: Any = None, value: Any = None, expires_at: float | None = None) -> None:
        self.key = key
        self.value = value
        self.expires_at = expires_at
        self.prev: Any = None
        self.next: Any = None


@dataclass(frozen=True)
class CacheStats:
    hits: int
    misses: int
    evictions: int  # pushed out because the cache was full
    expirations: int  # removed because their time was up
    size: int


class LruTtlCache[K: Hashable, V]:
    def __init__(
        self,
        max_size: int,
        ttl_seconds: float | None = None,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if max_size < 1:
            raise ValueError("max_size must be at least 1")
        if ttl_seconds is not None and ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive (or None for no expiry)")
        self.max_size = max_size
        self.ttl_seconds = ttl_seconds
        self._clock = clock
        self._nodes: dict[K, _Node] = {}
        self._head = _Node()  # sentinel: the entry after it is the most recently used
        self._tail = _Node()  # sentinel: the entry before it is the least recently used
        self._head.next = self._tail
        self._tail.prev = self._head
        self._deadlines: PriorityQueue[K] = PriorityQueue()  # only entries that can expire
        self._hits = self._misses = self._evictions = self._expirations = 0

    # --- the linked list ------------------------------------------------------------------

    @staticmethod
    def _unlink(node: _Node) -> None:
        node.prev.next = node.next
        node.next.prev = node.prev

    def _push_front(self, node: _Node) -> None:
        node.prev = self._head
        node.next = self._head.next
        self._head.next.prev = node
        self._head.next = node

    @staticmethod
    def _expired(node: _Node, now: float) -> bool:
        return node.expires_at is not None and node.expires_at <= now

    # --- reading --------------------------------------------------------------------------

    def get(self, key: K, default: V | None = None) -> V | None:
        """The value, or `default`. Reading makes the entry the most recently used."""
        node = self._nodes.get(key)
        if node is None:
            self._misses += 1
            return default
        if self._expired(node, self._clock()):
            self._drop(key)
            self._expirations += 1
            self._misses += 1
            return default
        self._unlink(node)
        self._push_front(node)
        self._hits += 1
        value: V = node.value
        return value

    def peek(self, key: K, default: V | None = None) -> V | None:
        """Like get, but changes nothing: no recency update and no statistics."""
        node = self._nodes.get(key)
        if node is None or self._expired(node, self._clock()):
            return default
        value: V = node.value
        return value

    def __contains__(self, key: object) -> bool:
        node = self._nodes.get(key)  # type: ignore[arg-type]
        return node is not None and not self._expired(node, self._clock())

    def __len__(self) -> int:
        self.purge_expired()
        return len(self._nodes)

    def keys(self) -> list[K]:
        """Live keys, most recently used first."""
        self.purge_expired()
        keys: list[K] = []
        node = self._head.next
        while node is not self._tail:
            keys.append(node.key)
            node = node.next
        return keys

    @property
    def stats(self) -> CacheStats:
        return CacheStats(
            self._hits, self._misses, self._evictions, self._expirations, len(self._nodes)
        )

    # --- writing --------------------------------------------------------------------------

    def set(self, key: K, value: V, ttl: float | None = None) -> None:
        """Store a value. `ttl` overrides the cache's default lifetime for this entry."""
        lifetime = ttl if ttl is not None else self.ttl_seconds
        if lifetime is not None and lifetime <= 0:
            raise ValueError("ttl must be positive")
        expires_at = None if lifetime is None else self._clock() + lifetime

        node = self._nodes.get(key)
        if node is not None:
            node.value = value
            node.expires_at = expires_at
            self._unlink(node)
            self._push_front(node)
        else:
            if len(self._nodes) >= self.max_size:
                self.purge_expired()  # making room is cheaper if something has already expired
            if len(self._nodes) >= self.max_size:
                self._drop(self._tail.prev.key)
                self._evictions += 1
            node = _Node(key, value, expires_at)
            self._nodes[key] = node
            self._push_front(node)

        if expires_at is None:
            self._deadlines.discard(key)
        else:
            self._deadlines.upsert(key, expires_at)

    def get_or_set(self, key: K, factory: Callable[[], V], ttl: float | None = None) -> V:
        """The cached value, or compute it with `factory()`, store it and return it."""
        value: Any = self.get(key, _MISSING)
        if value is _MISSING:
            value = factory()
            self.set(key, value, ttl)
        return value

    def delete(self, key: K) -> bool:
        if key not in self._nodes:
            return False
        self._drop(key)
        return True

    def _drop(self, key: K) -> None:
        node = self._nodes.pop(key)
        self._unlink(node)
        self._deadlines.discard(key)

    def purge_expired(self) -> int:
        """Remove every expired entry now. Returns how many were removed."""
        now = self._clock()
        purged = 0
        while self._deadlines and self._deadlines.peek_priority() <= now:
            key = self._deadlines.pop()
            self._unlink(self._nodes.pop(key))
            purged += 1
        self._expirations += purged
        return purged

    def clear(self) -> None:
        self._nodes.clear()
        self._deadlines.clear()
        self._head.next = self._tail
        self._tail.prev = self._head
