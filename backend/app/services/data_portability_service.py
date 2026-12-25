"""Full user export and checked deletion across SQLite, Chroma and local files."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import io
import json
import re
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
from app.exceptions import ConflictError, InvalidInputError, NotFoundError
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

# Restore accepts only data emitted by the current full export format. These limits
# bound both memory use and decompression work before any account data is written.
MAX_RESTORE_BYTES = 100 * 1024 * 1024
MAX_RESTORE_EXPANDED_BYTES = 250 * 1024 * 1024
MAX_RESTORE_ENTRIES = 2_000
_RESTORE_MODELS: dict[str, Any] = {
    model.__tablename__: model
    for model in (
        Persona,
        ChatSession,
        Conversation,
        Message,
        Setting,
        Feedback,
        AnswerTrace,
        Document,
        Memory,
        Task,
        Suggestion,
        Decision,
        GraphEntity,
        GraphEvidence,
        GraphRelation,
    )
}
_RESTORE_ORDER = (
    "personas",
    "sessions",
    "settings",
    "tasks",
    "suggestions",
    "decisions",
    "conversations",
    "messages",
    "answer_traces",
    "feedback",
    "graph_entities",
    "documents",
    "graph_evidence",
    "graph_relations",
    "memories",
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

    async def restore_bundle(self, user_id: int, payload: bytes) -> dict[str, Any]:
        """Restore a verified export into an empty account, rebuilding local vectors."""
        if not payload or len(payload) > MAX_RESTORE_BYTES:
            raise InvalidInputError("The restore bundle is empty or exceeds the 100 MB limit.")
        rows, files, source_user_id = self._read_restore_bundle(payload)
        async with self.db.session_scope() as session:
            if await session.get(User, user_id) is None:
                raise NotFoundError("Account not found.")
            if await self._account_has_data(session, user_id):
                raise ConflictError("Restore is only available for an empty account.")

        id_maps: dict[str, dict[int, int]] = {}
        added_research: list[Path] = []
        restored_documents: list[int] = []
        try:
            # DocumentService owns validation, parsing, persistence and vector indexing.
            for item in rows.get("documents", []):
                old_id = item["id"]
                member = item["file_path"]
                document = await self.documents.ingest(
                    user_id,
                    item["filename"],
                    files[member],
                    source_metadata=json.loads(item["metadata_json"])
                    if item.get("metadata_json")
                    else None,
                )
                id_maps.setdefault("documents", {})[old_id] = document.id
                restored_documents.append(document.id)

            for table in _RESTORE_ORDER:
                if table in {"documents", "memories"}:
                    continue
                model = _RESTORE_MODELS[table]
                for item in rows.get(table, []):
                    values = dict(item)
                    old_id = values.pop("id")
                    values.pop("user_id", None)
                    values = self._remap_restore_foreign_keys(table, values, id_maps)
                    if "user_id" in model.__table__.columns:
                        values["user_id"] = user_id
                    for column in model.__table__.columns:
                        if (
                            column.name in values
                            and isinstance(column.type, type(Document.created_at.type))
                            and isinstance(values[column.name], str)
                        ):
                            values[column.name] = datetime.fromisoformat(values[column.name])
                    async with self.db.session_scope() as session:
                        record = model(**values)
                        session.add(record)
                        await session.flush()
                        id_maps.setdefault(table, {})[old_id] = record.id

            for item in rows.get("memories", []):
                old_id = item["id"]
                async with self.db.session_scope() as session:
                    memory = Memory(
                        user_id=user_id,
                        content=item["content"],
                        enabled=item["enabled"],
                        created_at=datetime.fromisoformat(item["created_at"]),
                        updated_at=datetime.fromisoformat(item["updated_at"]),
                    )
                    session.add(memory)
                    await session.flush()
                    new_id = memory.id
                id_maps.setdefault("memories", {})[old_id] = new_id
                if memory.enabled:
                    await self.documents.index_memory(user_id, new_id, memory.content)

            # Research report names are generated by JARVIS. Keep only flat Markdown names.
            research_root = (
                self.settings.resolve_path(self.settings.export_directory).resolve()
                / "research"
                / str(user_id)
            )
            research_root.mkdir(parents=True, exist_ok=True)
            for name, content in files.items():
                if name.startswith("research/"):
                    target = research_root / Path(name).name
                    if target.exists():
                        raise ConflictError("A saved research report already exists at the target.")
                    target.write_bytes(content)
                    added_research.append(target)
        except Exception:
            await self._rollback_restore(user_id, restored_documents, added_research)
            raise

        return {
            "restored": True,
            "documents": len(restored_documents),
            "memories": len(rows.get("memories", [])),
            "records": sum(len(rows.get(table, [])) for table in _RESTORE_ORDER),
            "source_user_id": source_user_id,
            "watched_folders": "not restored; local paths require explicit re-approval",
            "action_approvals": "not restored; old approvals are not reusable",
        }

    @staticmethod
    def _read_restore_bundle(
        payload: bytes,
    ) -> tuple[dict[str, list[dict[str, Any]]], dict[str, bytes], int]:
        try:
            with zipfile.ZipFile(io.BytesIO(payload)) as archive:
                members = archive.infolist()
                if len(members) > MAX_RESTORE_ENTRIES or len({x.filename for x in members}) != len(
                    members
                ):
                    raise InvalidInputError("The restore bundle has too many or duplicate entries.")
                if sum(item.file_size for item in members) > MAX_RESTORE_EXPANDED_BYTES:
                    raise InvalidInputError("The restore bundle expands beyond the 250 MB limit.")
                for item in members:
                    path = Path(item.filename)
                    if (
                        path.is_absolute()
                        or ".." in path.parts
                        or "\\" in item.filename
                        or item.is_dir()
                    ):
                        raise InvalidInputError("The restore bundle contains an unsafe file path.")
                names = {item.filename for item in members}
                if "manifest.json" not in names or "reindex-instructions.json" not in names:
                    raise InvalidInputError("This is not a supported JARVIS data bundle.")
                manifest = json.loads(archive.read("manifest.json"))
                if manifest.get("format") != "jarvis-data-bundle-v1" or not isinstance(
                    manifest.get("files"), dict
                ):
                    raise InvalidInputError("The restore bundle format is not supported.")
                expected = set(manifest["files"])
                if expected != names - {"manifest.json"}:
                    raise InvalidInputError(
                        "The restore bundle manifest does not match its contents."
                    )
                files: dict[str, bytes] = {}
                for name, file_metadata in manifest["files"].items():
                    if not re.fullmatch(r"[0-9a-f]{64}", str(file_metadata.get("sha256", ""))):
                        raise InvalidInputError("The restore bundle has an invalid checksum entry.")
                    content = archive.read(name)
                    if hashlib.sha256(content).hexdigest() != file_metadata["sha256"]:
                        raise InvalidInputError("The restore bundle checksum verification failed.")
                    files[name] = content
        except (
            zipfile.BadZipFile,
            KeyError,
            json.JSONDecodeError,
            AttributeError,
            TypeError,
        ) as exc:
            raise InvalidInputError(
                "The restore file is not a valid JARVIS export bundle."
            ) from exc

        rows: dict[str, list[dict[str, Any]]] = {}
        for name, content in files.items():
            if not name.startswith("data/") or not name.endswith(".json"):
                continue
            table = name[5:-5]
            if table not in {
                "users",
                "audit_log",
                "watch_folders",
                "watched_files",
                "action_approvals",
                *_RESTORE_MODELS,
            }:
                raise InvalidInputError("The restore bundle contains an unknown data table.")
            parsed = json.loads(content)
            if not isinstance(parsed, list) or any(not isinstance(row, dict) for row in parsed):
                raise InvalidInputError("A restore data table is malformed.")
            if table in _RESTORE_MODELS:
                allowed = {column.key for column in _RESTORE_MODELS[table].__mapper__.column_attrs}
                for row in parsed:
                    if not set(row).issubset(allowed) or type(row.get("id")) is not int:
                        raise InvalidInputError("A restore record has an invalid shape.")
                    if "user_id" in row and row["user_id"] != manifest.get("user_id"):
                        raise InvalidInputError(
                            "The restore bundle contains records from another account."
                        )
                if len({row["id"] for row in parsed}) != len(parsed):
                    raise InvalidInputError(
                        "A restore table contains duplicate record identifiers."
                    )
                rows[table] = parsed
            elif table == "users":
                safe_user_fields = {
                    "id",
                    "username",
                    "role",
                    "is_active",
                    "memory_enabled",
                    "created_at",
                    "last_login_at",
                }
                if len(parsed) != 1 or not set(parsed[0]).issubset(safe_user_fields):
                    raise InvalidInputError("The restore bundle account record is invalid.")
                rows[table] = parsed
        if not isinstance(manifest.get("user_id"), int) or len(rows.get("users", [])) != 1:
            raise InvalidInputError("The restore bundle has no valid account identity.")
        if rows["users"][0].get("id") != manifest["user_id"]:
            raise InvalidInputError(
                "The restore bundle account identity does not match its manifest."
            )
        for document_row in rows.get("documents", []):
            member = document_row.get("file_path")
            expected_member = (
                f"documents/{document_row['id']}-{Path(document_row['filename']).name}"
            )
            if member != expected_member or member not in files:
                raise InvalidInputError("A document source is missing or has an unsafe path.")
        if any(
            not re.fullmatch(r"research/[^/\\]+\.md", name)
            for name in files
            if name.startswith("research/")
        ):
            raise InvalidInputError("A saved research path is unsafe.")
        return rows, files, manifest["user_id"]

    @staticmethod
    def _remap_restore_foreign_keys(
        table: str, values: dict[str, Any], maps: dict[str, dict[int, int]]
    ) -> dict[str, Any]:
        refs = {
            "conversations": {"session_id": "sessions"},
            "messages": {"conversation_id": "conversations", "persona_id": "personas"},
            "answer_traces": {"message_id": "messages", "persona_id": "personas"},
            "feedback": {"message_id": "messages", "persona_id": "personas"},
            "graph_evidence": {"entity_id": "graph_entities", "document_id": "documents"},
            "graph_relations": {
                "source_id": "graph_entities",
                "target_id": "graph_entities",
                "document_id": "documents",
            },
        }
        for field, target in refs.get(table, {}).items():
            old_id = values.get(field)
            if old_id is not None:
                try:
                    values[field] = maps[target][old_id]
                except KeyError as exc:
                    raise InvalidInputError(
                        "A restore record refers to a missing parent record."
                    ) from exc
        return values

    async def _account_has_data(self, session: Any, user_id: int) -> bool:
        if (
            await session.scalar(
                select(ActionApproval.id).where(ActionApproval.user_id == user_id).limit(1)
            )
            is not None
        ):
            return True
        for model in _RESTORE_MODELS.values():
            if (
                "user_id" in model.__table__.columns
                and await session.scalar(select(model.id).where(model.user_id == user_id).limit(1))
                is not None
            ):
                return True
        chat_ids = select(ChatSession.id).where(ChatSession.user_id == user_id)
        conversation_ids = select(Conversation.id).where(Conversation.session_id.in_(chat_ids))
        if (
            await session.scalar(
                select(Conversation.id).where(Conversation.session_id.in_(chat_ids)).limit(1)
            )
            is not None
        ):
            return True
        if (
            await session.scalar(
                select(Message.id).where(Message.conversation_id.in_(conversation_ids)).limit(1)
            )
            is not None
        ):
            return True
        return (
            await session.scalar(
                select(AnswerTrace.id)
                .join(Message)
                .join(Conversation)
                .join(ChatSession)
                .where(ChatSession.user_id == user_id)
                .limit(1)
            )
            is not None
        )

    async def _rollback_restore(
        self, user_id: int, document_ids: list[int], research_files: list[Path]
    ) -> None:
        for document_id in reversed(document_ids):
            with contextlib.suppress(Exception):
                await self.documents.delete(user_id, document_id)
        with contextlib.suppress(Exception):
            await self.documents.clear_memories(user_id)
        async with self.db.session_scope() as session:
            for model in _RESTORE_MODELS.values():
                if "user_id" in model.__table__.columns:
                    records = list(
                        (await session.scalars(select(model).where(model.user_id == user_id))).all()
                    )
                    for record in records:
                        await session.delete(record)
        for path in research_files:
            path.unlink(missing_ok=True)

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
