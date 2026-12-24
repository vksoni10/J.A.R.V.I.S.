from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient


def test_tasks_are_authenticated_and_scoped(migrated_client: TestClient) -> None:
    assert migrated_client.get("/api/tasks").status_code == 401
    registered = migrated_client.post(
        "/api/auth/register", json={"username": "task-user", "password": "a secure test password"}
    )
    headers = {"Authorization": f"Bearer {registered.json()['token']}"}
    due = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    created = migrated_client.post(
        "/api/tasks", headers=headers, json={"title": "Pay bill", "due_at": due, "priority": 1}
    )
    assert created.status_code == 201
    assert migrated_client.get("/api/tasks", headers=headers).json()[0]["title"] == "Pay bill"
    assert migrated_client.get("/api/tasks/today", headers=headers).status_code == 200
    completed = migrated_client.patch(
        f"/api/tasks/{created.json()['id']}", headers=headers, json={"completed": True}
    )
    assert completed.json()["completed"] is True
    assert migrated_client.get("/api/tasks", headers=headers).json() == []


@pytest.mark.asyncio
async def test_due_reminder_is_delivered_once(migrated_client: TestClient) -> None:
    registered = migrated_client.post(
        "/api/auth/register",
        json={"username": "reminder-user", "password": "a secure test password"},
    )
    user_id = registered.json()["user"]["id"]
    service = migrated_client.app.state.tasks

    await service.create(user_id, "Take medicine", datetime.now(UTC) - timedelta(seconds=1), 1)
    first = await service.due_reminders()
    await service.mark_reminded(first[0].id)
    second = await service.due_reminders()
    assert [task.title for task in first] == ["Take medicine"]
    assert second == []
