"""Tests for retries with backoff."""

import random

import pytest

from app.agents.retry_policies import RetryPolicy, with_retries


class Flaky:
    """Fails a set number of times, then succeeds."""

    def __init__(self, failures: int, error: type[Exception] = ConnectionError) -> None:
        self.failures = failures
        self.error = error
        self.calls = 0

    async def __call__(self) -> str:
        self.calls += 1
        if self.calls <= self.failures:
            raise self.error(f"failure {self.calls}")
        return "ok"


class Sleeps:
    def __init__(self) -> None:
        self.delays: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.delays.append(seconds)


async def test_success_on_the_first_try_needs_no_waiting() -> None:
    sleeps, op = Sleeps(), Flaky(0)
    assert await with_retries(op, RetryPolicy(), sleep=sleeps) == "ok"
    assert op.calls == 1 and sleeps.delays == []


async def test_it_retries_until_the_operation_succeeds() -> None:
    sleeps, op = Sleeps(), Flaky(2)
    policy = RetryPolicy(max_attempts=3, base_delay=1.0, jitter=0.0)
    assert await with_retries(op, policy, sleep=sleeps) == "ok"
    assert op.calls == 3 and sleeps.delays == [1.0, 2.0]  # waits grow


async def test_it_gives_up_after_the_last_attempt_and_raises_the_last_error() -> None:
    sleeps, op = Sleeps(), Flaky(10)
    with pytest.raises(ConnectionError) as info:
        await with_retries(op, RetryPolicy(max_attempts=3, jitter=0.0), sleep=sleeps)
    assert op.calls == 3 and "failure 3" in str(info.value) and len(sleeps.delays) == 2


async def test_errors_not_on_the_list_are_not_retried() -> None:
    sleeps, op = Sleeps(), Flaky(5, error=ValueError)
    policy = RetryPolicy(max_attempts=5, retry_on=(ConnectionError,))
    with pytest.raises(ValueError):
        await with_retries(op, policy, sleep=sleeps)
    assert op.calls == 1 and sleeps.delays == []


async def test_a_single_attempt_means_no_retries() -> None:
    op = Flaky(1)
    with pytest.raises(ConnectionError):
        await with_retries(op, RetryPolicy(max_attempts=1), sleep=Sleeps())
    assert op.calls == 1


async def test_waits_are_capped() -> None:
    sleeps = Sleeps()
    policy = RetryPolicy(max_attempts=8, base_delay=1.0, max_delay=5.0, jitter=0.0)
    with pytest.raises(ConnectionError):
        await with_retries(Flaky(99), policy, sleep=sleeps)
    assert sleeps.delays == [1.0, 2.0, 4.0, 5.0, 5.0, 5.0, 5.0]


async def test_jitter_stays_within_its_bounds_and_is_repeatable() -> None:
    policy = RetryPolicy(base_delay=10.0, jitter=0.1)
    first = [policy.delay_before(2, random.Random(7)) for _ in range(3)]
    second = [policy.delay_before(2, random.Random(7)) for _ in range(3)]
    assert first == second
    rng = random.Random(1)
    assert all(9.0 <= policy.delay_before(2, rng) <= 11.0 for _ in range(500))


async def test_the_on_retry_hook_reports_each_retry() -> None:
    seen: list[tuple[int, str]] = []
    policy = RetryPolicy(max_attempts=3, jitter=0.0)
    await with_retries(
        Flaky(2),
        policy,
        sleep=Sleeps(),
        on_retry=lambda attempt, error, delay: seen.append((attempt, str(error))),
    )
    assert seen == [(2, "failure 1"), (3, "failure 2")]


def test_a_policy_must_allow_at_least_one_attempt() -> None:
    with pytest.raises(ValueError):
        RetryPolicy(max_attempts=0)
