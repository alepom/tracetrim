"""1.9: `tracetrim check`, a hand-written wrapper against recorded runs."""
import json

import pytest

from tracetrim import check
from tracetrim.cli import main

ROW = {"id": "in_1001", "url": "https://r.example.test/?u=1", "breadcrumb": "shop.example.test › bikes", "note": "gravel frame", "id_again": "in_1001",
       "customer": {"name": "Ada Verdi", "vat": "IT777"}}


@pytest.fixture
def run(tmp_path):
    p = tmp_path / "run.jsonl"
    p.write_text("\n".join(json.dumps(e) for e in [
        {"kind": "call", "tool": "search", "arguments": {"q": "x"}, "output": json.dumps({"items": [ROW, ROW]})},
        {"kind": "call", "tool": "other", "arguments": {}, "output": "prose"},
        {"kind": "message", "text": "See shop.example.test › bikes for Ada Verdi, invoice in_1001."}]) + "\n")
    return p


def wrapper(tmp_path, tools):
    p = tmp_path / "w.json"
    p.write_text(json.dumps({"tools": tools}))
    return p


def test_it_finds_the_field_the_documentation_does_not_mention(tmp_path, run, capsys):
    w = wrapper(tmp_path, {"search": ["items[].id", "items[].url", "**.customer.**", "items[].typo"], "never": ["a"]})
    main(["check", str(w), str(run), "--json"])
    r = json.loads(capsys.readouterr().out)
    t = r["tools"]["search"]
    assert [x["field"] for x in t["lost"]] == ["items[].breadcrumb"] and t["calls_with_a_loss"] == 1
    assert t["lost"][0]["calls_with_no_other_copy_in_the_run"] == 1 and r["runs_with_a_loss"] == 1
    assert r["patterns_that_match_nothing"] == {"search": ["items[].typo"]} and r["tools_never_called"] == ["never"]
    assert r["tools_not_in_the_wrapper"] == ["other"] and r["after"] < r["minified"]
    main(["check", str(w), str(run)])
    out = capsys.readouterr().out
    assert "items[].breadcrumb: 1 calls, 1 with no other copy in the run" in out and "a typo" in out


def test_a_second_copy_is_no_loss_and_strict_fails_on_a_loss(tmp_path, run, capsys):
    good = wrapper(tmp_path, {"search": ["items[].id", "items[].breadcrumb", "items[].customer.name"]})
    main(["check", str(good), str(run), "--strict"])
    assert "No field that these runs used later is lost" in capsys.readouterr().out
    with pytest.raises(SystemExit) as e:
        main(["check", str(wrapper(tmp_path, {"search": ["items[].id"]})), str(run), "--strict"])
    assert e.value.code == 1


@pytest.mark.parametrize("content", ["[]", "{}", '{"tools": {"t": "a"}}', '{"tools": {"t": ["**"]}}', "no"])
def test_what_is_not_a_wrapper_is_refused(tmp_path, run, content):
    p = tmp_path / "bad.json"
    p.write_text(content)
    with pytest.raises(SystemExit, match="tracetrim check"):
        main(["check", str(p), str(run)])


def test_patterns():
    m = lambda p, x: bool(check.compile_pattern(p).match(x))        # noqa: E731
    assert m("a[].b", "a[].b") and not m("a[].b", "a[].bc") and not m("id", "customer_id")
    assert m("a.**", "a.b[].c") and m("a.**", "a") and not m("a.**", "ab")
    assert m("**.id", "x[].id") and m("**.id", "id") and not m("**.id", "x[].customer_id")
