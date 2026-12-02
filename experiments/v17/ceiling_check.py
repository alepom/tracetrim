"""Does tracetrim's own estimate (`tracetrim.costs`, 1.7) give the shares of Study 5? (no spend: it reads the traces)

  python -m experiments.v17.ceiling_check          # results/v17/ceiling_check.json

Why: 1.7 puts in the report the split of the cost of a run that Study 5 of the paper made with
experiments/v5/input_decomposition.py. The library must give the same shares from the same billed tokens, run by run:
the ordinary runs of R and T (v5b) and J (v5c) with gemini-3.8-flash, and of R and P (v3) with gpt-5.6-terra, at the
prices of the study. The difference must be zero, up to the rounding of floating point.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import mean

from tracetrim.costs import PARTS, shares

from experiments.paths import ROOT

PRICES = {"gemini": json.loads((ROOT / "experiments/prices-e3.json").read_text()),
          "gpt": json.loads((ROOT / "experiments/prices.json").read_text())}
ARMS = {"R (v5b)": ("out/v5b/traces", "R", "gemini"), "T (v5b)": ("out/v5b/traces", "T", "gemini"),
        "J (v5c)": ("out/v5c/traces", "J", "gemini"),
        "R (v3, GPT)": ("out/v3/traces", "R", "gpt"), "P (v3, GPT)": ("out/v3/traces", "P", "gpt")}
# the names of input_decomposition.py's parts
PAPER = {"fixed_prompt": "fixed_prompt", "tool_results": "tool_results", "model_turns": "model_turns_sent_back",
         "output": "output"}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, default=ROOT / "results/v17/ceiling_check.json")
    a = p.parse_args(argv)
    paper = json.loads((ROOT / "results/v5c/input_decomposition.json").read_text())["arms"]
    res = {}
    for name, (where, arm, family) in ARMS.items():
        pr = PRICES[family]
        prices = {"input": pr["input_per_mtok"], "cached": pr["cached_input_per_mtok"], "output": pr["output_per_mtok"]}
        runs = []
        for path in sorted((ROOT / where).glob(f"C4-*/*/{arm}.meta.json")):
            if path.parent.parent.name.startswith("C4b"):
                continue
            meta = json.loads(path.read_text())
            turns = [[u["input"], u.get("cached", 0), u["output"]] for u in meta["usage_per_turn"]]
            runs.append(shares(turns, prices))
        mine = {p: mean(r["cost_share"][p] for r in runs) for p in PARTS}
        theirs = {p: paper[name]["cost_share"][PAPER[p]] for p in PARTS}
        res[name] = {"runs": len(runs), "library": mine, "paper": theirs,
                     "max_difference": max(abs(mine[p] - theirs[p]) for p in PARTS)}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, indent=2) + "\n")
    print(f"{'braccio':12} {'esec.':>5} {'risultati tool (libreria)':>26} {'(paper)':>9} {'differenza massima':>19}")
    for name, r in res.items():
        print(f"{name:12} {r['runs']:>5} {r['library']['tool_results']:>26.4%} {r['paper']['tool_results']:>9.4%} "
              f"{r['max_difference']:>19.2e}")
    print(f"written {a.out}")


if __name__ == "__main__":
    main()
