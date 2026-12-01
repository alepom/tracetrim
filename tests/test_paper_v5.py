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
    assert f"an estimated {M['SfiveShareResultsGptR']} of the cost with GPT and {M['SfiveShareResultsR']} with Gemini" in DOC
    assert f"({M['SfiveResultTokensR']} and {M['SfiveResultTokensGptR']} sent per run)" in DOC
    assert (f"wrote {M['SfiveOutputTimes']} times as many output tokens ({M['SfiveOutputTokensR']} against "
            f"{M['SfiveOutputTokensGptR']})") in DOC
    assert f"about {M['SfiveSavingInside']} of the cost of a run" in DOC
    assert f"by {M['SfiveOutputRepDiffR']} (about {M['SfiveOutputRepDiffCostR']} of its cost)" in DOC


def test_the_format_and_its_calibration(M):
    assert (f"| {M['SfiveCountedLine']} | {M['SfiveBilledJointLine']} to {M['SfiveBilledLine']} |") in DOC
    assert (f"| {M['SfiveCountedInside']} | {M['SfiveBilledJointInside']} to {M['SfiveBilledInside']} |") in DOC
    assert (f"bills {M['SfiveCalFactorR']} tokens sent as an object and {M['SfiveCalFactorT']} sent as a string; a joint "
            f"fit without that assumption gives {M['SfiveCalJointR']} and {M['SfiveCalJointJ']} for objects and "
            f"{M['SfiveCalJointT']} for strings") in DOC
    assert f"objects bill {M['SfiveUndercountMin']} to {M['SfiveUndercountMax']} more than it counts" in DOC
    assert (f"({M['SfiveSensInsideAtZero']} to {M['SfiveSensInsideAtMax']} as the model's turn goes from 0 to "
            f"{M['SfiveSensBetaMax']} times its output); the line's does not ({M['SfiveSensLineMin']} to "
            f"{M['SfiveSensLineMax']})") in DOC
    assert f"the notice inside the object costs {M['SfiveNoticePoints']}" in DOC
    assert f"held {M['SfiveTextSentT']} less text" in DOC and f"{M['SfiveInputTR']} {M['SfiveInputTRCI']}" in DOC
    assert f"version {M['SfiveLangchainVersion']}" in DOC


def test_the_protocols(M):
    assert f"**{M['SfiveBCost']} {M['SfiveBCostCI']}**" in DOC
    assert f"**{M['SfiveCAOne']} {M['SfiveCAOneCI']}**: costs more" in DOC
    assert f"| {M['SfiveCATwo']} {M['SfiveCATwoCI']} |" in DOC
    assert f"| {M['SfiveCBTwoT']} {M['SfiveCBTwoTCI']}: costs less |" in DOC
    assert f"{M['SfiveCErrorsJ']}, against {M['SfiveCErrorsT']} with the line" in DOC
    assert f"({M['SfiveCMechanism']})" in DOC
    for tag in ("Ptwo", "S", "T", "C"):
        assert f"| {M[f'SfiveACost{tag}']} {M[f'SfiveACost{tag}CI']} | 100% |" in DOC


def test_why_j_billed_more_input(M):
    assert f"{M['SfiveFirstTurnJ']} billed tokens on the first turn against {M['SfiveFirstTurnR']}" in DOC
    assert (f"{M['SfiveJMinusRFixed']} tokens of fixed prompt" in DOC and f"{M['SfiveJMinusRTurns']} of its own turns" in DOC
            and f"{M['SfiveJMinusRResults']} of tool results" in DOC)
    assert f"over {M['SfiveCTurnsJ']} turns per run against {M['SfiveCTurnsR']}" in DOC
    assert f"{M['SfiveCAInputR']} {M['SfiveCAInputRCI']}" in DOC


def test_the_process_and_the_replays(M):
    assert (f"{M['SfiveGPTCallsPerTurnMin']} to {M['SfiveGPTCallsPerTurnMax']} calls per turn, "
            f"{M['SfiveGPTExpandOnlyMin']} to {M['SfiveGPTExpandOnlyMax']} turns per run made only of `expand`") in DOC
    assert (f"{M['SfiveGPTExpandedMin']} to {M['SfiveGPTExpandedMax']} of its trimmed results in its projection arms, "
            f"against {M['SfiveGemExpandedPone']} (P1) and {M['SfiveGemExpandedPtwo']} (P2), with "
            f"{M['SfiveGPTFieldsMin']} to {M['SfiveGPTFieldsMax']} fields") in DOC
    assert f"({M['SfiveGemOneCall']} in P2)" in DOC and f"(at most {M['SfiveGemExpandedMaxTool']})" in DOC
    assert (f"the {M['SfivePhaseRequests']} recorded requests, replayed, made it count {M['SfivePhaseExpanded']} of the "
            f"{M['SfivePhaseTrimmed']} trimmed results as expanded ({M['SfivePhaseShare']}). Protocol v5a cites "
            f"{M['SfivePhaseRequestShare']}") in DOC
    for tag in ("Ptwo", "T", "J"):
        assert (f"| {M[f'SfiveGenExpandOnly{tag}']} | {M[f'SfiveGenGoneCall{tag}']} | {M[f'SfiveGenGoneTool{tag}']} | "
                f"{M[f'SfiveGenCostTool{tag}']} |") in DOC
    assert f"{M['SfiveGenAfterMin']} to {M['SfiveGenAfterMax']} times complete outputs" in DOC
