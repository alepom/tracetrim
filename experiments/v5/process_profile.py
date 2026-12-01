"""How the agent spends its turns on the stress test, per model: tool calls per turn and turns made only of
`expand`, per run (no spend: it reads the traces).

  python -m experiments.v5.process_profile          # results/v5/process_profile.json

Why: with `gemini-3.8-flash` (Part D, protocol v3d) the projection cost 1.67 times complete outputs, in more turns.
This puts its runs next to those of `gpt-5.6-terra` on the same hard tasks (protocols v3b and v3c), with the measures
of experiments/v5a/analysis.py (`per_run`): a turn is made only of `expand` if every call in it is `expand`; calls
per turn count the turns with at least one call; fields per `expand`, the fields each call names; and, per tool,
the trimmed results (those with a notice) that the agent expanded at least once, as recorded in the runs. Every run of each arm, tasks weighted by their runs.
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
import re
from statistics import mean

from experiments.paths import ROOT

ARMS = {  # name -> (model, traces, arm)
    "P (v3b)": ("gpt-5.6-terra", "out/v3b/traces", "P"),
    "P1 (v3c)": ("gpt-5.6-terra", "out/v3c/traces", "P1"),
    "P2 (v3c)": ("gpt-5.6-terra", "out/v3c/traces", "P2"),
    "P1 (v3d)": ("gemini-3.8-flash", "out/v3d/traces", "P1"),
    "P2 (v3d)": ("gemini-3.8-flash", "out/v3d/traces", "P2"),
}


CALL_ID = re.compile(r'call_id(?:=|"\s*:\s*")(c[0-9a-f]+)')


def per_run(path: Path) -> dict:
    """As experiments/v5a/analysis.py, without the cost and the scorer (not needed here)."""
    calls = [r for r in (json.loads(line) for line in path.open()) if r.get("kind") == "call"]
    turns = defaultdict(list)
    for r in calls:
        turns[r.get("turn")].append(r["tool"])
    # trimmed results (call id from their notice) and those the agent expanded at least once, per tool
    trimmed, expanded_ids = {}, set()
    for r in calls:
        if r["tool"] == "expand":
            try:
                expanded_ids.add(json.loads(r["arguments"] or "{}").get("call_id"))
            except ValueError:
                pass
        else:
            m = CALL_ID.search(r.get("sent") or "")
            if m:
                trimmed[m.group(1)] = r["tool"]
    fields = []
    for r in calls:
        if r["tool"] == "expand":
            try:
                fields.append(len(json.loads(r["arguments"] or "{}").get("fields") or []))
            except ValueError:
                pass
    expand_only = [v for v in turns.values() if v and all(t == "expand" for t in v)]
    return {"fields_per_expand": mean(fields) if fields else None,
            "expand_only_with_one_call": sum(len(v) == 1 for v in expand_only), "expand_only": len(expand_only),
            "trimmed_by_tool": {t: sum(1 for c, x in trimmed.items() if x == t) for t in set(trimmed.values())},
            "expanded_by_tool": {t: sum(1 for c, x in trimmed.items() if x == t and c in expanded_ids) for t in set(trimmed.values())},
            "expand_calls": sum(t == "expand" for v in turns.values() for t in v),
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
                     **{k: mean(r[k] for r in runs) for k in ("expand_calls", "expand_only_turns", "calls_per_turn")},
                     # pooled over the runs that called expand, each run weighted by its calls
                     "fields_per_expand": (sum(r["fields_per_expand"] * r["expand_calls"] for r in runs if r["fields_per_expand"])
                                                / sum(r["expand_calls"] for r in runs if r["fields_per_expand"])),
                     "runs_with_expand_only_turns": sum(r["expand_only_turns"] > 0 for r in runs),
                     "expand_only_turns_with_one_call": [sum(r["expand_only_with_one_call"] for r in runs),
                                                         sum(r["expand_only"] for r in runs)]}
        tools = sorted({t for r in runs for t in r["trimmed_by_tool"]})
        res[name]["trimmed_results_expanded"] = {
            t: [sum(r["expanded_by_tool"].get(t, 0) for r in runs), sum(r["trimmed_by_tool"].get(t, 0) for r in runs)]
            for t in tools}
        res[name]["trimmed_results_expanded_all"] = [sum(v[0] for v in res[name]["trimmed_results_expanded"].values()),
                                                     sum(v[1] for v in res[name]["trimmed_results_expanded"].values())]
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, indent=2) + "\n")
    print(f"{'braccio':10} {'modello':17} {'esec.':>5} {'expand/esec.':>12} {'turni solo expand':>17} {'chiamate/turno':>14}")
    for name, s in res.items():
        e = s["trimmed_results_expanded_all"]
        print(f"{name:10} {s['model']:17} {s['runs']:>5} {s['expand_calls']:>12.2f} {s['expand_only_turns']:>17.2f} "
              f"{s['calls_per_turn']:>14.2f}  espansi {e[0]}/{e[1]}  un'unica chiamata {s['expand_only_turns_with_one_call']}")
    print(f"written {a.out}")


if __name__ == "__main__":
    main()
