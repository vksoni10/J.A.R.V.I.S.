"""Authenticated endpoints for creating and resolving exact-action approval requests."""

from __future__ import annotations

import json
from datetime import timedelta

from fastapi import APIRouter

from app.database.models import utcnow
from app.database.repositories import ApprovalRepository
from app.database.schemas import ApprovalCreate, ApprovalDecision, ApprovalRead
from app.dependencies import CurrentAuth, SessionDep
from app.exceptions import InvalidInputError, NotFoundError
from app.security.approval import action_hash

router = APIRouter(prefix="/api/approvals", tags=["approvals"])
APPROVAL_TTL_SECONDS = 300


@router.post("", response_model=ApprovalRead, status_code=201)
async def create_approval(
    body: ApprovalCreate, context: CurrentAuth, session: SessionDep
) -> ApprovalRead:
    """Store a short-lived approval bound to canonical tool arguments."""
    args = json.dumps(body.arguments, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    approval = await ApprovalRepository(session).create(
        context.user.id,
        body.tool_name,
        args,
        action_hash(context.user.id, body.tool_name, body.arguments),
        utcnow() + timedelta(seconds=APPROVAL_TTL_SECONDS),
    )
    await session.commit()
    return ApprovalRead.model_validate(approval)


@router.post("/{approval_id}/decision", response_model=ApprovalRead)
async def decide_approval(
    approval_id: int,
    body: ApprovalDecision,
    context: CurrentAuth,
    session: SessionDep,
) -> ApprovalRead:
    """Record the account owner's decision; expired or previously decided requests cannot change."""
    approval = await ApprovalRepository(session).get(context.user.id, approval_id)
    if approval is None:
        raise NotFoundError("Approval request not found.")
    if approval.status != "pending":
        raise InvalidInputError("This approval request is no longer pending.")
    if approval.expires_at <= utcnow():
        approval.status = "expired"
        await session.commit()
        raise InvalidInputError("This approval request has expired.")
    approval.status = body.decision
    approval.resolved_at = utcnow()
    await session.commit()
    return ApprovalRead.model_validate(approval)
