"""`tracetrim check`: what a wrapper written by hand, or by a model, would remove, and what the agent would miss (1.9).

A wrapper says, per tool, the fields to keep:

  {"tools": {"list_invoices": ["data[].id", "data[].amount_due", "data[].customer.**", "**.description"]}}

  data[].amount        the field with exactly this path, as the report and `expand` write it
  data[].customer.**   that field and everything under it
  **.description       the path may begin at any depth

It is replayed on recorded runs, with no model: each output is cut as the wrapper says, and the fields the run used
later (tracetrim.usage) are looked for in what is left. A field is lost only if its value can no longer be read in that
output: a second copy of a value, or the form the agent wrote (4,821.50 for 482150 cents), is no loss. In the study a wrapper written from the documentation alone dropped the
one field that held the real address of a page (paper, Study 6): this is the check that finds it.
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from .projection import Projection, dumps
from .usage import analyse, first_written, keys_of, leaves, ngrams, parse_output, transformed_keys, words, written_after


def compile_pattern(pattern: str) -> re.Pattern:
    core, below = (pattern[:-3], True) if pattern.endswith(".**") else (pattern, False)
    anywhere = core.startswith("**.")
    if anywhere:
        core = core[3:]
    if not core or "**" in core:
        raise ValueError(f"invalid wrapper pattern: {pattern!r}")
    # After any '.', so that a key is never matched by the tail of a longer key ('id' is not 'customer_id').
    head = r"^(?:.*\.)?" if anywhere else "^"
    # Below the path: the next character starts a key ('.') or a list ('[').
    tail = r"(?:$|[.\[])" if below else "$"
    return re.compile(head + re.escape(core) + tail)


def load_wrapper(path: str | Path) -> dict[str, list[str]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    tools = data.get("tools", data) if isinstance(data, dict) else None
    if not isinstance(tools, dict) or not tools or not all(
            isinstance(ps, list) and all(isinstance(p, str) for p in ps) for ps in tools.values()):
        raise ValueError(f'{path}: not a wrapper: {{"tools": {{"TOOL": ["field to keep", ...]}}}}')
    return tools


def _forms(payload, comma_grouping: bool = True, normalize: bool = True) -> set:
    """Every form in which a value can be read in an output: the words of its texts, its numbers and, with
    `normalize`, a date or a link in the forms an agent rewrites it in."""
    out: set = set()
    for _, v in leaves(payload):
        if isinstance(v, str):
            out |= ngrams(words(v))
            if normalize:
                out.update(transformed_keys(v))
        out.update(keys_of(v, comma_grouping))
    return out


def _bare(form: tuple[str, ...]) -> str:
    """A form without its separators: 4,821.50 and 4.821,50 and 4821.50 are one number."""
    return re.sub(r"\W", "", "".join(form))


def _short(form: tuple[str, ...]) -> tuple[str, ...]:
    """The same amount as JSON writes the number: 4821.50 -> 4821.5, 4821.00 -> 4821."""
    return (re.sub(r"([.,][1-9])0$|[.,]00$", r"\1", form[0]),) if len(form) == 1 else form


def check(wrapper: dict[str, list[str]], traces, count, *, normalize: bool = True, comma_grouping: bool = True) -> dict:
    """Tokens and losses of a wrapper on recorded runs. Losses are detected as learning detects use, not judged.
    `normalize`, `comma_grouping`: see usage.analyse; both off, the detection of the paper's Study 1."""
    patterns = {tool: [(p, compile_pattern(p)) for p in ps] for tool, ps in wrapper.items()}
    tools: dict[str, dict] = {}
    matched, with_a_loss, unanswered = defaultdict(set), 0, 0
    for trace in traces:
        unanswered += not (trace.events and trace.events[-1].kind == "message")
        pos, first, _ = first_written(trace)
        at = [i for i, e in enumerate(trace.events) if e.kind == "call" and e.output is not None]
        calls = analyse(trace, normalize=normalize, comma_grouping=comma_grouping)
        readable, losses = [], []
        for i, c in zip(at, calls):
            t = tools.setdefault(c.tool, {"calls": 0, "in_wrapper": c.tool in patterns, "minified": 0, "after": 0,
                                          "unread_calls": 0, "empty_calls": 0, "calls_with_a_loss": 0, "lost": Counter(),
                                          "lost_nowhere_else": Counter()})
            t["calls"] += 1
            if not c.structured:
                size = count(c.output)
                t["minified"] += size
                t["after"] += size
                t["unread_calls"] += 1
                readable.append(ngrams(words(c.output)))
                continue
            whole = dumps(c.payload, True)
            if c.tool in patterns:
                paths = {p for p, _ in leaves(c.payload)}
                keep = set()
                for name, rx in patterns[c.tool]:
                    hit = {p for p in paths if rx.match(p)}
                    keep |= hit
                    if hit:
                        matched[c.tool].add(name)
                left = Projection("wrapper", "hand", {c.tool: keep}, {}, "drop").apply(c.tool, c.output, keep_empty=True,
                                                                                     compact=True)
                t["empty_calls"] += bool(paths) and not keep
            else:
                paths, keep, left = set(), set(), whole
            t["minified"] += count(whole)
            t["after"] += count(left)
            kept_payload = parse_output(left)
            kept = _forms(kept_payload, comma_grouping, normalize) if isinstance(kept_payload, (dict, list)) else set()
            readable.append(kept)
            gone = {}
            for path, value in leaves(c.payload):
                if path in c.used and path in paths and path not in keep:
                    plain = keys_of(value, comma_grouping)
                    k = plain + (transformed_keys(value, path) if normalize else [])
                    if not written_after(value, k, first, pos[i]):
                        continue                 # the field is used, by another of its values
                    # The forms the run wrote; written only transformed (a date for a timestamp): the value itself, or that form.
                    wrote = {_bare(x) for x in k if first.get(x, -1) > pos[i]}
                    k = {x for x in plain if first.get(x, -1) > pos[i]} or \
                        {*plain, *(y for x in k if _bare(x) in wrote for y in (x, _short(x)))}
                    if not (k & kept):
                        gone.setdefault(path, []).append(k)
            if gone:
                t["calls_with_a_loss"] += 1
                t["lost"].update(gone.keys())
                losses.append((c.tool, gone))
        everywhere = set().union(*readable) if readable else set()
        with_a_loss += bool(losses)
        for tool, gone in losses:
            nowhere = [p for p, forms in gone.items() if any(not (f & everywhere) for f in forms)]
            tools[tool]["lost_nowhere_else"].update(nowhere)
    called = set(tools)
    read = {n for n, t in tools.items() if t["unread_calls"] < t["calls"]}       # no field to match in prose
    for name, t in tools.items():
        t["lost"] = [{"field": f, "calls": n, "calls_with_no_other_copy_in_the_run": t["lost_nowhere_else"].get(f, 0)}
                     for f, n in t["lost"].most_common()]
        del t["lost_nowhere_else"]
    return {"runs": len(traces), "runs_with_a_loss": with_a_loss, "runs_without_an_answer": unanswered,
            "minified": sum(t["minified"] for t in tools.values()), "after": sum(t["after"] for t in tools.values()),
            "tools": tools,
            "patterns_that_match_nothing": {tool: [p for p, _ in ps if p not in matched[tool]] for tool, ps in patterns.items()
                                            if tool in read and any(p not in matched[tool] for p, _ in ps)},
            "tools_never_called": sorted(set(patterns) - called), "tools_not_in_the_wrapper": sorted(called - set(patterns))}


def text(r: dict) -> str:
    share = lambda a, b: f"{1 - a / b:.1%}" if b else "-"          # noqa: E731
    out = [f"{r['runs']} runs · {r['minified']:,} tokens as compact JSON -> {r['after']:,} ({share(r['after'], r['minified'])} removed)", "",
           f"{'tool':38} {'calls':>5} {'tokens':>9} {'after':>9} {'removed':>8} {'calls with a loss':>18}"]
    for name, t in sorted(r["tools"].items(), key=lambda x: -x[1]["minified"]):
        out.append(f"{name[:38]:38} {t['calls']:>5} {t['minified']:>9,} {t['after']:>9,} {share(t['after'], t['minified']):>8} "
                   f"{t['calls_with_a_loss'] if t['in_wrapper'] else 'not in the wrapper':>18}")
    lost = [(n, x) for n, t in r["tools"].items() for x in t["lost"]]
    if r["runs_without_an_answer"]:
        out += ["", f"{r['runs_without_an_answer']} of {r['runs']} runs do not end with the agent's answer: what the answer used "
                    "cannot be seen there, so a loss may be missed. Record the answer too (`tracetrim_done`)."]
    if lost:
        out += ["", "Fields the wrapper removes and the runs used later:"]
        out += [f"  {n} · {x['field']}: {x['calls']} calls" + (f", {k} with no other copy in the run"
                if (k := x["calls_with_no_other_copy_in_the_run"]) else ", still readable elsewhere in the run")
                for n, x in sorted(lost, key=lambda y: (-y[1]["calls_with_no_other_copy_in_the_run"], -y[1]["calls"]))]
    else:
        out += ["", "No field that these runs used later is lost."]
    for tool, ps in r["patterns_that_match_nothing"].items():
        out.append(f"\nMatches no field of `{tool}` in these runs (a typo, or another shape than expected): {', '.join(ps)}")
    empty = [f"`{n}` ({t['empty_calls']} calls)" for n, t in r["tools"].items() if t["empty_calls"]]
    if empty:
        out.append(f"\nOf some results the wrapper keeps nothing: {', '.join(empty)}")
    prose = [f"`{n}` ({t['unread_calls']} of {t['calls']} calls)" for n, t in r["tools"].items() if t["in_wrapper"] and t["unread_calls"]]
    if prose:
        out.append(f"\nNot JSON, so left whole and not checked: {', '.join(prose)}")
    if r["tools_never_called"]:
        out.append(f"\nNever called in these runs, so not checked: {', '.join(r['tools_never_called'])}")
    out.append("\nA loss is detected, as learning detects use: a value that reappears by chance counts, a field used only to "
               "reason does not. Runs of other tasks may need other fields.")
    return "\n".join(out)
