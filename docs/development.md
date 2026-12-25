# Development and local operations

These commands assume Windows PowerShell and an existing checkout on the `v1` branch. JARVIS's
application is the backend and frontend plus local services such as Ollama; Python/Node tests run
without publishing or contacting a hosted JARVIS service.

## Install, migrate, and start

Follow [installation](installation.md) for first-time setup. For an existing checkout, from the
repository root:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements-dev.txt
Set-Location frontend
npm ci
Set-Location ..
python scripts\migrate.py
```

Start the backend in one terminal:

```powershell
.\.venv\Scripts\Activate.ps1
Set-Location backend
uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

Start Vite in another:

```powershell
Set-Location frontend
npm run dev -- --host 127.0.0.1
```

Open `http://127.0.0.1:5173`; readiness is at `http://127.0.0.1:8000/health/ready`.

## Check commands

Run these when changing application code. The documentation-only Step 33 does not require a test
run.

Backend from `backend`:

```powershell
..\.venv\Scripts\python.exe -m pytest -q
..\.venv\Scripts\ruff.exe check app tests
..\.venv\Scripts\ruff.exe format --check app tests
..\.venv\Scripts\python.exe -m mypy app
```

Frontend from `frontend`:

```powershell
npm run lint
npm test
npm run build
npm audit
```

To apply a pending database migration, run from the repository root:

```powershell
python scripts\migrate.py
```

## Local state and backup

The default SQLite database, Chroma vectors, source documents, exports, and local model caches are
under `data/`; local backend logs are under `backend/logs/`. These are runtime data, not source code.
Do not delete them as a troubleshooting shortcut. Use Data & Privacy for supported account backup,
restore, and deletion. A bundle does not include sessions, approval/audit history, or watched-folder
paths; keep a separate copy of any important configuration and `.env` (securely). Ollama model
weights are managed by Ollama and are not in the account bundle.

## Troubleshooting

| Symptom | Check and recovery |
| --- | --- |
| Frontend cannot reach API | Confirm backend is running on port 8000, use `127.0.0.1` consistently, and check `ALLOWED_ORIGINS`. |
| `/health/ready` reports database/schema issue | From repo root run `python scripts\migrate.py`; inspect backend logs for file permission or database path errors. |
| Chat says Ollama unavailable | Start Ollama with `ollama serve`, check `OLLAMA_BASE_URL`, then run `ollama list`. |
| Model missing | Pull the exact configured model, e.g. `ollama pull qwen2.5:3b`, and retry. |
| First document indexing is slow or unavailable | Confirm the configured embedding model has been downloaded into its cache and check local disk/RAM. |
| Scanned PDF OCR unavailable | Install Tesseract, ensure `tesseract --version` succeeds in the same terminal/environment that starts the backend, then restart it. Text PDFs do not need Tesseract. |
| Voice control unavailable | Check `/api/voice/status`, microphone permission, local Whisper/Piper model paths, and availability of the openWakeWord model. Text chat remains available. |
| RSS or web research fails | Check internet access and `ENABLE_INTERNET`; feed/source availability depends on external publishers. |
| Vision request fails | Confirm `ENABLE_VISION=true`, `VISION_MODEL` is installed in Ollama, and uploaded image is within `MAX_IMAGE_MB`. |
| Watched folder does not index | Confirm watcher is enabled, its path is configured/allowed, and inspect status/logs before retrying. |
| Plugin action fails or is unexpectedly powerful | Disable plugins and inspect the plugin source/review; plugins execute with the current Windows user's permissions. |

## Code map

- `backend/app/api/`: HTTP/WebSocket endpoints and validation.
- `backend/app/agents/`: routing, planning, orchestration, and checkpoints.
- `backend/app/services/`: chat, document, task, graph, watcher, plugin, portability, and suggestion
  workflows.
- `backend/app/database/`: SQLAlchemy models, repositories, schemas, and migrations.
- `backend/app/llm/`: Ollama client/model manager and structured chat types.
- `backend/app/rag/`, `backend/app/internet/`, `backend/app/voice/`: retrieval, web/RSS, and local
  audio components.
- `backend/app/security/`: authentication, permissions, approvals, path guards, rate limits, and
  WebSocket tickets.
- `frontend/src/pages/`: routed pages; `components/` contains shared UI and chat controls;
  `services/` owns API and socket clients.
- `scripts/`: migration, evaluation, benchmark, and local setup utilities.
