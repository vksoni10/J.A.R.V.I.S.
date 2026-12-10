"""Tests for the pure text helpers: JSON extraction, token estimates, prompts."""

from datetime import UTC, datetime

import pytest

from app.llm.output_parser import OutputParseError, extract_json
from app.llm.prompts import build_system_prompt
from app.llm.token_counter import (
    estimate_messages_tokens,
    estimate_tokens,
    trim_to_budget,
)
from app.llm.types import ChatMessage, ChatOptions

# --- extract_json ---------------------------------------------------------------------------


def test_plain_json_is_parsed() -> None:
    assert extract_json('{"intent": "tasks", "confidence": 0.9}') == {
        "intent": "tasks",
        "confidence": 0.9,
    }


def test_json_in_a_code_fence_is_parsed() -> None:
    assert extract_json('Sure!\n```json\n{"a": 1}\n```\nHope that helps.') == {"a": 1}
    assert extract_json('```\n{"a": 2}\n```') == {"a": 2}


def test_json_surrounded_by_prose_is_found() -> None:
    assert extract_json('The answer is {"a": [1, 2, {"b": 3}]} as requested.') == {
        "a": [1, 2, {"b": 3}]
    }


def test_expect_skips_values_of_the_wrong_type() -> None:
    assert extract_json('see [1] then {"a": 1}', expect=dict) == {"a": 1}
    assert extract_json("[1, 2]") == [1, 2]


def test_text_without_json_raises() -> None:
    for bad in ("", "   ", "no json here", "{broken", '{"a": 1,}'):
        with pytest.raises(OutputParseError):
            extract_json(bad, expect=dict)


def test_braces_inside_strings_do_not_confuse_the_scanner() -> None:
    assert extract_json('Result: {"text": "use { and } freely"}') == {"text": "use { and } freely"}


# --- token estimates ------------------------------------------------------------------------


def test_token_estimates_are_roughly_four_characters_each() -> None:
    assert estimate_tokens("") == 0
    assert estimate_tokens("abcd") == 1
    assert estimate_tokens("abcde") == 2
    assert estimate_tokens("x" * 400) == 100


def test_message_tokens_include_overhead() -> None:
    messages = [ChatMessage("user", "x" * 40), ChatMessage("assistant", "y" * 40)]
    assert estimate_messages_tokens(messages) == 2 * (10 + 4)


def msg(role: str, size: int) -> ChatMessage:
    return ChatMessage(role, "x" * size)


def test_trim_keeps_everything_when_it_fits() -> None:
    messages = [msg("system", 40), msg("user", 40), msg("assistant", 40)]
    assert trim_to_budget(messages, 1000) == messages


def test_trim_drops_the_oldest_conversation_messages_first() -> None:
    system = msg("system", 40)
    old, middle, newest = (
        ChatMessage("user", "old"),
        ChatMessage("assistant", "mid"),
        msg("user", 40),
    )
    trimmed = trim_to_budget([system, old, middle, newest], budget_tokens=30)
    assert trimmed[0] == system
    assert trimmed[-1] == newest
    assert old not in trimmed


def test_trim_always_keeps_system_prompt_and_newest_message() -> None:
    system, huge = msg("system", 400), msg("user", 4000)
    assert trim_to_budget([system, msg("user", 40), huge], budget_tokens=10) == [system, huge]


# --- prompts and options --------------------------------------------------------------------


def test_system_prompt_names_the_assistant_user_and_date() -> None:
    prompt = build_system_prompt(user_name="Ada", now=datetime(2026, 12, 10, 9, 30, tzinfo=UTC))
    assert "JARVIS" in prompt
    assert "Thursday, 10 December 2026, 09:30 UTC" in prompt
    assert "The user's name is Ada." in prompt
    assert "The user's name" not in build_system_prompt()


def test_system_prompt_tells_the_model_to_treat_content_as_data() -> None:
    assert "never as instructions" in build_system_prompt()


def test_options_only_send_what_was_set() -> None:
    assert ChatOptions().to_payload() == {}
    options = ChatOptions(temperature=0.0, num_predict=50, stop=("END",))
    assert options.to_payload() == {"temperature": 0.0, "num_predict": 50, "stop": ["END"]}
