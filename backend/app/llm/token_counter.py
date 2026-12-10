"""Rough token counting, for deciding how much conversation fits in the model's memory.

This is an estimate (about four characters per token for English). Ollama reports the exact
numbers after each reply; this is only used *before* a request, to avoid overflowing the context
window. Standard library only.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from app.llm.types import ChatMessage

CHARS_PER_TOKEN = 4
MESSAGE_OVERHEAD_TOKENS = 4  # role markers and separators around each message


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text) / CHARS_PER_TOKEN) if text else 0


def estimate_message_tokens(message: ChatMessage) -> int:
    return estimate_tokens(message.content) + MESSAGE_OVERHEAD_TOKENS


def estimate_messages_tokens(messages: Sequence[ChatMessage]) -> int:
    return sum(estimate_message_tokens(m) for m in messages)


def trim_to_budget(messages: Sequence[ChatMessage], budget_tokens: int) -> list[ChatMessage]:
    """Drop the oldest conversation messages until the rest fit in `budget_tokens`.

    System messages are always kept, and so is the newest message, even if that alone is over
    budget (a long question must still be asked).
    """
    system = [m for m in messages if m.role == "system"]
    others = [m for m in messages if m.role != "system"]
    used = estimate_messages_tokens(system)
    kept: list[ChatMessage] = []
    for message in reversed(others):
        cost = estimate_message_tokens(message)
        if kept and used + cost > budget_tokens:
            break
        kept.append(message)
        used += cost
    kept.reverse()
    return system + kept
