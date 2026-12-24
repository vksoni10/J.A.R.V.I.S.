"""Small local metrics snapshot used by the authenticated HUD."""

from __future__ import annotations

from pathlib import Path
from typing import TypedDict

import psutil


class MetricsSnapshot(TypedDict):
    cpu_percent: float
    memory_percent: float
    memory_used_bytes: int
    memory_total_bytes: int
    disk_percent: float
    disk_used_bytes: int
    disk_total_bytes: int


def collect_metrics(storage_path: Path) -> MetricsSnapshot:
    """Return host CPU, RAM and the disk containing local JARVIS storage."""
    memory = psutil.virtual_memory()
    disk = psutil.disk_usage(str(storage_path))
    return {
        "cpu_percent": psutil.cpu_percent(interval=None),
        "memory_percent": memory.percent,
        "memory_used_bytes": memory.used,
        "memory_total_bytes": memory.total,
        "disk_percent": disk.percent,
        "disk_used_bytes": disk.used,
        "disk_total_bytes": disk.total,
    }
