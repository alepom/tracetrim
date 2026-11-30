"""Preregistered analysis of protocol-v5b.md (no spend).

  python -m experiments.v5b.analysis [--where DIR]   # out/v5b/analysis.json (private: costs as ratios only)

- Primary: cost per run of T over R, run in the same campaign; the two repetitions of a task averaged first; 95%
  bootstrap over tasks (10,000 draws, seed 261201). «T costs less» if the upper bound is below 1, «T costs more» if
  the lower bound is above 1, «no difference shown» otherwise.
- Quality: runs passing every gate (`experiments.checks.check`, case C4), per arm; T «not worse» if it passes no
  fewer than R minus 2 (of 20).
- Descriptive: turns, expand-only turns, calls per turn, `expand` calls; the share of T runs showing the pattern of
  protocol v5a (at least two expand-only turns and fewer than three calls per turn).
"""
from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path
from statistics import mean

from experiments.checks import check
from experiments.v3 import live

from .run import ARMS, ORDINARY, PRIVATE, cost, where

SEED = 261201
DRAWS = 10_000


def per_run(path: Path) -> dict:
    meta = json.loads(path.with_suffix(".meta.json").read_text())
    rows = [json.loads(line) for line in path.open()]
    calls = [r for r in rows if r.get("kind") == "call"]
    turns = defaultdict(list)
    for r in calls:
        turns[r.get("turn")].append(r["tool"])
    only = sum(1 for v in turns.values() if v and all(t == "expand" for t in v))
    cpt = len(calls) / len(turns) if turns else 0.0
    g = check(path, "C4")
    return {"cost": cost(meta["usage"]), "turns": meta["turns"], "expand_only_turns": only, "calls_per_turn": cpt,
            "expand_calls": sum(1 for r in calls if r["tool"] == "expand"),
            "gates": bool(g["json"] and g["structure"] and g["facts"] > 0 and g["facts_ok"] == g["facts"]),
            "pattern": only >= 2 and cpt < 3}


def analyse(w: live.Where) -> dict:
    runs = {a: {} for a in ARMS}
    for a in ARMS:
        for task in ORDINARY:
            ps = sorted((w.traces / task).glob(f"*/{a}.jsonl"))
            if ps:
                runs[a][task] = [per_run(p) for p in ps]
    tasks = sorted(set(runs["R"]) & set(runs["T"]))
    c = {a: {t: mean(r["cost"] for r in runs[a][t]) for t in tasks} for a in ARMS}
    point = mean(c["T"][t] for t in tasks) / mean(c["R"][t] for t in tasks)
    rng = random.Random(SEED)
    draws = []
    for _ in range(DRAWS):
        pick = [rng.choice(tasks) for _ in tasks]
        draws.append(mean(c["T"][t] for t in pick) / mean(c["R"][t] for t in pick))
    draws.sort()
    lo, hi = draws[int(0.025 * DRAWS)], draws[int(0.975 * DRAWS) - 1]
    verdict = "T costs less" if hi < 1 else "T costs more" if lo > 1 else "no difference shown"
    flat = {a: [r for t in runs[a] for r in runs[a][t]] for a in ARMS}
    gates = {a: sum(r["gates"] for r in flat[a]) for a in ARMS}
    return {
        "protocol": "protocol-v5b.md", "model": "gemini-3.8-flash", "tasks": len(tasks),
        "runs": {a: len(flat[a]) for a in ARMS},
        "primary_cost_T_over_R": {"point": round(point, 3), "ci95": [round(lo, 3), round(hi, 3)], "verdict": verdict},
        "gates_passed": gates, "T_not_worse_on_gates": gates["T"] >= gates["R"] - 2,
        "process": {a: {k: round(mean(r[k] for r in flat[a]), 3) for k in
                        ("turns", "expand_only_turns", "calls_per_turn", "expand_calls")} for a in ARMS},
        "T_runs_with_the_v5a_pattern": sum(r["pattern"] for r in flat["T"]),
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--where", type=Path, default=PRIVATE)
    p.add_argument("--out", type=Path)
    a = p.parse_args(argv)
    res = analyse(live.Where(a.where))
    out = a.out or a.where / "analysis.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
