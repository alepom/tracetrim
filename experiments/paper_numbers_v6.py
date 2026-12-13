#!/usr/bin/env python3
"""The numbers and tables of Study 6 (version 6 of the paper), from results/v6a, results/v6a2, results/v6b and the
two checks of the library (results/v17, results/v18).

  .venv/bin/python -m experiments.paper_numbers      # calls macros() below, writes paper/generated/*.tex

Study 6 is offline: no run was made and nothing was spent. It answers two questions a reader asked after version 5:
whether a wrapper written by hand for the task is enough (protocols v6a and v6a2), and how often the projection
removes a free-text field written in another language than the answer, which usage detection cannot see when the
agent translates it (protocol v6b). Every figure is a macro defined here (prefix `Ssix`).

Precision: shares are stored unrounded and rounded once, here, half up, to one decimal; counts are integers.
"""
from __future__ import annotations

import json
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from .paths import ROOT

R = ROOT / "results"
CASES = {"C4": "iv", "C2": "ii"}
# The arms of v6a2, with the names the paper gives them and the suffix of their macros.
ARMS = (("W0", "W0", "Wzero"), ("W1", "W1", "Wone"), ("W2", "W2", "Wtwo"), ("learned-3", "learned-3", "Lthree"),
        ("learned-LOO", "learned-LOO", "Lloo"), ("W1|learned-3", "W1 $\\cup$ learned-3", "Uone"),
        ("W2|learned-3", "W2 $\\cup$ learned-3", "Utwo"))


def load(rel: str) -> dict:
    return json.loads((R / rel).read_text(encoding="utf-8"))


def _q(x: float, nd: int) -> str:
    """Rounded half up as a reader would (0.945 -> 0.95), not as binary floats do."""
    return str(Decimal(repr(x)).quantize(Decimal(1).scaleb(-nd), ROUND_HALF_UP))


def share(x: float, nd: int = 1) -> str:
    return f"{_q(100 * x, nd)}\\%"


def num(n: int) -> str:
    return f"{int(n):,}".replace(",", "{,}")


def macros(m, GEN: Path) -> None:
    need = ["v6a/wrapper_comparison.json", "v6a/posthoc_information.json", "v6a2/wrapper_comparison.json",
            "v6b/language_mismatch.json", "v17/ceiling_check.json", "v18/language_check.json"]
    if not all((R / n).exists() for n in need):
        return
    _blind(m)
    _developer(m, GEN)
    _languages(m, GEN)
    _library(m)


def _blind(m) -> None:
    """v6a: the blind wrapper (W0) against the learned projection, on every call of the 8 Phase A runs."""
    a = load("v6a/wrapper_comparison.json")["cases"]
    p = load("v6a/posthoc_information.json")["cases"]
    for case, r in CASES.items():
        c = a[case]
        assert c["input_check"], case
        m(f"SsixBlindCut{r}", share(c["removed_vs_minified"]["wrapper"]))
        m(f"SsixBlindLearnedCut{r}", share(c["removed_vs_minified"]["learned"]))
        m(f"SsixBlindMiss{r}", str(c["misses"]["wrapper"]["calls"]))
        m(f"SsixBlindLearnedMiss{r}", str(c["misses"]["learned"]["calls"]))
        m(f"SsixBlindStructured{r}", str(c["misses"]["wrapper"]["of_structured_calls"]))
        assert c["reading"]["result"] == "trade-off", case
    serp = p["C2"]["serp_organic_results"]
    m("SsixRedirects", num(serp["url_is_a_redirect"]))
    m("SsixOrganic", num(serp["organic"]))


def _developer(m, GEN: Path) -> None:
    """v6a2: the developer's wrappers (W1, W2) against learning from the same three runs, on the five test runs."""
    d = load("v6a2/wrapper_comparison.json")
    m("SsixDevRuns", str(len(d["dev_runs"])))
    m("SsixTestRuns", str(len(d["test_runs"])))
    rows = []
    for case, r in CASES.items():
        c = d["cases"][case]
        ic = c["input_check"]
        assert ic["v6a_reproduced_on_all_runs"] and ic["learned-3_learned_from"] == d["dev_runs"], case
        m(f"SsixTestCalls{r}", str(ic["test_calls"]))
        m(f"SsixTestStructured{r}", str(ic["test_structured_calls"]))
        for key, _, tag in ARMS:
            m(f"SsixCut{tag}{r}", share(c["removed_vs_minified"][key]))
            m(f"SsixCut{tag}{r}Short", share(c["removed_vs_minified"][key], 0))      # whole points, for the abstract
            m(f"SsixMiss{tag}{r}", str(c["primary_misses"][key]))
        # The secondary counts, which decide nothing but show what the primary rule leaves out.
        for key, _, tag in ARMS:
            m(f"SsixValueMiss{tag}{r}", str(c["value_misses"][key]))
            m(f"SsixFieldMiss{tag}{r}", str(c["field_misses"][key]))
        for w, tag in (("W0", "Wzero"), ("W1", "Wone"), ("W2", "Wtwo")):
            x = c["reading"][f"{w} vs learned-3"]
            m(f"SsixPoints{tag}{r}", _q(x["points"], 1))
            m(f"SsixReading{tag}{r}", "enough" if x["result"] == "a developer's wrapper is enough" else x["result"])
            # The reading against learned-LOO is the same: the paper says so.
            assert c["reading"][f"{w} vs learned-LOO"]["result"] == x["result"], (case, w)
        for u in ("W1|learned-3", "W2|learned-3"):
            assert all(c["unions"][u].values()), (case, u)
        label = "Billing support$^\\dagger$ (C4)" if case == "C4" else "Content gaps (C2)"
        measure = "task facts lost" if case == "C4" else "used values lost"
        rows.append(f"\\multicolumn{{8}}{{l}}{{\\emph{{{label}: {ic['test_calls']} test calls}}}} \\\\")
        rows.append("Tokens removed (of minified) & " + " & ".join(
            share(c["removed_vs_minified"][k]) for k, _, _ in ARMS) + " \\\\")
        rows.append(f"Calls with {measure} & " + " & ".join(str(c["primary_misses"][k]) for k, _, _ in ARMS) + " \\\\")
    head = " & ".join(lbl for _, lbl, _ in ARMS)
    (GEN / "table_s6wrappers.tex").write_text(
        "\\begin{tabular}{lrrrrrrr}\n\\toprule\n & " + head + " \\\\\n\\midrule\n" + "\n".join(rows)
        + "\n\\bottomrule\n\\end{tabular}\n", encoding="utf-8")


def _languages(m, GEN: Path) -> None:
    """v6b: free-text fields removed in another language than the answer."""
    b = load("v6b/language_mismatch.json")
    pc = b["positive_control"]
    assert all(x["passed"] for x in pc.values())
    m("SsixLangControlRuns", str(pc["Studies 4-5"]["found_in_runs"]))
    runs = mismatch = foreign = 0
    shares, rows = [], []
    for group, cases in b["summary"].items():
        for case, c in cases.items():
            runs += c["runs"]
            mismatch += c["mismatch_runs"]
            foreign += c["runs_with_a_foreign_removed_field"]
            w = c.get("in_runs_with_a_foreign_removed_field")
            if c["runs_with_a_foreign_removed_field"] and w:
                shares.append(w["foreign_share_of_removed_tokens"])
                fields = ", ".join(f"\\texttt{{{k.split(':', 1)[1].replace('_', chr(92) + '_')}}}"
                                   for k in c["foreign_removed_fields"])
                rows.append(f"{case} & {c['runs']} & {c['runs_with_a_foreign_removed_field']} & "
                            f"{share(w['foreign_share_of_removed_tokens'], 2)} & {fields} \\\\")
                m(f"SsixLangRuns{case.replace('C4b', 'Cfourb').replace('C4', 'Cfour').replace('C2', 'Ctwo').replace('C1', 'Cone')}",
                  str(c["runs_with_a_foreign_removed_field"]))
    m("SsixLangAllRuns", str(runs))
    m("SsixLangMismatchRuns", str(mismatch))
    m("SsixLangForeignRuns", str(foreign))
    m("SsixLangShareMin", share(min(shares), 2))
    m("SsixLangShareMax", share(max(shares), 2))
    m("SsixLangShareMinShort", share(min(shares), 1))
    m("SsixLangShareMaxShort", share(max(shares), 1))
    c4b = b["summary"]["Studies 4-5"]["C4b"]
    m("SsixLangCfourbAll", str(c4b["runs"]))
    (GEN / "table_s6languages.tex").write_text(
        "\\begin{tabular}{lrrr>{\\raggedright\\arraybackslash}p{6.2cm}}\n\\toprule\nCase & Runs & With a foreign "
        "removed field & Share of tokens removed & Fields \\\\\n\\midrule\n" + "\n".join(rows)
        + "\n\\bottomrule\n\\end{tabular}\n", encoding="utf-8")


def _library(m) -> None:
    """The two checks that tie the library to the paper: 1.7's split of the cost, 1.8's detector."""
    c = load("v17/ceiling_check.json")
    assert all(v["max_difference"] == 0 for v in c.values())
    m("SsixCeilingArms", str(len(c)))
    lc = load("v18/language_check.json")
    assert lc["differences"] == []
    m("SsixLangCheckRuns", str(lc["runs"]))
