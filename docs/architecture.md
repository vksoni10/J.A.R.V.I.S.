# Architecture

## Runtime shape

```text
React + Vite browser (127.0.0.1:5173)
        | REST JSON, multipart, WebSocket
        v
FastAPI backend (127.0.0.1:8000)
  | auth/session       | local Ollama HTTP API
  | async SQLAlchemy   | local embedding model + Chroma
  | file parsing       | local voice and OCR components
  | research fetcher   | public web/RSS only when enabled
        v
SQLite + Chroma + files under repository data/ (ignored by Git)
```

The frontend's Vite proxy forwards `/api` and WebSocket traffic to the backend. The browser does
not call Ollama or the public web directly for JARVIS features. The backend binds to loopback by
default. SQLite uses WAL and Alembic migrations; Chroma stores document and memory vectors in
separate collections.

## Backend startup and dependency wiring

`backend/app/main.py:create_app()` loads validated Pydantic settings, creates the async database,
Ollama client and resource guard, then constructs the model manager, tool registry, services,
orchestrator, scheduler, and FastAPI state. Routers receive dependencies from this application
state. The lifespan creates runtime directories, checks database and model readiness, starts the
local scheduler/watch service, and closes clients and database resources at shutdown.

The request middleware assigns request IDs, logs method/path/status/duration, adds security headers,
and turns unexpected exceptions into the shared JSON error shape. CORS accepts only configured
origins; TrustedHost rejects unexpected host headers. WebSocket chat and wake-word endpoints use
short-lived tickets rather than putting a persistent login token in the URL.

## Chat turn flow

1. The browser sends REST requests for conversation state and uses `/ws/chat` for streamed turns.
2. The backend authenticates the user and loads bounded history from SQLite.
3. The supervisor applies fast rule routing; it asks the configured local model when uncertain and
   when model classification could affect the selected agent.
4. Multi-step requests may receive a structured plan. Plans are checked for known tools, unique IDs,
   valid dependencies, and cycles. A plan is not permission to execute a sensitive operation.
5. Local context may include indexed document chunks and user-approved memories. Source text and
   recalled memories are framed as data, not instructions.
6. The model streams a response. User/assistant messages and an answer trace are persisted; traces
   include routing/tool/source/memory metadata where available.

## Data stores

| Store | Contents | Location/default |
| --- | --- | --- |
| SQLite | Users, auth sessions, conversations, messages, settings, feedback, traces, tasks, memories, documents, graph, plugin reviews and audit records | `data/sqlite/jarvis.db` |
| SQLite FTS5 | Full-text conversation search | SQLite database |
| Chroma | User-scoped document chunk and memory embeddings | `data/chromadb` |
| Original documents | Uploaded source bytes | `data/documents/<user id>/` |
| Research reports | Saved local Markdown reports | `data/exports/research/<user id>/` |
| Logs | Local application log when enabled | `backend/logs/` |
| Agent checkpoints | Optional persisted LangGraph state | `data/sqlite/checkpoints.db` |
| Local models/cache | Embedding, voice, and downloaded model files | `data/` or configured model paths |

Runtime data and model files are ignored by Git. The full data bundle exports account-scoped rows,
document files, saved research, and checksums. Restore requires an empty destination account,
preserves that account's credentials, and reindexes documents/memories locally. Authentication
sessions, audit history, pending approvals, and watched-folder paths are not replayed.

## Frontend shape

`frontend/src/main.jsx` creates the React root and providers. `App.jsx` defines protected routes;
`AuthContext` owns login state, `ServicesContext` injects the API/socket layer, and `AccessibilityContext`
stores display preferences. Pages call `frontend/src/services/api.js`; chat streaming uses the
separate WebSocket client. UI components render returned data and do not implement database or
model logic.

## Boundaries between capabilities

- `app/agents/`: supervisor, planner, graph orchestration, and checkpoint lifecycle.
- `app/llm/`: Ollama HTTP client, structured output, model manager, and speed measurement.
- `app/rag/` and `services/document_service.py`: safe local parsing, chunking, embeddings, retrieval,
  original file persistence, and vector cleanup.
- `app/internet/`: bounded public research and RSS feed retrieval. Public source text is untrusted.
- `app/voice/` and `api/voice.py`: local transcription, synthesis, and wake detection.
- `app/services/`: business logic for chat, tasks, graph, watch folders, plugins, portability, and
  suggestions.
- `app/security/`: sessions, authorization, rate limits, approvals, path guards, and secret handling.
