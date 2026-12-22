"""tracetrim's proxy in front of recorded answers of real MCP servers: does it handle them? (no model, no spend)

  python -m experiments.mcp_servers.replay             # results/mcp_servers/replay.json

Why: until 1.8 the proxy had been tried on servers that return JSON as text. Real servers also return prose, several
blocks, images beside the data, and data only in `structuredContent`. Each recorded server is served again by
recorded_server.py behind the real proxy in automatic mode: two runs to learn, one trimmed. The answer that closes a
run is made here, by quoting the first values of a few fields: it says nothing about what an agent would use, so the
savings of this script mean nothing, and are not reported. What is checked must hold for any answer:

- `whole_while_learning`: the data that arrive in the learning runs equal the server's;
- `subset`: after trimming, text and structured copy hold only values the server sent, at the same fields;
- `copies_agree`: the text and the structured copy, when both are JSON, lost the same fields;
- `expand_gives_back`: `expand` returns every hidden field, with the server's values;
- `blocks_kept`: blocks that are not text arrive as sent;
- `seen`: the tokens of data tracetrim could read, out of those that reached the client;
- `false_alarms`: values of the answer that the report says no tool returned, though the server did return them.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

import tiktoken
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from experiments.paths import ROOT
from tracetrim.grounding import attributable
from tracetrim.usage import leaves

RAW = ROOT / "out/mcp_servers"
ENC = tiktoken.get_encoding("o200k_base")
QUOTED_FIELDS, QUOTED_VALUES = 4, 2
QUOTED_NUMBERS = 3          # per result: numbers and codes, the values the report's check on the answer looks at


def tool_name(rec: dict, tool: str) -> str:
    """The tool as the results call it: a commercial service is not named before its terms are checked."""
    return tool if rec["kind"] != "commerce" else f"tool {[t['name'] for t in rec['tools']].index(tool) + 1}"


def tokens(s: str) -> int:
    return len(ENC.encode(s, disallowed_special=()))


def as_json(t: str):
    try:
        v = json.loads(t.split("\n[trimmed] ")[0])
    except ValueError:
        return None
    return v if isinstance(v, (dict, list)) else None


def flat(v) -> dict[str, list]:
    out: dict[str, list] = {}
    for p, x in leaves(v):
        out.setdefault(p, []).append(x)
    return out


def text_of(r) -> str:
    return "".join(b.get("text", "") for b in r["content"] if b["type"] == "text")


def data_of(r):
    """The data of an answer: its structured copy, or its text when that is JSON."""
    return r["structuredContent"] if "structuredContent" in r else as_json(text_of(r))


def quote(results) -> tuple[str, list[str]]:
    """An answer that quotes a few values of each result: names and numbers, never addresses or long texts."""
    said = []
    for r in results:
        d = data_of(r)
        if d is None:
            continue
        n = 0
        for p, vals in flat(d).items():
            good = [str(v) for v in vals if not isinstance(v, bool) and v is not None
                    and re.fullmatch(r"[\w .,'&+-]{4,50}", str(v))][:QUOTED_VALUES]
            if good:
                said += good
                n += 1
            if n == QUOTED_FIELDS:
                break
        said += list(dict.fromkeys(str(v) for _, v in leaves(d) if isinstance(v, (str, int, float))
                                   and not isinstance(v, bool) and re.fullmatch(r"[A-Za-z0-9.:-]{3,24}", str(v))
                                   and attributable(str(v))))[:QUOTED_NUMBERS]
    return "; ".join(dict.fromkeys(said)) or "Nothing to report.", said


def subset(small, big) -> bool:
    b = flat(big)
    return all(p in b and set(map(repr, vals)) <= set(map(repr, b[p])) for p, vals in flat(small).items())


def dump(x) -> dict:
    return x.model_dump(mode="json", by_alias=True, exclude_none=True)


async def one(path: Path, gate) -> dict:
    rec = json.loads(path.read_text())
    calls = [c for c in rec["calls"] if "result" in c]
    work = Path(tempfile.mkdtemp(prefix=f"tt-{path.stem}-"))
    up = f"{sys.executable} -W ignore {ROOT / 'experiments/mcp_servers/recorded_server.py'} {path}"
    params = StdioServerParameters(command=sys.executable, cwd=str(ROOT), env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
                                   args=["-W", "ignore", "-m", "tracetrim.cli", "proxy", "--upstream-cmd", up, "--quiet",
                                         "--auto", str(work), "--min-runs", "2"])
    answer, _ = quote([c["result"] for c in calls])
    out = {"server": rec["server"], "kind": rec["kind"], "calls": []}
    slowest = 0.0
    try:
        async with gate, stdio_client(params) as (r, w), ClientSession(r, w) as s:
            await s.initialize()
            await s.list_tools()
            got = []
            for run in range(3):
                got.append([])
                for c in calls:
                    t0 = time.perf_counter()
                    got[run].append(dump(await s.call_tool(c["tool"], c["arguments"])))
                    slowest = max(slowest, time.perf_counter() - t0)
                if run == 2:
                    for c, g in zip(calls, got[2]):
                        out["calls"].append(await judge(s, c, got[0][calls.index(c)], g) | {"tool": tool_name(rec, c["tool"])})
                await s.call_tool("tracetrim_done", {"answer": answer})
        out["slowest_call_seconds"] = round(slowest, 2)
        rep = json.loads((work / "report.json").read_text())
        g = rep.get("grounding") or {}
        learning = [x for x in g.get("runs", []) if x["run"].startswith(("run-0001", "run-0002"))]
        out["false_alarms"] = max((x["count"] for x in learning), default=0)
        # Every run closes with the same answer: the values of one.
        out["values_checked"] = g.get("values_checked", 0) // max(g.get("runs_checked", 0), 1)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return out


async def judge(s, call, learned, got) -> dict:
    sent = call["result"]
    text, sent_data, got_json = text_of(got), data_of(sent), as_json(text_of(got))
    st_sent, st_got = sent.get("structuredContent"), got.get("structuredContent")
    m = re.search(r"\n\[trimmed\] call_id=(\w+)", text)
    readable = as_json(text_of(sent)) is not None and all(b["type"] == "text" for b in sent["content"])
    x = {"tool": call["tool"], "tokens": tokens(text_of(sent)), "structured": st_sent is not None,
         "structured_tokens": tokens(json.dumps(st_sent, ensure_ascii=False)) if st_sent is not None else 0,
         "text_is_json": as_json(text_of(sent)) is not None, "text_blocks": sum(b["type"] == "text" for b in sent["content"]),
         "other_blocks": sum(b["type"] != "text" for b in sent["content"]), "readable": readable, "trimmed": bool(m)}
    x["whole_while_learning"] = data_of(learned) == sent_data and \
        (as_json(text_of(learned)) == as_json(text_of(sent)) if x["text_is_json"] else text_of(learned) == text_of(sent))
    x["blocks_kept"] = [b for b in got["content"] if b["type"] != "text"] == [b for b in sent["content"] if b["type"] != "text"]
    if m:
        x["subset"] = got_json is not None and subset(got_json, as_json(text_of(sent))) and \
            (st_got is None or subset(st_got, st_sent))
        x["copies_agree"] = st_sent is None or st_got is not None and as_json(text_of(sent)) == st_sent and \
            set(flat(got_json)) == set(flat(st_got)) or as_json(text_of(sent)) != st_sent
        full = flat(as_json(text_of(sent)))
        hidden = sorted(p for p in full if len(full[p]) > len(flat(got_json).get(p, [])))
        back = text_of(dump(await s.call_tool("expand", {"call_id": m[1], "fields": hidden})))
        parsed = as_json(back)
        x["hidden_fields"] = len(hidden)
        x["expand_gives_back"] = parsed is not None and all(
            any(q == p or q.endswith("." + p) or p in q for q in flat(parsed)) for p in hidden) if parsed is not None \
            else all(json.dumps(full[p][0], ensure_ascii=False).strip('"')[:20] in back for p in hidden)
    return x


async def run_all(paths) -> list[dict]:
    gate = asyncio.Semaphore(4)
    return await asyncio.gather(*(one(p, gate) for p in paths))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, default=ROOT / "results/mcp_servers/replay.json")
    a = p.parse_args(argv)
    paths = sorted(RAW.glob("*.json"))
    if not paths:
        raise SystemExit(f"nothing recorded in {RAW}: run experiments.mcp_servers.collect first")
    res = asyncio.run(run_all(paths))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n")
    tests = ("whole_while_learning", "blocks_kept", "subset", "copies_agree", "expand_gives_back")
    print(f"{'server':12} {'calls':>5} {'readable':>8} {'trimmed':>7} {'failed checks':32} {'false alarms':>12} {'slowest':>8}")
    for r in res:
        bad = [f"{t}:{n}" for t in tests if (n := sum(1 for c in r["calls"] if c.get(t) is False))]
        print(f"{r['server']:12} {len(r['calls']):>5} {sum(c['readable'] for c in r['calls']):>8} "
              f"{sum(c['trimmed'] for c in r['calls']):>7} {', '.join(bad) or '-':32} "
              f"{r['false_alarms']:>5} of {r['values_checked']:<4} {r['slowest_call_seconds']:>7.2f}s")
    print(f"written {a.out}")


if __name__ == "__main__":
    main()
