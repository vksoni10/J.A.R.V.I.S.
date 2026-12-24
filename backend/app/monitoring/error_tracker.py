"""Bounded reader for the application's existing redacted JSON log file."""

from __future__ import annotations

import json
from collections import deque
from pathlib import Path
from typing import Any

from app.monitoring.logger import redact


def recent_log_entries(path: Path, limit: int = 100, level: str = "ALL") -> list[dict[str, Any]]:
    """Read a bounded tail and expose only the fields needed by the Logs page."""
    if not path.is_file():
        return []
    wanted = level.upper()
    try:
        with path.open(encoding="utf-8", errors="replace") as stream:
            lines = deque(stream, maxlen=max(1, min(limit, 500)))
    except OSError:
        return []

    entries = []
    for line in lines:
        try:
            record = json.loads(line)
        except (json.JSONDecodeError, TypeError):
            continue
        if not isinstance(record, dict):
            continue
        record_level = str(record.get("level", "INFO")).upper()
        if wanted != "ALL" and record_level != wanted:
            continue
        entries.append(
            {
                "time": record.get("time"),
                "level": record_level,
                "logger": str(record.get("logger", "jarvis"))[:120],
                "request_id": str(record.get("request_id", "-"))[:32],
                "message": redact(str(record.get("message", "")))[:1000],
            }
        )
    return entries[-limit:]
