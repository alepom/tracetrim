"""Schedule and campaign of protocol-v5b.md: does tracetrim save with `gemini-3.8-flash` where the fields it removes are
not needed? The 10 ordinary billing tasks of protocol v3 (`C4-01` to `C4-10`), arms R and T, both run now (PAID).

  python -m experiments.v5b.run schedule       # material/schedule.json (no spend)
  python -m experiments.v5b.run dry            # every slot against a scripted model (no spend)
  python -m experiments.v5b.run campaign [N]   # the next N slots of the frozen schedule (PAID)
  python -m experiments.v5b.run status

The loop of protocol v3 (experiments/v3/live.py, unmodified) with the Gemini adapter, as in v3d and v5a.
Private and git-ignored: out/v5b/. Caps: the `v5b` entry of experiments/caps.local.json.

Arms:
  R  complete outputs: no tracetrim, no `expand`, no added instructions.
  T  what tracetrim 1.5 gives with a fixed configuration: the frozen prudent policy P of protocol v3, the skill of
     version 2, text previews at 40 characters.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import random
import subprocess

from tracetrim import skill
from tracetrim.engine import Engine
from tracetrim.runtime import Policy

from experiments.caps import caps
from experiments.paths import ROOT
from experiments.v3 import live
from experiments.v3c.run import task_data, tools_factory  # noqa: F401  (ordinary and hard tasks of v3/v3b)

PRIVATE = ROOT / "out/v5b"
DATA = ROOT / "experiments/v5b/material"
POLICY = ROOT / "experiments/v3/material/policies/C4/P/config.json"
SEED = 261201
MODEL = "gemini-3.8-flash"
PRICES = json.loads((ROOT / "experiments/prices-e3.json").read_text())
ARMS = {"R": {}, "T": {"policy": "P", "skill_version": "2"}}
ORDINARY = [f"C4-{i:02}" for i in range(1, 11)]
REPS = 2

assert PRICES["model"] == MODEL


def cost(usage: dict) -> float:
    """The Vertex price of a run's usage (prices-e3.json), as in protocols v3d and v5a."""
    cached = usage.get("cached", 0)
    return ((usage["input"] - cached) * PRICES["input_per_mtok"] + cached * PRICES["cached_input_per_mtok"]
            + usage["output"] * PRICES["output_per_mtok"]) / 1e6


def instructions(arm: str, task: str, skill_version: str = "2") -> tuple[str, str]:
    system = (live.PROMPTS / f"{task[:2].lower()}-system.md").read_text(encoding="utf-8")
    added = "" if arm == "R" else skill.text(strategy=False, done=False, version="2")
    return system + ("\n\n" + added if added else ""), added


def engine_for(arm: str, task: str) -> Engine | None:
    """`arm` is the policy key: "R" (no policy: complete outputs) or "P"."""
    if arm == "R":
        return None
    return Engine(policy=Policy.load(POLICY), breakdown=False, text_preview=40)


def install():
    """Point the v3 loop at this protocol's arms; the loop itself is frozen and unmodified."""
    live.cost = cost
    live.instructions = instructions
    live.engine_for = engine_for


def where():
    return live.Where(PRIVATE)


def limits():
    return caps("v5b")


def schedule() -> list[str]:
    rng = random.Random(SEED)
    blocks = [(t, r) for t in ORDINARY for r in range(1, REPS + 1)]
    rng.shuffle(blocks)
    orders = ([("R", "T"), ("T", "R")] * (len(blocks) // 2 + 1))[:len(blocks)]
    rng.shuffle(orders)
    return [f"{t}/{r}/{arm}" for (t, r), order in zip(blocks, orders) for arm in order]


def slots() -> list[str]:
    return json.loads((DATA / "schedule.json").read_text())


def committed():
    r = subprocess.run(["git", "status", "--porcelain", "--", "protocol-v5b.md", "protocol-v5b.lock",
                        "experiments/v5b", "src"], cwd=ROOT, capture_output=True, text=True)
    if r.stdout.strip():
        raise SystemExit("protocol, lock, experiments/v5b or src have uncommitted changes: commit before a paid run")


def status():
    w = where()
    s = slots()
    return {"slots": len(s), "done": sum(w.trace(x).exists() for x in s), "missing": len(live.missing(w)),
            "failed_attempts": sum(1 for e in live.lines(w) if e.get("aborted")),
            "spent_usd": round(sum(e.get("cost_usd", 0) for e in live.lines(w)), 4),
            "next": next((x for x in s if not live.done(w, x)), None)}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["schedule", "dry", "campaign", "status"])
    p.add_argument("count", nargs="?", type=int)
    a = p.parse_args(argv)
    if a.command == "schedule":
        DATA.mkdir(parents=True, exist_ok=True)
        path = DATA / "schedule.json"
        if path.exists():
            raise FileExistsError(path)
        path.write_text(json.dumps(schedule(), indent=2) + "\n")
        print(f"{path}: {len(schedule())} slots")
        return
    if a.command == "status":
        print(json.dumps(status(), indent=2))
        return
    install()
    if a.command == "dry":
        from experiments.v5a.dry import run as dry_run
        dry_run(slots(), arms=ARMS, tools_factory=tools_factory, data=task_data)
        return
    committed()
    from .freeze import verify
    verify()
    w = where()
    live.may_start(w, limits())
    from experiments.gemini import Gemini, vertex_client
    client = Gemini(vertex_client())
    todo = [s for s in slots() if not live.done(w, s)]
    try:
        asyncio.run(live.campaign(w, client, MODEL, limits=limits(), tools_factory=tools_factory,
                                  slots=todo[:a.count] if a.count else todo, data=task_data, arms=ARMS))
    finally:
        print(json.dumps(status(), indent=2))


if __name__ == "__main__":
    main()
