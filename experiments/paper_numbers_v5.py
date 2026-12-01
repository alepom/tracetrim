#!/usr/bin/env python3
"""The numbers and tables of Study 5 (version 5 of the paper), from results/v5, results/v5a, results/v5b, results/v5c.

  .venv/bin/python -m experiments.paper_numbers      # calls macros() below, writes paper/generated/*.tex

Study 5 asks why the projection cost more with `gemini-3.8-flash` (Part D) and whether a change fixes it: three
frozen protocols (v5a, v5b, v5c), scored by scripts, and analyses at no cost (the process of the runs, the format of a
trimmed result counted and checked against billing, where the cost goes, a replay of a more generous `expand`).
Every figure is a macro defined here (prefix `Sfive`); costs reach the paper only as ratios and shares.

Precision: the ratios and intervals of the frozen analyses are stored with three decimals, and are written with
three, as the protocols state them, so that nothing is rounded twice. The analyses at no cost store unrounded
values; shares and means are rounded once, here, half up.
"""
from __future__ import annotations

import json
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from .paths import ROOT

R = ROOT / "results"


def load(rel: str) -> dict:
    return json.loads((R / rel).read_text(encoding="utf-8"))


def _q(x: float, nd: int) -> str:
    """Rounded half up as a reader would (0.945 -> 0.95), not as binary floats do."""
    return str(Decimal(repr(x)).quantize(Decimal(1).scaleb(-nd), ROUND_HALF_UP))


def one(x: float) -> str:
    return _q(x, 1)


def two(x: float) -> str:
    return _q(x, 2)


def three(x: float) -> str:
    """A ratio of a frozen analysis, as stored (three decimals)."""
    return f"{x:.3f}"


def rci(c) -> str:
    """An interval of a frozen analysis, as stored."""
    return f"[{three(c[0])}; {three(c[1])}]"


def share(x: float, nd: int = 1) -> str:
    return "100\\%" if x == 1 else f"{_q(100 * x, nd)}\\%"


def signed_pct(x: float, nd: int = 1) -> str:
    v = _q(100 * abs(x), nd)
    if float(v) == 0:
        return f"{v}\\%"
    return f"{'+' if x > 0 else '$-$'}{v}\\%"


def thousands(n: float) -> str:
    return f"{int(Decimal(repr(n)).quantize(Decimal(1), ROUND_HALF_UP)):,}".replace(",", "{,}")


def macros(m, GEN: Path) -> None:
    need = ["v5/process_profile.json", "v5/phase0.json", "v5a/analysis.json", "v5b/analysis.json",
            "v5b/format_count.json", "v5c/analysis.json", "v5c/count_calibration.json", "v5c/langchain_format.json",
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
    for key, name in (("expand_calls", "Expand"), ("calls_per_turn", "CallsPerTurn"), ("expand_only_turns", "ExpandOnly"),
                      ("fields_per_expand", "Fields")):
        vals = sorted(v[key] for v in gpt)
        m(f"SfiveGPT{name}Min", one(vals[0]))
        m(f"SfiveGPT{name}Max", one(vals[-1]))
    for arm, tag in (("P1 (v3d)", "Pone"), ("P2 (v3d)", "Ptwo")):
        g = gem[arm]
        m(f"SfiveGemCallsPerTurn{tag}", one(g["calls_per_turn"]))
        m(f"SfiveGemExpandOnly{tag}", one(g["expand_only_turns"]))
        m(f"SfiveGemFields{tag}", one(g["fields_per_expand"]))
        e = g["trimmed_results_expanded_all"]
        m(f"SfiveGemExpanded{tag}", share(e[0] / e[1], 0))
    one_call = gem["P2 (v3d)"]["expand_only_turns_with_one_call"]
    m("SfiveGemOneCall", f"{one_call[0]} of {one_call[1]}")
    tools = gem["P2 (v3d)"]["trimmed_results_expanded"]
    m("SfiveGemExpandedMaxTool", share(max(a / b for a, b in tools.values() if b), 0))
    shares = sorted(v["trimmed_results_expanded_all"][0] / v["trimmed_results_expanded_all"][1] for v in gpt)
    m("SfiveGPTExpandedMin", share(shares[0], 0))
    m("SfiveGPTExpandedMax", share(shares[-1], 0))
    ph = load("v5/phase0.json")
    trimmed = sum(v["trimmed"] for v in ph["per_tool"].values())
    expanded = sum(v["expanded"] for v in ph["per_tool"].values())
    m("SfivePhaseLearn", str(ph["learn_runs"]))
    m("SfivePhaseRuns", str(sum(1 for r in ph["runs"] if r["phase"] != "learn")))
    m("SfivePhaseOff", str(sum(1 for r in ph["runs"] if r["tools_off"])))
    m("SfivePhaseTrimmed", str(trimmed))
    m("SfivePhaseExpanded", str(expanded))
    m("SfivePhaseRequests", str(ph["checks"]["expand_replayed"]))
    m("SfivePhaseShare", share(expanded / trimmed))
    m("SfivePhaseRequestShare", share(ph["checks"]["expand_replayed"] / trimmed, 0))


def _v5a(m, GEN: Path) -> None:
    a = load("v5a/analysis.json")
    arms = a["arms"]
    r = a["R (v3d)"]
    m("SfiveARuns", str(sum(a["runs"].values())))
    m("SfiveARunsPerArm", str(a["runs"]["T"]))
    for arm, tag in (("S", "S"), ("T", "T"), ("C", "C"), ("P2 (v3d)", "Ptwo")):
        c = arms[arm]["cost_over_R"]
        m(f"SfiveACost{tag}", three(c["point"]))
        m(f"SfiveACost{tag}CI", rci(c["ci95"]))
        m(f"SfiveATurns{tag}", one(arms[arm]["turns"]))
        m(f"SfiveAExpandOnly{tag}", one(arms[arm]["expand_only_turns"]))
        m(f"SfiveACallsPerTurn{tag}", one(arms[arm]["calls_per_turn"]))
    m("SfiveACVerdict", arms["C"]["cost_over_R"]["verdict"])
    m("SfiveATurnsR", one(r["turns"]))
    m("SfiveACallsPerTurnR", one(r["calls_per_turn"]))
    assert all(arms[x]["hidden"] == 1.0 for x in arms) and r["hidden"] == 1.0
    for arm in ("S", "T", "C"):
        assert arms[arm]["hidden_minus_P2"]["point"] == 0 and arms[arm]["hidden_minus_P2"]["ci95"] == [0.0, 0.0]
    rows = [f"R (v3d), complete outputs & 1 & & {one(r['turns'])} & 0.0 & {one(r['calls_per_turn'])} & \\\\"]
    for arm, label in (("P2 (v3d)", "P2 (v3d), the projection of Part~D"),
                       ("S", "S: P2 and a text to group calls"), ("T", "T: P2 and text previews (1.5)"),
                       ("C", "C: compaction only, nothing hidden")):
        x, c = arms[arm], arms[arm]["cost_over_R"]
        co = (f"{x['hidden_minus_P2']['point']:.3f} [{x['hidden_minus_P2']['ci95'][0]:.3f}; "
              f"{x['hidden_minus_P2']['ci95'][1]:.3f}]") if "hidden_minus_P2" in x else ""
        rows.append(f"{label} & {three(c['point'])} & {rci(c['ci95'])} & {one(x['turns'])} & {one(x['expand_only_turns'])} & "
                    f"{one(x['calls_per_turn'])} & {co} \\\\")
    (GEN / "table_s5a.tex").write_text(
        "\\setlength{\\tabcolsep}{4pt}\\begin{tabular}{lrrrrrr}\n\\toprule\nArm & Cost/R & 95\\% interval & Turns & "
        "Expand-only & Calls/turn & Hidden facts, minus P2 \\\\\n\\midrule\n" + "\n".join(rows) + "\n\\bottomrule\n\\end{tabular}\n", encoding="utf-8")


def _v5b(m) -> None:
    b = load("v5b/analysis.json")
    c = b["primary_cost_T_over_R"]
    m("SfiveBTasks", str(b["tasks"]))
    m("SfiveBRuns", str(sum(b["runs"].values())))
    m("SfiveBRunsPerArm", str(b["runs"]["T"]))
    m("SfiveBCost", three(c["point"]))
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
    fv = s["format_v5b"]
    m("SfiveFormatRuns", str(f["runs"]))
    m("SfiveFormatCalls", str(f["calls"]))
    for form, tag in (("trimmed_string", "Line"), ("notice_object", "Inside"), ("body_object", "None"),
                      ("full_string", "FullString")):
        m(f"SfiveCounted{tag}", signed_pct(fv["counted"][form]))
    for form, tag in (("trimmed_string", "Line"), ("notice_object", "Inside")):
        m(f"SfiveBilled{tag}", signed_pct(fv["billed_assumption"][form], 0))
        m(f"SfiveBilledJoint{tag}", signed_pct(fv["billed_joint_fit"][form], 0))
    objects = [s["arms"][arm][k] if k != "joint" else s["arms"][arm]["joint_fit"]["factor"]
               for arm in ("R (v5b)", "J (v5c)") for k in ("billed_per_counted_result_token", "joint")]
    m("SfiveUndercountMin", share(min(objects) - 1, 0))
    m("SfiveUndercountMax", share(max(objects) - 1, 0))
    m("SfiveNoticePoints", one(100 * (fv["counted"]["notice_object"] - fv["counted"]["body_object"])))
    m("SfiveCalRuns", str(sum(a["runs"] for a in cal["arms"].values())))
    m("SfiveCalTurns", str(sum(a["turns_with_calls"] for a in s["arms"].values())))
    for arm, tag in (("R (v5b)", "R"), ("T (v5b)", "T"), ("J (v5c)", "J")):
        x = s["arms"][arm]
        m(f"SfiveCalFactor{tag}", two(x["billed_per_counted_result_token"]))
        m(f"SfiveCalFactor{tag}CI", f"[{two(x['ci95'][0])}; {two(x['ci95'][1])}]")
        m(f"SfiveCalJoint{tag}", two(x["joint_fit"]["factor"]))
        m(f"SfiveCalJointOutput{tag}", two(x["joint_fit"]["output"]))
    sens = s["sensitivity"]
    lo, hi = min(sens, key=float), max(sens, key=float)
    m("SfiveSensBetaMax", one(float(hi)))
    m("SfiveSensInsideAtZero", signed_pct(sens[lo]["notice_object"], 0))
    m("SfiveSensInsideAtMax", signed_pct(sens[hi]["notice_object"], 0))
    line = sorted(v["trimmed_string"] for v in sens.values())
    m("SfiveSensLineMin", signed_pct(line[0], 0))
    m("SfiveSensLineMax", signed_pct(line[-1], 0))
    lc = load("v5c/langchain_format.json")
    assert [lc["forms"][k]["sent_as"] for k in ("complete_object", "trimmed_with_line", "notice_inside")] == [
        "structured object", "string under 'output'", "structured object"]
    m("SfiveLangchainVersion", lc["version"])
    m("SfiveFirstTurnR", thousands(cal["arms"]["R (v5b)"]["first_turn_billed"]))
    m("SfiveFirstTurnJ", thousands(cal["arms"]["J (v5c)"]["first_turn_billed"]))
    rows = [("complete, as objects (sent by R)", "---", "---", "---"),
            ("trimmed, line after the object, as strings (T)", signed_pct(fv["counted"]["trimmed_string"]),
             signed_pct(fv["billed_assumption"]["trimmed_string"], 0), signed_pct(fv["billed_joint_fit"]["trimmed_string"], 0)),
            ("trimmed, notice inside the object (J)", signed_pct(fv["counted"]["notice_object"]),
             signed_pct(fv["billed_assumption"]["notice_object"], 0), signed_pct(fv["billed_joint_fit"]["notice_object"], 0)),
            ("trimmed, no notice (sent by no arm)", signed_pct(fv["counted"]["body_object"]), "", ""),
            ("complete, as strings (sent by no arm)", signed_pct(fv["counted"]["full_string"]), "", "")]
    (GEN / "table_s5format.tex").write_text(
        "\\begin{tabular}{lrrr}\n\\toprule\n & & \\multicolumn{2}{c}{Billed, estimated} \\\\\n\\cmidrule(lr){3-4}\n"
        "Tool results reach the model & Counted & Assumption & Joint fit \\\\\n\\midrule\n"
        + "\n".join(f"{a} & {b} & {c} & {d} \\\\" for a, b, c, d in rows) + "\n\\bottomrule\n\\end{tabular}\n",
        encoding="utf-8")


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
        m(f"SfiveC{tag}", three(A[key]["point"]))
        m(f"SfiveC{tag}CI", rci(A[key]["ci95"]))
        m(f"SfiveC{tag}Verdict", A[key]["verdict"])
    for key, tag in (("B2_cost_J_over_T_v5a", "BTwoT"), ("B2_cost_J_over_R_v3d", "BTwoR"),
                     ("input_tokens_J_over_T_v5a", "BInputT")):
        m(f"SfiveC{tag}", three(B[key]["point"]))
        m(f"SfiveC{tag}CI", rci(B[key]["ci95"]))
        m(f"SfiveC{tag}Verdict", B[key]["verdict"])
    b1 = B["B1_hidden_J_minus_T_v5a"]
    m("SfiveCBOne", f"{b1['point']:.3f}")
    m("SfiveCBOneCI", f"[{b1['ci95'][0]:.3f}; {b1['ci95'][1]:.3f}]")
    m("SfiveCGates", f"{A['A3_gates_passed']['J']}/{c['runs']['A'].split('/')[1]}")
    pa, pb = A["process"], B["process"]
    m("SfiveCTurnsJ", one(pa["J"]["turns"]))
    m("SfiveCTurnsR", one(pa["R (v5b)"]["turns"]))
    m("SfiveCExpandJ", two(pa["J"]["expand_calls"]))
    m("SfiveCErrorsJ", two(pb["J"]["expand_errors"]))
    m("SfiveCErrorsT", two(pb["T (v5a)"]["expand_errors"]))
    n = c["runs"]["A"].split("/")[1]
    g = A["A3_gates_passed"]
    rows = [
        ("A1 (primary)", "ordinary", "cost per run, J / R (v5b)", A["A1_cost_J_over_R_v5b"]),
        ("A2 (secondary)", "ordinary", "cost per run, J / T (v5b)", A["A2_cost_J_over_T_v5b"]),
        ("A3 (quality)", "ordinary", f"runs passing every gate: J; R; T (of {n} each)", f"{g['J']}; {g['R (v5b)']}; {g['T (v5b)']}"),
        ("descriptive", "ordinary", "input tokens per run, J / T (v5b)", A["input_tokens_J_over_T_v5b"]),
        ("B1 (co-primary)", "hard", "hidden facts reported, J $-$ T (v5a)", "B1"),
        ("B2 (secondary)", "hard", "cost per run, J / T (v5a)", B["B2_cost_J_over_T_v5a"]),
        ("B2 (secondary)", "hard", "cost per run, J / R (v3d)", B["B2_cost_J_over_R_v3d"]),
        ("descriptive", "hard", "input tokens per run, J / T (v5a)", B["input_tokens_J_over_T_v5a"]),
        ("descriptive", "hard", "\\texttt{expand} calls with a wrong call\\_id per run: J; T (v5a)",
         f"{two(pb['J']['expand_errors'])}; {two(pb['T (v5a)']['expand_errors'])}")]
    lines = []
    for label, tasks, what, x in rows:
        if x == "B1":
            lines.append(f"{label} & {tasks} & {what} & {b1['point']:.3f} & [{b1['ci95'][0]:.3f}; {b1['ci95'][1]:.3f}] \\\\")
        elif isinstance(x, str):
            lines.append(f"{label} & {tasks} & {what} & {x} & \\\\")
        else:
            lines.append(f"{label} & {tasks} & {what} & {three(x['point'])} & {rci(x['ci95'])} \\\\")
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
    m("SfiveOutputTimes", one(d["R (v5b)"]["tokens_per_run"]["output"] / d["R (v3, GPT)"]["tokens_per_run"]["output"]))
    m("SfiveTextSentT", share(1 - d["T (v5b)"]["results_text_sent_over_original"], 0))
    m("SfiveOutputRepDiffR", share(d["R (v5b)"]["output_repetition_difference"], 0))
    m("SfiveOutputRepDiffCostR", share(d["R (v5b)"]["output_repetition_difference"] * d["R (v5b)"]["cost_share"]["output"], 0))
    jr = {k: d["J (v5c)"]["tokens_per_run"][k] - d["R (v5b)"]["tokens_per_run"][k]
          for k in ("fixed_prompt", "tool_results", "model_turns_sent_back")}
    m("SfiveJMinusRFixed", thousands(jr["fixed_prompt"]))
    m("SfiveJMinusRResults", thousands(jr["tool_results"]))
    m("SfiveJMinusRTurns", thousands(jr["model_turns_sent_back"]))
    inside = load("v5c/count_calibration.json")["summary"]["format_v5b"]["billed_assumption"]["notice_object"]
    m("SfiveSavingInside", share(-inside * d["R (v5b)"]["cost_share"]["tool_results"]))
    q = load("v3/quality.json")["process"]["C4"]["P"]["cost_relative_to_R"]
    m("SfiveGPTOrdinaryCost", two(q))
    cs = load("v5c/cost_structure.json")["ordinary"]["ratios"]
    tr = cs["T (v5b) / R (v5b)"]["input"]
    m("SfiveInputTR", three(tr["point"]))
    m("SfiveInputTRCI", rci(tr["ci95"]))
    o = cs["J (v5c) / R (v5b)"]["output"]
    m("SfiveOutputJR", three(o["point"]))
    m("SfiveOutputJRCI", rci(o["ci95"]))
    hard = load("v5c/cost_structure.json")["hard"]["arms"]
    m("SfiveHardInputShareT", share(1 - hard["T (v5a)"]["output_share_of_cost"], 0))
    m("SfiveHardInputShareJ", share(1 - hard["J (v5c)"]["output_share_of_cost"], 0))
    rows = []
    for key, label in (("fixed_prompt", "fixed prompt (system, tool declarations, task)"),
                       ("tool_results", "tool results"),
                       ("model_turns_sent_back", "the model's own turns (calls included), sent back"),
                       ("output", "output")):
        rows.append(f"{label} & " + " & ".join(share(d[a]["cost_share"][key]) for a in order) + " \\\\")
    rows.append("output tokens per run & " + " & ".join(thousands(d[a]["tokens_per_run"]["output"]) for a in order) + " \\\\")
    rows.append("tool-result tokens sent per run & " + " & ".join(thousands(d[a]["tokens_per_run"]["tool_results"]) for a in order) + " \\\\")
    (GEN / "table_s5cost.tex").write_text(
        "\\begin{tabular}{lrrrrr}\n\\toprule\n & \\multicolumn{3}{c}{\\texttt{\\SfiveModel}} & "
        "\\multicolumn{2}{c}{\\texttt{\\SfiveGPTModel}} \\\\\n\\cmidrule(lr){2-4}\\cmidrule(lr){5-6}\n"
        "Share of the cost & R (v5b) & T (v5b) & J (v5c) & R (v3) & P (v3) \\\\\n\\midrule\n"
        + "\n".join(rows) + "\n\\bottomrule\n\\end{tabular}\n", encoding="utf-8")


def _generous(m) -> None:
    g = load("v5c/generous_expand.json")
    for arm, tag in (("P2 (v3d)", "Ptwo"), ("T (v5a)", "T"), ("J (v5c)", "J")):
        x = g[arm]
        m(f"SfiveGenExpandOnly{tag}", one(x["expand_only_turns"]))
        m(f"SfiveGenGoneCall{tag}", one(x["call"]["turns_gone"]))
        m(f"SfiveGenGoneTool{tag}", one(x["tool"]["turns_gone"]))
        m(f"SfiveGenCostTool{tag}", share(x["tool"]["cost_share_gone"]))
    # what the projection would still cost over complete outputs if that share vanished, at the measured ratios
    a5, c5 = load("v5a/analysis.json")["arms"], load("v5c/analysis.json")["B"]
    over = {"P2 (v3d)": a5["P2 (v3d)"]["cost_over_R"]["point"], "T (v5a)": a5["T"]["cost_over_R"]["point"],
            "J (v5c)": c5["B2_cost_J_over_R_v3d"]["point"]}
    after = sorted(over[k] * (1 - g[k]["tool"]["cost_share_gone"]) for k in over)
    m("SfiveGenAfterMin", two(after[0]))
    m("SfiveGenAfterMax", two(after[-1]))
    costs = [g[a]["tool"]["cost_share_gone"] for a in ("P2 (v3d)", "T (v5a)", "J (v5c)")]
    m("SfiveGenCostMin", share(min(costs)))
    m("SfiveGenCostMax", share(max(costs)))
