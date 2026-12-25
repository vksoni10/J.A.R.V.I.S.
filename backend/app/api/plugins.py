"""Owner-reviewed plugin discovery and exact-action approved MCP execution."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.database.models import utcnow
from app.database.repositories import ApprovalRepository, AuditRepository
from app.dependencies import CurrentAuth, SessionDep
from app.exceptions import InvalidInputError, PermissionDeniedError
from app.security.approval import action_hash
from app.security.authorization import has_permission

router = APIRouter(prefix="/api/plugins", tags=["plugins"])


class PluginReview(BaseModel):
    enabled: bool
    permissions: list[str] = Field(default_factory=list, max_length=20)


class PluginCall(BaseModel):
    arguments: dict[str, Any] = Field(default_factory=dict)
    approval_id: int | None = Field(default=None, gt=0)


def _owner(context: Any) -> None:
    if not has_permission(context.user.role, "manage_plugins"):
        raise PermissionDeniedError("Only the local administrator may review plugins.")


@router.get("")
async def list_plugins(context: CurrentAuth, request: Request) -> dict[str, Any]:
    return {
        "enabled_by_config": request.app.state.settings.enable_plugins,
        "local_sandbox": False,
        "plugins": await request.app.state.plugins.list_installed(),
    }


@router.put("/{name}/review")
async def review_plugin(
    name: str,
    body: PluginReview,
    context: CurrentAuth,
    session: SessionDep,
    request: Request,
) -> dict[str, Any]:
    _owner(context)
    result = await request.app.state.plugins.review(name, body.enabled, body.permissions)
    await AuditRepository(session).record(
        "plugin_reviewed",
        user_id=context.user.id,
        details={"plugin": name, "enabled": body.enabled, "permissions": result["permissions"]},
        ip_address=request.client.host if request.client else None,
    )
    await session.commit()
    return result


@router.get("/{name}/tools")
async def list_plugin_tools(
    name: str, context: CurrentAuth, request: Request
) -> list[dict[str, Any]]:
    return await request.app.state.plugins.tools(name)


@router.post("/{name}/tools/{tool_name}/execute")
async def execute_plugin_tool(
    name: str,
    tool_name: str,
    body: PluginCall,
    context: CurrentAuth,
    session: SessionDep,
    request: Request,
) -> dict[str, Any]:
    prefix = f"{name}__"
    raw_tool_name = tool_name[len(prefix) :] if tool_name.startswith(prefix) else tool_name
    permission = await request.app.state.plugins.permission_for(name, raw_tool_name)
    if not has_permission(context.user.role, permission):
        raise PermissionDeniedError(f"Your account does not have the '{permission}' permission.")
    full_name = f"plugin:{name}__{raw_tool_name}"
    fingerprint = action_hash(context.user.id, full_name, body.arguments)
    approvals = ApprovalRepository(session)
    if body.approval_id is None:
        args = json.dumps(body.arguments, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        approval = await approvals.create(
            context.user.id,
            full_name,
            args,
            fingerprint,
            utcnow() + timedelta(minutes=5),
        )
        await session.commit()
        return {"status": "approval_required", "approval_id": approval.id}
    if not await approvals.consume(context.user.id, body.approval_id, fingerprint, utcnow()):
        raise InvalidInputError(
            "Approval is missing, expired, already used, or for another plugin action."
        )
    result = await request.app.state.plugins.call(name, raw_tool_name, body.arguments)
    await AuditRepository(session).record(
        "plugin_tool_executed",
        user_id=context.user.id,
        details={"plugin": name, "tool": tool_name, "action_hash": fingerprint},
        ip_address=request.client.host if request.client else None,
    )
    await session.commit()
    return {"status": "completed", "plugin": name, "tool": tool_name, "result": result}
