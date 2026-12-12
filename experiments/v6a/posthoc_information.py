#!/usr/bin/env python3
"""NOT PREREGISTERED (protocol v6a, deviation 3): is a used value lost, or only the field that carried it?

  export TRACETRIM_TRACES=$HOME/progetti/tracetrim/traces
  PYTHONPATH=src .venv/bin/python -m experiments.v6a.posthoc_information     # results/v6a/posthoc_information.json

Why: the preregistered miss (Study 1's) counts a call when an arm removes a *field* whose value the run wrote
later. A wrapper keeps one copy of a value and drops its duplicates: Stripe's line item repeats the invoice id that
`data[].id` holds, `amount_captured` repeats `amount`, a SERP breadcrumb repeats the words of the URL. Study 1's
miss counts each duplicate as lost, although the agent can still read the value. Learning keeps every field whose
value reappears, duplicates included, so the measure weighs on the wrapper more than on the learned arm.

This script asks the question after seeing the results, and says so: a call has an *information miss* in an arm
when a used value of a removed field has none of the forms in which the run wrote it later (Study 1's detection:
the same words, the same number) anywhere in what the arm kept of that call's output. Same calls, same arms, same
detection as experiments/v6a/wrapper_comparison.py; the preregistered numbers are checked again here first.
It is reported next to the preregistered misses, never instead of them.
"""
from __future__ import annotations

import json
import urllib.parse
from collections import Counter

from tracetrim.projection import learn
from tracetrim.traces import load
from tracetrim.usage import analyse, first_written, keys_of, leaves, ngrams, parse_output, words, written_after

from experiments.baselines import _ranked, leaf_paths, minified, pct, static
from experiments.paths import ROOT, STUDY_TRACES
from experiments.v6a import wrapper as W
from experiments.v6a.wrapper_comparison import ARMS, CASES, OUT as PREREGISTERED, check_frozen

OUT = ROOT / "results" / "v6a" / "posthoc_information.json"


def forms_kept(out: str):
    """Every form in which a value could be read in this output: the word n-grams of its strings and the keys of
    its numbers, as the detection builds them (Study 1: no comma grouping). None: the output is not JSON, and no
    arm touched it."""
    p = parse_output(out)
    if not isinstance(p, (dict, list)):
        return None
    forms = set()
    for _, v in leaves(p):
        if isinstance(v, str):
            forms |= ngrams(words(v))
        else:
            forms.update(keys_of(v, comma_grouping=False))
    return forms


def readable(out: str) -> set:
    """The forms of a whole output: its values if it is JSON, its words if it is prose."""
    kept = forms_kept(out)
    return kept if kept is not None else ngrams(words(out))


def serp_urls(payload) -> Counter:
    """Organic results, and those whose `url` is a redirect link (the address of the page is in its query): then
    the address can be read only in the breadcrumb. Counts only, no value."""
    n = Counter()
    for it in (payload.get("items") or []) if isinstance(payload, dict) else []:
        if isinstance(it, dict) and it.get("type") == "organic":
            n["organic"] += 1
            n["url_is_a_redirect"] += "url=" in (urllib.parse.urlparse(str(it.get("url") or "")).query or "")
    return n


def used_values(trace, calls):
    """Per call: {path: [the forms of each used value that the run wrote after the call]}, Study 1's detection.
    Checked against analyse(): the same fields are used."""
    pos, first, _ = first_written(trace)
    at = [i for i, e in enumerate(trace.events) if e.kind == "call" and e.output is not None]
    assert len(at) == len(calls), "calls out of step with the trace"
    out = []
    for i, c in zip(at, calls):
        used = {}
        if c.structured:
            for path, value in leaves(c.payload):
                k = keys_of(value, comma_grouping=False)
                if written_after(value, k, first, pos[i]):
                    used.setdefault(path, []).append({x for x in k if first.get(x, -1) > pos[i]})
        assert set(used) == c.used, "used fields differ from Study 1's detection"
        out.append(used)
    return out


def measure(case: str) -> dict:
    paths = sorted((STUDY_TRACES / case).glob("A*.jsonl"))
    traces = [load(p) for p in paths]
    study1 = [analyse(t, normalize=False, comma_grouping=False) for t in traces]
    default = [analyse(t) for t in traces]
    wrap = W.load(case)
    field_misses, info_misses, nowhere_misses = Counter(), Counter(), Counter()
    lost_fields = {a: Counter() for a in ARMS}
    redirects = Counter()
    for i, (trace, calls) in enumerate(zip(traces, study1)):
        proj = learn(default[:i] + default[i + 1:])
        run_outs = []
        for c in calls:
            run_outs.append({"raw": c.output, "minified": minified(c.output), "static": static(c.output),
                             "wrapper": wrap.apply(c.tool, c.output),
                             "learned": proj.apply(c.tool, c.output, keep_empty=True, compact=True),
                             "wrapper|learned": wrap.union(proj, c.tool, c.output)})
            if c.structured and c.tool == "serp_organic_live_advanced":
                redirects.update(serp_urls(c.payload))
        # What the agent could read anywhere in the run, arm by arm: every kept output, prose included.
        in_run = {a: set().union(*[readable(o[a]) for o in run_outs]) for a in ARMS}
        for c, used, outs in zip(calls, used_values(trace, calls), run_outs):
            for arm, out in outs.items():
                after = leaf_paths(out)
                if after is None or not used:
                    continue
                before = {p for p, _ in leaves(c.payload)}
                removed = {p for p in used if p in before and p not in after}
                field_misses[arm] += bool(removed)
                if not removed:
                    continue
                kept = forms_kept(out)
                # Lost: some used value of a removed field has none of its later forms left in this output.
                lost = {p for p in removed if any(not (f & kept) for f in used[p])}
                info_misses[arm] += bool(lost)
                lost_fields[arm].update(lost)
                # Nor in any other output of the run, as this arm gives it: the only copy was removed.
                nowhere_misses[arm] += any(not (f & in_run[arm]) for p in lost for f in used[p])
    pre = json.loads(PREREGISTERED.read_text())["cases"][case]["misses"]
    for arm in ARMS:
        assert field_misses[arm] == pre[arm]["calls"], f"{case} {arm}: {field_misses[arm]} != preregistered"
    s = pre["raw"]["of_structured_calls"]
    return {"preregistered_misses": {a: pre[a]["calls"] for a in ARMS},
            "information_misses": {a: {"calls": info_misses[a], "of_structured_calls": s,
                                       "share": info_misses[a] / s if s else 0} for a in ARMS},
            "information_misses_nowhere_else_in_the_run": {a: nowhere_misses[a] for a in ARMS},
            "fields_whose_value_is_lost": {a: _ranked(lost_fields[a]) for a in ARMS if lost_fields[a]},
            **({"serp_organic_results": dict(redirects)} if redirects else {})}


def main():
    check_frozen()
    res = {case: measure(case) for case in CASES}
    print("\n  NOT PREREGISTERED: information misses (a used value no longer readable anywhere in the call's output)\n")
    print(f"  {'case':<5}" + "".join(f"{a:>26}" for a in ARMS[2:]))
    for case, r in res.items():
        print(f"  {case:<5}" + "".join(
            f"{str(r['preregistered_misses'][a]) + ' field, ' + str(r['information_misses'][a]['calls']) + ' value':>26}"
            for a in ARMS[2:]))
    for case, r in res.items():
        f = r["fields_whose_value_is_lost"].get("wrapper", {})
        print(f"  {case} wrapper, values lost: " + ", ".join(f"{k} {v}" for k, v in list(f.items())[:8]))
        print(f"  {case} calls whose lost value is nowhere else in the run: "
              + ", ".join(f"{a} {r['information_misses_nowhere_else_in_the_run'][a]}" for a in ARMS[2:]))
        if "serp_organic_results" in r:
            o = r["serp_organic_results"]
            print(f"  {case} organic results {o['organic']}, url is a redirect {o['url_is_a_redirect']}")
    out = {"preregistered": False, "deviation": "protocol-v6a.md, deviation 3",
           "definition": "a call counts when a used value (Study 1's detection) of a field the arm removed has none of "
                         "the forms in which the run wrote it later anywhere in what the arm kept of that output",
           "cases": res}
    OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\n  written: {OUT.relative_to(ROOT)}\n")


if __name__ == "__main__":
    main()
