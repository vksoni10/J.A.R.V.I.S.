"""Re-authenticated full account export and account-scoped deletion."""

from __future__ import annotations

import asyncio
from typing import Annotated

from fastapi import APIRouter, File, Form, Request, Response, UploadFile
from pydantic import BaseModel, Field

from app.dependencies import CurrentAuth
from app.exceptions import AuthenticationError, InvalidInputError
from app.security.authentication import verify_password

router = APIRouter(prefix="/api/data", tags=["data portability"])


class ExportRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)


class DeleteRequest(ExportRequest):
    confirm_username: str = Field(min_length=1, max_length=64)
    remove_audit: bool = False


async def _reauthenticate(context: CurrentAuth, password: str) -> None:
    if not await asyncio.to_thread(verify_password, context.user.password_hash, password):
        raise AuthenticationError("The password is incorrect.")


@router.post("/bundle")
async def export_full_bundle(
    body: ExportRequest, context: CurrentAuth, request: Request
) -> Response:
    await _reauthenticate(context, body.password)
    bundle = await request.app.state.data_portability.export_bundle(context.user.id)
    return Response(
        bundle,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="jarvis-data-bundle.zip"'},
    )


@router.post("/restore")
async def restore_full_bundle(
    context: CurrentAuth,
    request: Request,
    password: Annotated[str, Form(min_length=1, max_length=128)],
    bundle: Annotated[UploadFile, File()],
) -> dict[str, object]:
    """Re-authenticate and restore a validated bundle into the current empty account."""
    await _reauthenticate(context, password)
    payload = await bundle.read(100 * 1024 * 1024 + 1)
    if len(payload) > 100 * 1024 * 1024:
        raise InvalidInputError("Restore bundles must be no larger than 100 MB.")
    return await request.app.state.data_portability.restore_bundle(context.user.id, payload)


@router.delete("")
async def delete_account_data(
    body: DeleteRequest, context: CurrentAuth, request: Request
) -> dict[str, object]:
    await _reauthenticate(context, body.password)
    if body.confirm_username != context.user.username:
        raise InvalidInputError("Type the account username exactly to confirm deletion.")
    return await request.app.state.data_portability.delete_account(
        context.user.id, preserve_anonymous_audit=not body.remove_audit
    )
