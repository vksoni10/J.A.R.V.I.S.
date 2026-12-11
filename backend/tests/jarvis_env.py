"""Helpers for tests that run the whole app with a fake language model."""

from dataclasses import dataclass
from typing import Any

from fake_ollama import FakeOllama
from fastapi.testclient import TestClient

from app.config import Settings

PASSWORD = "correct horse battery staple"


@dataclass
class ChatEnv:
    """A running app whose language model is a fake Ollama, plus handy helpers."""

    client: TestClient
    fake: FakeOllama
    settings: Settings

    def sign_up(self, name: str = "ada") -> dict[str, str]:
        """Create an account; the first one is the admin. Returns Authorization headers."""
        response = self.client.post(
            "/api/auth/register", json={"username": name, "password": PASSWORD}
        )
        assert response.status_code == 201, response.text
        return {"Authorization": f"Bearer {response.json()['token']}"}

    def ticket(self, headers: dict[str, str]) -> str:
        response = self.client.post("/api/auth/ws-ticket", headers=headers)
        assert response.status_code == 200, response.text
        return str(response.json()["ticket"])

    def connect(self, auth: dict[str, str], **kwargs: Any) -> Any:
        """Open the chat WebSocket (use as `with env.connect(auth) as ws:`)."""
        return self.client.websocket_connect(f"/ws/chat?ticket={self.ticket(auth)}", **kwargs)

    def rows(self, sql: str) -> list[tuple[Any, ...]]:
        import sqlite3

        path = self.settings.database_file
        assert path is not None
        connection = sqlite3.connect(path)
        try:
            return connection.execute(sql).fetchall()
        finally:
            connection.close()
