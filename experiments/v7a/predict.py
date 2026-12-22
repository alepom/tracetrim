"""The prediction of protocol-v7a.md, from the runs of R alone, before any run of T (no spend).

  python -m experiments.v7a.predict       # results/v7a/prediction.json, written once; commit it before stage T

The cost of T over R is read on the straight line through the two models of Study 5: the share of the cost that tool
results took with complete outputs, and what trimming then cost on the same tasks. Shares come from tracetrim.costs,
the code that writes them in the report.
"""
from __future__ import annotations

import json
from statistics import mean

from tracetrim.costs import PARTS, shares

from experiments.paths import ROOT

from .run import MODELS, PREDICTION, PRICES, slots, where

COMMON = {"input": 1.0, "cached": 0.1, "output": 5.0}     # one price list for every model, as ratios (descriptive)
P = {"input": PRICES["input_per_mtok"], "cached": PRICES["cached_input_per_mtok"], "output": PRICES["output_per_mtok"]}


def known() -> dict:
    """(share of tool results in R, cost of the trimmed arm over R) of the two models of Study 5."""
    s = json.loads((ROOT / "results/v17/ceiling_check.json").read_text())
    gpt = json.loads((ROOT / "results/v3/quality.json").read_text())["process"]["C4"]["P"]["cost_relative_to_R"]
    gem = json.loads((ROOT / "results/v5b/analysis.json").read_text())["primary_cost_T_over_R"]["point"]
    return {"gpt-5.6-terra": (s["R (v3, GPT)"]["library"]["tool_results"], gpt),
            "gemini-3.8-flash": (s["R (v5b)"]["library"]["tool_results"], gem)}


def line(x: float, points: dict) -> float:
    (x1, y1), (x2, y2) = points.values()
    return y1 + (y2 - y1) * (x - x1) / (x2 - x1)


def break_even(points: dict) -> float:
    (x1, y1), (x2, y2) = points.values()
    return x1 + (1 - y1) * (x2 - x1) / (y2 - y1)


def runs(model: str, arm: str) -> list[list[list[int]]]:
    w, out = where(model), []
    for s in slots(arm):
        meta = w.trace(s).with_suffix(".meta.json")
        if meta.exists():
            out.append([[u["input"], u.get("cached", 0), u["output"]] for u in json.loads(meta.read_text())["usage_per_turn"]])
    return out


def split(rs, prices) -> dict:
    got = [shares(r, prices)["cost_share"] for r in rs if len(r) > 1]
    return {p: mean(x[p] for x in got) for p in PARTS}


def main():
    if PREDICTION.exists():
        raise SystemExit(f"{PREDICTION} exists: a prediction is made once")
    points = known()
    res = {"protocol": "protocol-v7a.md", "known": points, "break_even_share": break_even(points), "models": {}}
    for m, name in MODELS.items():
        rs = runs(m, "R")
        if len(rs) < 18:                     # 10% of the slots may be missing
            raise SystemExit(f"{name}: {len(rs)} runs of R, the prediction waits for the stage to end")
        if runs(m, "T"):
            raise SystemExit(f"{name}: runs of T exist already, a prediction now would not come first")
        s = split(rs, P)
        res["models"][name] = {"runs_of_R": len(rs), "cost_share": s, "tool_results_at_common_prices": split(rs, COMMON)["tool_results"],
                               "output_tokens_per_run": mean(sum(t[2] for t in r) for r in rs),
                               "turns_per_run": mean(len(r) for r in rs), "predicted_cost_T_over_R": line(s["tool_results"], points)}
    PREDICTION.parent.mkdir(parents=True, exist_ok=True)
    PREDICTION.write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
