"""Authenticated dashboard data, user scoping and bounded log display."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.llm.model_manager import ManagerStatus
from app.monitoring.error_tracker import recent_log_entries

PASSWORD = "correct horse battery staple"


def sign_up(client: TestClient, username: str) -> dict[str, str]:
    response = client.post("/api/auth/register", json={"username": username, "password": PASSWORD})
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def test_dashboard_and_logs_require_authentication(
    migrated_client: TestClient,
) -> None:
    assert migrated_client.get("/api/system/overview").status_code == 401
    assert migrated_client.get("/api/system/logs").status_code == 401


def test_dashboard_uses_live_services_and_requires_system_permission(
    migrated_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def status() -> ManagerStatus:
        return ManagerStatus(True, "test", "qwen2.5:3b", True, [])

    monkeypatch.setattr(migrated_client.app.state.models, "status", status)
    admin = sign_up(migrated_client, "monitor-admin")
    migrated_client.app.state.settings = migrated_client.app.state.settings.model_copy(
        update={"allow_registration": True}
    )
    user = sign_up(migrated_client, "monitor-user")

    response = migrated_client.get("/api/system/overview", headers=admin)
    assert response.status_code == 200
    body = response.json()
    assert body["health"]["database"] == "online"
    assert body["health"]["model_service"] == "online"
    assert 0 <= body["metrics"]["memory_percent"] <= 100
    assert "cpu_percent" in body["metrics"] and "disk_percent" in body["metrics"]
    assert body["traces"] == []

    user_overview = migrated_client.get("/api/system/overview", headers=user)
    assert user_overview.status_code == 200
    assert user_overview.json()["metrics"] is None
    assert user_overview.json()["health"] is None
    assert migrated_client.get("/api/system/logs", headers=user).status_code == 403


def test_logs_are_bounded_filtered_and_redacted(tmp_path: Path) -> None:
    path = tmp_path / "jarvis.log"
    path.write_text(
        "\n".join(
            json.dumps(item)
            for item in [
                {
                    "time": "2026-01-01T00:00:00Z",
                    "level": "INFO",
                    "logger": "jarvis",
                    "message": "ready",
                },
                {
                    "time": "2026-01-01T00:00:01Z",
                    "level": "ERROR",
                    "logger": "jarvis",
                    "message": "request Authorization: Bearer topsecret failed",
                },
                {
                    "time": "2026-01-01T00:00:02Z",
                    "level": "INFO",
                    "logger": "jarvis",
                    "message": "done",
                },
            ]
        ),
        encoding="utf-8",
    )
    entries = recent_log_entries(path, limit=2, level="ERROR")
    assert len(entries) == 1
    assert entries[0]["level"] == "ERROR"
    assert "topsecret" not in entries[0]["message"]
    assert "[REDACTED]" in entries[0]["message"]
