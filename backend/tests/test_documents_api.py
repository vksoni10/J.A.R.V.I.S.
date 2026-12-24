from datetime import UTC, datetime
from types import SimpleNamespace

from fastapi.testclient import TestClient


def test_document_endpoints_require_authentication(client: TestClient) -> None:
    assert client.get("/api/documents").status_code == 401
    assert client.post("/api/documents", files={"document": ("a.txt", b"hello")}).status_code == 401
    assert client.delete("/api/documents/1").status_code == 401


def test_authenticated_upload_list_and_delete_use_user_scoped_service(
    migrated_client: TestClient,
) -> None:
    created_at = datetime.now(UTC)
    row = SimpleNamespace(
        id=4,
        filename="notes.md",
        content_type="text/markdown",
        status="indexed",
        page_count=1,
        chunk_count=2,
        created_at=created_at,
        updated_at=created_at,
    )

    class StubDocuments:
        uploaded = None
        deleted = None

        async def ingest(self, user_id: int, filename: str, content: bytes):
            self.uploaded = (user_id, filename, content)
            return row

        async def list_documents(self, user_id: int):
            return [row]

        async def delete(self, user_id: int, document_id: int) -> None:
            self.deleted = (user_id, document_id)

    stub = StubDocuments()
    migrated_client.app.state.documents = stub
    registered = migrated_client.post(
        "/api/auth/register",
        json={"username": "ada", "password": "correct horse battery staple"},
    )
    headers = {"Authorization": f"Bearer {registered.json()['token']}"}

    uploaded = migrated_client.post(
        "/api/documents", headers=headers, files={"document": ("notes.md", b"My note.")}
    )
    assert uploaded.status_code == 201
    assert uploaded.json()["chunk_count"] == 2
    assert stub.uploaded == (registered.json()["user"]["id"], "notes.md", b"My note.")
    assert migrated_client.get("/api/documents", headers=headers).json()[0]["id"] == 4
    deleted = migrated_client.delete("/api/documents/4", headers=headers)
    assert deleted.status_code == 204
    assert stub.deleted == (registered.json()["user"]["id"], 4)
