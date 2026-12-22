"""An MCP server (stdio) that lists and answers exactly what a recorded one did. `python recorded_server.py FILE`."""
import asyncio
import json
import sys
from pathlib import Path

import mcp.types as types
from mcp.server import Server
from mcp.server.stdio import stdio_server

REC = json.loads(Path(sys.argv[1]).read_text())
ANSWERS = {(c["tool"], json.dumps(c["arguments"], sort_keys=True)): c["result"] for c in REC["calls"] if "result" in c}


async def list_tools(ctx, params):
    return types.ListToolsResult(tools=[types.Tool.model_validate(t) for t in REC["tools"]])


async def call_tool(ctx, params):
    return types.CallToolResult.model_validate(ANSWERS[(params.name, json.dumps(params.arguments or {}, sort_keys=True))])


async def main():
    server = Server("recorded", on_list_tools=list_tools, on_call_tool=call_tool)
    async with stdio_server() as (r, w):
        await server.run(r, w, server.create_initialization_options())

asyncio.run(main())
