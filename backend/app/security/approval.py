"""Canonical action fingerprints used to bind approval to the exact proposed action."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def action_hash(user_id: int, tool: str, arguments: dict[str, Any]) -> str:
    payload = json.dumps(
        {"user_id": user_id, "tool": tool, "arguments": arguments},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()
