"""How the agent spends its turns on the stress test, per model: tool calls per turn and turns made only of
`expand`, per run (no spend: it reads the traces).

  python -m experiments.v5.process_profile          # results/v5/process_profile.json

Why: with `gemini-3.8-flash` (Part D, protocol v3d) the projection cost 1.67 times complete outputs, in more turns.
This puts its runs next to those of `gpt-5.6-terra` on the same hard tasks (protocols v3b and v3c), with the measures
of experiments/v5a/analysis.py (`per_run`): a turn is made only of `expand` if every call in it is `expand`; calls
per turn count the turns with at least one call. Every run of each arm, tasks weighted by their runs.
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean

from experiments.paths import ROOT

ARMS = {  # name -> (model, traces, arm)
    "P (v3b)": ("gpt-5.6-terra", "out/v3b/traces", "P"),
    "P1 (v3c)": ("gpt-5.6-terra", "out/v3c/traces", "P1"),
    "P2 (v3c)": ("gpt-5.6-terra", "out/v3c/traces", "P2"),
    "P1 (v3d)": ("gemini-3.8-flash", "out/v3d/traces", "P1"),
    "P2 (v3d)": ("gemini-3.8-flash", "out/v3d/traces", "P2"),
}


def per_run(path: Path) -> dict:
    """As experiments/v5a/analysis.py, without the cost and the scorer (not needed here)."""
    calls = [r for r in (json.loads(line) for line in path.open()) if r.get("kind") == "call"]
    turns = defaultdict(list)
    for r in calls:
        turns[r.get("turn")].append(r["tool"])
    return {"expand_calls": sum(t == "expand" for v in turns.values() for t in v),
            "expand_only_turns": sum(1 for v in turns.values() if v and all(t == "expand" for t in v)),
            "calls_per_turn": len(calls) / len(turns) if turns else 0.0}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, default=ROOT / "results/v5/process_profile.json")
    a = p.parse_args(argv)
    res = {}
    for name, (model, where, arm) in ARMS.items():
        runs = [per_run(f) for f in sorted((ROOT / where).glob(f"C4b-*/*/{arm}.jsonl"))]
        res[name] = {"model": model, "runs": len(runs),
                     **{k: round(mean(r[k] for r in runs), 3) for k in ("expand_calls", "expand_only_turns", "calls_per_turn")},
                     "runs_with_expand_only_turns": sum(r["expand_only_turns"] > 0 for r in runs)}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, indent=2) + "\n")
    print(f"{'braccio':10} {'modello':17} {'esec.':>5} {'expand/esec.':>12} {'turni solo expand':>17} {'chiamate/turno':>14}")
    for name, s in res.items():
        print(f"{name:10} {s['model']:17} {s['runs']:>5} {s['expand_calls']:>12} {s['expand_only_turns']:>17} {s['calls_per_turn']:>14}")
    print(f"written {a.out}")


if __name__ == "__main__":
    main()
