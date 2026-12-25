# Install and run JARVIS on Windows

## Requirements

- Windows 10/11 and PowerShell.
- Python 3.12, Git, and Node.js LTS.
- Ollama for local chat and optional local vision models.
- The repository's `.venv` dependencies and frontend npm dependencies.
- Optional voice: a Piper voice model, a faster-whisper model, and the installed openWakeWord
  `hey_jarvis` model. Optional scanned-PDF OCR: Tesseract on `PATH`.

JARVIS was measured on 16 GB RAM and an RTX 3050 Ti Laptop GPU with 4 GB VRAM. See
[benchmarks](benchmarks.md) before selecting a different model.

## First-time setup

From the repository root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r backend\requirements-dev.txt
```

The development requirements include the runtime packages plus pytest, Ruff, mypy, and local
commit-hook tooling. For a runtime-only environment, `backend\requirements.txt` contains the
application dependencies.

Install Node.js LTS, then:

```powershell
cd frontend
npm ci
cd ..
```

Install and start Ollama, then pull the default chat model:

```powershell
ollama pull qwen2.5:3b
ollama list
```

For local vision, pull the configured vision model separately:

```powershell
ollama pull gemma3:4b
```

Copy `backend/.env.example` to `backend/.env` and adjust only the settings needed. `.env` is local
configuration and must not be committed. Apply the database schema:

```powershell
python scripts\migrate.py
```

## Start the application

Use two PowerShell windows from the repository root.

Backend:

```powershell
.\.venv\Scripts\Activate.ps1
cd backend
uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

Frontend:

```powershell
cd frontend
npm run dev -- --host 127.0.0.1
```

Open `http://127.0.0.1:5173`. Use this exact host because CORS and the Vite proxy are configured for
local origins. On first use, register the local account if registration is open; after creating the
owner account, leave `ALLOW_REGISTRATION=false`.

Check backend readiness at `http://127.0.0.1:8000/health/ready`. The backend logs whether SQLite
and Ollama are reachable. Ollama can be started separately with `ollama serve` if it is not running.

## Optional components

- **Document embeddings:** the `all-MiniLM-L6-v2` model is loaded from the configured local cache.
  Download/cache it once using the Step 16 instructions in [project-guide](project-guide.md); it is
  then used locally.
- **Voice:** install the direct Python dependencies already listed in `backend/requirements.txt`,
  obtain the desired free local Piper voice model, and set `VOICE_MODEL_PATH`. Speech recognition
  uses faster-whisper and may download its model on first setup; later inference is local. The
  browser may need microphone permission.
- **OCR:** install Tesseract separately and ensure `tesseract --version` works in the backend
  terminal. Scanned PDFs need OCR; text PDFs do not.
- **Watch folders:** set `ENABLE_WATCH_FOLDERS=true`, configure `WATCHED_DIRECTORIES`, then add a
  folder from the graph screen. Folder paths are not automatically restored from a backup.
- **Vision:** set `ENABLE_VISION=true` after pulling `VISION_MODEL`; the default is disabled.
- **Plugins:** set `ENABLE_PLUGINS=true` only after reviewing each local plugin. Plugins execute
  with the current Windows account's permissions.

## Update an existing checkout

Activate the virtual environment, install any changed requirements, install frontend lockfile
changes with `npm ci`, and apply migrations with `python scripts\migrate.py`. Review `.env.example`
when a release adds settings; existing `.env` files are not overwritten.
