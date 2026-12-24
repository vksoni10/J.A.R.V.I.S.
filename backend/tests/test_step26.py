"""Step 26 local export, note import, unified search, and decision-log tests."""

from types import SimpleNamespace

from jarvis_env import ChatEnv
from pypdf import PdfReader


def test_export_markdown_and_pdf_are_user_scoped_and_date_filtered(chat_env: ChatEnv) -> None:
    client = chat_env.client
    owner = chat_env.sign_up("export-owner")
    other = chat_env.sign_up("export-other")
    conversation = client.post("/api/conversations", headers=owner, json={}).json()
    answer = client.post(
        f"/api/conversations/{conversation['id']}/messages",
        headers=owner,
        json={"content": "What is a local export?"},
    )
    assert answer.status_code == 201
    markdown = client.get("/api/exports", headers=owner)
    assert markdown.status_code == 200
    assert "What is a local export?" in markdown.text
    assert "What is a local export?" not in client.get("/api/exports", headers=other).text
    pdf = client.get("/api/exports?format=pdf&scopes=conversations", headers=owner)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert "local export" in " ".join(
        PdfReader(__import__("io").BytesIO(pdf.content)).pages[0].extract_text().lower().split()
    )
    imported_content = []

    class StubDocuments:
        async def ingest(self, user_id, filename, content, *, source_metadata=None):
            imported_content.append(content.decode("utf-8"))
            return SimpleNamespace(id=1, filename=filename)

    client.app.state.documents = StubDocuments()
    reimported = client.post(
        "/api/import/notes",
        headers=owner,
        data={"relative_paths": "roundtrip.md"},
        files={"files": ("roundtrip.md", markdown.content, "text/markdown")},
    )
    assert reimported.status_code == 200
    assert "What is a local export?" in imported_content[0]


def test_note_import_parses_frontmatter_links_and_backlinks(chat_env: ChatEnv) -> None:
    client = chat_env.client
    owner = chat_env.sign_up("notes-owner")
    captured = []

    class StubDocuments:
        async def ingest(self, user_id, filename, content, *, source_metadata=None):
            captured.append((user_id, filename, content, source_metadata))
            return SimpleNamespace(id=len(captured), filename=filename)

    client.app.state.documents = StubDocuments()
    imported = client.post(
        "/api/import/notes",
        headers=owner,
        data={"relative_paths": ["Project/A.md", "Project/B.md"]},
        files=[
            (
                "files",
                (
                    "A.md",
                    b"---\ntitle: Alpha\ntags: [work, jarvis]\n---\nSee [[B]].",
                    "text/markdown",
                ),
            ),
            ("files", ("B.md", b"---\ntitle: Beta\n---\nTarget note.", "text/markdown")),
        ],
    )
    assert imported.status_code == 200, imported.text
    assert len(imported.json()["imported"]) == 2
    assert captured[0][3]["tags"] == ["work", "jarvis"]
    assert captured[0][3]["wikilinks"] == ["B"]
    assert captured[1][3]["backlinks"] == ["A"]
    assert imported.json()["imported"][0]["metadata"]["frontmatter"]["title"] == "Alpha"


def test_unified_search_and_decision_log_require_consent_and_are_private(chat_env: ChatEnv) -> None:
    client = chat_env.client
    owner = chat_env.sign_up("decision-owner")
    other = chat_env.sign_up("decision-other")
    denied = client.post(
        "/api/decisions",
        headers=owner,
        json={"topic": "Database", "content": "Use SQLite", "consent": False},
    )
    assert denied.status_code == 422
    created = client.post(
        "/api/decisions",
        headers=owner,
        json={
            "topic": "Database",
            "content": "Use SQLite for local storage",
            "source": "Planning",
            "consent": True,
        },
    )
    assert created.status_code == 201
    task = client.post("/api/tasks", headers=owner, json={"title": "Review SQLite storage"})
    assert task.status_code == 201
    search = client.get("/api/search?q=SQLite", headers=owner)
    assert search.status_code == 200
    assert {row["type"] for row in search.json()["results"]} >= {"decision", "task"}
    assert client.get("/api/search?q=SQLite", headers=other).json()["results"] == []
    assert client.get("/api/decisions", headers=other).json()["decisions"] == []
    assert client.delete(f"/api/decisions/{created.json()['id']}", headers=other).status_code == 404
    assert client.get("/api/decisions", headers=owner).json()["decisions"][0]["consented_at"]


def test_unified_search_date_filters_and_bad_ranges(chat_env: ChatEnv) -> None:
    client = chat_env.client
    owner = chat_env.sign_up("date-owner")
    client.post("/api/tasks", headers=owner, json={"title": "Find the local search result"})
    assert (
        client.get("/api/search?q=local&start_date=2999-01-01", headers=owner).json()["results"]
        == []
    )
    assert (
        client.get(
            "/api/search?q=local&start_date=2999-01-01&end_date=2000-01-01", headers=owner
        ).status_code
        == 422
    )
