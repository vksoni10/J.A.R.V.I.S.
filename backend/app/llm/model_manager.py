"""Chooses and remembers which model JARVIS talks to, and keeps recent performance numbers."""

from __future__ import annotations

import functools
import logging
import statistics
from collections import deque
from collections.abc import AsyncGenerator, Sequence
from dataclasses import dataclass
from typing import Any, TypeVar

from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from app.database.database import Database
from app.database.repositories import SettingsRepository
from app.exceptions import InvalidInputError, ModelNotFoundError, OllamaUnavailableError
from app.llm.ollama_client import OllamaClient
from app.llm.structured_output import generate_structured
from app.llm.types import (
    ChatChunk,
    ChatMessage,
    ChatOptions,
    ChatResult,
    ChatStats,
    ModelInfo,
)
from app.monitoring.resource_guard import ModelLoadRefused, ResourceGuard

logger = logging.getLogger(__name__)

SETTING_KEY = "llm.model"
T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True)
class ManagerStatus:
    available: bool
    version: str | None
    current: str
    current_installed: bool
    models: list[ModelInfo]


class ModelManager:
    def __init__(
        self,
        client: OllamaClient,
        db: Database,
        *,
        default_model: str,
        keep_alive: str,
        history_size: int = 100,
        resource_guard: ResourceGuard | None = None,
        enforce_resource_guard: bool = False,
    ) -> None:
        self.client = client
        self._db = db
        self.default_model = default_model
        self.keep_alive = keep_alive
        self.resource_guard = resource_guard or ResourceGuard()
        self.enforce_resource_guard = enforce_resource_guard
        self._current: str | None = None
        self._stats: deque[ChatStats] = deque(maxlen=history_size)

    # --- which model ----------------------------------------------------------------------

    async def current_model(self) -> str:
        """The model in use: the saved choice if there is one, else the configured default."""
        if self._current is None:
            self._current = await self._load_saved() or self.default_model
        return self._current

    async def _load_saved(self) -> str | None:
        try:
            async with self._db.session_scope() as session:
                return await SettingsRepository(session).get(SETTING_KEY)
        except SQLAlchemyError:
            logger.warning(
                "Could not read the saved model choice; using the default", exc_info=True
            )
            return None

    async def set_model(self, name: str) -> str:
        """Switch models at runtime. The choice is saved, so it survives restarts."""
        wanted = name.strip()
        if not wanted or len(wanted) > 100:
            raise InvalidInputError("Give a model name such as qwen2.5:3b.")
        installed = {m.name for m in await self.client.list_models()}
        if wanted in installed:
            resolved = wanted
        elif f"{wanted}:latest" in installed:
            resolved = f"{wanted}:latest"
        else:
            raise ModelNotFoundError(wanted)
        async with self._db.session_scope() as session:
            await SettingsRepository(session).set(SETTING_KEY, resolved)
        self._current = resolved
        logger.info("Model switched to %s", resolved)
        return resolved

    async def status(self) -> ManagerStatus:
        """Is Ollama up, which models are installed, and which one is selected."""
        current = await self.current_model()
        try:
            models = await self.client.list_models()
        except OllamaUnavailableError:
            return ManagerStatus(False, None, current, False, [])
        names = {m.name for m in models}
        installed = current in names or f"{current}:latest" in names
        return ManagerStatus(True, await self.client.version(), current, installed, models)

    # --- generating -----------------------------------------------------------------------

    async def chat_stream(
        self,
        messages: Sequence[ChatMessage],
        *,
        options: ChatOptions | None = None,
        format: dict[str, Any] | str | None = None,
        model: str | None = None,
        think: bool | None = False,
    ) -> AsyncGenerator[ChatChunk, None]:
        chosen = model or await self.current_model()
        await self._check_model_capacity(chosen)
        inner = self.client.chat_stream(
            chosen,
            messages,
            options=options,
            keep_alive=self.keep_alive,
            format=format,
            think=think,
        )
        try:
            async for chunk in inner:
                if chunk.stats is not None:
                    self._stats.append(chunk.stats)
                yield chunk
        finally:
            # If the caller stops early (cancel, disconnect), close the connection to Ollama
            # right away so it stops generating, instead of waiting for garbage collection.
            await inner.aclose()

    async def chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        options: ChatOptions | None = None,
        format: dict[str, Any] | str | None = None,
        model: str | None = None,
        think: bool | None = False,
    ) -> ChatResult:
        parts: list[str] = []
        stats: ChatStats | None = None
        async for chunk in self.chat_stream(
            messages, options=options, format=format, model=model, think=think
        ):
            parts.append(chunk.content)
            stats = chunk.stats or stats
        assert stats is not None  # chat_stream always ends with stats or raises
        return ChatResult(content="".join(parts), stats=stats)

    async def structured(
        self,
        messages: Sequence[ChatMessage],
        model_cls: type[T],
        *,
        max_repairs: int = 1,
        model: str | None = None,
    ) -> T:
        """Get a validated object from the model. `model` picks a different model than the
        current chat model (for example a faster one for classifying requests)."""
        chat = self.chat if model is None else functools.partial(self.chat, model=model)
        return await generate_structured(chat, messages, model_cls, max_repairs=max_repairs)

    async def unload_current(self) -> None:
        await self.client.unload(await self.current_model())

    async def _check_model_capacity(self, model: str) -> None:
        """Preflight memory before asking Ollama to load a model for a chat request."""
        if not self.enforce_resource_guard:
            return
        try:
            installed = await self.client.list_models()
        except OllamaUnavailableError:
            return  # let the normal request return its established Ollama-unavailable error
        info = next((item for item in installed if item.name == model), None)
        if info is None:
            return  # Ollama reports the missing model with its normal, specific error
        if info.size_bytes <= 0:
            return  # a test double or unusual Ollama response supplied no usable size
        try:
            if any(item.name == model for item in await self.client.running_models()):
                return  # memory is already allocated; do not block a request using a loaded model
        except OllamaUnavailableError:
            return
        try:
            self.resource_guard.check_model_load(info.size_bytes)
        except ModelLoadRefused as exc:
            from app.exceptions import ResourceLimitError

            raise ResourceLimitError(str(exc)) from exc

    # --- performance numbers --------------------------------------------------------------

    def stats_summary(self) -> dict[str, Any]:
        by_model: dict[str, list[ChatStats]] = {}
        for stats in self._stats:
            by_model.setdefault(stats.model, []).append(stats)
        models = {}
        for name, items in by_model.items():
            first_tokens = [s.first_token_ms for s in items if s.first_token_ms is not None]
            models[name] = {
                "requests": len(items),
                "median_first_token_ms": round(statistics.median(first_tokens), 1)
                if first_tokens
                else None,
                "median_total_ms": round(statistics.median(s.total_ms for s in items), 1),
                "median_tokens_per_second": round(
                    statistics.median(s.tokens_per_second for s in items), 1
                ),
            }
        return {"requests": len(self._stats), "models": models}
