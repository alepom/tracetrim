"""Record real answers of public MCP servers, once, for offline checks (no model, no spend, no account).

  python -m experiments.mcp_servers.collect            # out/mcp_servers/<server>.json, skips what is recorded
  python -m experiments.mcp_servers.collect --server wikidata --again

Why recorded and not called at each check: the answers change from day to day, and a public server should not pay for
our tests. Every later script replays these files. They hold third-party payloads, so they stay in out/ (git-ignored)
and only counts and field names leave it. The client names itself generically.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import time
from pathlib import Path

from mcp import ClientSession

from experiments.paths import ROOT
from tracetrim.proxy import transport_for

CALLS = Path(__file__).with_name("calls.json")
PRIVATE_CALLS = ROOT / "out/mcp_servers_commerce.json"      # services whose terms are not checked yet
OUT = ROOT / "out/mcp_servers"
PAUSE = 1.0                  # seconds between two calls to one server


def dump(x) -> dict:
    return x.model_dump(mode="json", by_alias=True, exclude_none=True)


async def record(name: str, spec: dict) -> dict:
    res = {"server": name, "kind": spec["kind"], "recorded": time.strftime("%Y-%m-%d"), "calls": []}
    async with transport_for(name, {"url": spec["url"], "auth": "none"}) as (read, write, *_):
        async with ClientSession(read, write) as s:
            res["initialize"] = dump(await s.initialize())
            res["tools"] = [dump(t) for t in (await s.list_tools()).tools]
            for tool, args in spec["calls"]:
                call = {"tool": tool, "arguments": args}
                try:
                    async with asyncio.timeout(120):
                        call["result"] = dump(await s.call_tool(tool, args))
                except Exception as e:                      # noqa: BLE001 - a refused call is a finding, not a stop
                    call["failed"] = f"{type(e).__name__}: {e}"[:300]
                res["calls"].append(call)
                await asyncio.sleep(PAUSE)
    return res


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--server")
    p.add_argument("--again", action="store_true", help="record again what is already recorded")
    a = p.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    servers = json.loads(CALLS.read_text())["servers"]
    if PRIVATE_CALLS.exists():
        servers |= json.loads(PRIVATE_CALLS.read_text())["servers"]
    for name, spec in servers.items():
        path = OUT / f"{name}.json"
        if (a.server and name != a.server) or (path.exists() and not a.again):
            continue
        try:
            res = asyncio.run(record(name, spec))
        except BaseException as e:                          # noqa: BLE001
            while getattr(e, "exceptions", None):
                e = e.exceptions[0]
            print(f"{name:12} NOT RECORDED  {type(e).__name__}: {str(e)[:140]}")
            continue
        path.write_text(json.dumps(res, ensure_ascii=False, indent=1))
        ok = [c for c in res["calls"] if "result" in c]
        print(f"{name:12} {len(res['tools']):>2} tools  {len(ok)}/{len(res['calls'])} calls recorded")
        for c in res["calls"]:
            r = c.get("result")
            what = c.get("failed") or (f"error={bool(r.get('isError'))} blocks={[b['type'] for b in r['content']][:4]} "
                                       f"chars={sum(len(b.get('text', '')) for b in r['content'])} "
                                       f"structured={'structuredContent' in r}")
            print(f"    {c['tool'][:38]:38} {what[:150]}")


if __name__ == "__main__":
    main()
