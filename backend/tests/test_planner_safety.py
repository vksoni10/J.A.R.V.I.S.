"""Tests for Step 11 plan validation, tool registration, and path safety."""

import pytest

from app.agents.planner import InvalidPlanError, validate_plan
from app.agents.tool_schemas import ExecutionPlan
from app.security.approval import action_hash
from app.security.path_guard import UnsafePathError, resolve_allowed_path
from app.tools.registry import Tool, ToolRegistry


def plan(data: dict) -> ExecutionPlan:
    return ExecutionPlan.model_validate(data)


def test_plan_orders_dependencies_and_rejects_unknown_tools() -> None:
    ready = plan(
        {
            "steps": [
                {
                    "id": "write",
                    "description": "Write file",
                    "tool": "write_file",
                    "depends_on": ["draft"],
                },
                {"id": "draft", "description": "Prepare text", "tool": "draft_text"},
            ]
        }
    )
    assert validate_plan(ready, {"write_file", "draft_text"}) == ["draft", "write"]
    with pytest.raises(InvalidPlanError, match="unknown tool"):
        validate_plan(ready, {"draft_text"})


def test_plan_rejects_cycles_and_duplicate_ids() -> None:
    cyclic = plan(
        {
            "steps": [
                {"id": "a", "description": "A", "tool": "x", "depends_on": ["b"]},
                {"id": "b", "description": "B", "tool": "x", "depends_on": ["a"]},
            ]
        }
    )
    with pytest.raises(InvalidPlanError, match="cycle"):
        validate_plan(cyclic, {"x"})
    duplicate = plan(
        {
            "steps": [
                {"id": "same", "description": "A", "tool": "x"},
                {"id": "same", "description": "B", "tool": "x"},
            ]
        }
    )
    with pytest.raises(InvalidPlanError, match="unique"):
        validate_plan(duplicate, {"x"})


def test_tool_registry_rejects_duplicate_names() -> None:
    async def handler(_value):
        return None

    registry = ToolRegistry()
    item = Tool("read", "Read", "read_documents", ExecutionPlan, handler)
    registry.register(item)
    with pytest.raises(ValueError, match="already registered"):
        registry.register(item)


def test_action_hash_is_stable_and_binds_identity_and_arguments() -> None:
    assert action_hash(1, "write", {"path": "a", "text": "b"}) == action_hash(
        1, "write", {"text": "b", "path": "a"}
    )
    assert action_hash(1, "write", {"path": "a"}) != action_hash(2, "write", {"path": "a"})


def test_path_guard_allows_children_and_rejects_escape_and_symlink(tmp_path) -> None:
    root = tmp_path / "allowed"
    root.mkdir()
    assert resolve_allowed_path(root / "note.txt", [root]) == root / "note.txt"
    with pytest.raises(UnsafePathError):
        resolve_allowed_path(tmp_path / "outside.txt", [root])

    outside = tmp_path / "outside"
    outside.mkdir()
    link = root / "link"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation is unavailable")
    with pytest.raises(UnsafePathError, match="symbolic links"):
        resolve_allowed_path(link / "file.txt", [root])
