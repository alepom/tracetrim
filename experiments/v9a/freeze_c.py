"""Freeze Part C of protocol v9a, apart from the lock of parts A and B: `protocol-v9a-c.lock`.

  python -m experiments.v9a.freeze_c --seal | --verify
"""
import argparse
import json

from experiments.paths import ROOT
from experiments.v3.coordinator import digest

LOCK = ROOT / "protocol-v9a-c.lock"
FILES = ["protocol-v9a.md", "protocol-v9a-c.md", "experiments/v9a/servers.py", "experiments/v9a/author.py", "experiments/v9a/freeze_c.py",
         "experiments/v9a/run.py", "experiments/v9a/analysis.py", "experiments/v9a/material/tasks_c.json", "experiments/v3/live.py",
         "experiments/tools.py", "experiments/checks.py", "experiments/caps.py", "experiments/paths.py", "experiments/prices.json",
         "experiments/mcp_servers/calls.json"]


def manifest() -> dict:
    paths = {*(ROOT / p for p in FILES), *(p for p in (ROOT / "src/tracetrim").rglob("*") if p.is_file() and "__pycache__" not in p.parts)}
    return {"format": "tracetrim/protocol-v9a-c@1", "files": {str(p.relative_to(ROOT)): digest(p) for p in sorted(paths)}}


def verify() -> int:
    expected, actual = json.loads(LOCK.read_text())["files"], manifest()["files"]
    changed = sorted(f for f in {*expected, *actual} if expected.get(f) != actual.get(f))
    if changed:
        raise ValueError(f"v9a part C, frozen materials differ: {changed[:10]}")
    return len(expected)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--seal", action="store_true")
    g.add_argument("--verify", action="store_true")
    if p.parse_args().seal:
        if LOCK.exists():
            raise FileExistsError(LOCK)
        LOCK.write_text(json.dumps(manifest(), indent=2) + "\n")
    print(f"verified {verify()} frozen files")
