"""Feedback summaries and explicit local dataset export for the signed-in user."""

from collections import Counter
from typing import Any

from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.orm import aliased

from app.database.models import ChatSession, Conversation, Feedback, Message
from app.dependencies import CurrentAuth, SessionDep

router = APIRouter(prefix="/api/feedback", tags=["feedback"])


@router.get("/analytics")
async def feedback_analytics(context: CurrentAuth, session: SessionDep) -> dict[str, Any]:
    rows = await session.execute(
        select(Feedback.rating, Feedback.model)
        .where(Feedback.user_id == context.user.id)
        .order_by(Feedback.created_at.desc())
    )
    records = list(rows)
    ratings = Counter(str(rating) for rating, _ in records)
    models = Counter(str(model or "unknown") for _, model in records)
    return {
        "total": len(records),
        "ratings": {"up": ratings.get("up", 0), "down": ratings.get("down", 0)},
        "by_model": [{"model": name, "count": count} for name, count in sorted(models.items())],
    }


@router.get("/export")
async def export_feedback(
    context: CurrentAuth, session: SessionDep
) -> dict[str, list[dict[str, Any]]]:
    """Return only feedback explicitly rated by this account for a local JSON download."""
    # A correlated scalar query keeps each example's nearest preceding user turn attached.
    user_message = aliased(Message)
    prompt = (
        select(user_message.content)
        .where(
            user_message.conversation_id == Conversation.id,
            user_message.role == "user",
            user_message.id < Feedback.message_id,
        )
        .order_by(user_message.id.desc())
        .limit(1)
        .scalar_subquery()
    )
    rows = await session.execute(
        select(Feedback, Message, prompt)
        .join(Message, Message.id == Feedback.message_id)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .join(ChatSession, ChatSession.id == Conversation.session_id)
        .where(Feedback.user_id == context.user.id, ChatSession.user_id == context.user.id)
        .order_by(Feedback.created_at)
        .limit(5000)
    )
    records = []
    for feedback, answer, user_prompt in rows:
        records.append(
            {
                "message_id": answer.id,
                "prompt": user_prompt,
                "answer": answer.content,
                "rating": feedback.rating,
                "reason": feedback.reason,
                "comment": feedback.comment,
                "model": feedback.model,
                "persona_id": feedback.persona_id,
                "created_at": feedback.created_at.isoformat(),
            }
        )
    return {"records": records}
