"""Timestamps must never repeat or go backwards, even on coarse clocks."""

from datetime import UTC, datetime

from app.database import models


def test_timestamps_are_strictly_increasing() -> None:
    stamps = [models.utcnow() for _ in range(20_000)]
    assert all(later > earlier for earlier, later in zip(stamps, stamps[1:], strict=False))


def test_timestamps_are_timezone_aware_utc() -> None:
    stamp = models.utcnow()
    assert stamp.tzinfo is UTC
    assert abs((datetime.now(UTC) - stamp).total_seconds()) < 5


def test_a_clock_that_stands_still_still_gives_distinct_times(monkeypatch) -> None:
    frozen = datetime(2026, 12, 12, 12, 0, tzinfo=UTC)

    class FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return frozen

    monkeypatch.setattr(models, "datetime", FrozenDatetime)
    monkeypatch.setattr(models, "_last_timestamp", datetime.min.replace(tzinfo=UTC))
    first, second, third = models.utcnow(), models.utcnow(), models.utcnow()
    assert first < second < third
