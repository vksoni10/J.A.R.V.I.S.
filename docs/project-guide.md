# JARVIS Project Guide

This is the living map of the project. It records how the current code works, why each build step
exists, and the knowledge needed to change it safely. Keep it aligned with the implementation as
each step is completed.

## Project purpose

JARVIS is a local-first personal assistant. The build plan prioritizes a useful text-chat core,
then adds agents and tools behind explicit safety checks, followed by knowledge, voice, and optional
extended features. The planned work is in `JARVIS Step-by-Step Build Plan.pdf`; extended feature
requirements and threats are in `JARVIS Extended Features Design.pdf`.

## Current build position

- Steps 1–32 are complete on the `v1` branch; previous implementation steps were committed and
  tagged as they finished.
- Step 25 adds user personas, feedback analytics and trace inspection. Step 26 adds Markdown/PDF
  exports, note import, unified search and consented decisions. Step 27 adds watched folders and a
  document-grounded knowledge graph. Step 28 adds on-demand local vision, connectivity status and
  bounded rule-based suggestions.
- The local document API accepts PDF, DOCX, TXT and Markdown, extracts text and page numbers,
  embeds heading-aware chunks locally and stores them in per-user Chroma namespaces. Step 17 adds
  hybrid retrieval; Step 18 adds the browser library; Step 19 adds user-approved memories.
- Step 29 adds reviewed local MCP plugins and account data portability. Step 30 adds accessibility;
  Step 31 records security hardening in `docs/security-hardening.md`. Step 32 records local
  evaluations and model benchmarks in `docs/benchmarks.md`. Step 33 completes the personal-use
  documentation set; see `docs/README.md` for the entry point and coverage map.

## Knowledge stack

### Step 25: personas, feedback and explainability

Per-user persona profiles select a style prompt, installed Ollama model, and optional installed
Piper voice and speed. The selected profile applies to the next chat turn and is stored with its
answer trace. The chat screen can switch personas and open a trace showing model, persona, route,
agents, tools, timing, document chunk references, and memory count. Feedback has per-answer rating
controls, account-scoped analytics, and an explicit JSON dataset download capped at 5,000 rated
examples. The trace avoids copying private document or memory contents.

Knowledge needed for this step: SQLAlchemy/Alembic schema changes and account-scoped queries,
FastAPI request validation, local Ollama and Piper service integration, trace metadata design,
React state and API wiring, accessible feedback controls, and browser JSON downloads. Persona
instructions are response-style preferences; they do not change tool permissions or system rules.

### Step 26: export, note import, unified search and decisions

The authenticated Knowledge screen offers Markdown and PDF exports with selectable data scopes and
date limits. Export generation excludes credentials and prompts and checks stored paths remain
inside each user's local data folder. A folder selection imports UTF-8 Markdown notes through the
existing parser, chunker, embedding service and path-safe storage. YAML front matter, tags, Obsidian
wikilinks and derived backlinks are preserved as document and vector metadata. Unified search
combines chat FTS5, document vector retrieval, and local lexical matching for tasks, memories,
research files and consented decisions, then merges source ranks and applies a small recency boost.
Memories and decisions are omitted when the account disables long-term memory. Decision records
require explicit consent and remain account-scoped.

Knowledge needed for this step: multipart folder uploads, YAML front matter, safe path handling,
SQLite FTS5, Chroma vector search, reciprocal-rank fusion, UTC date filtering, SQLAlchemy migrations,
ReportLab PDF layout, browser Blob downloads, and consent-aware storage.

### Python backend

- Python 3.12, FastAPI, Pydantic Settings, and async SQLAlchemy.
- SQLite with Alembic migrations; repositories own database operations.
- Ollama provides local model inference. `ModelManager` wraps model selection and chat;
  structured output validates model-produced data before application code uses it.
- LangGraph runs the request routing state machine. `Supervisor` classifies intent; `AgentRegistry`
  resolves an intent to an available agent or an honest capability notice.
- Pytest, Ruff, and mypy are the backend check tools.

### React frontend

- React 19, Vite, React Router, and CSS/Tailwind utilities.
- REST handles ordinary API operations; an authenticated WebSocket carries streamed chat events.
- Vitest, Testing Library, ESLint, and axe checks cover behavior and accessibility.

### Safety and data flow

- Authentication identifies the account; authorization checks the account role and requested
  permission. New tools must check permission in application code before execution.
- Treat model output and user-provided content as untrusted input. Validate tool arguments, resolve
  filesystem paths against configured allowlists, and require approval for sensitive actions.
- An approval must bind to the exact action, expire, survive restart, and fail closed if the action
  changes. Do not use model text or persona prompts as security controls.
- Keep each response trace grounded in actual execution: agents, tools and outcomes, model, and
  timing. Avoid storing secrets or full private documents in traces.

## Architecture map

- `backend/app/main.py`: application construction, middleware, lifespan, and service wiring.
- `backend/app/api/`: HTTP and WebSocket endpoints.
- `backend/app/rag/document_parser.py`: validated text extraction and optional scanned-PDF OCR.
- `backend/app/services/document_service.py`: per-user file, chunk, embedding and delete workflow.
- `backend/app/rag/vector_store.py`: persistent local Chroma collection.
- `backend/app/services/`: user-facing operations composed from repositories and model services.
- `backend/app/database/`: SQLAlchemy models, schemas, migrations helpers, and repositories.
- `backend/app/agents/`: route state, supervisor, LangGraph orchestrator, retries, and checkpointing.
- `backend/app/llm/`: Ollama client, model manager, prompts, and structured output.
- `backend/app/security/`: authentication tokens, validation, throttling, and authorization.
- `backend/app/algorithms/`: independently tested structures, including dependency graph and queue.
- `frontend/src/`: application routes, components, state, hooks, and API/WebSocket clients.
- `backend/tests/` and `frontend/src/**/*.test.*`: automated behavior checks.
- `docs/benchmarks.md`: measured model and routing results; distinguish measurements from targets.

## Build notes

### Step 11: planner, tools, and approvals

The route graph currently classifies requests and has a placeholder planner node. Step 11 replaces
that placeholder with validated plans and a small tool execution path. The planner's dependency
graph must reject cycles and only schedule ready steps. Tool arguments are validated against typed
schemas. Sensitive actions pause for a persisted, expiring approval bound to a hash of the exact
action; execution recomputes and checks that hash. File operations must resolve paths safely and
stay inside configured allowed directories. Record what was actually called and its outcome for
the answer trace. Step 12 adds the UI for observing and approving plans.

### Step 13: resource guard

`ResourceGuard` reads physical memory through psutil. Before each model request,
`ModelManager` estimates the model's runtime footprint from its installed size plus a 25 percent
overhead and 512 MiB reserve. Loads that exceed available RAM fail with a clear resource-limit
error; high usage is reported by the authenticated `/api/system/resources` endpoint and shown in
the chat UI. Ollama receives a keep-alive duration derived from the configured idle-unload minutes.

### Step 14: local voice backend

The browser records microphone input only after the user presses **Speak to JARVIS**. The
authenticated `/api/voice/transcribe` endpoint passes that recording to faster-whisper on the
local CPU, with its built-in VAD filter, and puts the recognized text into the existing chat
WebSocket path. **Read last reply** sends text to the local Piper command and plays the returned
WAV. Neither feature calls a hosted speech API. Model inference is lazy, so voice dependencies
and models do not affect app startup when voice is unused.

Install `faster-whisper`, `piper-tts`, `python-multipart`, and `openwakeword` from
`backend/requirements.txt`. PyAV is pinned below 19 because faster-whisper 1.2.1 passes an argument
that PyAV 19 removed.
Whisper's `base` model is fetched into the local Hugging Face cache on first use if absent; later
transcription runs locally. Download the suggested English voice with
`..\.venv\Scripts\python.exe -m piper_tts.download_voices en_US-ljspeech-medium --download-dir ..\models\voice`
from `backend`; its upstream list describes this voice as public domain. Piper needs the `.onnx`
and matching `.onnx.json` file together. Set `VOICE_MODEL_PATH=models/voice/en_US-ljspeech-medium.onnx`
in `backend/.env`. Voice files are separate from the Python package and each has a `MODEL_CARD`.
Piper's engine is GPL-3.0-or-later; check the voice terms before redistributing the application.
For this personal, local setup, the software and model downloads have no usage fee. The first
push-to-talk command starts a browser-visible voice session. During that session, the browser
sends 80 ms PCM frames over an authenticated local WebSocket to openWakeWord and listens for
“Hey JARVIS”; detected commands are transcribed locally and sent through the same chat WebSocket.
The spoken command “go to sleep, JARVIS” or the **Stop listening** button ends the session and
closes microphone tracks. Complete sentences are queued to local Piper while chat text is still
streaming; a new wake phrase interrupts playback and cancels the current turn. The wake listener is
not started until the user starts the session.

Before the first voice session, install the bundled Hey JARVIS model files with this command from
`backend`:

```powershell
..\.venv\Scripts\python.exe -c "from openwakeword.utils import download_models; download_models(model_names=['hey_jarvis'])"
```

Voice knowledge needed: browser `MediaRecorder` and microphone permission, multipart uploads,
FastAPI authentication, Whisper transcription and VAD, Piper ONNX voices, and the difference
between runtime code and model weights. On this PC, CPU int8 recognition is the compatibility
default; measure it before considering GPU-specific packages, given the 4 GB RTX 3050 Ti.

### Step 15: local voice frontend

The chat voice panel starts with a deliberate push-to-talk microphone capture. Once that first
command is accepted, the browser keeps a microphone stream open for local Hey JARVIS detection
until the user says “go to sleep, JARVIS” (or another supported stop phrase) or presses **Stop
listening**. The browser requests echo cancellation, noise suppression, and automatic gain control.
The **Push to talk** button remains available during the session when wake-word detection is
unreliable. Detected commands use the existing authenticated transcription and chat paths.

The panel shows the recognized transcript and session state. Local Piper playback has mute, pause,
stop, repeat, installed voice and language selectors, and a speed control. Complete streamed
sentences are synthesized locally while a reply is arriving; the local waveform follows playback.
Saying “Hey JARVIS” during playback stops speech and cancels the current chat turn. Voice choices
are discovered from paired `.onnx` and `.onnx.json` files beside the configured voice model.

Knowledge needed for this step: React state and effects, browser microphone track lifetimes,
`MediaRecorder`, Web Audio playback and analysers, authenticated REST and WebSocket requests,
and how the UI maps local Piper voices and speed to synthesis parameters. The controls do not
change chat transport or require a hosted service.

### Step 16: RAG ingestion

`POST /api/documents` accepts PDF, DOCX, TXT and Markdown files for the authenticated user.
Uploads are size-limited, extension-checked, stored under a generated per-user path, and assigned
a SHA-256 duplicate key. The parser extracts PDF text page by page, preserves DOCX heading context,
and cleans text without executing document content. Empty PDF pages use local Tesseract OCR when
the Tesseract executable is installed. Text is split into overlapping chunks with heading and page
metadata, embedded with `sentence-transformers/all-MiniLM-L6-v2` on CPU, and persisted in a local
Chroma collection. SQLite owns source metadata; vector metadata scopes every chunk by user and
document. Chroma telemetry is disabled. `GET /api/documents` lists only the caller's files.
`DELETE /api/documents/{id}` removes that user's vectors, stored file and metadata row.

The model and package setup may download dependencies and the embedding model once. After they are
present locally, parsing, embeddings, vectors and document storage run on this PC without a hosted
service. Chroma and MiniLM are Apache-2.0; pypdf is BSD-3-Clause, python-docx and the text splitter
are MIT, and pypdfium2 uses BSD-3-Clause/Apache-2.0 components. Tesseract is a separate free local
program required only for scanned pages. Retrieved chunks now ground chat answers, with citation
metadata persisted alongside assistant messages and source filenames and pages shown in chat.
Browser document management remains Step 18.

### Step 17: hybrid document retrieval

Document queries are embedded locally and retrieve an expanded set of user-scoped Chroma candidates.
The service reranks each candidate with 65% semantic similarity and 35% query-term overlap, then
returns the highest-ranked source chunks with filename, page, heading, and score metadata. Chat uses
those chunks as untrusted evidence and persists citation metadata with the answer. This keeps the
retrieval model local and helps exact terms complement semantic matches.

Knowledge needed: vector distances, lexical token overlap, score normalization, candidate recall,
hybrid ranking, source attribution, and evaluating retrieval without confusing a small test set with
general quality.

### Step 18: document library

The authenticated React application includes a protected `/documents` screen. It uploads the four
supported local document types, lists indexed document page and chunk counts, and deletes a source
through the existing authenticated document API. The screen surfaces server errors and refreshes
the list after successful changes; it does not duplicate document parsing or indexing logic.

From the repository root, install the Python additions and update the SQLite schema with:

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe scripts\migrate.py
.\.venv\Scripts\python.exe -c "from huggingface_hub import snapshot_download; snapshot_download('sentence-transformers/all-MiniLM-L6-v2', cache_dir='data/models/huggingface/hub')"
winget install -e --id UB-Mannheim.TesseractOCR
```

The last command installs Tesseract for scanned-page OCR; text-based PDFs do not need it.

Knowledge needed for this step: multipart upload validation, safe generated file paths, PDF and
DOCX parsing, OCR, heading-aware chunking, sentence embeddings, persistent vector metadata, and
compensating cleanup across SQLite, Chroma and the filesystem. Embedding inference defaults to CPU
to keep VRAM use away from the 4 GB GPU; model loading is lazy so startup does not load PyTorch.

### Step 19: consented long-term memory

Memory facts are stored per user in SQLite and embedded into a separate per-user Chroma collection.
Chat retrieves relevant memories with the existing local MiniLM model only while memory is enabled.
A user can explicitly say “remember that …” or “remember: …” to save a fact; documents and retrieved
excerpts never create memories. The authenticated memory API and protected screen provide list,
edit, delete, clear-all and enable controls; deletions remove corresponding vectors. Older chat turns
are retained as a bounded extractive rolling summary without an extra model call. Memory context is
marked as user-approved context, and document excerpts are explicitly treated as untrusted data.

### Step 20: internet research

The protected research endpoint uses free `ddgs` search, validates result URLs and redirects against
DNS-resolved public IPs, checks robots.txt, and fetches at most 1 MB of HTML or plain text per page.
It extracts bounded text, caches fetched pages for five minutes, and asks the local Ollama model to
synthesize a cited report. Reports are saved under the configured local export directory, partitioned
by user. Search/fetch failures return a clear service error when offline; `ENABLE_INTERNET=false`
disables the endpoint. Web content is treated as untrusted data in the synthesis prompt.

The authenticated `GET /api/research/news` route reads two configured public RSS feeds and caches
the merged entries for five minutes. RSS and Atom XML parsing is bounded to 1 MB per feed and 30
entries per source. Feed requests pin validated public DNS addresses and revalidate every redirect;
article links are checked before they are shown. The Research page displays each story's source,
publication date, summary and link. No additional package or hosted service is required.

### Step 21: local MCP tool bridge

The existing allowlisted tool registry is exposed through the MCP Python SDK over an in-process
memory transport; it opens no listening port and starts no external process. The authenticated
`GET /api/agents/tools` discovers the MCP tool catalog. Existing tool execution still validates
account permission, typed arguments and sensitive-action approval before MCP invocation, then writes
the existing audit log after success. MCP discovery and invocation have a 10-second timeout. This
keeps current path guards and approvals as the authority while moving calls through MCP.

### Step 22: productivity

Tasks, priorities, due times and one-shot reminder delivery state are stored per user in SQLite.
An APScheduler interval job scans persisted due reminders on startup and every 15 seconds; failed
desktop notifications remain pending for retry. Plyer displays notifications locally. The
authenticated task API and protected Tasks page create tasks, list priority-ordered work, complete
items and show a daily summary. Chat and voice task-intent turns receive the current summary from
the task database. The scheduler is disabled in tests; the database remains the source of truth.

### Step 23: coding and computer automation

The Automation page previews an extension-based Downloads organization plan; the write tool
revalidates each source and destination against configured allowed directories, and the exact preview
is bound to the existing one-time approval hash. Tool execution is routed through MCP and audited.
The Python calculation runner uses a strict AST subset in a timed isolated subprocess; imports,
attribute access, filesystem APIs and network APIs are rejected. GUI automation remains disabled by
default; no PyAutoGUI dependency is installed.

### Step 24: HUD dashboard and system monitor

The authenticated dashboard polls live host CPU, RAM and disk use, database and Ollama health for
the local administrator, and shows each signed-in user's own recent answer traces. The monitor
charts completed answer latency and shows in-memory model timing summaries to the administrator.
`/api/system/overview` uses the existing local services; trace queries are scoped through the user's
chat sessions and omit message text. The Logs page
reads a bounded tail of the existing rotating JSON log and only returns redacted message fields;
system telemetry and logs require the system-info permission. Settings exposes the selected local
Ollama model to administrators and the signed-in user's memory enable switch. Display settings
already support reduced motion, high contrast and text scaling; the HUD animation follows the
reduced-motion preference. Gauges and charts use CSS and SVG, so no chart or animation dependency
was added.

Knowledge needed for this step: FastAPI authentication and role permissions, SQLAlchemy joins for
user-scoped traces, psutil host metrics, bounded/redacted log reading, React polling and cleanup,
SVG chart geometry, CSS conic gradients, and reduced-motion preferences.

### Step 28: local vision, offline status and proactive suggestions

The authenticated `/api/vision/ask` endpoint accepts bounded PNG, JPEG, WEBP and GIF uploads,
checks dimensions, re-encodes them to strip EXIF metadata, and sends the image to the configured
Ollama model only when Ollama advertises the `vision` capability. Image contents are treated as
untrusted prompt input. If the installed model has no vision capability, local Tesseract OCR is
used for text extraction when available; otherwise the API returns the exact local `ollama pull`
command for the configured model. Vision is disabled by default (`ENABLE_VISION=false`), uses the
existing RAM preflight and configured idle unload timeout, and never uploads image data to a
third-party service. The configured default is `gemma3:4b`; capability is checked against the local
Ollama `/api/show` response.

`/api/system/capabilities` reports Ollama, chat-model, vision-model and OCR availability. If
`ENABLE_INTERNET=true`, it makes a cached 1.5-second reachability probe against `ollama.com` and
`pypi.org`; only HEAD requests are sent and no user data is included. With internet disabled the
probe is skipped. The app header displays online/offline and vision readiness.

Suggestions are stored in SQLite, scoped to the signed-in user and deduplicated. Triggers are due
or overdue tasks (evaluated on inbox refresh), daily task summary, completed local research report,
and completed watched-folder indexing. `ENABLE_PROACTIVE_SUGGESTIONS`, per-user inbox switch and
type list apply before creation. `MAX_SUGGESTIONS_PER_DAY` and `SUGGESTION_QUIET_HOURS` bound
delivery. Items have `new`, `seen`, `dismissed` or `acted` states; the UI records user action and
never executes a suggestion automatically. Migration `0011` creates the suggestion table.

Knowledge needed: Ollama multimodal payloads and model capability metadata, Pillow validation and
metadata removal, Tesseract OCR, FastAPI multipart uploads, resource preflight, SQLAlchemy and
Alembic, UTC quiet-hour checks, cached HTTP probes, and React polling/forms.

From the repository root, install the optional free local model, migrate, and run the checks:

```powershell
ollama pull gemma3:4b
..\.venv\Scripts\python.exe scripts\migrate.py
cd backend
..\.venv\Scripts\python.exe -m pytest -q
..\.venv\Scripts\python.exe -m ruff check app tests
..\.venv\Scripts\python.exe -m ruff format --check app tests
..\.venv\Scripts\python.exe -m mypy app
cd ..\frontend
npm run lint
npm test
npm run build
```

### Step 29: plugin system and data portability

Plugins are discovered only under `backend/plugins/<name>/manifest.json` and stay disabled unless
`ENABLE_PLUGINS=true` is set. Each manifest declares a local command, an entry file and its SHA-256,
tool names, requested JARVIS permissions, and a minimum app version. The admin reviews the exact
manifest and permission set; JARVIS stores both the entry checksum and manifest hash, so changing
either forces a new review. Each invocation starts a separate stdio MCP process, checks that its
runtime tools match the manifest, applies the user role and granted permission checks, and requires
the normal one-time exact-action approval. Calls are namespaced and audited. Plugin output is
untrusted and bounded. This is JARVIS permission mediation, not an operating-system sandbox; plugins
run as the current Windows user and must be trusted.

The authenticated Data & Privacy screen requires password re-entry to download a ZIP or delete an
account. The ZIP contains user-scoped table JSON, original indexed documents, saved research files,
and a manifest with SHA-256 checksums. It excludes password hashes, session-token hashes and raw
Chroma files; `reindex-instructions.json` explains how to rebuild vectors from exported sources.
Deletion removes the user's SQLite rows (including traces, feedback, graph and watch metadata),
Chroma entries, indexed files and saved research folder, then returns counts for remaining rows,
files and vectors. By default, one anonymous `account_deleted` audit record remains; the user can
request its removal too. Backups outside JARVIS are outside this deletion operation. The ZIP is
currently unencrypted and is generated in memory for the authenticated download.

Knowledge needed: Pydantic manifest validation, SHA-256 checksums, stdio MCP lifecycle, process
environment and trust boundaries, per-tool authorization and action-bound approvals, SQLAlchemy
foreign-key cascades, Chroma account filters, safe path cleanup, ZIP/JSON packaging, and React
re-authentication and confirmation flows.

To enable reviewed plugins, add `ENABLE_PLUGINS=true` to `backend/.env`, restart the backend, and
install a trusted manifest under the ignored local `backend/plugins` directory. The plugin manager
supports listing, permission review, enable/disable, tool discovery and approval-gated execution.
The minimum manifest shape is:

```json
{
  "name": "local_demo",
  "version": "1.0.0",
  "description": "A short plugin description",
  "tools": [{"name": "read_demo", "description": "Read local demo data", "permission": "read_documents"}],
  "requested_permissions": ["read_documents"],
  "command": ["python", "server.py"],
  "entry": "server.py",
  "checksum": "lowercase SHA-256 of server.py",
  "min_app_version": "0.1.0"
}
```

Calculate the entry checksum from the repository root with
`(Get-FileHash backend\plugins\local_demo\server.py -Algorithm SHA256).Hash.ToLower()`. Do not
install untrusted plugin code: the separate process is not an OS sandbox.
Run the migration and checks from the repository root:

```powershell
..\.venv\Scripts\python.exe scripts\migrate.py
cd backend
..\.venv\Scripts\python.exe -m pytest -q
..\.venv\Scripts\ruff.exe check app tests
..\.venv\Scripts\ruff.exe format --check app tests
..\.venv\Scripts\python.exe -m mypy app
cd ..\frontend
npm run lint
npm test
npm run build
```

### Step 30: accessibility audit and keyboard support

The application retains a first-focus skip link, semantic banner/navigation/main landmarks, visible
three-pixel focus outlines, named form controls, and live status regions. Display settings let each
user select system or reduced motion, high contrast, and 100%, 115%, or 130% text; the OS reduced
motion preference is honored when motion is set to follow the device. The new Keyboard shortcuts
button and `?` key open a named dialog; Escape closes it and returns focus. Signed-in users can use
Alt+Shift+D, Alt+Shift+C, and Alt+Shift+S for Dashboard, Chat, and Settings. Those shortcuts are
ignored while a form field is being edited.

Vitest and axe checks cover login/registration error states, empty and streaming chat, and the
dashboard, system monitor, settings, logs, feedback, knowledge, and graph pages. Palette tests read
the CSS variables directly and calculate WCAG contrast ratios: 4.5:1 for normal text and 3:1 for
high-contrast controls and focus indicators. Automated axe checks cannot replace a physical
keyboard and screen-reader walkthrough; verify skip navigation, dialog focus/escape, display
preferences, voice transcript, streaming status, and approval prompts with the screen reader used
on the target PC before calling the manual audit complete.

Knowledge needed: semantic HTML landmarks, accessible names and live regions, focus order and
restoration, keyboard event handling, WCAG 2.2 AA contrast ratios, reduced-motion media queries,
React Testing Library, axe-core, and the limits of accessibility checks in jsdom.

Run the complete checks from the repository root:

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest -q
..\.venv\Scripts\ruff.exe check app tests
..\.venv\Scripts\ruff.exe format --check app tests
..\.venv\Scripts\python.exe -m mypy app
cd ..\frontend
npm run lint
npm test
npm run build
```

### Step 31: security hardening

Step 31 attacks the implemented trust boundaries with local adversarial tests. Coverage includes
prompt injection in retrieved notes, research pages and images; one-time action approval; URL and
redirect SSRF checks; path traversal; watched-folder allowlists; plugin grant narrowing; re-auth for
export and typed account deletion; deletion residue; and secret redaction. The full threat-by-threat
evidence and accepted limits are in [security-hardening.md](security-hardening.md).

Knowledge needed: prompt injection boundaries, FastAPI dependency and account scoping, DNS/IP
validation, redirect handling, path canonicalization and symlink checks, exact-action hashes, plugin
manifest checksums, export manifests, SHA-256 integrity, secret redaction, and the distinction
between source-data export and validated restore with local index rebuilds.

Research requests connect to a pinned public IP that passed DNS validation while HTTPS continues to
verify the original hostname. Each redirect gets checked and pinned again. This uses the httpcore
network-backend hook wrapped by httpx, so review it when updating those dependencies. Plugin
subprocesses also run with the current Windows user's OS permissions and are not OS-sandboxed. The
reported parse5 denial-of-service
advisory was fixed by updating the frontend test-only jsdom dependency to 31.3.0; `npm audit` now
reports zero vulnerabilities. The Python advisory service did not complete its scan in this
environment, so no clean pip-audit result is claimed.

The full export can be restored through Data & privacy into an empty account. Restore re-checks the
archive manifest and checksums before writing data, keeps the destination account's credentials and
permissions, remaps record IDs, and rebuilds document and memory indexes with local services. It
rejects non-empty accounts. Watched-folder paths and pending action approvals are intentionally
excluded because paths are machine-specific and approvals must never be replayed from a backup.

### Step 32: evaluation and benchmarks

Repeatable local scripts now cover hybrid routing, model speed and structured intent output, tool
selection, document retrieval, memory retrieval, graph extraction and vision. The capability script
uses synthetic retrieval data, validates proposed tools without running them, and creates synthetic
image inputs. The benchmark records disk size, model load time, median first token, token throughput,
and Ollama's host RAM/VRAM allocation after warm-up.

On the recorded 16 GB / RTX 3050 Ti 4 GB machine, `qwen2.5:3b` stays the configured default because
it measured 79.6 tokens/s, a 50 ms median first token, no host model allocation, and 100% on the
small tool-selection and graph-relation checks. `qwen3:4b` earned 95% on held-out routing, compared
with 82% for Qwen 2.5, but took 1,292 ms per model call and used 1.20 GB host RAM. Gemma 3 4B
remains configured for vision and answered all four generated color-image checks correctly. These
feature sets are small and do not support broad quality claims; [benchmarks.md](benchmarks.md) has
the exact results and limitations.

Knowledge needed: evaluation-set separation, accuracy and recall, mean reciprocal rank, latency,
local model allocation, synthetic evaluation fixtures, and tradeoffs between answer quality, speed,
and available RAM/VRAM.

From the repository root, reproduce the local measurements with Ollama running:

```powershell
.\.venv\Scripts\python.exe scripts\benchmark_llm.py --models qwen2.5:3b qwen3:4b gemma3:4b --runs 2
.\.venv\Scripts\python.exe scripts\eval_routing.py --models qwen2.5:3b qwen3:4b gemma3:4b --mode hybrid
.\.venv\Scripts\python.exe scripts\eval_capabilities.py --models qwen2.5:3b qwen3:4b gemma3:4b
```

### Step 33: complete personal-use documentation

The root README now points to a documentation set covering installation and local startup,
architecture and data flow, every application feature, configuration, HTTP and WebSocket routes,
development checks, troubleshooting, security boundaries, and measured benchmarks. This project
guide remains the chronological build record and knowledge map. Demo scenarios and license or
publishing instructions are omitted because this checkout is for personal use. Documentation should
track current code and `.env.example`; route schemas in the local `/docs` page remain authoritative
for exact request and response fields.

Knowledge needed: Markdown and link maintenance, keeping operational instructions consistent with
PowerShell commands and source defaults, tracing frontend features to API/service implementations,
and distinguishing local processing from network-dependent research and dependency downloads.

## Local development checks

From the repository root, run backend checks with:

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest -q
..\.venv\Scripts\ruff.exe check app tests
..\.venv\Scripts\ruff.exe format --check app tests
..\.venv\Scripts\python.exe -m mypy app
cd ..
```

Run frontend checks with:

```powershell
cd frontend
npm run lint
npm test
npm run build
cd ..
```

For every build step, fix failures within that step, rerun the relevant checks, then commit and tag
the completed step as described in the build plan.

## Glossary

- **Agent**: a capability selected to handle a request.
- **Supervisor**: intent classifier and route decision maker.
- **Plan**: validated steps and dependencies proposed for a multi-step request.
- **Tool**: a registered operation with a typed input schema and permission requirement.
- **Approval**: user authorization for one exact, time-limited sensitive action.
- **Trace**: a record of the agents, tools, sources, and timing that produced a response.
- **RAG**: retrieval-augmented generation over the user's indexed documents.
- **MCP**: Model Context Protocol, the planned standard interface for tool servers.
