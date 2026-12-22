"""Tests for one chat turn: saving, streaming, history, cancelling and failing safely."""

import asyncio
import json
from datetime import timedelta
from typing import Any

import pytest
from fake_ollama import FakeOllama

from app.config import Settings
from app.database.database import Database
from app.database.models import utcnow
from app.database.repositories import (
    AuthSessionRepository,
    ChatRepository,
    TraceRepository,
    UserRepository,
)
from app.exceptions import (
    AuthenticationError,
    InvalidInputError,
    LlmError,
    NotFoundError,
    OllamaUnavailableError,
)
from app.llm.model_manager import ModelManager
from app.llm.ollama_client import OllamaClient
from app.services.chat_service import (
    DEFAULT_TITLE,
    ChatIdentity,
    ChatService,
    make_title,
)

REPLY = "one two three four five six seven eight nine ten"


def make_service(
    db: Database, settings: Settings, fake: FakeOllama | None = None
) -> tuple[ChatService, FakeOllama]:
    fake = fake or FakeOllama()
    client = OllamaClient("http://ollama.test", http_client=fake.client())
    manager = ModelManager(client, db, default_model="qwen2.5:3b", keep_alive="10m")
    return ChatService(db, manager, settings), fake


async def make_identity(db: Database, name: str = "ada", *, expired: bool = False) -> ChatIdentity:
    async with db.session() as session:
        user = await UserRepository(session).create(name, "not-a-real-hash")
        lifetime = timedelta(hours=-1) if expired else timedelta(hours=1)
        login = await AuthSessionRepository(session).create(
            user.id, f"hash-of-{name}", utcnow() + lifetime
        )
        await session.commit()
        return ChatIdentity(user.id, user.username, login.id)


async def saved_messages(db: Database, identity: ChatIdentity, conversation_id: int) -> list[Any]:
    async with db.session() as session:
        return await ChatRepository(session).list_messages(identity.user_id, conversation_id)


# --- titles ---------------------------------------------------------------------------------


def test_titles_are_short_clean_and_never_empty() -> None:
    assert make_title("  What is   a hash map?  ") == "What is a hash map?"
    assert make_title("**Bold** `code` # heading") == "Bold code heading"
    assert make_title("") == DEFAULT_TITLE and make_title("***") == DEFAULT_TITLE


def test_long_titles_are_cut_at_a_word_boundary() -> None:
    title = make_title("word " * 40)
    assert title.endswith("...") and len(title) <= 63
    assert "wor..." not in title and title.removesuffix("...").endswith("word")
    assert make_title("x" * 100).endswith("...")


# --- the happy path -------------------------------------------------------------------------


async def test_a_new_conversation_streams_and_saves_both_messages(
    db: Database, migrated_settings: Settings
) -> None:
    service, _ = make_service(db, migrated_settings)
    me = await make_identity(db)
    events: list[dict[str, Any]] = []

    async def emit(event: dict[str, Any]) -> None:
        events.append(event)

    result = await service.run_turn(me, None, "Explain how a hash map works", emit=emit)

    kinds = [e["type"] for e in events]
    assert kinds[:2] == ["conversation", "message_saved"]
    assert kinds[-1] == "done" and kinds.count("token") == 10
    assert "".join(e["content"] for e in events if e["type"] == "token") == REPLY
    assert events[0]["conversation"]["title"] == "Explain how a hash map works"
    assert events[-1]["stats"]["tokens_per_second"] == 20.0

    assert result.conversation.title == "Explain how a hash map works"
    assert result.cancelled is False
    messages = await saved_messages(db, me, result.conversation.id)
    assert [(m.role, m.content) for m in messages] == [
        ("user", "Explain how a hash map works"),
        ("assistant", REPLY),
    ]
    assistant = messages[1]
    assert assistant.token_count == 10 and assistant.agent_name == "chat"
    metadata = json.loads(assistant.metadata_json or "{}")
    assert metadata["model"] == "qwen2.5:3b" and metadata["tokens_per_second"] == 20.0
    assert "cancelled" not in metadata


async def test_an_answer_trace_is_recorded(db: Database, migrated_settings: Settings) -> None:
    service, _ = make_service(db, migrated_settings)
    me = await make_identity(db)
    result = await service.run_turn(me, None, "hello")
    assert result.assistant_message is not None
    async with db.session() as session:
        trace = await TraceRepository(session).get_for_message(result.assistant_message.id)
    assert trace is not None
    assert json.loads(trace.agents_json) == ["router", "chat"]  # the router, then the chat agent
    assert json.loads(trace.tools_json) == []
    assert trace.model == "qwen2.5:3b" and trace.latency_ms is not None


async def test_follow_ups_send_the_history_and_keep_the_title(
    db: Database, migrated_settings: Settings
) -> None:
    service, fake = make_service(db, migrated_settings)
    me = await make_identity(db)
    first = await service.run_turn(me, None, "What is Python?")
    await service.run_turn(me, first.conversation.id, "And what is Rust?")
    roles = [m["role"] for m in fake.chat_requests()[-1]["messages"]]
    assert roles == ["system", "user", "assistant", "user"]
    assert fake.chat_requests()[-1]["messages"][-1]["content"] == "And what is Rust?"
    async with db.session() as session:
        conversation = await ChatRepository(session).require_conversation(
            me.user_id, first.conversation.id
        )
    assert conversation.title == "What is Python?"


async def test_the_system_prompt_names_the_user(db: Database, migrated_settings: Settings) -> None:
    service, fake = make_service(db, migrated_settings)
    me = await make_identity(db, "grace")
    await service.run_turn(me, None, "hi")
    system = fake.chat_requests()[0]["messages"][0]
    assert system["role"] == "system" and "grace" in system["content"]


async def test_old_messages_are_dropped_when_the_context_is_full(
    db: Database, migrated_settings: Settings
) -> None:
    small = migrated_settings.model_copy(update={"chat_context_tokens": 1024})
    service, fake = make_service(db, small)
    me = await make_identity(db)
    async with db.session() as session:
        chat = ChatRepository(session)
        conversation = await chat.create_conversation(me.user_id, "long chat")
        await chat.add_message(me.user_id, conversation.id, "user", "a" * 2000)
        await chat.add_message(me.user_id, conversation.id, "assistant", "b" * 2000)
        await session.commit()
    await service.run_turn(me, conversation.id, "a short question")
    sent = fake.chat_requests()[-1]["messages"]
    assert [m["role"] for m in sent] == ["system", "user"]  # the long history no longer fits
    assert sent[-1]["content"] == "a short question"


# --- cancelling -----------------------------------------------------------------------------


async def test_cancelling_keeps_what_was_generated_so_far(
    db: Database, migrated_settings: Settings
) -> None:
    service, _ = make_service(db, migrated_settings)
    me = await make_identity(db)
    stop = asyncio.Event()
    events: list[dict[str, Any]] = []

    async def emit(event: dict[str, Any]) -> None:
        events.append(event)
        if sum(e["type"] == "token" for e in events) == 3:
            stop.set()

    result = await service.run_turn(me, None, "count for me", emit=emit, cancel=stop)
    assert result.cancelled is True
    assert result.assistant_message is not None
    assert result.assistant_message.content == "one two three"
    assert events[-1]["type"] == "cancelled" and events[-1]["message"]["content"] == "one two three"
    assert json.loads(result.assistant_message.metadata_json or "{}")["cancelled"] is True


async def test_cancelling_before_any_output_saves_no_reply(
    db: Database, migrated_settings: Settings
) -> None:
    service, _ = make_service(db, migrated_settings)
    me = await make_identity(db)
    stop = asyncio.Event()
    stop.set()
    events: list[dict[str, Any]] = []

    async def emit(event: dict[str, Any]) -> None:
        events.append(event)

    result = await service.run_turn(me, None, "never mind", emit=emit, cancel=stop)
    assert result.cancelled and result.assistant_message is None
    assert events[-1] == {"type": "cancelled", "message": None}
    assert len(await saved_messages(db, me, result.conversation.id)) == 1  # just the question


async def test_a_vanished_client_stops_generation_and_keeps_the_partial_reply(
    db: Database, migrated_settings: Settings
) -> None:
    service, _ = make_service(db, migrated_settings)
    me = await make_identity(db)
    sent = 0

    async def emit(event: dict[str, Any]) -> None:
        nonlocal sent
        if event["type"] == "token":
            sent += 1
            if sent == 2:
                raise ConnectionError("socket closed")

    result = await service.run_turn(me, None, "hello", emit=emit)
    assert result.cancelled and result.assistant_message is not None
    assert result.assistant_message.content == "one two"


# --- failures -------------------------------------------------------------------------------


async def test_when_the_model_is_down_the_question_is_still_saved(
    db: Database, migrated_settings: Settings
) -> None:
    fake = FakeOllama()
    fake.down = True
    service, _ = make_service(db, migrated_settings, fake)
    me = await make_identity(db)
    with pytest.raises(OllamaUnavailableError):
        await service.run_turn(me, None, "are you there?")
    async with db.session() as session:
        conversations = await ChatRepository(session).list_conversations(me.user_id)
    assert len(conversations) == 1
    messages = await saved_messages(db, me, conversations[0].id)
    assert [(m.role, m.content) for m in messages] == [("user", "are you there?")]


async def test_an_error_part_way_through_keeps_the_partial_reply(
    db: Database, migrated_settings: Settings
) -> None:
    fake = FakeOllama()
    fake.error_line = "out of memory"
    service, _ = make_service(db, migrated_settings, fake)
    me = await make_identity(db)
    with pytest.raises(LlmError):
        await service.run_turn(me, None, "tell me a story")
    async with db.session() as session:
        (conversation,) = await ChatRepository(session).list_conversations(me.user_id)
    messages = await saved_messages(db, me, conversation.id)
    assert [m.role for m in messages] == ["user", "assistant"]
    assert messages[1].content == "one"
    assert json.loads(messages[1].metadata_json or "{}")["error"] == "llm_error"


async def test_empty_and_oversized_messages_are_refused(
    db: Database, migrated_settings: Settings
) -> None:
    service, _ = make_service(db, migrated_settings)
    me = await make_identity(db)
    for bad in ("", "   \n", "x" * 20_001):
        with pytest.raises(InvalidInputError):
            await service.run_turn(me, None, bad)
    async with db.session() as session:
        assert await ChatRepository(session).list_conversations(me.user_id) == []


async def test_other_peoples_conversations_cannot_be_used(
    db: Database, migrated_settings: Settings
) -> None:
    service, fake = make_service(db, migrated_settings)
    ada = await make_identity(db, "ada")
    bob = await make_identity(db, "bob")
    private = await service.run_turn(ada, None, "my secret plan")
    requests_before = len(fake.chat_requests())
    with pytest.raises(NotFoundError):
        await service.run_turn(bob, private.conversation.id, "let me in")
    assert len(fake.chat_requests()) == requests_before  # the model was never asked
    assert len(await saved_messages(db, ada, private.conversation.id)) == 2


async def test_an_expired_login_cannot_chat(db: Database, migrated_settings: Settings) -> None:
    service, fake = make_service(db, migrated_settings)
    stale = await make_identity(db, expired=True)
    with pytest.raises(AuthenticationError):
        await service.run_turn(stale, None, "hello")
    assert fake.chat_requests() == []
    async with db.session() as session:
        assert await ChatRepository(session).list_conversations(stale.user_id) == []
