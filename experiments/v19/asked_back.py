"""What the two agents of protocol v7a asked back with `expand`, and what the option `hidden_values` would have shown.

  python -m experiments.v19.asked_back       # results/v19/asked_back.json (no model, no spend: recorded runs)

One unit is a name an agent asked for in one result (a field, or a group such as `data[].lines`), counted once however
many times it was asked back. "Empty or zero": every value under it in that result is null, "", 0 or false. "On the line":
with the option, the `[trimmed]` line the result would have had gives its value. Results held one or two records. What the
agents would have asked with the option on is not in the traces.
"""
from __future__ import annotations

import glob
import json
import re
from concurrent.futures import ProcessPoolExecutor

from tracetrim.engine import Engine, _matches, generic, split_notice
from tracetrim.measure import tokenizer
from tracetrim.runtime import Policy
from tracetrim.usage import leaves

from experiments.paths import ROOT

POLICY = ROOT / "experiments/v3/material/policies/C4/P/config.json"
OUT = ROOT / "results/v19/asked_back.json"
ID = re.compile(r"\[trimmed\] call_id=(c[0-9a-f]{8})")


def model(name: str) -> tuple[str, dict]:
    count = tokenizer()
    size = lambda text: count(ID.sub("[trimmed] call_id=c00000000", text))       # noqa: E731 - ids vary in tokens
    off, on = (Engine(policy=Policy.load(POLICY), breakdown=False, text_preview=40, hidden_values=v) for v in (False, True))
    n = {"runs": 0, "trimmed_results": 0, "results_with_values": 0, "names_asked_back": 0, "empty_or_zero": 0, "on_the_line": 0, "unmatched_requests": 0}
    added = different = 0
    for f in sorted(glob.glob(str(ROOT / f"out/v7a/{name}/traces/C4-*/*/T.jsonl"))):
        n["runs"] += 1
        results, asked = {}, set()
        for e in map(json.loads, open(f)):
            if e.get("kind") != "call":
                continue
            if e["tool"] != "expand":
                sent = e.get("sent") or e["output"]
                if m := ID.search(sent):
                    a, b = off.trimmer.observe(e["tool"], e["output"]), on.trimmer.observe(e["tool"], e["output"])
                    different += ID.sub("", a.text) != ID.sub("", sent)          # the input must be read as the run saw it
                    added += size(b.text) - size(a.text)
                    shown = {g.split("=")[0] for g in split_notice(b.text)[1]["hidden"] if "=" in g}
                    n["results_with_values"] += bool(shown)
                    results[m[1]] = (json.loads(e["output"]), a.hidden, shown)
                    n["trimmed_results"] += 1
                continue
            args = json.loads(e["arguments"]) if isinstance(e["arguments"], str) else e["arguments"]
            _, hidden, _ = results.get(args.get("call_id"), (None, (), None))
            wanted = args.get("fields") or []
            for w in map(generic, [wanted] if isinstance(wanted, str) else wanted):
                if any(_matches(w).match(h.replace("[]", "[0]")) for h in hidden):
                    asked.add((args["call_id"], w))
                else:
                    n["unmatched_requests"] += 1
        for cid, w in asked:
            payload, _, shown = results[cid]
            values = [v for p, v in leaves(payload) if _matches(w).match(p.replace("[]", "[0]"))]
            n["names_asked_back"] += 1
            n["empty_or_zero"] += all(v in (None, "", 0) for v in values)
            n["on_the_line"] += w in shown
    assert n["trimmed_results"] and not different, f"{different} results differ from what the model received"
    return name, {**n, "share_empty_or_zero": round(n["empty_or_zero"] / n["names_asked_back"], 3),
                  "share_on_the_line": round(n["on_the_line"] / n["names_asked_back"], 3),
                  "tokens_added_per_trimmed_result": round(added / n["trimmed_results"], 1)}


def main():
    with ProcessPoolExecutor(2) as pool:
        res = dict(pool.map(model, ("helium", "hydrogen")))
    OUT.write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
