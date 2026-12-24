"""Build local Markdown and PDF exports from user-owned records."""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, time
from html import escape
from io import BytesIO
from pathlib import Path
from typing import Any

from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.database.models import ChatSession, Conversation, Decision, Document, Memory, Message, Task
from app.rag.document_parser import DocumentParser

EXPORT_SCOPES = {"conversations", "research", "memories", "documents", "tasks", "decisions"}


def _date_range(start: date | None, end: date | None) -> tuple[datetime | None, datetime | None]:
    if start and end and start > end:
        raise ValueError("Start date must be on or before end date.")
    lower = datetime.combine(start, time.min, tzinfo=UTC) if start else None
    upper = datetime.combine(end, time.max, tzinfo=UTC) if end else None
    return lower, upper


def _within(value: datetime, lower: datetime | None, upper: datetime | None) -> bool:
    return (lower is None or value >= lower) and (upper is None or value <= upper)


async def collect_export(
    session: AsyncSession,
    settings: Settings,
    user_id: int,
    scopes: set[str],
    start: date | None,
    end: date | None,
) -> str:
    lower, upper = _date_range(start, end)
    unknown = scopes - EXPORT_SCOPES
    if unknown:
        raise ValueError(f"Unknown export scope: {', '.join(sorted(unknown))}")
    sections = ["# JARVIS local export", "", f"Generated: {datetime.now(UTC).isoformat()}"]
    if "conversations" in scopes:
        rows = await session.execute(
            select(Conversation, Message)
            .join(ChatSession, ChatSession.id == Conversation.session_id)
            .join(Message, Message.conversation_id == Conversation.id)
            .where(ChatSession.user_id == user_id)
            .order_by(Conversation.id, Message.created_at)
        )
        current = None
        for conversation, message in rows:
            if not _within(message.created_at, lower, upper):
                continue
            if current != conversation.id:
                current = conversation.id
                sections.extend(["", f"## Conversation: {conversation.title}", ""])
            sections.extend(
                [
                    f"### {message.role.title()} — {message.created_at.isoformat()}",
                    message.content,
                    "",
                ]
            )
    if "research" in scopes:
        root = (
            settings.resolve_path(settings.export_directory).resolve() / "research" / str(user_id)
        )
        if root.is_dir():
            for path in sorted(root.glob("*.md")):
                resolved = path.resolve()
                if resolved.is_relative_to(root.resolve()) and _within(
                    datetime.fromtimestamp(path.stat().st_mtime, UTC), lower, upper
                ):
                    sections.extend(["", path.read_text(encoding="utf-8"), ""])
    if "memories" in scopes:
        memory_rows = await session.scalars(
            select(Memory).where(Memory.user_id == user_id).order_by(Memory.created_at)
        )
        sections.extend(["", "## Memories", ""])
        for memory in memory_rows:
            if _within(memory.created_at, lower, upper):
                sections.extend([f"- {memory.created_at.isoformat()}: {memory.content}"])
    if "documents" in scopes:
        document_rows = await session.scalars(
            select(Document).where(Document.user_id == user_id).order_by(Document.created_at)
        )
        root = settings.resolve_path(settings.document_directory).resolve()
        sections.extend(["", "## Documents", ""])
        for stored_document in document_rows:
            path = Path(stored_document.file_path).resolve()
            if (
                _within(stored_document.created_at, lower, upper)
                and path.is_relative_to(root)
                and path.is_file()
            ):
                content, _ = await asyncio.to_thread(
                    DocumentParser().parse, path.read_bytes(), path.suffix.lower()
                )
                sections.extend(
                    [
                        f"### {stored_document.filename}",
                        "\n\n".join(item.text for item in content),
                        "",
                    ]
                )
    if "tasks" in scopes:
        task_rows = await session.scalars(
            select(Task).where(Task.user_id == user_id).order_by(Task.created_at)
        )
        sections.extend(["", "## Tasks", ""])
        for task in task_rows:
            if _within(task.created_at, lower, upper):
                due = task.due_at.isoformat() if task.due_at else "no due date"
                sections.append(f"- [{'x' if task.completed else ' '}] {task.title} ({due})")
    if "decisions" in scopes:
        decision_rows = await session.scalars(
            select(Decision).where(Decision.user_id == user_id).order_by(Decision.created_at)
        )
        sections.extend(["", "## Consented decisions", ""])
        for decision in decision_rows:
            if _within(decision.created_at, lower, upper):
                sections.extend(
                    [
                        f"### {decision.topic} — {decision.created_at.isoformat()}",
                        decision.content,
                        f"Source: {decision.source or 'user entered'}",
                        "",
                    ]
                )
    return "\n".join(sections)


def render_pdf(markdown: str) -> bytes:
    """Render Markdown text as a readable, dependency-light local PDF."""
    output = BytesIO()
    document = SimpleDocTemplate(output, pagesize=letter, title="JARVIS local export")
    styles = getSampleStyleSheet()
    story: list[Any] = []
    for raw in markdown.splitlines():
        line = raw.strip()
        if not line:
            story.append(Spacer(1, 6))
        elif line.startswith("### "):
            story.append(Paragraph(escape(line[4:]), styles["Heading3"]))
        elif line.startswith("## "):
            story.append(Paragraph(escape(line[3:]), styles["Heading2"]))
        elif line.startswith("# "):
            story.append(Paragraph(escape(line[2:]), styles["Title"]))
        else:
            story.append(Paragraph(escape(line).replace("  ", "&nbsp;&nbsp;"), styles["BodyText"]))
    document.build(story)
    return output.getvalue()
