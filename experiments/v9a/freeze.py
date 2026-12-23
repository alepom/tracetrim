"""Freeze protocol v9a: `protocol-v9a.lock` for parts A and B, `protocol-v9a-c.lock` for Part C, written later.

  python -m experiments.v9a.freeze --seal | --verify
"""
import argparse
import json

from experiments.paths import ROOT
from experiments.v3.coordinator import digest

LOCK = ROOT / "protocol-v9a.lock"
MINE = ["run.py", "analysis.py", "freeze.py", "__init__.py", "material/schedule.json"]
REUSED = ["protocol-v9a.md", "experiments/v3/material/policies/C4/P/config.json",
          "experiments/v3/material/policies/C4/P/report.projection.json", "experiments/prompts/c4-system.md",
          "experiments/prompts/c5-system.md", "experiments/v3/live.py", "experiments/v3/tools.py", "experiments/v3/worlds.py",
          "experiments/v3b/tools.py", "experiments/v3b/facts.py", "experiments/v3b/server_c4b.py", "experiments/v3b/worlds.py",
          "experiments/simulated/server_c4.py", "experiments/simulated/server_c5.py", "experiments/tools.py",
          "experiments/checks.py", "experiments/gemini.py", "experiments/v04.py", "experiments/paths.py", "experiments/caps.py",
          "experiments/prices.json", "experiments/prices-e3.json", "experiments/prices-v7a.json"]


def manifest() -> dict:
    paths = {*(ROOT / p for p in REUSED), *(ROOT / "experiments/v9a" / p for p in MINE)}
    for folder, pattern in (("experiments/v3/material", "C[45]-*.json"), ("experiments/v3b/material", "C4b-*.json")):
        paths.update((ROOT / folder).glob(pattern))
    paths.update(p for p in (ROOT / "src/tracetrim").rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    return {"format": "tracetrim/protocol-v9a@1", "files": {str(p.relative_to(ROOT)): digest(p) for p in sorted(paths)}}


def verify() -> int:
    expected, actual = json.loads(LOCK.read_text())["files"], manifest()["files"]
    changed = sorted(f for f in {*expected, *actual} if expected.get(f) != actual.get(f))
    if changed:
        raise ValueError(f"v9a frozen materials differ: {changed[:10]}")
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
