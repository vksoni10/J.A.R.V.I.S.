"""Tests for the model manager: choosing, remembering and measuring models."""

import pytest
from fake_ollama import FakeOllama

from app.database.database import Database
from app.exceptions import InvalidInputError, ModelNotFoundError
from app.llm.intents import IntentResult
from app.llm.model_manager import ModelManager
from app.llm.ollama_client import OllamaClient
from app.llm.types import ChatMessage

HELLO = [ChatMessage("user", "hello")]


def make_manager(db: Database, fake: FakeOllama | None = None) -> tuple[ModelManager, FakeOllama]:
    fake = fake or FakeOllama(models=("qwen2.5:3b", "qwen3:4b", "mistral:latest"))
    client = OllamaClient("http://ollama.test", http_client=fake.client())
    return ModelManager(client, db, default_model="qwen2.5:3b", keep_alive="10m"), fake


async def test_the_configured_default_is_used_until_a_choice_is_saved(db: Database) -> None:
    manager, _ = make_manager(db)
    assert await manager.current_model() == "qwen2.5:3b"


async def test_switching_models_changes_what_is_used(db: Database) -> None:
    manager, fake = make_manager(db)
    assert await manager.set_model("qwen3:4b") == "qwen3:4b"
    assert await manager.current_model() == "qwen3:4b"
    await manager.chat(HELLO)
    assert fake.chat_requests()[-1]["model"] == "qwen3:4b"


async def test_the_choice_survives_a_restart(db: Database) -> None:
    first, fake = make_manager(db)
    await first.set_model("qwen3:4b")
    restarted, _ = make_manager(db, fake)  # a brand-new manager, as after a server restart
    assert await restarted.current_model() == "qwen3:4b"


async def test_names_without_a_tag_resolve_to_latest(db: Database) -> None:
    manager, _ = make_manager(db)
    assert await manager.set_model("mistral") == "mistral:latest"


async def test_unknown_models_are_refused_and_not_saved(db: Database) -> None:
    manager, fake = make_manager(db)
    with pytest.raises(ModelNotFoundError):
        await manager.set_model("llama9:70b")
    assert await manager.current_model() == "qwen2.5:3b"
    restarted, _ = make_manager(db, fake)
    assert await restarted.current_model() == "qwen2.5:3b"


async def test_blank_names_are_refused(db: Database) -> None:
    manager, _ = make_manager(db)
    for bad in ("", "   ", "x" * 101):
        with pytest.raises(InvalidInputError):
            await manager.set_model(bad)


async def test_requests_carry_the_configured_keep_alive(db: Database) -> None:
    manager, fake = make_manager(db)
    await manager.chat(HELLO)
    assert fake.chat_requests()[0]["keep_alive"] == "10m"


async def test_status_reports_availability_and_models(db: Database) -> None:
    manager, fake = make_manager(db)
    status = await manager.status()
    assert status.available and status.version == "0.9.9"
    assert status.current == "qwen2.5:3b" and status.current_installed
    assert [m.name for m in status.models] == ["qwen2.5:3b", "qwen3:4b", "mistral:latest"]
    fake.down = True
    down = await manager.status()
    assert not down.available and down.models == [] and down.current == "qwen2.5:3b"


async def test_status_notices_when_the_current_model_is_not_installed(db: Database) -> None:
    manager, fake = make_manager(db)
    fake.models.remove("qwen2.5:3b")
    assert (await manager.status()).current_installed is False


async def test_performance_numbers_are_recorded_and_summarised(db: Database) -> None:
    manager, _ = make_manager(db)
    assert manager.stats_summary() == {"requests": 0, "models": {}}
    await manager.chat(HELLO)
    await manager.chat(HELLO)
    summary = manager.stats_summary()
    assert summary["requests"] == 2
    model = summary["models"]["qwen2.5:3b"]
    assert model["requests"] == 2
    assert model["median_tokens_per_second"] == 20.0
    assert model["median_first_token_ms"] is not None


async def test_streaming_through_the_manager_records_stats_at_the_end(db: Database) -> None:
    manager, _ = make_manager(db)
    pieces = [chunk.content async for chunk in manager.chat_stream(HELLO)]
    assert "".join(pieces).startswith("one two")
    assert manager.stats_summary()["requests"] == 1


async def test_structured_output_through_the_manager(db: Database) -> None:
    manager, fake = make_manager(db)
    fake.queued_replies = ['{"intent": "coding", "confidence": 0.95}']
    result = await manager.structured(HELLO, IntentResult)
    assert result.intent == "coding"
