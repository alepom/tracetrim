"""Study 5 of the paper and docs/measures-v5.md state the same results: these tests keep them from drifting.
The paper's figures are macros computed from results/v5, v5a, v5b and v5c by experiments/paper_numbers_v5.py; the
page states them in words. Each test reads a macro and finds the same figure in the page.
"""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from experiments import paper_numbers_v5  # noqa: E402

DOC = " ".join((ROOT / "docs" / "measures-v5.md").read_text(encoding="utf-8").split())


@pytest.fixture(scope="module")
def M(tmp_path_factory):
    macros = {}
    paper_numbers_v5.macros(macros.__setitem__, tmp_path_factory.mktemp("generated"))
    # As the page writes them: 20\% is 20%, 1{,}424 is 1,424, $-$7\% is −7%.
    return {k: v.replace("\\%", "%").replace("{,}", ",").replace("$-$", "−") for k, v in macros.items()}


def test_every_macro_is_a_valid_latex_name_and_the_tables_are_written(tmp_path):
    macros = {}
    paper_numbers_v5.macros(macros.__setitem__, tmp_path)
    assert macros and all(re.fullmatch(r"Sfive[A-Za-z]+", k) for k in macros)
    assert {p.name for p in tmp_path.glob("table_s5*.tex")} == {
        "table_s5a.tex", "table_s5c.tex", "table_s5cost.tex", "table_s5format.tex"}


def test_study5_macros_do_not_collide(tmp_path):
    names = []
    paper_numbers_v5.macros(lambda k, v: names.append(k), tmp_path)
    assert len(names) == len(set(names))
    others = "".join((ROOT / "experiments" / f).read_text(encoding="utf-8")
                     for f in ("paper_numbers.py", "paper_numbers_v04.py", "paper_numbers_v3.py", "paper_numbers_v4.py"))
    assert "Sfive" not in others


def test_the_ceiling(M):
    assert f"are about {M['SfiveShareResultsR']} of the cost with that model and {M['SfiveShareResultsGptR']} with GPT" in \
        " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())
    assert f"40% of the cost with GPT and 20% with Gemini" in DOC
    assert (M["SfiveShareResultsGptR"], M["SfiveShareResultsR"]) == ("40%", "20%")
    assert f"{M['SfiveResultTokensR']} and {M['SfiveResultTokensGptR']} tokens sent per run" in DOC
    assert f"wrote {M['SfiveOutputTokensR']} output tokens per run" in DOC


def test_the_format_and_its_calibration(M):
    assert f"| trimmed with the line, as strings (what v5b sent) | {M['SfiveCountedLine']} | {M['SfiveBilledLine']} |" in DOC
    assert f"| {M['SfiveCountedInside']} | {M['SfiveBilledInside']} |" in DOC
    assert f"bills {M['SfiveCalFactorR']} tokens sent as an object and {M['SfiveCalFactorT']} sent as a string" in DOC
    assert (f"slope {M['SfiveCalSlopeT']} and {M['SfiveCalSlopeJ']}, R² {M['SfiveCalRsqT']} and {M['SfiveCalRsqJ']}"
            in DOC)
    assert f"in R less ({M['SfiveCalSlopeR']}, R² {M['SfiveCalRsqR']})" in DOC


def test_why_j_billed_more_input(M):
    assert f"{M['SfiveFirstTurnJ']} against {M['SfiveFirstTurnR']} billed tokens on the first turn" in DOC
    assert f"{M['SfiveCTurnsJ']} against {M['SfiveCTurnsR']} per run, with {M['SfiveCExpandJ']} `expand` calls" in DOC


def test_the_process_and_the_replays(M):
    assert (f"{M['SfiveGPTCallsPerTurnMin']} to {M['SfiveGPTCallsPerTurnMax']} calls per turn, "
            f"{M['SfiveGPTExpandOnlyMin']} to {M['SfiveGPTExpandOnlyMax']} turns per run made only of `expand`") in DOC
    assert (f"{M['SfivePhaseExpanded']} expanded results out of {M['SfivePhaseTrimmed']} trimmed "
            f"({M['SfivePhaseShare']}, at most {M['SfivePhaseShareMax']} for one tool)") in DOC
    for tag in ("Ptwo", "T", "J"):
        assert (f"| {M[f'SfiveGenExpandOnly{tag}']} | {M[f'SfiveGenGoneCall{tag}']} | {M[f'SfiveGenGoneTool{tag}']} | "
                f"{M[f'SfiveGenInputTool{tag}']} |") in DOC
