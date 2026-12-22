"""Schedule and campaign of protocol-v7a.md: does the share of tool results predict whether trimming pays?

  python -m experiments.v7a.run schedule                  # writes material/schedule.json (once)
  python -m experiments.v7a.run dry                       # every slot with a scripted model, no spend
  python -m experiments.v7a.run campaign MODEL STAGE [N]  # paid: needs the lock, the commit and the caps
  python -m experiments.v7a.run status

MODEL: hydrogen or helium. STAGE: R (complete outputs), then T (trimmed), which starts only once the prediction made
from R is committed (experiments.v7a.predict). Private and git-ignored: out/v7a/MODEL/. Caps: the `v7a` entry of
experiments/caps.local.json, shared by the two models.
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
from experiments.v3c.run import task_data, tools_factory

PRIVATE = ROOT / "out/v7a"
DATA = ROOT / "experiments/v7a/material"
POLICY = ROOT / "experiments/v3/material/policies/C4/P/config.json"
PREDICTION = ROOT / "results/v7a/prediction.json"
SEED = 261222
MODELS = {"hydrogen": "gemini-4-hydrogen", "helium": "gemini-helium"}
PRICES = json.loads((ROOT / "experiments/prices-v7a.json").read_text())
ARMS = {"R": {}, "T": {"policy": "P", "skill_version": "2"}}
ORDINARY = [f"C4-{i:02}" for i in range(1, 11)]
REPS = 2


def cost(usage: dict) -> float:
    """The list price of a run's usage (prices-v7a.json), the same for the two models."""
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


def where(model: str) -> live.Where:
    others = tuple(PRIVATE / m / live.Where(PRIVATE / m).ledger.name for m in MODELS if m != model)
    return live.Where(PRIVATE / model, also=others)


def schedule() -> list[str]:
    """The blocks (task, repetition) in one shuffled order, the same for the two models and the two stages."""
    blocks = [f"{t}/{r}" for t in ORDINARY for r in range(1, REPS + 1)]
    random.Random(SEED).shuffle(blocks)
    return blocks


def slots(stage: str) -> list[str]:
    return [f"{b}/{stage}" for b in json.loads((DATA / "schedule.json").read_text())]


def committed(*paths: str):
    r = subprocess.run(["git", "status", "--porcelain", "--", *paths], cwd=ROOT, capture_output=True, text=True)
    if r.stdout.strip():
        raise SystemExit(f"uncommitted changes in {', '.join(paths)}: commit before a paid run")


def status() -> dict:
    out = {}
    for m in MODELS:
        w = where(m)
        out[m] = {s: f"{sum(w.trace(x).exists() for x in slots(s))}/{len(slots(s))}" for s in ARMS} | {
            "missing": len(live.missing(w)), "failed_attempts": sum(1 for e in live.lines(w) if e.get("aborted")),
            "spent_usd": round(sum(e.get("cost_usd", 0) for e in live.lines(w)), 4)}
    return out | {"spent_usd": round(sum(x["spent_usd"] for x in out.values()), 4)}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["schedule", "dry", "campaign", "status"])
    p.add_argument("model", nargs="?", choices=list(MODELS))
    p.add_argument("stage", nargs="?", choices=list(ARMS))
    p.add_argument("count", nargs="?", type=int)
    a = p.parse_args(argv)
    if a.command == "schedule":
        DATA.mkdir(parents=True, exist_ok=True)
        path = DATA / "schedule.json"
        if path.exists():
            raise FileExistsError(path)
        path.write_text(json.dumps(schedule(), indent=2) + "\n")
        print(f"{path}: {len(schedule())} blocks")
        return
    if a.command == "status":
        print(json.dumps(status(), indent=2))
        return
    install()
    if a.command == "dry":
        from experiments.v5a.dry import run as dry_run
        dry_run(slots("R") + slots("T"), arms=ARMS, tools_factory=tools_factory, data=task_data)
        return
    if not (a.model and a.stage):
        raise SystemExit("campaign MODEL STAGE")
    committed("protocol-v7a.md", "protocol-v7a.lock", "experiments/v7a", "experiments/prices-v7a.json", "src")
    from .freeze import verify
    verify()
    if a.stage == "T":
        # The prediction comes first, for every model: written from the runs of R alone, and in the history.
        if not PREDICTION.exists():
            raise SystemExit("no prediction yet: python -m experiments.v7a.predict, then commit it")
        committed(str(PREDICTION.relative_to(ROOT)))
    w = where(a.model)
    limits = caps("v7a")
    live.may_start(w, limits)
    from experiments.gemini import Gemini, vertex_client
    client = Gemini(vertex_client())
    todo = [s for s in slots(a.stage) if not live.done(w, s)]
    try:
        asyncio.run(live.campaign(w, client, MODELS[a.model], limits=limits, tools_factory=tools_factory,
                                  slots=todo[:a.count] if a.count else todo, data=task_data, arms=ARMS))
    finally:
        print(json.dumps(status(), indent=2))


if __name__ == "__main__":
    main()
