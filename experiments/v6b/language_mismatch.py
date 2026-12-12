#!/usr/bin/env python3
"""Tools in one language, answers in another: how often, and what the projection removes then (protocol v6b; offline).

  export TRACETRIM_TRACES=$HOME/progetti/tracetrim/traces
  PYTHONPATH=src .venv/bin/python -m experiments.v6b.language_mismatch      # table + results/v6b/language_mismatch.json

Why: usage detection finds a value where the agent writes it again, so a value the agent translates (Study 2: a
decline reason in English, written in Italian) looks unused and is removed. This script measures, on the recorded runs
whose agent saw complete outputs, the language of the tools' free texts and of the answer, and which free-text fields,
with how many tokens, the projection removes when the two differ. The definitions and the detector were frozen in
protocol-v6b.lock before this script was written; it refuses to run if they changed.

Groups (protocol v6b):
  Studies 1-3   Phase A, C1-C5, 8 runs each; the default prudent projection learned from the other seven runs
  Studies 4-5   arm R of protocols v3, v3b, v3d, v5b; the frozen policy P of protocol v3 that those studies served

The check comes first: the measure must find the decline reason of Study 2 (C4/A3, failure_message) and of Study 4
(outcome.seller_message). Results hold languages, counts, tokens and field paths; never a value.
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict

from tracetrim.measure import removes, tokenizer
from tracetrim.projection import Projection, learn
from tracetrim.traces import load
from tracetrim.usage import analyse, leaves, parse_output

from experiments.paths import ROOT, STUDY_TRACES
from experiments.v6b.language import detect, is_free_text

LOCK = ROOT / "protocol-v6b.lock"
OUT = ROOT / "results" / "v6b" / "language_mismatch.json"
POLICIES = ROOT / "experiments" / "v3" / "material" / "policies"
LATER = ("v3", "v3b", "v3d", "v5b")          # protocols whose arm R saw complete outputs
# Protocol v6b, «Check before any number». Studies 4-5: in any run (the billing case's hard tasks, C4b, included).
CONTROLS = {"Studies 1-3": ("C4", "A3", "stripe_list_charges:data[].failure_message"),
            "Studies 4-5": (None, None, "stripe_list_charges:data[].outcome.seller_message")}


def check_frozen():
    files = json.loads(LOCK.read_text())["files"]
    changed = [f for f, h in files.items() if f != "protocol-v6b.md"
               and hashlib.sha256((ROOT / f).read_bytes()).hexdigest() != h]
    if changed:
        raise SystemExit(f"files frozen by protocol-v6b.lock have changed: {changed}")


def answer_text(trace) -> str:
    """The final messages; a JSON message is read as its string values (its keys and ids say nothing of language)."""
    parts = []
    for e in trace.events:
        if e.kind != "message" or not e.text:
            continue
        t = e.text.strip()
        p = parse_output(t)
        if p is None and "{" in t and "}" in t:       # JSON inside a code fence or some words
            p = parse_output(t[t.index("{"): t.rindex("}") + 1])
        parts += [v for _, v in leaves(p) if isinstance(v, str)] if isinstance(p, (dict, list)) else [t]
    return "\n".join(parts)


def majority(langs) -> tuple[str | None, float]:
    c = Counter(x for x in langs if x)
    if not c:
        return None, 0.0
    (top, n), *rest = c.most_common()
    if rest and rest[0][1] == n:
        return None, n / sum(c.values())
    return top, n / sum(c.values())


def measure_run(trace, proj: Projection, count) -> dict:
    answer = detect(answer_text(trace))
    field_langs = defaultdict(list)          # tool:path -> languages of its free-text values
    free_values = defaultdict(list)          # tool:path -> token counts of its free-text values
    all_langs = []
    removed_tokens_all = 0
    n_free = 0
    removed_fields = set()
    for e in trace.events:
        if e.kind != "call" or e.output is None:
            continue
        p = parse_output(e.output)
        if not isinstance(p, (dict, list)):
            continue
        trimmed = e.tool in proj.keep
        for path, v in leaves(p):
            key = f"{e.tool}:{path}"
            gone = trimmed and removes(proj, e.tool, path)
            if gone:
                removed_fields.add(key)
                removed_tokens_all += count(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))
            if isinstance(v, str) and is_free_text(v):
                n_free += 1
                lang = detect(v)
                all_langs.append(lang)
                field_langs[key].append(lang)
                free_values[key].append(count(v))
    tools_lang, share = majority(all_langs)
    free_removed = sorted(k for k in free_values if k in removed_fields)
    lang_of = {k: majority(field_langs[k])[0] for k in free_removed}
    foreign = [k for k in free_removed if answer and lang_of[k] and lang_of[k] != answer]
    return {
        "answer_language": answer,
        "tools_language": tools_lang, "tools_language_share": share,
        "tools_languages": dict(Counter(x or "undetermined" for x in all_langs)),
        "mismatch": bool(answer and tools_lang and answer != tools_lang),
        "free_text_values": n_free,
        "removed_tokens_all": removed_tokens_all,
        "removed_free_text_fields": free_removed,
        "removed_free_text_values": sum(len(free_values[k]) for k in free_removed),
        "removed_free_text_tokens": sum(sum(free_values[k]) for k in free_removed),
        "foreign_removed_fields": {k: {"language": lang_of[k], "values": len(free_values[k]),
                                       "tokens": sum(free_values[k])} for k in foreign},
    }


def studies_1_3(count):
    runs = []
    for case in ("C1", "C2", "C3", "C4", "C5"):
        paths = sorted((STUDY_TRACES / case).glob("A*.jsonl"))
        if not paths:
            raise SystemExit(f"{case}: no Phase A traces in {STUDY_TRACES}: set TRACETRIM_TRACES")
        traces = [load(p) for p in paths]
        default = [analyse(t) for t in traces]
        for i, (p, t) in enumerate(zip(paths, traces)):
            proj = learn(default[:i] + default[i + 1:])        # Study 3's learned arm; Study 2's v02 for A3
            runs.append({"study": "A", "case": case, "run": p.stem, **measure_run(t, proj, count)})
    return runs


def studies_4_5(count):
    policy = {c: Projection.load(POLICIES / c / "P" / "report.projection.json") for c in ("C4", "C5")}
    runs = []
    for proto in LATER:
        paths = sorted((ROOT / "out" / proto / "traces").glob("*/*/R.jsonl"))
        if not paths:
            raise SystemExit(f"{proto}: no traces under out/{proto}/traces")
        for p in paths:
            task = p.parent.parent.name                         # C4-04, C4b-10, C5-06
            case = task.split("-")[0]
            proj = policy["C5" if case == "C5" else "C4"]
            runs.append({"study": proto, "case": case, "run": f"{task}/{p.parent.name}",
                         **measure_run(load(p), proj, count)})
    return runs


def summary(runs) -> dict:
    by_case = defaultdict(list)
    for r in runs:
        by_case[r["case"]].append(r)
    out = {}
    for case, rs in sorted(by_case.items()):
        fields = defaultdict(lambda: Counter())
        for r in rs:
            for k, f in r["foreign_removed_fields"].items():
                fields[k]["runs"] += 1
                fields[k]["values"] += f["values"]
                fields[k]["tokens"] += f["tokens"]
        mism = [r for r in rs if r["mismatch"]]
        removed = sum(r["removed_tokens_all"] for r in mism)
        foreign_tok = sum(sum(f["tokens"] for f in r["foreign_removed_fields"].values()) for r in mism)
        # The same, over the runs with a foreign removed field (the field-level view: a run whose texts are mostly in
        # the answer's language can still lose a field in another one).
        withf = [r for r in rs if r["foreign_removed_fields"]]
        removed_f = sum(r["removed_tokens_all"] for r in withf)
        foreign_f = sum(sum(f["tokens"] for f in r["foreign_removed_fields"].values()) for r in withf)
        out[case] = {
            "runs": len(rs),
            "answer_languages": dict(Counter(r["answer_language"] or "undetermined" for r in rs)),
            "tools_languages": dict(Counter(r["tools_language"] or "undetermined" for r in rs)),
            "mismatch_runs": len(mism),
            "runs_with_a_foreign_removed_field": sum(bool(r["foreign_removed_fields"]) for r in rs),
            "in_mismatch_runs": {
                "removed_free_text_fields": len({k for r in mism for k in r["removed_free_text_fields"]}),
                "removed_free_text_values": sum(r["removed_free_text_values"] for r in mism),
                "removed_free_text_tokens": sum(r["removed_free_text_tokens"] for r in mism),
                "foreign_removed_tokens": foreign_tok,
                "removed_tokens_all": removed,
                "foreign_share_of_removed_tokens": foreign_tok / removed if removed else 0.0},
            "in_runs_with_a_foreign_removed_field": {
                "runs": len(withf), "foreign_removed_tokens": foreign_f, "removed_tokens_all": removed_f,
                "foreign_share_of_removed_tokens": foreign_f / removed_f if removed_f else 0.0},
            "foreign_removed_fields": {k: dict(v) for k, v in
                                       sorted(fields.items(), key=lambda kv: (-kv[1]["runs"], kv[0]))},
        }
    return out


def controls(groups) -> dict:
    res = {}
    for g, (case, run, field) in CONTROLS.items():
        hits = [r["run"] for r in groups[g] if (case is None or r["case"] == case) and (run is None or r["run"] == run)
                and field in r["foreign_removed_fields"]]
        res[g] = {"case": case or "any", "run": run or "any", "field": field, "found_in_runs": len(hits),
                  "passed": bool(hits)}
    return res


def main():
    check_frozen()
    count = tokenizer()
    groups = {"Studies 1-3": studies_1_3(count), "Studies 4-5": studies_4_5(count)}
    ctl = controls(groups)
    print("\n  POSITIVE CONTROL (protocol v6b): the decline reason of Studies 2 and 4 must be found")
    for g, c in ctl.items():
        print(f"    {g}: {c['case']} {c['run']} {c['field']}: {'found' if c['passed'] else 'NOT FOUND'}"
              f" ({c['found_in_runs']} runs)")
    if not all(c["passed"] for c in ctl.values()):
        print("  the control failed: the numbers below are not to be used for the design (protocol v6b)")

    summ = {g: summary(rs) for g, rs in groups.items()}
    print("\n  LANGUAGES OF TOOLS AND ANSWERS, and what the projection removes in mismatch runs (tokens o200k_base)\n")
    print(f"  {'group':<12}{'case':<5}{'runs':>5}  {'answers':<16}{'tools':<22}{'mismatch':>9}{'w/ foreign':>11}"
          f"{'free fields':>12}{'free tok':>10}{'foreign tok':>12}{'of removed':>11}")
    for g, cases in summ.items():
        for case, s in cases.items():
            m = s["in_mismatch_runs"]
            langs = lambda d: ",".join(f"{k}{v}" for k, v in sorted(d.items(), key=lambda kv: -kv[1]))
            print(f"  {g:<12}{case:<5}{s['runs']:>5}  {langs(s['answer_languages']):<16}{langs(s['tools_languages']):<22}"
                  f"{s['mismatch_runs']:>9}{s['runs_with_a_foreign_removed_field']:>11}{m['removed_free_text_fields']:>12}"
                  f"{m['removed_free_text_tokens']:>10,}{m['foreign_removed_tokens']:>12,}"
                  f"{100 * m['foreign_share_of_removed_tokens']:>10.1f}%")
    print("\n  runs with a foreign removed field: the tokens of those fields, against all the projection removes there")
    for g, cases in summ.items():
        for case, s in cases.items():
            f = s["in_runs_with_a_foreign_removed_field"]
            if f["runs"]:
                print(f"    {g:<12}{case:<5}{f['runs']:>4} runs {f['foreign_removed_tokens']:>7,} of {f['removed_tokens_all']:>9,}"
                      f" tokens removed ({100 * f['foreign_share_of_removed_tokens']:.2f}%)")
    print("\n  foreign removed fields (runs in which the projection removes them while they are in another language)")
    for g, cases in summ.items():
        for case, s in cases.items():
            for k, v in list(s["foreign_removed_fields"].items())[:6]:
                print(f"    {g:<12}{case:<5}{k:<70}{v['runs']:>4} runs {v['values']:>5} values {v['tokens']:>7,} tokens")

    out = {"protocol": "protocol-v6b.md", "lock": "protocol-v6b.lock",
           "traces": "Phase A ($TRACETRIM_TRACES) and arm R of protocols v3, v3b, v3d, v5b (out/), read only",
           "positive_control": ctl, "summary": summ,
           "runs": {g: rs for g, rs in groups.items()}}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\n  written: {OUT.relative_to(ROOT)}\n")


if __name__ == "__main__":
    main()
