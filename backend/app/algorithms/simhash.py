"""SimHash: a short fingerprint where similar texts get similar fingerprints.

Where JARVIS uses it: spotting duplicate and near-duplicate text, such as the same paragraph in
two uploaded files, or the same news story from two websites, without comparing every pair.

How it works: break the text into overlapping word groups ("shingles"), hash each group to 64
bits, and let every group vote on every bit (weighted by how often it appears). The majority
vote for each bit is the fingerprint. Texts that share most shingles end up with fingerprints
that differ in only a few bits. The number of differing bits is the *Hamming distance*.

`SimHashIndex` finds near-duplicates among many fingerprints without comparing them all. To find
fingerprints within k bits of a query, split each into k + 1 slices. If two fingerprints differ
in at most k bits, at least one slice is identical (pigeonhole principle), so looking up only
the matching slices finds every candidate.

Complexity (n = indexed items, L = text length):
    simhash ............ O(L)
    hamming_distance ... O(1)
    index add/remove ... O(k)       (k + 1 slices)
    index query ........ O(k + candidates)
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from collections.abc import Hashable

FINGERPRINT_BITS = 64
_WORD = re.compile(r"\w+", re.UNICODE)


def shingles(text: str, size: int = 3) -> Counter[str]:
    """Overlapping groups of `size` words, with how often each occurs. Short texts fall back to
    single words."""
    words = _WORD.findall(text.lower())
    if not words:
        return Counter()
    if len(words) < size:
        return Counter(words)
    return Counter(" ".join(words[i : i + size]) for i in range(len(words) - size + 1))


def _token_hash(token: str) -> int:
    # Not Python's built-in hash(), which is different on every run: a fingerprint saved
    # today must still match tomorrow.
    return int.from_bytes(hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest(), "big")


def simhash(text: str, *, shingle_size: int = 3) -> int:
    """A 64-bit fingerprint of `text`. Empty text gives 0."""
    counts = shingles(text, shingle_size)
    votes = [0] * FINGERPRINT_BITS
    for token, weight in counts.items():
        hashed = _token_hash(token)
        for bit in range(FINGERPRINT_BITS):
            votes[bit] += weight if (hashed >> bit) & 1 else -weight
    fingerprint = 0
    for bit, vote in enumerate(votes):
        if vote > 0:
            fingerprint |= 1 << bit
    return fingerprint


def hamming_distance(a: int, b: int) -> int:
    """How many of the 64 bits differ."""
    return (a ^ b).bit_count()


# Measured on paragraph-sized text: a changed word or an added sentence moves the fingerprint by
# 4 to 6 bits, while unrelated texts differ by about 32 (never fewer than 16). So 6 catches
# real near-duplicates and keeps a wide safety margin from unrelated text.
DEFAULT_MAX_DISTANCE = 6


def is_near_duplicate(a: str, b: str, *, max_distance: int = DEFAULT_MAX_DISTANCE) -> bool:
    return hamming_distance(simhash(a), simhash(b)) <= max_distance


class SimHashIndex[K: Hashable]:
    def __init__(self, max_distance: int = DEFAULT_MAX_DISTANCE) -> None:
        if not 0 <= max_distance < FINGERPRINT_BITS:
            raise ValueError("max_distance must be between 0 and 63")
        self.max_distance = max_distance
        slices = max_distance + 1
        base, extra = divmod(FINGERPRINT_BITS, slices)
        self._slices: list[tuple[int, int]] = []  # (shift, mask) of each slice
        shift = 0
        for index in range(slices):
            width = base + (1 if index < extra else 0)
            self._slices.append((shift, (1 << width) - 1))
            shift += width
        self._buckets: list[dict[int, set[K]]] = [{} for _ in self._slices]
        self._fingerprints: dict[K, int] = {}
        self._order: dict[K, int] = {}
        self._counter = 0

    def __len__(self) -> int:
        return len(self._fingerprints)

    def __contains__(self, key: object) -> bool:
        return key in self._fingerprints

    def add(self, key: K, fingerprint: int) -> None:
        """Index a fingerprint under `key` (replacing an earlier one for the same key)."""
        self.remove(key)
        self._fingerprints[key] = fingerprint
        self._order[key] = self._counter
        self._counter += 1
        for bucket, (shift, mask) in zip(self._buckets, self._slices, strict=True):
            bucket.setdefault((fingerprint >> shift) & mask, set()).add(key)

    def remove(self, key: K) -> bool:
        fingerprint = self._fingerprints.pop(key, None)
        if fingerprint is None:
            return False
        del self._order[key]
        for bucket, (shift, mask) in zip(self._buckets, self._slices, strict=True):
            slot = (fingerprint >> shift) & mask
            bucket[slot].discard(key)
            if not bucket[slot]:
                del bucket[slot]
        return True

    def query(self, fingerprint: int, max_distance: int | None = None) -> list[tuple[K, int]]:
        """Indexed items within `max_distance` bits of `fingerprint`, closest first, as
        (key, distance). `max_distance` cannot exceed the one the index was built for."""
        limit = self.max_distance if max_distance is None else max_distance
        if limit > self.max_distance:
            raise ValueError(f"this index only guarantees distances up to {self.max_distance}")
        candidates: set[K] = set()
        for bucket, (shift, mask) in zip(self._buckets, self._slices, strict=True):
            candidates |= bucket.get((fingerprint >> shift) & mask, set())
        found = [
            (key, distance)
            for key in candidates
            if (distance := hamming_distance(fingerprint, self._fingerprints[key])) <= limit
        ]
        found.sort(key=lambda pair: (pair[1], self._order[pair[0]]))
        return found
