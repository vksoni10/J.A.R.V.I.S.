"""Local exports, note-folder import, unified search, and consented decisions."""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import UTC, date, datetime
from pathlib import PurePosixPath
from typing import Annotated, Any

import frontmatter
from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.algorithms.ranking import reciprocal_rank_fusion
from app.database.fts import search_messages
from app.database.models import (
    ChatSession,
    Conversation,
    Decision,
    Document,
    Memory,
    Message,
    Task,
    User,
)
from app.dependencies import CurrentAuth, SessionDep
from app.exceptions import InvalidInputError, JarvisError, NotFoundError
from app.services.export_service import EXPORT_SCOPES, collect_export, render_pdf

router = APIRouter(tags=["knowledge"])
WIKILINK = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|([^\]]+))?\]\]")


class DecisionCreate(BaseModel):
    topic: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=5000)
    source: str | None = Field(default=None, max_length=500)
    consent: bool


def _dt(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _in_range(value: datetime, start: date | None, end: date | None) -> bool:
    current = value.astimezone(UTC).date()
    return (start is None or current >= start) and (end is None or current <= end)


def _terms(query: str) -> set[str]:
    return {word.casefold() for word in re.findall(r"[\w]{2,}", query)}


def _match_score(query_terms: set[str], text: str) -> float:
    terms = set(re.findall(r"[\w]{2,}", text.casefold()))
    return len(query_terms & terms) / max(1, len(query_terms))


@router.get("/api/search")
async def unified_search(
    q: str,
    context: CurrentAuth,
    session: SessionDep,
    request: Request,
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = 30,
) -> dict[str, list[dict[str, Any]]]:
    query = q.strip()
    if not 1 <= len(query) <= 500 or limit < 1 or limit > 100:
        raise InvalidInputError(
            "Search text must contain 1–500 characters and limit must be 1–100."
        )
    if start_date and end_date and start_date > end_date:
        raise InvalidInputError("Start date must be on or before end date.")
    user_id = context.user.id
    terms = _terms(query)
    grouped: list[list[tuple[str, dict[str, Any]]]] = []

    message_hits = await search_messages(session, user_id, query, limit=100)
    message_ids = [hit.message_id for hit in message_hits]
    if message_ids:
        rows = await session.execute(
            select(Message)
            .join(Conversation, Message.conversation_id == Conversation.id)
            .join(ChatSession, ChatSession.id == Conversation.session_id)
            .where(Message.id.in_(message_ids), ChatSession.user_id == user_id)
        )
        by_id = {message.id: message for message in rows}
        message_ranked = []
        for hit in message_hits:
            message = by_id.get(hit.message_id)
            if message and _in_range(message.created_at, start_date, end_date):
                result = {
                    "type": "conversation",
                    "id": hit.conversation_id,
                    "item_id": message.id,
                    "title": f"{message.role.title()} message",
                    "snippet": hit.snippet,
                    "created_at": _dt(message.created_at),
                    "source": f"/chat?conversation={hit.conversation_id}",
                }
                message_ranked.append((f"conversation:{message.id}", result))
        grouped.append(message_ranked)

    tasks = await session.scalars(
        select(Task).where(Task.user_id == user_id).order_by(Task.created_at.desc())
    )
    grouped.append(
        [
            (
                f"task:{task.id}",
                {
                    "type": "task",
                    "id": task.id,
                    "title": task.title,
                    "snippet": task.title,
                    "created_at": _dt(task.created_at),
                    "source": "/tasks",
                },
            )
            for task in tasks
            if _in_range(task.created_at, start_date, end_date)
            and _match_score(terms, task.title) > 0
        ]
    )

    memories: Iterable[Memory] = await session.scalars(
        select(Memory).where(Memory.user_id == user_id).order_by(Memory.created_at.desc())
    )
    user = await session.get(User, user_id)
    memory_rows = list(memories) if user and user.memory_enabled else []
    grouped.append(
        [
            (
                f"memory:{row.id}",
                {
                    "type": "memory",
                    "id": row.id,
                    "title": "Saved memory",
                    "snippet": row.content[:320],
                    "created_at": _dt(row.created_at),
                    "source": "/memory",
                },
            )
            for row in memory_rows
            if _in_range(row.created_at, start_date, end_date)
            and _match_score(terms, row.content) > 0
        ]
    )

    decisions = await session.scalars(
        select(Decision).where(Decision.user_id == user_id).order_by(Decision.created_at.desc())
    )
    grouped.append(
        [
            (
                f"decision:{row.id}",
                {
                    "type": "decision",
                    "id": row.id,
                    "title": row.topic,
                    "snippet": row.content[:320],
                    "created_at": _dt(row.created_at),
                    "source": "/knowledge#decision-title",
                },
            )
            for row in decisions
            if user
            and user.memory_enabled
            and _in_range(row.created_at, start_date, end_date)
            and _match_score(terms, row.topic + " " + row.content) > 0
        ]
    )

    document_rows = await session.scalars(select(Document).where(Document.user_id == user_id))
    document_map = {row.id: row for row in document_rows}
    document_hits = (
        await request.app.state.documents.retrieve(user_id, query, limit=100)
        if document_map
        else []
    )
    grouped.append(
        [
            (
                f"document:{hit['document_id']}:{index}",
                {
                    "type": "document",
                    "id": hit["document_id"],
                    "title": hit["filename"],
                    "snippet": hit["text"][:320],
                    "page": hit.get("page"),
                    "created_at": _dt(document_map[hit["document_id"]].created_at),
                    "source": "/documents",
                },
            )
            for index, hit in enumerate(document_hits)
            if hit["document_id"] in document_map
            and _in_range(document_map[hit["document_id"]].created_at, start_date, end_date)
        ]
    )

    report_root = (
        request.app.state.settings.resolve_path(
            request.app.state.settings.export_directory
        ).resolve()
        / "research"
        / str(user_id)
    )
    reports = []
    if report_root.is_dir():
        for path in report_root.glob("*.md"):
            resolved = path.resolve()
            if not resolved.is_relative_to(report_root.resolve()):
                continue
            created = datetime.fromtimestamp(path.stat().st_mtime, UTC)
            content = path.read_text(encoding="utf-8", errors="replace")
            if _in_range(created, start_date, end_date) and _match_score(terms, content):
                reports.append(
                    (
                        f"research:{path.name}",
                        {
                            "type": "research",
                            "id": path.name,
                            "title": path.stem,
                            "snippet": content[:320],
                            "created_at": _dt(created),
                            "source": "/research",
                        },
                    )
                )
    grouped.append(reports)

    fused = reciprocal_rank_fusion([[key for key, _ in group] for group in grouped])
    results = {key: result for group in grouped for key, result in group}
    now = datetime.now(UTC)
    ranked_results = []
    for key, score in fused:
        if key not in results:
            continue
        row = results[key]
        created = datetime.fromisoformat(row["created_at"]) if row["created_at"] else now
        age_days = max(0.0, (now - created).total_seconds() / 86_400)
        ranked_results.append(row | {"score": score + 1 / (1 + age_days) * 0.002})
    ranked_results.sort(key=lambda row: row["score"], reverse=True)
    return {"results": ranked_results[:limit]}


@router.get("/api/exports")
async def export_data(
    context: CurrentAuth,
    session: SessionDep,
    request: Request,
    format: str = "markdown",
    scopes: str = "conversations,research,memories",
    start_date: date | None = None,
    end_date: date | None = None,
) -> Response:
    if format not in {"markdown", "pdf"}:
        raise InvalidInputError("Export format must be markdown or pdf.")
    chosen = {item.strip() for item in scopes.split(",") if item.strip()}
    if not chosen or chosen - EXPORT_SCOPES:
        raise InvalidInputError("Select one or more supported export scopes.")
    try:
        markdown = await collect_export(
            session, request.app.state.settings, context.user.id, chosen, start_date, end_date
        )
    except ValueError as exc:
        raise InvalidInputError(str(exc)) from exc
    if format == "markdown":
        return Response(
            markdown,
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="jarvis-export.md"'},
        )
    return Response(
        render_pdf(markdown),
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="jarvis-export.pdf"'},
    )


@router.post("/api/import/notes")
async def import_notes(
    context: CurrentAuth,
    request: Request,
    files: Annotated[list[UploadFile], File()],
    relative_paths: Annotated[list[str], Form()],
) -> dict[str, Any]:
    if len(files) != len(relative_paths) or len(files) > 500:
        raise InvalidInputError("Provide a relative path for each of at most 500 notes.")
    parsed: list[tuple[str, str, dict[str, Any]]] = []
    total_bytes = 0
    total_limit = request.app.state.settings.max_upload_mb * 1024 * 1024
    for upload, relative in zip(files, relative_paths, strict=True):
        relative_path = PurePosixPath(relative.replace("\\", "/"))
        if (
            relative_path.is_absolute()
            or ".." in relative_path.parts
            or relative_path.suffix.lower() not in {".md", ".markdown"}
        ):
            raise InvalidInputError(
                "Note import accepts Markdown files with safe relative paths only."
            )
        content = await upload.read(request.app.state.settings.max_upload_mb * 1024 * 1024 + 1)
        total_bytes += len(content)
        if total_bytes > total_limit:
            raise InvalidInputError("A note exceeds the configured upload size limit.")
        try:
            post = frontmatter.loads(content.decode("utf-8-sig"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise InvalidInputError(
                f"Could not parse note {relative_path.name} as UTF-8 Markdown."
            ) from exc
        links = sorted({match.group(1).strip() for match in WIKILINK.finditer(post.content)})
        tags = post.metadata.get("tags", [])
        if isinstance(tags, str):
            tags = [item.strip() for item in tags.split(",") if item.strip()]
        frontmatter_values = {
            key: str(value) for key, value in post.metadata.items() if key != "tags"
        }
        parsed.append(
            (
                str(relative_path),
                post.content,
                {
                    "tags": [str(tag) for tag in tags] if isinstance(tags, list) else [],
                    "wikilinks": links,
                    "backlinks": [],
                    "frontmatter": frontmatter_values,
                },
            )
        )
    links_by_target: dict[str, list[str]] = {}
    for note_path, _, metadata in parsed:
        for target in metadata["wikilinks"]:
            links_by_target.setdefault(PurePosixPath(target).stem.casefold(), []).append(
                PurePosixPath(note_path).stem
            )
    service = request.app.state.documents
    imported, errors = [], []
    for note_path, body, metadata in parsed:
        metadata["backlinks"] = sorted(
            set(links_by_target.get(PurePosixPath(note_path).stem.casefold(), []))
        )
        try:
            doc = await service.ingest(
                context.user.id,
                PurePosixPath(note_path).name,
                body.encode("utf-8"),
                source_metadata={
                    "note_path": note_path,
                    "tags": metadata["tags"],
                    "wikilinks": metadata["wikilinks"],
                    "backlinks": metadata["backlinks"],
                    **{
                        f"frontmatter_{key}": value
                        for key, value in metadata["frontmatter"].items()
                    },
                },
            )
            imported.append({"id": doc.id, "filename": doc.filename, "metadata": metadata})
        except JarvisError as exc:
            # A duplicate or malformed note should not prevent the rest of the vault importing.
            errors.append(
                {"path": note_path, "error": getattr(exc, "message", "Note import failed.")}
            )
    return {"imported": imported, "errors": errors}


@router.post("/api/decisions", status_code=201)
async def create_decision(
    body: DecisionCreate, context: CurrentAuth, session: SessionDep
) -> dict[str, Any]:
    if not body.consent:
        raise InvalidInputError("Explicit consent is required to save this decision.")
    topic, content = body.topic.strip(), body.content.strip()
    if not topic or not content:
        raise InvalidInputError("Decision topic and content cannot be blank.")
    row = Decision(
        user_id=context.user.id,
        topic=topic,
        content=content,
        source=body.source.strip() if body.source else None,
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return {
        "id": row.id,
        "topic": row.topic,
        "content": row.content,
        "source": row.source,
        "created_at": row.created_at.isoformat(),
        "consented_at": row.consented_at.isoformat(),
    }


@router.get("/api/decisions")
async def list_decisions(
    context: CurrentAuth, session: SessionDep
) -> dict[str, list[dict[str, Any]]]:
    rows = await session.scalars(
        select(Decision)
        .where(Decision.user_id == context.user.id)
        .order_by(Decision.created_at.desc())
    )
    return {
        "decisions": [
            {
                "id": row.id,
                "topic": row.topic,
                "content": row.content,
                "source": row.source,
                "created_at": row.created_at.isoformat(),
                "consented_at": row.consented_at.isoformat(),
            }
            for row in rows
        ]
    }


@router.delete("/api/decisions/{decision_id}", status_code=204)
async def delete_decision(decision_id: int, context: CurrentAuth, session: SessionDep) -> Response:
    row = await session.scalar(
        select(Decision).where(Decision.id == decision_id, Decision.user_id == context.user.id)
    )
    if row is None:
        raise NotFoundError("Decision not found.")
    await session.delete(row)
    await session.commit()
    return Response(status_code=204)
