"""Retrying operations that can fail for a moment (a busy model, a brief timeout).

Waits longer after each failure (exponential backoff) with a little randomness (jitter), so
that many callers do not all retry at the same instant. Retries only for the kinds of failure
you list: retrying an error that will never go away just wastes time.
"""

from __future__ import annotations

import asyncio
import logging
import random
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 3  # the first try counts as an attempt
    base_delay: float = 0.5  # seconds to wait before the second attempt
    max_delay: float = 10.0
    multiplier: float = 2.0  # each wait is this many times the one before
    jitter: float = 0.1  # randomise each wait by up to +/- this fraction
    retry_on: tuple[type[BaseException], ...] = (Exception,)

    def __post_init__(self) -> None:
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")

    def delay_before(self, attempt: int, rng: random.Random | None = None) -> float:
        """Seconds to wait before attempt number `attempt` (2 for the first retry)."""
        delay = min(self.max_delay, self.base_delay * self.multiplier ** (attempt - 2))
        if self.jitter:
            delay *= 1 + (rng or random).uniform(-self.jitter, self.jitter)
        return max(0.0, delay)


async def with_retries[T](
    operation: Callable[[], Awaitable[T]],
    policy: RetryPolicy,
    *,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    rng: random.Random | None = None,
    on_retry: Callable[[int, BaseException, float], None] | None = None,
) -> T:
    """Run `operation()`, retrying per `policy`. Raises the last error if every attempt fails."""
    attempt = 1
    while True:
        try:
            return await operation()
        except policy.retry_on as error:
            if attempt >= policy.max_attempts:
                raise
            attempt += 1
            delay = policy.delay_before(attempt, rng)
            logger.info(
                "Attempt %d failed (%s); retrying in %.2f s",
                attempt - 1,
                type(error).__name__,
                delay,
            )
            if on_retry is not None:
                on_retry(attempt, error, delay)
            await sleep(delay)
