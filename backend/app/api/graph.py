"""Authenticated, per-user knowledge graph extraction and queries."""

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.database.models import Document
from app.dependencies import CurrentAuth, SessionDep
from app.exceptions import InvalidInputError, NotFoundError
from app.services.knowledge_graph import KnowledgeGraphService

router = APIRouter(prefix="/api/graph", tags=["knowledge graph"])


class GraphBuild(BaseModel):
    document_id: int | None = Field(default=None, gt=0)


class EntityUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)


class EntityMerge(BaseModel):
    keep_id: int = Field(gt=0)
    merge_id: int = Field(gt=0)


def _service(request: Request) -> KnowledgeGraphService:
    return request.app.state.knowledge_graph


@router.get("")
async def graph_data(
    context: CurrentAuth,
    request: Request,
    mode: str = "overview",
    source_id: int | None = None,
    target_id: int | None = None,
) -> dict:
    if (source_id is None) != (target_id is None):
        raise InvalidInputError("A shortest path needs both a start and end entity.")
    result = await _service(request).graph_data(context.user.id, mode)
    if source_id is not None and target_id is not None:
        result["path"] = await _service(request).shortest_path(
            context.user.id, source_id, target_id
        )
    return result


@router.post("/index")
async def index_graph(
    body: GraphBuild, context: CurrentAuth, request: Request, session: SessionDep
) -> dict:
    if body.document_id is not None:
        ids = [body.document_id]
    else:
        ids = list(
            await session.scalars(
                select(Document.id).where(Document.user_id == context.user.id).order_by(Document.id)
            )
        )
    service = _service(request)
    indexed, errors = [], []
    for document_id in ids:
        try:
            indexed.append(
                {
                    "document_id": document_id,
                    **await service.index_document(context.user.id, document_id),
                }
            )
        except NotFoundError:
            errors.append({"document_id": document_id, "error": "Document not found."})
        except Exception as exc:
            errors.append(
                {
                    "document_id": document_id,
                    "error": getattr(exc, "message", "Entity extraction failed.")[:300],
                }
            )
    return {"indexed": indexed, "errors": errors}


@router.patch("/entities/{entity_id}")
async def update_entity(
    entity_id: int, body: EntityUpdate, context: CurrentAuth, request: Request
) -> dict:
    row = await _service(request).rename_entity(
        context.user.id, entity_id, body.name, body.description
    )
    return {
        "id": row.id,
        "name": row.name,
        "description": row.description,
        "confidence": row.confidence,
    }


@router.post("/entities/merge")
async def merge_entities(body: EntityMerge, context: CurrentAuth, request: Request) -> dict:
    row = await _service(request).merge_entities(context.user.id, body.keep_id, body.merge_id)
    return {
        "id": row.id,
        "name": row.name,
        "description": row.description,
        "confidence": row.confidence,
    }


@router.delete("/entities/{entity_id}", status_code=204)
async def delete_entity(entity_id: int, context: CurrentAuth, request: Request) -> None:
    await _service(request).delete_entity(context.user.id, entity_id)
