"""Where the cost of a run goes with `gemini-3.8-flash`: input and output tokens per arm, on the ordinary tasks
(protocols v5b and v5c) and the hard ones (v5a and v5c). Descriptive, after the preregistered analyses; no spend.

  python -m experiments.v5.cost_structure            # results/v5c/cost_structure.json
  python -m experiments.v5.cost_structure --count    # also what the added texts weigh for Gemini (free count)

Why: in protocol v5c the notice inside the object cut the input tokens against the line, yet the runs on ordinary
tasks cost as much as before. The split says why: with this model most of the cost is output (its reasoning), which
trimming does not touch, and the input it saves is about what the added texts cost on every turn.

Per arm: mean input, cached and output tokens per run, and the share of the cost that is output (prices of
experiments/prices-e3.json; the amounts are not written, only shares and ratios). Ratios of input and output tokens
between arms, tasks resampled (bootstrap of experiments/v5c/analysis.py). With --count, the Gemini tokens of the
skill text and of the `expand` declaration that arm J adds to every turn.
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean

from experiments.paths import ROOT
from experiments.v5c.analysis import ratio

PRICES = json.loads((ROOT / "experiments/prices-e3.json").read_text())
ARMS = {
    "ordinary": {"R (v5b)": ("out/v5b", "C4-", "R"), "T (v5b)": ("out/v5b", "C4-", "T"), "J (v5c)": ("out/v5c", "C4-", "J")},
    "hard": {"R (v3d)": ("out/v3d", "C4b-", "R"), "T (v5a)": ("out/v5a", "C4b-", "T"), "J (v5c)": ("out/v5c", "C4b-", "J")},
}
PAIRS = [("J (v5c)", "R (v5b)"), ("J (v5c)", "T (v5b)"), ("T (v5b)", "R (v5b)")], [("J (v5c)", "T (v5a)"), ("J (v5c)", "R (v3d)")]


def usages(where: str, prefix: str, arm: str) -> dict[str, list[dict]]:
    """task -> the usage of each run of `arm`."""
    out = defaultdict(list)
    for meta in sorted((ROOT / where / "traces").glob(f"{prefix}*/*/{arm}.meta.json")):
        out[meta.parent.parent.name].append(json.loads(meta.read_text())["usage"])
    return dict(out)


def output_share(u: dict) -> float:
    cached = u.get("cached", 0)
    inp = (u["input"] - cached) * PRICES["input_per_mtok"] + cached * PRICES["cached_input_per_mtok"]
    out = u["output"] * PRICES["output_per_mtok"]
    return out / (inp + out)


def summary(runs: dict[str, list[dict]]) -> dict:
    flat = [u for us in runs.values() for u in us]
    return {"runs": len(flat), **{k: round(mean(u.get(k, 0) for u in flat)) for k in ("input", "cached", "output")},
            "output_share_of_cost": round(mean(output_share(u) for u in flat), 3)}


def per_task(runs: dict[str, list[dict]], key: str) -> dict[str, float]:
    return {t: mean(u[key] for u in us) for t, us in runs.items()}


def labelled(r: dict, arm: str) -> dict:
    """The verdict of v5c's `ratio` names arm J: here it names the arm of the numerator."""
    return {**r, "verdict": r["verdict"].replace("J ", arm.split(" (")[0] + " ")}


def added_texts() -> dict:
    """The Gemini tokens of what arm J adds to every turn: the skill's text and the `expand` declaration (free)."""
    from google.genai import types

    from experiments.gemini import vertex_client
    from experiments.v5c.run import NOTICE, instructions
    from tracetrim.engine import expand_tool
    client, model = vertex_client(), "gemini-3.8-flash"
    _, added = instructions("J", "C4-01")
    tool = expand_tool("2", NOTICE)
    decl = types.FunctionDeclaration(name=tool["name"], description=tool["description"],
                                     parameters_json_schema=tool["inputSchema"])
    base = client.models.count_tokens(model=model, contents="x").total_tokens
    with_tool = client.models.count_tokens(model=model, contents="x", config=types.CountTokensConfig(
        tools=[types.Tool(function_declarations=[decl])])).total_tokens
    return {"skill_text": client.models.count_tokens(model=model, contents=added).total_tokens,
            "expand_declaration": with_tool - base}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--count", action="store_true", help="also count the added texts with Gemini (free)")
    p.add_argument("--out", type=Path, default=ROOT / "results/v5c/cost_structure.json")
    a = p.parse_args(argv)
    res = {"model": "gemini-3.8-flash", "prices": "experiments/prices-e3.json"}
    for (tasks, arms), pairs in zip(ARMS.items(), PAIRS):
        runs = {name: usages(*spec) for name, spec in arms.items()}
        res[tasks] = {"arms": {name: summary(r) for name, r in runs.items()},
                      "ratios": {f"{x} / {y}": {k: labelled(ratio(per_task(runs[x], k), per_task(runs[y], k)), x)
                                               for k in ("input", "output")} for x, y in pairs}}
    if a.count:
        res["added_per_turn_gemini_tokens"] = added_texts()
    elif a.out.exists():
        res["added_per_turn_gemini_tokens"] = json.loads(a.out.read_text()).get("added_per_turn_gemini_tokens")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, indent=2) + "\n")
    for tasks in ARMS:
        print(f"\n{tasks}")
        print(f"{'braccio':10} {'esecuzioni':>10} {'ingresso':>9} {'in cache':>9} {'uscita':>8} {'quota uscita':>12}")
        for name, s in res[tasks]["arms"].items():
            print(f"{name:10} {s['runs']:>10} {s['input']:>9,} {s['cached']:>9,} {s['output']:>8,} "
                  f"{s['output_share_of_cost']:>11.0%}")
        for pair, r in res[tasks]["ratios"].items():
            print(f"  {pair:22} ingresso {r['input']['point']} {r['input']['ci95']}   uscita {r['output']['point']} {r['output']['ci95']}")
    if res.get("added_per_turn_gemini_tokens"):
        print(f"\naggiunto a ogni turno (token Gemini): {res['added_per_turn_gemini_tokens']}")
    print(f"written {a.out}")


if __name__ == "__main__":
    main()
