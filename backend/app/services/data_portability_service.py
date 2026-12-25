"""Full user export and checked deletion across SQLite, Chroma and local files."""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import shutil
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import func, select

from app import __version__
from app.config import Settings
from app.database.database import Database
from app.database.models import (
    ActionApproval,
    AnswerTrace,
    AuditLog,
    AuthSession,
    ChatSession,
    Conversation,
    Decision,
    Document,
    Feedback,
    GraphEntity,
    GraphEvidence,
    GraphRelation,
    Memory,
    Message,
    Persona,
    Setting,
    Suggestion,
    Task,
    User,
    WatchedFile,
    WatchFolder,
)
from app.exceptions import NotFoundError
from app.services.document_service import DocumentService
from app.services.knowledge_graph import KnowledgeGraphService
from app.services.watch_folder_service import WatchFolderService

_DIRECT_USER_MODELS = (
    AuthSession,
    ChatSession,
    Persona,
    Setting,
    Feedback,
    ActionApproval,
    Document,
    Memory,
    Task,
    Suggestion,
    Decision,
    WatchFolder,
    GraphEntity,
    GraphEvidence,
    GraphRelation,
)


def _json_row(row: Any) -> dict[str, Any]:
    values = {column.key: getattr(row, column.key) for column in row.__mapper__.column_attrs}
    for key, value in values.items():
        if isinstance(value, datetime):
            values[key] = value.isoformat()
    return values


class DataPortabilityService:
    def __init__(
        self,
        db: Database,
        settings: Settings,
        documents: DocumentService,
        graph: KnowledgeGraphService,
        watch_folders: WatchFolderService,
    ) -> None:
        self.db = db
        self.settings = settings
        self.documents = documents
        self.graph = graph
        self.watch_folders = watch_folders

    async def export_bundle(self, user_id: int) -> bytes:
        async with self.db.session_scope() as session:
            user = await session.get(User, user_id)
            if user is None:
                raise NotFoundError("Account not found.")
            rows: dict[str, list[Any]] = {}
            for model in _DIRECT_USER_MODELS:
                if model is AuthSession:  # Never export authentication token hashes.
                    continue
                rows[model.__tablename__] = list(
                    (
                        await session.scalars(
                            select(model).where(model.user_id == user_id).order_by(model.id)
                        )
                    ).all()
                )
            rows["users"] = [user]
            rows["conversations"] = list(
                (
                    await session.scalars(
                        select(Conversation)
                        .join(ChatSession, Conversation.session_id == ChatSession.id)
                        .where(ChatSession.user_id == user_id)
                        .order_by(Conversation.id)
                    )
                ).all()
            )
            rows["messages"] = list(
                (
                    await session.scalars(
                        select(Message)
                        .join(Conversation, Message.conversation_id == Conversation.id)
                        .join(ChatSession, Conversation.session_id == ChatSession.id)
                        .where(ChatSession.user_id == user_id)
                        .order_by(Message.id)
                    )
                ).all()
            )
            rows["answer_traces"] = list(
                (
                    await session.scalars(
                        select(AnswerTrace)
                        .join(Message, AnswerTrace.message_id == Message.id)
                        .join(Conversation, Message.conversation_id == Conversation.id)
                        .join(ChatSession, Conversation.session_id == ChatSession.id)
                        .where(ChatSession.user_id == user_id)
                        .order_by(AnswerTrace.id)
                    )
                ).all()
            )
            rows["audit_log"] = list(
                (
                    await session.scalars(
                        select(AuditLog).where(AuditLog.user_id == user_id).order_by(AuditLog.id)
                    )
                ).all()
            )
            rows["watched_files"] = list(
                (
                    await session.scalars(
                        select(WatchedFile)
                        .join(WatchFolder, WatchedFile.watch_folder_id == WatchFolder.id)
                        .where(WatchFolder.user_id == user_id)
                        .order_by(WatchedFile.id)
                    )
                ).all()
            )
            docs = list(rows["documents"])

        bundle = io.BytesIO()
        checksums: dict[str, str] = {}
        row_counts: dict[str, int] = {}
        with zipfile.ZipFile(bundle, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for table, values in sorted(rows.items()):
                safe_rows = []
                for row in values:
                    item = _json_row(row)
                    if table == "users":
                        item.pop("password_hash", None)
                    if table == "documents":
                        item["file_path"] = f"documents/{row.id}-{Path(row.filename).name}"
                    safe_rows.append(item)
                relative = f"data/{table}.json"
                content = (json.dumps(safe_rows, ensure_ascii=False, indent=2) + "\n").encode()
                archive.writestr(relative, content)
                checksums[relative] = hashlib.sha256(content).hexdigest()
                row_counts[table] = len(safe_rows)

            document_root = self.settings.resolve_path(self.settings.document_directory).resolve()
            for document in docs:
                source = Path(document.file_path).resolve()
                if not source.is_relative_to(document_root) or not source.is_file():
                    continue
                relative = f"documents/{document.id}-{Path(document.filename).name}"
                content = source.read_bytes()
                archive.writestr(relative, content)
                checksums[relative] = hashlib.sha256(content).hexdigest()

            research_root = (
                self.settings.resolve_path(self.settings.export_directory).resolve()
                / "research"
                / str(user_id)
            )
            if research_root.is_dir() and not research_root.is_symlink():
                for source in sorted(research_root.glob("*.md")):
                    resolved = source.resolve()
                    if resolved.is_relative_to(research_root.resolve()) and resolved.is_file():
                        relative = f"research/{source.name}"
                        content = resolved.read_bytes()
                        archive.writestr(relative, content)
                        checksums[relative] = hashlib.sha256(content).hexdigest()

            instructions = {
                "vector_store": "ChromaDB data is intentionally not copied as a database file.",
                "restore": "Restore documents and memory records, then re-index them locally with the configured embedding model.",
                "not_exported": [
                    "authentication token hashes",
                    "password hashes",
                    "local Chroma database files",
                ],
            }
            content = (json.dumps(instructions, indent=2) + "\n").encode()
            archive.writestr("reindex-instructions.json", content)
            checksums["reindex-instructions.json"] = hashlib.sha256(content).hexdigest()
            manifest = {
                "format": "jarvis-data-bundle-v1",
                "app_version": __version__,
                "generated_at": datetime.now(UTC).isoformat(),
                "user_id": user_id,
                "row_counts": row_counts,
                "files": {name: {"sha256": digest} for name, digest in sorted(checksums.items())},
            }
            archive.writestr(
                "manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
            )
        return bundle.getvalue()

    async def delete_account(
        self, user_id: int, *, preserve_anonymous_audit: bool
    ) -> dict[str, Any]:
        async with self.db.session_scope() as session:
            user = await session.get(User, user_id)
            if user is None:
                raise NotFoundError("Account not found.")
            username = user.username
            documents = list(
                (await session.scalars(select(Document).where(Document.user_id == user_id))).all()
            )
            watch_ids = list(
                (
                    await session.scalars(
                        select(WatchFolder.id).where(WatchFolder.user_id == user_id)
                    )
                ).all()
            )
            audit_rows = list(
                (await session.scalars(select(AuditLog).where(AuditLog.user_id == user_id))).all()
            )

        errors: list[str] = []
        for watch_id in watch_ids:
            try:
                await self.watch_folders.remove(user_id, watch_id)
            except Exception as exc:
                errors.append(f"watch_folder:{watch_id}:{type(exc).__name__}")
        for document in documents:
            try:
                await self.graph.remove_document(user_id, document.id)
                await self.documents.delete(user_id, document.id)
            except Exception as exc:
                errors.append(f"document:{document.id}:{type(exc).__name__}")
        try:
            await self.documents.clear_memories(user_id)
            await asyncio.to_thread(self.documents.vectors.delete_user_data, user_id=user_id)
        except Exception as exc:
            errors.append(f"vectors:{type(exc).__name__}")

        deleted_files = self._remove_account_directories(user_id)
        async with self.db.session_scope() as session:
            current = await session.get(User, user_id)
            if current is None:
                raise NotFoundError("Account not found.")
            linked_audit = list(
                (await session.scalars(select(AuditLog).where(AuditLog.user_id == user_id))).all()
            )
            if preserve_anonymous_audit and linked_audit:
                keep = linked_audit[0]
                keep.user_id = None
                keep.event_type = "account_deleted"
                keep.details_json = '{"anonymized":true}'
                keep.ip_address = None
                for row in linked_audit[1:]:
                    await session.delete(row)
            else:
                for row in linked_audit:
                    await session.delete(row)
            # Remove failed-login entries that held the account name but no user foreign key.
            failed = list(
                (
                    await session.scalars(
                        select(AuditLog).where(AuditLog.event_type == "login_failed")
                    )
                ).all()
            )
            for row in failed:
                try:
                    if json.loads(row.details_json or "{}").get("username") == username:
                        await session.delete(row)
                except (TypeError, ValueError):
                    continue
            await session.delete(current)
            await session.flush()

        remaining = await self._remaining_rows(user_id)
        vector_remaining: int | None
        try:
            vector_remaining = await asyncio.to_thread(
                self.documents.vectors.count_user_data, user_id=user_id
            )
        except Exception as exc:
            vector_remaining = None
            errors.append(f"vector_verify:{type(exc).__name__}")
        file_remaining = self._account_file_count(user_id)
        report = {
            "account_deleted": remaining.get("users", 0) == 0,
            "database_rows_remaining": remaining,
            "document_and_research_files_remaining": file_remaining,
            "vector_records_remaining": vector_remaining,
            "anonymous_audit_record_retained": preserve_anonymous_audit and bool(audit_rows),
            "cleanup_errors": errors,
        }
        report["verified"] = (
            report["account_deleted"]
            and not any(remaining.values())
            and file_remaining == 0
            and vector_remaining == 0
            and not errors
        )
        report["directories_removed"] = deleted_files
        return report

    def _remove_account_directories(self, user_id: int) -> list[str]:
        removed = []
        root = self.settings.resolve_path(self.settings.document_directory).resolve()
        candidate = root / str(user_id)
        if (
            candidate.is_dir()
            and not candidate.is_symlink()
            and candidate.resolve().is_relative_to(root)
        ):
            shutil.rmtree(candidate)
            removed.append("documents")
        research_root = (
            self.settings.resolve_path(self.settings.export_directory).resolve() / "research"
        )
        reports = research_root / str(user_id)
        if (
            reports.is_dir()
            and not reports.is_symlink()
            and reports.resolve().is_relative_to(research_root.resolve())
        ):
            shutil.rmtree(reports)
            removed.append("research")
        return removed

    def _account_file_count(self, user_id: int) -> int:
        roots = [
            self.settings.resolve_path(self.settings.document_directory).resolve() / str(user_id),
            self.settings.resolve_path(self.settings.export_directory).resolve()
            / "research"
            / str(user_id),
        ]
        return sum(
            sum(1 for path in root.rglob("*") if path.is_file()) for root in roots if root.exists()
        )

    async def _remaining_rows(self, user_id: int) -> dict[str, int]:
        async with self.db.session_scope() as session:
            counts = {
                "users": int(
                    await session.scalar(
                        select(func.count()).select_from(User).where(User.id == user_id)
                    )
                    or 0
                )
            }
            for model in _DIRECT_USER_MODELS:
                counts[model.__tablename__] = int(
                    await session.scalar(
                        select(func.count()).select_from(model).where(model.user_id == user_id)
                    )
                    or 0
                )
            counts["conversations"] = int(
                await session.scalar(
                    select(func.count())
                    .select_from(Conversation)
                    .join(ChatSession)
                    .where(ChatSession.user_id == user_id)
                )
                or 0
            )
            counts["messages"] = int(
                await session.scalar(
                    select(func.count())
                    .select_from(Message)
                    .join(Conversation)
                    .join(ChatSession)
                    .where(ChatSession.user_id == user_id)
                )
                or 0
            )
            counts["answer_traces"] = int(
                await session.scalar(
                    select(func.count())
                    .select_from(AnswerTrace)
                    .join(Message)
                    .join(Conversation)
                    .join(ChatSession)
                    .where(ChatSession.user_id == user_id)
                )
                or 0
            )
            counts["watched_files"] = int(
                await session.scalar(
                    select(func.count())
                    .select_from(WatchedFile)
                    .join(WatchFolder)
                    .where(WatchFolder.user_id == user_id)
                )
                or 0
            )
            return counts
