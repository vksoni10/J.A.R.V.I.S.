"""The kinds of request JARVIS distinguishes. Step 10's router builds on this."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Intent = Literal["chat", "research", "documents", "tasks", "computer", "coding", "memory"]

INTENT_DESCRIPTIONS: dict[str, str] = {
    "chat": "casual conversation, greetings, opinions, general questions answerable from knowledge",
    "research": "needs current information from the internet: news, latest developments, lookups",
    "documents": "a question about the user's own uploaded documents or files' contents",
    "tasks": "reminders, to-do items, schedules and anything about the user's tasks",
    "computer": "operating the computer: open an application, organise or find files",
    "coding": "writing, explaining, debugging or reviewing code, errors and algorithms",
    "memory": "asking JARVIS to remember something or recall something it was told before",
}


class IntentResult(BaseModel):
    intent: Intent
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)


def intent_system_prompt() -> str:
    lines = "\n".join(f"- {name}: {text}" for name, text in INTENT_DESCRIPTIONS.items())
    return (
        "Classify the user's message into exactly one intent.\n"
        f"Intents:\n{lines}\n"
        'Reply with JSON only, for example {"intent": "tasks", "confidence": 0.9}.'
    )
