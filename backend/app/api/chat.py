"""Chat routes: conversations, messages, search, feedback, and the live WebSocket."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Query, Response, WebSocket
from pydantic import BaseModel
from sqlalchemy import select

from app.api.ws import TRY_AGAIN_LATER, ConnectionManager, authenticate_websocket
from app.database.models import Persona
from app.database.repositories import ChatRepository, FeedbackRepository, TraceRepository
from app.database.schemas import (
    ConversationCreate,
    ConversationRead,
    ConversationUpdate,
    FeedbackRead,
    FeedbackRequest,
    MessageCreate,
    MessageRead,
    SearchHitRead,
)
from app.dependencies import ChatServiceDep, CurrentAuth, SessionDep
from app.exceptions import (
    AuthenticationError,
    InvalidInputError,
    JarvisError,
    LlmError,
    NotFoundError,
)
from app.monitoring.logger import reset_request_id, set_request_id
from app.services.auth_service import AuthContext
from app.services.chat_service import ChatIdentity, ChatService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["chat"])
ws_router = APIRouter()

MAX_FRAME_CHARS = 100_000
AUTH_EXPIRED_CLOSE_CODE = 4401


def identity_from(context: AuthContext) -> ChatIdentity:
    return ChatIdentity(
        user_id=context.user.id,
        username=context.user.username,
        auth_session_id=context.auth_session.id,
    )


def message_read(row: Any) -> MessageRead:
    """Expose stored source citations with a typed message response."""
    message = MessageRead.model_validate(row)
    raw_metadata = getattr(row, "metadata_json", None)
    if raw_metadata:
        try:
            citations = json.loads(raw_metadata).get("citations", [])
        except (TypeError, ValueError):
            citations = []
        return message.model_copy(update={"citations": citations})
    return message


# --- conversations ------------------------------------------------------------------------


@router.post("/conversations", response_model=ConversationRead, status_code=201)
async def create_conversation(
    body: ConversationCreate, context: CurrentAuth, session: SessionDep
) -> ConversationRead:
    conversation = await ChatRepository(session).create_conversation(context.user.id, body.title)
    await session.commit()
    return ConversationRead.model_validate(conversation)


@router.get("/conversations", response_model=list[ConversationRead])
async def list_conversations(
    context: CurrentAuth,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ConversationRead]:
    rows = await ChatRepository(session).list_conversations(context.user.id, limit, offset)
    return [ConversationRead.model_validate(row) for row in rows]


@router.get("/conversations/{conversation_id}", response_model=ConversationRead)
async def get_conversation(
    conversation_id: int, context: CurrentAuth, session: SessionDep
) -> ConversationRead:
    conversation = await ChatRepository(session).require_conversation(
        context.user.id, conversation_id
    )
    return ConversationRead.model_validate(conversation)


@router.patch("/conversations/{conversation_id}", response_model=ConversationRead)
async def rename_conversation(
    conversation_id: int, body: ConversationUpdate, context: CurrentAuth, session: SessionDep
) -> ConversationRead:
    conversation = await ChatRepository(session).rename_conversation(
        context.user.id, conversation_id, body.title
    )
    await session.commit()
    return ConversationRead.model_validate(conversation)


@router.delete("/conversations/{conversation_id}", status_code=204, response_class=Response)
async def delete_conversation(
    conversation_id: int, context: CurrentAuth, session: SessionDep
) -> Response:
    if not await ChatRepository(session).delete_conversation(context.user.id, conversation_id):
        raise NotFoundError("Conversation not found.")
    await session.commit()
    return Response(status_code=204)


# --- messages -----------------------------------------------------------------------------


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageRead])
async def list_messages(
    conversation_id: int,
    context: CurrentAuth,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    before_id: Annotated[int | None, Query(ge=1)] = None,
) -> list[MessageRead]:
    rows = await ChatRepository(session).list_messages(
        context.user.id, conversation_id, limit=limit, before_id=before_id
    )
    return [message_read(row) for row in rows]


@router.post(
    "/conversations/{conversation_id}/messages", response_model=MessageRead, status_code=201
)
async def send_message(
    conversation_id: int, body: MessageCreate, context: CurrentAuth, chat: ChatServiceDep
) -> MessageRead:
    """Ask a question and wait for the whole answer (the WebSocket streams it instead)."""
    result = await chat.run_turn(identity_from(context), conversation_id, body.content)
    if result.assistant_message is None:
        raise LlmError("The model returned an empty reply.")
    return message_read(result.assistant_message)


@router.get("/search/messages", response_model=list[SearchHitRead])
async def search_messages(
    context: CurrentAuth,
    session: SessionDep,
    q: Annotated[str, Query(min_length=1, max_length=200)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[SearchHitRead]:
    hits = await ChatRepository(session).search(context.user.id, q, limit)
    return [
        SearchHitRead(
            message_id=h.message_id,
            conversation_id=h.conversation_id,
            role=h.role,
            snippet=h.snippet,
            score=h.score,
        )
        for h in hits
    ]


# --- feedback -----------------------------------------------------------------------------


def _model_of(metadata_json: str | None) -> str | None:
    try:
        value = json.loads(metadata_json or "{}").get("model")
    except (ValueError, AttributeError):
        return None
    return value if isinstance(value, str) else None


@router.put("/messages/{message_id}/feedback", response_model=FeedbackRead)
async def rate_message(
    message_id: int, body: FeedbackRequest, context: CurrentAuth, session: SessionDep
) -> FeedbackRead:
    message = await ChatRepository(session).get_message(context.user.id, message_id)
    if message is None:
        raise NotFoundError("Message not found.")
    if message.role != "assistant":
        raise InvalidInputError("Only assistant replies can be rated.")
    feedback = await FeedbackRepository(session).upsert(
        context.user.id,
        message,
        body.rating,
        reason=body.reason,
        comment=body.comment,
        model=_model_of(message.metadata_json),
    )
    await session.commit()
    return FeedbackRead.model_validate(feedback)


@router.delete("/messages/{message_id}/feedback", status_code=204, response_class=Response)
async def remove_feedback(message_id: int, context: CurrentAuth, session: SessionDep) -> Response:
    if await ChatRepository(session).get_message(context.user.id, message_id) is None:
        raise NotFoundError("Message not found.")
    if not await FeedbackRepository(session).delete(context.user.id, message_id):
        raise NotFoundError("There is no feedback on this message.")
    await session.commit()
    return Response(status_code=204)


class AnswerTraceRead(BaseModel):
    message_id: int
    created_at: datetime
    model: str | None
    persona_id: int | None
    persona_name: str | None
    latency_ms: float | None
    first_token_ms: float | None
    route: dict[str, Any]
    agents: list[Any]
    tools: list[Any]
    chunks: list[Any]
    memory_count: int


@router.get("/messages/{message_id}/trace", response_model=AnswerTraceRead)
async def explain_message(
    message_id: int, context: CurrentAuth, session: SessionDep
) -> AnswerTraceRead:
    """Read the exact stored route and execution metadata for this user's answer."""
    message = await ChatRepository(session).get_message(context.user.id, message_id)
    if message is None or message.role != "assistant":
        raise NotFoundError("Answer trace not found.")
    trace = await TraceRepository(session).get_for_message(message_id)
    if trace is None:
        raise NotFoundError("Answer trace not found.")
    try:
        metadata = json.loads(message.metadata_json or "{}")
        agents = json.loads(trace.agents_json)
        tools = json.loads(trace.tools_json)
        chunks = json.loads(trace.chunks_json)
        memories = json.loads(trace.memories_json)
    except (TypeError, ValueError):
        metadata, agents, tools, chunks, memories = {}, [], [], [], []
    if not isinstance(metadata, dict):
        metadata = {}
    persona_name = None
    if trace.persona_id is not None:
        persona_name = await session.scalar(
            select(Persona.name).where(
                Persona.id == trace.persona_id, Persona.user_id == context.user.id
            )
        )
    memory_count = sum(
        int(item.get("retrieved_count", 0))
        for item in memories
        if isinstance(item, dict) and isinstance(item.get("retrieved_count", 0), int)
    )
    return AnswerTraceRead(
        message_id=message_id,
        created_at=trace.created_at,
        model=trace.model,
        persona_id=trace.persona_id,
        persona_name=persona_name,
        latency_ms=trace.latency_ms,
        first_token_ms=trace.first_token_ms,
        route=metadata.get("route", {}),
        agents=agents if isinstance(agents, list) else [],
        tools=tools if isinstance(tools, list) else [],
        chunks=chunks if isinstance(chunks, list) else [],
        memory_count=memory_count,
    )


# --- live chat over WebSocket -------------------------------------------------------------
#
# Browser -> server (JSON text frames):
#   {"type": "message", "content": "...", "conversation_id": 7}   (conversation_id optional)
#   {"type": "cancel"}      stop the reply that is being generated
#   {"type": "ping"}
# Server -> browser:
#   ready, conversation, message_saved, token (many), done | cancelled | error, pong


def _error_frame(code: str, message: str) -> dict[str, Any]:
    return {"type": "error", "code": code, "message": message}


async def _send_quietly(websocket: WebSocket, payload: dict[str, Any]) -> None:
    with contextlib.suppress(Exception):
        await websocket.send_json(payload)


@ws_router.websocket("/ws/chat")
async def chat_socket(websocket: WebSocket) -> None:
    state = websocket.app.state
    checked = await authenticate_websocket(
        websocket, settings=state.settings, tickets=state.ws_tickets, db=state.db
    )
    if checked is None:
        return
    identity: ChatIdentity = checked
    connections: ConnectionManager = state.connections
    if not connections.add(identity.user_id, websocket):
        await websocket.close(code=TRY_AGAIN_LATER)
        return
    await websocket.accept()
    log_token = set_request_id(f"ws-{uuid.uuid4().hex[:8]}")
    service: ChatService = state.chat

    async def run_turn(conversation_id: int | None, content: str, stop: asyncio.Event) -> None:
        try:
            await service.run_turn(
                identity, conversation_id, content, emit=websocket.send_json, cancel=stop
            )
        except AuthenticationError as exc:
            await _send_quietly(websocket, _error_frame(exc.code, exc.message))
            with contextlib.suppress(Exception):
                await websocket.close(code=AUTH_EXPIRED_CLOSE_CODE)
        except JarvisError as exc:
            await _send_quietly(websocket, _error_frame(exc.code, exc.message))
        except Exception:
            logger.exception("Chat turn failed")
            await _send_quietly(websocket, _error_frame("internal_error", "Something went wrong."))

    turn: asyncio.Task[None] | None = None
    stop = asyncio.Event()
    try:
        await websocket.send_json({"type": "ready", "user": identity.username})
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                break
            text = message.get("text")
            if text is None:
                await _send_quietly(
                    websocket, _error_frame("invalid_request", "Only text frames are supported.")
                )
                continue
            if len(text) > MAX_FRAME_CHARS:
                await _send_quietly(websocket, _error_frame("invalid_request", "Frame too large."))
                continue
            try:
                frame = json.loads(text)
                kind = frame["type"]
            except (ValueError, KeyError, TypeError):
                await _send_quietly(
                    websocket,
                    _error_frame("invalid_request", 'Send JSON such as {"type": "message", ...}.'),
                )
                continue

            if kind == "ping":
                await _send_quietly(websocket, {"type": "pong"})
            elif kind == "cancel":
                stop.set()
            elif kind == "message":
                if turn is not None and not turn.done():
                    await _send_quietly(
                        websocket,
                        _error_frame("busy", "Wait for the current reply to finish, or cancel it."),
                    )
                    continue
                content = frame.get("content")
                conversation_id = frame.get("conversation_id")
                valid_id = conversation_id is None or (
                    isinstance(conversation_id, int) and not isinstance(conversation_id, bool)
                )
                if not isinstance(content, str) or not valid_id:
                    await _send_quietly(
                        websocket,
                        _error_frame(
                            "invalid_request",
                            '"content" must be text and "conversation_id" a number or null.',
                        ),
                    )
                    continue
                stop = asyncio.Event()
                turn = asyncio.create_task(run_turn(conversation_id, content, stop))
            else:
                await _send_quietly(
                    websocket, _error_frame("invalid_request", f"Unknown message type: {kind!r}.")
                )
    finally:
        stop.set()  # a reply in progress is stopped, and what exists so far is saved
        if turn is not None:
            with contextlib.suppress(Exception):
                await turn
        connections.remove(identity.user_id, websocket)
        reset_request_id(log_token)
