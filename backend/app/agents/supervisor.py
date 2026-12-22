"""The Supervisor decides what a request is about.

First the fast rules (microseconds). If they are confident, that is the answer. If not, and a
model call could actually change what happens, the language model classifies the message, with
a time limit and a retry. If the model is unavailable or fails, we fall back to the rules' best
guess, so routing never blocks a conversation.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import Any, Protocol

from app.agents.retry_policies import RetryPolicy, with_retries
from app.agents.router import RouteDecision, RuleRouter
from app.algorithms.lru_ttl_cache import LruTtlCache
from app.algorithms.trie import tokenize
from app.exceptions import JarvisError, LlmError, LlmTimeoutError
from app.llm.intents import IntentResult, intent_system_prompt
from app.llm.types import ChatMessage

logger = logging.getLogger(__name__)

DEFAULT_THRESHOLD = 0.7
_CONTEXT_CHARS = 300


class ClassifierBackend(Protocol):
    """What the Supervisor needs from the language-model layer (ModelManager provides it)."""

    async def structured(
        self,
        messages: Sequence[ChatMessage],
        model_cls: type[IntentResult],
        *,
        max_repairs: int = 1,
        model: str | None = None,
    ) -> IntentResult: ...


class Supervisor:
    def __init__(
        self,
        rules: RuleRouter | None = None,
        backend: ClassifierBackend | None = None,
        *,
        confidence_threshold: float = DEFAULT_THRESHOLD,
        llm_timeout_seconds: float = 10.0,
        model: str | None = None,
        llm_enabled: Callable[[], bool] = lambda: True,
        retry: RetryPolicy | None = None,
    ) -> None:
        self.rules = rules or RuleRouter()
        self.backend = backend
        self.confidence_threshold = confidence_threshold
        self.llm_timeout_seconds = llm_timeout_seconds
        self.model = model
        self.llm_enabled = llm_enabled
        # Retry brief trouble only. A stopped Ollama or an uninstalled model will not fix itself.
        self.retry = retry or RetryPolicy(
            max_attempts=2, base_delay=0.2, max_delay=1.0, retry_on=(LlmTimeoutError, LlmError)
        )
        self._cache: LruTtlCache[str, RouteDecision] = LruTtlCache(256, ttl_seconds=3600)

    async def decide(self, text: str, history: Sequence[ChatMessage] = ()) -> RouteDecision:
        rule_decision = self.rules.route(text)
        if rule_decision.confidence >= self.confidence_threshold:
            return rule_decision
        if self.backend is None or not self.llm_enabled():
            return rule_decision  # unsure, but nobody to ask (or nothing would change)

        key = " ".join(tokenize(text))
        cached = self._cache.get(key)
        if cached is not None:
            return replace(cached, needs_plan=rule_decision.needs_plan)

        try:
            result = await asyncio.wait_for(
                with_retries(lambda: self._ask_model(text, history), self.retry),
                timeout=self.llm_timeout_seconds,
            )
        except (JarvisError, TimeoutError) as error:
            logger.warning("Model classification failed (%s); using the rules' best guess", error)
            return replace(rule_decision, source="fallback")

        decision = replace(
            rule_decision, intent=result.intent, confidence=result.confidence, source="llm"
        )
        self._cache.set(key, decision)
        return decision

    async def _ask_model(self, text: str, history: Sequence[ChatMessage]) -> IntentResult:
        assert self.backend is not None
        context = ""
        previous = [m for m in history if m.role == "assistant"][-1:]
        if previous:
            context = (
                f"The assistant's previous reply was: {previous[0].content[:_CONTEXT_CHARS]!r}\n"
            )
        messages = [
            ChatMessage("system", intent_system_prompt()),
            ChatMessage("user", f"{context}Message to classify: {text}"),
        ]
        kwargs: dict[str, Any] = {"model": self.model} if self.model else {}
        return await self.backend.structured(messages, IntentResult, **kwargs)
