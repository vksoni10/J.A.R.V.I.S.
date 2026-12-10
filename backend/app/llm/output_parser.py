"""Pulling JSON out of model replies. Standard library only.

Small models often wrap JSON in prose or code fences even when told not to. This module is
forgiving about that, so the rest of the code can rely on getting a clean value or a clear error.
"""

from __future__ import annotations

import json
import re
from typing import Any

_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)
_MAX_SCAN_CHARS = 100_000


class OutputParseError(ValueError):
    """The model's reply did not contain usable JSON."""


def extract_json(text: str, *, expect: type | None = None) -> Any:
    """Find the first JSON value in `text` (optionally of a given type, e.g. dict).

    Handles: plain JSON, JSON inside ``` fences, and JSON surrounded by explanatory text.
    """
    candidate = text.strip()
    if not candidate:
        raise OutputParseError("The reply was empty.")
    candidate = candidate[:_MAX_SCAN_CHARS]

    fenced = _FENCE.search(candidate)
    if fenced:
        candidate = fenced.group(1).strip()

    try:
        value = json.loads(candidate)
    except json.JSONDecodeError:
        pass
    else:
        if expect is None or isinstance(value, expect):
            return value

    decoder = json.JSONDecoder()
    for start, char in enumerate(candidate):
        if char in "{[":
            try:
                value, _ = decoder.raw_decode(candidate[start:])
            except json.JSONDecodeError:
                continue
            if expect is None or isinstance(value, expect):
                return value
    wanted = f" {expect.__name__}" if expect is not None else ""
    raise OutputParseError(f"No valid JSON{wanted} was found in the reply.")
