"""Step 27 local watch-folder and knowledge-graph tests."""

import hashlib
import json
import time
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
from jarvis_env import ChatEnv

from app.database.repositories import DocumentRepository
from app.services.watch_folder_service import WatchFolderService


def test_graph_extracts_resolves_queries_and_cleans_document_evidence(
    chat_env: ChatEnv, tmp_path: Path
) -> None:
    client = chat_env.client
    owner = chat_env.sign_up("graph-owner")
    settings = client.app.state.settings
    settings.document_directory = str(tmp_path / "documents")
    source = Path(settings.document_directory) / "architecture.md"
    source.parent.mkdir(parents=True)
    source.write_text("JARVIS uses SQLite for local storage. [[SQLite]]", encoding="utf-8")
    content = source.read_bytes()

    async def create_document() -> int:
        async with client.app.state.db.session_scope() as session:
            document = await DocumentRepository(session).create(
                user_id=1,
                filename="architecture.md",
                content_type="text/markdown",
                content_hash=hashlib.sha256(content).hexdigest(),
                file_path=str(source),
                page_count=1,
                chunk_count=1,
                metadata_json=json.dumps({"note_path": "Architecture.md", "wikilinks": ["SQLite"]}),
            )
            await session.commit()
            return document.id

    document_id = client.portal.call(create_document)
    client.app.state.knowledge_graph.manager = client.app.state.models
    chat_env.fake.queued_replies.append(
        json.dumps(
            {
                "entities": [
                    {"name": "JARVIS", "description": "Local assistant", "confidence": 0.95},
                    {"name": "SQLite", "description": "Local storage database", "confidence": 0.91},
                ],
                "relations": [
                    {"source": "JARVIS", "target": "SQLite", "relation": "uses", "confidence": 0.92}
                ],
            }
        )
    )
    built = client.post("/api/graph/index", headers=owner, json={"document_id": document_id})
    assert built.status_code == 200, built.text
    assert built.json()["indexed"][0]["entities"] == 3
    graph = client.get("/api/graph?mode=overview", headers=owner).json()
    assert graph["analysis"] == {"nodes": 3, "edges": 2, "low_confidence": 0}
    assert any(
        item["document"] == "architecture.md"
        for node in graph["entities"]
        for item in node["evidence"]
    )
    component = client.get("/api/graph?mode=components", headers=owner).json()
    assert len(component["analysis"]) == 1
    assert client.get("/api/graph?mode=pagerank", headers=owner).json()["analysis"]
    assert client.get("/api/graph?mode=communities", headers=owner).json()["analysis"]
    sqlite = next(item for item in graph["entities"] if item["name"] == "SQLite")
    jarvis = next(item for item in graph["entities"] if item["name"] == "JARVIS")
    path_result = client.get(
        f"/api/graph?source_id={jarvis['id']}&target_id={sqlite['id']}", headers=owner
    )
    assert path_result.json()["path"] == ["JARVIS", "SQLite"]
    renamed = client.patch(
        f"/api/graph/entities/{jarvis['id']}",
        headers=owner,
        json={"name": "JARVIS assistant", "description": "The local assistant."},
    )
    assert renamed.status_code == 200 and renamed.json()["name"] == "JARVIS assistant"
    architecture = next(item for item in graph["entities"] if item["name"] == "Architecture")
    merged = client.post(
        "/api/graph/entities/merge",
        headers=owner,
        json={"keep_id": jarvis["id"], "merge_id": architecture["id"]},
    )
    assert merged.status_code == 200
    assert client.get("/api/graph", headers=owner).json()["analysis"]["nodes"] == 2
    client.app.state.documents._vectors = SimpleNamespace(delete_document=lambda **_: None)
    deleted = client.delete(f"/api/documents/{document_id}", headers=owner)
    assert deleted.status_code == 204
    assert client.get("/api/graph", headers=owner).json()["analysis"]["nodes"] == 0


def test_watch_folders_are_opt_in_allowlisted_and_index_stable_files(
    chat_env: ChatEnv, tmp_path: Path, monkeypatch
) -> None:
    client = chat_env.client
    owner = chat_env.sign_up("watch-owner")
    assert (
        client.post("/api/watch-folders", headers=owner, json={"path": str(tmp_path)}).status_code
        == 503
    )
    settings = client.app.state.settings
    settings.enable_watch_folders = True
    settings.allowed_directories = str(tmp_path)
    watched = tmp_path / "vault"
    watched.mkdir()
    note = watched / "watched.txt"
    note.write_text("A stable watched note.", encoding="utf-8")
    service: WatchFolderService = client.app.state.watch_folders
    service.debounce_seconds = 0
    monkeypatch.setattr("app.services.watch_folder_service.notify", lambda *_: True)
    ingested = []

    class StubDocuments:
        async def ingest(self, user_id, filename, content):
            digest = hashlib.sha256(content).hexdigest()
            output = Path(settings.document_directory) / str(user_id) / filename
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(content)
            async with client.app.state.db.session_scope() as session:
                row = await DocumentRepository(session).create(
                    user_id=user_id,
                    filename=filename,
                    content_type="text/plain",
                    content_hash=digest,
                    file_path=str(output),
                    page_count=1,
                    chunk_count=1,
                )
                await session.commit()
                ingested.append(filename)
                return row

        async def delete(self, user_id, document_id):
            async with client.app.state.db.session_scope() as session:
                row = await DocumentRepository(session).get(user_id, document_id)
                if row:
                    await DocumentRepository(session).delete(row)
                    await session.commit()

    service.documents = StubDocuments()
    created = client.post("/api/watch-folders", headers=owner, json={"path": str(watched)})
    assert created.status_code == 201, created.text
    status = None
    for _ in range(30):
        folders = client.get("/api/watch-folders", headers=owner).json()["folders"]
        status = folders[0]["files"][0]["status"] if folders and folders[0]["files"] else None
        if status == "indexed":
            break
        time.sleep(0.1)
    assert status == "indexed"
    assert ingested == ["watched.txt"]
    rejected = client.post("/api/watch-folders", headers=owner, json={"path": str(tmp_path.parent)})
    assert rejected.status_code == 422
    stopped = client.delete(f"/api/watch-folders/{created.json()['id']}", headers=owner)
    assert stopped.status_code == 204


def test_graph_and_watch_endpoints_require_authentication(client: TestClient) -> None:
    assert client.get("/api/graph").status_code == 401
    assert client.post("/api/graph/index", json={}).status_code == 401
    assert client.get("/api/watch-folders").status_code == 401
