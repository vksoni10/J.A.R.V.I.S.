"""Tests that chat uses the router: the route event, honest capability notices, and safety."""

import json
from datetime import timedelta
from typing import Any

from fake_ollama import FakeOllama

from app.agents.graph import Orchestrator
from app.agents.state import AgentRegistry
from app.agents.supervisor import Supervisor
from app.config import Settings
from app.database.database import Database
from app.database.models import utcnow
from app.database.repositories import AuthSessionRepository, TraceRepository, UserRepository
from app.llm.model_manager import ModelManager
from app.llm.ollama_client import OllamaClient
from app.services.chat_service import ChatIdentity, ChatService


def make_service(db: Database, settings: Settings, orchestrator: Orchestrator | None = None):
    fake = FakeOllama()
    client = OllamaClient("http://ollama.test", http_client=fake.client())
    manager = ModelManager(client, db, default_model="qwen2.5:3b", keep_alive="10m")
    return ChatService(db, manager, settings, orchestrator), fake


async def make_identity(db: Database, name: str = "ada") -> ChatIdentity:
    async with db.session() as session:
        user = await UserRepository(session).create(name, "not-a-real-hash")
        login = await AuthSessionRepository(session).create(
            user.id, f"hash-of-{name}", utcnow() + timedelta(hours=1)
        )
        await session.commit()
        return ChatIdentity(user.id, user.username, login.id)


async def run(service: ChatService, identity: ChatIdentity, text: str):
    events: list[dict[str, Any]] = []

    async def emit(event: dict[str, Any]) -> None:
        events.append(event)

    result = await service.run_turn(identity, None, text, emit=emit)
    return result, events


def system_prompt(fake: FakeOllama) -> str:
    return fake.chat_requests()[-1]["messages"][0]["content"]


async def test_the_route_is_reported_before_the_answer_starts(
    db: Database, migrated_settings: Settings
) -> None:
    service, _ = make_service(db, migrated_settings)
    _, events = await run(service, await make_identity(db), "Search the web for cheap flights")
    kinds = [e["type"] for e in events]
    assert kinds.index("route") == kinds.index("message_saved") + 1
    assert kinds.index("route") < kinds.index("token")
    route = next(e for e in events if e["type"] == "route")
    assert (
        route["intent"] == "research" and route["source"] == "rules" and route["confidence"] >= 0.7
    )


async def test_a_request_for_a_missing_ability_makes_the_model_say_so(
    db: Database, migrated_settings: Settings
) -> None:
    service, fake = make_service(db, migrated_settings)
    await run(service, await make_identity(db), "Remind me to call mum tomorrow at 6pm")
    assert "Note for this reply" in system_prompt(fake)
    assert "never claim a reminder was set" in system_prompt(fake)


async def test_ordinary_chat_and_coding_get_no_notice(
    db: Database, migrated_settings: Settings
) -> None:
    service, fake = make_service(db, migrated_settings)
    me = await make_identity(db)
    for text in ("Tell me a joke", "Write a Python function that reverses a linked list"):
        await run(service, me, text)
        assert "Note for this reply" not in system_prompt(fake), text


async def test_a_registered_agent_removes_the_notice(
    db: Database, migrated_settings: Settings
) -> None:
    registry = AgentRegistry()
    registry.register("productivity_agent")
    service, fake = make_service(db, migrated_settings, Orchestrator(Supervisor(), registry))
    _, events = await run(service, await make_identity(db), "Remind me to call mum tomorrow")
    assert "Note for this reply" not in system_prompt(fake)
    assert next(e for e in events if e["type"] == "route")["agent"] == "productivity_agent"


async def test_the_answer_trace_and_message_record_the_route(
    db: Database, migrated_settings: Settings
) -> None:
    service, _ = make_service(db, migrated_settings)
    result, _ = await run(service, await make_identity(db), "Remind me to call mum tomorrow")
    assert result.assistant_message is not None
    async with db.session() as session:
        trace = await TraceRepository(session).get_for_message(result.assistant_message.id)
    assert trace is not None and json.loads(trace.agents_json) == ["router", "chat"]
    route = json.loads(result.assistant_message.metadata_json or "{}")["route"]
    assert route["intent"] == "tasks" and route["agent"] == "chat" and route["source"] == "rules"


async def test_a_broken_router_never_stops_the_conversation(
    db: Database, migrated_settings: Settings
) -> None:
    class Broken(Orchestrator):
        async def route(self, **kwargs):
            raise RuntimeError("routing exploded")

    service, _ = make_service(db, migrated_settings, Broken())
    result, events = await run(service, await make_identity(db), "Hello there")
    assert result.assistant_message is not None  # the answer still arrived
    route = next(e for e in events if e["type"] == "route")
    assert route["source"] == "fallback" and route["intent"] == "chat"
    assert events[-1]["type"] == "done"
