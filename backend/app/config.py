"""Application settings, loaded from environment variables and backend/.env."""

from __future__ import annotations

import re
from datetime import time
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.exceptions import ConfigError

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def split_list(value: str, separator: str = ",") -> list[str]:
    """Split a delimited setting into clean, non-empty items."""
    return [item.strip() for item in value.split(separator) if item.strip()]


class Settings(BaseSettings):
    """Every setting JARVIS understands. Invalid values stop the app at startup."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        protected_namespaces=(),
    )

    # Application
    app_name: str = "JARVIS"
    app_env: Literal["development", "production", "test"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_to_file: bool = True

    # Network and security
    backend_host: str = "127.0.0.1"
    backend_port: int = Field(default=8000, ge=1, le=65535)
    frontend_port: int = Field(default=5173, ge=1, le=65535)
    allow_non_local_bind: bool = False
    allowed_origins: str = "http://127.0.0.1:5173"
    session_expiry_minutes: int = Field(default=480, ge=5, le=10080)
    allow_registration: bool = False  # after the first account, are new sign-ups allowed?
    login_max_failures: int = Field(default=5, ge=1, le=50)
    login_lockout_minutes: int = Field(default=15, ge=1, le=1440)
    require_approval_for_sensitive_actions: bool = True

    # Models
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5:3b"
    model_keep_alive: str = "60m"
    request_timeout_seconds: float = Field(default=15, gt=0, le=600)
    llm_read_timeout_seconds: float = Field(default=300, ge=10, le=3600)
    chat_context_tokens: int = Field(default=4096, ge=1024, le=131072)
    chat_history_messages: int = Field(default=40, ge=2, le=500)
    ws_max_connections_per_user: int = Field(default=5, ge=1, le=50)
    router_model: str = ""  # model that classifies requests; empty means the chat model
    router_use_llm: bool = True  # ask the model when the rules are unsure (and it could matter)
    router_confidence_threshold: float = Field(default=0.7, ge=0.5, le=0.99)
    enable_agent_checkpoints: bool = True
    checkpoint_database: str = "./data/sqlite/checkpoints.db"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_cache_directory: str = "./data/models/huggingface/hub"
    whisper_model: str = "base"
    tts_engine: str = "piper"
    wake_word: str = "hey_jarvis"
    voice_model_path: str = ""
    voice_max_audio_mb: int = Field(default=20, ge=1, le=100)

    # Storage
    database_url: str = "sqlite:///./data/sqlite/jarvis.db"
    chroma_persist_directory: str = "./data/chromadb"
    document_directory: str = "./data/documents"
    export_directory: str = "./data/exports"
    plugin_directory: str = "./backend/plugins"
    max_upload_mb: int = Field(default=50, ge=1, le=1024)
    max_image_mb: int = Field(default=10, ge=1, le=100)
    allowed_directories: str = ""
    allowed_applications: str = ""
    watched_directories: str = ""

    # Feature switches
    enable_voice: bool = True
    enable_internet: bool = True
    enable_long_term_memory: bool = True
    enable_computer_agent: bool = False
    enable_pyautogui: bool = False
    enable_knowledge_graph: bool = True
    enable_watch_folders: bool = False
    enable_proactive_suggestions: bool = True
    enable_vision: bool = False
    enable_plugins: bool = False
    vision_model: str = "gemma3:4b"

    # Limits and tuning
    max_suggestions_per_day: int = Field(default=5, ge=0, le=50)
    suggestion_quiet_hours: str = "22:00-08:00"
    ram_warn_threshold_percent: int = Field(default=80, ge=50, le=99)
    model_idle_unload_minutes: int = Field(default=10, ge=1, le=240)

    @field_validator("allowed_origins")
    @classmethod
    def _check_origins(cls, value: str) -> str:
        for origin in split_list(value):
            if origin == "*":
                raise ValueError("wildcard origins are not allowed; list exact origins")
            if not origin.startswith(("http://", "https://")):
                raise ValueError(f"origin must start with http:// or https://: {origin}")
        return value

    @field_validator("ollama_base_url")
    @classmethod
    def _check_ollama_url(cls, value: str) -> str:
        if not value.startswith(("http://", "https://")):
            raise ValueError("must start with http:// or https://")
        return value.rstrip("/")

    @field_validator("database_url")
    @classmethod
    def _check_database_url(cls, value: str) -> str:
        if not value.startswith("sqlite"):
            raise ValueError("only SQLite URLs (sqlite:///...) are supported for now")
        return value

    @field_validator("suggestion_quiet_hours")
    @classmethod
    def _check_quiet_hours(cls, value: str) -> str:
        if value and not re.fullmatch(r"\d{2}:\d{2}-\d{2}:\d{2}", value):
            raise ValueError("use HH:MM-HH:MM, for example 22:00-08:00, or leave empty")
        if value:
            try:
                time.fromisoformat(value[:5])
                time.fromisoformat(value[6:])
            except ValueError as exc:
                raise ValueError("quiet hours must contain valid 24-hour times") from exc
        return value

    @model_validator(mode="after")
    def _check_bind_address(self) -> Settings:
        if self.backend_host not in LOOPBACK_HOSTS and not self.allow_non_local_bind:
            raise ValueError(
                "BACKEND_HOST must be a loopback address (127.0.0.1 or localhost). "
                "Set ALLOW_NON_LOCAL_BIND=true only if you understand the risk."
            )
        return self

    @property
    def origins(self) -> list[str]:
        return split_list(self.allowed_origins)

    @property
    def allowed_hosts(self) -> list[str]:
        """Host headers we accept; protects against DNS-rebinding attacks."""
        hosts = {"127.0.0.1", "localhost", self.backend_host}
        if self.app_env == "test":
            hosts.add("testserver")
        return sorted(hosts)

    @property
    def docs_enabled(self) -> bool:
        return self.app_env != "production"

    def resolve_path(self, value: str) -> Path:
        """Turn a setting such as ./data/exports into an absolute path under the repo."""
        path = Path(value)
        return path if path.is_absolute() else (REPO_ROOT / path).resolve()

    @property
    def database_file(self) -> Path | None:
        """The SQLite file on disk, or None for an in-memory database."""
        raw = re.sub(r"^sqlite(\+\w+)?:///", "", self.database_url)
        if not raw or raw == ":memory:":
            return None
        return self.resolve_path(raw)


@lru_cache
def get_settings() -> Settings:
    """Load settings once. Raises ConfigError with a readable list of problems."""
    try:
        return Settings()
    except ValidationError as exc:
        problems = []
        for error in exc.errors():
            name = ".".join(str(part) for part in error["loc"]).upper() or "SETTINGS"
            problems.append(f"  - {name}: {error['msg']}")
        raise ConfigError(
            "Invalid configuration in backend/.env or the environment:\n" + "\n".join(problems)
        ) from exc


def runtime_directories(settings: Settings) -> list[Path]:
    """Folders the app needs to exist before it starts serving."""
    dirs = [
        settings.resolve_path(settings.chroma_persist_directory),
        settings.resolve_path(settings.embedding_cache_directory),
        settings.resolve_path(settings.document_directory),
        settings.resolve_path(settings.export_directory),
        BACKEND_DIR / "logs",
    ]
    db_file = settings.database_file
    if db_file is not None:
        dirs.append(db_file.parent)
    return dirs
