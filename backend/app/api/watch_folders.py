"""User-owned opt-in watch folder controls."""

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.dependencies import CurrentAuth
from app.services.watch_folder_service import WatchFolderService

router = APIRouter(prefix="/api/watch-folders", tags=["watch folders"])


class WatchFolderCreate(BaseModel):
    path: str = Field(min_length=1, max_length=1000)


def _service(request: Request) -> WatchFolderService:
    return request.app.state.watch_folders


@router.get("")
async def list_watch_folders(context: CurrentAuth, request: Request) -> dict:
    service = _service(request)
    return {
        "enabled": service.settings.enable_watch_folders,
        "approved_roots": [str(root) for root in service._allowed_roots()],
        "folders": await service.list_for_user(context.user.id),
    }


@router.post("", status_code=201)
async def add_watch_folder(body: WatchFolderCreate, context: CurrentAuth, request: Request) -> dict:
    row = await _service(request).add(context.user.id, body.path)
    return {"id": row.id, "path": row.path, "enabled": row.enabled}


@router.delete("/{watch_id}", status_code=204)
async def remove_watch_folder(watch_id: int, context: CurrentAuth, request: Request) -> None:
    await _service(request).remove(context.user.id, watch_id)


@router.post("/{watch_id}/retry")
async def retry_watch_folder(
    watch_id: int, context: CurrentAuth, request: Request
) -> dict[str, int]:
    return {"queued": await _service(request).retry_failed(context.user.id, watch_id)}
