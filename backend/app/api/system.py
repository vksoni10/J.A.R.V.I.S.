"""Health checks and authenticated local system monitoring routes."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel

from app import __version__
from app.config import BACKEND_DIR, REPO_ROOT
from app.database.database import Database
from app.database.migrations import head_revision
from app.dependencies import CurrentAuth, SessionDep, SettingsDep
from app.exceptions import PermissionDeniedError, ServiceUnavailableError
from app.monitoring.error_tracker import recent_log_entries
from app.monitoring.health import collect_health
from app.monitoring.metrics import collect_metrics
from app.monitoring.tracing import recent_traces
from app.security.authorization import has_permission

router = APIRouter(tags=["system"])

_STARTED = time.monotonic()


class HealthResponse(BaseModel):
    status: Literal["ok"]
    app: str
    version: str
    environment: str
    uptime_seconds: float
    timestamp: datetime


@router.get("/health", response_model=HealthResponse, summary="Liveness check")
async def health(settings: SettingsDep) -> HealthResponse:
    """Tells you the server is running. Deliberately reveals no paths or settings."""
    return HealthResponse(
        status="ok",
        app=settings.app_name,
        version=__version__,
        environment=settings.app_env,
        uptime_seconds=round(time.monotonic() - _STARTED, 1),
        timestamp=datetime.now(UTC),
    )


class ReadyResponse(BaseModel):
    status: Literal["ready"]
    database: Literal["ok"]
    schema_version: str


@router.get("/health/ready", response_model=ReadyResponse, summary="Readiness check")
async def ready(request: Request) -> ReadyResponse:
    """Ready means: the database answers and its tables match this version of the code."""
    db: Database = request.app.state.db
    if not await db.ping():
        raise ServiceUnavailableError("The database is not reachable.")
    current = await db.schema_version()
    if current is None or current != head_revision():
        raise ServiceUnavailableError(
            "The database schema is out of date. Run: python scripts/migrate.py"
        )
    return ReadyResponse(status="ready", database="ok", schema_version=current)


@router.get("/api/system/resources", summary="Current memory use and model load warning")
async def resources(_: CurrentAuth, request: Request) -> dict[str, int | float | bool]:
    status = request.app.state.resources.status()
    return {
        "total_bytes": status.total_bytes,
        "available_bytes": status.available_bytes,
        "used_percent": status.used_percent,
        "warning": status.warning,
        "warning_threshold_percent": status.warning_threshold_percent,
    }


@router.get("/api/system/overview", summary="Live data for the local HUD dashboard")
async def overview(
    context: CurrentAuth,
    request: Request,
    session: SessionDep,
) -> dict[str, object]:
    """Return host gauges and the caller's own recent assistant activity."""
    can_view_system = has_permission(context.user.role, "access_system_info")
    health_status = (
        await collect_health(request.app.state.db, request.app.state.models)
        if can_view_system
        else None
    )
    traces = await recent_traces(session, context.user.id)
    resource_status = request.app.state.resources.status() if can_view_system else None
    return {
        "health": health_status,
        "uptime_seconds": round(time.monotonic() - _STARTED, 1),
        "metrics": collect_metrics(REPO_ROOT) if can_view_system else None,
        "resource_warning": resource_status.warning if resource_status else False,
        "resource_warning_threshold_percent": (
            resource_status.warning_threshold_percent if resource_status else None
        ),
        "model_stats": request.app.state.models.stats_summary()["models"]
        if can_view_system
        else {},
        "traces": traces,
    }


@router.get("/api/system/logs", summary="Recent redacted local application logs")
async def logs(
    context: CurrentAuth,
    limit: int = Query(default=100, ge=1, le=500),
    level: Literal["ALL", "DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "ALL",
) -> dict[str, object]:
    """Show only bounded, redacted log fields to system administrators."""
    if not has_permission(context.user.role, "access_system_info"):
        raise PermissionDeniedError("Your account cannot view system logs.")
    log_path = BACKEND_DIR / "logs" / "jarvis.log"
    return {
        "enabled": log_path.is_file(),
        "entries": recent_log_entries(log_path, limit, level),
    }
