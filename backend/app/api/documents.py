"""Authenticated upload, status and deletion for the local document index."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, File, Request, UploadFile, status
from fastapi.responses import Response

from app.database.schemas import DocumentRead
from app.dependencies import CurrentAuth
from app.exceptions import InvalidInputError
from app.services.document_service import DocumentService

router = APIRouter(prefix="/api/documents", tags=["documents"])


def _service(request: Request) -> DocumentService:
    return request.app.state.documents


@router.post("", response_model=DocumentRead, status_code=status.HTTP_201_CREATED)
async def upload_document(
    context: CurrentAuth,
    request: Request,
    document: Annotated[UploadFile, File(description="PDF, DOCX, TXT or Markdown file")],
) -> DocumentRead:
    """Index a supported private file using the local embedding model and vector store."""
    settings = request.app.state.settings
    limit = settings.max_upload_mb * 1024 * 1024
    try:
        content = await document.read(limit + 1)
    finally:
        await document.close()
    if len(content) > limit:
        raise InvalidInputError(f"Documents must be no larger than {settings.max_upload_mb} MB.")
    if not document.filename:
        raise InvalidInputError("The uploaded document needs a filename.")
    stored = await _service(request).ingest(context.user.id, document.filename, content)
    return DocumentRead.model_validate(stored)


@router.get("", response_model=list[DocumentRead])
async def list_documents(context: CurrentAuth, request: Request) -> list[DocumentRead]:
    return [
        DocumentRead.model_validate(item)
        for item in await _service(request).list_documents(context.user.id)
    ]


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(document_id: int, context: CurrentAuth, request: Request) -> Response:
    if document_id < 1:
        raise InvalidInputError("Document ID must be a positive integer.")
    await _service(request).delete(context.user.id, document_id)
    await request.app.state.knowledge_graph.remove_document(context.user.id, document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
