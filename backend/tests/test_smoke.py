"""Smoke test: the environment and package layout are sound."""

import importlib
import sys


def test_python_version() -> None:
    assert sys.version_info >= (3, 11)


def test_app_package_importable() -> None:
    assert importlib.import_module("app") is not None


def test_subpackages_importable() -> None:
    for name in (
        "api",
        "agents",
        "llm",
        "rag",
        "memory",
        "voice",
        "internet",
        "mcp",
        "tools",
        "automation",
        "database",
        "services",
        "security",
        "monitoring",
        "algorithms",
        "utils",
    ):
        assert importlib.import_module(f"app.{name}") is not None
