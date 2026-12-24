"""Read recent per-user answer traces for dashboard activity and latency charts."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import AnswerTrace, ChatSession, Conversation, Message


def _json_list(value: str) -> list[Any]:
    try:
        decoded = json.loads(value)
    except (TypeError, ValueError):
        return []
    return decoded if isinstance(decoded, list) else []


async def recent_traces(
    session: AsyncSession, user_id: int, limit: int = 20
) -> list[dict[str, Any]]:
    """Return metadata only and scope every row to the authenticated user's chat sessions."""
    statement = (
        select(AnswerTrace)
        .join(Message, Message.id == AnswerTrace.message_id)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .join(ChatSession, ChatSession.id == Conversation.session_id)
        .where(ChatSession.user_id == user_id, Message.role == "assistant")
        .order_by(AnswerTrace.created_at.desc())
        .limit(max(1, min(limit, 100)))
    )
    result = await session.execute(statement)
    return [
        {
            "id": trace.id,
            "created_at": trace.created_at,
            "model": trace.model,
            "latency_ms": trace.latency_ms,
            "first_token_ms": trace.first_token_ms,
            "agents": _json_list(trace.agents_json),
            "tools": _json_list(trace.tools_json),
        }
        for trace in result.scalars()
    ]
