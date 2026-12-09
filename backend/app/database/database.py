"""Database engine, sessions and connection settings."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from sqlalchemy import event, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

from app.config import Settings

logger = logging.getLogger(__name__)


def async_database_url(settings: Settings) -> str:
    """The URL the application uses (asynchronous driver)."""
    path = settings.database_file
    if path is None:
        return "sqlite+aiosqlite:///:memory:"
    return f"sqlite+aiosqlite:///{path.as_posix()}"


def sync_database_url(settings: Settings) -> str:
    """The URL migrations use (plain synchronous driver)."""
    path = settings.database_file
    if path is None:
        return "sqlite:///:memory:"
    return f"sqlite:///{path.as_posix()}"


def _configure_sqlite(dbapi_connection: Any, _record: Any) -> None:
    """Runs on every new connection."""
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")  # SQLite ignores foreign keys unless asked
        cursor.execute("PRAGMA journal_mode=WAL")  # readers do not block the writer
        cursor.execute("PRAGMA synchronous=NORMAL")  # safe with WAL, much faster
        cursor.execute("PRAGMA busy_timeout=5000")  # wait up to 5 s instead of failing at once
    finally:
        cursor.close()


class Database:
    """Owns the engine and hands out sessions."""

    def __init__(self, url: str, *, echo: bool = False) -> None:
        kwargs: dict[str, Any] = {}
        if ":memory:" in url:
            kwargs["poolclass"] = StaticPool  # one shared connection, or the data vanishes
        self.engine: AsyncEngine = create_async_engine(url, echo=echo, **kwargs)
        event.listen(self.engine.sync_engine, "connect", _configure_sqlite)
        self._sessionmaker = async_sessionmaker(self.engine, expire_on_commit=False)

    @classmethod
    def from_settings(cls, settings: Settings) -> Database:
        return cls(async_database_url(settings))

    def session(self) -> AsyncSession:
        """A new session. Use as `async with db.session() as session:` and call
        `await session.commit()` when a unit of work is complete."""
        return self._sessionmaker()

    @asynccontextmanager
    async def session_scope(self) -> AsyncIterator[AsyncSession]:
        """Commit on success, roll back on any error. For scripts and background jobs."""
        async with self._sessionmaker() as session:
            try:
                yield session
                await session.commit()
            except BaseException:
                await session.rollback()
                raise

    async def ping(self) -> bool:
        try:
            async with self.engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
        except Exception:
            logger.warning("Database ping failed", exc_info=True)
            return False
        return True

    async def schema_version(self) -> str | None:
        """The applied migration revision, or None if migrations have never run."""
        try:
            async with self.engine.connect() as connection:
                result = await connection.execute(text("SELECT version_num FROM alembic_version"))
                row = result.first()
        except SQLAlchemyError:
            return None
        return str(row[0]) if row else None

    async def dispose(self) -> None:
        await self.engine.dispose()
