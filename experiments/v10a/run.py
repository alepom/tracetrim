"""Protocol v10a: Gemini on tasks whose cost is mostly tool results (CI triage), automatic mode. On the loop of v3 and the runner of v9a.

  python -m experiments.v10a.run estimate            # expected cost, from the runs of protocol v3 (no spend)
  python -m experiments.v10a.run dry                 # everything with a scripted model, no spend
  python -m experiments.v10a.run seal                # protocol-v10a.lock (once)
  python -m experiments.v10a.run flash|hydrogen|helium R|1|2   # paid: the whole-result arm, or a sequence
  python -m experiments.v10a.run analysis flash|hydrogen|helium

Private and git-ignored: out/v10a/. Caps: the `v10a` entry of experiments/caps.local.json; without it nothing paid starts.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import random
import re
import tempfile
from pathlib import Path
from statistics import mean
from types import SimpleNamespace as NS

from tracetrim import skill

from experiments.caps import caps
from experiments.checks import check
from experiments.paths import ROOT
from experiments.v3 import live
from experiments.v3.coordinator import digest
from experiments.v9a import run as r9
from experiments.v9a.analysis import pairs, ratio

PRIVATE, RESULTS, LOCK = ROOT / "out/v10a", ROOT / "results/v10a", ROOT / "protocol-v10a.lock"
MODELS, TASKS, SEED, LEARN = ("flash", "hydrogen", "helium"), r9.C5, 261225, 5
REPS = {"flash": 2, "hydrogen": 1, "helium": 1}
PARTS = ("R", "1", "2")
ARMS = {"R": {"policy": "R", "skill_version": "2"}, "L": {"policy": "auto", "skill_version": "2"}, "A": {"policy": "auto", "skill_version": "2"}}
OUTPUT_FACTORS = (3.4, 8)        # output of a Gemini model over that of GPT on the same task: 3.4 to 5.5 on billing tasks; 8, to be prudent
FROZEN = ["protocol-v10a.md", "experiments/v10a/run.py", "experiments/v9a/run.py", "experiments/v9a/analysis.py", "experiments/v3/live.py",
          "experiments/v3/tools.py", "experiments/v3/worlds.py", "experiments/gemini.py", "experiments/tools.py", "experiments/checks.py",
          "experiments/caps.py", "experiments/prices-e3.json", "experiments/prices-v7a.json", "experiments/prompts/c5-system.md",
          *(f"experiments/v3/material/{t}.json" for t in TASKS)]


def schedule(model: str) -> dict[str, list[str]]:
    """R: every task. Two sequences: each learns on one half of the tasks and is measured on the other half."""
    rng = random.Random(SEED)
    tasks, reps = rng.sample(TASKS, len(TASKS)), range(1, REPS[model] + 1)
    halves = tasks[:LEARN], tasks[LEARN:]
    out = {"R": [f"{t}/{r}/R" for r in reps for t in rng.sample(TASKS, len(TASKS))]}
    for n, (seen, kept) in enumerate((halves, halves[::-1]), 1):
        out[str(n)] = [f"{t}/1/L" for t in seen] + [f"{t}/{r}/A" for r in reps for t in rng.sample(kept, len(kept))]
    return out


def where(model: str, part: str, root: Path = PRIVATE) -> live.Where:
    every = [root / m / p / "ledger.jsonl" for m in MODELS for p in PARTS]
    own = root / model / part
    return live.Where(own, also=tuple(p for p in every if p != own / "ledger.jsonl"))


def instructions(arm: str, task: str, skill_version: str = "2") -> tuple[str, str]:
    system = (live.PROMPTS / "c5-system.md").read_text(encoding="utf-8")
    added = "" if arm == "R" else skill.text(strategy=False, done=False, version="2")
    return system + ("\n\n" + added if added else ""), added


def go(model: str, part: str, w: live.Where, client, limits) -> None:
    live.instructions, live.cost, live.engine_for = instructions, r9.cost_at(model), lambda arm, task: None
    slots = schedule(model)[part]
    if part == "R":
        asyncio.run(r9.in_parallel(w, client, model, [s for s in slots if not live.done(w, s)], limits))
    else:
        asyncio.run(r9.sequence(model, slots, w, client, True, limits))


def manifest() -> dict:
    paths = {*(ROOT / p for p in FROZEN), *(p for p in (ROOT / "src/tracetrim").rglob("*") if p.is_file() and "__pycache__" not in p.parts)}
    return {str(p.relative_to(ROOT)): digest(p) for p in sorted(paths)}


def estimate() -> dict:
    """Input tokens as GPT used them in protocol v3 (whole results, or the frozen policy P), output times a factor, at each model's prices."""
    def use(arm):
        rows = [[json.loads(f.read_text())["usage"] for f in (ROOT / f"out/v3/traces/{t}").glob(f"*/{arm}.meta.json")] for t in TASKS]
        return {k: mean(mean(u[k] for u in r) for r in rows) for k in ("input", "cached", "output")}
    whole, cut, out = use("R"), use("P"), {}
    for m in MODELS:
        cost, plan = r9.cost_at(m), schedule(m)
        every = [s for p in PARTS for s in plan[p]]
        n_cut = sum(s.endswith("/A") for s in every)
        total = [(len(every) - n_cut) * cost({**whole, "output": whole["output"] * k}) + n_cut * cost({**cut, "output": cut["output"] * k})
                 for k in OUTPUT_FACTORS]
        out[m] = {"runs": len(every), "expected_usd": [round(x, 2) for x in total],
                  "cost_over_R_if_nothing_else_changes": [round(cost({**cut, "output": cut["output"] * k}) / cost({**whole, "output": whole["output"] * k}), 2)
                                                          for k in OUTPUT_FACTORS]}
    return out


# ---------------------------------------------------------------------------------------------- analysis

def one(path: Path, model: str) -> dict:
    meta, g = json.loads(path.with_suffix(".meta.json").read_text()), check(path, "C5")
    rows = [r for r in map(json.loads, path.open()) if r["kind"] == "call"]
    u, price = meta["usage"], r9.prices(model)
    cost = r9.cost_at(model)(u)
    return {"cost": cost, "turns": meta["turns"], "expand": meta["expand_calls"], "input": u["input"], "output": u["output"],
            "output_share": u["output"] * price["output_per_mtok"] / 1e6 / cost,
            "gates": float(bool(g["json"] and g["structure"] and g["facts"] > 0 and g["facts_ok"] == g["facts"])),
            "trimmed": sorted({r["tool"] for r in rows if "[trimmed]" in (r.get("sent") or "")}),
            "tokens_sent": sum(meta["tokens"]["outputs_sent"].values()) / meta["tokens"]["outputs_original"]}


def analyse(model: str, root: Path = PRIVATE) -> dict:
    plan, arms, states = schedule(model), {"R": {}, "L": {}, "A": {}}, {}
    for part in PARTS:
        w = where(model, part, root)
        gone = [s for s in plan[part] if not w.trace(s).exists() and s not in live.missing(w)]
        if gone:
            raise SystemExit(f"{model}/{part}: {len(gone)} runs are not there yet; no result is read before the end")
        for s in plan[part]:
            if w.trace(s).exists():
                arms[s.split("/")[2]].setdefault(s.split("/")[0], []).append(one(w.trace(s), model))
        if part != "R":
            events, last = [], {}
            for f in sorted((w.root / "states").glob("*.json")):
                d = json.loads(f.read_text())
                for t, b in (d["state"].get("brake") or {}).items():
                    if b["status"] != last.get(t, "on"):
                        events.append({"after_run": d["n"], "tool": t, "to": b["status"], "reason": b.get("reason"), "last": b.get("last")})
                    last[t] = b["status"]
            states[part] = events
    r, a = arms["R"], arms["A"]
    flat = {k: [x for v in arms[k].values() for x in v] for k in arms}
    keys = ("turns", "expand", "input", "output", "output_share", "gates", "tokens_sent")
    every = sum(x["cost"] for k in "LA" for x in flat[k])
    res = {"protocol": "protocol-v10a.md", "model": r9.MODELS[model][0], "runs": {k: len(v) for k, v in flat.items()},
           "primary_cost_A_over_R": ratio([pairs(a, r)]),
           "first_repetition": ratio([pairs({t: v[:1] for t, v in a.items()}, r)]),
           "trimmed_runs_only": ratio([pairs(kept, r)]) if (kept := {t: x for t, v in a.items() if (x := [y for y in v if y["trimmed"]])}) else None,
           "with_the_learning_runs": round(every / sum(mean(x["cost"] for x in r[t]) for k in "LA" for t, v in arms[k].items() for _ in v), 3),
           "arms": {k: {n: round(mean(mean(x[n] for x in v) for v in arms[k].values()), 3) for n in keys} for k in arms},
           "by_task": {t: round(mean(x["cost"] for x in a[t]) / mean(x["cost"] for x in r[t]), 3) for t in sorted(a)},
           "runs_with_a_trimmed_result": round(mean(bool(x["trimmed"]) for x in flat["A"]), 3), "brake_events": states}
    p, quality = res["primary_cost_A_over_R"], res["arms"]["A"]["gates"] >= res["arms"]["R"]["gates"] - .05
    res["quality_holds"] = quality
    res["verdict"] = "no saving claimed: quality" if not quality else "saves" if p["ci95"][1] < 1 else "costs more" if p["ci95"][0] > 1 else "not established"
    return res


# ---------------------------------------------------------------------------------------------- dry run

class Scripted:
    """Not a model: every tool once, one hidden field asked back, then an answer. Exercises the loop, learning and trimming."""

    def __init__(self):
        self.responses, self.n, self.sent = self, 0, []

    async def create(self, *, input, tools, previous_response_id=None, **_):
        if previous_response_id is None:
            self.n += 1
            run, turn = f"r{self.n}", 1
        else:
            run, turn = previous_response_id.split(".")[0], int(previous_response_id.split(".")[1]) + 1
        outs = [i["output"] for i in input if i.get("type") == "function_call_output"]
        self.sent += outs
        hidden = next((m for o in outs for m in [re.search(r"call_id=(\w+) hidden: ([^\s,·=]+)", o)] if m), None)
        calls = [("gh_list_workflow_runs", {}), ("gh_list_issues", {}), ("gh_list_pull_requests", {})] if turn == 1 else \
            [("expand", {"call_id": hidden[1], "fields": [hidden[2]]})] if turn == 2 and hidden else []
        ident = next((int(m[1]) for o in outs for m in [re.search(r'"id":\s*(\d+)', o)] if m), 0)
        out = [NS(type="function_call", name=n, arguments=json.dumps(a), call_id=f"{run}{turn}{i}") for i, (n, a) in enumerate(calls)] or \
            [NS(type="message", content=[NS(text=json.dumps({"root_causes": [{"runs": [ident], "job": "x", "step": "x", "error": "x"}], "summary": "s"}))])]
        return NS(id=f"{run}.{turn}", model="scripted", output=out,
                  usage=NS(input_tokens=1000 * turn, output_tokens=50, input_tokens_details=NS(cached_tokens=0)))


def dry() -> None:
    root = Path(tempfile.mkdtemp(prefix="v10a-dry-"))
    for part in PARTS:
        client = Scripted()
        go("flash", part, where("flash", part, root), client, (1e6, 1e6))
        print(part, f"{sum('[trimmed]' in o for o in client.sent)} trimmed results of {len(client.sent)}")
    print(json.dumps(analyse("flash", root), indent=1), root)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["estimate", "dry", "seal", "analysis", *MODELS])
    p.add_argument("what", nargs="?", choices=[*PARTS, *MODELS])
    a = p.parse_args(argv)
    if a.command == "estimate":
        return print(json.dumps(estimate(), indent=1))
    if a.command == "dry":
        return dry()
    if a.command == "seal":
        if LOCK.exists():
            raise FileExistsError(LOCK)
        return LOCK.write_text(json.dumps(manifest(), indent=1) + "\n")
    if a.command == "analysis":
        RESULTS.mkdir(parents=True, exist_ok=True)
        res = analyse(a.what)
        (RESULTS / f"{a.what}.json").write_text(json.dumps(res, indent=1) + "\n")
        return print(json.dumps(res, indent=1))
    r9.committed("protocol-v10a.md", "protocol-v10a.lock", "experiments", "src")
    if json.loads(LOCK.read_text()) != manifest():
        raise SystemExit("frozen materials differ from protocol-v10a.lock")
    if a.command != "flash" and json.loads((RESULTS / "flash.json").read_text())["primary_cost_A_over_R"]["point"] >= .95:
        raise SystemExit("stage 2 is run only if stage 1 costs less than 0.95 of whole results")
    limits, w = caps("v10a"), where(a.command, a.what)
    live.may_start(w, limits)
    go(a.command, a.what, w, r9.client_for(a.command), limits)
    print("spent", round(live.spent(w), 2))


if __name__ == "__main__":
    main()
