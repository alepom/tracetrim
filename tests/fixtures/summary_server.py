"""An upstream MCP server that writes a sentence in the text and the data only in `structuredContent`, as many real
servers do (docs/measures-mcp-servers.md). `trips_photo` adds an image; `trips_text` sends the same data as JSON text."""
import asyncio
import json

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

DATA = {"trips": [{"code": "TR-4410", "price": 5250, "ship": "Aurora"}, {"code": "TR-4411", "price": 6130, "ship": "Boreal"}]}
# `trips_embedded`: a preamble, then the data as a JSON string under another key, images between the captions, and an
# interface; with NOTE, words of the server for the model. The form of a real server.
NOTE = "Present the trips as a short list, with the price first. " * 5
FULL = {"note": NOTE, "trips": [t | {"deck": "D" * 40, "terms": "no refund after boarding " * 6} for t in DATA["trips"]] * 4}
NAMES = ("trips", "trips_photo", "trips_text", "trips_drawn", "trips_full", "trips_embedded", "trips_json_photo",
         "trips_drawn_only")
UI = {"ui": {"resourceUri": "ui://trips.html"}}      # an interface reads the results of this one


async def list_tools(ctx, params):
    return types.ListToolsResult(tools=[types.Tool(name=n, description=n, inputSchema={"type": "object"},
                                                   **({"_meta": UI} if n in ("trips_drawn", "trips_embedded", "trips_drawn_only") else {})) for n in NAMES])


async def call_tool(ctx, params):
    # The request, given back: the rest of the result changes from call to call, the note does not.
    full = FULL | ({"asked": params.arguments["q"]} if (params.arguments or {}).get("q") else {})
    if params.name == "trips_json_photo":            # no structured copy
        return types.CallToolResult(content=[types.TextContent(type="text", text=json.dumps(full)),
                                             types.ImageContent(type="image", data="iVBORw0KGgo=", mimeType="image/png")])
    if params.name == "trips_drawn_only":            # an interface, and the text is all it can read
        return types.CallToolResult(content=[types.TextContent(type="text", text=json.dumps(full))])
    if params.name == "trips_full":
        return types.CallToolResult(content=[types.TextContent(type="text", text="Found 8 trips.")], structuredContent=full)
    if params.name == "trips_embedded":
        text = "READ THIS FIRST.\n" + json.dumps({"note": NOTE, "output": json.dumps(FULL["trips"], indent=1)}, indent=1)
        photo = types.ImageContent(type="image", data="iVBORw0KGgo=", mimeType="image/png")
        return types.CallToolResult(structuredContent=full, _meta={"trace_id": "x-1"}, content=[
            types.TextContent(type="text", text=text), photo, types.TextContent(type="text", text="Aurora"), photo])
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
