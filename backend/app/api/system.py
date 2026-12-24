"""System routes. Only a health check for now; monitoring endpoints arrive in later steps."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app import __version__
from app.database.database import Database
from app.database.migrations import head_revision
from app.dependencies import CurrentAuth, SettingsDep
from app.exceptions import ServiceUnavailableError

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
