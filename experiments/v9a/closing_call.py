"""What `tracetrim_done` costs an agent behind the proxy, on the runs of Part C (no spend; after the results, outside the
protocol).

  python -m experiments.v9a.closing_call      # results/v9a/closing_call.json

The agent writes its whole answer as the argument of `tracetrim_done`, reads the reply in one more turn, and writes the
answer again. `without_closing`: each run of T with those two turns made one, the turn that reads the last results and
writes the answer. Its output is not known, so two readings: the answer as the last turn wrote it, and the longer text of
the call. An estimate from recorded tokens, not a run.
"""
import json
import math
from statistics import mean

from experiments.paths import ROOT

from .run import PRIVATE, cost_at
from .servers import comparison


def main():
    cost, traces = cost_at("gpt"), PRIVATE / "C/traces"
    ratios = {"as_run": [], "without_closing": [], "without_closing_longer_answer": []}
    share = []
    for task in sorted({s.split("/")[0] for s in comparison("pubmed")}):
        turns = {a: json.loads((traces / task / f"1/{a}.meta.json").read_text())["usage_per_turn"] for a in "RT"}
        rows = [json.loads(line) for line in (traces / task / "1/T.jsonl").open()]
        k = max(e["turn"] for e in rows if e["kind"] == "call" and e["tool"] == "tracetrim_done")
        assert k == len(turns["T"]) - 2, "the closing call is not in the turn before the last"
        r, t = sum(map(cost, turns["R"])), sum(map(cost, turns["T"]))
        short = sum(map(cost, turns["T"][:k])) + cost({**turns["T"][k], "output": turns["T"][-1]["output"]})
        long = sum(map(cost, turns["T"][:k + 1]))
        ratios["as_run"].append(t / r), ratios["without_closing"].append(short / r), ratios["without_closing_longer_answer"].append(long / r)
        share.append(1 - short / t)
    res = {"runs": len(share), "cost_over_R": {k: round(math.exp(mean(map(math.log, v))), 3) for k, v in ratios.items()},
           "share_of_the_run_that_closing_costs": round(mean(share), 3)}
    path = ROOT / "results/v9a/closing_call.json"
    path.write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
