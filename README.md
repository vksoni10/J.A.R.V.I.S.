# JARVIS

JARVIS (Just A Rather Very Intelligent System) is a local-first personal AI assistant. The browser
interface, backend, account data, vector indexes, voice processing, and Ollama inference run on the
personal computer. Public web research and RSS news use the internet when enabled.

## Documentation

Start at [the complete documentation index](docs/README.md). It covers Windows setup, architecture,
all current features, every environment setting, HTTP/WebSocket APIs, development and recovery,
security boundaries, local benchmarks, and the knowledge needed to work on the codebase. The
[project guide](docs/project-guide.md) also keeps the chronological build and technology-stack
record. Demo scenarios and licensing/publishing instructions are intentionally omitted for this
personal-use project.

## Quick start

Requirements and full setup are in [docs/installation.md](docs/installation.md). In brief, install
Python 3.12, Node.js LTS, Ollama and the required local model; install backend/frontend dependencies,
copy `backend/.env.example` to `backend/.env`, and run migrations. Start the backend and frontend
from separate PowerShell windows:

```powershell
# Backend, from repository root
.\.venv\Scripts\Activate.ps1
Set-Location backend
uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

```powershell
# Frontend, from repository root in another terminal
Set-Location frontend
npm run dev -- --host 127.0.0.1
```

Open `http://127.0.0.1:5173`. Backend readiness is at `http://127.0.0.1:8000/health/ready`.
Optional voice, OCR, vision, watched-folder, and plugin setup is documented in the linked guides.

## Project status

The project is on the `v1` branch. Implementation Steps 1–32 are complete. Step 33 completes the
end-to-end personal-use documentation set. The local default chat model is `qwen2.5:3b`; see
[benchmarks](docs/benchmarks.md) for the measured local model profile and its limits.

## Development checks

Commands for backend/frontend tests, linting, type checking, builds, migrations, and troubleshooting
are in [docs/development.md](docs/development.md). No demo flow or publication/license procedure is
part of this personal-use documentation.
