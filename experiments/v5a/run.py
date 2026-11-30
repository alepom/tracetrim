"""Schedule and campaign of protocol-v5a.md: can a model that calls one tool per turn be made to cost less?
Agent `gemini-3.8-flash`, the 12 hard billing tasks of protocol v3b, three new arms (PAID).

  python -m experiments.v5a.run schedule       # material/schedule.json (no spend)
  python -m experiments.v5a.run dry            # every slot of the schedule against a scripted model (no spend)
  python -m experiments.v5a.run campaign [N]   # the next N slots of the frozen schedule (PAID)
  python -m experiments.v5a.run status

The loop of protocol v3 (experiments/v3/live.py) with the Gemini adapter (experiments/gemini.py), exactly as in
protocol v3d; only the arms are new. Arms R and P2 are not run again: those of v3d are the reference, declared as
historical in the protocol. Private and git-ignored: out/v5a/ (traces, ledger). Caps: the `v5a` entry of
experiments/caps.local.json.

Arms (protocol-v5a.md):
  S  the frozen prudent policy P with the skill of version 2 AND its strategy part (group independent calls, ask for
     every hidden field needed in one go); previews off, as in v3d's P2. Only the strategy differs from P2.
  T  the same policy with text previews at 40 characters, the default of tracetrim 1.5; no strategy.
  C  compaction only: no field removed, no `expand` tool, no added instructions; JSON written compactly.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import random
import subprocess
from itertools import permutations

from tracetrim import skill
from tracetrim.engine import Engine
from tracetrim.runtime import Policy

from experiments.caps import caps
from experiments.paths import ROOT
from experiments.v3 import live
from experiments.v3b import tools as v3b_tools

PRIVATE = ROOT / "out/v5a"
DATA = ROOT / "experiments/v5a/material"
POLICY = ROOT / "experiments/v3/material/policies/C4/P/config.json"
SEED = 261130
MODEL = "gemini-3.8-flash"
PRICES = json.loads((ROOT / "experiments/prices-e3.json").read_text())
ARMS = {"S": {"policy": "P", "skill_version": "2"}, "T": {"policy": "P", "skill_version": "2"},
        "C": {"policy": "C", "skill_version": "2"}}
HARD = [f"C4b-{i:02}" for i in range(1, 13)]
REPS = 1

assert PRICES["model"] == MODEL


def cost(usage: dict) -> float:
    """The Vertex price of a run's usage (prices-e3.json), as in protocol v3d."""
    cached = usage.get("cached", 0)
    return ((usage["input"] - cached) * PRICES["input_per_mtok"] + cached * PRICES["cached_input_per_mtok"]
            + usage["output"] * PRICES["output_per_mtok"]) / 1e6


def instructions(arm: str, task: str, skill_version: str = "2") -> tuple[str, str]:
    """The system prompt of v3, plus the arm's addition: S adds the skill of version 2 with its strategy part; T adds
    the skill of version 2, as v3d's P2; C adds nothing (no field is hidden, so there is nothing to explain)."""
    system = (live.PROMPTS / f"{task[:2].lower()}-system.md").read_text(encoding="utf-8")
    if arm == "S":
        added = skill.text(strategy=True, done=False, version="2")
    elif arm == "T":
        added = skill.text(strategy=False, done=False, version="2")
    else:
        added = ""
    return system + ("\n\n" + added if added else ""), added


def engine_for(arm: str, task: str) -> Engine:
    """`arm` is the policy key of ARMS: "P" for S and T, "C" for C. The preview setting follows the slot's arm."""
    if arm == "C":
        # No tool in the config: nothing is trimmed, outputs are only written compactly (tracetrim.engine.Engine).
        return Engine(policy=None, compact=True, breakdown=False)
    return Engine(policy=Policy.load(POLICY), breakdown=False, text_preview=_preview[0])


_preview = [0]


class CompactOnly:
    """Arm C: the task's tools with their results written compactly, and no `expand` tool."""

    def __init__(self, inner, engine: Engine, skill_version: str = "2"):
        self.inner, self.engine, self.schemas = inner, engine, inner.schemas
        self.turn, self.last, self.original = 0, None, ""

    def __getattr__(self, name):
        return getattr(self.inner, name)

    async def call(self, name: str, args: dict) -> str:
        from tracetrim.contract import ToolCall, ToolResult
        out = self.original = await self.inner.call(name, args)
        self.last = self.engine.observe(ToolCall(name, args, self.turn), ToolResult(out, verbatim=out.startswith("Error")))
        return self.last.text


_trimmed = live.Trimmed


def wrapper(inner, engine, skill_version="2"):
    return CompactOnly(inner, engine) if engine.trimmer.policy is not None and not engine.trimmer.policy.tools \
        else _trimmed(inner, engine, skill_version)


def install():
    """Point the v3 loop at this protocol's arms. The loop itself is not modified (it is frozen in the lock)."""
    live.cost = cost
    live.instructions = instructions
    live.engine_for = engine_for
    live.Trimmed = wrapper


async def _attempt_with_preview(slot, *args, **kwargs):
    _preview[0] = 40 if slot.endswith("/T") else 0
    return await _attempt(slot, *args, **kwargs)


_attempt = live.attempt


task_data = v3b_tools.task_data


def tools_factory(task):
    return v3b_tools.TaskTools(task)


def where():
    return live.Where(PRIVATE)


def limits():
    return caps("v5a")


def schedule() -> list[str]:
    rng = random.Random(SEED)
    blocks = [(t, r) for t in HARD for r in range(1, REPS + 1)]
    rng.shuffle(blocks)
    orders = (list(permutations(ARMS)) * (len(blocks) // 6 + 1))[:len(blocks)]
    rng.shuffle(orders)
    return [f"{t}/{r}/{arm}" for (t, r), order in zip(blocks, orders) for arm in order]


def slots() -> list[str]:
    return json.loads((DATA / "schedule.json").read_text())


def committed():
    r = subprocess.run(["git", "status", "--porcelain", "--", "protocol-v5a.md", "protocol-v5a.lock",
                        "experiments/v5a", "src"], cwd=ROOT, capture_output=True, text=True)
    if r.stdout.strip():
        raise SystemExit("protocol, lock, experiments/v5a or src have uncommitted changes: commit before a paid run")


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
    live.attempt = _attempt_with_preview
    if a.command == "dry":
        from .dry import run as dry_run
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
