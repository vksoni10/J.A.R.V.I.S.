"""Step 29 manifest, export and deletion checks use only local temporary data."""

import hashlib
import json
import sys
import zipfile
from io import BytesIO
from pathlib import Path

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
        assert archive.read(document_path) == b"Private local document"
        manifest = json.loads(archive.read("manifest.json"))
        for relative, item in manifest["files"].items():
            assert hashlib.sha256(archive.read(relative)).hexdigest() == item["sha256"]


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
    (reviewed,) = await service.list_installed()
    assert reviewed["review_required"] is False and reviewed["enabled"] is True
    tools = await service.tools("local_demo")
    assert tools[0]["name"] == "local_demo__read_demo"
    result = await service.call("local_demo", "local_demo__read_demo", {})
    assert result["result"] == "local plugin result"
    manifest["description"] = "Changed after review"
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (changed,) = await service.list_installed()
    assert changed["review_required"] is True and changed["enabled"] is False
