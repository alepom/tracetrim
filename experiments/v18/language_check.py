"""Does tracetrim's own analysis (`tracetrim.languages`, 1.8) give the measure of protocol v6b? (no spend: it reads the traces)

  export TRACETRIM_TRACES=$HOME/progetti/tracetrim/traces
  PYTHONPATH=src .venv/bin/python -m experiments.v18.language_check       # results/v18/language_check.json

Why: 1.8 puts in the report the free-text fields a projection removes while they are written in another language than
the answers, the measure that protocol v6b made with experiments/v6b/language_mismatch.py. The library must give the
same result from the same runs and the same projections, run by run: the answer's language, the tools' language, the
tokens removed and every foreign removed field with its language, values and tokens. The difference must be none.
"""
from __future__ import annotations

import json

from tracetrim import languages
from tracetrim.measure import tokenizer
from tracetrim.projection import Projection, learn
from tracetrim.traces import load
from tracetrim.usage import analyse

from experiments.paths import ROOT, STUDY_TRACES
from experiments.v6b.language_mismatch import LATER, POLICIES

MEASURE = ROOT / "results" / "v6b" / "language_mismatch.json"
OUT = ROOT / "results" / "v18" / "language_check.json"
KEYS = ("answer_language", "tools_language", "tools_language_share", "foreign_removed_fields")


def library_runs(count) -> dict:
    """The runs of protocol v6b, each with the projection v6b applied to it, through tracetrim.languages."""
    out = {"Studies 1-3": [], "Studies 4-5": []}
    for case in ("C1", "C2", "C3", "C4", "C5"):
        paths = sorted((STUDY_TRACES / case).glob("A*.jsonl"))
        traces = [load(p) for p in paths]
        default = [analyse(t) for t in traces]
        for i, (p, t) in enumerate(zip(paths, traces)):
            proj = learn(default[:i] + default[i + 1:])
            out["Studies 1-3"].append(("A", case, p.stem, languages.run(t, languages.removal(proj), count)))
    policy = {c: Projection.load(POLICIES / c / "P" / "report.projection.json") for c in ("C4", "C5")}
    for proto in LATER:
        for p in sorted((ROOT / "out" / proto / "traces").glob("*/*/R.jsonl")):
            task = p.parent.parent.name
            case = task.split("-")[0]
            proj = policy["C5" if case == "C5" else "C4"]
            out["Studies 4-5"].append((proto, case, f"{task}/{p.parent.name}",
                                       languages.run(load(p), languages.removal(proj), count)))
    return out


def main():
    count = tokenizer()
    measured = json.loads(MEASURE.read_text())["runs"]
    lib = library_runs(count)
    rows, differences = [], []
    for group, runs in lib.items():
        # The same task and repetition exist in several protocols: a run is (protocol, case, run).
        ref = {(r["study"], r["case"], r["run"]): r for r in measured[group]}
        assert len(ref) == len(runs) == len(measured[group]), f"{group}: {len(runs)} runs, the measure has {len(ref)}"
        for study, case, name, r in runs:
            m = ref[(study, case, name)]
            # tracetrim keys a field by (tool, path); v6b wrote "tool:path"
            r = dict(r, foreign_removed_fields={f"{t}:{p}": v for (t, p), v in r["foreign_removed_fields"].items()})
            diff = [k for k in KEYS if r[k] != m[k]]
            if r["removed_tokens"] != m["removed_tokens_all"]:
                diff.append("removed_tokens")
            if diff:
                differences.append({"group": group, "study": study, "case": case, "run": name, "keys": diff})
            rows.append((group, case, name, len(r["foreign_removed_fields"])))
    per = {}
    for group, case, _, n in rows:
        e = per.setdefault((group, case), [0, 0])
        e[0] += 1
        e[1] += bool(n)
    print(f"{'group':<13}{'case':<6}{'runs':>5}{'with a foreign removed field':>30}")
    for (group, case), (n, f) in per.items():
        print(f"{group:<13}{case:<6}{n:>5}{f:>30}")
    print(f"\nruns compared: {len(rows)}; runs that differ from results/v6b: {len(differences)}")
    out = {"what": "tracetrim.languages against the measure of protocol v6b, run by run",
           "measure": "results/v6b/language_mismatch.json", "runs": len(rows), "differences": differences,
           "per_case": [{"group": g, "case": c, "runs": n, "with_foreign_removed": f} for (g, c), (n, f) in per.items()]}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(out, indent=2, ensure_ascii=False) + "\n"
    old = OUT.read_text() if OUT.exists() else None
    OUT.write_text(text)
    print(f"written {OUT.relative_to(ROOT)}" + (" (unchanged)" if old == text else ""))
    if differences:
        raise SystemExit("the library does not reproduce the measure")


if __name__ == "__main__":
    main()
