"""1.9: data that are not the JSON of a result's text (tracetrim.results), and the proxy with `--structured`."""
import asyncio
import json
import os
import sys
from pathlib import Path

import pytest
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from tracetrim.projection import Projection
from tracetrim.results import read, server_texts, unread
from tracetrim.traces import Event, Trace, load

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests/fixtures/summary_server.py"
sys.path.insert(0, str(FIXTURE.parent))
from summary_server import DATA, FULL, NOTE  # noqa: E402


# ---------------------------------------------------------------- reading and writing

def test_a_sentence_and_its_data():
    r = read(["Found 8 trips."], FULL)
    assert r.form == "sentence" and r.data == FULL
    assert r.write(["Found 8 trips."], {"trips": []}, "\n[trimmed] x") == ["Found 8 trips.\n[trimmed] x"]


@pytest.mark.parametrize("texts, structured", [
    ([json.dumps({"result": "a page " * 90})], {"result": "a page " * 90}),    # a page in a field
    (["TR-4410 Aurora 5250, TR-4411 Boreal 6130, " * 30], DATA),               # the same data told in prose
    (["Intro " + json.dumps({"trips": [{"code": "OTHER"}]}) + " x" * 400], DATA),   # two copies that differ
    (["Found 2 trips."], None), ([], DATA), (["ok"], {"status": "done"}), (["ok"], {}),
])
def test_when_not_sure_nothing_is_read(texts, structured):
    assert read(texts, structured) is None


def test_the_embedded_copy_is_replaced_in_place():
    text = "Before {braces} first.\n" + json.dumps({"note": NOTE, "output": json.dumps(FULL["trips"]), "n": 8}) + "\nafter"
    r = read(["caption", text], FULL)
    assert r.form == "embedded" and r.block == 1
    new = r.write(["caption", text], {"note": NOTE, "trips": [{"code": "TR-4410"}]}, "\n[trimmed] x")
    assert new[0] == "caption" and new[1].startswith("Before {braces} first.\n{") and new[1].endswith("}\nafter\n[trimmed] x")
    value = json.loads(new[1][new[1].index('{"note'):new[1].rindex("}") + 1])
    assert json.loads(value["output"]) == [{"code": "TR-4410"}] and value["note"] == NOTE and value["n"] == 8
    # a value both copies carry goes away from both
    assert "note" not in r.write(["caption", text], {"trips": []}, "")[1].split("\n")[1][:12]


def test_the_same_json_inside_a_text():
    text = "Results:\n" + json.dumps(DATA)
    r = read([text], DATA)
    assert r.names is True and r.write([text], {"trips": []}, "", True) == ['Results:\n{"trips":[]}']


# ---------------------------------------------------------------- the texts of a server

def trace(*outputs, beside=None):
    return Trace("t", [Event("call", "{}", "t", o, beside=beside) for o in outputs] + [Event("message", "done")])


def test_server_texts_are_the_same_in_every_call():
    one, two = json.dumps({"note": NOTE, "rows": [1]}), json.dumps({"note": NOTE, "rows": [2]})
    assert server_texts([trace(one, two)]) == {"t": {"note"}}
    assert server_texts([trace(one)]) == {}                                        # once is not enough to tell
    assert server_texts([trace(one, json.dumps({"note": NOTE + "!", "rows": [2]}))]) == {}   # it changes: data
    assert server_texts([trace(json.dumps({"note": NOTE}), json.dumps({"note": NOTE}))]) == {}   # nothing beside it


def test_unread_counts_what_the_option_would_read():
    assert unread([trace("Found 8 trips.", beside=json.dumps(FULL))], len)[0]["calls"] == 1
    assert unread([trace("Found 8 trips."), trace(json.dumps(FULL))], len) == []


# ---------------------------------------------------------------- behind the proxy

def session(args, steps):
    params = StdioServerParameters(command=sys.executable, cwd=str(ROOT), env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
                                   args=["-m", "tracetrim.cli", "proxy", "--upstream-cmd", f"{sys.executable} {FIXTURE}",
                                         "--quiet", *args])

    async def go():
        async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
            await s.initialize()
            await s.list_tools()
            return [await s.call_tool(*x) if callable(getattr(x, "__iter__", None)) else x for x in steps]
    return asyncio.run(go())


def runs(tool, *args):
    done = ("tracetrim_done", {"answer": "TR-4410 costs 5250, TR-4411 costs 6130 on the Aurora and the Boreal."})
    return session(args, [(tool, {}), done] * 2 + [(tool, {})])


def test_off_by_default_and_the_report_says_what_it_does_not_read(tmp_path):
    out = runs("trips_full", "--auto", str(tmp_path), "--min-runs", "2")
    assert out[4].content[0].text == "Found 8 trips." and out[4].structured_content == FULL
    rep = json.loads((tmp_path / "report.json").read_text())
    [s] = [s for s in rep["suggestions"] if s["rule"] == "unread-data"]
    assert s["tool"] == "trips_full" and s["action"]["type"] == "read_structured" and all(s[x] for x in ("en", "it", "es", "fr", "zh"))


def test_data_beside_a_sentence_are_learned_from_and_trimmed(tmp_path):
    out = runs("trips_full", "--structured", "--auto", str(tmp_path), "--min-runs", "2")
    for whole in (out[0], out[2]):
        assert whole.content[0].text == "Found 8 trips." and whole.structured_content == FULL
    text, data = out[4].content[0].text, out[4].structured_content
    assert text.startswith("Found 8 trips.\n[trimmed] call_id=") and "trips[].terms" in text or "trips[]" in text
    assert "terms" not in json.dumps(data) and [t["price"] for t in data["trips"]] == [5250, 6130] * 4
    # the words of the server stay, and the report names them
    assert data["note"] == NOTE
    rep = json.loads((tmp_path / "report.json").read_text())
    assert rep["server_texts"] == [{"tool": "trips_full", "field": "note"}] and not rep["unread"]
    page = (tmp_path / "report.html").read_text()
    assert "words of the server" in page and "parole del server" in page
    # the trace holds the data, and the sentence beside them
    t = load(tmp_path / "traces/run-0001.jsonl")
    assert json.loads(t.calls[0].output) == FULL and t.calls[0].beside == "Found 8 trips."


def test_the_note_goes_when_the_operator_says_so(tmp_path):
    out = runs("trips_full", "--structured", "--no-keep-server-text", "--auto", str(tmp_path), "--min-runs", "2")
    assert "note" not in out[4].structured_content
    assert json.loads((tmp_path / "report.config.json").read_text())["auto"]["keep_server_text"] is False


def test_images_stay_and_an_interface_keeps_its_copy(tmp_path):
    out = runs("trips_embedded", "--structured", "--auto", str(tmp_path), "--min-runs", "2")
    first, last = out[0], out[4]
    assert [c.type for c in last.content] == [c.type for c in first.content] == ["text", "image", "text", "image"]
    assert last.content[1:] == first.content[1:] and (last.meta or {}).get("trace_id") == "x-1"
    assert last.structured_content == FULL                      # what the interface reads
    text = last.content[0].text
    assert text.startswith("READ THIS FIRST.\n{") and "\n[trimmed] call_id=" in text and "no refund" not in text.split("\n[trimmed]")[0]
    assert "TR-4411" in text and NOTE.strip()[:40] in text


def test_expand_gives_back_what_was_beside_the_text(tmp_path):
    Projection("prudent", "full", {"trips_full": {"note", "trips[].code"}},
               {"trips_full": {"note", "trips[].code", "trips[].price", "trips[].ship", "trips[].deck", "trips[].terms"}}).save(tmp_path / "p.json")
    (tmp_path / "c.json").write_text(json.dumps({"format": "tracetrim/config@1", "projection": "p.json", "compact": True,
                                                 "tools": {"trips_full": {"trim": "prudent", "expand": True}}}))
    params = StdioServerParameters(command=sys.executable, cwd=str(ROOT), env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
                                   args=["-m", "tracetrim.cli", "proxy", "--upstream-cmd", f"{sys.executable} {FIXTURE}", "--quiet",
                                         "--structured", "--config", str(tmp_path / "c.json")])

    async def go():
        async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
            await s.initialize()
            res = await s.call_tool("trips_full", {})
            cid = res.content[0].text.split("call_id=")[1].split()[0]
            back = await s.call_tool("expand", {"call_id": cid, "fields": ["trips[].price", "trips[].ship"]})
            return res, back.content[0].text
    res, back = asyncio.run(go())
    assert '"price"' not in json.dumps(res.structured_content) and "5250" in back and "Boreal" in back
