"""Tests for the database connection layer, custom types and readiness endpoint."""

from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.config import Settings
from app.database.database import Database, async_database_url, sync_database_url
from app.database.migrations import head_revision
from app.database.schemas import UserRead
from app.database.types import UTCDateTime
from app.main import create_app


def test_utc_datetime_refuses_naive_values() -> None:
    with pytest.raises(ValueError):
        UTCDateTime().process_bind_param(datetime(2026, 1, 1, 12, 0), None)  # type: ignore[arg-type]


def test_utc_datetime_stores_utc_and_returns_aware_values() -> None:
    kind = UTCDateTime()
    plus_two = timezone(timedelta(hours=2))
    stored = kind.process_bind_param(datetime(2026, 1, 1, 12, 0, tzinfo=plus_two), None)  # type: ignore[arg-type]
    assert stored == datetime(2026, 1, 1, 10, 0)  # converted to UTC, tzinfo dropped for SQLite
    restored = kind.process_result_value(stored, None)  # type: ignore[arg-type]
    assert restored == datetime(2026, 1, 1, 10, 0, tzinfo=UTC)
    assert kind.process_bind_param(None, None) is None  # type: ignore[arg-type]
    assert kind.process_result_value(None, None) is None  # type: ignore[arg-type]


def test_database_urls_use_the_right_drivers(settings: Settings) -> None:
    assert async_database_url(settings).startswith("sqlite+aiosqlite:///")
    assert sync_database_url(settings).startswith("sqlite:///")
    assert sync_database_url(settings).endswith("test.db")


async def test_connections_are_configured_safely(db: Database) -> None:
    async with db.engine.connect() as connection:
        foreign_keys = (await connection.execute(text("PRAGMA foreign_keys"))).scalar()
        journal_mode = (await connection.execute(text("PRAGMA journal_mode"))).scalar()
    assert foreign_keys == 1
    assert str(journal_mode).lower() == "wal"


async def test_foreign_keys_are_enforced(db: Database) -> None:
    async with db.session() as session:
        with pytest.raises(IntegrityError):
            await session.execute(
                text(
                    "INSERT INTO conversations (session_id, title, created_at, updated_at) "
                    "VALUES (999, 'orphan', '2026-01-01', '2026-01-01')"
                )
            )


async def test_invalid_message_roles_are_rejected_by_the_database(db: Database) -> None:
    async with db.session() as session:
        await session.execute(
            text(
                "INSERT INTO users (username, password_hash, role, is_active, created_at) "
                "VALUES ('u', 'h', 'user', 1, '2026-01-01')"
            )
        )
        await session.execute(
            text(
                "INSERT INTO sessions (user_id, session_name, created_at, last_active_at) "
                "VALUES (1, 's', '2026-01-01', '2026-01-01')"
            )
        )
        await session.execute(
            text(
                "INSERT INTO conversations (session_id, title, created_at, updated_at) "
                "VALUES (1, 'c', '2026-01-01', '2026-01-01')"
            )
        )
        with pytest.raises(IntegrityError):
            await session.execute(
                text(
                    "INSERT INTO messages (conversation_id, role, content, created_at) "
                    "VALUES (1, 'robot', 'hi', '2026-01-01')"
                )
            )


async def test_ping_and_schema_version(db: Database) -> None:
    assert await db.ping() is True
    assert await db.schema_version() == head_revision()


async def test_ping_fails_cleanly_when_the_database_cannot_be_opened(tmp_path: Path) -> None:
    broken = Database(f"sqlite+aiosqlite:///{(tmp_path / 'missing' / 'x.db').as_posix()}")
    try:
        assert await broken.ping() is False
        assert await broken.schema_version() is None
    finally:
        await broken.dispose()


async def test_session_scope_commits_on_success_and_rolls_back_on_error(db: Database) -> None:
    async def count_users() -> int:
        async with db.session() as session:
            return int((await session.execute(text("SELECT COUNT(*) FROM users"))).scalar_one())

    insert = text(
        "INSERT INTO users (username, password_hash, role, is_active, created_at) "
        "VALUES (:name, 'h', 'user', 1, '2026-01-01')"
    )
    async with db.session_scope() as session:
        await session.execute(insert, {"name": "kept"})
    assert await count_users() == 1

    with pytest.raises(RuntimeError):
        async with db.session_scope() as session:
            await session.execute(insert, {"name": "discarded"})
            raise RuntimeError("something went wrong")
    assert await count_users() == 1


def test_user_schema_never_exposes_the_password_hash() -> None:
    assert "password_hash" not in UserRead.model_fields


def test_ready_endpoint_reports_a_migrated_database(migrated_client: TestClient) -> None:
    response = migrated_client.get("/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body == {"status": "ready", "database": "ok", "schema_version": head_revision()}


def test_ready_endpoint_fails_when_migrations_have_not_run(client: TestClient) -> None:
    response = client.get("/health/ready")
    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "service_unavailable"
    assert "migrate" in error["message"]


def test_ready_endpoint_fails_when_the_database_is_unreachable(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        app_env="test",
        log_to_file=False,
        database_url=f"sqlite:///{(tmp_path / 'missing' / 'x.db').as_posix()}",
    )
    response = TestClient(create_app(settings)).get(
        "/health/ready"
    )  # no startup: folder stays missing
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"
