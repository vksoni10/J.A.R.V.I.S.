"""The first allowlisted file tool, kept behind path and permission checks."""

from __future__ import annotations

import asyncio

from pydantic import BaseModel, ConfigDict, Field

from app.automation.code_sandbox import run_python
from app.automation.file_manager import execute_organization
from app.config import Settings, split_list
from app.security.path_guard import resolve_allowed_path
from app.tools.registry import Tool, ToolRegistry


class WriteTextFileInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1, max_length=1000)
    content: str = Field(max_length=100_000)


class MoveAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = Field(min_length=1, max_length=1000)
    destination: str = Field(min_length=1, max_length=1000)


class OrganizeDownloadsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    root: str = Field(min_length=1, max_length=1000)
    moves: list[MoveAction] = Field(max_length=500)


class PythonSandboxInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(min_length=1, max_length=5000)


def build_tool_registry(settings: Settings) -> ToolRegistry:
    registry = ToolRegistry()

    async def write_text_file(value: BaseModel) -> str:
        request = WriteTextFileInput.model_validate(value)
        roots = split_list(settings.allowed_directories)
        target = resolve_allowed_path(request.path, roots)
        if not target.parent.is_dir():
            raise ValueError("parent directory does not exist")
        await asyncio.to_thread(target.write_text, request.content, encoding="utf-8")
        return str(target)

    registry.register(
        Tool(
            name="write_text_file",
            description="Write UTF-8 text to a file inside an allowed directory.",
            permission="write_files",
            input_model=WriteTextFileInput,
            handler=write_text_file,
            sensitive=True,
        )
    )

    async def organize_downloads(value: BaseModel) -> dict[str, int]:
        request = OrganizeDownloadsInput.model_validate(value)
        return await asyncio.to_thread(
            execute_organization,
            request.root,
            [item.model_dump() for item in request.moves],
            settings,
        )

    registry.register(
        Tool(
            name="organize_downloads",
            description="Move allowlisted Downloads files into extension-based folders after approval.",
            permission="write_files",
            input_model=OrganizeDownloadsInput,
            handler=organize_downloads,
            sensitive=True,
        )
    )

    async def run_sandbox(value: BaseModel) -> str:
        request = PythonSandboxInput.model_validate(value)
        return await asyncio.to_thread(run_python, request.code)

    registry.register(
        Tool(
            name="run_sandboxed_python",
            description="Run a small Python calculation in a restricted, timed subprocess.",
            permission="execute_tools",
            input_model=PythonSandboxInput,
            handler=run_sandbox,
            sensitive=True,
        )
    )
    return registry
