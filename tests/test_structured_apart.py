"""1.8.2: data that a server sends only in `structuredContent` count as returned by the tool in the check on the answer.
Until 1.8.1 only the text was recorded: with "Found 2 trips." and the prices beside it, every price the agent cited
was reported as found in no tool output."""
import asyncio
import json
import os
import sys
from pathlib import Path

import pytest
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from tracetrim.grounding import unsupported
from tracetrim.proxy import structured_apart
from tracetrim.traces import load

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests/fixtures/summary_server.py"
sys.path.insert(0, str(FIXTURE.parent))
from summary_server import DATA  # noqa: E402

ANSWER = "TR-4410 costs 5250 and TR-4411 costs 6130; a third one would cost 7777."


def run(tool, *args):
    params = StdioServerParameters(command=sys.executable, cwd=str(ROOT), env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
                                   args=["-m", "tracetrim.cli", "proxy", "--upstream-cmd", f"{sys.executable} {FIXTURE}",
                                         "--quiet", *args])

    async def go():
        async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
            await s.initialize()
            res = await s.call_tool(tool, {})
            if "--auto" in args:
                await s.call_tool("tracetrim_done", {"answer": ANSWER})
            return res
    return asyncio.run(go())


@pytest.mark.parametrize("tool", ["trips", "trips_photo", "trips_text"])
def test_values_of_the_structured_copy_are_supported_and_invented_ones_are_not(tmp_path, tool):
    res = run(tool, "--auto", str(tmp_path))
    # What the client receives is the server's, as before.
    assert res.structured_content == DATA
    if tool != "trips_text":
        assert res.content[0].text == "Found 2 trips."
    trace = load(next((tmp_path / "traces").glob("run-*.jsonl")))
    checked, missing = unsupported(trace)
    assert checked == 5 and missing == ["7777"]
    report = json.loads((tmp_path / "report.json").read_text())
    assert report["grounding"]["runs"][0]["unsupported"] == ["7777"]


def test_only_what_the_text_does_not_carry_is_recorded(tmp_path):
    for tool, kept in (("trips", True), ("trips_photo", True), ("trips_text", False)):
        run(tool, "--record", str(tmp_path / f"{tool}.jsonl"))
        call = json.loads((tmp_path / f"{tool}.jsonl").read_text().splitlines()[0])
        assert (call.get("structured") == DATA) is kept, tool


def test_structured_apart():
    assert structured_apart("Found 2 trips.", DATA) == DATA
    assert structured_apart(json.dumps(DATA, indent=2), DATA) is None
    assert structured_apart("a page", {"result": "a page"}) is None
    assert structured_apart("a page", None) is None


def test_a_trace_without_the_key_reads_as_before(tmp_path):
    p = tmp_path / "t.jsonl"
    p.write_text('{"kind": "call", "tool": "trips", "arguments": {}, "output": "Found 2 trips."}\n'
                 + json.dumps({"kind": "message", "text": ANSWER}) + "\n")
    t = load(p)
    assert t.calls[0].structured is None and unsupported(t)[1] == ["4410", "5250", "4411", "6130", "7777"]
