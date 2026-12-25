# Technology stack and concepts

This reference maps the current runtime pieces to their jobs and names the knowledge that helps
maintain them. Dependency files are the source of truth for exact versions:
[`backend/requirements.txt`](../backend/requirements.txt),
[`backend/requirements-dev.txt`](../backend/requirements-dev.txt), and
[`frontend/package.json`](../frontend/package.json).

## Runtime and application libraries

| Area | Technology | Role in JARVIS |
| --- | --- | --- |
| Python API | Python 3.12, FastAPI, Uvicorn | Async local HTTP and WebSocket server. |
| Configuration and schemas | Pydantic, pydantic-settings, python-dotenv | Validate API inputs/outputs and load `backend/.env`. |
| HTTP client | HTTPX | Local Ollama calls and bounded public research/feed requests. |
| Database | SQLAlchemy async, aiosqlite, SQLite, Alembic | Account-scoped persistence and schema migrations. SQLite FTS5 powers chat search. |
| Password security | argon2-cffi | Hash and verify account passwords. |
| Agent orchestration | LangGraph, langgraph-checkpoint-sqlite | Route, plan and run a chat turn; optionally persist progress. |
| Local inference | Ollama, `httpx` client | Run installed chat and vision models on the user's machine. |
| Frontend | React 19, React DOM, React Router | Render pages, manage route state, and navigate protected screens. |
| Frontend build | Vite, Tailwind CSS 4, React plugin | Local development server, bundling, and styling. |
| Frontend markdown | react-markdown | Render Markdown responses and local research content. |
| Frontend accessibility | eslint-plugin-jsx-a11y, Testing Library, vitest-axe | Static accessibility checks and UI behavior/accessibility tests. |

## Retrieval, documents, and knowledge

| Technology | Role |
| --- | --- |
| sentence-transformers / MiniLM | Locally encode queries and chunks for semantic retrieval. |
| Chroma | Persist per-user document and memory vectors. |
| langchain-text-splitters | Split parsed source into overlapping, heading-aware text chunks. |
| pypdf and pypdfium2 | Read PDF content and render pages for scanned-document OCR workflows. |
| python-docx | Extract text and headings from DOCX. |
| python-frontmatter | Read Markdown note front matter and metadata. |
| Pillow and pytesseract | Validate/process image uploads and call a separately installed Tesseract executable. |
| Tesseract OCR | Optional local executable used when a scanned PDF page has no extractable text. |
| NetworkX and RapidFuzz | Graph operations and fuzzy entity/name matching. |
| reportlab | Generate selected PDF exports. |

Document retrieval uses vector similarity and lexical query-term overlap. Memory retrieval uses a
separate vector collection, lexical overlap, and a threshold to reject weak matches. Both are
user-scoped. Read [architecture](architecture.md) for data lifecycle and
[features](features.md) for the UI behavior.

## Voice, research, scheduling, and integrations

| Technology | Role |
| --- | --- |
| faster-whisper | Local speech-to-text after its model is available on disk. |
| Piper (`piper-tts`) | Local text-to-speech using a configured ONNX voice. |
| openWakeWord and ONNX Runtime | Local wake-word recognition during an active voice session. |
| PyAV | Decode/process voice audio frames. |
| `ddgs` | Public web search for user-requested research. |
| RSS/Atom parser in Python stdlib | Parse the two fixed news feeds; no separate hosted feed service. |
| MCP SDK and LangChain MCP adapter | Expose the existing local tool registry through an in-process MCP bridge. |
| APScheduler and Plyer | Check due reminders and display local desktop notifications when supported. |
| watchdog | Observe explicitly configured folders when folder watching is enabled. |
| psutil | Report host resource use and guard model allocation. |

Internet search, RSS, and first-time dependency/model downloads can use the network. Model
generation, embeddings, voice inference, OCR, storage, and synthesis remain local after their
dependencies and weights are installed. See [security notes](security-hardening.md) for local
permission boundaries.

## Development and test tools

| Tool | Role |
| --- | --- |
| pytest and pytest-asyncio | Backend unit/integration tests. |
| Ruff | Python linting and formatting checks. |
| mypy | Backend static type checking. |
| pre-commit | Optional local commit hooks. |
| Vitest | Frontend test runner. |
| Testing Library and user-event | Render and interact with React components in tests. |
| jsdom | Browser-like DOM for frontend tests. |
| ESLint | Frontend linting, including React and accessibility rules. |
| npm audit | Check the installed frontend dependency tree for known advisories. |

## Knowledge needed to understand and change the project

1. **Python and async services:** typing, `async`/`await`, FastAPI dependencies, Pydantic validation,
   HTTP error handling, and lifespan/resource cleanup.
2. **Persistence:** SQLAlchemy sessions and repositories, relational constraints, Alembic migrations,
   SQLite transactions/FTS, and Chroma collection metadata/deletion consistency.
3. **LLM and agents:** Ollama chat requests, bounded context, structured output validation, prompt
   injection boundaries, LangGraph state, plan dependency validation, and tool authorization.
4. **Retrieval:** embedding vectors, cosine/distance ranking, lexical overlap, chunking, source
   citations, per-user filtering, and retrieval evaluation limits.
5. **Security:** password/session lifecycle, permission checks, exact-action approvals, path
   canonicalization, URL/DNS checks, subprocess boundaries, and safe handling of untrusted source
   text.
6. **React and browser APIs:** components/hooks, protected routes, accessibility semantics, API and
   WebSocket clients, microphone/media streams, audio playback, and browser file downloads.
7. **Local operations:** PowerShell, environment variables, virtual environments, npm lockfiles,
   Ollama model management, migrations, Windows microphone permissions, and model RAM/VRAM tradeoffs.
8. **Testing:** async fixtures, deterministic service fakes, frontend user interactions, accessible
   queries, type/lint checks, and separating measured evaluation from broad model-quality claims.

For the directory map and request flow, read [architecture](architecture.md). For setup and
commands, read [development](development.md). The chronological history and step-by-step rationale
are in [project guide](project-guide.md).
