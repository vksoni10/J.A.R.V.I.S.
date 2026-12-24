"""Preview and run approved local automation templates."""

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.automation.file_manager import preview_organization
from app.dependencies import CurrentAuth
from app.exceptions import PermissionDeniedError
from app.security.authorization import has_permission

router = APIRouter(prefix="/api/automation", tags=["automation"])


class OrganizePreviewRequest(BaseModel):
    root: str = Field(min_length=1, max_length=1000)


@router.post("/organize/preview")
async def organize_preview(
    body: OrganizePreviewRequest, context: CurrentAuth, request: Request
) -> dict[str, object]:
    if not has_permission(context.user.role, "write_files"):
        raise PermissionDeniedError("Your account cannot organize files.")
    actions = preview_organization(body.root, request.app.state.settings)
    return {
        "tool": "organize_downloads",
        "arguments": {"root": body.root, "moves": actions},
        "moves": actions,
    }
