"""1.9: the brake (tracetrim.brake) and the values of hidden fields on the [trimmed] line."""
import json

import pytest

from tracetrim import brake, engine
from tracetrim.auto import AutoTrim
from tracetrim.engine import Trimmer, bare, constants, split_notice
from tracetrim.evidence import Adaptive
from tracetrim.projection import Projection
from tracetrim.runtime import Policy


def run(saved=100, asked=0, context=1000, usage=None, tool="t"):
    r = {"tools": {tool: {"calls": 1, "raw": 500, "whole": 400, "sent": 400 - saved}}, "expand": {"calls": 0, "tokens": 0}}
    if asked:
        r["expand"]["by_tool"] = {tool: {"calls": asked, "tokens": 50, "context": context}}
    if usage:
        r["usage"] = [usage]
    return r


# -- the rule -----------------------------------------------------------------------------

def test_the_balance_stops_a_tool_only_on_requests_from_two_runs():
    assert brake.verdict({1: run(), 2: run()}, "t", 0) is None                                   # too few
    assert brake.verdict({n: run() for n in (1, 2, 3)}, "t", 0)["reason"] is None                # nothing asked back
    one = {1: run(), 2: run(), 3: run(asked=1)}
    assert brake.verdict(one, "t", 0)["cost"] > 300 and brake.verdict(one, "t", 0)["reason"] is None
    assert brake.verdict({1: run(), 2: run(asked=1), 3: run(asked=1)}, "t", 0)["reason"] == brake.BALANCE
    assert brake.verdict({1: run(2000), 2: run(2000, 1), 3: run(2000, 1)}, "t", 0)["reason"] is None   # it still pays


def test_the_billed_input_stops_what_the_balance_does_not_see():
    whole = {n: run(saved=0, usage=[1000, 0, 10]) for n in (1, 2, 3)}
    worse = {**whole, **{n: run(usage=[1300, 0, 10]) for n in (4, 5, 6)}}
    v = brake.verdict(worse, "t", 0)
    assert (v["reason"], v["input_ratio"]) == (brake.BILLED, 1.3)
    assert brake.verdict({**whole, **{n: run(usage=[1300, 1000, 10]) for n in (4, 5, 6)}}, "t", 0)["reason"] is None   # cached
    assert "input_ratio" not in brake.verdict({n: run(usage=[1300, 0, 10]) for n in (4, 5, 6)}, "t", 0)   # nothing to compare


def play(cost, last=200):
    """Runs 1..last with the rule deciding after each; `cost(n)`: whether run n asks fields back. Returns the runs trimmed."""
    state, runs, trimmed = {}, {}, []
    for n in range(1, last + 1):
        on = "t" not in brake.paused(state)
        runs[n] = run(asked=1 if cost(n) else 0) if on else run(saved=0)
        trimmed += [n] if on else []
        state, _ = brake.step(state, ["t"], runs, n)
    return trimmed, state


def test_pauses_double_while_trials_fail_and_restart_short_after_one_succeeds():
    trimmed, state = play(lambda n: True)
    starts = [n for n in trimmed if n - 1 not in trimmed]
    assert starts == [1, 14, 37, 80, 163]                         # 3 trimmed runs, then pauses of 10, 20, 40, 80
    assert state["t"]["pause"] == brake.MAX_PAUSE and len(trimmed) == 15
    trimmed, state = play(lambda n: n < 30)                        # it did not pay, then it does
    assert trimmed[-1] == 200 and state["t"]["status"] == "on" and state["t"]["pause"] == brake.FIRST_PAUSE
    assert state["t"]["stops"] == 2
    trimmed, state = play(lambda n: False)
    assert len(trimmed) == 200 and state["t"]["stops"] == 0


def test_step_leaves_the_state_it_was_given_alone_and_is_the_same_twice():
    runs = {n: run(asked=1) for n in (1, 2, 3)}
    first, _ = brake.step({}, ["t"], runs, 3)
    kept = json.dumps(first)
    assert first["t"]["status"] == "paused" and brake.step(first, ["t"], runs, 3)[0] == first and json.dumps(first) == kept


# -- in automatic mode --------------------------------------------------------------------

FOOTER = "thank you for your business with us"


def payload(k):
    return json.dumps({"data": [{"id": f"in_{k}{i}", "total": 1000 + k * 10 + i, "footer": None, "vat": 0, "note": f"{FOOTER} {k}{i}",
                                 "method": "send_invoice"} for i in range(12)]})


def one(tt, k, ask=()):
    sent = tt.output("list", {"k": k}, payload(k))
    body, about = split_notice(sent)
    if ask and about:
        tt.expand({"call_id": about["call_id"], "fields": list(ask)})
    tt.done(f"Totals: {', '.join(str(1000 + k * 10 + i) for i in range(12))} for in_{k}0.")
    return about


def state(d):
    return json.loads((d / "state.json").read_text())


def test_a_tool_that_does_not_pay_goes_whole_and_is_tried_again(tmp_path):
    tt = AutoTrim(tmp_path, min_runs=3)
    seen = [one(tt, k, ["data[].method"]) is not None for k in range(1, 39)]
    first = seen.index(True) + 1
    assert first == 4 and seen[3:].index(False) == 3                                      # three trimmed runs, then stopped
    again = seen.index(True, 6) + 1
    assert again == 17 and seen[16:19] == [True] * 3 and not any(seen[19:38])             # 10 runs whole, a trial, 20 more
    s = state(tmp_path)["brake"]["list"]
    assert (s["status"], s["stops"], s["pause"]) == ("paused", 2, 20) and state(tmp_path)["off"] == ["list"]
    d = json.loads((tmp_path / "report.json").read_text())
    [x] = [x for x in d["suggestions"] if x["rule"] == "brake"]
    assert x["action"] == {"kind": "auto", "type": "brake", "tool": "list"} and str(s["retry_at"]) in x["en"]
    assert all(x[lang] for lang in ("en", "it", "es", "fr", "zh")) and "list" in (tmp_path / "report.html").read_text()


def test_a_tool_that_pays_again_stays_trimmed(tmp_path):
    tt = AutoTrim(tmp_path, min_runs=3)
    seen = [one(tt, k, ["data[].method"] if k < 10 else ()) is not None for k in range(1, 30)]
    assert all(seen[16:]) and state(tmp_path)["brake"]["list"]["status"] == "on" and state(tmp_path)["off"] == []


def test_the_state_survives_a_restart_and_an_old_switch_off_gets_a_trial(tmp_path):
    tt = AutoTrim(tmp_path, min_runs=3)
    for k in range(1, 8):
        one(tt, k, ["data[].method"])
    before = state(tmp_path)
    assert before["off"] == ["list"]
    tt = AutoTrim(tmp_path, min_runs=3)
    assert one(tt, 8) is None and state(tmp_path)["brake"]["list"]["retry_at"] == before["brake"]["list"]["retry_at"]
    old = state(tmp_path)                                             # as 1.8 wrote it: switched off, no brake
    del old["brake"]
    (tmp_path / "state.json").write_text(json.dumps(old))
    tt = AutoTrim(tmp_path, min_runs=3)
    seen = [one(tt, k) is not None for k in range(9, 24)]
    assert seen == [False] * 11 + [True] * 4


def test_without_the_brake_nothing_changes(tmp_path):
    tt = AutoTrim(tmp_path, min_runs=3, adaptive=Adaptive(brake=False))
    seen = [one(tt, k, ["data[].method"]) is not None for k in range(1, 30)]
    assert seen == [False] * 3 + [True] * 4 + [False] * 22                                # up to 1.8: off for good
    assert "brake" not in state(tmp_path) and "brake" not in json.loads((tmp_path / "report.json").read_text())


# -- hidden values ------------------------------------------------------------------------

def trimmer(**config):
    tools = {"list": {"trim": "prudent", "expand": True}}
    every = {f"data[].{f}" for f in ("id", "total", "footer", "vat", "note", "method")}
    p = Projection("prudent", [], {"list": {"data[].id", "data[].total"}}, {"list": every})
    return Trimmer(Policy({"format": "tracetrim/config@1", "tools": tools, "compact": True, **config}, p))


def test_constant_values_are_written_only_when_every_record_has_them():
    rows = {"data": [{"a": None, "b": 0, "c": "x", "d": "same", "e": "two words", "f": 1}, {"a": None, "b": 0, "c": "y", "d": "same", "e": "two words"}]}
    hidden = [f"data[].{f}" for f in "abcdef"]
    assert constants(rows, hidden) == {"data[].a": "null", "data[].b": "0", "data[].d": '"same"'}       # e: a text; f: missing once
    assert constants({"data": [{"a": 'x", b'}]}, ["data[].a"]) == {} and constants({"n": None}, ["n"]) == {"n": "null"}


@pytest.mark.parametrize("form", ["line", "json"])
def test_the_line_gives_the_values_and_expand_takes_the_names_copied_with_them(form):
    off, on = trimmer(notice=form), trimmer(notice=form, hidden_values=True)
    assert "=null" not in off.observe("list", payload(1)).text
    obs = on.observe("list", payload(1))
    body, about = split_notice(obs.text)
    assert about["hidden"] == ["data[].footer=null", 'data[].method="send_invoice"', "data[].note", "data[].vat=0"]
    assert body == split_notice(off.observe("list", payload(1)).text)[0]
    text, fields = on.recover(obs.call_id, ["data[].footer=null", "data[0].vat=0"])
    assert fields == ("data[].footer", "data[].vat") and not text.startswith("Error")
    assert bare("a=b", {"a=b"}) == "a=b" and bare("a=b", {"a"}) == "a"


def test_the_values_never_decide_whether_a_result_is_trimmed(monkeypatch):
    monkeypatch.setattr(engine, "TEXT_SHARE", 0)
    on = trimmer(hidden_values=True)
    assert split_notice(on.observe("list", payload(1)).text)[1]["hidden"][0] == "data[].footer"          # no room: names only


def test_the_command_line_options(monkeypatch):
    from tracetrim import cli, proxy
    seen = []

    async def fake(o):
        seen.append((o.brake, o.hidden_values))
    monkeypatch.setattr(proxy, "serve", fake)
    monkeypatch.setattr(cli, "serve", fake, raising=False)
    base = ["proxy", "--upstream-cmd", "true"]
    cli.main([*base, "--auto", "w"])
    cli.main([*base, "--auto", "w", "--no-brake", "--hidden-values"])
    assert seen == [(True, None), (False, True)]
    for option in ("--no-brake", "--hidden-values"):
        with pytest.raises(SystemExit, match="--auto"):
            cli.main([*base, option])
