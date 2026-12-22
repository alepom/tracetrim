"""Does `tracetrim check` (1.9) give the numbers of Study 6? (no spend: it reads the traces)

  TRACETRIM_TRACES=... python -m experiments.v19.wrapper_check      # results/v19/wrapper_check.json

Why: the command does for any wrapper what protocol v6a did for two. On the same wrappers and runs, with the detection
of the study, it must give the same tokens and the same calls that lose a used value
(results/v6a/wrapper_comparison.json and posthoc_information.json). With today's detection, which also recognises dates
and amounts written in another form, the losses can only be close.
"""
from __future__ import annotations

import json

from tracetrim import check, measure
from tracetrim.traces import load

from experiments.paths import ROOT, STUDY_TRACES


def main():
    study = json.loads((ROOT / "results/v6a/wrapper_comparison.json").read_text())["cases"]
    values = json.loads((ROOT / "results/v6a/posthoc_information.json").read_text())["cases"]
    count, out = measure.tokenizer(), {}
    for case in ("C4", "C2"):
        traces = [load(p) for p in sorted((STUDY_TRACES / case).glob("A*.jsonl"))]
        wrapper = check.load_wrapper(ROOT / f"experiments/v6a/wrappers/{case}.json")
        x = {"study": {"minified": study[case]["tokens"]["minified"], "after": study[case]["tokens"]["wrapper"],
                       "calls_with_a_loss": values[case]["information_misses"]["wrapper"]["calls"]}}
        for name, on in (("check_study_detection", False), ("check_today", True)):
            r = check.check(wrapper, traces, count, normalize=on, comma_grouping=on)
            x[name] = {"minified": r["minified"], "after": r["after"],
                       "calls_with_a_loss": sum(t["calls_with_a_loss"] for t in r["tools"].values())}
        x["same"] = x["study"] == x["check_study_detection"]
        out[case] = x
        print(case, "same as the study:", x["same"], "|", x["study"], "| today:", x["check_today"]["calls_with_a_loss"])
    path = ROOT / "results/v19/wrapper_check.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1) + "\n")
    assert all(x["same"] for x in out.values())


if __name__ == "__main__":
    main()
