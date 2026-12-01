"""Freeze protocol v5c before the campaign: `protocol-v5c.lock`.

  python -m experiments.v5c.freeze --seal     # writes the lock (once)
  python -m experiments.v5c.freeze --verify

The lock holds the digests of the protocol, the schedule, this protocol's scripts, everything they import from earlier
protocols (loop, adapter, tools, worlds, keys, scorers, the analyses of v5a and v5b reused here), the frozen policy,
the library under test (src/tracetrim, the notice option included) and the count that motivated the protocol.
"""
import argparse
import json

from experiments.paths import ROOT
from experiments.v3.coordinator import digest

from .run import DATA

LOCK = ROOT / "protocol-v5c.lock"
REUSED = ["protocol-v3.md", "protocol-v3b.md", "protocol-v3d.md", "protocol-v5a.md", "protocol-v5b.md",
          "experiments/v3/material/policies/C4/P/config.json",
          "experiments/v3/material/policies/C4/P/report.projection.json",
          "experiments/prompts/c4-system.md", "experiments/v3/live.py", "experiments/v3/tools.py",
          "experiments/v3/worlds.py", "experiments/v3/api_records.py", "experiments/v3/coordinator.py",
          "experiments/v3b/tools.py", "experiments/v3b/facts.py", "experiments/v3b/hidden.py",
          "experiments/v3b/server_c4b.py", "experiments/v3b/worlds.py",
          "experiments/v3c/run.py", "experiments/v3c/analysis.py",
          "experiments/v5a/run.py", "experiments/v5a/analysis.py",
          "experiments/v5b/run.py", "experiments/v5b/analysis.py",
          "experiments/v5/format_count.py", "results/v5b/format_count.json",
          "experiments/simulated/server_c4.py", "experiments/tools.py", "experiments/checks.py",
          "experiments/gemini.py", "experiments/v04.py", "experiments/paths.py", "experiments/caps.py",
          "experiments/prices-e3.json", "pyproject.toml"]


def manifest() -> dict:
    paths = {ROOT / "protocol-v5c.md", *(ROOT / p for p in REUSED)}
    paths.update((ROOT / "experiments/v5c").glob("*.py"))
    paths.update(DATA.rglob("*.json"))
    paths.update((ROOT / "experiments/v3/material").glob("C4-*.json"))
    paths.update((ROOT / "experiments/v3b/material").rglob("*.json"))     # the hard tasks, their worlds and keys
    paths.update(p for p in (ROOT / "src/tracetrim").rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    missing = sorted(str(p.relative_to(ROOT)) for p in paths if not p.is_file())
    if missing:
        raise FileNotFoundError(f"files to freeze are missing: {missing}")
    return {"format": "tracetrim/protocol-v5c@1", "files": {str(p.relative_to(ROOT)): digest(p) for p in sorted(paths)}}


def verify() -> int:
    expected = json.loads(LOCK.read_text())
    actual = manifest()
    if actual != expected:
        changed = sorted(f for f in set(expected["files"]) | set(actual["files"])
                         if expected["files"].get(f) != actual["files"].get(f))
        raise ValueError(f"v5c frozen materials differ: {changed[:10]}")
    return len(expected["files"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--seal", action="store_true")
    g.add_argument("--verify", action="store_true")
    a = p.parse_args()
    if a.seal:
        if LOCK.exists():
            raise FileExistsError(LOCK)
        LOCK.write_text(json.dumps(manifest(), indent=2) + "\n")
    print(f"Verified {verify()} frozen v5c files")
