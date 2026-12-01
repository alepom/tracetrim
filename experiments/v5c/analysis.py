"""Preregistered analysis of protocol-v5c.md (no spend).

  python -m experiments.v5c.analysis            # out/v5c/analysis.json (private: costs as ratios only)
  python -m experiments.v5c.analysis --mechanism # the mechanism gate alone, on the runs so far (after the pilot)

Arm J against references not run again (protocol-v5c.md, «References»), with the measures of the protocols they come
from, reused from their scripts:

Part A, ordinary tasks (per run as experiments/v5b/analysis.py):
- A1, primary: cost per run of J over R of v5b, the two repetitions of a task averaged first; 95% bootstrap over
  tasks (10,000 draws, seed 261202). «J costs less» if the upper bound is below 1, «J costs more» if the lower bound
  is above 1, «no difference shown» otherwise.
- A2: the same, J over T of v5b: what moving the notice changes, everything else equal.
- A3, quality: runs passing every gate (case C4); J «not worse» if it passes no fewer than R of v5b minus 2 (of 20).
Part B, hard tasks (per run as experiments/v5a/analysis.py):
- B1, co-primary: hidden facts reported, J minus T of v5a, paired by task (bootstrap of v3b); «not worse» if the
  lower bound is above -0.10.
- B2: cost per run of J over T of v5a, and over R of v3d (its three repetitions averaged first), as A1.
Mechanism (both parts), a gate on the campaign: every trimmed result whose body is a JSON object reached the model
as valid JSON with the notice as its last key.
Descriptive: input tokens per run over the references, turns, expand-only turns, calls per turn, `expand` calls and
`expand` errors per run.
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from statistics import mean

from tracetrim.engine import NOTICE_KEY, split_notice

from experiments.paths import ROOT
from experiments.v3 import live
from experiments.v3c.analysis import contrast
from experiments.v5a import analysis as v5a
from experiments.v5b import analysis as v5b

from .run import HARD, ORDINARY, PRIVATE, where

SEED = 261202
DRAWS = 10_000
V5A = live.Where(ROOT / "out/v5a")
V5B = live.Where(ROOT / "out/v5b")
V3D = v5a.V3D


def extra(path: Path) -> dict:
    """What the protocols v5a and v5b did not measure: input tokens, `expand` errors, and the mechanism."""
    meta = json.loads(path.with_suffix(".meta.json").read_text())
    rows = [json.loads(line) for line in path.open()]
    calls = [r for r in rows if r.get("kind") == "call"]
    objects = inside = 0
    for r in calls:
        if r["tool"] == "expand":
            continue
        sent = r.get("sent") or r["output"]
        body, found = split_notice(sent)
        if found is not None and body.startswith("{"):
            objects += 1
            try:
                inside += list(json.loads(sent))[-1] == NOTICE_KEY
            except ValueError:
                pass
    return {"input_tokens": meta["usage"]["input"],
            "expand_errors": sum(1 for r in calls if r["tool"] == "expand" and r["output"].startswith("Error")),
            "trimmed_objects": objects, "notice_inside": inside}


def collect(w: live.Where, arm: str, tasks: list[str], per_run) -> dict[str, list[dict]]:
    """task -> the runs of `arm` in `w`, each measured by `per_run` and `extra`; missing slots left out."""
    out = {}
    for task in tasks:
        paths = sorted((w.traces / task).glob(f"*/{arm}.jsonl"))
        if paths:
            out[task] = [{**per_run(p), **extra(p)} for p in paths]
    return out


def by_task(runs: dict[str, list[dict]], key: str) -> dict[str, float]:
    return {t: mean(r[key] for r in rs) for t, rs in runs.items()}


def ratio(arm: dict[str, float], ref: dict[str, float]) -> dict:
    tasks = sorted(set(arm) & set(ref))
    if not tasks:
        return {"tasks": 0, "point": None, "ci95": None, "verdict": "unavailable"}
    point = mean(arm[t] for t in tasks) / mean(ref[t] for t in tasks)
    rng = random.Random(SEED)
    draws = []
    for _ in range(DRAWS):
        pick = [rng.choice(tasks) for _ in tasks]
        draws.append(mean(arm[t] for t in pick) / mean(ref[t] for t in pick))
    draws.sort()
    lo, hi = draws[int(0.025 * DRAWS)], draws[int(0.975 * DRAWS) - 1]
    verdict = "J costs less" if hi < 1 else "J costs more" if lo > 1 else "no difference shown"
    return {"tasks": len(tasks), "point": round(point, 3), "ci95": [round(lo, 3), round(hi, 3)], "verdict": verdict}


def process(runs: dict[str, list[dict]], keys: tuple[str, ...]) -> dict:
    flat = [r for rs in runs.values() for r in rs]
    return {"runs": len(flat), **{k: round(mean(r[k] for r in flat), 3) for k in keys if flat and k in flat[0]}}


def mechanism(*parts: dict[str, list[dict]]) -> dict:
    flat = [r for runs in parts for rs in runs.values() for r in rs]
    objects = sum(r["trimmed_objects"] for r in flat)
    inside = sum(r["notice_inside"] for r in flat)
    return {"trimmed_objects": objects, "notice_inside": inside, "passed": objects > 0 and inside == objects}


def extra_only(path: Path) -> dict:
    return {}


KEYS = ("turns", "expand_only_turns", "calls_per_turn", "expand_calls", "expand_errors", "input_tokens")


def analyse(w: live.Where) -> dict:
    a = {"J": collect(w, "J", ORDINARY, v5b.per_run), "R (v5b)": collect(V5B, "R", ORDINARY, v5b.per_run),
         "T (v5b)": collect(V5B, "T", ORDINARY, v5b.per_run)}
    b = {"J": collect(w, "J", HARD, v5a.per_run), "T (v5a)": collect(V5A, "T", HARD, v5a.per_run),
         "R (v3d)": collect(V3D, "R", HARD, v5a.per_run), "P2 (v3d)": collect(V3D, "P2", HARD, v5a.per_run)}
    gates = {k: sum(r["gates"] for rs in v.values() for r in rs) for k, v in a.items()}
    cost_a = {k: by_task(v, "cost") for k, v in a.items()}
    cost_b = {k: by_task(v, "cost") for k, v in b.items()}
    tokens_a = {k: by_task(v, "input_tokens") for k, v in a.items()}
    tokens_b = {k: by_task(v, "input_tokens") for k, v in b.items()}
    hidden = by_task(b["J"], "hidden")
    hidden_t = by_task(b["T (v5a)"], "hidden")
    b1 = contrast({t: hidden[t] - hidden_t[t] for t in hidden if t in hidden_t})
    b1["not_worse_than_T"] = b1["ci95"] is not None and b1["ci95"][0] > -0.10
    expected = {"A": len(ORDINARY) * 2, "B": len(HARD)}
    done = {"A": sum(len(v) for v in a["J"].values()), "B": sum(len(v) for v in b["J"].values())}
    return {
        "protocol": "protocol-v5c.md", "model": "gemini-3.8-flash",
        "runs": {"A": f"{done['A']}/{expected['A']}", "B": f"{done['B']}/{expected['B']}"},
        "missing_over_10_percent": any(done[p] < 0.9 * expected[p] for p in expected),
        "mechanism": mechanism(a["J"], b["J"]),
        "A": {"A1_cost_J_over_R_v5b": ratio(cost_a["J"], cost_a["R (v5b)"]),
              "A2_cost_J_over_T_v5b": ratio(cost_a["J"], cost_a["T (v5b)"]),
              "A3_gates_passed": gates, "A3_J_not_worse": gates["J"] >= gates["R (v5b)"] - 2,
              "input_tokens_J_over_R_v5b": ratio(tokens_a["J"], tokens_a["R (v5b)"]),
              "input_tokens_J_over_T_v5b": ratio(tokens_a["J"], tokens_a["T (v5b)"]),
              "J_runs_with_the_v5a_pattern": sum(r["pattern"] for rs in a["J"].values() for r in rs),
              "process": {k: process(v, KEYS) for k, v in a.items()}},
        "B": {"B1_hidden_J_minus_T_v5a": b1,
              "B2_cost_J_over_T_v5a": ratio(cost_b["J"], cost_b["T (v5a)"]),
              "B2_cost_J_over_R_v3d": ratio(cost_b["J"], cost_b["R (v3d)"]),
              "input_tokens_J_over_T_v5a": ratio(tokens_b["J"], tokens_b["T (v5a)"]),
              "hidden_reported": {k: round(mean(by_task(v, "hidden").values()), 3) for k, v in b.items() if v},
              "process": {k: process(v, KEYS) for k, v in b.items()}},
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--where", type=Path, default=PRIVATE)
    p.add_argument("--out", type=Path)
    p.add_argument("--mechanism", action="store_true", help="only the mechanism gate, on the runs so far")
    a = p.parse_args(argv)
    if a.mechanism:
        w = live.Where(a.where) if a.where != PRIVATE else where()
        m = mechanism(collect(w, "J", ORDINARY, extra_only), collect(w, "J", HARD, extra_only))
        print(json.dumps(m))
        raise SystemExit(0 if m["passed"] else 1)
    res = analyse(live.Where(a.where) if a.where != PRIVATE else where())
    out = a.out or a.where / "analysis.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    m, ra, rb = res["mechanism"], res["A"], res["B"]
    print(f"esecuzioni: A {res['runs']['A']}, B {res['runs']['B']}; meccanismo: {m['notice_inside']}/{m['trimmed_objects']}"
          f" avvisi dentro l'oggetto -> {'superato' if m['passed'] else 'NON superato'}")
    print(f"{'misura':34} {'stima':>7}  intervallo        esito")
    for name, r in (("A1 costo J / R (v5b)", ra["A1_cost_J_over_R_v5b"]), ("A2 costo J / T (v5b)", ra["A2_cost_J_over_T_v5b"]),
                    ("B2 costo J / T (v5a)", rb["B2_cost_J_over_T_v5a"]), ("B2 costo J / R (v3d)", rb["B2_cost_J_over_R_v3d"]),
                    ("token in ingresso J / R (v5b)", ra["input_tokens_J_over_R_v5b"])):
        print(f"{name:34} {r['point']:>7}  {str(r['ci95']):17} {r['verdict']}")
    b1 = rb["B1_hidden_J_minus_T_v5a"]
    print(f"{'B1 fatti nascosti J - T (v5a)':34} {'—' if b1['point'] is None else round(b1['point'], 3):>7}  "
          f"{str(b1['ci95']):17} {'non peggiore' if b1['not_worse_than_T'] else 'peggiore o non dimostrato'}")
    print(f"A3 cancelli superati: {ra['A3_gates_passed']} -> J {'non peggiore' if ra['A3_J_not_worse'] else 'peggiore'}")
    print(f"written {out}")


if __name__ == "__main__":
    main()
