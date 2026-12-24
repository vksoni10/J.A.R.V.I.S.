"""Plan-tool execution endpoint; sensitive calls require a matching one-time approval."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Request
from pydantic import ValidationError

from app.database.models import utcnow
from app.database.repositories import ApprovalRepository, AuditRepository
from app.database.schemas import ToolExecutionRequest
from app.dependencies import CurrentAuth, SessionDep
from app.exceptions import InvalidInputError, NotFoundError, PermissionDeniedError
from app.security.approval import action_hash
from app.security.authorization import has_permission

router = APIRouter(prefix="/api/agents", tags=["agents"])


@router.get("/tools")
async def discover_tools(_: CurrentAuth, request: Request) -> list[dict[str, str]]:
    """Discover the locally available tools through MCP."""
    return await request.app.state.mcp_tools.list_tools()


@router.post("/tools/execute")
async def execute_tool(
    body: ToolExecutionRequest, context: CurrentAuth, session: SessionDep, request: Request
) -> dict[str, Any]:
    registry = request.app.state.tools
    try:
        tool = registry.get(body.tool)
    except KeyError as exc:
        raise NotFoundError("Tool not found.") from exc
    if not has_permission(context.user.role, tool.permission):
        raise PermissionDeniedError("Your account does not have permission to use this tool.")
    try:
        arguments = tool.input_model.model_validate(body.arguments)
    except ValidationError as exc:
        raise InvalidInputError("Tool arguments are invalid.") from exc

    args = arguments.model_dump(mode="json")
    fingerprint = action_hash(context.user.id, tool.name, args)
    approvals = ApprovalRepository(session)
    if tool.sensitive and body.approval_id is None:
        encoded = json.dumps(args, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        approval = await approvals.create(
            context.user.id,
            tool.name,
            encoded,
            fingerprint,
            utcnow() + timedelta(seconds=300),
        )
        await session.commit()
        return {"status": "approval_required", "approval_id": approval.id}
    if tool.sensitive and not await approvals.consume(
        context.user.id, body.approval_id or 0, fingerprint, utcnow()
    ):
        raise InvalidInputError(
            "Approval is missing, expired, already used, or for another action."
        )

    result = await request.app.state.mcp_tools.call(tool.name, args)
    await AuditRepository(session).record(
        "tool_executed",
        user_id=context.user.id,
        details={"tool": tool.name, "action_hash": fingerprint},
        ip_address=request.client.host if request.client else None,
    )
    await session.commit()
    return {"status": "completed", "tool": tool.name, "result": result}
