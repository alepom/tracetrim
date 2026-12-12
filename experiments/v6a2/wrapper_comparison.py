#!/usr/bin/env python3
"""A wrapper written as a developer writes it, against learning from the same runs (protocol v6a2; offline, no spend)

  export TRACETRIM_TRACES=$HOME/progetti/tracetrim/traces
  PYTHONPATH=src .venv/bin/python -m experiments.v6a2.wrapper_comparison    # table + results/v6a2/wrapper_comparison.json

Why: v6a's wrapper (W0) was written blind, from documentation only. A fresh session, in an isolated folder, wrote
W1 from the tasks, the documentation and the raw tool outputs of three development runs (A1-A3), then W2 after also
reading the agent's answers of those runs. Learning gets the same three runs (learned-3). Every measure is made on
the other five runs (A4-A8), which neither saw. The wrappers and this protocol were frozen in protocol-v6a2.lock
before this script was written; it refuses to run if a frozen file changed.

Arms on the test runs: raw, minified (references); W0, W1, W2; learned-3; learned-LOO (v6a's arm, learned from the
other seven runs); W1|learned-3 and W2|learned-3 (a field survives if either keeps it).

Measures (protocol v6a2): tokens removed (tiktoken o200k_base) against raw and minified; field misses (Study 1's
detection); value misses (v6a, deviation 3), with whether the value is anywhere else in the run; in C4, what each
lost value is (experiments/v6a2/classify.py). The primary miss measure is the number of test calls with a lost task
fact (C4) or a lost value (C2). The reading compares each wrapper with learned-3, then with learned-LOO.

Inputs checked first: v6a's arms are recomputed on all eight runs and must equal results/v6a/wrapper_comparison.json;
learned-3 learns from the development runs only; the rebuilt C4 world holds every identifier of the test outputs.
C2's outputs are DataForSEO responses: the results file holds counts and field paths, never a value.
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict

from tracetrim.measure import tokenizer
from tracetrim.projection import learn
from tracetrim.traces import load
from tracetrim.usage import analyse, first_written, keys_of, written_after

from experiments.baselines import _ranked, leaf_paths, minified, pct, removed_used
from experiments.paths import ROOT, STUDY_TRACES
from experiments.v6a import wrapper as W
from experiments.v6a.posthoc_information import forms_kept, readable
from experiments.v6a2 import classify as K

CASES = ("C4", "C2")
LOCK = ROOT / "protocol-v6a2.lock"
V6A = ROOT / "results" / "v6a" / "wrapper_comparison.json"
OUT = ROOT / "results" / "v6a2" / "wrapper_comparison.json"
WRAPPERS = ("W0", "W1", "W2")
LEARNED = ("learned-3", "learned-LOO")
ARMS = ("raw", "minified", *WRAPPERS, *LEARNED, "W1|learned-3", "W2|learned-3")
TRIMMING = ARMS[2:]
# The reading of protocol v6a2: points of the minified tokens, and calls of the primary miss measure.
ENOUGH_POINTS, BETTER_POINTS, MORE_MISSES = -2.0, 5.0, 2


def check_frozen() -> dict:
    lock = json.loads(LOCK.read_text())
    changed = [f for f, h in lock["files"].items() if f != "protocol-v6a2.md"
               and hashlib.sha256((ROOT / f).read_bytes()).hexdigest() != h]
    if changed:
        raise SystemExit(f"files frozen by protocol-v6a2.lock have changed: {changed}")
    return lock


def wrapper(arm: str, case: str) -> W.Wrapper:
    if arm == "W0":
        return W.Wrapper.load(case)
    return W.Wrapper(json.loads((ROOT / "experiments" / "v6a2" / "wrappers" / arm / f"{case}.json").read_text("utf-8")))


def reading(d_tok: float, d_miss: int) -> str:
    """Protocol v6a2, «Reading, fixed now»: d_tok in points of the minified tokens (> 0: the wrapper removes more),
    d_miss in calls of the primary measure (> 0: the wrapper loses more)."""
    if d_tok >= ENOUGH_POINTS and d_miss <= 0:
        return "a developer's wrapper is enough"
    if (d_tok < ENOUGH_POINTS and d_miss >= 0) or (d_miss >= MORE_MISSES and d_tok < BETTER_POINTS):
        return "learning does better"
    return "trade-off"


def reproduce_v6a(case, names, study1, default, wraps, count):
    """v6a's arms on all eight runs, as v6a measured them: must equal its results file."""
    tok, miss = Counter(), Counter()
    for i, (calls, calls_d) in enumerate(zip(study1, default)):
        proj = learn(default[:i] + default[i + 1:])
        for c in calls:
            outs = {"raw": c.output, "minified": minified(c.output), "wrapper": wraps["W0"].apply(c.tool, c.output),
                    "learned": proj.apply(c.tool, c.output, keep_empty=True, compact=True)}
            for arm, out in outs.items():
                tok[arm] += count(out)
                miss[arm] += bool(removed_used(c, out, c.used))
    ref = json.loads(V6A.read_text())["cases"][case]
    for arm in ("raw", "minified", "wrapper", "learned"):
        assert tok[arm] == ref["tokens"][arm], f"{case} {arm}: tokens {tok[arm]} != v6a {ref['tokens'][arm]}"
        assert miss[arm] == ref["misses"][arm]["calls"], f"{case} {arm}: misses {miss[arm]} != v6a"
    return {"runs": len(names), "tokens": {"raw": tok["raw"], "minified": tok["minified"]}}


def measure(case: str, lock: dict, count) -> dict:
    paths = sorted((STUDY_TRACES / case).glob("A*.jsonl"))
    names = [p.stem for p in paths]
    assert names == sorted(lock["dev_runs"] + lock["test_runs"]), f"{case}: runs {names}"
    traces = [load(p) for p in paths]
    study1 = [analyse(t, normalize=False, comma_grouping=False) for t in traces]   # what a miss is counted against
    default = [analyse(t) for t in traces]                                          # what learning learns from
    wraps = {a: wrapper(a, case) for a in WRAPPERS}
    v6a = reproduce_v6a(case, names, study1, default, wraps, count)

    dev = [i for i, n in enumerate(names) if n in lock["dev_runs"]]
    test = [i for i, n in enumerate(names) if n in lock["test_runs"]]
    assert [names[i] for i in dev] == lock["dev_runs"] and not set(dev) & set(test)
    learned3 = learn([default[i] for i in dev])                        # the development runs only

    tokens, per_tool = Counter(), defaultdict(Counter)
    field_miss, value_miss, nowhere, primary = Counter(), Counter(), Counter(), Counter()
    by_class = {a: Counter() for a in TRIMMING}          # C4: calls with a lost value of each class
    lost_fields = {a: Counter() for a in TRIMMING}       # field paths whose used value is lost
    calls_n = structured = 0
    unknown = set()
    for i in test:
        trace, calls, calls_d = traces[i], study1[i], default[i]
        loo = learn(default[:i] + default[i + 1:])
        pos, first, _ = first_written(trace)
        at = [k for k, e in enumerate(trace.events) if e.kind == "call" and e.output is not None]
        assert len(at) == len(calls), f"{case} {names[i]}: calls out of step"
        run_outs = []
        for c, cd in zip(calls, calls_d):
            assert (c.tool, c.output) == (cd.tool, cd.output)
            run_outs.append({
                "raw": c.output, "minified": minified(c.output),
                **{a: wraps[a].apply(c.tool, c.output) for a in WRAPPERS},
                "learned-3": learned3.apply(c.tool, c.output, keep_empty=True, compact=True),
                "learned-LOO": loo.apply(c.tool, c.output, keep_empty=True, compact=True),
                "W1|learned-3": wraps["W1"].union(learned3, c.tool, c.output),
                "W2|learned-3": wraps["W2"].union(learned3, c.tool, c.output)})
        in_run = {a: set().union(*[readable(o[a]) for o in run_outs]) for a in ARMS}
        for k, c, outs in zip(at, calls, run_outs):
            calls_n += 1
            structured += c.structured
            if c.structured and case == "C4":
                unknown |= K.unknown_ids(c.payload)
            # Every used leaf, with the forms in which the run wrote it later (Study 1's detection).
            used = []
            if c.structured:
                for path, value, owner, rel in K.walk(c.payload):
                    keys = keys_of(value, comma_grouping=False)
                    if written_after(value, keys, first, pos[k]):
                        used.append((path, value, owner, rel, {x for x in keys if first.get(x, -1) > pos[k]}))
                assert {u[0] for u in used} == c.used, f"{case} {names[i]}: used fields differ from Study 1's"
            for arm, out in outs.items():
                n = count(out)
                tokens[arm] += n
                per_tool[c.tool][arm] += n
                if arm in ("raw", "minified"):
                    continue
                field_miss[arm] += bool(removed_used(c, out, c.used))
                after = leaf_paths(out)
                if after is None or not used:
                    continue
                kept = forms_kept(out)
                lost = [u for u in used if u[0] not in after and not (u[4] & kept)]
                if not lost:
                    continue
                value_miss[arm] += 1
                nowhere[arm] += any(not (u[4] & in_run[arm]) for u in lost)
                lost_fields[arm].update({u[0] for u in lost})
                if case == "C4":
                    classes = {K.classify(u[1], u[2], u[3]) for u in lost}
                    by_class[arm].update(classes)
                    primary[arm] += bool(classes & set(K.TASK_FACTS))
                else:
                    primary[arm] += 1
    assert not unknown, f"{case}: identifiers not in the rebuilt world: {len(unknown)}"

    raw, mini = tokens["raw"], tokens["minified"]
    rem_raw = {a: 1 - tokens[a] / raw for a in ARMS}
    rem_min = {a: 1 - tokens[a] / mini for a in ARMS}
    readings = {}
    for wr in WRAPPERS:
        for la in LEARNED:
            d_tok = 100 * (rem_min[wr] - rem_min[la])
            d_miss = primary[wr] - primary[la]
            readings[f"{wr} vs {la}"] = {"points": d_tok, "primary_misses": d_miss, "result": reading(d_tok, d_miss)}
    unions = {u: {"removes_less_than_either": rem_min[u] < min(rem_min[w], rem_min["learned-3"]),
                  "primary_no_more_than_the_better": primary[u] <= min(primary[w], primary["learned-3"])}
              for u, w in (("W1|learned-3", "W1"), ("W2|learned-3", "W2"))}
    return {
        "input_check": {"v6a_reproduced_on_all_runs": True, **v6a, "dev_runs": lock["dev_runs"],
                        "test_runs": lock["test_runs"], "learned-3_learned_from": [names[i] for i in dev],
                        "test_calls": calls_n, "test_structured_calls": structured,
                        **({"c4_world_holds_every_identifier": True} if case == "C4" else {})},
        "tokens": {a: tokens[a] for a in ARMS},
        "removed_vs_raw": rem_raw,
        "removed_vs_minified": rem_min,
        "primary_miss_measure": "calls with a lost task fact (identifier or scenario fact)" if case == "C4"
                                else "calls with a lost value",
        "primary_misses": {a: primary[a] for a in TRIMMING},
        "field_misses": {a: field_miss[a] for a in TRIMMING},
        "value_misses": {a: value_miss[a] for a in TRIMMING},
        "value_misses_nowhere_else_in_the_run": {a: nowhere[a] for a in TRIMMING},
        **({"value_misses_by_class": {a: {k: by_class[a][k] for k in K.CLASSES} for a in TRIMMING}}
           if case == "C4" else {}),
        "fields_whose_value_is_lost": {a: _ranked(lost_fields[a]) for a in TRIMMING if lost_fields[a]},
        "per_tool": {t: dict(v) for t, v in sorted(per_tool.items())},
        "reading": readings,
        "unions": unions,
    }


def main():
    lock = check_frozen()
    count = tokenizer()
    res = {case: measure(case, lock, count) for case in CASES}

    print(f"\n  DEVELOPER'S WRAPPER vs LEARNING (protocol v6a2): test runs {lock['test_runs']}, "
          f"development runs {lock['dev_runs']}, tokens o200k_base\n")
    w = 14
    print(f"  {'case':<5}{'measure':<26}" + "".join(f"{a:>{w}}" for a in TRIMMING))
    for case, r in res.items():
        ic = r["input_check"]
        print(f"  {case:<5}{'tokens vs minified':<26}" + "".join(f"{pct(r['removed_vs_minified'][a]):>{w}}" for a in TRIMMING))
        print(f"  {'':<5}{'tokens vs raw':<26}" + "".join(f"{pct(r['removed_vs_raw'][a]):>{w}}" for a in TRIMMING))
        for label, key in (("PRIMARY misses", "primary_misses"), ("value misses", "value_misses"),
                           ("  nowhere else in run", "value_misses_nowhere_else_in_the_run"),
                           ("field misses (Study 1)", "field_misses")):
            print(f"  {'':<5}{label:<26}" + "".join(f"{r[key][a]:>{w}}" for a in TRIMMING))
        if case == "C4":
            for cl in K.CLASSES:
                print(f"  {'':<5}{'  lost ' + cl:<26}" + "".join(f"{r['value_misses_by_class'][a][cl]:>{w}}" for a in TRIMMING))
        print(f"  {'':<5}({ic['test_calls']} test calls, {ic['test_structured_calls']} structured; "
              f"primary: {r['primary_miss_measure']})\n")
    print("  reading (protocol v6a2): points of the minified tokens removed beyond the learned arm, primary misses")
    for case, r in res.items():
        for k, v in r["reading"].items():
            print(f"    {case} {k:<20} {v['points']:+6.1f} points {v['primary_misses']:+4d} misses   {v['result']}")
    print("\n  input check: v6a's arms recomputed on all eight runs equal results/v6a/wrapper_comparison.json; "
          "learned-3 learned from the development runs only; the rebuilt C4 world holds every identifier")
    out = {"protocol": "protocol-v6a2.md", "lock": "protocol-v6a2.lock",
           "traces": "the Phase A traces of Studies 1-3 ($TRACETRIM_TRACES), read only",
           "arms": list(ARMS), "dev_runs": lock["dev_runs"], "test_runs": lock["test_runs"],
           "reading_thresholds": {"enough_points": ENOUGH_POINTS, "better_points": BETTER_POINTS,
                                  "more_misses": MORE_MISSES},
           "cases": res}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\n  written: {OUT.relative_to(ROOT)}\n")


if __name__ == "__main__":
    main()
