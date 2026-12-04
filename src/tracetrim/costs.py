"""Where the cost of a run goes, and what trimming tool outputs can save at most (1.7).

The model's API bills every turn's input and output. The loop sends the whole conversation again at every turn, so
what a turn adds is paid again at every later turn. From the billed tokens of each turn the input of a run splits
into three parts, counted every time they are sent:

- the fixed prompt (system, tool declarations, task): the first turn's input, at every turn;
- the model's own turns (its calls, thought signatures, any text), taken as equal to their output;
- the tool results: what each turn added beyond the model's own turn.

The split is the method of Study 5 of the paper (version 5, section 9.5), which checked its assumption against
billing for one model. Tool results are the only part trimming touches: their share of the cost bounds what any
trimming can save, if trimming leaves output, turns and the fixed prompt unchanged, at the given prices.

`usage_of` reads one turn's usage from the numbers or from the object a provider returns; `split` and `shares` do the
arithmetic. Nothing here calls a model or counts tokens itself: the tokens are the provider's own.
"""
from __future__ import annotations

from dataclasses import dataclass

PARTS = ("fixed_prompt", "tool_results", "model_turns", "output")


@dataclass(frozen=True)
class Usage:
    """One model response: input tokens (the whole prompt, cached part included), the cached part, output tokens
    (the answer, calls and reasoning)."""
    input: int
    cached: int
    output: int

    def as_list(self) -> list[int]:
        return [self.input, self.cached, self.output]


def _get(obj, *names, default=None):
    """The first of `names` found on `obj` (an attribute or a key), following dotted paths."""
    for name in names:
        cur = obj
        for part in name.split("."):
            if cur is None:
                break
            cur = cur.get(part) if isinstance(cur, dict) else getattr(cur, part, None)
        if cur is not None:
            return cur
    return default


def _int(x) -> int:
    try:
        v = int(x or 0)
    except (TypeError, ValueError):
        raise ValueError(f"usage: not a token count: {x!r}") from None
    if v < 0:
        raise ValueError(f"usage: a token count cannot be negative: {v}")
    return v


def usage_of(response_usage=None, *, input_tokens=None, output_tokens=None, cached_tokens=0) -> Usage:
    """One turn's usage, from numbers or from the usage a provider returns (the object or its dict):

    - OpenAI Responses: `input_tokens`, `output_tokens`, `input_tokens_details.cached_tokens`;
    - OpenAI Chat Completions: `prompt_tokens`, `completion_tokens`, `prompt_tokens_details.cached_tokens`;
    - Anthropic: `input_tokens` + `cache_read_input_tokens` + `cache_creation_input_tokens` (there the input does not
      include the cache), `output_tokens`;
    - Gemini: `prompt_token_count`, `cached_content_token_count`, `candidates_token_count` + `thoughts_token_count`;
    - LangChain `usage_metadata`: `input_tokens`, `output_tokens`, `input_token_details.cache_read`.

    A response object can be passed too: its `usage`, `usage_metadata` or `response_metadata.token_usage` is used."""
    if response_usage is None:
        if input_tokens is None or output_tokens is None:
            raise ValueError("usage: give the provider's usage, or input_tokens and output_tokens")
        u = Usage(_int(input_tokens), _int(cached_tokens), _int(output_tokens))
        if u.cached > u.input:
            raise ValueError("usage: cached tokens cannot exceed the input tokens")
        return u
    u = response_usage
    # A whole response: its usage object.
    for attr in ("usage_metadata", "usage"):
        inner = _get(u, attr)
        if inner is not None and not isinstance(inner, (int, float, str)):
            u = inner
            break
    if _get(u, "prompt_token_count") is not None:                         # Gemini
        # As langchain-google-genai reads it: the prompt of server-side tools is input too; a cached count above
        # the prompt (it happens with grounding) cannot be trusted and is dropped.
        prompt = _int(_get(u, "prompt_token_count"))
        out = _int(_get(u, "candidates_token_count")) + _int(_get(u, "thoughts_token_count"))
        cached = _int(_get(u, "cached_content_token_count"))
        return usage_of(input_tokens=prompt + _int(_get(u, "tool_use_prompt_token_count")), output_tokens=out,
                        cached_tokens=0 if cached > prompt else cached)
    if _get(u, "cache_read_input_tokens") is not None or _get(u, "cache_creation_input_tokens") is not None:
        read = _int(_get(u, "cache_read_input_tokens"))                    # Anthropic
        created = _int(_get(u, "cache_creation_input_tokens"))
        return usage_of(input_tokens=_int(_get(u, "input_tokens")) + read + created,
                        output_tokens=_get(u, "output_tokens"), cached_tokens=read)
    if _get(u, "prompt_tokens") is not None:                               # OpenAI Chat Completions
        return usage_of(input_tokens=_get(u, "prompt_tokens"), output_tokens=_get(u, "completion_tokens"),
                        cached_tokens=_get(u, "prompt_tokens_details.cached_tokens", default=0))
    if _get(u, "input_tokens") is not None:                                # OpenAI Responses, LangChain
        return usage_of(input_tokens=_get(u, "input_tokens"), output_tokens=_get(u, "output_tokens"),
                        cached_tokens=_get(u, "input_tokens_details.cached_tokens", "input_token_details.cache_read",
                                           default=0))
    raise ValueError("usage: not a usage tracetrim recognises; pass input_tokens and output_tokens")


def split(turns: list[list[int]]) -> dict[str, int] | None:
    """Tokens of each part over one run, from its turns `[input, cached, output]` in order (the last one included).
    The input parts add up exactly to the billed input. None for a run with fewer than two turns: with one turn
    nothing is sent again, and no tool result reached the model."""
    if len(turns) < 2:
        return None
    n = len(turns)
    parts = dict.fromkeys(PARTS, 0)
    parts["fixed_prompt"] = n * turns[0][0]
    for k in range(n - 1):
        later = n - 1 - k                  # what turn k adds is sent again at each later turn
        added = turns[k + 1][0] - turns[k][0]
        own = turns[k][2]
        parts["model_turns"] += later * own
        parts["tool_results"] += later * (added - own)
    parts["output"] = sum(t[2] for t in turns)
    return parts


def shares(turns: list[list[int]], prices: dict | None = None) -> dict | None:
    """The split of one run as shares: of the input always; of the cost when `prices` gives the price of input,
    cached input and output tokens (any unit, only their ratios count). The run's cached share is applied evenly to
    its input, as in the paper."""
    parts = split(turns)
    if parts is None:
        return None
    billed_input = sum(t[0] for t in turns)
    out = {"turns": len(turns), "tokens": parts, "billed_input": billed_input,
           "input_share": {p: parts[p] / billed_input for p in PARTS if p != "output"} if billed_input else None}
    if prices:
        cached = sum(t[1] for t in turns) / billed_input if billed_input else 0.0
        p_in = (1 - cached) * prices["input"] + cached * prices.get("cached", prices["input"])
        cost = {p: v * (prices["output"] if p == "output" else p_in) for p, v in parts.items()}
        total = sum(cost.values())
        out["cost_share"] = {p: c / total for p, c in cost.items()} if total else None
    return out


def check_prices(prices) -> dict | None:
    """`prices` as tracetrim takes it: None, or a dict with non-negative `input` and `output` and an optional
    `cached` (default: the input price)."""
    if prices is None:
        return None
    if not isinstance(prices, dict) or "input" not in prices or "output" not in prices:
        raise ValueError('prices: a dict with "input" and "output" (and optionally "cached"), in any unit')
    out = {}
    for k in ("input", "cached", "output"):
        if k in prices:
            v = float(prices[k])
            if v < 0:
                raise ValueError(f"prices: {k} cannot be negative")
            out[k] = v
    out.setdefault("cached", out["input"])
    if out["input"] == 0 and out["output"] == 0:
        raise ValueError("prices: input and output cannot both be zero")
    return out


def trimmed(entry: dict) -> bool:
    """Whether a run of savings.json had something hidden from the model: a result it received differs from the same
    result written whole (fields removed, a preview, the notice line). Runs while learning, and runs whose projection
    hid nothing, send the tool results whole: their split is the one before trimming."""
    return any(t.get("whole", 0) != t.get("sent", 0) for t in entry.get("tools", {}).values())


def summary(runs: dict, prices: dict | None = None) -> dict:
    """The report's section, from the runs of savings.json (`{"run-0001": {"tools": …, "usage": [[…], …]}, …}`):
    the split of every run with billed tokens, and the mean of the shares over the runs with nothing hidden (the most
    trimming can save) and over the trimmed ones (what is left). The mean of the runs' shares, as in the paper.
    Measure: the cost with `prices`, the input without them. A run whose tool results come out negative (its model
    turns weigh more than what its turns added) breaks the split's assumption: it is counted apart, not averaged."""
    measure = "cost_share" if prices else "input_share"
    parts = PARTS if prices else PARTS[:3]
    rows, short, inconsistent = [], 0, 0
    for run, entry in sorted(runs.items()):
        usage = entry.get("usage") or []
        if not usage:
            continue
        s = shares(usage, prices)
        if s is None or s.get(measure) is None:
            short += 1                    # one turn, or nothing billed: nothing to split
            continue
        if s["tokens"]["tool_results"] < 0:
            # The model's turns weigh more than what the turns added: the split's assumption does not hold (reasoning
            # billed as output but not sent back, or a conversation shortened). Left out of the means (REVISIONE-17).
            inconsistent += 1
            continue
        rows.append({"run": run, "trimmed": trimmed(entry), "turns": s["turns"], "tokens": s["tokens"],
                     "billed_input": s["billed_input"], "output_tokens": s["tokens"]["output"], "share": s[measure]})

    def mean(group):
        if not group:
            return None
        return {"runs": len(group), "share": {p: sum(r["share"][p] for r in group) / len(group) for p in parts},
                "turns": sum(r["turns"] for r in group) / len(group),
                "output_tokens": sum(r["output_tokens"] for r in group) / len(group)}

    return {"measure": measure, "parts": list(parts), "prices": prices,
            "runs_with_usage": len(rows) + short + inconsistent, "runs_too_short": short,
            "runs_inconsistent": inconsistent, "runs_total": len(runs),
            "observed": mean([r for r in rows if not r["trimmed"]]), "trimmed": mean([r for r in rows if r["trimmed"]]),
            "runs": rows}
