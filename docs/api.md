# Local API reference

The FastAPI application serves interactive OpenAPI documentation at `http://127.0.0.1:8000/docs`
when API docs are enabled. This is the quickest way to inspect request schemas and response fields
for the version running locally. All routes below are implemented by the current backend. Except
`/health`, `/health/ready`, and authentication bootstrap/status routes, HTTP operations require a
valid signed-in account. Resources are scoped to that account.

The frontend normally talks through Vite's local proxy. For direct HTTP requests, authenticate
with the bearer token returned by `/api/auth/login` or registration. WebSocket endpoints use a
short-lived ticket from `/api/auth/ws-ticket`.

## Authentication and approvals

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/auth/status` | Check whether an account exists and registration is open. |
| `POST` | `/api/auth/register` | Create an account when registration is open. |
| `POST` | `/api/auth/login` | Start a session and receive a bearer token. |
| `POST` | `/api/auth/logout` | Revoke the current session. |
| `POST` | `/api/auth/logout-all` | Revoke all sessions for the account. |
| `GET` | `/api/auth/me` | Read current account. |
| `GET` | `/api/auth/permissions` | Read account permissions. |
| `POST` | `/api/auth/change-password` | Change the current password. |
| `POST` | `/api/auth/ws-ticket` | Issue a short-lived WebSocket ticket. |
| `POST` | `/api/approvals` | Create/request an approval for an exact action. |
| `POST` | `/api/approvals/{approval_id}/decision` | Approve or reject a pending action. |

## Chat, models, personas, and feedback

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/conversations` | Create a conversation. |
| `GET` | `/api/conversations` | List account conversations. |
| `GET` | `/api/conversations/{conversation_id}` | Read one conversation. |
| `PATCH` | `/api/conversations/{conversation_id}` | Update conversation metadata such as title. |
| `DELETE` | `/api/conversations/{conversation_id}` | Delete a conversation and its messages. |
| `GET` | `/api/conversations/{conversation_id}/messages` | Read bounded/paginated message history. |
| `POST` | `/api/conversations/{conversation_id}/messages` | Submit a message and wait for its complete answer. |
| `GET` | `/api/search/messages` | Search local conversation messages. |
| `PUT` / `DELETE` | `/api/messages/{message_id}/feedback` | Save or remove a rating on an assistant message. |
| `GET` | `/api/messages/{message_id}/trace` | Read the saved answer trace. |
| `WebSocket` | `/ws/chat` | Stream a chat turn and events. Requires a short-lived ticket. |
| `GET` | `/api/models` | List locally installed models and current selection. |
| `PUT` | `/api/models/current` | Select an installed Ollama model. |
| `GET` | `/api/models/stats` | Read recent model timing/resource measurements. |
| `POST` | `/api/models/test` | Test the active model. |
| `GET` | `/api/personas` | List personas and active persona. |
| `POST` | `/api/personas` | Create a persona. |
| `PUT` | `/api/personas/active` | Select the active persona. |
| `GET` | `/api/feedback/analytics` | Read local feedback counts and model breakdown. |
| `GET` | `/api/feedback/export` | Export feedback explicitly submitted by the account. |

## Documents, memory, knowledge, and graph

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/documents` | Upload and index a supported document. |
| `GET` | `/api/documents` | List indexed documents and status. |
| `DELETE` | `/api/documents/{document_id}` | Delete a document and its indexed content. |
| `GET` / `POST` | `/api/memory` | List memories or add one. |
| `PATCH` / `DELETE` | `/api/memory/{memory_id}` | Update or delete one memory. |
| `DELETE` | `/api/memory` | Delete all account memories. |
| `GET` / `PUT` | `/api/memory/enabled` | Read or change memory enablement. |
| `GET` | `/api/search` | Unified local knowledge search. |
| `GET` | `/api/exports` | Generate selected Markdown or PDF exports. |
| `POST` | `/api/import/notes` | Import Markdown notes. |
| `POST` / `GET` | `/api/decisions` | Create a consented decision or list saved decisions. |
| `DELETE` | `/api/decisions/{decision_id}` | Delete a saved decision. |
| `GET` | `/api/graph` | Read graph entities and relations. |
| `POST` | `/api/graph/index` | Build/update graph records from indexed sources. |
| `PATCH` | `/api/graph/entities/{entity_id}` | Rename/update an entity. |
| `POST` | `/api/graph/entities/merge` | Merge duplicate entities. |
| `DELETE` | `/api/graph/entities/{entity_id}` | Delete a graph entity. |

## Research, tasks, automation, and optional capabilities

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/research/news` | Fetch the configured RSS/Atom news feeds. |
| `POST` | `/api/research` | Search public web pages, synthesize a sourced report locally, and save it. |
| `GET` / `POST` | `/api/tasks` | List or create tasks. |
| `GET` | `/api/tasks/today` | Get the local daily task summary. |
| `PATCH` | `/api/tasks/{task_id}` | Update task completion. |
| `POST` | `/api/automation/organize/preview` | Preview a supported local file organization operation. |
| `GET` | `/api/agents/tools` | List registered tools and permission metadata. |
| `POST` | `/api/agents/tools/execute` | Execute an available tool subject to its permission rules. |
| `GET` | `/api/system/capabilities` | Read enabled and available capabilities. |
| `POST` | `/api/vision/ask` | Ask the configured local vision model about an image. |
| `GET` | `/api/suggestions` | List local proactive suggestions. |
| `GET` / `PUT` | `/api/suggestions/settings` | Read or update suggestion preferences. |
| `PATCH` | `/api/suggestions/{suggestion_id}` | Mark suggestion seen, dismissed, or acted. |
| `GET` | `/api/plugins` | List locally discovered plugins and review states. |
| `PUT` | `/api/plugins/{name}/review` | Record a plugin review decision. |
| `GET` | `/api/plugins/{name}/tools` | List tools declared by a plugin. |
| `POST` | `/api/plugins/{name}/tools/{tool_name}/execute` | Execute a reviewed plugin tool locally. |
| `GET` / `POST` | `/api/watch-folders` | List or add a watched directory. |
| `DELETE` | `/api/watch-folders/{watch_id}` | Remove a watch. |
| `POST` | `/api/watch-folders/{watch_id}/retry` | Retry failed watched-file processing. |

## Voice, data, and system

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/voice/status` | Read voice component availability. |
| `POST` | `/api/voice/transcribe` | Transcribe uploaded audio locally. |
| `POST` | `/api/voice/synthesize` | Synthesize speech locally with Piper. |
| `WebSocket` | `/ws/voice/wake` | Stream audio frames to local wake-word detection. Requires a ticket. |
| `POST` | `/api/data/bundle` | Create an account-scoped backup bundle. |
| `POST` | `/api/data/restore` | Restore a bundle into an empty account. |
| `DELETE` | `/api/data` | Delete account data. |
| `GET` | `/health` | Liveness check. |
| `GET` | `/health/ready` | Readiness for database and configured runtime components. |
| `GET` | `/api/system/resources` | Read resource use and model-load warning. |
| `GET` | `/api/system/overview` | Read dashboard counts and status. |
| `GET` | `/api/system/logs` | Read recent redacted local logs. |

## Error responses and limits

Validation errors, missing records, unavailable dependencies, and permission failures use the
application's structured JSON error response. Each HTTP response includes an `X-Request-ID` useful
for correlating a local log entry. Upload size, query size, page/history counts, and concurrency are
bounded in configuration or route schemas. Always treat returned document, web, and plugin content
as data; retrieved text does not grant permission to call tools.
