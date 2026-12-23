"""What promotion changes in the recorded sequences of automatic mode (protocols v9a B and v10a). A replay after the results,
no model and no spend.

  python -m experiments.v19.promotion_replay        # results/v19/promotion_replay.json

Every sequence is played again, call by call, on a new work directory, with promotion on and off: the same calls, the
same `expand` requests, the same answers and billed tokens. It says what the library would have sent, not what the model
would have done with it: without promotion the model may ask again, and here it does not. `asked_again` is the other
extreme: in every later run it asks once more, once per tool, for the promoted fields it cannot see.

Counted: the tokens of tool results sent to the model, `expand` replies included, in the runs after the last promotion
that follows the first requests (from run 8 on with v10a, from run 10 on with v9a).
"""
from __future__ import annotations

import json
import re
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from tracetrim.auto import AutoTrim
from tracetrim.contract import ToolCall, ToolResult
from tracetrim.evidence import Adaptive

from experiments.paths import ROOT
from experiments.v9a import run as r9

SEQUENCES = {"flash 1": ("out/v10a/flash/1", 8), "flash 2": ("out/v10a/flash/2", 8), "hydrogen 1": ("out/v10a/hydrogen/1", 8),
             "hydrogen 2": ("out/v10a/hydrogen/2", 8), "gpt": ("out/v9a/B/gpt", 10)}
VARIANTS = {"on": (True, False), "off": (False, False), "off, asked again": (False, True)}
OUT = ROOT / "results/v19/promotion_replay.json"


def play(where: str, promote: bool, again: bool) -> dict:
    root = ROOT / where
    states = [json.loads(p.read_text()) for p in sorted((root / "states").glob("*.json"))]
    promoted: dict[str, set] = {}
    for p in states[-1]["promotions"]:
        promoted.setdefault(p["tool"], set()).add(p["field"])
    tt = AutoTrim(Path(tempfile.mkdtemp(prefix="promotion-")) / "work", min_runs=r9.MIN_RUNS, adaptive=Adaptive(promote=promote),
                  hidden_values=True)
    engine, count, rows = tt.engine, tt.engine.trimmer.count, []
    for n, s in enumerate(states, 1):
        trace = root / "traces" / f"{s['slot']}.jsonl"
        ids, sent, expanded, hidden, asked = {}, 0, 0, set(), set()
        for r in map(json.loads, trace.open()):
            if r["kind"] != "call":
                continue
            args = json.loads(r["arguments"]) if isinstance(r["arguments"], str) else r["arguments"]
            if r["tool"] == "expand":
                if ids.get(args.get("call_id")):                 # a result that is trimmed in the replay too
                    expanded += count(engine.expand(ids[args["call_id"]], args["fields"]))
                continue
            o = engine.observe(ToolCall(r["tool"], args, r.get("turn")), ToolResult(r["output"], verbatim=r.get("outcome") not in (None, "ok", "success")))
            sent += count(o.text.replace(o.call_id, "c00000000") if o.call_id else o.text)      # random ids: their tokens vary
            was = re.search(r"call_id=(\w+)", r["sent"].rsplit("[trimmed]", 1)[1]) if "[trimmed]" in (r.get("sent") or "") else None
            if was:
                ids[was[1]] = o.call_id
            gone = set(o.hidden or ()) & promoted.get(r["tool"], set()) if o.call_id else set()
            hidden |= {(r["tool"], f) for f in gone}
            if again and n >= 8 and gone and r["tool"] not in asked:
                asked.add(r["tool"])
                expanded += count(engine.expand(o.call_id, sorted(gone)))
        for u in json.loads(trace.with_suffix(".meta.json").read_text())["usage_per_turn"]:
            tt.usage(input_tokens=u["input"], output_tokens=u["output"], cached_tokens=u.get("cached", 0))
        tt.done(r9.answer_of(trace))
        brake = json.loads((engine.learner.dir / "state.json").read_text()).get("brake") or {}
        rows.append({"n": n, "sent": sent, "expand": expanded, "promoted_fields_hidden": len(hidden),
                     "stopped": sorted(t for t, b in brake.items() if b["status"] == "paused")})
    return {"fields": sum(map(len, promoted.values())), "rows": rows,
            "requested_only": sum(p["reason"] == "requested" for p in states[-1]["promotions"])}


def job(a):
    return play(*a)


def main():
    jobs = [(s, v) for s in SEQUENCES for v in VARIANTS]
    with ProcessPoolExecutor(5) as pool:
        done = dict(zip(jobs, pool.map(job, [(SEQUENCES[s][0], *VARIANTS[v]) for s, v in jobs])))
    res = {"sequences": {}, "models": {}}
    for s, (_, first) in SEQUENCES.items():
        late = {v: [r for r in done[s, v]["rows"] if r["n"] >= first] for v in VARIANTS}
        res["sequences"][s] = {"counted_from_run": first, "runs": len(late["on"]), "promoted_fields": done[s, "on"]["fields"],
                               "requested_and_never_written": done[s, "on"]["requested_only"]} | {
            v: {"tokens": sum(r["sent"] + r["expand"] for r in x), "runs_with_a_promoted_field_hidden": sum(bool(r["promoted_fields_hidden"]) for r in x),
                "tools_the_brake_stopped": sorted({t for r in x for t in r["stopped"]})} for v, x in late.items()}
    for m in ("flash", "hydrogen", "gpt"):
        t = {v: sum(d[v]["tokens"] for s, d in res["sequences"].items() if s.startswith(m)) for v in VARIANTS}
        res["models"][m] = t | {"off_over_on": round(t["off"] / t["on"], 3), "asked_again_over_on": round(t["off, asked again"] / t["on"], 3)}
    OUT.write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
