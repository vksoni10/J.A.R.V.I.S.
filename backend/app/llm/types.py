"""Plain data types shared by the language-model code. Standard library only."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ChatMessage:
    role: str  # "system", "user", "assistant" or "tool"
    content: str
    images: tuple[str, ...] = ()  # Base64 image data for Ollama's multimodal chat API.

    def to_payload(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"role": self.role, "content": self.content}
        if self.images:
            payload["images"] = list(self.images)
        return payload


@dataclass(frozen=True)
class ChatOptions:
    """Generation settings. Anything left as None uses the model's own default."""

    temperature: float | None = None
    top_p: float | None = None
    num_predict: int | None = None  # maximum tokens to generate
    num_ctx: int | None = None  # context window size
    seed: int | None = None
    stop: tuple[str, ...] = ()

    def to_payload(self) -> dict[str, Any]:
        values = {
            "temperature": self.temperature,
            "top_p": self.top_p,
            "num_predict": self.num_predict,
            "num_ctx": self.num_ctx,
            "seed": self.seed,
        }
        payload: dict[str, Any] = {key: value for key, value in values.items() if value is not None}
        if self.stop:
            payload["stop"] = list(self.stop)
        return payload


@dataclass(frozen=True)
class ChatStats:
    """How one generation went. Durations are in milliseconds."""

    model: str
    prompt_tokens: int
    completion_tokens: int
    load_ms: float  # time Ollama spent loading the model into memory (0 when already loaded)
    first_token_ms: float | None  # our measurement: request sent -> first text arrived
    total_ms: float  # our measurement: request sent -> finished
    tokens_per_second: float  # Ollama's measurement of generation speed


@dataclass(frozen=True)
class ChatChunk:
    """One piece of a streamed reply. The last chunk has done=True and carries the stats."""

    content: str
    done: bool = False
    stats: ChatStats | None = None


@dataclass(frozen=True)
class ChatResult:
    content: str
    stats: ChatStats


@dataclass(frozen=True)
class ModelInfo:
    name: str
    size_bytes: int = 0
    family: str | None = None
    parameter_size: str | None = None
    quantization: str | None = None


@dataclass(frozen=True)
class RunningModel:
    name: str
    size_bytes: int = 0
    size_vram_bytes: int = 0
    expires_at: str | None = None


@dataclass
class ChatHistory:
    """A small helper for building message lists."""

    messages: list[ChatMessage] = field(default_factory=list)

    def add(self, role: str, content: str) -> None:
        self.messages.append(ChatMessage(role, content))
