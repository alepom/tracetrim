#!/usr/bin/env python3
"""The numbers and tables of Study 5 (version 5 of the paper), from results/v5, results/v5a, results/v5b, results/v5c.

  .venv/bin/python -m experiments.paper_numbers      # calls macros() below, writes paper/generated/*.tex

Study 5 asks why the projection cost more with `gemini-3.8-flash` (Part D) and whether a change fixes it: three
frozen protocols (v5a, v5b, v5c), scored by scripts, and analyses at no cost after them (the process of the runs, the
format count and its calibration against billing, where the cost goes, a replay of a more generous `expand`). Every
figure is a macro defined here (prefix `Sfive`); costs reach the paper only as ratios and shares.
"""
from __future__ import annotations

import json
from pathlib import Path

from .paper_numbers_v4 import share as share_half_up
from .paths import ROOT

R = ROOT / "results"


def load(rel: str) -> dict:
    return json.loads((R / rel).read_text(encoding="utf-8"))


def share(x: float, nd: int = 1) -> str:
    """A share as Parts D and E write it (rounded half up), with `nd` decimals."""
    if nd == 1:
        return share_half_up(x)
    from decimal import ROUND_HALF_UP, Decimal
    q = Decimal(1).scaleb(-nd) if nd else Decimal(1)
    return "100\\%" if x == 1 else f"{Decimal(repr(100 * x)).quantize(q, ROUND_HALF_UP)}\\%"


def _half_up(x: float, nd: int) -> str:
    """Rounded half up as a reader would (0.945 -> 0.95), not as binary floats do."""
    from decimal import ROUND_HALF_UP, Decimal
    return str(Decimal(repr(x)).quantize(Decimal(1).scaleb(-nd), ROUND_HALF_UP))


def two(x: float) -> str:
    return _half_up(x, 2)


def one(x: float) -> str:
    return _half_up(x, 1)


def rci(c) -> str:
    """An interval of ratios: no sign."""
    return f"[{two(c[0])}; {two(c[1])}]"


def thousands(n: float) -> str:
    return f"{round(n):,}".replace(",", "{,}")


def signed_pct(x: float, nd: int = 1) -> str:
    return f"{'+' if x >= 0 else '$-$'}{abs(100 * x):.{nd}f}\\%"


def macros(m, GEN: Path) -> None:
    need = ["v5/process_profile.json", "v5/phase0.json", "v5a/analysis.json", "v5b/analysis.json",
            "v5b/format_count.json", "v5c/analysis.json", "v5c/count_calibration.json",
            "v5c/input_decomposition.json", "v5c/generous_expand.json", "v5c/cost_structure.json", "v3/quality.json"]
    if not all((R / n).exists() for n in need):
        return
    _process(m)
    _v5a(m, GEN)
    _v5b(m)
    _format(m, GEN)
    _v5c(m, GEN)
    _cost(m, GEN)
    _generous(m)


def _process(m) -> None:
    pp = load("v5/process_profile.json")
    gpt = [v for v in pp.values() if v["model"].startswith("gpt")]
    gem = {k: v for k, v in pp.items() if v["model"].startswith("gemini")}
    m("SfiveGPTModel", gpt[0]["model"])
    m("SfiveModel", next(iter(gem.values()))["model"])
    for key, name in (("expand_calls", "Expand"), ("calls_per_turn", "CallsPerTurn"), ("expand_only_turns", "ExpandOnly")):
        vals = sorted(v[key] for v in gpt)
        m(f"SfiveGPT{name}Min", one(vals[0]))
        m(f"SfiveGPT{name}Max", one(vals[-1]))
    m("SfiveGemCallsPerTurnPone", one(gem["P1 (v3d)"]["calls_per_turn"]))
    m("SfiveGemCallsPerTurnPtwo", one(gem["P2 (v3d)"]["calls_per_turn"]))
    m("SfiveGemExpandOnlyPone", one(gem["P1 (v3d)"]["expand_only_turns"]))
    m("SfiveGemExpandOnlyPtwo", one(gem["P2 (v3d)"]["expand_only_turns"]))
    ph = load("v5/phase0.json")
    trimmed = sum(v["trimmed"] for v in ph["per_tool"].values())
    expanded = sum(v["expanded"] for v in ph["per_tool"].values())
    m("SfivePhaseLearn", str(ph["learn_runs"]))
    m("SfivePhaseRuns", str(sum(1 for r in ph["runs"] if r["phase"] != "learn")))
    m("SfivePhaseOff", str(sum(1 for r in ph["runs"] if r["tools_off"])))
    m("SfivePhaseTrimmed", str(trimmed))
    m("SfivePhaseExpanded", str(expanded))
    m("SfivePhaseShare", share(expanded / trimmed))
    m("SfivePhaseShareMax", share(max(v["expanded"] / v["trimmed"] for v in ph["per_tool"].values() if v["trimmed"])))


def _v5a(m, GEN: Path) -> None:
    a = load("v5a/analysis.json")
    arms = a["arms"]
    r = a["R (v3d)"]
    m("SfiveARuns", str(sum(a["runs"].values())))
    m("SfiveARunsPerArm", str(a["runs"]["T"]))
    for arm, tag in (("S", "S"), ("T", "T"), ("C", "C"), ("P2 (v3d)", "Ptwo")):
        c = arms[arm]["cost_over_R"]
        m(f"SfiveACost{tag}", two(c["point"]))
        m(f"SfiveACost{tag}CI", rci(c["ci95"]))
        m(f"SfiveATurns{tag}", one(arms[arm]["turns"]))
        m(f"SfiveAExpandOnly{tag}", one(arms[arm]["expand_only_turns"]))
        m(f"SfiveACallsPerTurn{tag}", one(arms[arm]["calls_per_turn"]))
    m("SfiveACVerdict", arms["C"]["cost_over_R"]["verdict"])
    m("SfiveATurnsR", one(r["turns"]))
    m("SfiveACallsPerTurnR", one(r["calls_per_turn"]))
    assert all(arms[x]["hidden"] == 1.0 for x in arms) and r["hidden"] == 1.0
    rows = [f"R (v3d), complete outputs & 1 & & {one(r['turns'])} & 0.0 & {one(r['calls_per_turn'])} & 100\\% \\\\"]
    for arm, label in (("P2 (v3d)", "P2 (v3d), the projection of Part~D"),
                       ("S", "S: group independent calls"), ("T", "T: text previews (1.5)"),
                       ("C", "C: compaction only, nothing hidden")):
        x, c = arms[arm], arms[arm]["cost_over_R"]
        rows.append(f"{label} & {two(c['point'])} & {rci(c['ci95'])} & {one(x['turns'])} & {one(x['expand_only_turns'])} & "
                    f"{one(x['calls_per_turn'])} & {share(x['hidden'])} \\\\")
    (GEN / "table_s5a.tex").write_text(
        "\\begin{tabular}{lrrrrrr}\n\\toprule\nArm & Cost/R & 95\\% interval & Turns & Expand-only & Calls/turn & "
        "Hidden facts \\\\\n\\midrule\n" + "\n".join(rows) + "\n\\bottomrule\n\\end{tabular}\n", encoding="utf-8")


def _v5b(m) -> None:
    b = load("v5b/analysis.json")
    c = b["primary_cost_T_over_R"]
    m("SfiveBTasks", str(b["tasks"]))
    m("SfiveBRuns", str(sum(b["runs"].values())))
    m("SfiveBRunsPerArm", str(b["runs"]["T"]))
    m("SfiveBCost", two(c["point"]))
    m("SfiveBCostCI", rci(c["ci95"]))
    m("SfiveBVerdict", c["verdict"])
    m("SfiveBGates", f"{b['gates_passed']['R']}/{b['runs']['R']} and {b['gates_passed']['T']}/{b['runs']['T']}")
    m("SfiveBTurnsR", one(b["process"]["R"]["turns"]))
    m("SfiveBTurnsT", one(b["process"]["T"]["turns"]))
    m("SfiveBPattern", str(b["T_runs_with_the_v5a_pattern"]))


def _format(m, GEN: Path) -> None:
    f = load("v5b/format_count.json")
    cal = load("v5c/count_calibration.json")
    s = cal["summary"]
    t = f["totals"]
    m("SfiveFormatRuns", str(f["runs"]))
    m("SfiveFormatCalls", str(f["calls"]))
    labels = {"trimmed_string": "Line", "notice_object": "Inside", "body_object": "None", "full_string": "FullString"}
    for form, tag in labels.items():
        m(f"SfiveCounted{tag}", signed_pct(t[form] / t["full_object"] - 1))
    for form, tag in (("trimmed_string", "Line"), ("notice_object", "Inside")):
        m(f"SfiveBilled{tag}", signed_pct(s["format_v5b"][form]["billed_estimate_vs_full_object"], 0))
    m("SfiveCalRuns", str(sum(a["runs"] for a in cal["arms"].values())))
    m("SfiveCalTurns", str(sum(a["turns"] for a in cal["arms"].values())))
    for arm, tag in (("R (v5b)", "R"), ("T (v5b)", "T"), ("J (v5c)", "J")):
        x = s["arms"][arm]
        m(f"SfiveCalFactor{tag}", two(x["billed_per_counted_result_token"]))
        m(f"SfiveCalSlope{tag}", two(x["left_over_on_output"]["slope"]))
        m(f"SfiveCalRsq{tag}", two(x["left_over_on_output"]["r2"]))
    m("SfiveFirstTurnR", thousands(cal["arms"]["R (v5b)"]["first_turn_billed"]))
    m("SfiveFirstTurnJ", thousands(cal["arms"]["J (v5c)"]["first_turn_billed"]))
    rows = [("complete, as objects (R)", "---", "---"),
            ("trimmed, line after the object, as strings (T)", signed_pct(t["trimmed_string"] / t["full_object"] - 1),
             signed_pct(s["format_v5b"]["trimmed_string"]["billed_estimate_vs_full_object"], 0)),
            ("trimmed, notice inside the object (J)", signed_pct(t["notice_object"] / t["full_object"] - 1),
             signed_pct(s["format_v5b"]["notice_object"]["billed_estimate_vs_full_object"], 0)),
            ("trimmed, no notice", signed_pct(t["body_object"] / t["full_object"] - 1), ""),
            ("complete, as strings", signed_pct(t["full_string"] / t["full_object"] - 1), "")]
    (GEN / "table_s5format.tex").write_text(
        "\\begin{tabular}{lrr}\n\\toprule\nTool results reach the model & Counted & Billed, estimated \\\\\n\\midrule\n"
        + "\n".join(f"{a} & {b} & {c} \\\\" for a, b, c in rows) + "\n\\bottomrule\n\\end{tabular}\n", encoding="utf-8")


def _v5c(m, GEN: Path) -> None:
    c = load("v5c/analysis.json")
    A, B = c["A"], c["B"]
    m("SfiveCRuns", str(sum(int(v.split("/")[0]) for v in c["runs"].values())))
    m("SfiveCRunsA", c["runs"]["A"].split("/")[0])
    m("SfiveCRunsB", c["runs"]["B"].split("/")[0])
    mech = c["mechanism"]
    m("SfiveCMechanism", f"{mech['notice_inside']} of {mech['trimmed_objects']}")
    for key, tag in (("A1_cost_J_over_R_v5b", "AOne"), ("A2_cost_J_over_T_v5b", "ATwo"),
                     ("input_tokens_J_over_R_v5b", "AInputR"), ("input_tokens_J_over_T_v5b", "AInputT")):
        m(f"SfiveC{tag}", two(A[key]["point"]))
        m(f"SfiveC{tag}CI", rci(A[key]["ci95"]))
        m(f"SfiveC{tag}Verdict", A[key]["verdict"])
    for key, tag in (("B2_cost_J_over_T_v5a", "BTwoT"), ("B2_cost_J_over_R_v3d", "BTwoR"),
                     ("input_tokens_J_over_T_v5a", "BInputT")):
        m(f"SfiveC{tag}", two(B[key]["point"]))
        m(f"SfiveC{tag}CI", rci(B[key]["ci95"]))
        m(f"SfiveC{tag}Verdict", B[key]["verdict"])
    b1 = B["B1_hidden_J_minus_T_v5a"]
    m("SfiveCBOne", f"{b1['point']:.3f}")
    m("SfiveCBOneCI", f"[{b1['ci95'][0]:.3f}; {b1['ci95'][1]:.3f}]")
    m("SfiveCGates", f"{A['A3_gates_passed']['J']}/{c['runs']['A'].split('/')[1]}")
    pa, pb = A["process"], B["process"]
    m("SfiveCTurnsJ", two(pa['J']['turns']))
    m("SfiveCTurnsR", two(pa['R (v5b)']['turns']))
    m("SfiveCExpandJ", two(pa['J']['expand_calls']))
    m("SfiveCErrorsJ", two(pb['J']['expand_errors']))
    m("SfiveCErrorsT", two(pb['T (v5a)']['expand_errors']))
    m("SfiveCHardTurnsJ", one(pb["J"]["turns"]))
    m("SfiveCHardTurnsT", one(pb["T (v5a)"]["turns"]))
    rows = [
        ("A1 (primary)", "ordinary", "cost per run, J / R (v5b)", A["A1_cost_J_over_R_v5b"]),
        ("A2", "ordinary", "cost per run, J / T (v5b)", A["A2_cost_J_over_T_v5b"]),
        ("", "ordinary", "input tokens per run, J / T (v5b)", A["input_tokens_J_over_T_v5b"]),
        ("B2", "hard", "cost per run, J / T (v5a)", B["B2_cost_J_over_T_v5a"]),
        ("B2", "hard", "cost per run, J / R (v3d)", B["B2_cost_J_over_R_v3d"]),
        ("", "hard", "input tokens per run, J / T (v5a)", B["input_tokens_J_over_T_v5a"])]
    lines = [f"{a} & {t} & {d} & {two(x['point'])} & {rci(x['ci95'])} \\\\" for a, t, d, x in rows]
    lines.insert(2, f"A3 & ordinary & runs passing every gate, J (R, T) & "
                    f"{A['A3_gates_passed']['J']}/20 ({A['A3_gates_passed']['R (v5b)']}/20, {A['A3_gates_passed']['T (v5b)']}/20) & \\\\")
    lines.insert(4, f"B1 (co-primary) & hard & hidden facts reported, J $-$ T (v5a) & {b1['point']:.3f} & "
                    f"[{b1['ci95'][0]:.3f}; {b1['ci95'][1]:.3f}] \\\\")
    lines.append(f" & hard & \\texttt{{expand}} calls with a wrong call\\_id per run, J (T) & "
                 f"{two(pb['J']['expand_errors'])} ({two(pb['T (v5a)']['expand_errors'])}) & \\\\")
    (GEN / "table_s5c.tex").write_text(
        "\\begin{tabular}{lllrr}\n\\toprule\nMeasure & Tasks & What & Result & 95\\% interval \\\\\n\\midrule\n"
        + "\n".join(lines) + "\n\\bottomrule\n\\end{tabular}\n", encoding="utf-8")


def _cost(m, GEN: Path) -> None:
    d = load("v5c/input_decomposition.json")["arms"]
    order = ("R (v5b)", "T (v5b)", "J (v5c)", "R (v3, GPT)", "P (v3, GPT)")
    tag = {"R (v5b)": "R", "T (v5b)": "T", "J (v5c)": "J", "R (v3, GPT)": "GptR", "P (v3, GPT)": "GptP"}
    for arm in order:
        x = d[arm]
        m(f"SfiveShareResults{tag[arm]}", share(x["cost_share"]["tool_results"], 0))
        m(f"SfiveShareOutput{tag[arm]}", share(x["cost_share"]["output"], 0))
        m(f"SfiveOutputTokens{tag[arm]}", thousands(x["tokens_per_run"]["output"]))
        m(f"SfiveResultTokens{tag[arm]}", thousands(x["tokens_per_run"]["tool_results"]))
        assert x["tokens_per_run"]["unexplained_input"] == 0
    m("SfiveOutputTimes", one(d["R (v5b)"]["tokens_per_run"]["output"] / d["R (v3, GPT)"]["tokens_per_run"]["output"]))
    # what the notice inside saves on the results (billed estimate, Table s5format) times their share of the cost
    inside = load("v5c/count_calibration.json")["summary"]["format_v5b"]["notice_object"]["billed_estimate_vs_full_object"]
    m("SfiveSavingInside", share(-inside * d["R (v5b)"]["cost_share"]["tool_results"]))
    o = load("v5c/cost_structure.json")["ordinary"]["ratios"]["J (v5c) / R (v5b)"]["output"]
    m("SfiveOutputJR", two(o["point"]))
    m("SfiveOutputJRCI", rci(o["ci95"]))
    q = load("v3/quality.json")["process"]["C4"]["P"]["cost_relative_to_R"]
    m("SfiveGPTOrdinaryCost", two(q))
    rows = []
    names = [("fixed_prompt", "fixed prompt (system, tools, task)"), ("tool_results", "tool results"),
             (("model_turns_sent_back", "function_calls"), "the model's own turns and calls, sent back"),
             ("output", "output")]
    for key, label in names:
        cells = []
        for arm in order:
            cs = d[arm]["cost_share"]
            v = sum(cs[k] for k in key) if isinstance(key, tuple) else cs[key]
            cells.append(share(v, 1))
        rows.append(f"{label} & " + " & ".join(cells) + " \\\\")
    rows.append("output tokens per run & " + " & ".join(thousands(d[a]["tokens_per_run"]["output"]) for a in order) + " \\\\")
    rows.append("tool-result tokens sent per run & " + " & ".join(thousands(d[a]["tokens_per_run"]["tool_results"]) for a in order) + " \\\\")
    (GEN / "table_s5cost.tex").write_text(
        "\\begin{tabular}{lrrrrr}\n\\toprule\n & \\multicolumn{3}{c}{\\texttt{\\SfiveModel}} & "
        "\\multicolumn{2}{c}{\\texttt{\\SfiveGPTModel}} \\\\\n\\cmidrule(lr){2-4}\\cmidrule(lr){5-6}\n"
        "Share of the cost & R (v5b) & T (v5b) & J (v5c) & R (v3) & P (v3) \\\\\n\\midrule\n"
        + "\n".join(rows) + "\n\\bottomrule\n\\end{tabular}\n", encoding="utf-8")


def _generous(m) -> None:
    g = load("v5c/generous_expand.json")
    cs = load("v5c/cost_structure.json")["hard"]["arms"]
    for arm, tag in (("P2 (v3d)", "Ptwo"), ("T (v5a)", "T"), ("J (v5c)", "J")):
        x = g[arm]
        m(f"SfiveGenExpandOnly{tag}", one(x["expand_only_turns"]))
        m(f"SfiveGenGoneCall{tag}", one(x["call"]["turns_gone"]))
        m(f"SfiveGenGoneTool{tag}", one(x["tool"]["turns_gone"]))
        m(f"SfiveGenInputTool{tag}", share(x["tool"]["input_share_gone"]))
    gem = [g[a]["tool"]["input_share_gone"] for a in ("P2 (v3d)", "T (v5a)", "J (v5c)")]
    m("SfiveGenInputMin", share(min(gem)))
    m("SfiveGenInputMax", share(max(gem)))
    inputs = [1 - cs[a]["output_share_of_cost"] for a in ("T (v5a)", "J (v5c)")]
    m("SfiveHardInputShareMin", share(min(inputs), 0))
    m("SfiveHardInputShareMax", share(max(inputs), 0))
