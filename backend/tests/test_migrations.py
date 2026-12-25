"""Tests that the migrations build the schema the code expects, and can be reversed."""

import sqlite3
from typing import Any

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine

from app.config import Settings
from app.database.database import sync_database_url
from app.database.migrations import downgrade, head_revision, upgrade
from app.database.models import Base

EXPECTED_TABLES = {
    "users",
    "sessions",
    "conversations",
    "messages",
    "settings",
    "audit_log",
    "auth_sessions",
    "feedback",
    "answer_traces",
    "personas",
    "decisions",
    "watch_folders",
    "watched_files",
    "graph_entities",
    "graph_evidence",
    "graph_relations",
    "action_approvals",
    "documents",
    "messages_fts",
    "alembic_version",
}


def table_names(settings: Settings) -> set[str]:
    path = settings.database_file
    assert path is not None
    connection = sqlite3.connect(path)
    try:
        rows = connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        return {name for (name,) in rows}
    finally:
        connection.close()


def test_head_revision_is_the_latest_migration() -> None:
    assert head_revision() == "0010"


def test_upgrade_creates_every_table(settings: Settings) -> None:
    upgrade(sync_database_url(settings))
    assert table_names(settings) >= EXPECTED_TABLES


def test_upgrade_can_be_repeated(settings: Settings) -> None:
    url = sync_database_url(settings)
    upgrade(url)
    upgrade(url)  # already at head: must do nothing and not fail
    assert table_names(settings) >= EXPECTED_TABLES


def test_downgrade_removes_everything(settings: Settings) -> None:
    url = sync_database_url(settings)
    upgrade(url)
    downgrade(url, "base")
    assert table_names(settings) <= {"alembic_version"}


def _include(obj: Any, name: str | None, type_: str, reflected: bool, compare_to: Any) -> bool:
    # Ignore tables Alembic cannot model: the search index (and its shadow tables) and its own
    # bookkeeping table.
    if type_ == "table" and name is not None:
        return not (name.startswith("messages_fts") or name == "alembic_version")
    return True


def test_models_and_migrations_agree(migrated_settings: Settings) -> None:
    """If someone edits models.py without writing a migration, this test fails."""
    engine = create_engine(sync_database_url(migrated_settings))
    try:
        with engine.connect() as connection:
            context = MigrationContext.configure(
                connection, opts={"compare_type": False, "include_object": _include}
            )
            differences = compare_metadata(context, Base.metadata)
    finally:
        engine.dispose()
    assert differences == []
