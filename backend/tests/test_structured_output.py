"""Tests for structured output: parsing, validation and the repair retry."""

from functools import partial

import pytest
from fake_ollama import FakeOllama

from app.exceptions import LlmOutputError
from app.llm.intents import IntentResult
from app.llm.ollama_client import OllamaClient
from app.llm.output_parser import OutputParseError
from app.llm.structured_output import generate_structured, parse_model
from app.llm.types import ChatMessage

ASK = [ChatMessage("user", "Remind me to call mum")]


def make_chat() -> tuple[FakeOllama, partial]:
    fake = FakeOllama()
    client = OllamaClient("http://ollama.test", http_client=fake.client())
    return fake, partial(client.chat, "qwen2.5:3b")


def test_parse_model_accepts_valid_replies() -> None:
    result = parse_model('{"intent": "tasks", "confidence": 0.8}', IntentResult)
    assert result.intent == "tasks" and result.confidence == 0.8
    assert parse_model('```json\n{"intent": "chat"}\n```', IntentResult).confidence == 0.5


def test_parse_model_explains_what_is_wrong() -> None:
    with pytest.raises(OutputParseError) as info:
        parse_model('{"intent": "dancing"}', IntentResult)
    assert "intent" in str(info.value)
    with pytest.raises(OutputParseError):
        parse_model('{"intent": "chat", "confidence": 7}', IntentResult)
    with pytest.raises(OutputParseError):
        parse_model("just words", IntentResult)


async def test_a_valid_first_answer_needs_no_retry() -> None:
    fake, chat = make_chat()
    fake.queued_replies = ['{"intent": "tasks", "confidence": 0.9}']
    result = await generate_structured(chat, ASK, IntentResult)
    assert result.intent == "tasks"
    assert len(fake.chat_requests()) == 1


async def test_the_schema_and_zero_temperature_are_sent_to_ollama() -> None:
    fake, chat = make_chat()
    fake.queued_replies = ['{"intent": "chat"}']
    await generate_structured(chat, ASK, IntentResult)
    (body,) = fake.chat_requests()
    assert body["format"]["properties"]["intent"]["enum"][0] == "chat"
    assert body["options"]["temperature"] == 0.0


async def test_a_bad_answer_is_repaired_once() -> None:
    fake, chat = make_chat()
    fake.queued_replies = ["I think that is a task!", '{"intent": "tasks", "confidence": 0.7}']
    result = await generate_structured(chat, ASK, IntentResult)
    assert result.intent == "tasks"
    first, second = fake.chat_requests()
    assert len(first["messages"]) == 1
    # The retry shows the model its own bad answer and what was wrong with it.
    assert [m["role"] for m in second["messages"]] == ["user", "assistant", "user"]
    assert second["messages"][1]["content"] == "I think that is a task!"
    assert "not valid" in second["messages"][2]["content"]


async def test_two_bad_answers_end_in_a_clear_error() -> None:
    fake, chat = make_chat()
    fake.queued_replies = ["nope", '{"intent": "dancing"}']
    with pytest.raises(LlmOutputError) as info:
        await generate_structured(chat, ASK, IntentResult)
    assert info.value.status_code == 502
    assert len(fake.chat_requests()) == 2


async def test_repairs_can_be_disabled() -> None:
    fake, chat = make_chat()
    fake.queued_replies = ["nope", '{"intent": "chat"}']
    with pytest.raises(LlmOutputError):
        await generate_structured(chat, ASK, IntentResult, max_repairs=0)
    assert len(fake.chat_requests()) == 1
