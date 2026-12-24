from pydantic import BaseModel

from app.tools.mcp_bridge import MCPToolBridge
from app.tools.registry import Tool, ToolRegistry


class EchoInput(BaseModel):
    text: str


async def test_mcp_discovers_and_invokes_registered_local_tool() -> None:
    registry = ToolRegistry()

    async def echo(value: BaseModel) -> str:
        return EchoInput.model_validate(value).text

    registry.register(Tool("echo", "Return text", "read_documents", EchoInput, echo))
    bridge = MCPToolBridge(registry)
    tools = await bridge.list_tools()
    assert tools == [{"name": "echo", "description": "Return text"}]
    assert await bridge.call("echo", {"text": "hello"}) == "hello"
