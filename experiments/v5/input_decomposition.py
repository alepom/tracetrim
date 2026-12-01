"""Where the cost of a run goes with `gemini-3.8-flash`, part by part: the fixed prompt, the tool results, the model's
own turns sent back, and the output. Ordinary tasks, arms R and T of v5b and J of v5c, and for comparison the arms R
and P of protocol v3 with `gpt-5.6-terra` (out/v3, the traces of Study 4). Descriptive, after the
preregistered analyses; no spend (it reads results/v5c/count_calibration.json and the traces).

  python -m experiments.v5.input_decomposition          # results/v5c/input_decomposition.json

Why: J (the notice inside the object) billed more input than complete outputs, yet its tool results weigh less; and
the share of the cost that tool results take is the most that trimming them could ever save (the ceiling).

How: the loop sends the whole conversation at every turn, so the input of turn k is the input of turn 0 plus what
each earlier turn added; what turn j added is paid again at every later turn. What a turn adds is split as
experiments/v5/count_calibration.py measured it: the function calls as counted; the model's own turn (its thought
signatures and text, which the traces do not keep) taken equal to its output tokens, which the calibration found to
explain what is left (slope about 1), and already holding the function calls; the tool results, the rest, which
absorbs any error of that assumption. For GPT the same split, with no count. Costs at the prices of experiments/prices-e3.json, each
run's cached share applied evenly to its input. Shares and ratios only, no amounts.
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean, pstdev

from experiments.paths import ROOT

PRICES = {"gemini": json.loads((ROOT / "experiments/prices-e3.json").read_text()),
          "gpt": json.loads((ROOT / "experiments/prices.json").read_text())}
# arm -> (traces, arm in them, prices). The GPT arms of protocol v3 (same ordinary tasks) for comparison: the
# OpenAI function output is text, counted as billed, so no calibration is needed; their function calls are not
# counted apart and stay in the tool results.
ARMS = {"R (v5b)": ("out/v5b/traces", "R", "gemini"), "T (v5b)": ("out/v5b/traces", "T", "gemini"),
        "J (v5c)": ("out/v5c/traces", "J", "gemini"),
        "R (v3, GPT)": ("out/v3/traces", "R", "gpt"), "P (v3, GPT)": ("out/v3/traces", "P", "gpt")}
PARTS = ("fixed_prompt", "tool_results", "model_turns_sent_back", "output")


def transitions_of(meta: dict) -> list[dict]:
    """Without a calibration (GPT): what each turn added, its output taken as the model's turn sent back."""
    t = meta["usage_per_turn"]
    return [{"turn": j, "billed_added": t[j + 1]["input"] - t[j]["input"],
             "output_of_turn": t[j]["output"]} for j in range(len(t) - 1)]


def run_parts(meta: dict, transitions: list[dict], prices: dict) -> dict[str, float]:
    """Tokens of each part over a run, input parts counted every time they are sent, and their cost shares."""
    turns = meta["usage_per_turn"]
    n = len(turns)
    parts = {p: 0.0 for p in PARTS}
    parts["fixed_prompt"] = n * turns[0]["input"]
    for t in transitions:                  # what turn j added, sent again at each of the n-1-j later turns
        later = n - 1 - t["turn"]
        # the model's turn (its function calls, thought signatures and any text) taken equal to its output, which
        # already holds the calls; the tool results are the rest of what the turn added
        own = t["output_of_turn"]
        parts["model_turns_sent_back"] += later * own
        parts["tool_results"] += later * (t["billed_added"] - own)
    parts["output"] = sum(u["output"] for u in turns)
    u = meta["usage"]
    cached = u.get("cached", 0) / u["input"] if u["input"] else 0
    p_in = (1 - cached) * prices["input_per_mtok"] + cached * prices["cached_input_per_mtok"]
    cost = {p: v * (prices["output_per_mtok"] if p == "output" else p_in) for p, v in parts.items()}
    total = sum(cost.values())
    return {"tokens": parts, "cost_share": {p: c / total for p, c in cost.items()}}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, default=ROOT / "results/v5c/input_decomposition.json")
    a = p.parse_args(argv)
    cal = json.loads((ROOT / "results/v5c/count_calibration.json").read_text())
    res = {"models": {"gemini": "gemini-3.8-flash", "gpt": "gpt-5.6-terra"},
           "prices": {"gemini": "experiments/prices-e3.json", "gpt": "experiments/prices.json"}, "arms": {}}
    for name, (where, arm, family) in ARMS.items():
        by_run = defaultdict(list)
        for t in cal["arms"].get(name, {}).get("per_turn", []):
            by_run[t["run"]].append(t)
        runs = []
        paths = [p for p in sorted((ROOT / where).glob(f"C4-*/*/{arm}.meta.json")) if not p.parent.parent.name.startswith("C4b")]
        for path in paths:
            meta = json.loads(path.read_text())
            key = f"{path.parent.parent.name}/{path.parent.name}"
            runs.append(run_parts(meta, by_run[key] if family == "gemini" else transitions_of(meta), PRICES[family]))
        keys = list(runs[0]["tokens"])
        outs = [r["tokens"]["output"] for r in runs]
        # run-to-run variation within a task: the two repetitions of each task, |a - b| over their mean
        by_task = defaultdict(list)
        for path, r in zip(paths, runs):
            by_task[path.parent.parent.name].append(r["tokens"]["output"])
        pairs = [v for v in by_task.values() if len(v) == 2]
        text = [json.loads(p.read_text())["tokens"] for p in sorted((ROOT / where).glob(f"C4-*/*/{arm}.meta.json"))
                if not p.parent.parent.name.startswith("C4b")]
        res["arms"][name] = {"runs": len(runs),
                             # text of the results sent over the originals (o200k tokens of the traces' meta)
                             "results_text_sent_over_original": sum(sum(t["outputs_sent"].values()) for t in text)
                                                                 / sum(t["outputs_original"] for t in text),
                             # run-to-run variation of the output within the arm (coefficient of variation)
                             "output_cv": pstdev(outs) / mean(outs),
                             "output_repetition_difference": mean(abs(x - y) / ((x + y) / 2) for x, y in pairs) if pairs else None,
                             "tokens_per_run": {k: mean(r["tokens"][k] for r in runs) for k in keys},
                             "cost_share": {k: mean(r["cost_share"][k] for r in runs) for k in keys}}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, indent=2) + "\n")
    keys = list(next(iter(res["arms"].values()))["tokens_per_run"])
    names = {"fixed_prompt": "prompt fisso", "tool_results": "risultati tool",
             "model_turns_sent_back": "turni del modello ripassati", "output": "uscita"}
    print(f"\n{'parte (token per esecuzione / quota del costo)':48}" + "".join(f"{n:>20}" for n in res["arms"]))
    for k in keys:
        print(f"{names[k]:48}" + "".join(f"{round(s['tokens_per_run'][k]):>11,} {s['cost_share'][k]:>7.1%}" for s in res["arms"].values()))
    print(f"written {a.out}")


if __name__ == "__main__":
    main()
