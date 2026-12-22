"""Tests for the Supervisor: rules first, the model as backup, and never blocking chat."""

import asyncio

from app.agents.retry_policies import RetryPolicy
from app.agents.supervisor import Supervisor
from app.exceptions import LlmError, LlmOutputError, OllamaUnavailableError
from app.llm.intents import IntentResult
from app.llm.types import ChatMessage

UNSURE = "Which clauses in my lease mention subletting?"  # no clue words: the rules cannot tell
CLEAR = "Remind me to call mum tomorrow"
NO_WAIT = RetryPolicy(max_attempts=2, base_delay=0.0, jitter=0.0, retry_on=(LlmError,))


class FakeBackend:
    """Plays the language model. Each queued item is either an IntentResult or an exception."""

    def __init__(self, *results: object) -> None:
        self.results = list(results)
        self.calls: list[dict] = []

    async def structured(self, messages, model_cls, *, max_repairs=1, model=None):
        self.calls.append({"messages": list(messages), "model": model})
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def intent(name: str, confidence: float = 0.9) -> IntentResult:
    return IntentResult(intent=name, confidence=confidence)


async def test_confident_rules_never_call_the_model() -> None:
    backend = FakeBackend()
    decision = await Supervisor(backend=backend).decide(CLEAR)
    assert decision.intent == "tasks" and decision.source == "rules"
    assert backend.calls == []


async def test_unsure_rules_ask_the_model_and_use_its_answer() -> None:
    backend = FakeBackend(intent("documents", 0.88))
    decision = await Supervisor(backend=backend).decide(UNSURE)
    assert (decision.intent, decision.confidence, decision.source) == ("documents", 0.88, "llm")
    (call,) = backend.calls
    assert (
        "Message to classify" in call["messages"][1].content
        and UNSURE in call["messages"][1].content
    )
    assert "documents" in call["messages"][0].content  # the model is told what the choices are


async def test_the_model_cannot_change_whether_a_plan_is_needed() -> None:
    backend = FakeBackend(intent("research"))
    decision = await Supervisor(backend=backend).decide(
        "Look up laptop reviews and then compare them"
    )
    assert decision.needs_plan  # decided by the rules' sequencing cues


async def test_without_a_model_the_rules_best_guess_is_used() -> None:
    decision = await Supervisor().decide(UNSURE)
    assert decision.intent == "chat" and decision.source == "rules" and decision.confidence < 0.7


async def test_the_model_is_skipped_when_asking_could_not_change_anything() -> None:
    backend = FakeBackend(intent("documents"))
    supervisor = Supervisor(backend=backend, llm_enabled=lambda: False)
    decision = await supervisor.decide(UNSURE)
    assert backend.calls == [] and decision.source == "rules"


async def test_a_stopped_model_falls_back_to_the_rules_without_raising() -> None:
    backend = FakeBackend(OllamaUnavailableError("http://127.0.0.1:11434"))
    decision = await Supervisor(backend=backend, retry=NO_WAIT).decide(UNSURE)
    assert decision.source == "fallback" and decision.intent == "chat"
    assert len(backend.calls) == 1  # a stopped server is not retried


async def test_brief_trouble_is_retried() -> None:
    backend = FakeBackend(LlmError("busy"), intent("documents"))
    decision = await Supervisor(backend=backend, retry=NO_WAIT).decide(UNSURE)
    assert decision.intent == "documents" and decision.source == "llm" and len(backend.calls) == 2


async def test_unusable_model_output_falls_back() -> None:
    backend = FakeBackend(LlmOutputError("not JSON"))
    decision = await Supervisor(backend=backend, retry=NO_WAIT).decide(UNSURE)
    assert decision.source == "fallback"


async def test_a_slow_model_is_given_up_on() -> None:
    class Slow:
        async def structured(self, *args, **kwargs):
            await asyncio.sleep(5)

    decision = await Supervisor(backend=Slow(), llm_timeout_seconds=0.05).decide(UNSURE)
    assert decision.source == "fallback"


async def test_repeated_questions_are_answered_from_the_cache() -> None:
    backend = FakeBackend(intent("documents"))
    supervisor = Supervisor(backend=backend)
    first = await supervisor.decide(UNSURE)
    second = await supervisor.decide("  which CLAUSES in my lease mention subletting??? ")
    assert first.intent == second.intent == "documents" and len(backend.calls) == 1


async def test_failures_are_not_cached() -> None:
    backend = FakeBackend(OllamaUnavailableError("x"), intent("documents"))
    supervisor = Supervisor(backend=backend, retry=NO_WAIT)
    assert (await supervisor.decide(UNSURE)).source == "fallback"
    assert (await supervisor.decide(UNSURE)).source == "llm"


async def test_the_previous_reply_is_given_to_the_model_as_context() -> None:
    backend = FakeBackend(intent("tasks"))
    history = [
        ChatMessage("user", "I have a dentist visit"),
        ChatMessage("assistant", "Shall I remind you?"),
    ]
    await Supervisor(backend=backend).decide("yes please", history)
    assert "Shall I remind you?" in backend.calls[0]["messages"][1].content


async def test_a_separate_routing_model_can_be_chosen() -> None:
    backend = FakeBackend(intent("chat"))
    await Supervisor(backend=backend, model="qwen3:4b").decide(UNSURE)
    assert backend.calls[0]["model"] == "qwen3:4b"
    plain = FakeBackend(intent("chat"))
    await Supervisor(backend=plain).decide(UNSURE)
    assert plain.calls[0]["model"] is None


async def test_a_threshold_above_one_forces_the_model_to_decide_everything() -> None:
    backend = FakeBackend(intent("research"))
    decision = await Supervisor(backend=backend, confidence_threshold=1.01).decide(CLEAR)
    assert decision.source == "llm" and len(backend.calls) == 1
