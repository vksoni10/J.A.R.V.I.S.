"""Slowing down password guessing."""

from __future__ import annotations

import math
import time
from collections import deque
from collections.abc import Callable

from app.exceptions import TooManyRequestsError


class LoginThrottle:
    """Remembers recent failed attempts per key (a username, an IP address, ...).

    A key is locked once it has `max_failures` failures inside the sliding window. It unlocks
    by itself when the oldest of those failures ages out of the window. State lives in memory,
    so it resets when the server restarts; that is acceptable for a single-machine app.

    Trade-off: anyone who can reach the server could lock a username out by guessing wrongly on
    purpose. Because JARVIS only listens on this computer, that is an acceptable cost for
    stopping real password guessing.
    """

    def __init__(
        self,
        max_failures: int,
        window_seconds: float,
        *,
        clock: Callable[[], float] = time.monotonic,
        max_keys: int = 10_000,
    ) -> None:
        self.max_failures = max_failures
        self.window_seconds = window_seconds
        self._clock = clock
        self._max_keys = max_keys
        self._failures: dict[str, deque[float]] = {}

    def __len__(self) -> int:
        return len(self._failures)

    def _recent(self, key: str, now: float) -> deque[float] | None:
        failures = self._failures.get(key)
        if failures is None:
            return None
        while failures and now - failures[0] >= self.window_seconds:
            failures.popleft()
        if not failures:
            del self._failures[key]
            return None
        return failures

    def check(self, key: str, limit: int | None = None) -> None:
        """Raise TooManyRequestsError if the key is currently locked."""
        now = self._clock()
        failures = self._recent(key, now)
        allowed = limit if limit is not None else self.max_failures
        if failures is not None and len(failures) >= allowed:
            retry_after = max(1, math.ceil(failures[0] + self.window_seconds - now))
            raise TooManyRequestsError(
                f"Too many failed attempts. Try again in {retry_after} seconds.",
                retry_after=retry_after,
            )

    def record_failure(self, key: str) -> None:
        now = self._clock()
        failures = self._recent(key, now)
        if failures is None:
            self._make_room()
            failures = self._failures.setdefault(key, deque())
        failures.append(now)

    def reset(self, key: str) -> None:
        self._failures.pop(key, None)

    def _make_room(self) -> None:
        """Keep memory bounded so an attacker cannot grow it forever with random names."""
        if len(self._failures) < self._max_keys:
            return
        now = self._clock()
        for key in list(self._failures):
            self._recent(key, now)
        while len(self._failures) >= self._max_keys:
            del self._failures[next(iter(self._failures))]  # oldest key first
