#!/usr/bin/env python3
"""Does a wrapper written by hand for the task do as well as the learned projection? (protocol v6a; offline, no spend)

  export TRACETRIM_TRACES=$HOME/progetti/tracetrim/traces
  PYTHONPATH=src .venv/bin/python -m experiments.v6a.wrapper_comparison     # table + results/v6a/wrapper_comparison.json

Why: a reader of the paper asked whether learning is needed at all, or whether a parser written by someone who
knows the task is enough. Study 3 compared the learned projection with a minifier, a static filter and Headroom,
never with such a wrapper. Protocol v6a fixes the cases (C4 billing, C2 SEO content gap), the arms, the measures and
the reading; the wrappers (experiments/v6a/wrappers/) were written blind and frozen, with the module that applies
them, in protocol-v6a.lock before this script was written.

Arms, on the same held-out calls (every call of every Phase A run), as experiments/baselines.py measures them:
  raw, minified, static   references; minified and static are Study 3's own functions
  wrapper                 the hand-written wrapper of the case
  learned                 the default prudent projection, learned from the other runs of the case (Study 3's arm)
  wrapper|learned         a field survives if either keeps it

Tokens: tracetrim's tokenizer (tiktoken o200k_base). Misses: Study 1's detection; sensitivity with the library's
default detection. The inputs are checked before anything is written: runs, calls, raw tokens and Study 1's
leave-one-out against results/phase_a.json, minified against results/reserialize.json, and the static and learned
arms against Study 3's results/baselines.json. A parser that silently skipped outputs would give plausible, wrong
numbers; a library that changed since Study 3 would give a different learned arm.

C2's outputs are DataForSEO responses: the results file holds counts and field paths, never a value.
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict

from tracetrim.measure import tokenizer
from tracetrim.projection import learn
from tracetrim.traces import load
from tracetrim.usage import analyse

from experiments.baselines import _ranked, check_inputs, minified, pct, removed_used, static
from experiments.paths import ROOT, STUDY_TRACES
from experiments.v6a import wrapper as W

CASES = ("C4", "C2")            # protocol order: the clear task first
ARMS = ("raw", "minified", "static", "wrapper", "learned", "wrapper|learned")
OUT = ROOT / "results" / "v6a" / "wrapper_comparison.json"
LOCK = ROOT / "protocol-v6a.lock"
# The reading of protocol v6a, in percentage points of the minified tokens and in calls.
TOKENS_POINTS, MISS_CALLS, FEWER_MISSES = 5.0, 2, 3
# Not preregistered, labelled as such (deviation 2 of protocol-v6a.md): Study 3 found that every miss on this field
# in C4 is a coincidence of the detection (the value "customer" or "charge" read in the name of a later argument).
COINCIDENCE = "data[].object"


def check_frozen():
    """The wrappers and the module that applies them must be the frozen ones. protocol-v6a.md itself is left out:
    its Deviations section is written after the freeze, as the protocol says."""
    files = json.loads(LOCK.read_text())["files"]
    changed = [f for f, h in files.items() if f != "protocol-v6a.md"
               and hashlib.sha256((ROOT / f).read_bytes()).hexdigest() != h]
    if changed:
        raise SystemExit(f"files frozen by protocol-v6a.lock have changed: {changed}")


def reading(w_rem: float, l_rem: float, w_miss: int, l_miss: int) -> str:
    """Protocol v6a, «Reading, fixed now». Removed shares against minified, misses in calls.
    Equivalence is checked first, so a difference of exactly 5 points reads as equivalent."""
    d_tok = 100 * (w_rem - l_rem)            # > 0: the wrapper removes more
    d_miss = w_miss - l_miss                 # > 0: the wrapper loses more calls
    if abs(d_tok) <= TOKENS_POINTS and abs(d_miss) <= MISS_CALLS:
        return "equivalent"
    if (d_tok >= TOKENS_POINTS and d_miss <= MISS_CALLS) or (d_miss <= -FEWER_MISSES and abs(d_tok) <= TOKENS_POINTS):
        return "wrapper better"
    if (d_tok <= -TOKENS_POINTS and d_miss >= -MISS_CALLS) or (d_miss >= FEWER_MISSES and abs(d_tok) <= TOKENS_POINTS):
        return "learned better"
    return "trade-off"


def measure(case: str, count) -> dict:
    paths = sorted((STUDY_TRACES / case).glob("A*.jsonl"))
    names = [p.stem for p in paths]
    traces = [load(p) for p in paths]
    study1 = [analyse(t, normalize=False, comma_grouping=False) for t in traces]   # what a miss is counted against
    default = [analyse(t) for t in traces]                                          # what the learned arm learns from
    check = check_inputs(case, names, study1, count)
    wrap = W.load(case)

    tokens = Counter()
    structured = 0
    misses = Counter()
    misses_sens = Counter()
    misses_posthoc = Counter()
    missed_fields = {a: Counter() for a in ARMS}
    per_tool = defaultdict(Counter)
    # Shape check: structured calls of a wrapped tool, those in which the wrapper keeps no leaf, and the patterns
    # that matched a leaf at least once.
    shape_calls, shape_empty, matched = Counter(), Counter(), defaultdict(set)
    for i, (calls, calls_d) in enumerate(zip(study1, default)):
        proj = learn(default[:i] + default[i + 1:])          # prudent, full, unseen kept, ids protected
        for c, cd in zip(calls, calls_d):
            assert (c.tool, c.output) == (cd.tool, cd.output), f"{case} {names[i]}: analyses out of step"
            outs = {"raw": c.output, "minified": minified(c.output), "static": static(c.output),
                    "wrapper": wrap.apply(c.tool, c.output),
                    "learned": proj.apply(c.tool, c.output, keep_empty=True, compact=True),
                    "wrapper|learned": wrap.union(proj, c.tool, c.output)}
            structured += c.structured
            t = per_tool[c.tool]
            t["calls"] += 1
            t["structured"] += c.structured
            for arm, out in outs.items():
                n = count(out)
                tokens[arm] += n
                t[arm] += n
                lost = removed_used(c, out, c.used)
                misses[arm] += bool(lost)
                missed_fields[arm].update(lost)
                misses_posthoc[arm] += bool(lost - {COINCIDENCE})
                misses_sens[arm] += bool(removed_used(c, out, cd.used))
            if c.structured and wrap.covers(c.tool):
                kept = wrap.kept(c.tool, c.payload)
                shape_calls[c.tool] += 1
                shape_empty[c.tool] += not kept
                for k, pat in enumerate(wrap.patterns[c.tool]):
                    if any(pat.match(p) for p in kept):
                        matched[c.tool].add(k)

    assert tokens["raw"] == check["raw"], f"{case}: raw {tokens['raw']} != phase_a {check['raw']}"
    rs = json.loads((ROOT / "results" / "reserialize.json").read_text())["cases"][case]["phase_a"]
    assert tokens["minified"] == rs["minified"], f"{case}: minified {tokens['minified']} != reserialize {rs['minified']}"
    assert misses["raw"] == misses["minified"] == 0, f"{case}: a lossless arm lost a field"
    base = json.loads((ROOT / "results" / "baselines.json").read_text())["cases"][case]
    for arm in ("static", "learned"):
        assert tokens[arm] == base["tokens"][arm], f"{case}: {arm} tokens {tokens[arm]} != baselines {base['tokens'][arm]}"
        assert misses[arm] == base["misses"][arm]["calls"], \
            f"{case}: {arm} misses {misses[arm]} != baselines {base['misses'][arm]['calls']}"

    raw, mini = tokens["raw"], tokens["minified"]
    rem_raw = {a: 1 - tokens[a] / raw for a in ARMS}
    rem_min = {a: 1 - tokens[a] / mini for a in ARMS}
    spec = json.loads((W.WRAPPERS / f"{case}.json").read_text(encoding="utf-8"))["tools"]
    return {
        "input_check": check | {"structured_calls": structured, "minified_matches_reserialize_json": True,
                                "static_and_learned_match_baselines_json": True},
        "tokens": {a: tokens[a] for a in ARMS},
        "removed_vs_raw": rem_raw,
        "removed_vs_minified": rem_min,
        "misses": {a: {"calls": misses[a], "of_structured_calls": structured,
                       "share": misses[a] / structured if structured else 0} for a in ARMS},
        "misses_sensitivity_default_detection": {a: misses_sens[a] for a in ARMS},
        "misses_without_coincidence_posthoc": {"field": COINCIDENCE, "preregistered": False,
                                               "calls": {a: misses_posthoc[a] for a in ARMS}},
        "missed_fields": {a: _ranked(missed_fields[a]) for a in ARMS if missed_fields[a]},
        "per_tool": {tool: dict(v) for tool, v in sorted(per_tool.items())},
        "shape_check": {tool: {"structured_calls": shape_calls[tool], "calls_with_nothing_kept": shape_empty[tool],
                               "patterns_never_matched": [p for k, p in enumerate(spec[tool]) if k not in matched[tool]]}
                        for tool in spec},
        "reading": {
            "wrapper_minus_learned_points": 100 * (rem_min["wrapper"] - rem_min["learned"]),
            "wrapper_minus_learned_misses": misses["wrapper"] - misses["learned"],
            "result": reading(rem_min["wrapper"], rem_min["learned"], misses["wrapper"], misses["learned"]),
            "union_removes_less_than_either": rem_min["wrapper|learned"] < min(rem_min["wrapper"], rem_min["learned"]),
            "union_misses_no_more_than_the_better": misses["wrapper|learned"] <= min(misses["wrapper"], misses["learned"]),
        },
    }


def main():
    check_frozen()
    count = tokenizer()
    res = {}
    for case in CASES:
        if not any((STUDY_TRACES / case).glob("A*.jsonl")):
            raise SystemExit(f"{case}: no Phase A traces in {STUDY_TRACES}: set TRACETRIM_TRACES")
        res[case] = measure(case, count)

    print("\n  WRAPPER vs LEARNED (protocol v6a): Phase A, every call held out, tokens o200k_base\n")
    print(f"  {'case':<5}{'runs':>5}{'calls':>6}{'struct.':>8}{'raw tok':>10}{'minified':>10}")
    for case, r in res.items():
        ic = r["input_check"]
        print(f"  {case:<5}{ic['runs']:>5}{ic['calls']:>6}{ic['structured_calls']:>8}{ic['raw']:>10,}{r['tokens']['minified']:>10,}")
    arms = ARMS[2:]
    print("\n  tokens removed vs minified (vs raw in brackets); misses: structured calls that lose a used field")
    print(f"  {'case':<5}" + "".join(f"{a:>22}" for a in arms))
    for case, r in res.items():
        print(f"  {case:<5}" + "".join(f"{pct(r['removed_vs_minified'][a]) + ' (' + pct(r['removed_vs_raw'][a]) + ')':>22}"
                                     for a in arms))
        print(f"  {'':<5}" + "".join(f"{str(r['misses'][a]['calls']) + ' miss (' + format(r['misses'][a]['share'], '.0%') + ')':>22}"
                                     for a in arms))
        ph = r["misses_without_coincidence_posthoc"]["calls"]
        print(f"  {'':<5}" + "".join(f"{str(ph[a]) + ' w/o object*':>22}" for a in arms))
    print("\n  reading (protocol v6a): " + "; ".join(
        f"{c} {r['reading']['result']} ({r['reading']['wrapper_minus_learned_points']:+.1f} points, "
        f"{r['reading']['wrapper_minus_learned_misses']:+d} misses)" for c, r in res.items()))
    print("  * not preregistered: misses without data[].object, the coincidence of detection found in Study 3")
    for case, r in res.items():
        for tool, s in r["shape_check"].items():
            if s["calls_with_nothing_kept"] or s["patterns_never_matched"]:
                print(f"  shape {case} {tool}: {s['calls_with_nothing_kept']}/{s['structured_calls']} structured calls "
                      f"with nothing kept; {len(s['patterns_never_matched'])} patterns never matched")
    print("\n  input check: runs, calls, raw tokens and Study 1's misses equal results/phase_a.json; minified equals"
          " results/reserialize.json; static and learned equal results/baselines.json")

    out = {"protocol": "protocol-v6a.md", "lock": "protocol-v6a.lock",
           "traces": "the Phase A traces of Studies 1-3 ($TRACETRIM_TRACES), read only",
           "wrappers": {c: f"experiments/v6a/wrappers/{c}.json" for c in CASES},
           "arms": list(ARMS), "reading_thresholds": {"tokens_points": TOKENS_POINTS, "miss_calls": MISS_CALLS,
                                                      "fewer_misses": FEWER_MISSES},
           "cases": res}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\n  written: {OUT.relative_to(ROOT)}\n")


if __name__ == "__main__":
    main()
