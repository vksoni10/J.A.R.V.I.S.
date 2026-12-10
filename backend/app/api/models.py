"""Language-model routes: see the installed models, switch between them, try one out."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request

from app.database.repositories import AuditRepository
from app.database.schemas import (
    ModelInfoRead,
    ModelsResponse,
    ModelTestRequest,
    ModelTestResponse,
    SetModelRequest,
)
from app.dependencies import CurrentAuth, ModelManagerDep, SessionDep, require_permission
from app.llm.model_manager import ManagerStatus
from app.llm.prompts import build_system_prompt
from app.llm.types import ChatMessage, ChatOptions
from app.services.auth_service import AuthContext

router = APIRouter(prefix="/api/models", tags=["models"])


def _to_response(status: ManagerStatus) -> ModelsResponse:
    return ModelsResponse(
        available=status.available,
        version=status.version,
        current=status.current,
        current_installed=status.current_installed,
        models=[
            ModelInfoRead(
                name=m.name,
                size_mb=round(m.size_bytes / 1_000_000, 1),
                family=m.family,
                parameter_size=m.parameter_size,
                quantization=m.quantization,
            )
            for m in status.models
        ],
    )


@router.get("", response_model=ModelsResponse, summary="Installed models and the current one")
async def list_models(_: CurrentAuth, manager: ModelManagerDep) -> ModelsResponse:
    """Always answers, even when Ollama is stopped (then `available` is false)."""
    return _to_response(await manager.status())


@router.put("/current", response_model=ModelsResponse, summary="Switch the active model")
async def set_current_model(
    body: SetModelRequest,
    context: Annotated[AuthContext, Depends(require_permission("manage_models"))],
    request: Request,
    manager: ModelManagerDep,
    session: SessionDep,
) -> ModelsResponse:
    previous = await manager.current_model()
    chosen = await manager.set_model(body.model)
    await AuditRepository(session).record(
        "model_changed",
        user_id=context.user.id,
        details={"from": previous, "to": chosen},
        ip_address=request.client.host if request.client else None,
    )
    await session.commit()
    return _to_response(await manager.status())


@router.get("/stats", summary="Recent speed measurements")
async def model_stats(_: CurrentAuth, manager: ModelManagerDep) -> dict[str, Any]:
    return manager.stats_summary()


@router.post("/test", response_model=ModelTestResponse, summary="Try the current model")
async def test_model(
    body: ModelTestRequest, context: CurrentAuth, manager: ModelManagerDep
) -> ModelTestResponse:
    """A quick end-to-end check that the model answers, with timings."""
    result = await manager.chat(
        [
            ChatMessage("system", build_system_prompt(user_name=context.user.username)),
            ChatMessage("user", body.prompt),
        ],
        options=ChatOptions(num_predict=80, temperature=0.3),
    )
    stats = result.stats
    return ModelTestResponse(
        model=stats.model,
        reply=result.content.strip(),
        first_token_ms=None if stats.first_token_ms is None else round(stats.first_token_ms, 1),
        total_ms=round(stats.total_ms, 1),
        tokens_per_second=round(stats.tokens_per_second, 1),
        completion_tokens=stats.completion_tokens,
    )
