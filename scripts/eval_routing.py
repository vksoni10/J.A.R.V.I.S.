"""Measure how well JARVIS classifies requests with a real model.

    python scripts/eval_routing.py                                  # configured model, all modes
    python scripts/eval_routing.py --models qwen2.5:3b qwen3:4b
    python scripts/eval_routing.py --mode hybrid --show-errors

Modes:
    rules   the fast rules only (when unsure, their best guess)
    llm     the language model decides every request
    hybrid  rules when they are sure, the model otherwise: what JARVIS really does

It scores two sets: the development set the rules were built on, and the hold-out set they
never saw. Trust the hold-out numbers.
"""

import argparse
import asyncio
import json
import sys
import time
from functools import partial
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
EVAL_DIR = BACKEND_DIR / "tests" / "eval"
SETS = {"dev": "routing_eval.json", "holdout": "routing_holdout.json"}


async def evaluate(models: list[str], modes: list[str], show_errors: bool) -> int:
    from app.agents.router import RuleRouter
    from app.agents.supervisor import Supervisor
    from app.config import get_settings
    from app.llm.ollama_client import OllamaClient
    from app.llm.structured_output import generate_structured

    settings = get_settings()
    client = OllamaClient(settings.ollama_base_url)

    class Backend:
        """Lets the Supervisor use a model directly, without the database."""

        def __init__(self, default_model: str) -> None:
            self.default_model = default_model

        async def structured(self, messages, model_cls, *, max_repairs=1, model=None):
            chat = partial(client.chat, model or self.default_model)
            return await generate_structured(chat, messages, model_cls, max_repairs=max_repairs)

    try:
        if await client.version() is None and any(m != "rules" for m in modes):
            print(
                f"Cannot reach Ollama at {settings.ollama_base_url}. Start it, or use --mode rules."
            )
            return 1
        sets = {
            name: json.loads((EVAL_DIR / file).read_text(encoding="utf-8"))["cases"]
            for name, file in SETS.items()
        }
        rows = []
        for model in models if any(m != "rules" for m in modes) else [models[0]]:
            for mode in modes:
                if mode == "rules":
                    supervisor = Supervisor(RuleRouter())
                elif mode == "llm":
                    supervisor = Supervisor(
                        RuleRouter(),
                        Backend(model),
                        confidence_threshold=1.01,
                        llm_timeout_seconds=60,
                    )
                else:
                    supervisor = Supervisor(RuleRouter(), Backend(model), llm_timeout_seconds=60)
                for set_name, cases in sets.items():
                    correct = plan_correct = model_calls = 0
                    latencies: list[float] = []
                    mistakes = []
                    for case in cases:
                        started = time.perf_counter()
                        decision = await supervisor.decide(case["text"])
                        elapsed = time.perf_counter() - started
                        if decision.source in ("llm", "fallback"):
                            model_calls += 1
                            latencies.append(elapsed)
                        if decision.intent == case["intent"]:
                            correct += 1
                        else:
                            mistakes.append(
                                (case["text"], case["intent"], decision.intent, decision.source)
                            )
                        plan_correct += decision.needs_plan == case["needs_plan"]
                    n = len(cases)
                    avg = f"{1000 * sum(latencies) / len(latencies):.0f} ms" if latencies else "-"
                    rows.append(
                        (
                            model if mode != "rules" else "-",
                            mode,
                            set_name,
                            n,
                            correct,
                            plan_correct,
                            model_calls,
                            avg,
                        )
                    )
                    if show_errors:
                        for text, want, got, source in mistakes:
                            print(
                                f"  [{model if mode != 'rules' else 'rules'} / {mode} / {set_name}] wanted {want}, got {got} ({source}): {text}"
                            )
    finally:
        await client.aclose()

    print(
        f"\n{'model':<14}{'mode':<8}{'set':<9}{'intent accuracy':<20}{'plan flag':<12}{'model calls':<13}{'avg model time'}"
    )
    for model, mode, set_name, n, correct, plan_ok, calls, avg in rows:
        print(
            f"{model:<14}{mode:<8}{set_name:<9}{f'{correct}/{n} ({100 * correct / n:.0f}%)':<20}{f'{plan_ok}/{n}':<12}{calls:<13}{avg}"
        )
    print(
        "\nTrust the 'holdout' rows: the rules were tuned on 'dev'. Paste the table into docs/benchmarks.md."
    )
    return 0


def main() -> int:
    sys.path.insert(0, str(BACKEND_DIR))
    parser = argparse.ArgumentParser(description="JARVIS routing evaluation")
    parser.add_argument(
        "--models",
        nargs="*",
        default=[],
        help="models to test (default: the configured chat model)",
    )
    parser.add_argument("--mode", choices=["rules", "llm", "hybrid", "all"], default="all")
    parser.add_argument(
        "--show-errors", action="store_true", help="list every misclassified request"
    )
    args = parser.parse_args()

    from app.config import get_settings

    models = args.models or [get_settings().ollama_model]
    modes = ["rules", "llm", "hybrid"] if args.mode == "all" else [args.mode]
    return asyncio.run(evaluate(models, modes, args.show_errors))


if __name__ == "__main__":
    sys.exit(main())
