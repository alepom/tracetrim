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


def runs_of(tmp_path, name, *events):
    p = tmp_path / name / "run-0001.jsonl"
    p.parent.mkdir()
    p.write_text("\n".join(json.dumps(e) for e in events) + "\n")
    return str(p)


def call(tool, data):
    return {"kind": "call", "tool": tool, "arguments": {}, "output": data if isinstance(data, str) else json.dumps(data)}


def test_runs_are_counted_one_by_one_and_an_absent_answer_is_said(tmp_path, capsys):
    w, answer = str(wrapper(tmp_path, {"t": ["id"]})), {"kind": "message", "text": "It is Ada Verdi."}
    one = call("t", {"id": "in_1", "name": "Ada Verdi"})
    a, b, c = runs_of(tmp_path, "a", one, answer), runs_of(tmp_path, "b", one, answer), runs_of(tmp_path, "c", one)
    main(["check", w, a, b, c, "--json"])
    r = json.loads(capsys.readouterr().out)
    assert (r["runs"], r["runs_with_a_loss"], r["runs_without_an_answer"]) == (3, 2, 1)
    with pytest.raises(SystemExit):                       # nothing to check against is not a pass
        main(["check", w, c, "--strict"])
    assert "1 of 1 runs do not end with the agent's answer" in capsys.readouterr().out


def test_the_form_the_agent_wrote_is_no_loss(tmp_path, capsys):
    p = runs_of(tmp_path, "a", call("t", {"amount_cents": 482150, "eur": "4821.50"}), {"kind": "message", "text": "It costs 4,821.50 euros."})
    q = runs_of(tmp_path, "b", call("t", {"amount_cents": 482150, "n": 1}), {"kind": "message", "text": "It costs 4,821.50 euros."})
    n = runs_of(tmp_path, "c", call("t", {"amount_cents": 482150, "eur": 4821.5}), {"kind": "message", "text": "It costs 4,821.50 euros."})
    w = str(wrapper(tmp_path, {"t": ["eur", "n"]}))
    r = runs_of(tmp_path, "d", call("t", {"amount_cents": 482100, "eur": 4821}), {"kind": "message", "text": "It costs 4,821.00 euros."})
    day = runs_of(tmp_path, "e", call("t", {"created": 1772582400, "eur": "2026-03-04"}), {"kind": "message", "text": "Paid on 4 March 2026."})
    main(["check", w, p, n, r, day, "--strict"])
    with pytest.raises(SystemExit):
        main(["check", w, q, "--strict"])


def test_patterns_of_a_tool_in_prose_are_not_a_typo(tmp_path, capsys):
    main(["check", str(wrapper(tmp_path, {"t": ["id"]})), runs_of(tmp_path, "a", call("t", "just words"), {"kind": "message", "text": "ok"})])
    out = capsys.readouterr().out
    assert "a typo" not in out and "Not JSON, so left whole and not checked: `t` (1 of 1 calls)" in out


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
