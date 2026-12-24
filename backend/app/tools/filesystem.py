"""The first allowlisted file tool, kept behind path and permission checks."""

from __future__ import annotations

import asyncio

from pydantic import BaseModel, ConfigDict, Field

from app.config import Settings, split_list
from app.security.path_guard import resolve_allowed_path
from app.tools.registry import Tool, ToolRegistry


class WriteTextFileInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1, max_length=1000)
    content: str = Field(max_length=100_000)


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
    return registry
