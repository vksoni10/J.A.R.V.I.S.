"""Run the existing permission-controlled tool registry through local in-process MCP."""

from __future__ import annotations

import asyncio
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session

from app.tools.registry import ToolRegistry


class MCPToolBridge:
    """Expose registered tools through MCP discovery and calls without a network listener."""

    def __init__(self, registry: ToolRegistry, *, timeout_seconds: float = 10) -> None:
        self.server = FastMCP("jarvis-local-tools")
        self.timeout_seconds = timeout_seconds
        self._tools = {name: registry.get(name) for name in registry.names()}
        for tool in self._tools.values():
            self.server.add_tool(self._handler(tool), name=tool.name, description=tool.description)

    @staticmethod
    def _handler(tool: Any) -> Any:
        async def invoke(arguments: dict[str, Any]) -> dict[str, Any]:
            validated = tool.input_model.model_validate(arguments)
            result = await tool.handler(validated)
            return {"result": result}

        return invoke

    async def list_tools(self) -> list[dict[str, str]]:
        async with create_connected_server_and_client_session(self.server) as session:
            await session.initialize()
            response = await asyncio.wait_for(session.list_tools(), timeout=self.timeout_seconds)
            return [
                {"name": item.name, "description": item.description or ""}
                for item in response.tools
            ]

    async def call(self, name: str, arguments: dict[str, Any]) -> Any:
        async with create_connected_server_and_client_session(self.server) as session:
            await session.initialize()
            result = await asyncio.wait_for(
                session.call_tool(name, {"arguments": arguments}), timeout=self.timeout_seconds
            )
            if result.isError:
                detail = "; ".join(item.text for item in result.content if hasattr(item, "text"))
                raise RuntimeError(f"The MCP tool returned an error: {detail[:300]}")
            if result.structuredContent is not None:
                return result.structuredContent.get("result", result.structuredContent)
            return result.content
