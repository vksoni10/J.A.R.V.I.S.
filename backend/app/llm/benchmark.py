"""Measure how fast and how reliable a model is on this computer.

Used by scripts/benchmark_llm.py. Results go to data/benchmarks/ and a table you can paste into
docs/benchmarks.md, so choosing a default model is based on numbers, not guesses.
"""

from __future__ import annotations

import json
import statistics
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.exceptions import JarvisError
from app.llm.intents import IntentResult, intent_system_prompt
from app.llm.ollama_client import OllamaClient
from app.llm.prompts import build_system_prompt
from app.llm.structured_output import generate_structured
from app.llm.types import ChatMessage, ChatOptions, ChatResult

# (name, prompt, maximum tokens to generate)
CHAT_PROMPTS: list[tuple[str, str, int]] = [
    ("short answer", "In one sentence, what is a database index?", 60),
    ("explanation", "Explain how a hash map works to a beginner, in about 120 words.", 200),
    ("summary", "Summarise the idea of retrieval-augmented generation in 3 bullet points.", 150),
]

# (message, expected intent)
INTENT_CASES: list[tuple[str, str]] = [
    ("Hey, how are you doing today?", "chat"),
    ("Remind me to call mum tomorrow at 6pm", "tasks"),
    ("Find the latest news about open source language models", "research"),
    ("What does my uploaded contract say about termination?", "documents"),
    ("Open the calculator", "computer"),
    ("Fix this Python error: IndexError: list index out of range", "coding"),
    ("Remember that I prefer dark mode in every app", "memory"),
    ("Explain how binary search works", "coding"),
]


@dataclass
class RunResult:
    name: str
    first_token_ms: float | None
    total_ms: float
    tokens_per_second: float
    completion_tokens: int


@dataclass
class ModelBenchmark:
    model: str
    load_ms: float = 0.0
    model_size_bytes: int = 0
    loaded_ram_bytes: int = 0
    loaded_vram_bytes: int = 0
    runs: list[RunResult] = field(default_factory=list)
    json_valid: int = 0
    intent_correct: int = 0
    intent_total: int = 0
    error: str | None = None

    @property
    def median_first_token_ms(self) -> float | None:
        values = [r.first_token_ms for r in self.runs if r.first_token_ms is not None]
        return statistics.median(values) if values else None

    @property
    def median_tokens_per_second(self) -> float | None:
        values = [r.tokens_per_second for r in self.runs if r.tokens_per_second > 0]
        return statistics.median(values) if values else None


async def benchmark_model(
    client: OllamaClient,
    model: str,
    *,
    runs: int = 2,
    progress: Callable[[str], None] | None = None,
) -> ModelBenchmark:
    """Run the chat prompts `runs` times each, then the structured-output cases once."""
    say = progress or (lambda _message: None)
    result = ModelBenchmark(model=model)
    system = ChatMessage("system", build_system_prompt())
    try:
        say(f"{model}: loading and warming up")
        warm = await client.chat(model, [system, ChatMessage("user", "Say hi.")])
        result.load_ms = warm.stats.load_ms
        model_info = next((item for item in await client.list_models() if item.name == model), None)
        running = next((item for item in await client.running_models() if item.name == model), None)
        if model_info is not None:
            result.model_size_bytes = model_info.size_bytes
        if running is not None:
            result.loaded_vram_bytes = running.size_vram_bytes
            result.loaded_ram_bytes = max(0, running.size_bytes - running.size_vram_bytes)

        for name, prompt, limit in CHAT_PROMPTS:
            for run in range(runs):
                say(f"{model}: {name} (run {run + 1}/{runs})")
                reply = await client.chat(
                    model,
                    [system, ChatMessage("user", prompt)],
                    options=ChatOptions(num_predict=limit, temperature=0.2),
                )
                stats = reply.stats
                result.runs.append(
                    RunResult(
                        name=name,
                        first_token_ms=stats.first_token_ms,
                        total_ms=stats.total_ms,
                        tokens_per_second=stats.tokens_per_second,
                        completion_tokens=stats.completion_tokens,
                    )
                )

        async def chat_fn(messages: Sequence[ChatMessage], **kwargs: Any) -> ChatResult:
            return await client.chat(model, messages, **kwargs)

        for message, expected in INTENT_CASES:
            say(f"{model}: structured output -> {expected}")
            result.intent_total += 1
            try:
                intent = await generate_structured(
                    chat_fn,
                    [ChatMessage("system", intent_system_prompt()), ChatMessage("user", message)],
                    IntentResult,
                    max_repairs=0,  # measure the model as it is, without second chances
                )
            except JarvisError:
                continue
            result.json_valid += 1
            result.intent_correct += int(intent.intent == expected)
    except JarvisError as exc:
        result.error = exc.message
    return result


def render_markdown(benchmarks: list[ModelBenchmark]) -> str:
    """A table you can paste into docs/benchmarks.md."""
    lines = [
        "| Model | Disk (GB) | RAM allocation (GB) | VRAM allocation (GB) | Load (s) | First token (ms, median) | Tokens/s (median) | Valid JSON | Intent correct |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for b in benchmarks:
        if b.error:
            lines.append(f"| {b.model} | failed: {b.error} | | | | |")
            continue
        first = b.median_first_token_ms
        speed = b.median_tokens_per_second
        lines.append(
            f"| {b.model} | {b.model_size_bytes / 1_000_000_000:.2f} | "
            f"{b.loaded_ram_bytes / 1_000_000_000:.2f} | {b.loaded_vram_bytes / 1_000_000_000:.2f} | "
            f"{b.load_ms / 1000:.1f} | "
            f"{'n/a' if first is None else f'{first:.0f}'} | "
            f"{'n/a' if speed is None else f'{speed:.1f}'} | "
            f"{b.json_valid}/{b.intent_total} | {b.intent_correct}/{b.intent_total} |"
        )
    return "\n".join(lines)


def write_results(benchmarks: list[ModelBenchmark], directory: Path) -> tuple[Path, Path]:
    """Save the raw numbers (JSON) and the table (Markdown). Returns both paths."""
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    json_path = directory / f"llm_benchmark_{stamp}.json"
    md_path = directory / f"llm_benchmark_{stamp}.md"
    payload = {
        "created_at": datetime.now(UTC).isoformat(),
        "models": [
            {
                **asdict(b),
                "median_first_token_ms": b.median_first_token_ms,
                "median_tokens_per_second": b.median_tokens_per_second,
            }
            for b in benchmarks
        ],
    }
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(benchmarks) + "\n", encoding="utf-8")
    return json_path, md_path
