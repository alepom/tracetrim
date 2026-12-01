"""Does Gemini's free token count agree with the input tokens it billed, for tool results sent as objects and as
strings? (no spend: Vertex AI's count_tokens is free)

  python -m experiments.v5.count_calibration              # R and T of v5b, J of v5c, ordinary tasks
  python -m experiments.v5.count_calibration --runs 2     # the first two runs of each arm, to try it

Why: the format count (experiments/v5/format_count.py) says how many tokens the same results weigh written in
different ways, with count_tokens. That the count weighs function responses as billing does was never checked. The
traces keep the billed input of every turn, but not the model's own turns (their parts carry thought signatures that
are not written down), so a whole request cannot be rebuilt. What can be rebuilt is what each turn adds: the billed
input of turn k+1 minus that of turn k is the model's turn k (its function calls, its signatures, any text) plus the
results of its calls. The script counts the function calls and the results, as the adapter builds them
(experiments/gemini.py), and compares them with that difference. What is left over (signatures, text not written
down) should not depend on how the results were written: if it is about the same per turn for complete results sent
as objects (R), trimmed results sent as strings (T) and trimmed results with the notice inside the object (J), the
count weighs the two forms as billing does.

Also the first turn: the billed input of turn 0 against the count of the system prompt and the user's prompt (the
tool declarations are not in the traces, only their digests: the difference between arms is the comparison).
"""
from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path
from statistics import mean

from experiments.gemini import function_response_payload, vertex_client
from experiments.paths import ROOT

MODEL = "gemini-3.8-flash"
ARMS = {"R (v5b)": ("out/v5b/traces", "R"), "T (v5b)": ("out/v5b/traces", "T"), "J (v5c)": ("out/v5c/traces", "J")}


def rows_of(path: Path) -> tuple[list[dict], list[dict]]:
    events = [json.loads(line) for line in path.open()]
    prompts = [e for e in events if e.get("kind") == "prompt"]
    calls = [e for e in events if e.get("kind") == "call"]
    return prompts, calls


def _json(text: str) -> bool:
    try:
        json.loads(text)
        return True
    except (TypeError, ValueError):
        return False


def contents_of(turn_calls: list[dict]):
    """The model's turn (its function calls) and the user's turn (their results), as the adapter sends them."""
    from google.genai import types
    model = types.Content(role="model", parts=[
        types.Part.from_function_call(name=c["tool"], args=json.loads(c["arguments"] or "{}")) for c in turn_calls])
    user = types.Content(role="user", parts=[
        types.Part.from_function_response(name=c["tool"],
                                          response=function_response_payload(c.get("sent") or c["output"]))
        for c in turn_calls])
    return model, user


FORMS = {"full_object": "R (v5b)", "trimmed_string": "T (v5b)", "notice_object": "J (v5c)"}   # form -> arm that sent it
SEED = 261203


def fit(xs: list[float], ys: list[float]) -> dict:
    """Least squares of y on x: slope, intercept, R²."""
    mx, my = mean(xs), mean(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    icpt = my - slope * mx
    ss = sum((y - my) ** 2 for y in ys)
    return {"slope": round(slope, 3), "intercept": round(icpt, 1),
            "r2": round(1 - sum((y - icpt - slope * x) ** 2 for x, y in zip(xs, ys)) / ss, 3)}


def factor(turns: list[dict]) -> float:
    """Billed tokens per counted token of results, once the counted calls and the model's own turn (taken equal to
    its output, slope 1) are taken off what each turn added."""
    return sum(t["billed_added"] - t["counted_calls"] - t["output_of_turn"] for t in turns) / sum(t["counted_results"] for t in turns)


def summarise(res: dict) -> dict:
    """The calibration, from the turns already counted: what is left over against the model's output, the factor
    per arm with a bootstrap over runs, and the format count of v5b weighed by it."""
    rng = random.Random(SEED)
    out = {"seed": SEED, "draws": 5000, "arms": {}}
    for name, s in res["arms"].items():
        turns = s["per_turn"]
        runs = defaultdict(list)
        for t in turns:
            runs[t["run"]].append(t)
        keys = sorted(runs)
        boots = sorted(factor([t for k in (rng.choice(keys) for _ in keys) for t in runs[k]]) for _ in range(5000))
        out["arms"][name] = {
            "left_over_on_output": fit([t["output_of_turn"] for t in turns],
                                       [t["billed_added"] - t["counted_calls"] - t["counted_results"] for t in turns]),
            "billed_per_counted_result_token": round(factor(turns), 3), "ci95": [round(boots[125], 3), round(boots[4874], 3)]}
    fc = json.loads((ROOT / "results/v5b/format_count.json").read_text())["totals"]
    billed = {f: fc[f] * out["arms"][arm]["billed_per_counted_result_token"] for f, arm in FORMS.items()}
    out["format_v5b"] = {f: {"counted_vs_full_object": round(fc[f] / fc["full_object"] - 1, 4),
                             "billed_estimate_vs_full_object": round(billed[f] / billed["full_object"] - 1, 4)}
                         for f in FORMS}
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--runs", type=int, default=0, help="only the first N runs of each arm (0: all)")
    p.add_argument("--out", type=Path, default=ROOT / "results/v5c/count_calibration.json")
    p.add_argument("--summarise", action="store_true", help="only recompute the summary from --out (no call)")
    a = p.parse_args(argv)
    if a.summarise:
        res = json.loads(a.out.read_text())
        res["summary"] = summarise(res)
        a.out.write_text(json.dumps(res, indent=2) + "\n")
        report(res, a.out)
        return
    from google.genai import types
    client = vertex_client()

    def count(contents, system=None) -> int:
        config = types.CountTokensConfig(system_instruction=system) if system else None
        return client.models.count_tokens(model=MODEL, contents=contents, config=config).total_tokens

    # count_tokens wants a conversation that opens with the user: the same opening is counted alone and subtracted.
    opening = types.Content(role="user", parts=[types.Part(text="x")])
    base = count([opening])
    res = {"model": MODEL, "arms": {}}
    for name, (where, arm) in ARMS.items():
        paths = sorted(p for p in (ROOT / where).glob(f"C4-*/*/{arm}.jsonl") if not p.parent.parent.name.startswith("C4b"))
        if a.runs:
            paths = paths[:a.runs]
        per_turn, first = [], []
        for path in paths:
            meta = json.loads(path.with_suffix("").with_suffix(".meta.json").read_text())
            billed = [u["input"] for u in meta["usage_per_turn"]]
            prompts, calls = rows_of(path)
            first.append({"billed": billed[0],
                          "counted_prompts": count([types.Content(role="user", parts=[types.Part(text=prompts[1]["text"])])],
                                                   system=prompts[0]["text"])})
            by_turn = defaultdict(list)
            for c in calls:
                by_turn[int(c["turn"])].append(c)
            for k in range(len(billed) - 1):
                if not by_turn.get(k):
                    continue                 # a turn without calls adds only text the traces do not keep
                model, user = contents_of(by_turn[k])
                counted = count([opening, model, user]) - base
                counted_calls = count([opening, model]) - base
                per_turn.append({"run": f"{path.parent.parent.name}/{path.parent.name}", "turn": k,
                                 "calls": len(by_turn[k]), "billed_added": billed[k + 1] - billed[k],
                                 "counted_added": counted, "counted_calls": counted_calls,
                                 "counted_results": counted - counted_calls,
                                 "output_of_turn": meta["usage_per_turn"][k]["output"],
                                 "results_as_object": sum(isinstance(json.loads(c.get("sent") or c["output"]), dict)
                                                          if _json(c.get("sent") or c["output"]) else 0
                                                          for c in by_turn[k]),
                                 "left_over": billed[k + 1] - billed[k] - counted})
            print(name, path.parent.parent.name, path.parent.name, flush=True)
        res["arms"][name] = {
            "runs": len(paths), "turns": len(per_turn),
            "billed_added": sum(t["billed_added"] for t in per_turn),
            "counted_added": sum(t["counted_added"] for t in per_turn),
            "counted_over_billed": round(sum(t["counted_added"] for t in per_turn) / sum(t["billed_added"] for t in per_turn), 4),
            "left_over_per_turn": round(mean(t["left_over"] for t in per_turn), 1),
            "left_over_per_call": round(sum(t["left_over"] for t in per_turn) / sum(t["calls"] for t in per_turn), 1),
            "first_turn_billed": round(mean(f["billed"] for f in first), 1),
            "first_turn_counted_prompts": round(mean(f["counted_prompts"] for f in first), 1),
            "per_turn": per_turn}
    res["summary"] = summarise(res)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, indent=2) + "\n")
    report(res, a.out)


def report(res: dict, out: Path) -> None:
    print(f"\n{'braccio':9} {'turni':>6} {'aggiunti fatturati':>19} {'contati':>9} {'contati/fatt.':>14} "
          f"{'resto/turno':>12} {'resto/chiamata':>15} {'turno 0 fatt.':>14} {'prompt contati':>15}")
    for name, s in res["arms"].items():
        print(f"{name:9} {s['turns']:>6} {s['billed_added']:>19,} {s['counted_added']:>9,} {s['counted_over_billed']:>14.3f} "
              f"{s['left_over_per_turn']:>12} {s['left_over_per_call']:>15} {s['first_turn_billed']:>14} "
              f"{s['first_turn_counted_prompts']:>15}")
    sm = res["summary"]
    print(f"\n{'braccio':9} {'fattore (fatt./contato)':>24} {'IC 95%':>16} {'resto ~ uscita: pendenza':>25} {'R2':>6}")
    for name, s in sm["arms"].items():
        f = s["left_over_on_output"]
        print(f"{name:9} {s['billed_per_counted_result_token']:>24} {str(s['ci95']):>16} {f['slope']:>25} {f['r2']:>6}")
    print(f"\n{'forma (v5b)':16} {'contato':>9} {'fatturato, stima':>17}")
    for form, v in sm["format_v5b"].items():
        print(f"{form:16} {v['counted_vs_full_object']:>+9.1%} {v['billed_estimate_vs_full_object']:>+17.1%}")
    print(f"written {out}")


if __name__ == "__main__":
    main()
