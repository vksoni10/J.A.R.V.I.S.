"""Authenticated controls for explicitly consented long-term memories."""

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.database.models import Memory, User, utcnow
from app.dependencies import CurrentAuth, SessionDep
from app.exceptions import InvalidInputError, NotFoundError

router = APIRouter(prefix="/api/memory", tags=["memory"])


class MemoryWrite(BaseModel):
    content: str = Field(min_length=1, max_length=1000)


class MemoryRead(BaseModel):
    id: int
    content: str
    enabled: bool


@router.get("", response_model=list[MemoryRead])
async def list_memories(context: CurrentAuth, session: SessionDep) -> list[Memory]:
    rows = await session.scalars(
        select(Memory).where(Memory.user_id == context.user.id).order_by(Memory.id)
    )
    return list(rows)


@router.post("", response_model=MemoryRead, status_code=201)
async def create_memory(
    body: MemoryWrite, context: CurrentAuth, session: SessionDep, request: Request
) -> Memory:
    content = body.content.strip()
    if not content:
        raise InvalidInputError("Memory cannot be blank.")
    memory = Memory(user_id=context.user.id, content=content, enabled=True)
    session.add(memory)
    await session.commit()
    await session.refresh(memory)
    await request.app.state.documents.index_memory(context.user.id, memory.id, memory.content)
    return memory


@router.patch("/{memory_id}", response_model=MemoryRead)
async def update_memory(
    memory_id: int, body: MemoryWrite, context: CurrentAuth, session: SessionDep, request: Request
) -> Memory:
    memory = await session.scalar(
        select(Memory).where(Memory.id == memory_id, Memory.user_id == context.user.id)
    )
    if memory is None:
        raise NotFoundError("Memory not found.")
    memory.content = body.content.strip()
    memory.updated_at = utcnow()
    await session.commit()
    await request.app.state.documents.index_memory(context.user.id, memory.id, memory.content)
    return memory


@router.delete("/{memory_id}", status_code=204)
async def delete_memory(
    memory_id: int, context: CurrentAuth, session: SessionDep, request: Request
) -> Response:
    memory = await session.scalar(
        select(Memory).where(Memory.id == memory_id, Memory.user_id == context.user.id)
    )
    if memory is None:
        raise NotFoundError("Memory not found.")
    await request.app.state.documents.forget_memory(context.user.id, memory.id)
    await session.delete(memory)
    await session.commit()
    return Response(status_code=204)


@router.delete("", status_code=204)
async def clear_memories(context: CurrentAuth, session: SessionDep, request: Request) -> Response:
    await request.app.state.documents.clear_memories(context.user.id)
    rows = await session.scalars(select(Memory).where(Memory.user_id == context.user.id))
    for row in rows:
        await session.delete(row)
    await session.commit()
    return Response(status_code=204)


@router.put("/enabled", response_model=dict[str, bool])
async def set_enabled(enabled: bool, context: CurrentAuth, session: SessionDep) -> dict[str, bool]:
    user = await session.get(User, context.user.id)
    if user is None:
        raise NotFoundError("User not found.")
    user.memory_enabled = enabled
    await session.commit()
    return {"enabled": enabled}


@router.get("/enabled", response_model=dict[str, bool])
async def get_enabled(context: CurrentAuth, session: SessionDep) -> dict[str, bool]:
    user = await session.get(User, context.user.id)
    return {"enabled": bool(user and user.memory_enabled)}
