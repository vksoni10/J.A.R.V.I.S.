"""Re-authenticated full account export and account-scoped deletion."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Request, Response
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
