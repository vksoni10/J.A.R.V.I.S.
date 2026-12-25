# Configuration reference

Configuration is read from `backend/.env` and validated by `backend/app/config.py`. Start from
[`backend/.env.example`](../backend/.env.example). The example file is the authoritative source for
current defaults. Keep `.env` private and do not commit it. Relative paths are resolved against the
repository root unless a feature explicitly uses a different location.

## App, network, and account

| Setting | Default | Purpose |
| --- | --- | --- |
| `APP_NAME` | `JARVIS` | Display and log name. |
| `APP_ENV` | `development` | `development`, `production`, or `test`; test mode avoids live Ollama/scheduler startup. |
| `LOG_LEVEL` / `LOG_TO_FILE` | `INFO` / `true` | Logging detail and local file logging. |
| `BACKEND_HOST` / `BACKEND_PORT` | `127.0.0.1` / `8000` | Backend bind address and port. Keep loopback for personal use. |
| `FRONTEND_PORT` | `5173` | Configured Vite frontend port. |
| `ALLOW_NON_LOCAL_BIND` | `false` | Explicitly permits a non-loopback bind; do not enable for ordinary personal use. |
| `ALLOWED_ORIGINS` | `http://127.0.0.1:5173` | Comma-separated browser origins allowed by CORS. |
| `SESSION_EXPIRY_MINUTES` | `480` | Session lifetime. |
| `ALLOW_REGISTRATION` | `false` | Opens account registration; normally keep false after creating the local account. |
| `LOGIN_MAX_FAILURES` / `LOGIN_LOCKOUT_MINUTES` | `5` / `15` | Login throttle threshold and lockout window. |
| `REQUIRE_APPROVAL_FOR_SENSITIVE_ACTIONS` | `true` | Requires a user decision for sensitive actions. |

## Ollama, routing, and resource use

| Setting | Default | Purpose |
| --- | --- | --- |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Local Ollama HTTP endpoint. |
| `OLLAMA_MODEL` | `qwen2.5:3b` | Current/default chat model; it must be present in `ollama list`. |
| `MODEL_KEEP_ALIVE` | `60m` | Example keep-alive passed to Ollama. |
| `REQUEST_TIMEOUT_SECONDS` / `LLM_READ_TIMEOUT_SECONDS` | `15` / `300` | Connection and model response timeouts. |
| `CHAT_CONTEXT_TOKENS` / `CHAT_HISTORY_MESSAGES` | `4096` / `40` | Bounds context and loaded conversation history. |
| `WS_MAX_CONNECTIONS_PER_USER` | `5` | Maximum simultaneous chat socket connections per account. |
| `ROUTER_MODEL` | empty | Optional separate model for intent classification; empty uses the chat model. |
| `ROUTER_USE_LLM` / `ROUTER_CONFIDENCE_THRESHOLD` | `true` / `0.7` | Model fallback behavior for uncertain routing and rule confidence threshold. |
| `ENABLE_AGENT_CHECKPOINTS` / `CHECKPOINT_DATABASE` | `true` / `./data/sqlite/checkpoints.db` | Persist resumable LangGraph state locally. |
| `RAM_WARN_THRESHOLD_PERCENT` | `80` | Resource warning threshold. |
| `MODEL_IDLE_UNLOAD_MINUTES` | `10` | Idle interval used by model manager before releasing a model. |

## Database, files, and models

| Setting | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./data/sqlite/jarvis.db` | SQLAlchemy database URL; SQLite is the personal-use default. |
| `CHROMA_PERSIST_DIRECTORY` | `./data/chromadb` | Local vector database location. |
| `DOCUMENT_DIRECTORY` | `./data/documents` | Uploaded document storage root. |
| `EXPORT_DIRECTORY` | `./data/exports` | Generated local exports and research report root. |
| `EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | Local text embedding model. |
| `EMBEDDING_CACHE_DIRECTORY` | `./data/models/huggingface/hub` | Downloaded embedding model cache. |
| `MAX_UPLOAD_MB` / `MAX_IMAGE_MB` | `50` / `10` | Document and vision request size limits. |
| `ALLOWED_DIRECTORIES` | empty | Comma-separated filesystem roots available to local tools. Empty means no extra user roots. |
| `ALLOWED_APPLICATIONS` | empty | Comma-separated permitted application names for computer capabilities. |

## Voice, vision, internet, and features

| Setting | Default | Purpose |
| --- | --- | --- |
| `ENABLE_VOICE` | `true` | Enables voice endpoints and UI capability. |
| `WHISPER_MODEL` | `base` | faster-whisper model size/name used for local transcription. |
| `TTS_ENGINE` | `piper` | Local speech synthesis engine. |
| `WAKE_WORD` | `hey_jarvis` | openWakeWord model identifier. |
| `VOICE_MODEL_PATH` | empty in code; example has a Piper path | Piper ONNX voice file location. Set it to the model actually installed. |
| `VOICE_MAX_AUDIO_MB` | `20` | Audio upload limit. |
| `ENABLE_INTERNET` | `true` | Allows public web research and RSS news fetching. |
| `ENABLE_LONG_TERM_MEMORY` | `true` | Allows saved/retrieved long-term memory. |
| `ENABLE_COMPUTER_AGENT` / `ENABLE_PYAUTOGUI` | `false` / `false` | Optional desktop control capabilities. Keep disabled unless needed. |
| `ENABLE_KNOWLEDGE_GRAPH` | `true` | Enables local entity/relation indexing and graph UI. |
| `ENABLE_WATCH_FOLDERS` | `false` | Enables filesystem watcher service. |
| `WATCHED_DIRECTORIES` | empty | Comma-separated directories for watcher setup. |
| `ENABLE_PROACTIVE_SUGGESTIONS` | `true` | Enables local suggestions. |
| `MAX_SUGGESTIONS_PER_DAY` | `5` | Daily suggestion limit. |
| `SUGGESTION_QUIET_HOURS` | `22:00-08:00` | Time window when suggestions are suppressed. |
| `ENABLE_VISION` | `false` | Enables image understanding. |
| `VISION_MODEL` | `gemma3:4b` | Local Ollama vision model name. |
| `ENABLE_PLUGINS` | `false` | Enables local plugin discovery/execution. |
| `PLUGIN_DIRECTORY` | `./backend/plugins` | Local plugin directory. Plugins run with the current account's OS permissions. |

## Changing configuration safely

1. Stop the backend.
2. Edit `backend/.env`; do not put secrets in source files.
3. Restart the backend and inspect its startup logs and `/health/ready`.
4. For schema changes, run the migration command in [development](development.md); changing ordinary
   environment values does not require a migration.

Avoid changing bind addresses, directory allowlists, plugin/desktop flags, or approval behavior
without understanding the effects described in [security hardening](security-hardening.md).
