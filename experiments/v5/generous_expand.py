"""How much a more generous `expand` could save on the hard tasks, at most (no spend: it replays the traces).

  python -m experiments.v5.generous_expand          # results/v5c/generous_expand.json

Why: on the hard tasks `gemini-3.8-flash` recovers hidden fields one call and often one field per turn (4.6
expand-only turns per run in v3d), and every turn sends the whole conversation again: that, not the format, is where
its 1.5-1.7 times the cost of complete outputs comes from. An `expand` that returned more at once would remove the
turns spent asking again. Two rules, replayed on the recorded `expand` calls:

  call   the first `expand` on a call returns everything that call hid, whatever fields it named (a wrong name
         included): any later `expand` on the same call asks for nothing new
  tool   the first `expand` on a call returns everything hidden in every earlier trimmed call of the same tool

An `expand` is redundant under a rule if what it asks was already returned. A turn would vanish if it held only
redundant `expand` calls. The share of the cost that would vanish counts those turns' requests, input and output,
and what they added, which every later request sent again. A rough estimate, not a bound: it assumes the agent would
have done everything else the same, and it leaves out the larger answers that the generous rules would send at
every later turn (written per run as the hidden characters they would bring back, not weighed).
"""
from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path
from statistics import mean

from experiments.paths import ROOT

PRICES = {"gemini-3.8-flash": json.loads((ROOT / "experiments/prices-e3.json").read_text()),
          "gpt-5.6-terra": json.loads((ROOT / "experiments/prices.json").read_text())}
CAMPAIGNS = {  # name -> (model, traces, arm)
    "P2 (v3d)": ("gemini-3.8-flash", "out/v3d/traces", "P2"),
    "T (v5a)": ("gemini-3.8-flash", "out/v5a/traces", "T"),
    "J (v5c)": ("gemini-3.8-flash", "out/v5c/traces", "J"),
    "P2 (v3c, GPT)": ("gpt-5.6-terra", "out/v3c/traces", "P2"),
}
CALL_ID = re.compile(r'call_id(?:=|"\s*:\s*")(c[0-9a-f]+)')


def cost_gone(meta: dict, gone: list[int], prices: dict) -> float:
    """The share of the run's cost that vanishes with the turns in `gone`: their requests (input and output), and
    what each of them added to the conversation, which every later request sent again. The run's cached share is
    applied evenly to its input."""
    t = meta["usage_per_turn"]
    n = len(t)
    added = {k: t[k + 1]["input"] - t[k]["input"] for k in gone if k + 1 < n}
    kept_input = sum(t[m]["input"] - sum(a for k, a in added.items() if k < m) for m in range(n) if m not in gone)
    u = meta["usage"]
    c = u.get("cached", 0) / u["input"] if u["input"] else 0
    p_in = (1 - c) * prices["input_per_mtok"] + c * prices["cached_input_per_mtok"]
    total = u["input"] * p_in + u["output"] * prices["output_per_mtok"]
    saved = (u["input"] - kept_input) * p_in + sum(t[k]["output"] for k in gone) * prices["output_per_mtok"]
    return saved / total


def replay(rows: list[dict], meta: dict, prices: dict) -> dict:
    calls = [r for r in rows if r.get("kind") == "call"]
    tool_of, turn_of, hidden_of = {}, {}, {}
    for r in calls:
        if r["tool"] == "expand":
            continue
        m = CALL_ID.search(r.get("sent") or "")
        if m:
            tool_of[m.group(1)] = r["tool"]
            turn_of[m.group(1)] = int(r["turn"])
            hidden_of[m.group(1)] = max(len(r["output"]) - len((r.get("sent") or "")), 0)
    out = {}
    for rule in ("call", "tool"):
        returned: set[str] = set()
        redundant = defaultdict(list)                 # turn -> [redundant?] for its expand calls
        brought = 0
        for r in calls:
            if r["tool"] != "expand":
                continue
            turn = int(r["turn"])
            try:
                cid = json.loads(r["arguments"] or "{}").get("call_id")
            except ValueError:
                cid = None
            redundant[turn].append(cid in returned)
            if cid in tool_of and cid not in returned:
                group = [cid] if rule == "call" else [c for c, t in tool_of.items()
                                                      if t == tool_of[cid] and turn_of[c] < turn]
                brought += sum(hidden_of[c] for c in group if c not in returned)
                returned.update(group)
        other = defaultdict(int)
        for r in calls:
            if r["tool"] != "expand":
                other[int(r["turn"])] += 1
        gone = [t for t, flags in redundant.items() if all(flags) and not other[t]]
        per_turn = meta["usage_per_turn"]
        billed = sum(u["input"] for u in per_turn)
        out[rule] = {"expand_calls": sum(len(f) for f in redundant.values()),
                     "redundant": sum(sum(f) for f in redundant.values()),
                     "turns_gone": len(gone),
                     "input_share_gone": sum(per_turn[t]["input"] for t in gone if t < len(per_turn)) / billed,
                     "cost_share_gone": cost_gone(meta, [t for t in gone if t < len(per_turn)], prices),
                     "hidden_chars_brought": brought}
    out["turns"] = len(meta["usage_per_turn"])
    out["expand_only_turns"] = sum(1 for t in {int(r["turn"]) for r in calls}
                                   if all(r["tool"] == "expand" for r in calls if int(r["turn"]) == t))
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, default=ROOT / "results/v5c/generous_expand.json")
    a = p.parse_args(argv)
    res = {}
    for name, (model, where, arm) in CAMPAIGNS.items():
        runs = []
        for path in sorted((ROOT / where).glob(f"C4b-*/*/{arm}.jsonl")):
            meta = json.loads(path.with_suffix("").with_suffix(".meta.json").read_text())
            runs.append(replay([json.loads(line) for line in path.open()], meta, PRICES[model]))
        if not runs:
            res[name] = {"model": model, "runs": 0}
            continue
        res[name] = {"model": model, "runs": len(runs), "turns": mean(r["turns"] for r in runs),
                     "expand_only_turns": mean(r["expand_only_turns"] for r in runs)}
        for rule in ("call", "tool"):
            res[name][rule] = {k: mean(r[rule][k] for r in runs) for k in runs[0][rule]}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, indent=2) + "\n")
    print(f"\n{'campagna':15} {'esec.':>5} {'turni':>6} {'solo expand':>11} | {'regola':6} {'expand':>7} {'ridondanti':>10} "
          f"{'turni via':>9} {'ingresso via':>12} {'costo via':>10}")
    for name, s in res.items():
        if not s["runs"]:
            print(f"{name:15} nessuna traccia")
            continue
        for rule in ("call", "tool"):
            r = s[rule]
            print(f"{name:15} {s['runs']:>5} {s['turns']:>6.2f} {s['expand_only_turns']:>11.2f} | {rule:6} {r['expand_calls']:>7.2f} "
                  f"{r['redundant']:>10.2f} {r['turns_gone']:>9.2f} {r['input_share_gone']:>11.1%} {r['cost_share_gone']:>10.1%}")
    print(f"written {a.out}")


if __name__ == "__main__":
    main()
