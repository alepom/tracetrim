"""The learned arm of the offline baselines (experiments/baselines.py), counted as the agent receives it: with the
`[trimmed]` line. Post hoc, asked by the review of version 7 of the paper; no model, no spend.

  export TRACETRIM_TRACES=$HOME/progetti/tracetrim/traces
  python -m experiments.v19.baselines_served         # results/v19/baselines_served.json

`results/baselines.json` counts the projected result alone. In a live run a result with something hidden also carries a
line that names the hidden fields, and a result that would weigh more with the line than whole goes on whole. Same
traces, same leave-one-out projections, same calls. The arms: `line`, the line as in 1.4; `previews`, with the first words of hidden
texts (the default since 1.5); `values`, with the constant values too (the default of automatic mode since 1.9).
"""
from __future__ import annotations

import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

from tracetrim.engine import Trimmer
from tracetrim.measure import tokenizer
from tracetrim.projection import learn
from tracetrim.runtime import Policy
from tracetrim.traces import load
from tracetrim.usage import analyse

from experiments.baselines import CASES, removed_used, static
from experiments.paths import ROOT, STUDY_TRACES

ARMS = {"line": {"text_preview": 0}, "previews": {}, "values": {"hidden_values": True}}
OUT = ROOT / "results/v19/baselines_served.json"


def case(name: str) -> dict:
    count, tokens, misses, whole = tokenizer(), Counter(), Counter(), Counter()
    runs = [analyse(load(p)) for p in sorted((STUDY_TRACES / name).glob("A*.jsonl"))]
    study1 = [analyse(load(p), normalize=False, comma_grouping=False) for p in sorted((STUDY_TRACES / name).glob("A*.jsonl"))]
    for i, calls in enumerate(runs):
        proj = learn(runs[:i] + runs[i + 1:])
        tools = {t: {"trim": "prudent", "expand": True} for t in proj.keep}
        trimmers = {a: Trimmer(Policy({"format": "tracetrim/config@1", "tools": tools, "compact": True, **kw}, proj)) for a, kw in ARMS.items()}
        for c, u in zip(calls, study1[i]):
            tokens["raw"] += count(c.output)
            tokens["static"] += count(static(c.output))
            tokens["payload"] += count(proj.apply(c.tool, c.output, keep_empty=True, compact=True))
            for a, t in trimmers.items():
                o = t.observe(c.tool, c.output)
                text = o.text.replace(o.call_id, "c00000000") if o.call_id else o.text       # a random id: its tokens vary
                tokens[a] += count(text)
                whole[a] += o.exposure == "full_cheaper"
                misses[a] += bool(removed_used(u, text.split("\n[trimmed]")[0], u.used))
    stored = json.loads((ROOT / "results/baselines.json").read_text())["cases"][name]["tokens"]
    assert (tokens["raw"], tokens["static"], tokens["payload"]) == (stored["raw"], stored["static"], stored["learned"]), name
    arms = ("payload", *ARMS)
    return {"runs": len(runs), "tokens": dict(tokens), "removed_vs_raw": {a: round(1 - tokens[a] / tokens["raw"], 4) for a in arms},
            "removed_vs_static": {a: round(1 - tokens[a] / tokens["static"], 4) for a in arms},
            "sent_whole_because_cheaper": dict(whole), "calls_with_a_miss": dict(misses)}


def main():
    with ProcessPoolExecutor(5) as pool:
        res = dict(zip(CASES, pool.map(case, CASES)))
    OUT.write_text(json.dumps({"post_hoc": True, "cases": res}, indent=1) + "\n")
    for c, r in res.items():
        print(c, "vs raw", r["removed_vs_raw"], "\n   vs static", r["removed_vs_static"], "\n   ", r["sent_whole_because_cheaper"], r["calls_with_a_miss"])


if __name__ == "__main__":
    main()
