"""Preregistered analysis of protocol-v5a.md (no spend).

  python -m experiments.v5a.analysis            # out/v5a/analysis.json (private: costs as ratios only)

For each new arm (S, T, C) against the historical reference of protocol v3d (R and P2, same model, tasks, loop and
prices, run on 23-24 November 2026):
- cost ratio: mean cost per run of the arm over that of R, tasks resampled (bootstrap, 10,000 draws, seed 261130);
  for v3d's arms, the three repetitions of a task are averaged first;
- turns per run, turns made only of `expand`, calls per turn;
- hidden facts reported (scorer of v3b), arm minus P2 and arm minus R, paired by task (bootstrap of v3b, via v3c).
Decisions (protocol-v5a.md): an arm «costs less than complete outputs» if the upper bound of its ratio is below 1;
«costs more» if the lower bound is above 1; «no difference shown» otherwise. Quality: «not worse than P2» if the lower
bound of arm minus P2 is above -0.10.
"""
from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path
from statistics import mean

from experiments.paths import ROOT
from experiments.v3 import live
from experiments.v3b import facts
from experiments.v3c.analysis import contrast

from .run import ARMS, HARD, PRIVATE, cost, slots, task_data, where

V3D = live.Where(ROOT / "out/v3d")          # the reference: a link to the private traces of protocol v3d
SEED = 261130
DRAWS = 10_000


def runs(w: live.Where, arm: str) -> dict[str, list[Path]]:
    """task -> traces of `arm` in `w`, missing slots left out."""
    out = defaultdict(list)
    for task in HARD:
        for p in sorted((w.traces / task).glob(f"*/{arm}.jsonl")):
            out[task].append(p)
    return out


def per_run(path: Path) -> dict:
    meta = json.loads(path.with_suffix(".meta.json").read_text())
    rows = [json.loads(line) for line in path.open()]
    calls = [r for r in rows if r.get("kind") == "call"]
    turns = defaultdict(list)
    for r in calls:
        turns[r.get("turn")].append(r["tool"])
    key = task_data(path.parent.parent.name)["key"]
    return {"cost": cost(meta["usage"]), "turns": meta["turns"],
            "expand_only_turns": sum(1 for v in turns.values() if v and all(t == "expand" for t in v)),
            "calls_per_turn": len(calls) / len(turns) if turns else 0.0,
            "hidden": facts.score_trace(path, key)["hidden_share"]}


def by_task(w: live.Where, arm: str) -> dict[str, dict]:
    """task -> the measures averaged over the task's runs."""
    out = {}
    for task, paths in runs(w, arm).items():
        rs = [per_run(p) for p in paths]
        out[task] = {k: mean(r[k] for r in rs) for k in rs[0]}
    return out


def ratio(arm: dict, ref: dict) -> dict:
    tasks = sorted(set(arm) & set(ref))
    point = mean(arm[t]["cost"] for t in tasks) / mean(ref[t]["cost"] for t in tasks)
    rng = random.Random(SEED)
    draws = []
    for _ in range(DRAWS):
        pick = [rng.choice(tasks) for _ in tasks]
        draws.append(mean(arm[t]["cost"] for t in pick) / mean(ref[t]["cost"] for t in pick))
    draws.sort()
    lo, hi = draws[int(0.025 * DRAWS)], draws[int(0.975 * DRAWS) - 1]
    verdict = "costs less" if hi < 1 else "costs more" if lo > 1 else "no difference shown"
    return {"tasks": len(tasks), "point": round(point, 3), "ci95": [round(lo, 3), round(hi, 3)], "verdict": verdict}


def analyse() -> dict:
    ref = {"R": by_task(V3D, "R"), "P2": by_task(V3D, "P2")}
    new = {a: by_task(where(), a) for a in ARMS}
    res = {"protocol": "protocol-v5a.md", "model": "gemini-3.8-flash", "reference": "protocol v3d (R, P2)",
           "runs": {a: sum(len(v) for v in runs(where(), a).values()) for a in ARMS}, "arms": {}}
    for name, arm in {**{"P2 (v3d)": ref["P2"]}, **new}.items():
        if not arm:
            continue
        row = {k: round(mean(v[k] for v in arm.values()), 3) for k in ("turns", "expand_only_turns", "calls_per_turn", "hidden")}
        row["cost_over_R"] = ratio(arm, ref["R"])
        if name in ARMS:
            d = contrast({t: arm[t]["hidden"] - ref["P2"][t]["hidden"] for t in arm if t in ref["P2"]})
            d["not_worse_than_P2"] = d["ci95"][0] > -0.10
            row["hidden_minus_P2"] = d
            row["hidden_minus_R"] = contrast({t: arm[t]["hidden"] - ref["R"][t]["hidden"] for t in arm if t in ref["R"]})
        res["arms"][name] = row
    res["R (v3d)"] = {k: round(mean(v[k] for v in ref["R"].values()), 3)
                      for k in ("turns", "expand_only_turns", "calls_per_turn", "hidden")}
    return res


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, default=PRIVATE / "analysis.json")
    a = p.parse_args(argv)
    res = analyse()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{'braccio':10} {'turni':>6} {'solo expand':>11} {'chiamate/turno':>14} {'fatti nascosti':>14} {'costo/R':>8}  intervallo  esito")
    r = res["R (v3d)"]
    print(f"{'R (v3d)':10} {r['turns']:>6} {r['expand_only_turns']:>11} {r['calls_per_turn']:>14} {r['hidden']:>14} {'1':>8}")
    for name, row in res["arms"].items():
        c = row["cost_over_R"]
        print(f"{name:10} {row['turns']:>6} {row['expand_only_turns']:>11} {row['calls_per_turn']:>14} {row['hidden']:>14} "
              f"{c['point']:>8}  {c['ci95']}  {c['verdict']}")
    print(f"written {a.out}")


if __name__ == "__main__":
    main()
