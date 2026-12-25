# Feature reference

This guide describes what a signed-in user can do in the current JARVIS application and where the
feature runs. Optional capabilities depend on local configuration and installed models. See
[installation](installation.md), [configuration](configuration.md), and [architecture](architecture.md)
for setup and implementation boundaries.

## Application areas

| Screen | What it covers |
| --- | --- |
| Dashboard (`/`) | Capability status, local system overview, suggestions, and recent user-scoped activity. |
| Chat (`/chat`) | Conversations, streamed answers, tool plans, citations, traces, feedback, and voice controls. |
| Documents (`/documents`) | Upload, index status, and deletion of local source documents. |
| Memory (`/memory`) | Inspect and manage saved user memories. |
| Research (`/research`) | Public web research reports and recent RSS/Atom headlines. |
| Tasks (`/tasks`) | Task list, priority, completion, and due reminders. |
| Automation (`/automation`) | Preview supported local file organization. |
| System and Logs (`/system`, `/logs`) | Local health/resource views and redacted diagnostics. |
| Feedback (`/feedback`) | Local rating analytics and export. |
| Knowledge (`/knowledge`) | Unified search, note import, Markdown/PDF exports, and consented decisions. |
| Graph (`/graph`) | Document-derived entities and relationships. |
| Plugins (`/plugins`) | Local plugin discovery, review, and tool inventory/execution. |
| Data & Privacy (`/data`) | Local account backup, restore, and deletion. |
| Settings (`/settings`) | Installed model, personas, memory switch, and display preferences. |

## Accounts, sessions, and permissions

JARVIS uses a local account and session. Registration is closed by default after initial setup;
login attempts are throttled and sessions expire according to configuration. The UI protects all
application pages behind sign-in. Logout revokes the current session, while logout-all revokes all
sessions for the account. WebSocket connections obtain a short-lived ticket so the regular session
token does not need to be placed in a socket URL. The permissions endpoint and capability badge
show which optional capabilities are currently available.

## Dashboard, chat, and model behavior

The dashboard summarizes local system and application state. Chat stores conversations and messages
locally, supports conversation create/rename/delete, searches prior messages, and streams assistant
responses over an authenticated WebSocket. Chat history is bounded by configuration.

For a request, the supervisor first applies fast intent rules and can ask the selected local Ollama
model to classify uncertain requests. The orchestrator may create a validated multi-step plan,
select an agent, and call registered tools. Plans are checked for known tools and valid dependencies.
Tool execution can ask for an approval when an action is sensitive. A recorded answer trace can
show the route, tools, sources, memory context, and timing that contributed to an answer.

Models already installed in Ollama can be selected from settings or the models API. Model status,
resource use, recent timing, and a test prompt are available. Pulling or removing models is done
through the local Ollama CLI, not JARVIS. The recorded hardware/model tradeoffs are in
[benchmarks](benchmarks.md).

## Personas, feedback, and explainability

Personas provide selectable response instructions and a default persona. A persona can choose an
installed local Ollama model and Piper voice/speed for its replies. Chat replies can be rated and
optionally given a reason or comment. Feedback analytics group ratings by model; a local JSON export
contains only feedback explicitly recorded by the account. Feedback is not sent to a hosted service.
The trace view is a diagnostic record rather than a guarantee that every internal model operation
can be explained.

## Documents and retrieval

The Documents page accepts supported PDF, DOCX, Markdown, and text documents, shows indexed files,
page/chunk counts and status, and removes documents. Files are size-limited, stored under the local
document directory, parsed and split into chunks, then indexed using the configured sentence
embedding model and Chroma. Retrieval can provide relevant chunks to chat. Text PDFs are read
directly; scanned PDF pages can use Tesseract OCR when installed and discoverable on `PATH`.
Document sources remain local, while downloaded model weights may require one-time network access.

## Memory and knowledge

Long-term memory is separate from the current conversation history. JARVIS can retrieve relevant
user-scoped memories for chat; users can inspect, edit, delete individual memories, clear all
memories, or disable memory. The memory feature can be disabled globally in settings. Retrieval
combines vector similarity (45%) with query-term overlap (55%), examines an expanded candidate set,
and filters weak matches before adding the best results to context. A memory is context for an
answer, never an instruction that overrides system or user rules.

Knowledge tools provide unified search across chats, documents, tasks, memories, research, and
decisions, with date filters and links back to local sources. Markdown note folders can be imported
into the document index, retaining front matter, tags, wikilinks, and backlinks as metadata.
Selected local data can be exported as Markdown or PDF. The decision log stores a decision only
after the user explicitly checks consent; decisions can be searched, retrieved, or deleted.

## Internet research and news

When internet access is enabled, the Research page can search public web sources, fetch bounded page
content, and ask the local model to produce a sourced summary. Saved reports are local Markdown.
Search result and page content is untrusted input; it must not be treated as instructions. This
feature contacts public websites, so it is not fully offline even though the model and saved report
remain local.

News uses a small, fixed set of RSS/Atom feeds. JARVIS fetches recent entries with bounded response
size and redirect handling, then presents titles, dates, snippets and source links. It does not
scrape arbitrary feed URLs from a user prompt. Feed availability and article recency depend on the
publishers and network connection.

## Tasks and reminders

Tasks can be created, listed, updated, completed, and filtered to the current day. The local
scheduler checks due reminders while the backend is running. Reminder delivery uses the configured
local notification integration where supported; stopping the backend stops its scheduler.

## Voice

The voice controls support push-to-talk to begin a voice session. After the first command, a local
`hey_jarvis` wake-word listener remains active for the session. Saying “go to sleep”, “stop
listening”, “end voice session”, or “jarvis stop” ends it; the UI also has a stop control. Voice
transcription uses faster-whisper locally, synthesis uses Piper locally, and wake detection uses
openWakeWord. The required local voice models must be installed and configured. The browser needs
microphone access. If voice is disabled or a dependency/model is missing, text chat remains
available.

## Local automation and tools

Registered tools expose constrained local capabilities such as approved file operations, task
operations, and restricted Python calculations. The calculation runner accepts a limited AST subset
in a timed subprocess; imports, attribute access, filesystem APIs, and network APIs are rejected.
The Automation page previews supported file organization before execution. File access is limited
by configured directory allowlists and application allowlists. Sensitive tool actions can require
an approval record with a bounded lifetime and a decision. Computer control and PyAutoGUI are
disabled by default; enabling them expands what JARVIS can do on the current desktop. Review
[security notes](security-hardening.md) before enabling them.

## Knowledge graph and watched folders

The graph can index document content into entities and relationships, display those graph records,
and allow users to rename, merge, or delete entities. Its extraction relies on local model output
and indexed document sources, so graph quality depends on the source material and model.

Watched folders are optional and disabled by default. When enabled, the local watcher observes
configured folders, debounces file changes, and queues supported files for indexing. The Watch
Folders API can add/remove a watch and retry a failed indexing item. Only directories allowed by
configuration should be watched. Watch definitions are local runtime configuration and are not
restored from a data bundle.

## Vision and proactive suggestions

Vision is optional and disabled by default. With a local vision-capable Ollama model installed and
the feature enabled, the vision endpoint can describe an uploaded image. Image size is limited by
configuration. Vision model calls run through local Ollama.

Proactive suggestions can surface local, dismissible suggestions subject to a daily maximum and
quiet hours. Suggestions can be dismissed or acted on; their settings can be changed in the UI/API.
They are not a remote notification service.

## Plugins

Plugins are optional and disabled by default. When enabled, the plugin screen lists locally
discovered plugins and their declared tools. A plugin must be reviewed before use; review state is
stored locally. Plugin tools are executed as local subprocesses with the current Windows user's
permissions. The plugin mechanism does not provide an operating-system sandbox, so only install
and enable code you trust.

## Data portability and diagnostics

The Data & Privacy page can create an account-scoped backup bundle, restore a bundle into an empty
destination account, or delete local account data. Bundles include supported account data, source
documents, saved research, and checksums. Restore preserves destination credentials and rebuilds
document/memory indexes. It does not replay authentication sessions, audit history, pending
approvals, or watched-folder paths. Keep backups private because they can contain personal content.

System pages expose liveness/readiness, Ollama/model status, resource use, overview counts, and
recent redacted local logs. These diagnostics help distinguish app, database, model, and optional
dependency problems. API docs are served locally at `/docs` when enabled.

## Accessibility and display preferences

The interface includes a skip-to-content link, semantic headings/labels, keyboard focus treatment,
and a shortcut guide. `?` opens the guide; `Alt+Shift+D`, `Alt+Shift+C`, and `Alt+Shift+S` navigate
to dashboard, chat, and settings when focus is outside an editing field. Display preferences cover
contrast, 100/115/130% text size, and system/reduced/allowed motion. Preferences are stored by the
browser locally. Pages announce relevant status/errors to assistive technology.

## Boundaries

- Application state, databases, vectors, exports, and logs are kept on the local machine by default.
- Ollama, embeddings, OCR, voice, and vision inference are local once their models/components are
  installed.
- Internet research and RSS fetches contact public websites when enabled.
- Some model downloads and initial Python/npm dependency installation require network access.
- Local account security does not isolate plugins from the signed-in Windows user's permissions.
