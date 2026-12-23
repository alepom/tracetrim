"""Study 7 of the paper and docs/measures-v7a.md, measures-v9a.md and measures-v10a.md state the same results: these
tests keep them from drifting. The paper's figures are macros computed from results/v7a, v9a, v9b and v10a by
experiments/paper_numbers_v7.py; the pages state them in words.
"""
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from experiments import paper_numbers_v7  # noqa: E402

DOC = {k: " ".join((ROOT / "docs" / f"measures-{k}.md").read_text(encoding="utf-8").split()) for k in ("v7a", "v9a", "v10a")}


@pytest.fixture(scope="module")
def M(tmp_path_factory):
    macros = {}
    paper_numbers_v7.macros(macros.__setitem__, tmp_path_factory.mktemp("generated"))
    # As the pages write them: 60.9\% is 60.9%, [a; b] is [a, b].
    return {k: v.replace("\\%", "%").replace("{,}", ",").replace("; ", ", ") for k, v in macros.items()}


def test_names_are_valid_and_unique(tmp_path):
    names = []
    paper_numbers_v7.macros(lambda k, v: names.append(k), tmp_path)
    assert names and len(names) == len(set(names)) and all(re.fullmatch(r"Ssev[A-Za-z]+", k) for k in names)
    assert [p.name for p in tmp_path.glob("*.tex")] == ["table_s7tasks.tex"]
    assert (tmp_path / "table_s7tasks.tex").read_text() == (ROOT / "paper/generated/table_s7tasks.tex").read_text()


def test_every_macro_the_paper_uses_exists():
    defined = set(re.findall(r"\\newcommand\{\\(\w+)\}", (ROOT / "paper/generated/numbers.tex").read_text()))
    used = {x for tex in (ROOT / "paper/sections").glob("*.tex") for x in re.findall(r"\\(Ssev[A-Za-z]+)", tex.read_text())}
    assert used and used <= defined, used - defined


def test_the_ci_triage_runs(M):
    for tag, model in (("Flash", "gemini-3.8-flash"), ("Hyd", "gemini-4-hydrogen")):
        assert f"**{M[f'SsevCi{tag}']} {M[f'SsevCi{tag}CI']}** | {M[f'SsevCi{tag}Learning']} |" in DOC["v10a"], model
        for arm in "RA":
            assert M[f"SsevCi{tag}Input{arm}"] in DOC["v10a"] and M[f"SsevCi{tag}Turns{arm}"] in DOC["v10a"]
    assert f"First repetition only: {M['SsevCiFirst']} {M['SsevCiFirstCI']}" in DOC["v10a"]
    assert f"in {M['SsevCacheShortMissed']} of {M['SsevCacheShort']} turns" in DOC["v10a"]
    assert f"{M['SsevCacheLongMissed']} of the {M['SsevCacheLong']}" in DOC["v10a"]


def test_the_billing_runs(M):
    assert f"| {M['SsevMoreHydPredicted']} | {M['SsevMoreHelPredicted']} |" in DOC["v7a"]
    assert f"**all, {M['SsevValuesPairs']} pairs (primary)** | | | **{M['SsevValues']} {M['SsevValuesCI']}**" in DOC["v9a"]
    assert f"| {M['SsevAutoBill']} | 11 of 11 |" in DOC["v9a"] and f"| {M['SsevAutoCi']} | 13 of 14 |" in DOC["v9a"]
    assert f"| {M['SsevAutoHard']} | 10 of 19 |" in DOC["v9a"]


def test_the_real_server(M):
    assert f"{M['SsevServer']} {M['SsevServerCI'].replace('1.340', '1.340')}" in DOC["v9a"]
    assert f"**{M['SsevClosing']} {M['SsevClosingCI']}**" in DOC["v9a"]
    assert f"| over whole results | {M['SsevClosingR']} {M['SsevClosingRCI']} |" in DOC["v9a"]


def test_the_table_compares_like_with_like():
    """The Gemini rows of the billing tasks are the ones without a saving, those of CI triage the ones with it."""
    rows = json.loads((ROOT / "results/v10a/shares.json").read_text())["rows"]
    assert max(rows[f"{m} C4"]["tool_results"] for m in ("flash", "hydrogen", "helium")) < .25
    assert min(rows[f"{m} C5"]["tool_results"] for m in ("flash", "hydrogen", "gpt")) > .65
