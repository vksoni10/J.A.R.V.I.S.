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

- Completed through Step 10 (Git tag `step-10`): backend foundation, persistence, authentication,
  local model integration, chat streaming and UI, core algorithms, and request routing.
- Current step: Step 11, planner, tools, and approvals. The first implementation slice adds typed
  plan/tool shapes, cycle and dependency validation, a duplicate-safe registry, path checks, an
  action fingerprint, and persisted approval request/decision endpoints. Tool execution and
-  approval-gated execution is complete and Step 11 is tagged.
- Completed through Step 14 (local voice sessions). Step 12 adds the plan and approval panel to
  chat.
- Later steps must wait for their stated prerequisites. In particular, plugins follow MCP and
  mature security; vision follows resource guarding; full data portability follows completion of
  the data stores.

## Knowledge stack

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

openWakeWord's code is Apache-2.0, but its bundled pre-trained wake-word models are
CC BY-NC-SA 4.0. They have no usage fee and run locally, with noncommercial terms that fit this
personal setup. Review that model license before any commercial or redistributed use.

Voice knowledge needed: browser `MediaRecorder` and microphone permission, multipart uploads,
FastAPI authentication, Whisper transcription and VAD, Piper ONNX voices, and the distinction
between an engine license and a voice model's data license. On this PC, CPU int8 recognition is
the compatibility default; measure it before considering GPU-specific packages, given the 4 GB
RTX 3050 Ti.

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
