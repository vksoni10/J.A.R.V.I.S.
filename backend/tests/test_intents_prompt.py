"""Tests for the instructions that teach a model to classify requests."""

import json
from pathlib import Path

from app.llm.intents import (
    FEW_SHOT_EXAMPLES,
    INTENT_DESCRIPTIONS,
    IntentResult,
    intent_system_prompt,
)

EVAL_DIR = Path(__file__).parent / "eval"
ALL_INTENTS = ["chat", "research", "documents", "tasks", "computer", "coding", "memory"]


def eval_texts() -> set[str]:
    texts: set[str] = set()
    for name in ("routing_eval.json", "routing_holdout.json"):
        for case in json.loads((EVAL_DIR / name).read_text(encoding="utf-8"))["cases"]:
            texts.add(case["text"].strip().lower())
    return texts


def test_every_intent_is_described_and_has_worked_examples() -> None:
    assert list(INTENT_DESCRIPTIONS) == ALL_INTENTS
    for intent in ALL_INTENTS:
        assert sum(1 for _, i in FEW_SHOT_EXAMPLES if i == intent) >= 2, intent


def test_teaching_examples_never_appear_in_the_evaluation_sets() -> None:
    leaked = [text for text, _ in FEW_SHOT_EXAMPLES if text.strip().lower() in eval_texts()]
    assert leaked == [], f"a model must not be scored on its own teaching examples: {leaked}"


def test_the_prompt_contains_the_definitions_rules_and_examples() -> None:
    prompt = intent_system_prompt()
    for intent in ALL_INTENTS:
        assert f"- {intent}:" in prompt
    for text, intent in FEW_SHOT_EXAMPLES:
        assert text in prompt and f'"intent": "{intent}"' in prompt
    assert "Documents or Downloads is still a computer request" in prompt
    assert "Reply with JSON only" in prompt


def test_example_answers_fit_the_result_schema() -> None:
    for _, intent in FEW_SHOT_EXAMPLES:
        assert IntentResult(intent=intent, confidence=0.9).intent == intent
