"""A pretend Ollama server for tests, built on httpx's MockTransport (no network, no model)."""

from __future__ import annotations

import json
from typing import Any

import httpx


class FakeOllama:
    def __init__(
        self,
        models: tuple[str, ...] = ("qwen2.5:3b", "qwen3:4b"),
        reply: str = "one two three four five six seven eight nine ten",
        thinking_models: tuple[str, ...] = ("qwen3:4b",),
        vision_models: tuple[str, ...] = (),
    ) -> None:
        self.models = list(models)
        self.reply = reply
        self.thinking_models = set(thinking_models)
        self.vision_models = set(vision_models)
        self.queued_replies: list[str] = []  # used first, one per chat request
        self.loaded_models: list[dict[str, Any]] = []
        self.requests: list[tuple[str, str, dict[str, Any]]] = []  # (method, path, JSON body)
        self.down = False  # behave like a stopped server
        self.slow = False  # behave like a server that never answers
        self.error_line: str | None = None  # make the stream report an error part-way

    def client(self) -> httpx.AsyncClient:
        transport = httpx.MockTransport(self.handler)
        return httpx.AsyncClient(transport=transport, base_url="http://ollama.test")

    def chat_requests(self) -> list[dict[str, Any]]:
        return [body for _, path, body in self.requests if path == "/api/chat"]

    # --- the server ------------------------------------------------------------------------

    def handler(self, request: httpx.Request) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("connection refused", request=request)
        if self.slow:
            raise httpx.ReadTimeout("too slow", request=request)
        body: dict[str, Any] = json.loads(request.content) if request.content else {}
        path = request.url.path
        self.requests.append((request.method, path, body))

        if path == "/api/version":
            return httpx.Response(200, json={"version": "0.9.9"})
        if path == "/api/tags":
            return httpx.Response(
                200,
                json={
                    "models": [
                        {
                            "name": name,
                            "size": 2_000_000_000,
                            "details": {
                                "family": "qwen",
                                "parameter_size": "3B",
                                "quantization_level": "Q4_K_M",
                            },
                        }
                        for name in self.models
                    ]
                },
            )
        if path == "/api/ps":
            return httpx.Response(200, json={"models": self.loaded_models})

        model = body.get("model", "")
        if model not in self.models:
            return httpx.Response(404, json={"error": f"model '{model}' not found"})
        if path == "/api/show":
            caps = ["completion", "thinking"] if model in self.thinking_models else ["completion"]
            if model in self.vision_models:
                caps.append("vision")
            return httpx.Response(200, json={"capabilities": caps})
        if path == "/api/generate":
            return httpx.Response(200, json={"done": True})
        if path == "/api/chat":
            return self._chat(model)
        return httpx.Response(404, json={"error": "unknown endpoint"})

    def _chat(self, model: str) -> httpx.Response:
        reply = self.queued_replies.pop(0) if self.queued_replies else self.reply
        words = reply.split(" ")
        lines = [
            {
                "model": model,
                "message": {"role": "assistant", "content": word if i == 0 else f" {word}"},
                "done": False,
            }
            for i, word in enumerate(words)
        ]
        if self.error_line is not None:
            lines.insert(1, {"error": self.error_line})
        lines.append(
            {
                "model": model,
                "message": {"role": "assistant", "content": ""},
                "done": True,
                "done_reason": "stop",
                "total_duration": 1_000_000_000,
                "load_duration": 200_000_000,
                "prompt_eval_count": 12,
                "prompt_eval_duration": 100_000_000,
                "eval_count": len(words),
                "eval_duration": 500_000_000,
            }
        )
        content = "\n".join(json.dumps(line) for line in lines).encode()
        return httpx.Response(
            200, content=content, headers={"content-type": "application/x-ndjson"}
        )
