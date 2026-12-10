"""Measure model speed and reliability on this computer.

    python scripts/benchmark_llm.py                         # the configured model
    python scripts/benchmark_llm.py --models qwen2.5:3b qwen3:4b --runs 3

Results are saved in data/benchmarks/ and a table is printed for docs/benchmarks.md.
"""

import argparse
import asyncio
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"


async def run(models: list[str], runs: int, output_dir: Path) -> int:
    from app.config import get_settings
    from app.llm.benchmark import benchmark_model, render_markdown, write_results
    from app.llm.ollama_client import OllamaClient

    settings = get_settings()
    client = OllamaClient(settings.ollama_base_url)
    try:
        if await client.version() is None:
            print(f"Cannot reach Ollama at {settings.ollama_base_url}. Start the Ollama app first.")
            return 1
        chosen = models or [settings.ollama_model]
        results = []
        for model in chosen:
            results.append(await benchmark_model(client, model, runs=runs, progress=print))
            await client.unload(model)  # free memory before measuring the next model
    finally:
        await client.aclose()

    json_path, md_path = write_results(results, output_dir)
    print("\n" + render_markdown(results))
    print(f"\nSaved: {json_path}\n       {md_path}")
    print("Paste the table into docs/benchmarks.md.")
    return 0


def main() -> int:
    sys.path.insert(0, str(BACKEND_DIR))
    parser = argparse.ArgumentParser(description="JARVIS model benchmark")
    parser.add_argument(
        "--models", nargs="*", default=[], help="model names (default: configured model)"
    )
    parser.add_argument("--runs", type=int, default=2, help="runs per prompt (default 2)")
    parser.add_argument("--output-dir", type=Path, default=REPO_ROOT / "data" / "benchmarks")
    args = parser.parse_args()
    return asyncio.run(run(args.models, args.runs, args.output_dir))


if __name__ == "__main__":
    sys.exit(main())
