"""A small asynchronous client for Ollama's local HTTP API.

We talk to the HTTP API directly with httpx instead of using the `ollama` Python package:
fewer dependencies, full control over streaming and errors, and easy to test with a fake server.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import AsyncGenerator, Iterator, Sequence
from contextlib import contextmanager
from typing import Any

import httpx

from app.exceptions import (
    JarvisError,
    LlmError,
    LlmTimeoutError,
    ModelNotFoundError,
    OllamaUnavailableError,
)
from app.llm.types import (
    ChatChunk,
    ChatMessage,
    ChatOptions,
    ChatResult,
    ChatStats,
    ModelInfo,
    RunningModel,
)

logger = logging.getLogger(__name__)

_NS_PER_MS = 1_000_000.0
_NS_PER_S = 1_000_000_000.0


class OllamaClient:
    def __init__(
        self,
        base_url: str,
        *,
        connect_timeout: float = 5.0,
        read_timeout: float = 300.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._owns_client = http_client is None
        # The read timeout is long because the first request may have to load a model from disk.
        self._http = http_client or httpx.AsyncClient(
            base_url=self.base_url,
            timeout=httpx.Timeout(connect=connect_timeout, read=read_timeout, write=30.0, pool=5.0),
        )
        self._thinking_support: dict[str, bool] = {}
        self._capabilities: dict[str, frozenset[str]] = {}

    async def aclose(self) -> None:
        if self._owns_client:
            await self._http.aclose()

    # --- plumbing -------------------------------------------------------------------------

    @contextmanager
    def _translate_errors(self) -> Iterator[None]:
        """Turn low-level network errors into friendly application errors."""
        try:
            yield
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise OllamaUnavailableError(self.base_url) from exc
        except httpx.TimeoutException as exc:
            raise LlmTimeoutError() from exc
        except httpx.HTTPError as exc:
            raise LlmError(f"Could not talk to Ollama ({type(exc).__name__}).") from exc

    @staticmethod
    def _error_text(response: httpx.Response) -> str:
        try:
            body = response.json()
        except ValueError:
            return response.text[:200] or f"HTTP {response.status_code}"
        return str(body.get("error", body)) if isinstance(body, dict) else str(body)

    def _raise_for_status(self, response: httpx.Response, model: str | None) -> None:
        if response.status_code < 400:
            return
        if response.status_code == 404 and model:
            raise ModelNotFoundError(model)
        raise LlmError(f"Ollama error ({response.status_code}): {self._error_text(response)}")

    async def _request(
        self,
        method: str,
        path: str,
        *,
        body: dict[str, Any] | None = None,
        model: str | None = None,
    ) -> dict[str, Any]:
        with self._translate_errors():
            response = await self._http.request(method, path, json=body)
        self._raise_for_status(response, model)
        try:
            data = response.json()
        except ValueError as exc:
            raise LlmError("Ollama sent an unreadable response.") from exc
        return data if isinstance(data, dict) else {}

    # --- information ----------------------------------------------------------------------

    async def version(self) -> str | None:
        """Ollama's version, or None if it cannot be reached."""
        try:
            data = await self._request("GET", "/api/version")
        except JarvisError:
            return None
        return str(data.get("version")) if data.get("version") else None

    async def list_models(self) -> list[ModelInfo]:
        data = await self._request("GET", "/api/tags")
        models = []
        for item in data.get("models", []):
            details = item.get("details") or {}
            models.append(
                ModelInfo(
                    name=str(item.get("name") or item.get("model")),
                    size_bytes=int(item.get("size") or 0),
                    family=details.get("family"),
                    parameter_size=details.get("parameter_size"),
                    quantization=details.get("quantization_level"),
                )
            )
        return models

    async def running_models(self) -> list[RunningModel]:
        """Models currently loaded in memory."""
        data = await self._request("GET", "/api/ps")
        return [
            RunningModel(
                name=str(item.get("name") or item.get("model")),
                size_bytes=int(item.get("size") or 0),
                size_vram_bytes=int(item.get("size_vram") or 0),
                expires_at=item.get("expires_at"),
            )
            for item in data.get("models", [])
        ]

    async def supports_thinking(self, model: str) -> bool:
        """Does this model have a 'thinking' mode? Cached after the first successful lookup."""
        if model in self._thinking_support:
            return self._thinking_support[model]
        try:
            data = await self._request("POST", "/api/show", body={"model": model}, model=model)
        except JarvisError:
            return False
        capabilities = frozenset(str(item) for item in (data.get("capabilities") or []))
        self._capabilities[model] = capabilities
        supported = "thinking" in capabilities
        self._thinking_support[model] = supported
        return supported

    async def capabilities(self, model: str) -> frozenset[str]:
        """Return Ollama's advertised installed-model capabilities, cached per model."""
        if model not in self._capabilities:
            try:
                data = await self._request("POST", "/api/show", body={"model": model}, model=model)
            except JarvisError:
                return frozenset()
            self._capabilities[model] = frozenset(
                str(item) for item in (data.get("capabilities") or [])
            )
            self._thinking_support[model] = "thinking" in self._capabilities[model]
        return self._capabilities[model]

    # --- loading and unloading ------------------------------------------------------------

    async def preload(self, model: str, keep_alive: str | int = "10m") -> None:
        """Load a model into memory ahead of time, so the first real request is fast."""
        await self._request(
            "POST", "/api/generate", body={"model": model, "keep_alive": keep_alive}, model=model
        )

    async def unload(self, model: str) -> None:
        """Free the memory a model is using."""
        await self._request(
            "POST", "/api/generate", body={"model": model, "keep_alive": 0}, model=model
        )

    # --- chat -----------------------------------------------------------------------------

    async def chat_stream(
        self,
        model: str,
        messages: Sequence[ChatMessage],
        *,
        options: ChatOptions | None = None,
        keep_alive: str | int | None = None,
        format: dict[str, Any] | str | None = None,
        think: bool | None = False,
    ) -> AsyncGenerator[ChatChunk, None]:
        """Stream a reply piece by piece. The final chunk carries the statistics.

        If the caller stops iterating early (for example, the user interrupts), the connection
        is closed and Ollama stops generating.
        """
        payload: dict[str, Any] = {
            "model": model,
            "messages": [m.to_payload() for m in messages],
            "stream": True,
        }
        if options is not None and (opts := options.to_payload()):
            payload["options"] = opts
        if keep_alive is not None:
            payload["keep_alive"] = keep_alive
        if format is not None:
            payload["format"] = format
        # Only send "think" to models that have a thinking mode; others reject the option.
        if think is not None and await self.supports_thinking(model):
            payload["think"] = think

        started = time.perf_counter()
        first_token_ms: float | None = None
        with self._translate_errors():
            async with self._http.stream("POST", "/api/chat", json=payload) as response:
                if response.status_code >= 400:
                    await response.aread()
                    self._raise_for_status(response, model)
                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        data = json.loads(line)
                    except json.JSONDecodeError as exc:
                        raise LlmError("Ollama sent an unreadable response.") from exc
                    if "error" in data:
                        raise LlmError(f"Ollama error: {data['error']}")
                    content = (data.get("message") or {}).get("content") or ""
                    if content and first_token_ms is None:
                        first_token_ms = (time.perf_counter() - started) * 1000
                    if data.get("done"):
                        stats = self._build_stats(model, data, first_token_ms, started)
                        logger.info(
                            "%s: %d tokens, first token %s ms, %.1f tokens/s",
                            model,
                            stats.completion_tokens,
                            "n/a"
                            if stats.first_token_ms is None
                            else f"{stats.first_token_ms:.0f}",
                            stats.tokens_per_second,
                        )
                        yield ChatChunk(content=content, done=True, stats=stats)
                        return
                    if content:
                        yield ChatChunk(content=content)
                raise LlmError("The model stopped responding before it finished.")

    async def chat(
        self,
        model: str,
        messages: Sequence[ChatMessage],
        *,
        options: ChatOptions | None = None,
        keep_alive: str | int | None = None,
        format: dict[str, Any] | str | None = None,
        think: bool | None = False,
    ) -> ChatResult:
        """Wait for the whole reply."""
        parts: list[str] = []
        stats: ChatStats | None = None
        async for chunk in self.chat_stream(
            model, messages, options=options, keep_alive=keep_alive, format=format, think=think
        ):
            parts.append(chunk.content)
            if chunk.stats is not None:
                stats = chunk.stats
        if stats is None:  # pragma: no cover - chat_stream always ends with stats or an error
            raise LlmError("The model returned no result.")
        return ChatResult(content="".join(parts), stats=stats)

    @staticmethod
    def _build_stats(
        model: str, data: dict[str, Any], first_token_ms: float | None, started: float
    ) -> ChatStats:
        eval_count = int(data.get("eval_count") or 0)
        eval_seconds = float(data.get("eval_duration") or 0) / _NS_PER_S
        return ChatStats(
            model=model,
            prompt_tokens=int(data.get("prompt_eval_count") or 0),
            completion_tokens=eval_count,
            load_ms=float(data.get("load_duration") or 0) / _NS_PER_MS,
            first_token_ms=first_token_ms,
            total_ms=(time.perf_counter() - started) * 1000,
            tokens_per_second=eval_count / eval_seconds if eval_seconds > 0 else 0.0,
        )
