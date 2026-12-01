"""Schedule and campaign of protocol-v5c.md: with the notice of a trimmed result inside the JSON object
(`notice="json"`, tracetrim 1.6), does tracetrim stop costing more than complete outputs with `gemini-3.8-flash`, and
does the agent still recover what it needs? One new arm, J, on two sets of tasks (PAID).

  python -m experiments.v5c.run schedule       # material/schedule.json (no spend)
  python -m experiments.v5c.run dry            # every slot against a scripted model (no spend)
  python -m experiments.v5c.run campaign [N]   # the next N slots of the frozen schedule (PAID)
  python -m experiments.v5c.run status

The loop of protocol v3 (experiments/v3/live.py, unmodified) with the Gemini adapter (experiments/gemini.py,
unmodified), as in v3d, v5a and v5b. Private and git-ignored: out/v5c/. Caps: the `v5c` entry of
experiments/caps.local.json; without it every paid run is refused.

Arm J: arm T of protocols v5a and v5b (the frozen prudent policy P of protocol v3, the skill of version 2, text
previews at 40 characters) with one change, the notice inside the object: the engine runs with `notice="json"`, and
the texts the model reads about the notice (the skill's expand part, the description of `expand`, the error for an
unknown call_id) are those of that form, as `AutoTrim(notice="json")` gives them.

Part A, the 10 ordinary tasks of protocol v3 (C4-01 to C4-10), 2 repetitions: references R and T of protocol v5b.
Part B, the 12 hard tasks of protocol v3b (C4b-01 to C4b-12), 1 repetition: references T of protocol v5a, and R and P2
of protocol v3d. The references are not run again (protocol-v5c.md, «References»).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import random
import subprocess

from tracetrim import skill
from tracetrim.engine import Engine, expand_tool, for_notice
from tracetrim.runtime import Policy

from experiments.caps import caps
from experiments.paths import ROOT
from experiments.v3 import live
from experiments.v3c.run import task_data, tools_factory  # noqa: F401  (ordinary and hard tasks of v3/v3b)

PRIVATE = ROOT / "out/v5c"
DATA = ROOT / "experiments/v5c/material"
POLICY = ROOT / "experiments/v3/material/policies/C4/P/config.json"
SEED = 261202
MODEL = "gemini-3.8-flash"
PRICES = json.loads((ROOT / "experiments/prices-e3.json").read_text())
NOTICE = "json"
PREVIEW = 40
ARMS = {"J": {"policy": "P", "skill_version": "2"}}
ORDINARY = [f"C4-{i:02}" for i in range(1, 11)]
HARD = [f"C4b-{i:02}" for i in range(1, 13)]
REPS = {"A": 2, "B": 1}

assert PRICES["model"] == MODEL


def part(task: str) -> str:
    return "B" if task.startswith("C4b-") else "A"


def cost(usage: dict) -> float:
    """The Vertex price of a run's usage (prices-e3.json), as in protocols v3d, v5a and v5b."""
    cached = usage.get("cached", 0)
    return ((usage["input"] - cached) * PRICES["input_per_mtok"] + cached * PRICES["cached_input_per_mtok"]
            + usage["output"] * PRICES["output_per_mtok"]) / 1e6


def instructions(arm: str, task: str, skill_version: str = "2") -> tuple[str, str]:
    """The system prompt of v3, plus the skill of version 2 without `tracetrim_done`, in the text of the notice
    inside the object: what `AutoTrim(notice="json").instructions` gives."""
    system = (live.PROMPTS / f"{task[:2].lower()}-system.md").read_text(encoding="utf-8")
    added = for_notice(skill.text(strategy=False, done=False, version="2"), NOTICE)
    return system + "\n\n" + added, added


def engine_for(arm: str, task: str) -> Engine:
    """`arm` is the policy key of ARMS, "P": the frozen policy, previews at 40 characters, the notice inside."""
    return Engine(policy=Policy.load(POLICY), breakdown=False, text_preview=PREVIEW, notice=NOTICE)


_trimmed = live.Trimmed


class TrimmedJson(_trimmed):
    """The loop's toolset with tracetrim in front (experiments/v04.py, frozen), offering `expand` with the description
    of the notice inside the object. The rest is unchanged: the engine writes the notice, `expand` answers from it."""

    def __init__(self, inner, engine: Engine, skill_version: str = "2"):
        super().__init__(inner, engine, skill_version)
        tool = expand_tool(skill_version, NOTICE)
        assert self.schemas[-1]["name"] == tool["name"] == "expand"
        self.schemas = self.schemas[:-1] + [dict(self.schemas[-1], description=tool["description"])]


def install():
    """Point the v3 loop at this protocol's arm; the loop itself is frozen and unmodified."""
    live.cost = cost
    live.instructions = instructions
    live.engine_for = engine_for
    live.Trimmed = TrimmedJson


def where():
    return live.Where(PRIVATE)


def limits():
    return caps("v5c")


def schedule() -> list[str]:
    """Both parts in one shuffled sequence, so that neither runs at a time of day of its own."""
    rng = random.Random(SEED)
    slots = [f"{t}/{r}/J" for t in ORDINARY for r in range(1, REPS["A"] + 1)]
    slots += [f"{t}/{r}/J" for t in HARD for r in range(1, REPS["B"] + 1)]
    rng.shuffle(slots)
    return slots


def slots() -> list[str]:
    return json.loads((DATA / "schedule.json").read_text())


def committed():
    r = subprocess.run(["git", "status", "--porcelain", "--", "protocol-v5c.md", "protocol-v5c.lock",
                        "experiments/v5c", "src"], cwd=ROOT, capture_output=True, text=True)
    if r.stdout.strip():
        raise SystemExit("protocol, lock, experiments/v5c or src have uncommitted changes: commit before a paid run")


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
        from .dry import run as dry_run
        dry_run(slots())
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
