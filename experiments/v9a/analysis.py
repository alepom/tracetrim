"""Preregistered analysis of protocol-v9a.md, parts A and B (no spend). Costs as ratios only.

  python -m experiments.v9a.analysis A [--as-if]    # results/v9a/part_a.json; refuses while a run is missing
  python -m experiments.v9a.analysis B              # results/v9a/part_b.json

--as-if: a trial of the code before the runs, with the second repetition of T in the place of V; writes nothing.
"""
from __future__ import annotations

import argparse
import json
import math
import random
from collections import defaultdict
from pathlib import Path
from statistics import mean

from experiments.checks import check
from experiments.paths import ROOT
from experiments.v3b import facts

from .run import C4, HARD, RESULT_A, cost_at, slots, task_data, where

SEED, DRAWS = 261223, 10_000
# Row: model, folder and arm of T, folder and arm of R, tasks.
ROWS = {"helium": ("helium", "v7a/helium", "T", "v7a/helium", "R", C4), "hydrogen": ("hydrogen", "v7a/hydrogen", "T", "v7a/hydrogen", "R", C4),
        "flash ordinary": ("flash", "v5b", "T", "v5b", "R", C4), "flash hard": ("flash", "v5a", "T", "v3d", "R", HARD)}


def per_run(path: Path, model: str) -> dict:
    meta, rows = json.loads(path.with_suffix(".meta.json").read_text()), [json.loads(line) for line in path.open()]
    task = path.parent.parent.name
    out = {"cost": cost_at(model)(meta["usage"]), "turns": meta["turns"], "expand": meta["expand_calls"],
           "trimmed": sorted({r["tool"] for r in rows if r["kind"] == "call" and "[trimmed]" in (r.get("sent") or "")}),
           "asked": [[r["tool"], r["arguments"]] for r in rows if r["kind"] == "call" and r["tool"] == "expand"]}
    if task.startswith("C4b"):
        return out | {"facts": facts.score_trace(path, task_data(task)["key"])["hidden_share"]}
    g = check(path, task[:2])
    return out | {"gates": float(bool(g["json"] and g["structure"] and g["facts"] > 0 and g["facts_ok"] == g["facts"]))}


def runs(root: Path, arm: str, tasks: list[str], model: str) -> dict[str, list[dict]]:
    out = {t: [per_run(p, model) for p in sorted((root / "traces" / t).glob(f"*/{arm}.jsonl"))] for t in tasks}
    return {t: v for t, v in out.items() if v}


def ratio(rows: list[list[float]]) -> dict:
    """`rows`: the logarithm of each pair's ratio, a list per row; resampled within its row."""
    rng, every = random.Random(SEED), [x for r in rows for x in r]
    draws = sorted(math.exp(mean(x for r in rows for x in rng.choices(r, k=len(r)))) for _ in range(DRAWS))
    return {"pairs": len(every), "point": round(math.exp(mean(every)), 3),
            "ci95": [round(draws[int(.025 * DRAWS)], 3), round(draws[int(.975 * DRAWS) - 1], 3)]}


def asks(call: list, field: str) -> bool:
    """Does this `expand` call name the field, or a group it belongs to, with or without the list it is in?"""
    wanted = json.loads(call[1] or "{}").get("fields") or []
    names = [str(x).split("=")[0] for x in (wanted if isinstance(wanted, list) else [wanted])]
    return any(f == x or f.startswith((x + ".", x + "[]")) for x in names if x for f in (field, field.split("[].", 1)[-1]))


def pairs(a: dict, b: dict) -> list[float]:
    return [math.log(mean(r["cost"] for r in a[t]) / mean(r["cost"] for r in b[t])) for t in a if t in b]


def process(x: dict) -> dict:
    """Averages over tasks, repetitions first: the arms do not have the same number of repetitions."""
    keys = [k for k in ("turns", "expand", "gates", "facts") if k in next(iter(x.values()))[0]]
    return {k: round(mean(mean(r[k] for r in v) for v in x.values()), 3) for k in keys}


def part_a(as_if: bool) -> dict:
    out, over_t, quality = {"protocol": "protocol-v9a.md, part A", "rows": {}}, [], []
    for name, (m, ft, at, fr, ar, tasks) in ROWS.items():
        w = where(f"A/{m}")
        gone = [s for s in slots("A", m) if not w.trace(s).exists()]
        if gone and not as_if:
            raise SystemExit(f"A/{m}: {len(gone)} runs are not there yet; no result of A is read before A is complete")
        t, r = runs(ROOT / "out" / ft, at, tasks, m), runs(ROOT / "out" / fr, ar, tasks, m)
        v = {k: x[-1:] for k, x in t.items()} if as_if else runs(w.root, "V", tasks, m)
        logs = pairs(v, t)
        over_t.append(logs)
        out["rows"][name] = {"runs": sum(map(len, v.values())), "V_over_T": ratio([logs]), "V_over_R": ratio([pairs(v, r)]),
                             "T_over_R": ratio([pairs(t, r)]), "V": process(v), "T": process(t), "R": process(r)}
        quality.append((v, t))
    out["primary_cost_V_over_T"] = ratio(over_t)
    passed = sum(r["gates"] for v, _ in quality[:3] for x in v.values() for r in x)
    n = sum(len(x) for v, _ in quality[:3] for x in v.values())
    implied = sum(len(v[k]) * mean(r["gates"] for r in t[k]) for v, t in quality[:3] for k in v)
    hard = out["rows"]["flash hard"]
    out["gates"] = {"V_passed": passed, "of": n, "implied_by_T": round(implied, 1)}
    out["quality_holds"] = passed >= implied - 2 and hard["V"]["facts"] >= hard["T"]["facts"] - .05
    if not as_if:
        new = runs(where("A/flash").root, "T", C4, "flash")
        old = {t: x for t, x in runs(ROOT / "out/v5b", "T", C4, "flash").items() if t in new}
        out["new_T_over_v5b_T"] = ratio([pairs(new, old)])
    out["on_by_default"] = out["primary_cost_V_over_T"]["ci95"][1] < 1 and out["quality_holds"]
    return out


def part_b() -> dict:
    out = {"protocol": "protocol-v9a.md, part B", "hidden_values": json.loads(RESULT_A.read_text())["on_by_default"], "sequences": {}}
    for m, refs in (("gpt", {"C4-": ("v3", "R"), "C5-": ("v3", "R")}), ("flash", {"C4b": ("v3d", "R")})):
        w, rows, ref = where(f"B/{m}"), [], {}
        for n, slot in enumerate(slots("B", m), 1):
            if not (w.root / "states" / f"{n:03}.json").exists():
                continue
            task = slot.split("/")[0]
            saved = json.loads((w.root / "states" / f"{n:03}.json").read_text())
            folder, arm = refs[task[:3]]
            ref[task] = mean(r["cost"] for r in runs(ROOT / "out" / folder, arm, [task], m)[task])
            rows.append({"n": n, "task": task, **per_run(w.trace(slot), m), "brake": saved["state"].get("brake") or {},
                         "promoted": [[p["tool"], p["field"]] for p in saved["promotions"]]})
        res = {"runs": len(rows)}
        for case in sorted({r["task"][:3].strip("-") for r in rows}):
            mine = [r for r in rows if r["task"][:3].strip("-") == case]
            after = [r for r in mine if r["n"] > 5]
            res[case] = {"runs_after_learning": len(after), "with_a_trimmed_result": round(mean(bool(r["trimmed"]) for r in after), 3),
                         "cost_over_R": round(sum(r["cost"] for r in mine) / sum(ref[r["task"]] for r in mine), 3),
                         "cost_over_R_after_learning": round(sum(r["cost"] for r in after) / sum(ref[r["task"]] for r in after), 3),
                         **{k: round(mean(r[k] for r in mine), 3) for k in ("turns", "expand", "gates", "facts") if k in mine[0]}}
        events, seen = [], defaultdict(lambda: {"status": None, "stops": 0})
        for r in rows:
            for t, b in r["brake"].items():
                if b["status"] != seen[t]["status"] and (seen[t]["status"] or b["status"] != "on"):
                    events.append({"after_run": r["n"], "tool": t, "from": seen[t]["status"], "to": b["status"],
                                   **{k: b[k] for k in ("reason", "pause", "last") if k in b}})
                seen[t] = b
        res["brake_events"] = events
        first = {}
        for r in rows:
            for tool, field in r["promoted"]:
                first.setdefault((tool, field), r["n"])
        res["promotions"] = [{"tool": t, "field": f, "after_run": n} | {
            when: sum(1 for r in rows if (r["n"] <= n) == (when == "runs_asking_before") and any(asks(a, f) for a in r["asked"]))
            for when in ("runs_asking_before", "runs_asking_after")} for (t, f), n in first.items()]
        res["by_run"] = [{"n": r["n"], "task": r["task"], "trimmed": r["trimmed"], "expand": r["expand"], "turns": r["turns"],
                          "over_R": round(r["cost"] / ref[r["task"]], 3)} for r in rows]
        out["sequences"][m] = res
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("part", choices=["A", "B"])
    p.add_argument("--as-if", action="store_true")
    a = p.parse_args(argv)
    res = part_a(a.as_if) if a.part == "A" else part_b()
    print(json.dumps(res, indent=1))
    if not a.as_if:
        path = RESULT_A if a.part == "A" else RESULT_A.with_name("part_b.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(res, indent=1) + "\n")


if __name__ == "__main__":
    main()
