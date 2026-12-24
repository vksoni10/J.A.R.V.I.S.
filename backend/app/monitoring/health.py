"""Health summary for the signed-in system dashboard."""

from __future__ import annotations

from app.database.database import Database
from app.llm.model_manager import ModelManager


async def collect_health(database: Database, models: ModelManager) -> dict[str, object]:
    """Report database readiness and local model availability from live services."""
    database_ready = await database.ping()
    model_status = await models.status()
    return {
        "database": "online" if database_ready else "offline",
        "model_service": "online" if model_status.available else "offline",
        "model": model_status.current,
        "model_installed": model_status.current_installed,
    }
