"""The hand-written wrappers of protocol v6a (experiments/v6a/wrapper.py): the pattern rules do what the protocol
says, on made-up payloads (no trace is read), and the wrapper files are well formed."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from experiments.v6a import wrapper as W  # noqa: E402
from tracetrim.projection import Projection  # noqa: E402


def spec(tools, case="X"):
    return {"format": W.FORMAT, "case": case, "tools": tools}


def test_an_exact_path_keeps_that_leaf_only():
    w = W.Wrapper(spec({"t": ["data[].id"]}))
    out = json.loads(w.apply("t", json.dumps({"object": "list", "data": [{"id": "a", "amount": 1}, {"id": "b"}]})))
    assert out == {"data": [{"id": "a"}, {"id": "b"}]}


def test_a_key_is_not_matched_by_the_tail_of_a_longer_key():
    w = W.Wrapper(spec({"t": ["**.id"]}))
    out = json.loads(w.apply("t", json.dumps({"customer_id": "c", "x": {"id": 1}, "id": 2})))
    assert out == {"x": {"id": 1}, "id": 2}


def test_below_keeps_the_whole_subtree_and_lists_of_values():
    w = W.Wrapper(spec({"t": ["outcome.**", "discounts.**"]}))
    p = {"outcome": {"type": "x", "reason": {"code": 1}}, "outcome_extra": 1, "discounts": ["d1", "d2"]}
    assert json.loads(w.apply("t", json.dumps(p))) == {"outcome": {"type": "x", "reason": {"code": 1}},
                                                       "discounts": ["d1", "d2"]}


def test_an_exact_path_does_not_keep_what_is_below_it():
    w = W.Wrapper(spec({"t": ["outcome", "discounts"]}))
    assert json.loads(w.apply("t", json.dumps({"outcome": {"type": "x"}, "discounts": ["d"]}))) == {}


def test_anywhere_holds_whatever_envelope_wraps_the_items():
    pats = ["**.items[].title", "**.items[].items[]", "**.keyword"]
    w = W.Wrapper(spec({"serp": pats}))
    full = {"version": "0.1", "tasks": [{"id": "t", "data": {"keyword": "k"},
                                         "result": [{"keyword": "k", "items": [
                                             {"type": "organic", "title": "A", "xpath": "/x"},
                                             {"type": "related_searches", "items": ["r1", "r2"]},
                                             {"type": "people_also_ask", "items": [{"title": "Q?", "xpath": "/y"}]}]}]}]}
    reduced = {"keyword": "k", "items": [{"title": "A", "xpath": "/x"}]}
    assert json.loads(w.apply("serp", json.dumps(full))) == {"tasks": [{"data": {"keyword": "k"}, "result": [
        {"keyword": "k", "items": [{"title": "A"}, {"items": ["r1", "r2"]}, {"items": [{"title": "Q?"}]}]}]}]}
    assert json.loads(w.apply("serp", json.dumps(reduced))) == {"keyword": "k", "items": [{"title": "A"}]}


def test_tools_not_listed_and_prose_pass_as_they_are():
    w = W.Wrapper(spec({"t": ["id"]}))
    assert w.apply("t", "Error: blocked") == "Error: blocked"
    assert json.loads(w.apply("other", json.dumps({"a": 1, "b": 2}))) == {"a": 1, "b": 2}
    # the same writing as the learned arm: compact
    assert w.apply("other", '{"a": 1,  "b": "à"}') == '{"a":1,"b":"à"}'


def test_empty_containers_stay_as_the_learned_arm_keeps_them():
    w = W.Wrapper(spec({"t": ["data[].id"]}))
    assert json.loads(w.apply("t", json.dumps({"data": [], "x": 1}))) == {"data": []}


def test_union_keeps_what_either_keeps():
    learned = Projection("prudent", "full", {"t": {"a", "b"}}, {"t": {"a", "b", "c", "d"}}, "keep")
    w = W.Wrapper(spec({"t": ["c"]}))
    out = json.loads(w.union(learned, "t", json.dumps({"a": 1, "b": 2, "c": 3, "d": 4, "e": 5})))
    # d: seen and dropped by learning, not in the wrapper; e: never seen, kept by the prudent projection
    assert out == {"a": 1, "b": 2, "c": 3, "e": 5}


@pytest.mark.parametrize("bad", ["", "**", "**.", "a.**.b", "**.**.a"])
def test_invalid_patterns_are_refused(bad):
    with pytest.raises(ValueError):
        W.compile_pattern(bad)


@pytest.mark.parametrize("case", ["C4", "C2"])
def test_the_wrapper_files_load_and_name_their_author_and_sources(case):
    d = json.loads((W.WRAPPERS / f"{case}.json").read_text(encoding="utf-8"))
    assert d["format"] == W.FORMAT and d["case"] == case
    assert "not a human expert" in d["written_by"] and d["sources"]
    w = W.load(case)
    assert w.patterns and all(w.patterns.values())
