"""The scenarios of the independent review of 1.8 (REVISIONE-18), written by the reviewer and kept in the suite.

Finding 1: `tracetrim promotions` relearned without `keep_foreign_text` and dropped it from the config. Finding 2: the
option, turned on over a work directory learned without it, applied only from the next closing. P1: the same command
also dropped `keep_fields` (since 1.5) and the prices of the cost section (since 1.7). P2: a tool output quoting a
special-token marker failed the call (since 1.0). Minor 4: a tool name with a colon. The other tests check the
interactions the review went through (revert, expand requests, previews, notice="json", keep_fields, min_runs,
switch-off)."""

import gc
import json

import pytest

from tracetrim.auto import AutoTrim
from tracetrim.cli import main
from tracetrim.engine import MARK
from tracetrim.evidence import Adaptive
from tracetrim.runtime import Policy

REASON = "Your card has insufficient funds."
NOTE = "Pagamento rifiutato dalla banca, il cliente ha ricevuto una email automatica con le istruzioni per pagare. " * 3
ANSWER = "Il pagamento ch_0 di 2900 non è andato a buon fine: la carta non aveva fondi sufficienti, run {}"
FIELD = "data[].failure_message"


def output(n=3, note=NOTE) -> str:
    return json.dumps({"data": [{"id": f"ch_{i}", "amount": 2900, "failure_message": REASON, "note": note,
                                 "memo": "Promemoria interno per il reparto amministrativo, da non inviare al cliente."}
                                for i in range(n)]})


def cid(sent: str) -> str:
    return sent.rsplit("call_id=", 1)[1].split()[0]


def config(work) -> dict:
    return json.loads((work / "report.config.json").read_text())


def visible(sent: str) -> str:
    return sent.split(MARK)[0]


def learned(work, **kw) -> AutoTrim:
    tt = AutoTrim(work, min_runs=2, **kw)
    for i in range(2):
        tt.output("t", {"q": i}, output())
        tt.done(ANSWER.format(i))
    assert tt.trimming
    return tt


# -- finding 1: `tracetrim promotions` relearned without the option ------------------------------------------------

def test_promotions_revert_keeps_the_option_in_the_config(tmp_path):
    """The option on, a promotion (the memo asked for by name in two runs), the process stopped, then
    `tracetrim promotions --revert`: the command relearns by itself and rewrites the config."""
    tt = learned(tmp_path, keep_foreign_text=True, adaptive=Adaptive(promote=True))
    assert config(tmp_path)["keep_foreign"] == {"t": [FIELD]}
    for i in (2, 3):
        sent = tt.output("t", {"q": i}, output())
        assert REASON in visible(sent)
        tt.expand({"call_id": cid(sent), "fields": ["data[].memo"]})
        tt.done(ANSWER.format(i))
    assert config(tmp_path)["auto"]["promoted"] == {"t": ["data[].memo"]}
    del tt
    gc.collect()
    main(["promotions", str(tmp_path), "--revert", "t", "data[].memo"])
    c = config(tmp_path)
    assert c["auto"]["promoted"] == {}
    # The option the work directory was learned with must survive the command's relearning.
    assert c.get("keep_foreign_text") is True and c.get("keep_foreign") == {"t": [FIELD]}


def test_after_promotions_revert_proxy_config_and_apply_still_keep_the_field(tmp_path):
    tt = learned(tmp_path, keep_foreign_text=True, adaptive=Adaptive(promote=True))
    for i in (2, 3):
        sent = tt.output("t", {"q": i}, output())
        tt.expand({"call_id": cid(sent), "fields": ["data[].memo"]})
        tt.done(ANSWER.format(i))
    del tt
    gc.collect()
    main(["promotions", str(tmp_path), "--revert", "t", "data[].memo"])
    assert REASON in Policy.load(tmp_path / "report.config.json").apply("t", output())


def test_after_promotions_revert_automatic_mode_with_the_option_still_keeps_the_field(tmp_path):
    tt = learned(tmp_path, keep_foreign_text=True, adaptive=Adaptive(promote=True))
    for i in (2, 3):
        sent = tt.output("t", {"q": i}, output())
        tt.expand({"call_id": cid(sent), "fields": ["data[].memo"]})
        tt.done(ANSWER.format(i))
    del tt
    gc.collect()
    main(["promotions", str(tmp_path), "--revert", "t", "data[].memo"])
    again = AutoTrim(tmp_path, min_runs=2, keep_foreign_text=True, adaptive=Adaptive(promote=True))
    assert REASON in visible(again.output("t", {"q": 9}, output()))        # the first run after the command


def test_after_promotions_revert_the_report_does_not_say_the_option_is_off(tmp_path):
    tt = learned(tmp_path, keep_foreign_text=True, adaptive=Adaptive(promote=True))
    for i in (2, 3):
        sent = tt.output("t", {"q": i}, output())
        tt.expand({"call_id": cid(sent), "fields": ["data[].memo"]})
        tt.done(ANSWER.format(i))
    del tt
    gc.collect()
    main(["promotions", str(tmp_path), "--revert", "t", "data[].memo"])
    lang = json.loads((tmp_path / "report.json").read_text())["languages"]
    assert lang["kept"] is True


# -- interactions that must hold (checks, not findings) -------------------------------------------------------

def test_a_reverted_foreign_field_is_never_kept(tmp_path):
    """The foreign field itself promoted (asked for by name twice), then reverted while no process runs: with the
    option on, the next relearning does not keep it for its language."""
    tt = learned(tmp_path, adaptive=Adaptive(promote=True))               # option off: the field is hidden
    for i in (2, 3):
        sent = tt.output("t", {"q": i}, output())
        assert REASON not in visible(sent)
        tt.expand({"call_id": cid(sent), "fields": [FIELD]})
        tt.done(ANSWER.format(i))
    assert config(tmp_path)["auto"]["promoted"] == {"t": [FIELD]}
    del tt
    gc.collect()
    main(["promotions", str(tmp_path), "--revert", "t", FIELD])
    on = AutoTrim(tmp_path, min_runs=2, keep_foreign_text=True, adaptive=Adaptive(promote=True))
    assert REASON not in visible(on.output("t", {"q": 5}, output()))
    on.done(ANSWER.format(5))
    assert FIELD not in config(tmp_path).get("keep_foreign", {}).get("t", [])
    assert REASON not in visible(on.output("t", {"q": 6}, output()))
    on.done(ANSWER.format(6))
    lang = json.loads((tmp_path / "report.json").read_text())["languages"]
    assert [(f["field"], f["kept"]) for f in lang["fields"]] == [(FIELD, False)]


def test_requests_for_a_field_kept_for_its_language_are_settled(tmp_path):
    """Option off: the agent asks for the reason in two runs (no promotion). Option on: the next relearning keeps the
    field, records it as resumed, and the tool's counts start again."""
    tt = learned(tmp_path, adaptive=Adaptive(promote=False))
    for i in (2, 3):
        sent = tt.output("t", {"q": i}, output())
        tt.expand({"call_id": cid(sent), "fields": [FIELD]})
        tt.done(ANSWER.format(i))
    st = json.loads((tmp_path / "state.json").read_text())
    assert st["expanded"].get("t")
    del tt
    gc.collect()
    on = AutoTrim(tmp_path, min_runs=2, keep_foreign_text=True, adaptive=Adaptive(promote=False))
    on.output("t", {"q": 4}, output())
    on.done(ANSWER.format(4))
    ev = json.loads((tmp_path / "evidence.json").read_text())
    assert [(r["tool"], r["field"]) for r in ev["resumed"]] == [("t", FIELD)]
    st = json.loads((tmp_path / "state.json").read_text())
    assert not st["expanded"].get("t")


def test_option_on_then_off_keeps_nothing_before_the_relearning_proxy_engine(tmp_path):
    from tracetrim.auto import Learner
    from tracetrim.contract import ToolCall, ToolResult
    from tracetrim.engine import Engine
    learned(tmp_path, keep_foreign_text=True)
    gc.collect()
    eng = Engine(Learner(tmp_path, 2, idle_seconds=None), compact=True)
    assert REASON not in visible(eng.observe(ToolCall("t", {"q": 1}), ToolResult(output())).text)


def test_option_off_by_default_text_preview_shows_the_start_and_on_shows_the_whole(tmp_path):
    off = learned(tmp_path / "off")
    sent = off.output("t", {"q": 9}, output())
    line = sent.split(MARK)[1]
    assert REASON[:20] in line                                            # the preview of 1.5
    on = learned(tmp_path / "on", keep_foreign_text=True)
    sent = on.output("t", {"q": 9}, output())
    assert REASON in visible(sent) and "failure_message" not in sent.split(MARK)[1]


def test_notice_json_with_the_option(tmp_path):
    on = learned(tmp_path, keep_foreign_text=True, notice="json")
    sent = on.output("t", {"q": 9}, output())
    d = json.loads(sent)
    assert d["data"][0]["failure_message"] == REASON
    assert "failure_message" not in json.dumps(d.get("_tracetrim", d.get("tracetrim", {})))


def test_keep_fields_union(tmp_path):
    on = learned(tmp_path, keep_foreign_text=True, keep_fields={"t": ["data[].memo"]})
    sent = visible(on.output("t", {"q": 9}, output()))
    assert REASON in sent and "Promemoria" in sent
    c = config(tmp_path)
    assert c["keep_fields"] == {"t": ["data[].memo"]} and c["keep_foreign"] == {"t": [FIELD]}
    # A field kept by hand is never listed as kept for its language.
    lang = json.loads((tmp_path / "report.json").read_text())["languages"]
    assert [f["field"] for f in lang["fields"]] == [FIELD]


def test_hand_kept_foreign_field_is_not_listed(tmp_path):
    on = learned(tmp_path, keep_foreign_text=True, keep_fields={"t": [FIELD]})
    c = config(tmp_path)
    assert c.get("keep_foreign") == {} and json.loads((tmp_path / "report.json").read_text())["languages"]["fields"] == []
    assert REASON in visible(on.output("t", {"q": 9}, output()))


def test_not_ready_yet_writes_no_trimming_but_names_the_field(tmp_path):
    tt = AutoTrim(tmp_path, min_runs=5, keep_foreign_text=True)
    for i in range(2):
        tt.output("t", {"q": i}, output())
        tt.done(ANSWER.format(i))
    assert not tt.trimming
    c = config(tmp_path)
    assert c["tools"] == {} and c["auto"]["applied"] is False
    lang = json.loads((tmp_path / "report.json").read_text())["languages"]
    assert [f["field"] for f in lang["fields"]] == [FIELD]


# -- finding 2: turned on later, applied only from the next relearning -------------------------------------------------------

def test_turning_the_option_on_applies_before_the_next_relearning(tmp_path):
    """The report warns; the operator restarts with the option on. In automatic mode `keep_fields` applies at once (the
    option decides); `keep_foreign_text` waited for a run to close, and now relearns at start."""
    learned(tmp_path)
    gc.collect()
    on = AutoTrim(tmp_path, min_runs=2, keep_foreign_text=True)
    assert REASON in visible(on.output("t", {"q": 9}, output()))


def test_keep_fields_by_contrast_applies_at_once(tmp_path):
    learned(tmp_path)
    gc.collect()
    on = AutoTrim(tmp_path, min_runs=2, keep_fields={"t": [FIELD]})
    assert REASON in visible(on.output("t", {"q": 9}, output()))


# -- P1 (since 1.5): `tracetrim promotions` rewrote the config without keep_fields ------------------------------

def test_promotions_revert_keeps_keep_fields_in_the_config(tmp_path):
    tt = learned(tmp_path, keep_fields={"t": [FIELD]}, adaptive=Adaptive(promote=True))
    for i in (2, 3):
        sent = tt.output("t", {"q": i}, output())
        tt.expand({"call_id": cid(sent), "fields": ["data[].memo"]})
        tt.done(ANSWER.format(i))
    assert config(tmp_path)["keep_fields"] == {"t": [FIELD]}
    del tt
    gc.collect()
    main(["promotions", str(tmp_path), "--revert", "t", "data[].memo"])
    assert config(tmp_path).get("keep_fields") == {"t": [FIELD]}


# -- a tool switched off in the same relearning -----------------------------------------------------------

def test_a_tool_switched_off_in_the_same_relearning_leaves_the_section_and_the_config(tmp_path):
    tt = AutoTrim(tmp_path, min_runs=2, keep_foreign_text=True)
    for i in range(2):
        tt.output("t", {"q": i}, output())
        tt.output("u", {"q": i}, output())
        tt.done(ANSWER.format(i))
    c = config(tmp_path)
    assert c["keep_foreign"] == {"t": [FIELD], "u": [FIELD]}
    switched = None
    for i in range(2, 14):
        sent = tt.output("t", {"q": i}, output())
        tt.output("u", {"q": i}, output())
        if MARK in sent:
            tt.expand({"call_id": cid(sent), "fields": ["*"]})
        tt.done(ANSWER.format(i))
        st = json.loads((tmp_path / "state.json").read_text())
        if st["off"]:
            switched = i
            break
    assert switched is not None
    c = config(tmp_path)
    assert c["auto"]["switched_off"] == ["t"] and "t" not in c["tools"]
    assert c["keep_foreign"] == {"u": [FIELD]}
    lang = json.loads((tmp_path / "report.json").read_text())["languages"]
    assert [(f["tool"], f["field"], f["kept"]) for f in lang["fields"]] == [("u", FIELD, True)]
    assert "_off" not in lang
    sent = tt.output("t", {"q": 99}, output())
    assert MARK not in sent and REASON in sent


# -- minor findings and P1, P2
def test_a_tool_name_with_a_colon_is_kept_for_its_language(tmp_path):
    """Gemini allows `:` and `.` in function names; the section keys fields as `tool:path` and splits on the first
    colon, so the tool and the field come out wrong and nothing is kept."""
    tt = AutoTrim(tmp_path, min_runs=2, keep_foreign_text=True)
    for i in range(2):
        tt.output("billing:list_charges", {"q": i}, output())
        tt.done(ANSWER.format(i))
    c = json.loads((tmp_path / "report.config.json").read_text())
    assert c["keep_foreign"] == {"billing:list_charges": [FIELD]}
    assert REASON in visible(tt.output("billing:list_charges", {"q": 9}, output()))


def test_the_italian_share_sentence_takes_the_right_article():
    from tracetrim import report as rp
    text = rp.L["lang_share"][1].format(share="0,9%")
    assert not text.startswith("Valgono il 0")          # «lo 0,9%», «l'1,2%», «l'8%»: the article changes with the number


def test_a_special_token_in_a_tool_output_does_not_fail_the_call(tmp_path):
    """P2 (since 1.0): a tool output that quotes «<|endoftext|>» (an issue or a page about LLMs) makes
    `AutoTrim.output` raise, and the proxy answer the call with an MCP error: tiktoken's `encode` refuses special
    tokens unless told otherwise (measure.counter / measure.tokenizer)."""
    tt = AutoTrim(tmp_path, min_runs=2)
    text = json.dumps({"data": [{"id": "i1", "body": "The model stops at the <|endoftext|> token, then the reply ends."}]})
    assert "endoftext" in tt.output("issue", {"q": 1}, text)


def test_promotions_revert_keeps_the_prices_of_the_cost_section(tmp_path):
    """P1 (since 1.7): the relearning of `tracetrim promotions` has no prices, and the report's cost section falls
    back to the share of the input."""
    import gc
    from tracetrim.cli import main
    from tracetrim.evidence import Adaptive
    prices = {"input": 2.5, "cached": 0.25, "output": 15}
    tt = AutoTrim(tmp_path, min_runs=2, adaptive=Adaptive(promote=True), prices=prices)
    for i in range(4):
        tt.usage(input_tokens=1000, output_tokens=50)
        sent = tt.output("t", {"q": i}, output())
        tt.usage(input_tokens=1400, output_tokens=30)
        if i >= 2:
            tt.expand({"call_id": cid(sent), "fields": ["data[].memo"]})
        tt.done(ANSWER.format(i))
    before = json.loads((tmp_path / "report.json").read_text())["costs"]
    del tt
    gc.collect()
    main(["promotions", str(tmp_path), "--revert", "t", "data[].memo"])
    after = json.loads((tmp_path / "report.json").read_text())["costs"]
    assert after.get("prices") == before.get("prices") and before.get("prices")
