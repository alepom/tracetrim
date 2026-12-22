"""An upstream MCP server that writes a sentence in the text and the data only in `structuredContent`, as many real
servers do (docs/measures-mcp-servers.md). `trips_photo` adds an image; `trips_text` sends the same data as JSON text."""
import asyncio
import json

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

DATA = {"trips": [{"code": "TR-4410", "price": 5250, "ship": "Aurora"}, {"code": "TR-4411", "price": 6130, "ship": "Boreal"}]}
NAMES = ("trips", "trips_photo", "trips_text", "trips_drawn")
UI = {"ui": {"resourceUri": "ui://trips.html"}}      # an interface reads the results of this one


async def list_tools(ctx, params):
    return types.ListToolsResult(tools=[types.Tool(name=n, description=n, inputSchema={"type": "object"},
                                                   **({"_meta": UI} if n == "trips_drawn" else {})) for n in NAMES])


async def call_tool(ctx, params):
    text = json.dumps(DATA) if params.name in ("trips_text", "trips_drawn") else "Found 2 trips."
    content = [types.TextContent(type="text", text=text)]
    if params.name == "trips_photo":
        content.append(types.ImageContent(type="image", data="iVBORw0KGgo=", mimeType="image/png"))
    return types.CallToolResult(content=content, structuredContent=DATA)


async def main():
    server = Server("summary", on_list_tools=list_tools, on_call_tool=call_tool)
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
