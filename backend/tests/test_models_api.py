"""Tests for the /api/models routes, with a fake Ollama behind them."""

import sqlite3
from collections.abc import Iterator
from typing import Any

import pytest
from fake_ollama import FakeOllama
from fastapi.testclient import TestClient

from app.config import Settings
from app.llm.model_manager import ModelManager
from app.llm.ollama_client import OllamaClient
from app.main import create_app

pytestmark = pytest.mark.usefixtures("cheap_hashing")

PASSWORD = "correct horse battery staple"


@pytest.fixture
def llm_app(migrated_settings: Settings) -> Iterator[tuple[TestClient, FakeOllama, Settings]]:
    settings = migrated_settings.model_copy(
        update={"allow_registration": True, "ollama_base_url": "http://127.0.0.1:9"}
    )
    app = create_app(settings)
    fake = FakeOllama()
    ollama = OllamaClient("http://ollama.test", http_client=fake.client())
    app.state.llm = ollama
    app.state.models = ModelManager(
        ollama, app.state.db, default_model="qwen2.5:3b", keep_alive="10m"
    )
    with TestClient(app) as test_client:
        yield test_client, fake, settings


def sign_up(client: TestClient, name: str) -> dict[str, str]:
    response = client.post("/api/auth/register", json={"username": name, "password": PASSWORD})
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def query(settings: Settings, sql: str) -> list[tuple[Any, ...]]:
    path = settings.database_file
    assert path is not None
    connection = sqlite3.connect(path)
    try:
        return connection.execute(sql).fetchall()
    finally:
        connection.close()


def test_every_model_route_needs_a_login(llm_app: tuple[TestClient, FakeOllama, Settings]) -> None:
    client, _, _ = llm_app
    assert client.get("/api/models").status_code == 401
    assert client.get("/api/models/stats").status_code == 401
    assert client.put("/api/models/current", json={"model": "qwen3:4b"}).status_code == 401
    assert client.post("/api/models/test", json={}).status_code == 401


def test_listing_shows_installed_models_and_the_current_one(
    llm_app: tuple[TestClient, FakeOllama, Settings],
) -> None:
    client, _, _ = llm_app
    headers = sign_up(client, "ada")
    body = client.get("/api/models", headers=headers).json()
    assert body["available"] is True and body["version"] == "0.9.9"
    assert body["current"] == "qwen2.5:3b" and body["current_installed"] is True
    assert [m["name"] for m in body["models"]] == ["qwen2.5:3b", "qwen3:4b"]
    assert body["models"][0]["size_mb"] == 2000.0 and body["models"][0]["parameter_size"] == "3B"


def test_listing_still_answers_when_ollama_is_stopped(
    llm_app: tuple[TestClient, FakeOllama, Settings],
) -> None:
    client, fake, _ = llm_app
    headers = sign_up(client, "ada")
    fake.down = True
    response = client.get("/api/models", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["available"] is False and body["models"] == [] and body["current"] == "qwen2.5:3b"


def test_the_admin_can_switch_models_and_the_choice_is_saved_and_audited(
    llm_app: tuple[TestClient, FakeOllama, Settings],
) -> None:
    client, _, settings = llm_app
    headers = sign_up(client, "ada")
    response = client.put("/api/models/current", headers=headers, json={"model": "qwen3:4b"})
    assert response.status_code == 200 and response.json()["current"] == "qwen3:4b"
    assert client.get("/api/models", headers=headers).json()["current"] == "qwen3:4b"
    assert query(settings, "SELECT value FROM settings WHERE key = 'llm.model'") == [("qwen3:4b",)]
    events = [e for (e,) in query(settings, "SELECT event_type FROM audit_log ORDER BY id")]
    assert "model_changed" in events


def test_ordinary_users_cannot_switch_models(
    llm_app: tuple[TestClient, FakeOllama, Settings],
) -> None:
    client, _, settings = llm_app
    sign_up(client, "ada")  # the first account is the admin
    bob = sign_up(client, "bob")
    response = client.put("/api/models/current", headers=bob, json={"model": "qwen3:4b"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "permission_denied"
    assert query(settings, "SELECT COUNT(*) FROM settings WHERE key = 'llm.model'") == [(0,)]
    assert client.get("/api/models", headers=bob).status_code == 200  # but they may look


def test_switching_to_an_uninstalled_model_fails_clearly(
    llm_app: tuple[TestClient, FakeOllama, Settings],
) -> None:
    client, _, settings = llm_app
    headers = sign_up(client, "ada")
    response = client.put("/api/models/current", headers=headers, json={"model": "llama9:70b"})
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "model_not_found" and "ollama pull llama9:70b" in error["message"]
    assert query(settings, "SELECT COUNT(*) FROM settings WHERE key = 'llm.model'") == [(0,)]


def test_the_try_it_endpoint_returns_a_reply_with_timings(
    llm_app: tuple[TestClient, FakeOllama, Settings],
) -> None:
    client, fake, _ = llm_app
    headers = sign_up(client, "ada")
    response = client.post("/api/models/test", headers=headers, json={"prompt": "Say hi"})
    assert response.status_code == 200
    body = response.json()
    assert body["model"] == "qwen2.5:3b"
    assert body["reply"] == "one two three four five six seven eight nine ten"
    assert body["completion_tokens"] == 10 and body["tokens_per_second"] == 20.0
    assert body["first_token_ms"] is not None and body["total_ms"] >= 0
    (request,) = fake.chat_requests()
    assert (
        request["messages"][0]["role"] == "system" and "JARVIS" in request["messages"][0]["content"]
    )
    assert "ada" in request["messages"][0]["content"]  # the model is told who it is talking to
    assert request["messages"][1] == {"role": "user", "content": "Say hi"}
    assert request["options"]["num_predict"] == 80


def test_the_try_it_endpoint_uses_the_switched_model_without_thinking(
    llm_app: tuple[TestClient, FakeOllama, Settings],
) -> None:
    client, fake, _ = llm_app
    headers = sign_up(client, "ada")
    client.put("/api/models/current", headers=headers, json={"model": "qwen3:4b"})
    client.post("/api/models/test", headers=headers, json={})
    request = fake.chat_requests()[-1]
    assert request["model"] == "qwen3:4b" and request["think"] is False


def test_the_try_it_endpoint_explains_a_stopped_ollama(
    llm_app: tuple[TestClient, FakeOllama, Settings],
) -> None:
    client, fake, _ = llm_app
    headers = sign_up(client, "ada")
    fake.down = True
    response = client.post("/api/models/test", headers=headers, json={})
    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "llm_unavailable" and "Ollama" in error["message"]


def test_the_try_it_endpoint_limits_prompt_length(
    llm_app: tuple[TestClient, FakeOllama, Settings],
) -> None:
    client, _, _ = llm_app
    headers = sign_up(client, "ada")
    assert (
        client.post("/api/models/test", headers=headers, json={"prompt": "x" * 501}).status_code
        == 422
    )
    assert client.post("/api/models/test", headers=headers, json={"prompt": ""}).status_code == 422


def test_stats_accumulate_across_requests(
    llm_app: tuple[TestClient, FakeOllama, Settings],
) -> None:
    client, _, _ = llm_app
    headers = sign_up(client, "ada")
    assert client.get("/api/models/stats", headers=headers).json() == {"requests": 0, "models": {}}
    client.post("/api/models/test", headers=headers, json={})
    client.post("/api/models/test", headers=headers, json={})
    stats = client.get("/api/models/stats", headers=headers).json()
    assert stats["requests"] == 2
    assert stats["models"]["qwen2.5:3b"]["median_tokens_per_second"] == 20.0
