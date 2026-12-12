#!/usr/bin/env python3
"""Build the isolated folder in which a fresh Claude Code session writes the developer's wrappers W1 and W2
(protocol v6a2). Offline, no spend.

  export TRACETRIM_TRACES=$HOME/progetti/tracetrim/traces
  PYTHONPATH=src .venv/bin/python -m experiments.v6a2.sandbox ~/progetti/v6a2-sandbox

Why a separate folder: the agent that ran protocol v6a knows its results (which fields the blind wrapper lost), so it
must not write the new wrappers. A fresh session writes them, and it must see only what a developer would have: the
tasks, the tools' documentation, and the raw tool outputs of the development runs; the agent's final answers come in
a separate folder, opened only after W1 is delivered. Nothing of protocol v6a, no projection, no result, no report.

The folder is built from the repository by this script alone, so that what the developer saw is defined by code and
recorded: MANIFEST.json lists every file with its sha256, and protocol-v6a2.lock records the manifest's hash.
The traces are copied whole (every call of the development runs, in order), never selected.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

from experiments.paths import PROMPTS, ROOT, STUDY_TRACES

CASES = ("C4", "C2")
DEV = ("A1", "A2", "A3")                 # protocol v6a2: the first three runs by name, in every case
TEST = ("A4", "A5", "A6", "A7", "A8")
HERE = Path(__file__).resolve().parent
SIM = ROOT / "experiments" / "simulated"

# The documentation W0 was written from (protocol v6a), the same for W1 and W2. Online pages are listed, not copied.
LINKS_C2 = """# C2: documentation of the two tools

The tools are served by an MCP server for the DataForSEO API v3 (an earlier version of DataForSEO's official MCP
server, whose current version no longer has these tool names). Their outputs are DataForSEO responses.

You may read these pages online, and nothing else on the web:

- Google Organic SERP, Live Advanced: https://docs.dataforseo.com/v3/serp/google/organic/live/advanced/
- On-Page Content Parsing, Live: https://docs.dataforseo.com/v3/on_page/content_parsing/live/
- The official DataForSEO MCP server (current version): https://github.com/dataforseo/mcp-server-typescript

The tools as the agent's instructions describe them (from `compiti/C2-system.md`):

- `serp_organic_live_advanced`: Google's SERP; the agent always passes "location_name": "Italy",
  "language_code": "it", "depth": 10.
- `on_page_content_parsing`: the content of a page; allowed only on pages of the site the user names.
"""

LINKS_C4 = """# C4: documentation of the seven tools

A simulated MCP server with a Stripe-shaped billing API: `server_c4.py` (tool names, docstrings, envelopes) and
`SOURCES.md` (where the shape comes from) are copied here. Its payloads follow the public Stripe OpenAPI
description, copied here as `stripe-spec3.json` (pinned commit and sha256 in `SOURCES.md`). `server_c4.py` imports a
module that builds the data (`worlds.py`): it is not part of the documentation, and it is not here.

You may also read the Stripe API reference online (https://docs.stripe.com/api), and nothing else on the web.
"""


def calls_of(case: str, run: str) -> tuple[list[dict], list[str], list[str]]:
    recs = [json.loads(l) for l in (STUDY_TRACES / case / f"{run}.jsonl").read_text(encoding="utf-8").splitlines()
            if l.strip()]
    calls = [r for r in recs if r["kind"] == "call"]
    prompts = [r["text"] for r in recs if r["kind"] == "prompt"]
    answers = [r["text"] for r in recs if r["kind"] == "message"]
    return calls, prompts, answers


def build(dest: Path) -> dict:
    if dest.exists() and any(dest.iterdir()):
        raise SystemExit(f"{dest} exists and is not empty: the sandbox is built once, into an empty folder")
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "W1").mkdir()
    (dest / "W2").mkdir()
    for name in ("ISTRUZIONI.md", "FORMATO.md"):
        shutil.copy(HERE / "sandbox_files" / name, dest / name)
    (dest / "strumenti").mkdir()
    shutil.copy(HERE / "sandbox_files" / "prova_wrapper.py", dest / "strumenti" / "prova_wrapper.py")

    counts = {}
    for case in CASES:
        lc = case.lower()
        # The task texts W0 was written from, checked against what the agent of each development run received.
        system = (PROMPTS / f"{lc}-system.md").read_text(encoding="utf-8")
        user = (PROMPTS / f"{lc}-user.md").read_text(encoding="utf-8")
        (dest / "compiti").mkdir(exist_ok=True)
        (dest / "compiti" / f"{case}-system.md").write_text(system, encoding="utf-8")
        (dest / "compiti" / f"{case}-user.md").write_text(user, encoding="utf-8")
        doc = dest / "documentazione" / case
        doc.mkdir(parents=True)
        if case == "C4":
            (doc / "LEGGIMI.md").write_text(LINKS_C4, encoding="utf-8")
            for f in ("server_c4.py", "SOURCES.md"):
                shutil.copy(SIM / f, doc / f)
            shutil.copy(SIM / "specs" / "stripe-spec3.json", doc / "stripe-spec3.json")
        else:
            (doc / "LEGGIMI.md").write_text(LINKS_C2, encoding="utf-8")
        n = 0
        for run in DEV:
            calls, prompts, answers = calls_of(case, run)
            assert [p.strip() for p in prompts] == [system.strip(), user.strip()], f"{case} {run}: prompts differ"
            d = dest / "dev" / case / run
            d.mkdir(parents=True)
            for k, c in enumerate(calls, 1):
                stem = f"{k:02d}-{c['tool']}"
                (d / f"{stem}.call.json").write_text(json.dumps(
                    {"case": case, "run": run, "n": k, "tool": c["tool"], "arguments": c["arguments"]},
                    indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                (d / f"{stem}.output.txt").write_text(c["output"] if c["output"] is not None else "", encoding="utf-8")
                n += 1
            a = dest / "dev-answers" / case
            a.mkdir(parents=True, exist_ok=True)
            (a / f"{run}.md").write_text("\n\n---\n\n".join(answers) + "\n", encoding="utf-8")
        counts[case] = n

    files = sorted(p for p in dest.rglob("*") if p.is_file())
    manifest = {"format": "tracetrim-study/v6a2-sandbox@1", "dev_runs": list(DEV), "test_runs": list(TEST),
                "calls": counts,
                "files": {str(p.relative_to(dest)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}}
    (dest / "MANIFEST.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return manifest


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("dest", type=Path)
    m = build(ap.parse_args().dest.expanduser())
    print(f"  sandbox written: {len(m['files'])} files; development calls {m['calls']}; "
          f"dev {m['dev_runs']}, test {m['test_runs']}")


if __name__ == "__main__":
    main()
