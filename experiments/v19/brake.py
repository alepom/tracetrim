"""The brake of 1.9 on the recorded runs of every campaign with complete and trimmed arms (no model, no spend).

  python -m experiments.v19.brake       # results/v19/brake.json (costs as ratios only)

A sequence of 100 runs is drawn from the recorded ones: complete runs while learning (5) and while stopped, trimmed runs
otherwise, with the library's own rule (`tracetrim.brake.step`) deciding after each. 1,000 sequences per campaign, with and
without the billed tokens (the MCP proxy does not have them). Reported: the cost over complete outputs of trimming
always and of trimming with the brake, and how often it trims.

Limits. The thresholds were chosen after seeing these runs: this is a check of the rule, not evidence that it saves.
The task of each run is drawn at random, and a run does not depend on the one before. "Complete" is the arm R, whose
results also keep their spaces: the library while stopped sends them compacted, which costs no more. The projections are
those of the studies, with fixed fields; automatic mode would also bring back fields the agent wrote.
"""
from __future__ import annotations

import glob
import json
import random
from concurrent.futures import ProcessPoolExecutor
from statistics import mean

from tracetrim import brake
from tracetrim.measure import tokenizer

from experiments.paths import ROOT

SEED, SEQUENCES, LENGTH, LEARNING = 261223, 1000, 100, 5
OUT = ROOT / "results/v19/brake.json"
# name, runs trimmed, runs complete, case, arm, prices of cached input and of output over new input
CAMPAIGNS = [
    ("gpt-5.6-terra, ordinary billing (v3)", "out/v3", "out/v3", "C4", "P", .1, 6),
    ("gpt-5.6-terra, SEO (v3)", "out/v3", "out/v3", "C5", "P", .1, 6),
    ("gpt-5.6-terra, hard billing (v3b)", "out/v3b", "out/v3b", "C4", "P", .1, 6),
    ("gemini-3.8-flash, hard billing (v3d)", "out/v3d", "out/v3d", "C4", "P2", .1, 5),
    ("gemini-3.8-flash, ordinary billing (v5b)", "out/v5b", "out/v5b", "C4", "T", .1, 5),
    ("gemini-4-hydrogen, ordinary billing (v7a)", "out/v7a/hydrogen", "out/v7a/hydrogen", "C4", "T", .05, 5),
    ("gemini-helium, ordinary billing (v7a)", "out/v7a/helium", "out/v7a/helium", "C4", "T", .05, 5),
]


def read(path: str, cached: float, output: float, count) -> tuple[str, float, dict]:
    """(task, cost, the run as savings.json holds it) of one recorded run."""
    meta = json.loads(open(path).read())
    entry = {"tools": {}, "expand": {"calls": 0, "tokens": 0, "by_tool": {}},
             "usage": [[t["input"], t["cached"], t["output"]] for t in meta["usage_per_turn"]]}
    tool_of, received, groups, seen = {}, 0, {}, 0
    for line in open(path.replace(".meta.json", ".jsonl")):
        e = json.loads(line)
        if e["kind"] != "call":
            continue
        got = e.get("sent") or e["output"]
        size = count(got)
        if e["tool"] == "expand":
            args = json.loads(e["arguments"]) if isinstance(e["arguments"], str) else e["arguments"]
            tool = tool_of.get(args.get("call_id"))
            if tool:
                g = groups.setdefault(seen, {"context": received, "tools": {}})
                c = g["tools"].setdefault(tool, [0, 0])
                c[0] += 1
                c[1] += size
        else:
            seen += 1
            whole = size
            if "[trimmed] call_id=" in got:
                tool_of[got.split("[trimmed] call_id=")[1].split()[0]] = e["tool"]
                whole = count(json.dumps(json.loads(e["output"]), separators=(",", ":"), ensure_ascii=False))
            t = entry["tools"].setdefault(e["tool"], {"calls": 0, "raw": 0, "whole": 0, "sent": 0})
            t["calls"] += 1
            t["whole"] += whole
            t["sent"] += size
        received += size
    for g in groups.values():
        for tool, (n, tokens) in g["tools"].items():
            b = entry["expand"]["by_tool"].setdefault(tool, {"calls": 0, "tokens": 0, "context": 0})
            b["calls"] += n
            b["tokens"] += tokens
            b["context"] += g["context"] / len(g["tools"])
    u = meta["usage"]
    return meta["task"], u["input"] - u["cached"] + u["cached"] * cached + u["output"] * output, entry


def sequence(rng, whole, cut, cached: float, billed: bool) -> tuple[float, int, int]:
    """(cost, trimmed runs, stops) of one sequence. With several tools each is stopped by itself: a run is drawn from
    the trimmed ones while any tool is trimmed, and its other tools count as whole for the rule."""
    tools = sorted({t for _, _, e in cut for t in e["tools"] if brake.is_trimmed(e, t)})
    state, runs, cost, n = {}, {}, 0.0, 0
    for i in range(1, LENGTH + 1):
        off = set(brake.paused(state))
        live = i > LEARNING and set(tools) - off
        _, c, e = rng.choice(cut if live else whole)
        if live:
            # The recorded run trimmed every tool: with some stopped, its cost is the share of the tools still trimmed.
            f = len(live) / len(tools)
            c = f * c + (1 - f) * mean(x[1] for x in whole)
            e = {"tools": {t: (dict(v, sent=v["whole"]) if t in off else v) for t, v in e["tools"].items()},
                 "expand": {"by_tool": {t: v for t, v in e["expand"]["by_tool"].items() if t not in off}}, "usage": e["usage"]}
            n += f
        runs[i] = e if billed else {k: v for k, v in e.items() if k != "usage"}
        cost += c
        if i >= LEARNING:
            state, _ = brake.step(state, tools, runs, i, cached=cached)
    return cost, n, sum(s["stops"] for s in state.values())


def campaign(c) -> dict:
    name, cut_root, whole_root, case, arm, cached, output = c
    count = tokenizer()
    runs = {a: [read(f, cached, output, count) for f in sorted(glob.glob(str(ROOT / root / f"traces/{case}*/*/{a}.meta.json")))]
            for a, root in ((arm, cut_root), ("R", whole_root))}
    whole, cut = runs["R"], runs[arm]
    base = mean(x[1] for x in whole)
    out = {"campaign": name, "runs": {"complete": len(whole), "trimmed": len(cut)},
           "always_trimming": round((LEARNING * base + (LENGTH - LEARNING) * mean(x[1] for x in cut)) / LENGTH / base, 3)}
    for billed in (False, True):
        rng = random.Random(SEED)
        got = [sequence(rng, whole, cut, cached, billed) for _ in range(SEQUENCES)]
        ratio = sorted(g[0] / LENGTH / base for g in got)
        out["with_billed_tokens" if billed else "without_billed_tokens"] = {
            "cost": round(mean(ratio), 3), "p5_p95": [round(ratio[SEQUENCES // 20], 3), round(ratio[-SEQUENCES // 20], 3)],
            "share_of_runs_trimmed": round(mean(g[1] for g in got) / LENGTH, 3), "stops": round(mean(g[2] for g in got), 1)}
    return out


def main():
    with ProcessPoolExecutor(7) as pool:
        rows = list(pool.map(campaign, CAMPAIGNS))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"sequences": SEQUENCES, "runs_per_sequence": LENGTH, "seed": SEED, "campaigns": rows}, indent=1) + "\n")
    print(f"{'campaign':44} {'always':>7} | {'brake':>6} {'trimmed':>8} | {'+billed':>7} {'trimmed':>8}")
    for r in rows:
        a, b = r["without_billed_tokens"], r["with_billed_tokens"]
        print(f"{r['campaign']:44} {r['always_trimming']:>7.3f} | {a['cost']:>6.3f} {a['share_of_runs_trimmed']:>8.0%} | "
              f"{b['cost']:>7.3f} {b['share_of_runs_trimmed']:>8.0%}   {b['p5_p95']}")


if __name__ == "__main__":
    main()
