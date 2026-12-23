"""When trimming costs more than it saves, stop; and try again later (1.9, automatic mode).

A field removed saves its tokens. If the agent asks it back with `expand`, it costs a request, a reply and often one more
turn, in which the model reads the whole conversation again. With some models that is more than the cut saves (protocol
v7a). Two signals, both over the last runs in which the tool was trimmed:

- `balance`, always available: the tokens removed from the results of a tool, against an estimate of what the `expand`
  requests on them cost. An estimate, on the low side: the proxy does not see the prompt or what the model writes.
- `billed`, when the billed tokens of each response are known (`AutoTrim.usage`, LangGraph): for each tool,
  the input of the runs that called it with something trimmed, against that of the runs that called it with nothing trimmed. It also sees what the
  first cannot, such as a trimmed result that a provider bills more because it is no longer valid JSON. Tasks differ in
  size, so the difference must be larger than its standard error. Output is left out: it varies from run to run far
  more than trimming changes it.

A tool stopped is not stopped for good. After `FIRST_PAUSE` runs it is trimmed again for a trial: if trimming pays
now (another model, other tasks, a better projection) it goes on, otherwise the next pause is twice as long, up to
`MAX_PAUSE`. The runs of a pause, whole, are also the fresh term of comparison for `billed`.

`billed` is about whole runs: it says that trimming costs, not which tool does. So it stops every tool trimmed in those
runs, together, unless `balance` names one; or, when some were paying and others joined for a trial, those on trial only.

While stopped, results are still re-serialised without spaces, which loses nothing: only fields are no longer removed.
The same rule (`step`) runs in the library and in the simulation on the recorded runs (experiments/v19/brake.py).
"""
from __future__ import annotations

from math import sqrt
from statistics import mean, variance

TRIAL_RUNS = 3           # trimmed runs needed for a verdict
WINDOW = 10              # the verdict looks at the last ones only, so that it follows a change
FIRST_PAUSE = 10         # runs without trimming before the first new trial; doubled at each stop that follows
MAX_PAUSE = 80
BASELINE = 10            # the last whole runs, for `billed`
MARGIN = 1.0             # standard errors by which the billed input must be larger

# What an `expand` costs, in input tokens. Reading the conversation again: it is mostly cached, and a cached token
# costs a tenth or a twentieth of a new one; measured, 40% to 65% of the input of trimmed runs was cached.
REREAD = 0.4
# Writing the request: about 50 output tokens (reasoning included, measured 90 to 105 with two models), at five
# times the input price.
WRITE = 250
CACHED = 0.1             # price of a cached input token over a new one, when no prices are given

BALANCE, BILLED, EXPAND = "balance", "billed", "expand"      # why a tool is stopped; `expand`: asked back too often
CURRENT, EARLIER = "current", "earlier"    # savings.json, `cut`: the tool was trimmed, by a policy since corrected or not


def expand_cost(entry: dict, unit: str = "tokens") -> float:
    """The estimated cost of the requests on one tool in one run. `entry`: calls, tokens (the replies), context (what
    the model had received before each group of requests, a group counted once and shared among its tools)."""
    return entry["tokens"] + WRITE * (4 if unit == "characters" else 1) * entry["calls"] + REREAD * entry["context"]


def balance(runs: list[dict], tool: str, unit: str = "tokens") -> tuple[float, float]:
    """(saved, cost) of trimming a tool over these runs of savings.json."""
    saved = cost = 0.0
    for r in runs:
        t = r["tools"].get(tool)
        saved += t["whole"] - t["sent"] if t else 0
        e = r.get("expand", {}).get("by_tool", {}).get(tool)
        cost += expand_cost(e, unit) if e else 0
    return saved, cost


def billed_input(run: dict, cached: float = CACHED) -> float | None:
    """The input a run was billed, cached tokens at their price; None when it is not known."""
    usage = run.get("usage") or []
    return sum(i - c + c * cached for i, c, _ in usage) if usage else None


def usable(runs: dict[int, dict]) -> dict[int, dict]:
    """The runs of savings.json that have the shape the rule reads: any other is left out, never a reason to fail."""
    number = lambda *xs: all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in xs)      # noqa: E731

    def fine(r) -> bool:
        try:
            return (all(number(t["calls"], t["whole"], t["sent"]) for t in r["tools"].values())
                    and all(number(e["calls"], e["tokens"], e["context"])
                            for e in r.get("expand", {}).get("by_tool", {}).values())
                    and all(len(u) == 3 and number(*u) for u in r.get("usage", ()))
                    and isinstance(r.get("cut", {}), dict))
        except (KeyError, TypeError, AttributeError):
            return False
    return {n: r for n, r in runs.items() if fine(r)}


def known(state) -> dict[str, dict]:
    """The brake's part of state.json, without the entries that do not have its shape."""
    whole = lambda x: isinstance(x, int) and not isinstance(x, bool)      # noqa: E731
    return {t: dict(s) for t, s in (state.items() if isinstance(state, dict) else ())
            if isinstance(s, dict) and s.get("status") in ("on", "trial", "paused")
            and all(whole(s.get(k)) for k in ("since", "billed_since", "pause", "stops"))
            and (s["status"] != "paused" or whole(s.get("retry_at")) and isinstance(s.get("reason"), str))}


def removed(run: dict, tool: str) -> bool:
    """Whether fields were removed in this run from the results of a tool."""
    t = run["tools"].get(tool)
    return t is not None and t["whole"] > t["sent"]


def was_cut(run: dict, tool: str) -> bool:
    """Whether the tool was called while being trimmed, whatever its results: some are cheaper whole. A run saved
    before 1.9 does not say: there, whether fields were removed."""
    return tool in run["cut"] if "cut" in run else removed(run, tool)


def verdict(runs: dict[int, dict], tool: str, since: int, unit: str = "tokens", expand_runs: int = 2) -> dict | None:
    """What a tool saved and what its requests cost, over its trimmed runs after run `since`. None: too few to say.
    `reason`: `balance`, when the cost is more, with requests in `expand_runs` distinct runs, as the switch-off asks:
    one run could be a whim, and a promotion that puts the field back must come first. A run trimmed with a cut
    corrected meanwhile does not count."""
    window = max(WINDOW, 2 * expand_runs)
    mine = [runs[n] for n in sorted(runs) if n > since and removed(runs[n], tool)
            and runs[n].get("cut", {}).get(tool) != EARLIER][-window:]
    if len(mine) < TRIAL_RUNS:
        return None
    saved, cost = balance(mine, tool, unit)
    asked = sum(tool in r.get("expand", {}).get("by_tool", {}) for r in mine)
    return {"runs": len(mine), "saved": round(saved), "cost": round(cost), "full": len(mine) >= window,
            "reason": BALANCE if cost > saved and asked >= expand_runs else None}


def billed(runs: dict[int, dict], tool: str, since: int, cached: float = CACHED) -> dict | None:
    """The billed input of the runs after `since` that called `tool` with something trimmed, over that of the last runs
    that called it with nothing trimmed: another tool's tasks may be of another size. None: not known. `costs`: more, by more than MARGIN standard errors; `pays`: not
    more; neither: too close, or too few runs yet (`runs`).
    `cut`: the tools trimmed in those runs."""
    # A run saved before 1.9 does not say whether a tool was trimmed: once one was, its whole results prove nothing.
    first = min((n for n, r in runs.items() if any(removed(r, t) for t in r["tools"])), default=float("inf"))
    after, whole, cut = [], [], []
    for n in sorted(runs):
        r, value = runs[n], billed_input(runs[n], cached)
        if value is None or tool not in r["tools"]:
            continue
        if any(was_cut(r, t) for t in r["tools"]):
            if n > since and EARLIER not in r.get("cut", {}).values():
                after.append(value)
                cut.append({t for t in r["tools"] if was_cut(r, t)})
        elif "cut" in r or n < first:
            whole.append(value)
    after, whole = after[-WINDOW:], whole[-BASELINE:]
    if len(whole) < TRIAL_RUNS or not mean(whole):
        return None
    if len(after) < TRIAL_RUNS:
        return {"runs": len(after), "costs": False, "pays": False, "cut": set()}
    more = mean(after) - mean(whole)
    return {"runs": len(after), "input_ratio": round(mean(after) / mean(whole), 3), "pays": more <= 0, "cut": set().union(*cut[-WINDOW:]),
            "costs": more > MARGIN * sqrt(variance(after) / len(after) + variance(whole) / len(whole))}


def step(state: dict, tools, runs: dict[int, dict], now: int, *, stopped=(), waiting=(), unit: str = "tokens",
         cached: float = CACHED, expand_runs: int = 2) -> tuple[dict, list[str]]:
    """The state after run `now`, and the tools that start a trial. `state`: {tool: {"status": "paused" | "trial" |
    "on", "since", "retry_at", "pause", "stops", ...}}; `tools`: those the projection would trim. `stopped`: those that
    the switch-off rule, blind to the cost, stops now; `waiting`: those on which it has too few results to say. It
    decides alone where nothing is measured (`runs` empty: `--no-breakdown`), and otherwise only where the cost
    agrees. Pure: `state` is not changed."""
    out = {t: dict(s) for t, s in state.items()}
    trials, active, stops = [], {}, {}
    for tool in sorted(tools):
        s = out.setdefault(tool, {"status": "on", "since": 0, "billed_since": 0, "pause": 0, "stops": 0})
        if s["status"] != "paused":
            v = active[tool] = verdict(runs, tool, s["since"], unit, expand_runs)
            if v and (v["reason"] or tool in stopped and v["cost"] > v["saved"]):
                stops[tool] = BALANCE
            elif not runs and tool in stopped:
                stops[tool] = EXPAND
    judged = {t: billed(runs, t, out[t]["billed_since"], cached) for t in active}
    because = {}                                 # tool stopped by the billed input -> the judgement that did it
    if not stops:
        for b in judged.values():
            if b and b["costs"]:
                blamed = [t for t in active if t in b["cut"]]
                for t in [t for t in blamed if out[t]["status"] == "trial"] or blamed:
                    because.setdefault(t, b)
        because.update({t: judged[t] for t in because if judged[t] and judged[t]["costs"]})      # its own, when there is one
        stops = dict.fromkeys(because, BILLED)
    for tool, v in active.items():
        s, b = out[tool], judged[tool]
        if tool in stops:
            s["pause"] = min(MAX_PAUSE, 2 * s["pause"]) or FIRST_PAUSE
            s.update(status="paused", reason=stops[tool], stops=s["stops"] + 1, at=now, retry_at=now + s["pause"],
                     last={**(v or {}), **({"billed_runs": because[tool]["runs"], "input_ratio": because[tool]["input_ratio"]}
                                         if tool in because else {})})
            continue
        if stops:
            s["billed_since"] = now              # those runs held the cost of the tools stopped now
        if not runs:
            if s["status"] == "trial" and tool not in waiting:
                s.update(status="on", pause=0)
        elif v and v["cost"] <= v["saved"] and not stops and (b is None or b["pays"] or b["runs"] >= WINDOW and not b["costs"]):
            s.update(status="on", last=v)
            if v["full"] and (b is None or b["pays"]):
                s["pause"] = 0                   # it has paid for long enough: the next stop starts from a short pause
    for tool, s in out.items():
        if tool in tools and tool not in active and now >= s["retry_at"]:
            s.update(status="trial", since=now, billed_since=now)
            trials.append(tool)
    return out, sorted(trials)


def paused(state: dict) -> list[str]:
    return sorted(t for t, s in state.items() if s["status"] == "paused")
