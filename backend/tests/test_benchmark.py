"""Tests for the benchmark runner and its report formatting."""

import json
from pathlib import Path

from fake_ollama import FakeOllama

from app.llm.benchmark import (
    INTENT_CASES,
    ModelBenchmark,
    RunResult,
    benchmark_model,
    render_markdown,
    write_results,
)
from app.llm.ollama_client import OllamaClient


def sample() -> ModelBenchmark:
    return ModelBenchmark(
        model="qwen2.5:3b",
        load_ms=1500,
        runs=[
            RunResult("a", 100.0, 900.0, 70.0, 50),
            RunResult("b", 300.0, 1200.0, 80.0, 60),
            RunResult("c", 200.0, 1000.0, 75.0, 55),
        ],
        model_size_bytes=3_000_000_000,
        loaded_ram_bytes=900_000_000,
        loaded_vram_bytes=2_100_000_000,
        json_valid=8,
        intent_correct=7,
        intent_total=8,
    )


def test_medians_ignore_missing_values() -> None:
    bench = sample()
    assert bench.median_first_token_ms == 200.0
    assert bench.median_tokens_per_second == 75.0
    assert ModelBenchmark(model="x").median_first_token_ms is None


def test_markdown_table_has_one_row_per_model() -> None:
    failed = ModelBenchmark(model="broken:1b", error="model not installed")
    table = render_markdown([sample(), failed]).splitlines()
    assert table[0].startswith("| Model |")
    assert table[2] == ("| qwen2.5:3b | 3.00 | 0.90 | 2.10 | 1.5 | 200 | 75.0 | 8/8 | 7/8 |")
    assert "failed: model not installed" in table[3]


def test_results_are_written_as_json_and_markdown(tmp_path: Path) -> None:
    json_path, md_path = write_results([sample()], tmp_path / "out")
    data = json.loads(json_path.read_text())
    assert data["models"][0]["model"] == "qwen2.5:3b"
    assert data["models"][0]["median_tokens_per_second"] == 75.0
    assert "qwen2.5:3b" in md_path.read_text()


async def test_a_full_benchmark_run_against_a_fake_server() -> None:
    fake = FakeOllama()
    client = OllamaClient("http://ollama.test", http_client=fake.client())
    expected = [intent for _, intent in INTENT_CASES]
    answers = [f'{{"intent": "{intent}"}}' for intent in expected]
    answers[6] = '{"intent": "chat"}'  # one wrong answer
    answers[7] = "this is not json"  # one invalid answer
    # warm-up + 3 chat prompts x 1 run, then the structured cases
    fake.queued_replies = ["hi", "a b", "c d", "e f", *answers]
    fake.loaded_models = [{"name": "qwen2.5:3b", "size": 3_000_000_000, "size_vram": 2_100_000_000}]
    messages: list[str] = []
    result = await benchmark_model(client, "qwen2.5:3b", runs=1, progress=messages.append)
    assert result.error is None
    assert len(result.runs) == 3 and result.load_ms == 200.0
    assert (result.json_valid, result.intent_correct, result.intent_total) == (7, 6, 8)
    assert (result.model_size_bytes, result.loaded_ram_bytes, result.loaded_vram_bytes) == (
        2_000_000_000,
        900_000_000,
        2_100_000_000,
    )
    assert messages and "warming up" in messages[0]


async def test_a_missing_model_is_reported_not_raised() -> None:
    fake = FakeOllama()
    client = OllamaClient("http://ollama.test", http_client=fake.client())
    result = await benchmark_model(client, "nonexistent:1b", runs=1)
    assert result.error is not None and "not installed" in result.error
