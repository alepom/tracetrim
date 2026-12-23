#!/usr/bin/env python3
"""The numbers and tables of Study 7 (version 7 of the paper), from results/v7a, v9a, v9b and v10a.

  .venv/bin/python -m experiments.paper_numbers      # calls macros() below, writes paper/generated/*.tex

Study 7 is live: four frozen protocols (v7a, v9a, v9b, v10a) on version 1.9 of the library. It asks when trimming pays,
with which models and on which tasks, and whether automatic mode can tell by itself. Every figure is a macro defined
here (prefix `Ssev`). Ratios and intervals are written as the analyses stored them, to three decimals.
"""
from __future__ import annotations

from pathlib import Path

from .paper_numbers_v6 import _q, load, share
from .paper_numbers_v6 import num as _num

HYDROGEN, HELIUM = "gemini-4-hydrogen", "gemini-helium"
NAMES = {"gpt": "gpt-5.6-terra", "flash": "gemini-3.8-flash", "hydrogen": HYDROGEN, "helium": HELIUM}


def num(x: float) -> str:
    return _num(int(_q(x, 0)))                      # means: rounded, not cut


def f3(x: float) -> str:
    return f"{x:.3f}"


def ci(r: dict) -> str:
    return f"[{r['ci95'][0]:.3f}; {r['ci95'][1]:.3f}]"


def macros(m, GEN: Path) -> None:
    need = ["v7a/analysis.json", "v7a/prediction.json", "v9a/part_a.json", "v9a/part_b.json", "v9a/part_c.json",
            "v9a/closing_call.json", "v9b/closing.json", "v9b/retry.json", "v10a/flash.json", "v10a/hydrogen.json",
            "v10a/shares.json"]
    if not all((Path(__file__).resolve().parent.parent / "results" / n).exists() for n in need):
        return

    def pair(name, r):
        m(f"Ssev{name}", f3(r["point"]))
        m(f"Ssev{name}CI", ci(r))

    m("SsevHydrogen", HYDROGEN)
    m("SsevHelium", HELIUM)
    a7, p7 = load("v7a/analysis.json")["models"], load("v7a/prediction.json")["models"]
    a, b, c = (load(f"v9a/part_{x}.json") for x in "abc")
    closing, retry, call = load("v9b/closing.json"), load("v9b/retry.json"), load("v9a/closing_call.json")
    ci_runs, extra = {k: load(f"v10a/{k}.json") for k in ("flash", "hydrogen")}, load("v10a/shares.json")

    # ---- v7a: two more models on the ordinary billing tasks
    for tag, name in (("Hyd", HYDROGEN), ("Hel", HELIUM)):
        x, y = a7[name], p7[name]
        pair(f"More{tag}", x["primary_cost_T_over_R"])
        m(f"SsevMore{tag}Share", share(y["cost_share"]["tool_results"], 0))
        m(f"SsevMore{tag}Predicted", f3(y["predicted_cost_T_over_R"]))
        m(f"SsevMore{tag}TurnsR", _q(x["process"]["R"]["turns"], 1))
        m(f"SsevMore{tag}TurnsT", _q(x["process"]["T"]["turns"], 1))
        m(f"SsevMore{tag}Expand", _q(x["process"]["T"]["expand_calls"], 1))
        assert x["gates_passed"]["T"] == x["runs"]["T"] and x["primary_cost_T_over_R"]["verdict"] == "T costs more"
    asked = load("v19/asked_back.json")                 # "more than half of the names", in the text
    assert "0.577" in str(asked) and "0.552" in str(asked)
    assert a7[HYDROGEN]["prediction"]["holds"] and not a7[HELIUM]["prediction"]["holds"]

    # ---- v9a, part A: the values of hidden fields on the line
    pair("Values", a["primary_cost_V_over_T"])
    m("SsevValuesPairs", str(a["primary_cost_V_over_T"]["pairs"]))
    m("SsevValuesRuns", str(sum(r["runs"] for r in a["rows"].values())))
    for tag, row in (("Hard", "flash hard"), ("Flash", "flash ordinary"), ("Hyd", "hydrogen"), ("Hel", "helium")):
        r = a["rows"][row]
        pair(f"Values{tag}", r["V_over_T"])
        pair(f"Values{tag}R", r["V_over_R"])
        m(f"SsevValues{tag}ExpandT", _q(r["T"]["expand"], 1))
        m(f"SsevValues{tag}ExpandV", _q(r["V"]["expand"], 1))
    m("SsevValuesHelTurnsT", _q(a["rows"]["helium"]["T"]["turns"], 1))
    m("SsevValuesHelTurnsV", _q(a["rows"]["helium"]["V"]["turns"], 1))
    pair("Again", a["new_T_over_v5b_T"])
    m("SsevAgainRuns", str(a["new_T_over_v5b_T"]["pairs"]))
    assert a["on_by_default"] and a["quality_holds"]

    # ---- v9a, part B, and v9b, part F: automatic mode in long sequences
    gpt, flash = b["sequences"]["gpt"], b["sequences"]["flash"]
    m("SsevAutoRunsGpt", str(gpt["runs"]))
    m("SsevAutoRunsFlash", str(flash["runs"]))
    for tag, x in (("Bill", gpt["C4"]), ("Ci", gpt["C5"]), ("Hard", flash["C4b"])):
        m(f"SsevAuto{tag}", f3(x["cost_over_R_after_learning"]))
        m(f"SsevAuto{tag}N", str(x["runs_after_learning"]))
        m(f"SsevAuto{tag}Trimmed", str(round(x["with_a_trimmed_result"] * x["runs_after_learning"])))
    m("SsevAutoFacts", share(flash["C4b"]["facts"], 1))
    m("SsevAutoPromoted", str(len(gpt["promotions"])))
    assert not gpt["brake_events"] and all(x["runs_asking_after"] == 0 for x in gpt["promotions"])
    assert flash["C4b"]["expand"] == 0 and gpt["C4"]["gates"] == gpt["C5"]["gates"] == 1
    stops = flash["brake_events"]
    assert {e["after_run"] for e in stops} == {stops[0]["after_run"]} and all(e["reason"] == "billed" for e in stops)
    m("SsevBrakeStop", str(stops[0]["after_run"]))
    assert len(stops) == 3                                  # "the three trimmed tools", in the text
    m("SsevBrakeRatio", f"{stops[0]['last']['input_ratio']:.2f}")
    again = [e for e in retry["brake_events"] if e["to"] == "trial"]
    second = [e for e in retry["brake_events"] if e["to"] == "paused"]
    m("SsevRetryRuns", str(retry["runs"]))
    m("SsevRetryFrom", str(again[0]["after_run"] + 1))
    m("SsevRetryTrimmedRuns", str(second[0]["after_run"] - again[0]["after_run"]))
    m("SsevRetryRatio", f"{second[0]['last']['input_ratio']:.2f}")
    m("SsevRetryPause", str(second[0]["pause"]))
    m("SsevRetryCost", f3(retry["cost_over_R"]["trimmed"]))

    # ---- v9a, part C, and v9b, part E: a real server behind the proxy, and the closing call
    pub, aws = c["servers"]["pubmed"], c["servers"]["aws"]
    assert not aws["rule"]["tools"]
    m("SsevServerLearning", str(pub["rule"]["complete_runs"]))
    m("SsevServerTasks", str(pub["T_over_R"]["pairs"]))
    m("SsevServerRemoved", share(pub["rule"]["removed_share"], 0))
    m("SsevServerLighter", share(1 - pub["T"]["result_tokens"] / pub["R"]["result_tokens"], 0))
    pair("Server", pub["T_over_R"])
    m("SsevClosingShare", share(call["share_of_the_run_that_closing_costs"], 0))
    pair("Closing", closing["primary_T_over_T_always"])
    pair("ClosingR", closing["T_over_R"])
    m("SsevClosingRuns", str(sum(len(x["T"]) for x in closing["by_task"].values())))
    m("SsevClosingAsked", str(sum(sum(x["closed"]) for x in closing["by_task"].values())))
    m("SsevClosingFacts", share(closing["arms"]["T"]["facts"], 1))
    assert closing["on_by_default"]

    # ---- v10a: the CI triage tasks with two Gemini models
    for tag, k in (("Flash", "flash"), ("Hyd", "hydrogen")):
        x, arms = ci_runs[k], ci_runs[k]["arms"]
        pair(f"Ci{tag}", x["primary_cost_A_over_R"])
        m(f"SsevCi{tag}Saving", share(1 - x["primary_cost_A_over_R"]["point"], 0))
        m(f"SsevCi{tag}Learning", f3(x["with_the_learning_runs"]))
        m(f"SsevCi{tag}Cut", share(1 - x["primary_cost_A_over_R"]["point"], 1))
        m(f"SsevCi{tag}CutAll", share(1 - x["with_the_learning_runs"], 1))
        m(f"SsevCi{tag}Runs", str(sum(x["runs"].values())))
        for arm in "RA":
            m(f"SsevCi{tag}Turns{arm}", _q(arms[arm]["turns"], 1))
            m(f"SsevCi{tag}Input{arm}", num(arms[arm]["input"]))
        m(f"SsevCi{tag}InputCut", share(1 - arms["A"]["input"] / arms["R"]["input"], 0))
        m(f"SsevCi{tag}Expand", _q(arms["A"]["expand"], 1))
        full = {arm: extra["cache"][f"{k} {arm}"]["paid_in_full"] for arm in "RA"}
        m(f"SsevCi{tag}FullCut", share(1 - full["A"] / full["R"], 0))
        assert x["verdict"] == "saves" and x["quality_holds"] and all(arms[z]["gates"] == 1 for z in "RLA")
        assert not any(x["brake_events"].values())
    pair("CiFirst", ci_runs["flash"]["first_repetition"])
    short, long = (extra["cache"]["flash A"][f"missed_after_a_{z}_request"] for z in ("short", "long"))
    m("SsevCacheShortMissed", str(short[0]))
    m("SsevCacheShort", str(short[1]))
    m("SsevCacheLongMissed", {0: "none"}.get(long[0], str(long[0])))
    m("SsevCacheLong", str(long[1]))
    m("SsevCiRuns", str(sum(sum(x["runs"].values()) for x in ci_runs.values())))
    m("SsevRuns", str(sum(sum(x["runs"].values()) for x in a7.values()) + sum(r["runs"] for r in a["rows"].values())
                      + a["new_T_over_v5b_T"]["pairs"] + gpt["runs"] + flash["runs"]
                      + pub["rule"]["complete_runs"] + 2 * pub["T_over_R"]["pairs"] + aws["rule"]["complete_runs"]
                      + sum(len(x["T"]) for x in closing["by_task"].values()) + closing["T_over_R"]["pairs"] + retry["runs"]
                      + sum(sum(x["runs"].values()) for x in ci_runs.values())))

    # ---- what the review of version 7 asked for (results/v10a/shares.json, "context")
    x = extra["context"]
    m("SsevHardShareFlash", share(x["share_on_hard_billing"]["flash"], 0))
    m("SsevHardShareGpt", share(x["share_on_hard_billing"]["gpt"], 0))
    m("SsevFixedBillSeq", f3(x["fixed_as_the_sequence"]["C4"]["ratio"]))
    m("SsevFixedCiSeq", f3(x["fixed_as_the_sequence"]["C5"]["ratio"]))
    assert [x["fixed_as_the_sequence"][k]["runs"] for k in ("C4", "C5")] == [gpt[k]["runs_after_learning"] for k in ("C4", "C5")]
    pair("LearnFlash", x["learning_runs"]["flash"])
    pair("LearnHyd", x["learning_runs"]["hydrogen"])
    sent = ci_runs["flash"]["arms"]
    m("SsevSentL", _q(sent["L"]["tokens_sent"], 2))
    m("SsevSentA", _q(sent["A"]["tokens_sent"], 2))
    m("SsevHardTrimmedCost", f3(x["flash_sequence_after_learning"]["trimmed"]["cost_over_R"]))
    m("SsevHardWholeCost", f3(x["flash_sequence_after_learning"]["whole"]["cost_over_R"]))
    m("SsevHardWholeN", str(x["flash_sequence_after_learning"]["whole"]["runs"]))
    assert x["flash_sequence_after_learning"]["trimmed"]["runs"] == 10
    pair("ValuesOrd", x["values_on_ordinary_tasks"])
    lo, hi = sorted(x["share_on_the_real_server"].values())
    m("SsevServerShareMin", share(lo, 0))
    m("SsevServerShareMax", share(hi, 0))
    whole_short, whole_long = (extra["cache"]["flash R"][f"missed_after_a_{z}_request"] for z in ("short", "long"))
    assert whole_short[0] == 0
    m("SsevCacheWholeShort", str(whole_short[1]))
    m("SsevCacheWholeLongMissed", str(whole_long[0]))
    m("SsevCacheWholeLong", str(whole_long[1]))
    m("SsevClosingCut", share(1 - closing["primary_T_over_T_always"]["point"], 0))
    m("SsevServerShort", f"{pub['T_over_R']['point']:.2f}")

    # ---- promotion, replayed (results/v19/promotion_replay.json)
    promo = load("v19/promotion_replay.json")
    m("SsevPromo", str(sum(s["promoted_fields"] for s in promo["sequences"].values())))
    m("SsevPromoRequested", str(sum(s["requested_and_never_written"] for s in promo["sequences"].values())))
    m("SsevPromoFlash", share(promo["models"]["flash"]["off_over_on"] - 1, 0))
    m("SsevPromoGpt", share(promo["models"]["gpt"]["off_over_on"] - 1, 0))
    assert len(promo["sequences"]) == 5 and abs(promo["models"]["hydrogen"]["off_over_on"] - 1) < .001
    assert all(x["asked_again_over_on"] - x["off_over_on"] < .01 for x in promo["models"].values())       # "a small part of it"

    # ---- the table that puts models and tasks side by side
    fixed, rows = extra["gpt_fixed_projection"], extra["rows"]
    pair("FixedBill", fixed["C4"])
    pair("FixedCi", fixed["C5"])
    seq = "one sequence"
    lines = [("gpt", "C4", "fixed", fixed["C4"]), ("gpt", "C4", "automatic", (gpt["C4"]["cost_over_R_after_learning"], seq)),
             ("flash", "C4", "fixed", a["rows"]["flash ordinary"]["V_over_R"]),
             ("hydrogen", "C4", "fixed", a["rows"]["hydrogen"]["V_over_R"]),
             ("helium", "C4", "fixed", a["rows"]["helium"]["V_over_R"]), None,
             ("gpt", "C5", "fixed", fixed["C5"]), ("gpt", "C5", "automatic", (gpt["C5"]["cost_over_R_after_learning"], seq)),
             ("flash", "C5", "automatic", ci_runs["flash"]["primary_cost_A_over_R"]),
             ("hydrogen", "C5", "automatic", ci_runs["hydrogen"]["primary_cost_A_over_R"])]
    out, seen = [], None
    for x in lines:
        if x is None:
            out.append("\\midrule")
            continue
        model, family, how, r = x
        s, first = rows[f"{model} {family}"], (model, family) != seen
        seen = (model, family)
        value, interval = (f3(r["point"]), ci(r)) if isinstance(r, dict) else (f3(r[0]), r[1])
        out.append(" & ".join([
            ("Billing" if family == "C4" else "CI triage") if first else "",
            f"\\texttt{{{NAMES[model]}}}" if first else "", share(s["tool_results"], 0) if first else "",
            share(s["output"], 0) if first else "", _q(s["turns"], 1) if first else "", how, value, interval]) + " \\\\")
    (GEN / "table_s7tasks.tex").write_text(
        "\\begin{tabular}{llrrrlrl}\n\\toprule\n & & \\multicolumn{2}{c}{Share of the cost} & & & \\multicolumn{2}{c}{Cost "
        "over complete outputs} \\\\\nTasks & Model & tool results & output & Turns & Projection & ratio & 95\\% interval "
        "\\\\\n\\midrule\n" + "\n".join(out) + "\n\\bottomrule\n\\end{tabular}\n", encoding="utf-8")
    shares = {k: v["tool_results"] for k, v in rows.items()}
    m("SsevShareBillMin", share(min(shares[f"{k} C4"] for k in ("flash", "hydrogen", "helium")), 0))
    m("SsevShareBillMax", share(max(shares[f"{k} C4"] for k in ("flash", "hydrogen", "helium")), 0))
    m("SsevShareCiMin", share(min(shares[f"{k} C5"] for k in ("flash", "hydrogen")), 0))
    m("SsevShareCiMax", share(max(shares[f"{k} C5"] for k in ("flash", "hydrogen")), 0))
    m("SsevShareCiFlash", share(shares["flash C5"], 0))
    m("SsevShareCiHyd", share(shares["hydrogen C5"], 0))
    m("SsevShareCiGpt", share(shares["gpt C5"], 0))
    # For the abstract, two decimals.
    bill = [a["rows"][k]["V_over_R"]["point"] for k in ("flash ordinary", "hydrogen", "helium")]
    m("SsevBillMinShort", f"{min(bill):.2f}")
    m("SsevBillMaxShort", f"{max(bill):.2f}")
    m("SsevCiFlashShort", f"{ci_runs['flash']['primary_cost_A_over_R']['point']:.2f}")
    m("SsevCiHydShort", f"{ci_runs['hydrogen']['primary_cost_A_over_R']['point']:.2f}")
