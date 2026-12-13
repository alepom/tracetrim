"""Study 6 of the paper and docs/measures-v6a.md, docs/measures-v6b.md state the same results: these tests keep them
from drifting. The paper's figures are macros computed from results/v6a, v6a2, v6b, v17 and v18 by
experiments/paper_numbers_v6.py; the pages state them in words. The abstract must also fit arXiv's limit.
"""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from experiments import paper_numbers, paper_numbers_v6  # noqa: E402

DOC_A = " ".join((ROOT / "docs" / "measures-v6a.md").read_text(encoding="utf-8").split())
DOC_B = " ".join((ROOT / "docs" / "measures-v6b.md").read_text(encoding="utf-8").split())
ARXIV_ABSTRACT_LIMIT = 1920        # characters, as arXiv counts them in its form


@pytest.fixture(scope="module")
def M(tmp_path_factory):
    macros = {}
    paper_numbers_v6.macros(macros.__setitem__, tmp_path_factory.mktemp("generated"))
    # As the pages write them: 60.9\% is 60.9%.
    return {k: v.replace("\\%", "%").replace("{,}", ",") for k, v in macros.items()}


def test_every_macro_is_a_valid_latex_name_and_the_tables_are_written(tmp_path):
    macros = {}
    paper_numbers_v6.macros(macros.__setitem__, tmp_path)
    assert macros and all(re.fullmatch(r"Ssix[A-Za-z]+", k) for k in macros)
    assert {p.name for p in tmp_path.glob("table_s6*.tex")} == {"table_s6wrappers.tex", "table_s6languages.tex"}


def test_study6_macros_do_not_collide(tmp_path):
    names = []
    paper_numbers_v6.macros(lambda k, v: names.append(k), tmp_path)
    assert len(names) == len(set(names))
    others = "".join((ROOT / "experiments" / f).read_text(encoding="utf-8")
                     for f in ("paper_numbers_v04.py", "paper_numbers_v3.py", "paper_numbers_v4.py", "paper_numbers_v5.py"))
    assert "Ssix" not in others


def test_every_macro_the_paper_uses_exists():
    defined = set(re.findall(r"\\newcommand\{\\(\w+)\}", (ROOT / "paper/generated/numbers.tex").read_text()))
    used = set()
    for tex in (ROOT / "paper/sections").glob("*.tex"):
        used |= set(re.findall(r"\\(Ssix\w+)", tex.read_text()))
    assert used and used <= defined, used - defined


def test_the_developers_wrappers(M):
    assert (f"| C4† | 53 | −{M['SsixCutWzeroiv']} (−79.0%) | **−{M['SsixCutWoneiv']}** (−73.9%) | "
            f"**−{M['SsixCutWtwoiv']}** (−74.5%) | **−{M['SsixCutLthreeiv']}** (−60.3%)") in DOC_A
    assert (f"| C2 | 89 | −{M['SsixCutWzeroii']} (−26.9%) | **−{M['SsixCutWoneii']}** (−24.6%) | "
            f"**−{M['SsixCutWtwoii']}** (−23.5%) | **−{M['SsixCutLthreeii']}** (−12.8%)") in DOC_A
    assert (f"| C4† | **task fact lost (primary)** | {M['SsixMissWzeroiv']} | **{M['SsixMissWoneiv']}** | "
            f"**{M['SsixMissWtwoiv']}** | **{M['SsixMissLthreeiv']}** |") in DOC_A
    assert (f"| C2 | **value lost (primary)** | {M['SsixMissWzeroii']} | **{M['SsixMissWoneii']}** | "
            f"**{M['SsixMissWtwoii']}** | **{M['SsixMissLthreeii']}** |") in DOC_A
    assert f"**enough**: +{M['SsixPointsWoneiv']} points" in DOC_A
    assert f"**trade-off**: +{M['SsixPointsWoneii']} points" in DOC_A
    assert (M["SsixReadingWoneiv"], M["SsixReadingWtwoiv"], M["SsixReadingWoneii"], M["SsixReadingWtwoii"]) == \
        ("enough", "enough", "trade-off", "enough")


def test_the_blind_wrapper(M):
    assert (f"| C4† | 84 (84) | 103,366 | −20.1% (−46.7%) | **−{M['SsixBlindCutiv']}** (−79.0%) | "
            f"**−{M['SsixBlindLearnedCutiv']}** (−59.3%)") in DOC_A
    assert f"the `url` of {M['SsixRedirects']} of the {M['SsixOrganic']} organic results is a redirect link" in DOC_A


def test_the_languages(M):
    assert f"It fires in {M['SsixLangForeignRuns']} of the {M['SsixLangAllRuns']} runs" in DOC_B
    assert f"are {M['SsixLangShareMin'].rstrip('%')}–{M['SsixLangShareMax']} of the tokens the projection removes" in DOC_B
    assert f"removes it in {M['SsixLangRunsCfourb']} runs of {M['SsixLangCfourbAll']}" in DOC_B


def test_the_abstract_fits_arxiv():
    defined = dict(re.findall(r"\\newcommand\{\\(\w+)\}\{(.*)\}\s*$",
                              (ROOT / "paper/generated/numbers.tex").read_text(), re.M))
    text = paper_numbers.plain(ROOT / "paper/sections/abstract.tex", defined)
    assert len(text) <= ARXIV_ABSTRACT_LIMIT, len(text)
    assert text == (ROOT / "paper/generated/abstract.txt").read_text(encoding="utf-8").strip()
