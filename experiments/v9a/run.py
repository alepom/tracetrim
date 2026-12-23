"""Schedule and campaign of protocol-v9a.md, parts A and B, on the loop of protocol v3.

  python -m experiments.v9a.run schedule                   # material/schedule.json (once)
  python -m experiments.v9a.run dry                        # everything with a scripted model, no spend
  python -m experiments.v9a.run A flash|helium|hydrogen    # paid: needs the lock, the commit and the caps
  python -m experiments.v9a.run B flash|gpt                # paid: one sequence of automatic mode, run after run
  python -m experiments.v9a.run status

The models of Part A run at the same time, a process each. Private and git-ignored: out/v9a/. Caps: the `v9a` entry of
experiments/caps.local.json, one for the whole campaign.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS

from tracetrim import skill
from tracetrim.auto import AutoTrim
from tracetrim.engine import Engine
from tracetrim.evidence import Adaptive
from tracetrim.runtime import Policy

from experiments.caps import caps
from experiments.paths import ROOT
from experiments.v3 import live
from experiments.v3 import tools as v3_tools
from experiments.v3b import tools as v3b_tools

PRIVATE = ROOT / "out/v9a"
DATA = ROOT / "experiments/v9a/material"
POLICY = ROOT / "experiments/v3/material/policies/C4/P/config.json"
RESULT_A = ROOT / "results/v9a/part_a.json"
SEED = 261223
MIN_RUNS = 5
WORKERS = 3                      # runs of one model at the same time, in Part A
MODELS = {"helium": ("gemini-helium", "prices-v7a.json"), "hydrogen": ("gemini-4-hydrogen", "prices-v7a.json"),
          "flash": ("gemini-3.8-flash", "prices-e3.json"), "gpt": ("gpt-5.6-terra", "prices.json")}
FOLDERS = [f"A/{m}" for m in ("helium", "hydrogen", "flash")] + ["B/flash", "B/gpt", "C", "D"]    # one ledger each
C4, C5 = [f"C4-{i:02}" for i in range(1, 11)], [f"C5-{i:02}" for i in range(1, 11)]
HARD = [f"C4b-{i:02}" for i in range(1, 13)]                # the 12 with runs of R and T to compare with
ARMS = {"V": {"policy": "P+values", "skill_version": "2"}, "T": {"policy": "P", "skill_version": "2"},
        "U": {"policy": "auto", "skill_version": "2"}}


def prices(model: str) -> dict:
    return json.loads((ROOT / "experiments" / MODELS[model][1]).read_text())


def cost_at(model: str):
    p = prices(model)

    def cost(usage: dict) -> float:
        cached = usage.get("cached", 0)
        return ((usage["input"] - cached) * p["input_per_mtok"] + cached * p["cached_input_per_mtok"]
                + usage["output"] * p["output_per_mtok"]) / 1e6
    return cost


def task_data(task):
    return (v3b_tools if task.startswith("C4b-") else v3_tools).task_data(task)


def tools_factory(task):
    return (v3b_tools if task.startswith("C4b-") else v3_tools).TaskTools(task)


def schedule() -> dict:
    rng = random.Random(SEED)
    a = {"helium": [f"{t}/1/V" for t in C4], "hydrogen": [f"{t}/1/V" for t in C4],
         "flash": [f"{t}/{r}/V" for t in C4 for r in (1, 2)] + [f"{t}/1/V" for t in HARD] + [f"{t}/1/T" for t in C4[:5]]}
    for slots in a.values():
        rng.shuffle(slots)
    first, again = [f"{t}/1/U" for t in C4 + C5], [f"{t}/2/U" for t in C4[:5] + C5[:5]]
    hard, twice = [f"{t}/1/U" for t in HARD], [f"{t}/2/U" for t in HARD]
    for part in (first, again, hard, twice):
        rng.shuffle(part)
    return {"A": a, "B": {"gpt": first + again, "flash": hard + twice}}


def slots(part: str, model: str) -> list[str]:
    return json.loads((DATA / "schedule.json").read_text())[part][model]


def where(folder: str, root: Path = PRIVATE) -> live.Where:
    return live.Where(root / folder, also=tuple(root / f / "ledger.jsonl" for f in FOLDERS if f != folder))


def instructions(arm: str, task: str, skill_version: str = "2") -> tuple[str, str]:
    """As in protocols v5a, v5b and v7a; it is also the text of `AutoTrim.instructions`."""
    system = (live.PROMPTS / f"{task[:2].lower()}-system.md").read_text(encoding="utf-8")
    added = skill.text(strategy=False, done=False, version="2")
    return system + "\n\n" + added, added


def fixed_engine(arm: str, task: str) -> Engine:
    """`arm` is the policy key. The arms of Part A: the frozen policy P, previews at 40 characters, with or without the
    values of hidden fields on the line."""
    return Engine(policy=Policy.load(POLICY), breakdown=False, text_preview=40, hidden_values=arm == "P+values")


# ---------------------------------------------------------------------------------------------- Part B

class Auto:
    """An `AutoTrim` where the loop expects an engine, and the client that tells it the billed tokens."""

    def __init__(self, work: Path, model: str, values: bool, client):
        self.tt = AutoTrim(work, min_runs=MIN_RUNS, adaptive=Adaptive(promote=True), hidden_values=values,
                           prices={k: prices(model)[f"{n}_per_mtok"] for k, n in
                                   (("input", "input"), ("cached", "cached_input"), ("output", "output"))})
        self.inner, self.responses = client, self

    @property
    def policy(self):
        return self.tt.engine.policy or NS(tools={})

    def observe(self, call, result):
        return self.tt.engine.observe(call, result)

    def expand(self, call_id, fields):
        return self.tt.engine.expand(call_id, fields)

    async def create(self, **kwargs):
        r = await self.inner.responses.create(**kwargs)
        self.tt.usage(input_tokens=r.usage.input_tokens, output_tokens=r.usage.output_tokens,
                      cached_tokens=getattr(getattr(r.usage, "input_tokens_details", None), "cached_tokens", 0) or 0)
        return r


def answer_of(trace: Path) -> str:
    said = [e["text"] for e in map(json.loads, trace.open()) if e["kind"] == "message"]
    return said[-1] if said else ""


async def sequence(model: str, order: list[str], w: live.Where, client, values: bool, limits) -> None:
    """The runs one after the other on one work directory. A run that fails or is interrupted leaves no trace in what is
    learned: `work.before` is the directory as it was before the run, there only while a run is open. states/NNN.json: what the library knew after each run."""
    work, before, states = w.root / "work", w.root / "work.before", w.root / "states"
    states.mkdir(parents=True, exist_ok=True)
    work.mkdir(exist_ok=True)
    for n, slot in enumerate(order, 1):
        state = states / f"{n:03}.json"
        if state.exists() or slot in live.missing(w):
            continue
        if live.done(w, slot):
            raise SystemExit(f"{slot}: the run is recorded and its closing is not; look at it by hand")
        while True:
            if before.exists():
                shutil.rmtree(work)
                before.rename(work)
            shutil.copytree(work, w.root / "copy")
            (w.root / "copy").rename(before)
            auto = Auto(work, model, values, client)
            live.engine_for = lambda arm, task, auto=auto: auto
            try:
                await live.attempt(slot, w, auto, MODELS[model][0], limits, tools_factory, task_data, ARMS)
            except live.Infrastructure as e:
                print(f"  {slot}: infrastructure failure: {e}", flush=True)
                if live.attempts(w, slot) >= live.MAX_ATTEMPTS:
                    w.missing.write_text(json.dumps(live.missing(w) | {slot: str(e)}, indent=2) + "\n")
                    break
                continue
            auto.tt.done(answer_of(w.trace(slot)))
            s = json.loads((work / "state.json").read_text())
            known = work / "evidence.json"
            promotions = json.loads(known.read_text())["promotions"] if known.exists() else []
            state.write_text(json.dumps({"n": n, "slot": slot, "state": s, "promotions": promotions}, indent=1) + "\n")
            shutil.rmtree(before)
            print(f"  run {n}/{len(order)} {slot}: brake { {t: b['status'] for t, b in (s.get('brake') or {}).items()} }", flush=True)
            break


# ---------------------------------------------------------------------------------------------- dry run

class Scripted:
    """A model that is not one: looks up the customer, or lists the workflow runs; asks one hidden field back; answers
    with an identifier it has read. Enough to exercise the loop, learning and trimming."""

    def __init__(self):
        self.responses, self.runs, self.sent = self, {}, []

    async def create(self, *, input, tools, previous_response_id=None, **_):
        n, run = 1, f"r{len(self.runs) + 1}"
        if previous_response_id:
            run, n = previous_response_id.split(".")[0], int(previous_response_id.split(".")[1]) + 1
        self.runs[run] = n
        outs = [i["output"] for i in input if i.get("type") == "function_call_output"]
        self.sent += outs
        email = re.search(r"[\w.]+@example\.test", input[0].get("content", "") if n == 1 else "")
        hidden = next((m for o in outs for m in [re.search(r"call_id=(\w+) hidden: ([^\s,·=]+)", o)] if m), None)
        call = None
        if n == 1:
            call = ("stripe_search_customers", {"email": email[0]}) if email else ("gh_list_workflow_runs", {})
        elif n == 2 and hidden:
            call = ("expand", {"call_id": hidden[1], "fields": [hidden[2]]})
        ident = next((m[1] for o in outs for m in [re.search(r'"id":\s*"?(\w+)', o)] if m), "")
        out = [NS(type="function_call", name=call[0], arguments=json.dumps(call[1]), call_id=f"{run}{n}")] if call else \
            [NS(type="message", content=[NS(text=json.dumps({"ticket": [{"id": "T1", "customer_id": ident}]}))])]
        return NS(id=f"{run}.{n}", model="scripted", output=out,
                  usage=NS(input_tokens=1000 * n, output_tokens=50, input_tokens_details=NS(cached_tokens=0)))


async def in_parallel(w, client, model, todo, limits, workers=WORKERS):
    await asyncio.gather(*(live.campaign(w, client, MODELS[model][0], limits=limits, tools_factory=tools_factory,
                                         slots=todo[i::workers], data=task_data, arms=ARMS) for i in range(workers)))


def dry() -> None:
    root, limits = Path(tempfile.mkdtemp(prefix="v9a-dry-")), (1e6, 1e6)
    live.instructions = instructions
    for m in ("flash", "helium", "hydrogen"):
        live.engine_for, client = fixed_engine, Scripted()
        w = where(f"A/{m}", root)
        asyncio.run(in_parallel(w, client, m, slots("A", m), limits, 6))
        lines = [o for o in client.sent if "[trimmed]" in o]
        valued = re.compile(r"hidden: .*=(?:null|false|0|\"\"|\[|\{)")
        print(f"A {m}: {sum(w.trace(s).exists() for s in slots('A', m))}/{len(slots('A', m))} runs, {len(lines)} trimmed "
              f"results, {sum(bool(valued.search(o)) for o in lines)} with a value on the line")
    for m in ("gpt", "flash"):
        client, w = Scripted(), where(f"B/{m}", root)
        asyncio.run(sequence(m, slots("B", m), w, client, True, limits))
        last = json.loads(sorted((w.root / "states").glob("*.json"))[-1].read_text())["state"]
        print(f"B {m}: {len(list((w.root / 'states').glob('*.json')))}/{len(slots('B', m))} runs, "
              f"{sum('[trimmed]' in o for o in client.sent)} trimmed results, brake {last.get('brake')}")
    print(root)


# ---------------------------------------------------------------------------------------------- campaign

def committed(*paths: str) -> None:
    r = subprocess.run(["git", "status", "--porcelain", "--", *paths], cwd=ROOT, capture_output=True, text=True)
    if r.stdout.strip():
        raise SystemExit(f"uncommitted changes in {', '.join(paths)}: commit before a paid run")


def client_for(model: str):
    if model == "gpt":
        from openai import AsyncOpenAI
        return AsyncOpenAI(timeout=900.0, max_retries=0)
    from experiments.gemini import Gemini, vertex_client
    return Gemini(vertex_client())


def status() -> dict:
    plan, out = json.loads((DATA / "schedule.json").read_text()), {}
    for part in plan:
        for m, order in plan[part].items():
            w = where(f"{part}/{m}")
            out[f"{part}/{m}"] = {"done": f"{sum(w.trace(s).exists() for s in order)}/{len(order)}", "missing": len(live.missing(w)),
                                  "failed_attempts": sum(1 for e in live.lines(w) if e.get("aborted"))}
    return out | {"spent_usd": round(live.spent(where("D")), 2)}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["schedule", "dry", "A", "B", "status"])
    p.add_argument("model", nargs="?", choices=list(MODELS))
    a = p.parse_args(argv)
    if a.command == "schedule":
        path = DATA / "schedule.json"
        if path.exists():
            raise FileExistsError(path)
        path.write_text(json.dumps(schedule(), indent=1) + "\n")
        return
    if a.command == "status":
        print(json.dumps(status(), indent=1))
        return
    if a.command == "dry":
        dry()
        return
    committed("protocol-v9a.md", "protocol-v9a.lock", "experiments/v9a", "src")
    from .freeze import verify
    verify()
    todo = slots(a.command, a.model)
    limits, w = caps("v9a"), where(f"{a.command}/{a.model}")
    live.may_start(w, limits)
    live.instructions, live.cost, live.engine_for = instructions, cost_at(a.model), fixed_engine
    try:
        if a.command == "A":
            asyncio.run(in_parallel(w, client_for(a.model), a.model, todo, limits))
        else:
            committed("results/v9a/part_a.json")            # Part A decides one option of Part B
            values = json.loads(RESULT_A.read_text())["on_by_default"]
            asyncio.run(sequence(a.model, todo, w, client_for(a.model), values, limits))
    finally:
        print(json.dumps(status(), indent=1))


if __name__ == "__main__":
    main()
