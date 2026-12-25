"""Step 29 manifest, export and deletion checks use only local temporary data."""

import hashlib
import json
import sys
import zipfile
from io import BytesIO
from pathlib import Path

import pytest
from sqlalchemy import select, text

from app.config import Settings
from app.database.database import Database
from app.database.models import (
    AnswerTrace,
    AuditLog,
    ChatSession,
    Conversation,
    Document,
    Memory,
    Message,
    Task,
    User,
)
from app.exceptions import ConflictError, InvalidInputError, PermissionDeniedError
from app.rag.document_parser import DocumentParser
from app.services.data_portability_service import DataPortabilityService
from app.services.plugin_service import PluginService


class _Vectors:
    def delete_user_data(self, *, user_id: int) -> None:
        return None

    def count_user_data(self, *, user_id: int) -> int:
        return 0


class _Documents:
    vectors = _Vectors()

    async def clear_memories(self, user_id: int) -> None:
        return None


class _Graph:
    async def remove_document(self, user_id: int, document_id: int) -> None:
        return None


class _Watches:
    async def remove(self, user_id: int, watch_id: int) -> None:
        return None


async def test_full_export_contains_account_records_files_and_checksums(
    db: Database, session, migrated_settings: Settings, make_user, tmp_path: Path
) -> None:
    user = await make_user("exporter")
    await session.commit()
    source = tmp_path / "private-source.txt"
    source.write_text("Private local document", encoding="utf-8")
    async with db.session_scope() as session:
        session.add(
            Document(
                user_id=user.id,
                filename="private-source.txt",
                content_type="text/plain",
                content_hash=hashlib.sha256(source.read_bytes()).hexdigest(),
                file_path=str(source),
            )
        )
        session.add(Task(user_id=user.id, title="Export task"))
        session.add(Memory(user_id=user.id, content="Private memory"))

    settings = migrated_settings.model_copy(update={"document_directory": str(tmp_path)})
    service = DataPortabilityService(db, settings, _Documents(), _Graph(), _Watches())  # type: ignore[arg-type]
    payload = await service.export_bundle(user.id)
    with zipfile.ZipFile(BytesIO(payload)) as archive:
        names = set(archive.namelist())
        assert "data/tasks.json" in names and "data/memories.json" in names
        assert "data/auth_sessions.json" not in names
        assert b"password_hash" not in archive.read("data/users.json")
        docs = json.loads(archive.read("data/documents.json"))
        document_path = docs[0]["file_path"]
        restored_root = tmp_path / "restored"
        restored_root.mkdir()
        restored_file = restored_root / Path(document_path).name
        restored_file.write_bytes(archive.read(document_path))
        assert restored_file.read_bytes() == source.read_bytes()
        sections, _pages = DocumentParser().parse(restored_file.read_bytes(), ".txt")
        assert sections[0].text == "Private local document"
        manifest = json.loads(archive.read("manifest.json"))
        for relative, item in manifest["files"].items():
            assert hashlib.sha256(archive.read(relative)).hexdigest() == item["sha256"]


async def test_restore_bundle_rebuilds_documents_and_memories_into_empty_account(
    db: Database, session, migrated_settings: Settings, make_user, tmp_path: Path
) -> None:
    source_user = await make_user("restore-source")
    target_user = await make_user("restore-target")
    await session.commit()
    settings = migrated_settings.model_copy(update={"document_directory": str(tmp_path / "docs")})
    source = Path(settings.document_directory) / str(source_user.id) / "restore-source.txt"
    source.parent.mkdir(parents=True)
    source.write_text("Restored source content", encoding="utf-8")
    async with db.session_scope() as session:
        session.add(
            Document(
                user_id=source_user.id,
                filename=source.name,
                content_type="text/plain",
                content_hash=hashlib.sha256(source.read_bytes()).hexdigest(),
                file_path=str(source),
            )
        )
        session.add(Task(user_id=source_user.id, title="Restored task"))
        session.add(Memory(user_id=source_user.id, content="Restored memory"))

    class _RestoringDocuments(_Documents):
        async def ingest(
            self, user_id: int, filename: str, content: bytes, **_kwargs: object
        ) -> Document:
            path = Path(settings.document_directory) / str(user_id) / filename
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            row = Document(
                user_id=user_id,
                filename=filename,
                content_type="text/plain",
                content_hash=hashlib.sha256(content).hexdigest(),
                file_path=str(path),
            )
            async with db.session_scope() as session:
                session.add(row)
                await session.flush()
                return row

        async def index_memory(self, *_args: object) -> None:
            return None

        async def delete(self, user_id: int, document_id: int) -> None:
            async with db.session_scope() as session:
                row = await session.get(Document, document_id)
                if row is not None and row.user_id == user_id:
                    await session.delete(row)

    service = DataPortabilityService(db, settings, _RestoringDocuments(), _Graph(), _Watches())  # type: ignore[arg-type]
    bundle = await service.export_bundle(source_user.id)
    result = await service.restore_bundle(target_user.id, bundle)
    assert result["restored"] is True
    assert result["documents"] == 1 and result["memories"] == 1
    async with db.session_scope() as session:
        assert (
            await session.scalar(select(Task.title).where(Task.user_id == target_user.id))
            == "Restored task"
        )
        assert (
            await session.scalar(select(Memory.content).where(Memory.user_id == target_user.id))
            == "Restored memory"
        )
        restored = await session.scalar(select(Document).where(Document.user_id == target_user.id))
        assert (
            restored is not None
            and Path(restored.file_path).read_text(encoding="utf-8") == "Restored source content"
        )


async def test_restore_rejects_tampering_and_nonempty_target(
    db: Database, session, migrated_settings: Settings, make_user
) -> None:
    source_user = await make_user("tamper-source")
    target_user = await make_user("tamper-target")
    await session.commit()
    service = DataPortabilityService(db, migrated_settings, _Documents(), _Graph(), _Watches())  # type: ignore[arg-type]
    bundle = await service.export_bundle(source_user.id)
    with zipfile.ZipFile(BytesIO(bundle)) as source:
        members = {name: source.read(name) for name in source.namelist()}
    members["data/tasks.json"] = b"[] "
    tampered = BytesIO()
    with zipfile.ZipFile(tampered, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in members.items():
            archive.writestr(name, content)
    with pytest.raises(InvalidInputError, match="checksum"):
        await service.restore_bundle(target_user.id, tampered.getvalue())

    async with db.session_scope() as session:
        session.add(Task(user_id=target_user.id, title="Already here"))
    with pytest.raises(ConflictError, match="empty account"):
        await service.restore_bundle(target_user.id, bundle)


async def test_delete_removes_account_rows_and_returns_verification_report(
    db: Database, session, make_user, migrated_settings: Settings
) -> None:
    user = await make_user("deleteme")
    await session.commit()
    async with db.session_scope() as session:
        chat = ChatSession(user_id=user.id, session_name="test")
        session.add(chat)
        await session.flush()
        conversation = Conversation(session_id=chat.id, title="private chat")
        session.add(conversation)
        await session.flush()
        message = Message(
            conversation_id=conversation.id, role="user", content="unique searchable phrase"
        )
        session.add(message)
        await session.flush()
        session.add(AnswerTrace(message_id=message.id))
        session.add(Task(user_id=user.id, title="Remove me"))
        session.add(Memory(user_id=user.id, content="Remove memory"))
        session.add(AuditLog(user_id=user.id, event_type="test_event", details_json="{}"))
    service = DataPortabilityService(
        db,
        migrated_settings,
        _Documents(),
        _Graph(),
        _Watches(),  # type: ignore[arg-type]
    )
    report = await service.delete_account(user.id, preserve_anonymous_audit=True)
    assert report["verified"] is True
    assert report["database_rows_remaining"]
    assert all(value == 0 for value in report["database_rows_remaining"].values())
    async with db.session_scope() as session:
        assert await session.scalar(select(User.id).where(User.id == user.id)) is None
        assert await session.scalar(text("SELECT count(*) FROM messages_fts")) == 0
        audit = (await session.scalars(select(AuditLog))).all()
        assert len(audit) == 1 and audit[0].event_type == "account_deleted"
        assert audit[0].user_id is None and audit[0].details_json == '{"anonymized":true}'


async def test_plugin_requires_review_and_manifest_is_checksum_pinned(
    db: Database, migrated_settings: Settings, tmp_path: Path
) -> None:
    folder = tmp_path / "plugins" / "local_demo"
    folder.mkdir(parents=True)
    entry = folder / "main.py"
    entry.write_text(
        "from mcp.server.fastmcp import FastMCP\n"
        "server = FastMCP('local-demo')\n"
        "@server.tool()\n"
        "def read_demo() -> str:\n"
        "    return 'local plugin result'\n"
        "server.run(transport='stdio')\n",
        encoding="utf-8",
    )
    manifest = {
        "name": "local_demo",
        "version": "1.0.0",
        "description": "Temporary test plugin",
        "tools": [
            {"name": "read_demo", "description": "Read demo data", "permission": "read_documents"}
        ],
        "requested_permissions": ["read_documents"],
        "command": [sys.executable, "main.py"],
        "entry": "main.py",
        "checksum": hashlib.sha256(entry.read_bytes()).hexdigest(),
    }
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    settings = migrated_settings.model_copy(
        update={"plugin_directory": str(tmp_path / "plugins"), "enable_plugins": True}
    )
    service = PluginService(db, settings)
    (installed,) = await service.list_installed()
    assert installed["review_required"] is True and installed["enabled"] is False
    await service.review("local_demo", True, ["read_documents"])
    with pytest.raises(InvalidInputError, match="requested by this plugin"):
        await service.review("local_demo", True, ["manage_plugins"])
    (reviewed,) = await service.list_installed()
    assert reviewed["review_required"] is False and reviewed["enabled"] is True
    tools = await service.tools("local_demo")
    assert tools[0]["name"] == "local_demo__read_demo"
    await service.review("local_demo", True, [])
    with pytest.raises(PermissionDeniedError, match="permission was not granted"):
        await service.call("local_demo", "local_demo__read_demo", {})
    await service.review("local_demo", True, ["read_documents"])
    result = await service.call("local_demo", "local_demo__read_demo", {})
    assert result["result"] == "local plugin result"
    manifest["description"] = "Changed after review"
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (changed,) = await service.list_installed()
    assert changed["review_required"] is True and changed["enabled"] is False
