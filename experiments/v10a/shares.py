"""How much of a run's cost is tool results, model by model and task family by task family (no spend, after the runs).

  python -m experiments.v10a.shares          # results/v10a/shares.json; reads the traces of v3, v5b, v7a and v10a

Why: Study 7 compares the same models on the billing tasks (C4) and on the CI triage tasks (C5). The share is computed
as in Study 5, by the library's own function (`tracetrim.costs.shares`, checked in results/v17), on the runs with whole
results, at the list prices of each protocol. It is a description made after the results, not a preregistered measure.
With `gpt-5.6-terra` the fixed projection of protocol v3 (arm P) gives a cost on both families: geometric mean over
tasks, repetitions averaged first, 95% bootstrap over tasks, as in protocol v10a.
"""
from __future__ import annotations

import json
from statistics import mean

from tracetrim.costs import PARTS, shares

from experiments.paths import ROOT
from experiments.v10a import run as r10
from experiments.v9a import run as r9
from experiments.v9a.analysis import pairs, ratio

SOURCES = {("gpt", "C4"): ("out/v3/traces", 20), ("gpt", "C5"): ("out/v3/traces", 20),
           ("flash", "C4"): ("out/v5b/traces", 20), ("flash", "C5"): ("out/v10a/flash/R/traces", 20),
           ("hydrogen", "C4"): ("hydrogen", 20), ("hydrogen", "C5"): ("out/v10a/hydrogen/R/traces", 10),
           ("helium", "C4"): ("helium", 20)}


def metas(where: str, family: str, arm: str) -> dict[str, list[dict]]:
    from experiments.v7a.run import MODELS, where as w7
    root = w7(where).traces if where in MODELS else ROOT / where
    found: dict[str, list[dict]] = {}
    for p in sorted(root.glob(f"{family}-*/*/{arm}.meta.json")):       # C4-*, so never C4b-*
        found.setdefault(p.parent.parent.name, []).append(json.loads(p.read_text()))
    return found


SHORT = 6000        # tokens of the previous request: below it the cache of gemini-3.8-flash often serves nothing


def cache(ms: list[dict]) -> dict:
    """What the provider's cache served. `tail`: tokens of the previous request, already sent once, that a turn paid in
    full again; `missed`: turns that read nothing from the cache, by the size of the request before (the second turn is
    left out: it always reads nothing)."""
    full, first, tails, sizes = [], [], [], {"short": [0, 0], "long": [0, 0]}
    for m in ms:
        u = m["usage_per_turn"]
        full.append(sum(x["input"] - x.get("cached", 0) for x in u))
        first.append(u[-1]["input"])                               # what had to be paid in full once
        tails.append(sum(max(0, a["input"] - b.get("cached", 0)) for a, b in zip(u, u[1:])))
        for a, b in zip(u[1:], u[2:]):
            n = sizes["short" if a["input"] < SHORT else "long"]
            n[0], n[1] = n[0] + (not b.get("cached", 0)), n[1] + 1
    return {"runs": len(ms), "input": round(mean(sum(x["input"] for x in m["usage_per_turn"]) for m in ms)),
            "paid_in_full": round(mean(full)), "last_request": round(mean(first)), "tail_paid_again": round(mean(tails)),
            "missed_after_a_short_request": sizes["short"], "missed_after_a_long_request": sizes["long"]}


def share_of(ms: list[dict], model: str) -> float:
    pr = r9.prices(model)
    prices = {"input": pr["input_per_mtok"], "cached": pr["cached_input_per_mtok"], "output": pr["output_per_mtok"]}
    return round(mean(shares([[u["input"], u.get("cached", 0), u["output"]] for u in m["usage_per_turn"]], prices)["cost_share"]
                      ["tool_results"] for m in ms), 4)


def context() -> dict:
    """What a reader needs beside the table (asked by the review of version 7 of the paper), all after the results: the
    share on the hard billing tasks and on the real server; the fixed projection measured as the sequence of v9a is,
    total cost over total cost on the same tasks; the trimmed and the whole runs of the flash sequence apart; the
    learning runs of v10a against whole results; part A of v9a on the ordinary tasks alone."""
    b = json.loads((ROOT / "results/v9a/part_b.json").read_text())["sequences"]
    out = {"share_on_hard_billing": {}, "fixed_as_the_sequence": {}, "learning_runs": {}}
    for model, where in (("gpt", "out/v3b/traces"), ("flash", "out/v3d/traces")):
        out["share_on_hard_billing"][model] = share_of([m for v in metas(where, "C4b", "R").values() for m in v], model)
    out["share_on_the_real_server"] = {k: share_of([json.loads(p.read_text()) for p in sorted((ROOT / k).rglob("R.meta.json"))], "gpt")
                                       for k in ("out/v9a/C/traces", "out/v9b/E/traces")}
    cost = r9.cost_at("gpt")
    for family in ("C4", "C5"):
        r, p = ({t: mean(cost(m["usage"]) for m in v) for t, v in metas("out/v3/traces", family, arm).items()} for arm in "RP")
        tasks = [x["task"] for x in b["gpt"]["by_run"] if x["n"] > 5 and x["task"].startswith(family)]
        out["fixed_as_the_sequence"][family] = {"runs": len(tasks), "ratio": round(sum(p[t] for t in tasks) / sum(r[t] for t in tasks), 3)}
    from experiments.v9a.analysis import ROWS, per_run, runs
    from experiments.v9a.run import HARD, slots, where as w9
    ref = {t: mean(x["cost"] for x in v) for t, v in runs(ROOT / "out/v3d", "R", HARD, "flash").items()}
    split = {"trimmed": [0, 0.0, 0.0], "whole": [0, 0.0, 0.0]}
    for n, slot in enumerate(slots("B", "flash"), 1):
        if n > 5:
            x, s = per_run(w9("B/flash").trace(slot), "flash"), slot.split("/")[0]
            row = split["trimmed" if x["trimmed"] else "whole"]
            row[0], row[1], row[2] = row[0] + 1, row[1] + x["cost"], row[2] + ref[s]
    out["flash_sequence_after_learning"] = {k: {"runs": n, "cost_over_R": round(a / z, 3)} for k, (n, a, z) in split.items()}
    for model in ("flash", "hydrogen"):
        cost = r9.cost_at(model)
        r, q = ({t: [{"cost": cost(m["usage"])} for m in v] for part in parts
                 for t, v in metas(f"out/v10a/{model}/{part}/traces", "C5", arm).items()} for arm, parts in (("R", "R"), ("L", "12")))
        out["learning_runs"][model] = ratio([pairs(q, r)])
    logs = [pairs(runs(w9(f"A/{m}").root, "V", tasks, m), runs(ROOT / "out" / ft, at, tasks, m))
            for m, ft, at, _, _, tasks in ROWS.values()]
    out["values_on_ordinary_tasks"] = ratio(logs[:3])            # the fourth row: the hard tasks
    return out


def main():
    res = {"rows": {}, "gpt_fixed_projection": {}, "cache": {}}
    for model in ("flash", "hydrogen"):
        for arm, parts in (("R", "R"), ("A", "12")):
            res["cache"][f"{model} {arm}"] = cache([m for part in parts for v in metas(
                f"out/v10a/{model}/{part}/traces", "C5", arm).values() for m in v])
    for (model, family), (where, expected) in SOURCES.items():
        pr = r9.prices(model)
        prices = {"input": pr["input_per_mtok"], "cached": pr["cached_input_per_mtok"], "output": pr["output_per_mtok"]}
        ms = [m for v in metas(where, family, "R").values() for m in v]
        assert len(ms) == expected, (model, family, len(ms))
        runs = [shares([[u["input"], u.get("cached", 0), u["output"]] for u in m["usage_per_turn"]], prices)["cost_share"]
                for m in ms]
        res["rows"][f"{model} {family}"] = {"runs": len(ms), "turns": round(mean(len(m["usage_per_turn"]) for m in ms), 2),
                                            **{p: round(mean(x[p] for x in runs), 4) for p in PARTS}}
    cost = r9.cost_at("gpt")
    for family in ("C4", "C5"):
        r, p = ({t: [{"cost": cost(m["usage"])} for m in v] for t, v in metas("out/v3/traces", family, arm).items()}
                for arm in "RP")
        res["gpt_fixed_projection"][family] = ratio([pairs(p, r)])
    res["context"] = context()
    (r10.RESULTS / "shares.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
