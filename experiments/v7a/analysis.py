"""Preregistered analysis of protocol-v7a.md (no spend).

  python -m experiments.v7a.analysis       # results/v7a/analysis.json (costs as ratios only)

Per model: the primary ratio, its interval, the gates and the process are those of protocol v5b, computed by the same
code (`experiments.v5b.analysis`) at the prices of this protocol. Then the prediction, read from the file committed
before stage T: it holds for a model if the predicted ratio is inside the 95% interval; it is on the right side if,
where the interval excludes 1, prediction and point are on the same side of 1.
"""
from __future__ import annotations

import json

from experiments.paths import ROOT
from experiments.v5b import analysis as v5b

from .run import MODELS, PREDICTION, cost, where

OUT = ROOT / "results/v7a/analysis.json"


def judge(primary: dict, predicted: float) -> dict:
    lo, hi = primary["ci95"]
    decided = hi < 1 or lo > 1
    return {"predicted": round(predicted, 3), "holds": lo <= predicted <= hi,
            "right_side": (predicted < 1) == (primary["point"] < 1) if decided else None}


def main():
    v5b.cost = cost                          # this protocol's prices; everything else is v5b's
    prediction = json.loads(PREDICTION.read_text())["models"]
    res = {"protocol": "protocol-v7a.md", "models": {}}
    for m, name in MODELS.items():
        a = v5b.analyse(where(m))
        a.pop("protocol"), a.pop("model")
        res["models"][name] = a | {"prediction": judge(a["primary_cost_T_over_R"], prediction[name]["predicted_cost_T_over_R"])}
    js = [x["prediction"] for x in res["models"].values()]
    res["prediction_holds_for_both"] = all(j["holds"] and j["right_side"] is not False for j in js)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
