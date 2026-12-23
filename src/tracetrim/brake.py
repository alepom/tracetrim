"""When trimming costs more than it saves, stop; and try again later (1.9, automatic mode).

A field removed saves its tokens. If the agent asks it back with `expand`, it costs a request, a reply and often one more
turn, in which the model reads the whole conversation again. With some models that is more than the cut saves (protocol
v7a). Two signals, both over the last runs in which the tool was trimmed:

- `balance`, always available: the tokens removed from the results of a tool, against an estimate of what the `expand`
  requests on them cost. An estimate, on the low side: the proxy does not see the prompt or what the model writes.
- `billed`, when the billed tokens of each response are known (`AutoTrim.usage`, LangGraph): the input of the trimmed
  runs against the input of the runs whose results went whole. It also sees what the first cannot, such as a trimmed
  result that a provider bills more because it is no longer valid JSON. Output is left out: it varies from run to run
  far more than trimming changes it.

A tool stopped is not stopped for good. After `FIRST_PAUSE` runs it is trimmed again for a trial: if trimming pays
now (another model, other tasks, a better projection) it goes on, otherwise the next pause is twice as long, up to
`MAX_PAUSE`. The runs of a pause, whole, are also the fresh term of comparison for `billed`.

While stopped, results are still re-serialised without spaces, which loses nothing: only fields are no longer removed.
The same rule (`step`) runs in the library and in the simulation on the recorded runs (experiments/v19/brake.py).
"""
from __future__ import annotations

from statistics import mean

TRIAL_RUNS = 3           # trimmed runs needed for a verdict
WINDOW = 10              # the verdict looks at the last ones only, so that it follows a change
FIRST_PAUSE = 10         # runs without trimming before the first new trial; doubled at each trial that fails
MAX_PAUSE = 80
BASELINE = 10            # the last whole runs, for `billed`

# What an `expand` costs, in input tokens. Reading the conversation again: it is mostly cached, and a cached token
# costs a tenth or a twentieth of a new one; measured, 40% to 65% of the input of trimmed runs was cached.
REREAD = 0.4
# Writing the request: about 50 output tokens (reasoning included, measured 90 to 105 with two models), at five
# times the input price.
WRITE = 250
CACHED = 0.1             # price of a cached input token over a new one, when no prices are given

BALANCE, BILLED, EXPAND = "balance", "billed", "expand"      # why a tool is stopped; `expand`: asked back too often


def expand_cost(entry: dict, unit: str = "tokens") -> float:
    """The estimated cost of the requests on one tool in one run. `entry`: calls, tokens (the replies), context (what
    the model had received before each group of requests, a group counted once and shared among its tools)."""
    return entry["tokens"] + WRITE * (4 if unit == "characters" else 1) * entry["calls"] + REREAD * entry["context"]


def balance(runs: list[dict], tool: str, unit: str = "tokens") -> tuple[float, float]:
    """(saved, cost) of trimming a tool over these runs of savings.json."""
    saved = cost = 0.0
    for r in runs:
        t = r.get("tools", {}).get(tool)
        saved += t["whole"] - t["sent"] if t else 0
        e = r.get("expand", {}).get("by_tool", {}).get(tool)
        cost += expand_cost(e, unit) if e else 0
    return saved, cost


def billed_input(run: dict, cached: float = CACHED) -> float | None:
    """The input a run was billed, cached tokens at their price; None when it is not known."""
    usage = run.get("usage") or []
    return sum(i - c + c * cached for i, c, _ in usage) if usage else None


def is_trimmed(run: dict, tool: str | None = None) -> bool:
    """Whether fields were removed in this run from the results of a tool (of any, without one)."""
    return any(t["whole"] > t["sent"] for name, t in run.get("tools", {}).items() if tool in (None, name))


def verdict(runs: dict[int, dict], tool: str, since: int, unit: str = "tokens", cached: float = CACHED,
            expand_runs: int = 2) -> dict | None:
    """Does trimming this tool pay, over its trimmed runs after run `since`? None: too few to say. Otherwise `reason`
    is None (it pays) or why it does not, with the numbers. `balance` needs requests in `expand_runs` distinct runs, as
    the switch-off does: one run could be a whim, and a promotion that puts the field back must come first."""
    mine = [n for n in sorted(runs) if n > since and is_trimmed(runs[n], tool)][-WINDOW:]
    if len(mine) < TRIAL_RUNS:
        return None
    saved, cost = balance([runs[n] for n in mine], tool, unit)
    asked = sum(tool in runs[n].get("expand", {}).get("by_tool", {}) for n in mine)
    out = {"runs": len(mine), "saved": round(saved), "cost": round(cost),
           "reason": BALANCE if cost > saved and asked >= expand_runs else None}
    after = [v for n in mine if (v := billed_input(runs[n], cached)) is not None]
    whole = [v for n in sorted(runs) if not is_trimmed(runs[n]) and runs[n].get("tools")
             and (v := billed_input(runs[n], cached)) is not None][-BASELINE:]
    if len(after) >= TRIAL_RUNS and len(whole) >= TRIAL_RUNS:
        out["input_ratio"] = round(mean(after) / mean(whole), 3) if mean(whole) else None
        if out["reason"] is None and out["input_ratio"] is not None and out["input_ratio"] > 1:
            out["reason"] = BILLED
    return out


def step(state: dict, tools, runs: dict[int, dict], now: int, *, stopped: dict[str, str] | None = None,
         unit: str = "tokens", cached: float = CACHED, expand_runs: int = 2) -> tuple[dict, list[str]]:
    """The state after run `now`, and the tools that start a trial. `state`: {tool: {"status": "paused" | "trial" |
    "on", "since", "retry_at", "pause", "stops", ...}}; `tools`: those the projection would trim; `stopped`: those that
    another rule stops now, with its reason. Pure: `state` is not changed."""
    out = {t: dict(s) for t, s in state.items()}
    trials = []
    for tool in sorted(tools):
        s = out.setdefault(tool, {"status": "on", "since": 0, "pause": FIRST_PAUSE, "stops": 0})
        if s["status"] == "paused":
            if now >= s["retry_at"]:
                s.update(status="trial", since=now)
                trials.append(tool)
            continue
        v = verdict(runs, tool, s["since"], unit, cached, expand_runs)
        reason = (v or {}).get("reason") or (stopped or {}).get(tool)
        if reason:
            s["pause"] = min(MAX_PAUSE, 2 * s["pause"]) if s["status"] == "trial" else FIRST_PAUSE
            s.update(status="paused", reason=reason, stops=s["stops"] + 1, at=now, retry_at=now + s["pause"], last=v)
        elif v is not None:
            s["last"] = v
            if s["status"] == "trial":
                s.update(status="on", pause=FIRST_PAUSE)       # it pays again: the next stop starts from a short pause
    return out, trials


def paused(state: dict) -> list[str]:
    return sorted(t for t, s in state.items() if s["status"] == "paused")
