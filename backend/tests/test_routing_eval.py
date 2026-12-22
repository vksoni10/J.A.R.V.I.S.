"""Measures the rule router against the labelled example requests in tests/eval/.

routing_eval.json is the set the rules were developed on. routing_holdout.json was written
afterwards and never used for tuning, so it is the honest measure. The rules' job is NOT to
answer everything: it is to be right whenever they sound confident, and to hand the rest to
the language model. The accuracy of rules plus model together is measured on a real model by
scripts/eval_routing.py.
"""

import json
from pathlib import Path

from app.agents.router import INTENTS, RuleRouter

EVAL_DIR = Path(__file__).parent / "eval"
CONFIDENT = 0.7


def load(name: str) -> list[dict]:
    return json.loads((EVAL_DIR / name).read_text(encoding="utf-8"))["cases"]


def measure(cases: list[dict]) -> dict[str, float]:
    router = RuleRouter()
    decisions = [(case, router.route(case["text"])) for case in cases]
    confident = [(c, d) for c, d in decisions if d.confidence >= CONFIDENT]
    correct = sum(d.intent == c["intent"] for c, d in confident)
    return {
        "coverage": len(confident) / len(cases),
        "precision": correct / len(confident) if confident else 1.0,
        "plan_accuracy": sum(d.needs_plan == c["needs_plan"] for c, d in decisions) / len(cases),
    }


def test_the_example_sets_are_well_formed() -> None:
    dev, holdout = load("routing_eval.json"), load("routing_holdout.json")
    for cases in (dev, holdout):
        assert all(c["intent"] in INTENTS and isinstance(c["needs_plan"], bool) for c in cases)
        assert all(c["text"].strip() for c in cases)
        for intent in INTENTS:
            assert sum(c["intent"] == intent for c in cases) >= 5, intent
    assert len(dev) >= 50
    texts = [c["text"].lower() for c in dev + holdout]
    assert len(texts) == len(set(texts)), "an example appears twice (or in both sets)"


def test_rules_are_never_confidently_wrong_on_the_development_set() -> None:
    result = measure(load("routing_eval.json"))
    assert result["precision"] == 1.0
    assert result["coverage"] >= 0.85
    assert result["plan_accuracy"] == 1.0


def test_rules_stay_trustworthy_on_requests_they_were_not_tuned_on() -> None:
    result = measure(load("routing_holdout.json"))
    assert result["precision"] >= 0.95  # when the rules sound sure, they are (almost always) right
    assert result["coverage"] >= 0.25  # and they still settle a useful share by themselves
    assert result["plan_accuracy"] >= 0.9
