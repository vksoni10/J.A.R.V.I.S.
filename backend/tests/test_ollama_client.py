"""Tests for the Ollama client, against a fake server (no real model needed)."""

import httpx
import pytest
from fake_ollama import FakeOllama

from app.exceptions import (
    LlmError,
    LlmTimeoutError,
    ModelNotFoundError,
    OllamaUnavailableError,
)
from app.llm.ollama_client import OllamaClient
from app.llm.types import ChatMessage, ChatOptions

HELLO = [ChatMessage("user", "hello")]


def make_client(fake: FakeOllama) -> OllamaClient:
    return OllamaClient("http://ollama.test", http_client=fake.client())


async def test_models_are_listed_with_their_details() -> None:
    models = await make_client(FakeOllama()).list_models()
    assert [m.name for m in models] == ["qwen2.5:3b", "qwen3:4b"]
    assert models[0].parameter_size == "3B" and models[0].quantization == "Q4_K_M"
    assert models[0].size_bytes == 2_000_000_000


async def test_version_and_availability() -> None:
    assert await make_client(FakeOllama()).version() == "0.9.9"
    down = FakeOllama()
    down.down = True
    assert await make_client(down).version() is None


async def test_tokens_stream_in_order_and_the_last_chunk_has_stats() -> None:
    chunks = [c async for c in make_client(FakeOllama()).chat_stream("qwen2.5:3b", HELLO)]
    text_chunks, final = chunks[:-1], chunks[-1]
    assert (
        "".join(c.content for c in text_chunks)
        == "one two three four five six seven eight nine ten"
    )
    assert len(text_chunks) == 10 and not any(c.done for c in text_chunks)
    assert final.done and final.stats is not None
    stats = final.stats
    assert (stats.model, stats.prompt_tokens, stats.completion_tokens) == ("qwen2.5:3b", 12, 10)
    assert stats.tokens_per_second == pytest.approx(20.0)  # 10 tokens in 0.5 s
    assert stats.load_ms == pytest.approx(200.0)
    assert stats.first_token_ms is not None and 0 <= stats.first_token_ms <= stats.total_ms


async def test_chat_returns_the_whole_reply() -> None:
    result = await make_client(FakeOllama(reply="Hello there")).chat("qwen2.5:3b", HELLO)
    assert result.content == "Hello there"
    assert result.stats.completion_tokens == 2


async def test_request_contains_model_messages_options_and_keep_alive() -> None:
    fake = FakeOllama()
    await make_client(fake).chat(
        "qwen2.5:3b",
        [ChatMessage("system", "be brief"), ChatMessage("user", "hi")],
        options=ChatOptions(temperature=0.0, num_predict=20),
        keep_alive="10m",
        format={"type": "object"},
    )
    (body,) = fake.chat_requests()
    assert body["model"] == "qwen2.5:3b" and body["stream"] is True
    assert body["messages"] == [
        {"role": "system", "content": "be brief"},
        {"role": "user", "content": "hi"},
    ]
    assert body["options"] == {"temperature": 0.0, "num_predict": 20}
    assert body["keep_alive"] == "10m"
    assert body["format"] == {"type": "object"}


async def test_options_are_left_out_when_not_given() -> None:
    fake = FakeOllama()
    await make_client(fake).chat("qwen2.5:3b", HELLO)
    (body,) = fake.chat_requests()
    assert "options" not in body and "keep_alive" not in body and "format" not in body


async def test_thinking_is_switched_off_only_for_models_that_have_it() -> None:
    fake = FakeOllama()
    client = make_client(fake)
    await client.chat("qwen3:4b", HELLO)  # has a thinking mode
    await client.chat("qwen2.5:3b", HELLO)  # does not
    reasoning, plain = fake.chat_requests()
    assert reasoning["think"] is False
    assert "think" not in plain


async def test_thinking_support_is_looked_up_once_per_model() -> None:
    fake = FakeOllama()
    client = make_client(fake)
    for _ in range(3):
        await client.chat("qwen3:4b", HELLO)
    shows = [path for _, path, _ in fake.requests if path == "/api/show"]
    assert len(shows) == 1


async def test_vision_capabilities_and_image_payload_are_supported() -> None:
    fake = FakeOllama(models=("gemma3:4b",), vision_models=("gemma3:4b",))
    client = make_client(fake)
    assert "vision" in await client.capabilities("gemma3:4b")
    await client.chat("gemma3:4b", [ChatMessage("user", "What is shown?", ("aGVsbG8=",))])
    (body,) = fake.chat_requests()
    assert body["messages"][0]["images"] == ["aGVsbG8="]


async def test_unknown_model_gives_a_helpful_error() -> None:
    with pytest.raises(ModelNotFoundError) as info:
        await make_client(FakeOllama()).chat("llama9:70b", HELLO)
    assert "ollama pull llama9:70b" in info.value.message
    assert info.value.status_code == 404


async def test_stopped_ollama_gives_a_friendly_error() -> None:
    fake = FakeOllama()
    fake.down = True
    with pytest.raises(OllamaUnavailableError) as info:
        await make_client(fake).chat("qwen2.5:3b", HELLO)
    assert "http://ollama.test" in info.value.message and info.value.status_code == 503
    with pytest.raises(OllamaUnavailableError):
        await make_client(fake).list_models()


async def test_a_model_that_never_answers_times_out_cleanly() -> None:
    fake = FakeOllama()
    fake.slow = True
    with pytest.raises(LlmTimeoutError) as info:
        await make_client(fake).chat("qwen2.5:3b", HELLO)
    assert info.value.status_code == 504


async def test_an_error_in_the_middle_of_a_stream_is_reported() -> None:
    fake = FakeOllama()
    fake.error_line = "out of memory"
    with pytest.raises(LlmError) as info:
        await make_client(fake).chat("qwen2.5:3b", HELLO)
    assert "out of memory" in info.value.message


async def test_stopping_a_stream_early_is_safe() -> None:
    stream = make_client(FakeOllama()).chat_stream("qwen2.5:3b", HELLO)
    first = await anext(stream)
    assert first.content == "one"
    await stream.aclose()  # as when the user interrupts: must not raise


async def test_unload_and_preload_send_the_right_keep_alive() -> None:
    fake = FakeOllama()
    client = make_client(fake)
    await client.preload("qwen2.5:3b", "30m")
    await client.unload("qwen2.5:3b")
    generates = [body for _, path, body in fake.requests if path == "/api/generate"]
    assert generates == [
        {"model": "qwen2.5:3b", "keep_alive": "30m"},
        {"model": "qwen2.5:3b", "keep_alive": 0},
    ]


async def test_server_errors_become_llm_errors() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(500, json={"error": "boom"}))
    client = OllamaClient(
        "http://ollama.test",
        http_client=httpx.AsyncClient(transport=transport, base_url="http://ollama.test"),
    )
    with pytest.raises(LlmError) as info:
        await client.list_models()
    assert "boom" in info.value.message
