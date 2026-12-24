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
- Completed through Step 13 (resource guard); Step 14 is next. Step 12 adds the plan and approval
  panel to chat.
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
