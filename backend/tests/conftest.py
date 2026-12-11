"""Shared test fixtures."""

from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from pathlib import Path

import pytest
import pytest_asyncio
from argon2 import PasswordHasher
from fake_ollama import FakeOllama
from fastapi.testclient import TestClient
from jarvis_env import ChatEnv
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.database.database import Database, sync_database_url
from app.database.migrations import upgrade
from app.database.models import User
from app.database.repositories import UserRepository
from app.llm.model_manager import ModelManager
from app.llm.ollama_client import OllamaClient
from app.main import create_app
from app.security import authentication
from app.services.chat_service import ChatService


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Settings that ignore backend/.env and use a throwaway database file.

    The database exists but has no tables yet (see `migrated_settings`).
    """
    return Settings(
        _env_file=None,
        app_env="test",
        log_to_file=False,
        database_url=f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
    )


@pytest.fixture
def migrated_settings(settings: Settings) -> Settings:
    """Same as `settings`, with every migration applied (real tables, real search index)."""
    upgrade(sync_database_url(settings))
    return settings


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@pytest.fixture
def migrated_client(migrated_settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(migrated_settings)) as test_client:
        yield test_client


@pytest_asyncio.fixture
async def db(migrated_settings: Settings) -> AsyncIterator[Database]:
    database = Database.from_settings(migrated_settings)
    yield database
    await database.dispose()


@pytest_asyncio.fixture
async def session(db: Database) -> AsyncIterator[AsyncSession]:
    async with db.session() as db_session:
        yield db_session


@pytest_asyncio.fixture
async def make_user(session: AsyncSession) -> Callable[[str | None], Awaitable[User]]:
    """Create users on demand: `alice = await make_user('alice')`."""
    repo = UserRepository(session)
    counter = {"n": 0}

    async def _make(name: str | None = None) -> User:
        counter["n"] += 1
        return await repo.create(name or f"user{counter['n']}", "not-a-real-hash")

    return _make


@pytest.fixture
def cheap_hashing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make password hashing fast for tests that register users (never used in production)."""
    monkeypatch.setattr(
        authentication, "_hasher", PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
    )


@pytest.fixture
def chat_env(migrated_settings: Settings, cheap_hashing: None) -> Iterator[ChatEnv]:
    settings = migrated_settings.model_copy(
        update={"allow_registration": True, "ollama_base_url": "http://127.0.0.1:9"}
    )
    app = create_app(settings)
    fake = FakeOllama()
    ollama = OllamaClient("http://ollama.test", http_client=fake.client())
    manager = ModelManager(ollama, app.state.db, default_model="qwen2.5:3b", keep_alive="10m")
    app.state.llm = ollama
    app.state.models = manager
    app.state.chat = ChatService(app.state.db, manager, settings)
    with TestClient(app) as client:
        yield ChatEnv(client, fake, settings)
