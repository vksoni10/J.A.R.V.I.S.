"""The kinds of request JARVIS distinguishes, and the instructions that teach a model to tell
them apart. The router (agents/router.py) and the Supervisor build on this."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Intent = Literal["chat", "research", "documents", "tasks", "computer", "coding", "memory"]

# Each description says what the intent is AND where its border with the others lies. The borders
# are where a small model goes wrong, so they are spelled out.
INTENT_DESCRIPTIONS: dict[str, str] = {
    "chat": (
        "conversation, advice, creative writing, and explanations of general knowledge, history, "
        "science or everyday topics. Anything that can be answered from general knowledge alone, "
        "without the user's own data and without looking things up online"
    ),
    "research": (
        "needs up-to-date or outside information: news, prices, weather, sports results, "
        "reviews, product comparisons, events, or anything that changes over time and would have "
        "to be looked up online"
    ),
    "documents": (
        "about the CONTENT of files the user has uploaded or saved: contracts, PDFs, slides, "
        "meeting notes, policies, reports. The answer is inside their documents"
    ),
    "tasks": (
        "managing the user's to-do items, reminders, deadlines, calendar and schedule: adding, "
        "listing, moving, completing or cancelling them"
    ),
    "computer": (
        "DOING something on the user's computer: launching or closing apps and windows, opening, "
        "moving, renaming, sorting, zipping or deleting files and folders (a folder named "
        "Documents or Downloads is still a computer request), screenshots, the clipboard"
    ),
    "coding": (
        "writing, explaining, debugging, optimising or designing code: programming languages, "
        "queries, regular expressions, algorithms, error messages, software and database design"
    ),
    "memory": (
        "asking JARVIS to remember, note or forget a personal fact or preference, or to recall "
        "something the user told JARVIS before (their name, family, pets, likes and dislikes)"
    ),
}

# Worked examples for the instructions. They are deliberately different from every request in
# tests/eval/, which a test enforces: a model must never be scored on its own teaching examples.
FEW_SHOT_EXAMPLES: list[tuple[str, str]] = [
    ("What's a good way to fall asleep faster?", "chat"),
    ("Summarise the plot of Hamlet in two sentences", "chat"),
    ("Is the new Pixel phone out yet and what does it cost?", "research"),
    ("Which team is leading the league this season?", "research"),
    ("What does clause 4 of the agreement I uploaded actually mean?", "documents"),
    ("List the deadlines mentioned in my project brief", "documents"),
    ("Add 'renew passport' to my list for next month", "tasks"),
    ("Push my 3pm meeting to Thursday", "tasks"),
    ("Close the Spotify window", "computer"),
    ("Zip up everything in my Pictures folder", "computer"),
    ("Why does my Python script say module not found?", "coding"),
    ("How should I design the database tables for a blog?", "coding"),
    ("Hold on to this: my daughter's birthday is in May", "memory"),
    ("What was the name of my first pet that I told you about?", "memory"),
]


class IntentResult(BaseModel):
    intent: Intent
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)


def intent_system_prompt() -> str:
    definitions = "\n".join(f"- {name}: {text}" for name, text in INTENT_DESCRIPTIONS.items())
    examples = "\n".join(
        f'Message: {text}\nAnswer: {{"intent": "{intent}", "confidence": 0.9}}'
        for text, intent in FEW_SHOT_EXAMPLES
    )
    return (
        "You classify the user's message into exactly one intent.\n\n"
        f"Intents:\n{definitions}\n\n"
        "Rules for borderline cases:\n"
        "- Choose the most specific intent the message clearly needs. Choose chat only when "
        "nothing more specific applies.\n"
        "- Doing something to files or folders is computer. Asking what is INSIDE the user's "
        "documents is documents.\n"
        "- Facts that change over time (news, prices, scores, releases) are research, even when "
        "phrased as a simple question.\n"
        "- Personal facts the user shares or asks JARVIS to recall are memory, not chat.\n"
        "- Technical questions about programming or databases are coding, even when no code is "
        "shown.\n\n"
        f"Examples:\n{examples}\n\n"
        'Reply with JSON only, in the form {"intent": "...", "confidence": 0.0-1.0}.'
    )
