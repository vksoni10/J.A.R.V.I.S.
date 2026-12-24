"""Memory estimates warn at the configured threshold and refuse loads that cannot fit."""

from types import SimpleNamespace

import pytest

from app.monitoring.resource_guard import ModelLoadRefused, ResourceGuard


def test_memory_status_reports_warning_at_configured_threshold(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.monitoring.resource_guard.psutil.virtual_memory",
        lambda: SimpleNamespace(total=16_000, available=2_000, percent=88.0),
    )
    status = ResourceGuard(80).status()
    assert status.warning and status.used_percent == 88.0
    assert status.warning_threshold_percent == 80


def test_model_load_is_refused_when_estimated_memory_exceeds_available(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.monitoring.resource_guard.psutil.virtual_memory",
        lambda: SimpleNamespace(total=8_000_000_000, available=1_000_000_000, percent=87.5),
    )
    with pytest.raises(ModelLoadRefused, match="lighter"):
        ResourceGuard().check_model_load(1_000_000_000)


def test_model_load_that_fits_is_allowed(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.monitoring.resource_guard.psutil.virtual_memory",
        lambda: SimpleNamespace(total=16_000_000_000, available=12_000_000_000, percent=25.0),
    )
    assert not ResourceGuard().check_model_load(2_000_000_000).warning
