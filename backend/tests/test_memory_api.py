from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.services.chat_service import ChatService
from app.services.document_service import DocumentService


def test_memory_api_requires_authentication(client: TestClient) -> None:
    assert client.get("/api/memory").status_code == 401
    assert client.post("/api/memory", json={"content": "x"}).status_code == 401


def test_user_can_manage_memories_and_persist_the_toggle(migrated_client: TestClient) -> None:
    class StubDocuments:
        indexed: list[tuple[int, int, str]] = []
        deleted: list[tuple[int, int]] = []
        cleared: list[int] = []

        async def index_memory(self, user_id: int, memory_id: int, text: str) -> None:
            self.indexed.append((user_id, memory_id, text))

        async def forget_memory(self, user_id: int, memory_id: int) -> None:
            self.deleted.append((user_id, memory_id))

        async def clear_memories(self, user_id: int) -> None:
            self.cleared.append(user_id)

    documents = StubDocuments()
    migrated_client.app.state.documents = documents
    created = migrated_client.post(
        "/api/auth/register", json={"username": "memory-user", "password": "a secure test password"}
    )
    headers = {"Authorization": f"Bearer {created.json()['token']}"}
    assert migrated_client.get("/api/memory/enabled", headers=headers).json() == {"enabled": True}
    saved = migrated_client.post(
        "/api/memory", headers=headers, json={"content": "Prefers concise replies"}
    )
    assert saved.status_code == 201
    memory_id = saved.json()["id"]
    assert (
        migrated_client.patch(
            f"/api/memory/{memory_id}", headers=headers, json={"content": "Prefers brief replies"}
        ).json()["content"]
        == "Prefers brief replies"
    )
    assert migrated_client.put("/api/memory/enabled?enabled=false", headers=headers).json() == {
        "enabled": False
    }
    assert migrated_client.get("/api/memory/enabled", headers=headers).json() == {"enabled": False}
    assert migrated_client.delete(f"/api/memory/{memory_id}", headers=headers).status_code == 204
    assert migrated_client.delete("/api/memory", headers=headers).status_code == 204
    assert documents.indexed[0][2] == "Prefers concise replies"
    assert documents.deleted == [(created.json()["user"]["id"], memory_id)]
    assert documents.cleared == [created.json()["user"]["id"]]


def test_rolling_summary_is_bounded_and_extracts_only_chat_messages() -> None:
    rows = [
        SimpleNamespace(role="user", content=f"Fact {index} " + "x" * 500) for index in range(30)
    ]
    summary = ChatService._rolling_summary(rows)
    assert "Fact 29" in summary
    assert "Fact 0" not in summary
    assert len(summary) <= 4000


async def test_memory_retrieval_uses_lexical_overlap_and_filters_weak_matches() -> None:
    class Embeddings:
        def encode(self, _texts):
            return [[1.0]]

    class Vectors:
        def search_memories(self, **_kwargs):
            return [
                {"text": "User prefers concise answers", "distance": 0.6},
                {"text": "User owns a blue bicycle", "distance": 0.2},
            ]

    service = DocumentService.__new__(DocumentService)
    service._embeddings = Embeddings()
    service._vectors = Vectors()
    result = await service.retrieve_memories(1, "Does the user prefer concise answers?", limit=2)
    assert result[0] == "User prefers concise answers"
    assert len(result) == 2
