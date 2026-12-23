"""1.9: the brake (tracetrim.brake) and the values of hidden fields on the [trimmed] line."""
import json

import pytest

from tracetrim import brake, engine
from tracetrim.auto import AutoTrim
from tracetrim.engine import Trimmer, constants, split_notice
from tracetrim.evidence import Adaptive
from tracetrim.projection import Projection
from tracetrim.runtime import Policy


def run(saved=100, asked=0, context=1000, usage=None, tool="t"):
    r = {"cut": {tool: "current"} if saved else {}, "tools": {tool: {"calls": 1, "raw": 500, "whole": 400, "sent": 400 - saved}}, "expand": {"calls": 0, "tokens": 0}}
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
    b = brake.billed(worse, "t", 0)
    assert b["costs"] and b["input_ratio"] == 1.3 and brake.step({}, ["t"], worse, 6)[0]["t"]["reason"] == brake.BILLED
    assert brake.billed({**whole, **{n: run(usage=[1300, 1000, 10]) for n in (4, 5, 6)}}, "t", 0)["pays"]       # cached
    assert brake.billed({n: run(usage=[1300, 0, 10]) for n in (4, 5, 6)}, "t", 0) is None       # nothing to compare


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
    assert trimmed[-1] == 200 and state["t"]["status"] == "on" and state["t"]["pause"] == 0      # the next starts short
    assert state["t"]["stops"] == 2
    trimmed, state = play(lambda n: False)
    assert len(trimmed) == 200 and state["t"]["stops"] == 0


def test_step_leaves_the_state_it_was_given_alone_and_is_the_same_twice():
    runs = {n: run(asked=1) for n in (1, 2, 3)}
    first, _ = brake.step({}, ["t"], runs, 3)
    kept = json.dumps(first)
    assert first["t"]["status"] == "paused" and brake.step(first, ["t"], runs, 3)[0] == first and json.dumps(first) == kept


def test_the_billed_input_is_compared_with_runs_that_called_the_tool():
    """Review of 1.9: light tasks that never call the tool lowered the term of comparison, and a tool that saved 20%
    stayed stopped."""
    light = {"cut": {}, "tools": {"other": {"calls": 1, "raw": 9, "whole": 9, "sent": 9}}, "usage": [[2000, 0, 10]]}
    runs = {n: light if n % 2 else run(saved=0 if n < 10 else 100, usage=[10000 if n < 10 else 8000, 0, 10]) for n in range(1, 21)}
    assert brake.billed(runs, "t", 0)["input_ratio"] == 0.8
    # Nor with a run whose result was too small to trim while the tool was trimmed: it is one of the trimmed ones.
    small = {**run(saved=0, usage=[1000, 0, 10]), "cut": {"t": "current"}}
    assert brake.billed({**runs, 21: small, 22: small, 23: small}, "t", 0)["input_ratio"] < 0.8
    # A run of 1.8 does not say which it was: once something was trimmed, it is not a term of comparison.
    old = {n: {k: v for k, v in r.items() if k != "cut"} for n, r in {**runs, 21: small, 22: small, 23: small}.items()}
    assert brake.billed(old, "t", 0)["input_ratio"] == 0.8


def test_a_difference_within_the_noise_of_the_tasks_does_not_stop_a_tool():
    sizes = [4000, 9000, 20000]
    runs = {n: run(saved=0 if n <= 3 else 100, usage=[sizes[n % 3] + (0 if n <= 3 else 500), 0, 10]) for n in range(1, 7)}
    b = brake.billed(runs, "t", 0)
    assert b["input_ratio"] > 1 and not b["costs"] and not b["pays"]
    # Nor does it prove that the tool pays: a trial goes on, and ends with the pause as it was.
    trial = {"t": {"status": "trial", "since": 3, "billed_since": 3, "pause": 40, "stops": 3}}
    assert brake.step(trial, ["t"], runs, 6)[0]["t"]["status"] == "trial"
    runs.update({n: run(usage=[sizes[n % 3] + 500, 0, 10]) for n in range(7, 14)})
    s = brake.step(trial, ["t"], runs, 13)[0]["t"]
    assert (s["status"], s["pause"]) == ("on", 40)


def test_a_trial_that_has_not_shown_it_pays_goes_on_and_the_pauses_grow():
    trimmed, state = play(lambda n: n % 3 == 0, last=160)          # asked back in one run of three, at a cost far above the saving
    assert state["t"]["pause"] >= 40 and len(trimmed) < 40
    state, runs = {}, {}
    for n in range(1, 161):                                        # requests asked from 4 runs (`--switch-off-runs 4`)
        on = "t" not in brake.paused(state)
        runs[n] = run(asked=1) if on else run(saved=0)
        state, _ = brake.step(state, ["t"], runs, n, expand_runs=4)
    assert state["t"]["pause"] == brake.MAX_PAUSE
    assert brake.verdict({n: run(asked=1) for n in range(1, 30)}, "t", 0, expand_runs=12)["reason"] == brake.BALANCE


def test_a_tool_that_costs_does_not_take_a_good_one_with_it():
    state, runs, on = {}, {}, {"a": [], "b": []}
    for n in range(1, 161):
        live = [t for t in "ab" if n > 5 and t not in brake.paused(state)]
        r = {"cut": {t: "current" for t in live}, "usage": [[10000 + 3000 * ("a" in live) - 2000 * ("b" in live), 0, 10]],
             "tools": {t: {"calls": 1, "raw": 500, "whole": 5000, "sent": 5000 - s * (t in live)} for t, s in (("a", 100), ("b", 2000))},
             "expand": {"calls": 0, "tokens": 0, "by_tool": {"a": {"calls": 3, "tokens": 100, "context": 3000}} if "a" in live else {}}}
        runs[n] = r
        for t in live:
            on[t].append(n)
        if n >= 5:
            state, _ = brake.step(state, ["a", "b"], runs, n)
    assert len(on["b"]) == 155 and len(on["a"]) < 30


def test_the_billed_input_alone_stops_every_tool_trimmed_or_those_that_joined():
    """Review of 1.9: it is about the run, and picking one tool stopped the innocent ones."""
    def r(cut, billed, tools="ab"):
        return {"cut": dict.fromkeys(cut, "current"), "usage": [[billed, 0, 1]],
                "tools": {t: {"calls": 1, "raw": 9, "whole": 900, "sent": 800 if t in cut else 900} for t in tools}}
    runs = {n: r("", 1000) for n in (1, 2, 3)} | {n: r("ab", 2000) for n in (4, 5, 6)}
    assert brake.paused(brake.step({}, ["a", "b"], runs, 6)[0]) == ["a", "b"]
    on = {"status": "on", "since": 0, "billed_since": 0, "pause": 0, "stops": 0}
    state = {"a": on, "b": {**on, "status": "trial", "since": 13, "billed_since": 13, "pause": 10, "stops": 1}}
    runs = {n: r("", 1000) for n in (1, 2, 3)} | {n: r("a", 900) for n in range(4, 14)} | {n: r("ab", 2000) for n in (14, 15, 16)}
    after = brake.step(state, ["a", "b"], runs, 16)[0]
    assert brake.paused(after) == ["b"] and after["b"]["pause"] == 20 and after["a"]["billed_since"] == 16


def test_tools_of_different_tasks_are_not_compared_with_each_other():
    """Review of 1.9: after a pause of the light tool the last whole runs were all light, and it failed every trial."""
    def r(tool, billed, cut):
        return {"cut": {tool: "current"} if cut else {}, "usage": [[billed, 0, 1]],
                "tools": {tool: {"calls": 1, "raw": 9, "whole": 900, "sent": 700 if cut else 900}}}
    runs = {n: r("light", 2000, False) for n in range(1, 11)} | {n: r("heavy", 20000, False) for n in (11, 12, 13)}
    runs |= {n: r("heavy", 16000, True) if n % 2 else r("light", 1600, True) for n in range(14, 34)}
    on = {"status": "on", "since": 0, "billed_since": 0, "pause": 0, "stops": 0}
    state = {"heavy": on, "light": {**on, "status": "trial", "since": 13, "billed_since": 13, "pause": 20, "stops": 2}}
    after = brake.step(state, ["light", "heavy"], runs, 33)[0]
    assert brake.paused(after) == [] and after["light"]["status"] == "on" and after["light"]["pause"] == 0
    # A tool on trial that nobody called is not to blame for the one that costs.
    runs |= {n: r("heavy", 30000, True) for n in range(34, 44)}
    state["rare"] = {**state["light"], "since": 33}
    assert brake.paused(brake.step(state, ["heavy", "light", "rare"], runs, 43)[0]) == ["heavy"]


def test_the_rule_blind_to_the_cost_gives_way_to_the_cost():
    pays, costs = {n: run(5000, 1) for n in (1, 2, 3)}, {n: run(asked=n == 3) for n in (1, 2, 3)}
    blind = {"t"}
    assert brake.paused(brake.step({}, ["t"], pays, 3, stopped=blind)[0]) == []
    assert brake.step({}, ["t"], costs, 3, stopped=blind)[0]["t"]["reason"] == brake.BALANCE
    assert brake.paused(brake.step({}, ["t"], {}, 3, stopped=blind)[0]) == ["t"]                 # nothing measured


def test_malformed_entries_are_left_out():
    bad = {1: {}, 2: {"tools": None}, 3: {"tools": {"t": {"calls": 1}}}, 4: "x", 5: {**run(), "expand": None},
           6: {**run(), "usage": [[1, 2]]}, 7: {**run(), "cut": None}, 8: {**run(asked=1), "expand": {"by_tool": {"t": None}}}, 9: run()}
    assert list(brake.usable(bad)) == [9]
    good, _ = brake.step({}, ["t"], {n: run(asked=1) for n in (1, 2, 3)}, 3)
    assert brake.known(good) == good
    assert brake.known("x") == {} and brake.known({"t": None, "u": {"status": "paused"}, "v": {**good["t"], "retry_at": None}}) == {}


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
    tt = AutoTrim(tmp_path, min_runs=3, adaptive=Adaptive(promote=False))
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
    tt = AutoTrim(tmp_path, min_runs=3, adaptive=Adaptive(promote=False))
    seen = [one(tt, k, ["data[].method"] if k < 10 else ()) is not None for k in range(1, 30)]
    assert all(seen[16:]) and state(tmp_path)["brake"]["list"]["status"] == "on" and state(tmp_path)["off"] == []


def test_the_state_survives_a_restart_and_an_old_switch_off_gets_a_trial(tmp_path):
    tt = AutoTrim(tmp_path, min_runs=3, adaptive=Adaptive(promote=False))
    for k in range(1, 8):
        one(tt, k, ["data[].method"])
    before = state(tmp_path)
    assert before["off"] == ["list"]
    tt = AutoTrim(tmp_path, min_runs=3, adaptive=Adaptive(promote=False))
    assert one(tt, 8) is None and state(tmp_path)["brake"]["list"]["retry_at"] == before["brake"]["list"]["retry_at"]
    old = state(tmp_path)                                             # as 1.8 wrote it: switched off, no brake
    del old["brake"]
    (tmp_path / "state.json").write_text(json.dumps(old))
    tt = AutoTrim(tmp_path, min_runs=3, adaptive=Adaptive(promote=False))
    seen = [one(tt, k) is not None for k in range(9, 24)]
    assert seen == [False] * 11 + [True] * 4


def test_without_the_brake_nothing_changes(tmp_path):
    tt = AutoTrim(tmp_path, min_runs=3, adaptive=Adaptive(brake=False, promote=False))
    seen = [one(tt, k, ["data[].method"]) is not None for k in range(1, 30)]
    assert seen == [False] * 3 + [True] * 4 + [False] * 22                                # up to 1.8: off for good
    assert "brake" not in state(tmp_path) and "brake" not in json.loads((tmp_path / "report.json").read_text())


@pytest.mark.parametrize("adaptive", [{"brake": False, "promote": False}, {"brake": False}])
def test_turning_the_brake_off_trims_again_what_it_stopped(tmp_path, adaptive):
    """Review of 1.9: the tool stayed in the list of those switched off for good, and `--no-brake` froze it."""
    tt = AutoTrim(tmp_path, min_runs=3, adaptive=Adaptive(promote=False))
    for k in range(1, 8):
        one(tt, k, ["data[].method"])
    assert state(tmp_path)["off"] == ["list"] and state(tmp_path)["brake"]["list"]["reason"] == brake.BALANCE
    tt = AutoTrim(tmp_path, min_runs=3, adaptive=Adaptive(**adaptive))
    assert state(tmp_path)["off"] == [] and "brake" not in state(tmp_path)
    assert all(one(tt, k) for k in range(8, 16))                                          # from the first call, and on


def test_a_savings_file_of_another_shape_does_not_stop_learning(tmp_path):
    tt = AutoTrim(tmp_path, min_runs=3)
    for k in range(1, 8):
        one(tt, k, ["data[].method"])
    saved, st = json.loads((tmp_path / "savings.json").read_text()), state(tmp_path)
    for entry in ({"tools": {"list": {"calls": 1}}}, {"tools": None}, {"tools": {}, "expand": None}, None):
        saved["runs"]["run-0002"] = entry
        (tmp_path / "savings.json").write_text(json.dumps(saved))
        (tmp_path / "state.json").write_text(json.dumps({**st, "brake": {"list": None}, "report_pending": True}))
        assert AutoTrim(tmp_path, min_runs=3).learner.state["off"] == ["list"]


def test_a_run_open_while_the_cut_is_corrected_does_not_judge_the_new_one(tmp_path):
    from tracetrim.auto import Run
    tt = AutoTrim(tmp_path, min_runs=3, adaptive=Adaptive(promote=True))
    for k in range(1, 5):
        one(tt, k, ["data[].method"] if k > 3 else ())
    sessions = [Run() for _ in range(4)]
    for j, r in enumerate(sessions):
        with tt.learner.use_run(r):
            about = split_notice(tt.output("list", {"k": 10 + j}, payload(10 + j)))[1]
            tt.expand({"call_id": about["call_id"], "fields": ["data[].method"]})
    for j, r in enumerate(sessions):
        with tt.learner.use_run(r):
            tt.done(f"Totals: {', '.join(str(1000 + (10 + j) * 10 + i) for i in range(12))} for in_{10 + j}0.")
    runs = json.loads((tmp_path / "savings.json").read_text())["runs"]
    assert [runs[f"run-000{n}"]["cut"] for n in (3, 5, 6, 7, 8)] == [{}] + [{"list": "current"}] + [{"list": "earlier"}] * 3
    assert state(tmp_path)["off"] == [] and all(one(tt, 60 + i) for i in range(4))


def test_without_the_counts_a_trial_still_ends(tmp_path):
    tt = AutoTrim(tmp_path, min_runs=3, adaptive=Adaptive(promote=False), breakdown=False)
    seen = [one(tt, k, ["data[].method"] if k < 10 else ()) is not None for k in range(1, 30)]
    assert seen[3:7] == [True] * 4 and not seen[7]                                        # the switch-off rule
    assert all(seen[18:]) and state(tmp_path)["brake"]["list"]["status"] == "on"
    # And over counts written before: they say nothing of now.
    tt = AutoTrim(tmp_path / "b", min_runs=3, adaptive=Adaptive(promote=False))
    for k in range(1, 7):
        one(tt, k)
    tt = AutoTrim(tmp_path / "b", min_runs=3, adaptive=Adaptive(promote=False), breakdown=False)
    assert [one(tt, k, ["data[].method"]) is not None for k in range(7, 14)].index(False) <= 4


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
    assert constants({"data": [{"t": ["vip", "vip"]}, {"t": []}]}, ["data[].t[]"]) == {}                # a list's elements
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


@pytest.mark.parametrize("values", [False, True])
def test_a_name_with_an_equals_sign_is_still_a_name(values):
    out = json.dumps({"data": [{"id": f"in_{i}", "total": i, "a=b": ["x"], "k=v": 5, "c=d": None, "note": "long words here " * 9} for i in range(9)]})
    t = trimmer(hidden_values=values)
    t.policy.projection.seen["list"] |= {"data[].a=b[]", "data[].c=d", "data[].k=v"}
    t.policy.projection.keep["list"].add("data[].k=v")
    obs = t.observe("list", out)
    for name in ("data[].a=b", "data[].k=v", "data[].c=d", *(["data[].c=d=null"] if values else [])):
        assert not t.recover(obs.call_id, [name])[0].startswith("Error"), name
    assert t.recover(obs.call_id, ["data[].id=x"])[0].startswith("Error")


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
    cli.main([*base, "--auto", "w", "--no-hidden-values"])
    assert seen == [(True, None), (False, True), (True, False)]
    for option in ("--no-brake", "--hidden-values"):
        with pytest.raises(SystemExit, match="--auto"):
            cli.main([*base, option])


def test_the_values_are_on_in_automatic_mode_only(tmp_path):
    from tracetrim import proxy
    config = tmp_path / "c.json"
    config.write_text('{"format": "tracetrim/config@1", "tools": {}}')
    engines = []
    real = proxy.Engine
    for given, auto_dir, expected in ((None, True, True), (False, True, False), (None, False, False), (True, False, True)):
        with pytest.MonkeyPatch.context() as m:
            m.setattr(proxy, "Engine", lambda *a, **k: engines.append(real(*a, **k)) or engines[-1])
            proxy._server(proxy.Options(upstream_cmd="true", quiet=True, hidden_values=given,
                                        **({"auto_dir": str(tmp_path / f"w{given}")} if auto_dir else {"config": str(config)})))
        assert engines[-1].policy.hidden_values is expected
    assert AutoTrim(tmp_path / "a").engine.policy.hidden_values and not AutoTrim(tmp_path / "b", hidden_values=False).engine.policy.hidden_values
