"""System routes. Only a health check for now; monitoring endpoints arrive in later steps."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from app import __version__
from app.dependencies import SettingsDep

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
