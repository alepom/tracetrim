"""The brake of 1.9 on the recorded runs of every campaign with complete and trimmed arms (no model, no spend).

  python -m experiments.v19.brake       # results/v19/brake.json (costs as ratios only)

A sequence of 100 runs is drawn from the recorded ones: complete runs while learning (5) and while stopped, trimmed runs
otherwise, with the library's own rules deciding after each: `tracetrim.brake.step`, and the switch-off after too many
`expand` (`auto.over_expanded`), which since 1.9 stops for a while like the others. 1,000 sequences per campaign, with
and without the billed tokens (the MCP proxy does not have them). Reported: the cost over complete outputs of trimming
always and of trimming with the brake, and how often it trims.

Then made-up agents whose saving is known, for what the campaigns cannot show, their tasks being of one kind: runs that
do not call the tool, tasks of very different sizes, and several tools of which one costs. Nothing is asked back, so only
the billed tokens can tell. Reported: how often the tool, or the good and the bad ones, are trimmed.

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
from tracetrim.auto import EXPAND_MIN_CALLS, over_expanded
from tracetrim.measure import tokenizer

from experiments.paths import ROOT

SEED, SEQUENCES, LENGTH, LEARNING = 261223, 1000, 100, 5
OUT = ROOT / "results/v19/brake.json"
# name, runs trimmed, runs complete, case, arm, prices of cached input and of output over new input
CAMPAIGNS = [
    ("gpt-5.6-terra, ordinary billing (v3)", "out/v3", "out/v3", "C4", "P", .1, 6),
    ("gpt-5.6-terra, CI triage (v3)", "out/v3", "out/v3", "C5", "P", .1, 6),
    ("gpt-5.6-terra, hard billing (v3b)", "out/v3b", "out/v3b", "C4", "P", .1, 6),
    ("gemini-3.8-flash, hard billing (v3d)", "out/v3d", "out/v3d", "C4", "P2", .1, 5),
    ("gemini-3.8-flash, ordinary billing (v5b)", "out/v5b", "out/v5b", "C4", "T", .1, 5),
    ("gemini-4-hydrogen, ordinary billing (v7a)", "out/v7a/hydrogen", "out/v7a/hydrogen", "C4", "T", .05, 5),
    ("gemini-helium, ordinary billing (v7a)", "out/v7a/helium", "out/v7a/helium", "C4", "T", .05, 5),
]


def read(path: str, cached: float, output: float, count) -> tuple[str, float, dict]:
    """(task, cost, the run as savings.json holds it) of one recorded run."""
    meta = json.loads(open(path).read())
    entry = {"tools": {}, "expand": {"calls": 0, "tokens": 0, "by_tool": {}}, "cut": {}, "results": {},
             "usage": [[t["input"], t["cached"], t["output"]] for t in meta["usage_per_turn"]]}
    tool_of, received, groups, seen, expanded = {}, 0, {}, 0, set()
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
                if args["call_id"] not in expanded and not got.startswith("Error"):
                    expanded.add(args["call_id"])
                    entry["results"][tool][1] += 1
                g = groups.setdefault(seen, {"context": received, "tools": {}})
                c = g["tools"].setdefault(tool, [0, 0])
                c[0] += 1
                c[1] += size
        else:
            seen += 1
            whole = size
            if "[trimmed] call_id=" in got:
                tool_of[got.split("[trimmed] call_id=")[1].split()[0]] = e["tool"]
                entry["cut"][e["tool"]] = brake.CURRENT
                entry["results"].setdefault(e["tool"], [0, 0])[0] += 1       # trimmed results, and those asked back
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
    tools = sorted({t for _, _, e in cut for t in e["cut"]})
    state, runs, cost, n = {}, {}, 0.0, 0
    counts = {}                                  # per tool: trimmed results, asked back, runs that asked (state.json)
    for i in range(1, LENGTH + 1):
        off = set(brake.paused(state))
        live = i > LEARNING and set(tools) - off
        _, c, e = rng.choice(cut if live else whole)
        if live:
            # The recorded run trimmed every tool: with some stopped, its cost is the share of the tools still trimmed.
            f = len(live) / len(tools)
            c = f * c + (1 - f) * mean(x[1] for x in whole)
            e = {"tools": {t: (dict(v, sent=v["whole"]) if t in off else v) for t, v in e["tools"].items()},
                 "expand": {"by_tool": {t: v for t, v in e["expand"]["by_tool"].items() if t not in off}}, "usage": e["usage"],
                 "cut": {t: v for t, v in e["cut"].items() if t not in off}, "results": e["results"]}
            for t in e["cut"]:
                k = counts.setdefault(t, [0, 0, 0])
                results, asked = e["results"][t]
                counts[t] = [k[0] + results, k[1] + asked, k[2] + bool(asked)]
            n += f
        runs[i] = e if billed else {k: v for k, v in e.items() if k != "usage"}
        cost += c
        if i >= LEARNING:
            at = {t: counts.get(t, [0, 0, 0]) for t in tools}
            state, trials = brake.step(
                state, tools, runs, i, cached=cached,
                stopped={t for t, k in at.items() if t not in off and over_expanded(*k, 2)},
                waiting={t for t, k in at.items() if k[0] < EXPAND_MIN_CALLS or over_expanded(k[0], k[1], 2)})
            for t in trials:
                counts.pop(t, None)
    return cost, n, sum(s["stops"] for s in state.values())


def campaign(job) -> dict:
    (name, cut_root, whole_root, case, arm, cached, output), billed = job
    count = tokenizer()
    runs = {a: [read(f, cached, output, count) for f in sorted(glob.glob(str(ROOT / root / f"traces/{case}*/*/{a}.meta.json")))]
            for a, root in ((arm, cut_root), ("R", whole_root))}
    whole, cut = runs["R"], runs[arm]
    base = mean(x[1] for x in whole)
    rng = random.Random(SEED)
    got = [sequence(rng, whole, cut, cached, billed) for _ in range(SEQUENCES)]
    ratio = sorted(g[0] / LENGTH / base for g in got)
    return {"campaign": name, "runs": {"complete": len(whole), "trimmed": len(cut)},
            "always_trimming": round((LEARNING * base + (LENGTH - LEARNING) * mean(x[1] for x in cut)) / LENGTH / base, 3),
            "with_billed_tokens" if billed else "without_billed_tokens": {
                "cost": round(mean(ratio), 3), "p5_p95": [round(ratio[SEQUENCES // 20], 3), round(ratio[-SEQUENCES // 20], 3)],
                "share_of_runs_trimmed": round(mean(g[1] for g in got) / LENGTH, 3), "stops": round(mean(g[2] for g in got), 1)}}


MADE_UP = [(change, light, spread) for change in (-.2, -.05, .1, .3) for light, spread in ((0, 0), (0, .25), (0, .5), (0, .8), (.5, .25))]


def made_up(case) -> dict:
    """A tool whose trimming changes the input of its runs by `change`; `light`: share of runs that do not call it, a
    fifth of the size; `spread`: standard deviation of the logarithm of a task's size."""
    change, light, spread = case
    rng, share, stops = random.Random(SEED), [], []
    for _ in range(SEQUENCES // 5):
        state, runs, called, trimmed = {}, {}, 0, 0
        for i in range(1, LENGTH + 1):
            on = i > LEARNING and "t" not in brake.paused(state)
            size = 10000 * rng.lognormvariate(0, spread)
            if rng.random() < light:
                runs[i] = {"tools": {"other": {"calls": 1, "whole": 100, "sent": 100}}, "cut": {}, "usage": [[round(size / 5), 0, 50]]}
            else:
                called, trimmed = called + 1, trimmed + on
                runs[i] = {"tools": {"t": {"calls": 2, "whole": 5000, "sent": 3000 if on else 5000}},
                           "cut": {"t": brake.CURRENT} if on else {}, "usage": [[round(size * (1 + change * on)), 0, 50]]}
            if i >= LEARNING:
                state, _ = brake.step(state, ["t"], runs, i)
        share.append(trimmed / called)
        stops.append(state["t"]["stops"])
    return {"change": change, "runs_without_the_tool": light, "spread": spread,
            "share_of_runs_trimmed": round(mean(share), 3), "stops": round(mean(stops), 1)}


# Good tools and what each saves; what the bad one costs; from which run (0: always). Shares of the input of a run.
SEVERAL = [(1, -.1, .3, 0), (1, -.2, .1, 0), (5, -.03, .3, 0), (5, -.03, 0, 0), (5, -.03, .3, 60)]


def several(case) -> dict:
    """`good` tools that save and one that costs, all called in every run; sizes with a spread of 0.25. The last case is
    not a tool: from that run on every input is larger, trimmed or not."""
    good, saves, costs, start = case
    names, rng, shares, ratio = [f"g{i}" for i in range(good)] + ["bad"] * bool(costs and not start), random.Random(SEED), [], []
    for _ in range(SEQUENCES // 5):
        state, runs, on, paid, whole = {}, {}, dict.fromkeys(names, 0), 0, 0
        for i in range(1, LENGTH + 1):
            live = [t for t in names if i > LEARNING and t not in brake.paused(state)]
            size = 10000 * rng.lognormvariate(0, .25) * (1 + costs if start and i >= start else 1)
            value = size * (1 + sum(costs if t == "bad" else saves for t in live))
            paid, whole = paid + value, whole + size
            runs[i] = {"tools": {t: {"calls": 2, "whole": 900, "sent": 600 if t in live else 900} for t in names},
                       "cut": dict.fromkeys(live, brake.CURRENT), "usage": [[round(value), 0, 50]]}
            for t in live:
                on[t] += 1
            if i >= LEARNING:
                state, _ = brake.step(state, names, runs, i)
        shares.append((mean(on[t] for t in names if t != "bad") / LENGTH, on.get("bad", 0) / LENGTH))
        ratio.append(paid / whole)
    return {"good_tools": good, "each_saves": -saves, "bad_tool_costs": 0 if start else costs,
            "every_input_grows": costs if start else 0, "from_run": start,
            "always_trimming": round(1 + good * saves + (0 if start else costs), 3), "input": round(mean(ratio), 3),
            "good_trimmed": round(mean(s[0] for s in shares), 3), "bad_trimmed": round(mean(s[1] for s in shares), 3)}


def apart(spread: float) -> dict:
    """Two tools of different tasks, one tool per run at random: `light` runs are a tenth of `heavy` ones. Trimming saves
    20% on both, but until run 30 it costs `light` 30% more. Reported: how often each is trimmed, `light` from run 50."""
    rng, got = random.Random(SEED), {"light": [], "heavy": []}
    for _ in range(SEQUENCES // 5):
        state, runs, on = {}, {}, {"light": [], "heavy": []}
        for i in range(1, 2 * LENGTH + 1):
            tool = rng.choice(("light", "heavy"))
            live = i > 2 * LEARNING and tool not in brake.paused(state)
            change = (.3 if tool == "light" and i <= 30 else -.2) * live
            size = (2000 if tool == "light" else 20000) * rng.lognormvariate(0, spread) * (1 + change)
            runs[i] = {"tools": {tool: {"calls": 2, "whole": 900, "sent": 600 if live else 900}},
                       "cut": {tool: brake.CURRENT} if live else {}, "usage": [[round(size), 0, 50]]}
            if i > 50 or tool == "heavy":
                on[tool].append(live)
            if i >= 2 * LEARNING:
                state, _ = brake.step(state, ["light", "heavy"], runs, i)
        for t, v in on.items():
            got[t].append(mean(v))
    return {"spread": spread, "light_trimmed_from_run_50": round(mean(got["light"]), 3), "heavy_trimmed": round(mean(got["heavy"]), 3)}


def main():
    with ProcessPoolExecutor(16) as pool:
        made, more, two = pool.map(made_up, MADE_UP), pool.map(several, SEVERAL), pool.map(apart, (0, .25, .5))
        jobs = list(pool.map(campaign, [(c, b) for c in CAMPAIGNS for b in (False, True)]))
        rows = [{**a, **b} for a, b in zip(jobs[::2], jobs[1::2])]
        made, more, two = list(made), list(more), list(two)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"sequences": SEQUENCES, "runs_per_sequence": LENGTH, "seed": SEED, "campaigns": rows,
                               "made_up_sequences": SEQUENCES // 5, "made_up": made, "several_tools": more, "tools_of_different_tasks": two}, indent=1) + "\n")
    print(f"{'campaign':44} {'always':>7} | {'brake':>6} {'trimmed':>8} | {'+billed':>7} {'trimmed':>8}")
    for r in rows:
        a, b = r["without_billed_tokens"], r["with_billed_tokens"]
        print(f"{r['campaign']:44} {r['always_trimming']:>7.3f} | {a['cost']:>6.3f} {a['share_of_runs_trimmed']:>8.0%} | "
              f"{b['cost']:>7.3f} {b['share_of_runs_trimmed']:>8.0%}   {b['p5_p95']}")
    print(f"\n{'made up: input changes by':28} {'without tool':>12} {'spread':>7} {'trimmed':>8} {'stops':>6}")
    for m in made:
        print(f"{m['change']:>+28.0%} {m['runs_without_the_tool']:>12.0%} {m['spread']:>7} {m['share_of_runs_trimmed']:>8.0%} {m['stops']:>6}")
    print()
    for m in more + two:
        print(m)


if __name__ == "__main__":
    main()
