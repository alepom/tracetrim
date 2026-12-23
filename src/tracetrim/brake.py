"""When trimming costs more than it saves, stop; and try again later (1.9, automatic mode).

A field removed saves its tokens. If the agent asks it back with `expand`, it costs a request, a reply and often one more
turn, in which the model reads the whole conversation again. With some models that is more than the cut saves (protocol
v7a). Two signals, both over the last runs in which the tool was trimmed:

- `balance`, always available: the tokens removed from the results of a tool, against an estimate of what the `expand`
  requests on them cost. An estimate, on the low side: the proxy does not see the prompt or what the model writes.
- `billed`, when the billed tokens of each response are known (`AutoTrim.usage`, LangGraph): the input of the runs that
  called the tool while it was trimmed, against that of the runs that called it while nothing was. It also sees what the
  first cannot, such as a trimmed result that a provider bills more because it is no longer valid JSON. Tasks differ in
  size, so the difference must be larger than its standard error. Output is left out: it varies from run to run far
  more than trimming changes it.

A tool stopped is not stopped for good. After `FIRST_PAUSE` runs it is trimmed again for a trial: if trimming pays
now (another model, other tasks, a better projection) it goes on, otherwise the next pause is twice as long, up to
`MAX_PAUSE`. The runs of a pause, whole, are also the fresh term of comparison for `billed`.

`billed` is about whole runs, not one tool. So it stops one tool at a time, the one on trial or the one that saves least,
and the others are judged by it on the runs that follow only.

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


def verdict(runs: dict[int, dict], tool: str, since: int, unit: str = "tokens", cached: float = CACHED,
            expand_runs: int = 2, billed_since: int = 0) -> dict | None:
    """Does trimming this tool pay, over its trimmed runs after run `since`? None: too few to say. Otherwise `reason`
    is None (no evidence that it does not) or why it does not, with the numbers; `clear`: the evidence says it pays.
    `balance` needs requests in `expand_runs` distinct runs, as the switch-off does: one run could be a whim, and a
    promotion that puts the field back must come first. A run trimmed with a cut corrected meanwhile does not count."""
    window = max(WINDOW, 2 * expand_runs)
    current = [n for n in sorted(runs) if n > since and was_cut(runs[n], tool) and runs[n].get("cut", {}).get(tool) != EARLIER]
    mine = [n for n in current if removed(runs[n], tool)][-window:]
    if len(mine) < TRIAL_RUNS:
        return None
    saved, cost = balance([runs[n] for n in mine], tool, unit)
    asked = sum(tool in runs[n].get("expand", {}).get("by_tool", {}) for n in mine)
    out = {"runs": len(mine), "saved": round(saved), "cost": round(cost), "full": len(mine) >= window,
           "reason": BALANCE if cost > saved and asked >= expand_runs else None, "clear": cost <= saved}
    after = [v for n in current if n > billed_since and (v := billed_input(runs[n], cached)) is not None][-window:]
    whole = [v for r in (runs[n] for n in sorted(runs)) if tool in r["tools"] and not any(was_cut(r, t) for t in r["tools"])
             and (v := billed_input(r, cached)) is not None][-BASELINE:]
    if len(whole) >= TRIAL_RUNS and mean(whole) and any(r.get("usage") for r in (runs[n] for n in mine)):
        if len(after) < TRIAL_RUNS:
            out["clear"] = False
        else:
            more = mean(after) - mean(whole)
            out["input_ratio"] = round(mean(after) / mean(whole), 3)
            if more > MARGIN * sqrt(variance(after) / len(after) + variance(whole) / len(whole)):
                out["reason"] = out["reason"] or BILLED
            elif more > 0 and len(after) < window:
                out["clear"] = False
    return out


def measured(runs: dict[int, dict], tool: str, since: int) -> bool:
    """Whether savings.json has counts of this tool after run `since` (`--no-breakdown` writes none)."""
    return any(n > since and tool in r["tools"] for n, r in runs.items())


def step(state: dict, tools, runs: dict[int, dict], now: int, *, stopped: dict[str, str] | None = None, waiting=(),
         unit: str = "tokens", cached: float = CACHED, expand_runs: int = 2) -> tuple[dict, list[str]]:
    """The state after run `now`, and the tools that start a trial. `state`: {tool: {"status": "paused" | "trial" |
    "on", "since", "retry_at", "pause", "stops", ...}}; `tools`: those the projection would trim; `stopped`: those that
    a rule blind to the cost stops now, with its reason: followed only where the cost is not measured, or agrees;
    `waiting`: those on which that rule has too few results to say. Pure: `state` is not changed."""
    out = {t: dict(s) for t, s in state.items()}
    trials, verdicts, stops = [], {}, {}
    for tool in sorted(tools):
        s = out.setdefault(tool, {"status": "on", "since": 0, "billed_since": 0, "pause": 0, "stops": 0})
        if s["status"] != "paused":
            v = verdicts[tool] = verdict(runs, tool, s["since"], unit, cached, expand_runs, s["billed_since"])
            blind = (stopped or {}).get(tool)
            if blind and (v["cost"] > v["saved"] if v else not measured(runs, tool, s["since"])):
                stops[tool] = blind
            elif v and v["reason"]:
                stops[tool] = v["reason"]
    if any(r != BILLED for r in stops.values()):
        stops = {t: r for t, r in stops.items() if r != BILLED}       # the billed input of those runs holds their cost too
    elif len(stops) > 1:
        one = min(stops, key=lambda t: (out[t]["status"] != "trial", verdicts[t]["saved"] - verdicts[t]["cost"], t))
        stops = {one: BILLED}
    for tool, v in verdicts.items():
        s = out[tool]
        if tool in stops:
            s["pause"] = min(MAX_PAUSE, 2 * s["pause"]) or FIRST_PAUSE
            s.update(status="paused", reason=stops[tool], stops=s["stops"] + 1, at=now, retry_at=now + s["pause"], last=v)
            continue
        if stops:
            s["billed_since"] = now
        if v is None:
            # Nothing measured (`--no-breakdown`): only the other rule can say, and it has said that the tool may go on.
            if s["status"] == "trial" and tool not in waiting and not measured(runs, tool, s["since"]):
                s["status"] = "on"
        elif v["clear"]:
            s.update(status="on", last=v)
            if v["full"]:
                s["pause"] = 0                   # it has paid for long enough: the next stop starts from a short pause
    for tool, s in out.items():
        if tool in tools and tool not in verdicts and now >= s["retry_at"]:
            s.update(status="trial", since=now, billed_since=now)
            trials.append(tool)
    return out, sorted(trials)


def paused(state: dict) -> list[str]:
    return sorted(t for t, s in state.items() if s["status"] == "paused")
