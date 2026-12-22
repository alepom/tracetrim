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

def trace(*outputs, beside=None, aside=None, same=False):
    return Trace("t", [Event("call", json.dumps({"q": 0 if same else i}), "t", o, beside=beside, aside=aside) for i, o in enumerate(outputs)] + [Event("message", "done")])


def test_server_texts_are_the_same_in_every_call():
    one, two = json.dumps({"note": NOTE, "rows": [1]}), json.dumps({"note": NOTE, "rows": [2]})
    assert server_texts([trace(one, two)]) == {"t": {"note"}}
    assert server_texts([trace(one, two, same=True)]) == {}                        # the same request again
    assert server_texts([trace(one, one)]) == {}                                   # the same result again: a page is data
    assert server_texts([trace(one)]) == {}                                        # once is not enough to tell
    assert server_texts([trace(one, json.dumps({"note": NOTE + "!", "rows": [2]}))]) == {}   # it changes: data
    assert server_texts([trace(json.dumps({"note": NOTE}), json.dumps({"note": NOTE}))]) == {}   # nothing beside it


def test_unread_counts_what_the_option_would_read():
    assert unread([trace("Found 8 trips.", beside=json.dumps(FULL))], len)[0]["calls"] == 1
    assert unread([trace("Found 8 trips."), trace(json.dumps(FULL))], len) == []
    side = json.dumps(FULL)
    assert unread([trace("Found 8 trips.", beside=side, aside="interface")], len) == []      # its only copy stays whole
    assert unread([trace("", beside=side), trace("Error: no", beside=side)], len) == []
    assert unread([trace("[non-text content: image]", beside=side)], len) == []     # no text: nowhere to say it was cut
    assert unread([trace(side, aside="image")], len)[0]["calls"] == 1 and unread([trace(side, aside="resource")], len) == []


def test_a_container_removed_whole_is_absent_not_null():
    data = {"trips": [{"code": "A", "x": 1}], "facets": [{"n": 1}], "more": {"a": 1}}
    text = json.dumps({"n": 1, "trips": data["trips"], "facets_json": json.dumps(data["facets"]), "more": data["more"]})
    out = read([text], data).write([text], {"trips": [{"code": "A"}]}, "")[0]
    assert json.loads(out) == {"n": 1, "trips": [{"code": "A"}]}


def test_two_equal_lists_keep_their_names():
    data = {"a": [{"x": 1}], "b": [{"x": 1}]}
    text = json.dumps({"b": [{"x": 1}], "a": [{"x": 1}], "v": 1})
    assert json.loads(read([text], data).write([text], {"a": [{"x": 1}]}, "")[0]) == {"a": [{"x": 1}], "v": 1}


def test_a_long_text_around_the_data_may_tell_them_again():
    text = json.dumps(DATA) + "\n" + "TR-4410 Aurora 5250. " * 20
    assert read([text], DATA) is None
    assert read([json.dumps(DATA), "a caption"], None) and read([json.dumps(DATA), "TR-4410 Aurora 5250. " * 20], None) is None


def test_hostile_texts_are_left_alone_and_quickly():
    deep = "[" * 200_000
    assert read([deep], DATA) is None and read(["x " + deep], FULL) is None and server_texts([trace(deep, deep)]) == {}
    assert unread([trace(deep, beside=json.dumps(FULL))], len) == []
    from tracetrim.proxy import structured_apart
    assert structured_apart(deep, DATA) == DATA
    import time
    text = '{"a": ' * 15 + "[" + "1," * 1_500_000                 # 3 MB, never closed
    start = time.perf_counter()
    read([text], DATA)
    assert time.perf_counter() - start < 2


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
    ask = [(tool, {"q": q}) for q in ("north", "south", "east")]
    done = ("tracetrim_done", {"answer": "TR-4410 costs 5250, TR-4411 costs 6130 on the Aurora and the Boreal."})
    return session(args, [ask[0], done, ask[1], done, ask[2]])


def test_off_by_default_and_the_report_says_what_it_does_not_read(tmp_path):
    out = runs("trips_full", "--auto", str(tmp_path), "--min-runs", "2")
    assert out[4].content[0].text == "Found 8 trips." and out[4].structured_content == FULL | {"asked": "east"}
    rep = json.loads((tmp_path / "report.json").read_text())
    [s] = [s for s in rep["suggestions"] if s["rule"] == "unread-data"]
    assert s["tool"] == "trips_full" and s["action"]["type"] == "read_structured" and all(s[x] for x in ("en", "it", "es", "fr", "zh"))


def test_data_beside_a_sentence_are_learned_from_and_trimmed(tmp_path):
    out = runs("trips_full", "--structured", "--auto", str(tmp_path), "--min-runs", "2")
    for whole, asked in ((out[0], "north"), (out[2], "south")):
        assert whole.content[0].text == "Found 8 trips." and whole.structured_content == FULL | {"asked": asked}
    text, data = out[4].content[0].text, out[4].structured_content
    assert text.startswith("Found 8 trips.\n[trimmed] call_id=") and "trips[].terms" in text or "trips[]" in text
    assert "terms" not in json.dumps(data) and [t["price"] for t in data["trips"]] == [5250, 6130] * 4
    # the words of the server stay, and the report names them
    assert data["note"] == NOTE
    rep = json.loads((tmp_path / "report.json").read_text())
    [x] = rep["server_texts"]
    assert (x["tool"], x["field"]) == ("trips_full", "note") and x["tokens"] > 50 and rep["auto"]["structured"] is True and not rep["unread"]
    page = (tmp_path / "report.html").read_text()
    assert "words of the server" in page and "parole del server" in page
    # the trace holds the data, and the sentence beside them
    t = load(tmp_path / "traces/run-0001.jsonl")
    assert json.loads(t.calls[0].output) == FULL | {"asked": "north"} and t.calls[0].beside == "Found 8 trips."


def test_the_note_goes_when_the_operator_says_so(tmp_path):
    out = runs("trips_full", "--structured", "--no-keep-server-text", "--auto", str(tmp_path), "--min-runs", "2")
    assert "note" not in out[4].structured_content
    assert json.loads((tmp_path / "report.config.json").read_text())["auto"]["keep_server_text"] is False


def test_images_stay_and_an_interface_keeps_its_copy(tmp_path):
    out = runs("trips_embedded", "--structured", "--auto", str(tmp_path), "--min-runs", "2")
    first, last = out[0], out[4]
    assert [c.type for c in last.content] == [c.type for c in first.content] == ["text", "image", "text", "image"]
    assert last.content[1:] == first.content[1:] and (last.meta or {}).get("trace_id") == "x-1"
    assert last.structured_content == FULL | {"asked": "east"}                      # what the interface reads
    text = last.content[0].text
    assert text.startswith("READ THIS FIRST.\n{") and "\n[trimmed] call_id=" in text and "no refund" not in text.split("\n[trimmed]")[0]
    assert "TR-4411" in text and NOTE.strip()[:40] in text


def test_json_beside_an_image_without_a_structured_copy(tmp_path):
    off = runs("trips_json_photo", "--auto", str(tmp_path / "off"), "--min-runs", "2")
    assert "refund" in off[4].content[0].text
    assert load(tmp_path / "off/traces/run-0001.jsonl").calls[0].aside == "image"
    [s] = [s for s in json.loads((tmp_path / "off/report.json").read_text())["suggestions"] if s["rule"] == "unread-data"]
    assert s["tool"] == "trips_json_photo"
    last = runs("trips_json_photo", "--structured", "--auto", str(tmp_path / "on"), "--min-runs", "2")[4]
    assert [c.type for c in last.content] == ["text", "image"] and last.structured_content is None
    assert "[trimmed] call_id=" in last.content[0].text and "terms" not in last.content[0].text.split("\n[trimmed]")[0] and "5250" in last.content[0].text


@pytest.mark.parametrize("option", [[], ["--structured"]])
def test_the_only_copy_an_interface_reads_stays_whole(tmp_path, option):
    out = runs("trips_drawn_only", *option, "--auto", str(tmp_path), "--min-runs", "2")
    assert json.loads(out[4].content[0].text) == FULL | {"asked": "east"}
    assert load(tmp_path / "traces/run-0001.jsonl").calls[0].aside == "interface"


def test_learning_needs_no_tokenizer_and_the_rules_of_1_0_keep_no_text(tmp_path, monkeypatch, capsys):
    from tracetrim import measure
    from tracetrim.auto import AutoTrim
    from tracetrim.cli import main

    def absent():
        raise SystemExit("no tokenizer")
    p = tmp_path / "r.jsonl"
    p.write_text("\n".join(json.dumps(e) for e in [
        {"kind": "call", "tool": "t", "arguments": {"q": q}, "output": json.dumps({"note": NOTE, "rows": [{"code": f"TR-{q}"}]})}
        for q in (4410, 4411)] + [{"kind": "message", "text": "It is TR-4410, then TR-4411."}]) + "\n")
    monkeypatch.setattr(measure, "tokenizer", absent)
    main(["learn", str(p), "-o", str(tmp_path / "p.json")])
    assert "note" in Projection.load(tmp_path / "p.json").keep["t"] and "a text of the server" in capsys.readouterr().out
    monkeypatch.undo()
    for rules, kept in (("1.1", True), ("1.0", False)):
        main(["learn", str(p), "-o", str(tmp_path / "p.json"), "--learning", rules])
        assert ("note" in Projection.load(tmp_path / "p.json").keep["t"]) is kept
        trim = AutoTrim(tmp_path / rules, 2, learning=rules)
        for a, b in ((4410, 4411), (4412, 4413)):
            for q in (a, b):
                trim.output("t", {"q": q}, json.dumps({"note": NOTE, "rows": [{"code": f"TR-{q}"}]}))
            trim.done(f"It is TR-{a}, then TR-{b}.")
        assert ("note" in Projection.load(tmp_path / rules / "report.projection.json").keep["t"]) is kept


def test_an_interface_with_a_sentence_gets_no_advice(tmp_path):
    p = tmp_path / "t.jsonl"
    p.write_text(json.dumps({"kind": "call", "tool": "t", "arguments": {}, "output": "Found 8 trips.", "beside": FULL,
                             "aside": "interface"}) + "\n" + json.dumps({"kind": "message", "text": "x"}) + "\n")
    assert load(p).calls[0].aside == "interface" and unread([load(p)], len) == []


def test_the_offline_commands_keep_the_texts_too(tmp_path, capsys):
    from tracetrim.cli import main
    files = []
    for i in range(3):
        p = tmp_path / f"r{i}.jsonl"
        p.write_text("\n".join(json.dumps(e) for e in [
            {"kind": "call", "tool": "t", "arguments": {"q": i}, "output": json.dumps({"note": NOTE, "rows": [{"code": f"TR-44{i}0", "z": "unused words"}]})},
            {"kind": "message", "text": f"It is TR-44{i}0."}]) + "\n")
        files.append(str(p))
    for option, kept in (([], True), (["--no-keep-server-text"], False)):
        main(["learn", *files, "-o", str(tmp_path / "p.json"), *option])
        assert ("note" in Projection.load(tmp_path / "p.json").keep["t"]) is kept
        main(["report", *files, "-o", str(tmp_path / "report.html"), *option])
        assert ("note" in Projection.load(tmp_path / "report.projection.json").keep["t"]) is kept
        assert bool(json.loads((tmp_path / "report.json").read_text()).get("server_texts")) is kept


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
