"""Second round of the review of 1.8 (REVISIONE-18b): scenarios against the fixes of 8da9296, written by the reviewer
and kept in the suite. Finding 1: the proxy still counted with `encode` (P2 left in `proxy.Live`). Finding 2: the start
relearning wrote the report without the prices. Minor 3: an unreadable config at start with the option on. Minor 4:
`tracetrim promotions` dropped `idle_seconds`."""
import gc
import json
import os

import pytest

from tracetrim import auto as auto_mod
from tracetrim import store
from tracetrim.auto import AutoTrim
from tracetrim.cli import main
from tracetrim.engine import MARK
from tracetrim.runtime import Policy

REASON = "Your card has insufficient funds."
NOTE = "Pagamento rifiutato dalla banca, il cliente ha ricevuto una email automatica con le istruzioni per pagare. " * 3
ANSWER = "Il pagamento ch_0 di 2900 non è andato a buon fine: la carta non aveva fondi sufficienti, run {}"
FIELD = "data[].failure_message"
SPECIAL = "The model stops at the <|endoftext|> token, and the reply is cut short before the end of the page."


def output(n=3, reason=REASON) -> str:
    return json.dumps({"data": [{"id": f"ch_{i}", "amount": 2900, "failure_message": reason, "note": NOTE,
                                 "memo": "Promemoria interno per il reparto amministrativo, da non inviare al cliente."}
                                for i in range(n)]})


def visible(sent: str) -> str:
    return sent.split(MARK)[0]


def cid(sent: str) -> str:
    return sent.rsplit("call_id=", 1)[1].split()[0]


def config(work) -> dict:
    return json.loads((work / "report.config.json").read_text())


def learned(work, n=2, **kw) -> AutoTrim:
    tt = AutoTrim(work, min_runs=kw.pop("min_runs", 2), **kw)
    for i in range(n):
        tt.output("t", {"q": i}, output())
        tt.done(ANSWER.format(i))
    return tt


@pytest.fixture
def relearns(monkeypatch):
    count = [0]
    original = auto_mod.Learner._relearn

    def counted(self):
        count[0] += 1
        return original(self)
    monkeypatch.setattr(auto_mod.Learner, "_relearn", counted)
    return count


# -- fix of finding 2: the relearning at start ---------------------------------------------------------------

def test_start_relearning_fires_once_and_only_when_owed(tmp_path, relearns):
    learned(tmp_path)
    gc.collect()
    relearns[0] = 0
    AutoTrim(tmp_path, min_runs=2)                                   # option off: nothing owed
    gc.collect()
    assert relearns[0] == 0
    on = AutoTrim(tmp_path, min_runs=2, keep_foreign_text=True)      # option on over a config without it
    assert relearns[0] == 1 and config(tmp_path)["keep_foreign_text"] is True
    assert REASON in visible(on.output("t", {"q": 9}, output()))
    del on
    gc.collect()
    AutoTrim(tmp_path, min_runs=2, keep_foreign_text=True)           # the config now records it: no relearning
    gc.collect()
    assert relearns[0] == 1
    AutoTrim(tmp_path, min_runs=2)                                   # turned off: nothing kept, no relearning
    gc.collect()
    assert relearns[0] == 1


def test_no_start_relearning_while_the_config_is_not_applied(tmp_path, relearns):
    learned(tmp_path, min_runs=5)
    gc.collect()
    relearns[0] = 0
    AutoTrim(tmp_path, min_runs=5, keep_foreign_text=True)
    assert relearns[0] == 0


def test_start_relearning_has_the_prices(tmp_path):
    """AutoTrim sets the learner's prices after the Learner's constructor, where the start relearning runs: the report
    the relearning writes has no prices (as for any relearning at start since 1.7, now also for this one)."""
    prices = {"input": 2.5, "cached": 0.25, "output": 15}
    tt = AutoTrim(tmp_path, min_runs=2, prices=prices)
    for i in range(3):
        tt.usage(input_tokens=1000, output_tokens=50)
        tt.output("t", {"q": i}, output())
        tt.usage(input_tokens=1400, output_tokens=30)
        tt.done(ANSWER.format(i))
    assert json.loads((tmp_path / "report.json").read_text())["costs"]["measure"] == "cost_share"
    del tt
    gc.collect()
    AutoTrim(tmp_path, min_runs=2, prices=prices, keep_foreign_text=True)
    costs = json.loads((tmp_path / "report.json").read_text())["costs"]
    assert costs["measure"] == "cost_share", costs["measure"]


def test_unreadable_config_at_start_with_the_option_on(tmp_path):
    """A config that cannot be read: `config_disagrees` takes it for owed (REVISIONE-14b-nonies) and the start relearning
    writes it again. The new read for the option is not guarded against OSError."""
    if os.geteuid() == 0:
        pytest.skip("root reads anything")
    learned(tmp_path)
    gc.collect()
    p = tmp_path / "report.config.json"
    p.chmod(0)
    try:
        off = AutoTrim(tmp_path, min_runs=2)                         # off: relearned, served
        assert off.trimming
    finally:
        if p.exists():
            p.chmod(0o644)
    del off
    gc.collect()
    learned(tmp_path / "b")
    gc.collect()
    q = tmp_path / "b" / "report.config.json"
    q.chmod(0)
    try:
        on = AutoTrim(tmp_path / "b", min_runs=2, keep_foreign_text=True)
        assert on.trimming
    finally:
        if q.exists():
            q.chmod(0o644)


def test_start_relearning_that_fails_stops_the_start(tmp_path, monkeypatch):
    """A write error during the start relearning (disk full): the constructor raises, as for the other start
    relearnings; before the fix this start served the config of before."""
    learned(tmp_path)
    gc.collect()
    real = store.write_atomic
    failed = []

    def full(path, text):
        if str(path).endswith("report.html") and not failed:
            failed.append(path)
            raise OSError(28, "No space left on device")
        return real(path, text)
    monkeypatch.setattr(store, "write_atomic", full)
    with pytest.raises(OSError):
        AutoTrim(tmp_path, min_runs=2, keep_foreign_text=True)
    gc.collect()
    on = AutoTrim(tmp_path, min_runs=2, keep_foreign_text=True)      # the next start goes through
    assert REASON in visible(on.output("t", {"q": 9}, output()))


def test_promotions_after_a_start_relearning_keeps_no_prices(tmp_path):
    """Chain: AutoTrim(prices) restarted with the option, stopped before closing a run; `tracetrim promotions`
    reads the prices from report.json, which the start relearning wrote without them."""
    from tracetrim.evidence import Adaptive
    prices = {"input": 2.5, "cached": 0.25, "output": 15}
    tt = AutoTrim(tmp_path, min_runs=2, prices=prices, adaptive=Adaptive(promote=True))
    for i in range(4):
        tt.usage(input_tokens=1000, output_tokens=50)
        sent = tt.output("t", {"q": i}, output())
        tt.usage(input_tokens=1400, output_tokens=30)
        if i >= 2:
            tt.expand({"call_id": cid(sent), "fields": ["data[].memo"]})
        tt.done(ANSWER.format(i))
    del tt
    gc.collect()
    AutoTrim(tmp_path, min_runs=2, prices=prices, adaptive=Adaptive(promote=True), keep_foreign_text=True)
    gc.collect()
    main(["promotions", str(tmp_path), "--revert", "t", "data[].memo"])
    costs = json.loads((tmp_path / "report.json").read_text())["costs"]
    assert costs["measure"] == "cost_share"


# -- fix of finding 1 and P1: tracetrim promotions -----------------------------------------------------------

def test_promotions_with_a_report_json_without_costs(tmp_path):
    from tracetrim.evidence import Adaptive
    tt = AutoTrim(tmp_path, min_runs=2, adaptive=Adaptive(promote=True), keep_foreign_text=True,
                  keep_fields={"t": ["data[].note"]})
    for i in range(4):
        sent = tt.output("t", {"q": i}, output())
        if i >= 2:
            tt.expand({"call_id": cid(sent), "fields": ["data[].memo"]})
        tt.done(ANSWER.format(i))
    del tt
    gc.collect()
    r = json.loads((tmp_path / "report.json").read_text())
    r.pop("costs", None)
    (tmp_path / "report.json").write_text(json.dumps(r))
    main(["promotions", str(tmp_path), "--revert", "t", "data[].memo"])
    c = config(tmp_path)
    assert c["keep_foreign_text"] is True and c["keep_fields"] == {"t": ["data[].note"]}
    assert REASON in visible(Policy.load(tmp_path / "report.config.json").apply("t", output()))


def test_promotions_keeps_the_idle_pause(tmp_path):
    """Pre-existing: the command's Learner has no idle_seconds, and the config it rewrites says None."""
    from tracetrim.auto import Learner
    from tracetrim.contract import ToolCall, ToolResult
    from tracetrim.engine import Engine
    from tracetrim.evidence import Adaptive
    eng = Engine(Learner(tmp_path, 2, idle_seconds=300, adaptive=Adaptive(promote=True)), compact=True)
    for i in range(4):
        obs = eng.observe(ToolCall("t", {"q": i}), ToolResult(output()))
        if i >= 2:
            eng.expand(cid(obs.text), ["data[].memo"])
        eng.close(ANSWER.format(i))
    assert config(tmp_path)["auto"]["idle_seconds"] == 300
    del eng
    gc.collect()
    main(["promotions", str(tmp_path), "--revert", "t", "data[].memo"])
    assert config(tmp_path)["auto"]["idle_seconds"] == 300


# -- P2: special tokens ------------------------------------------------------------------------------------

def test_counts_are_the_same_where_encode_worked():
    import tiktoken
    from tracetrim.measure import counter, tokenizer
    enc = tiktoken.get_encoding("o200k_base")
    count, unit = counter()
    tok = tokenizer()
    samples = ["", "plain", "€ 2.900,00 — «ciao» 你好 🙂", "<|endoftext", "|>", "<| endoftext |>", "\ud800 lone",
               json.dumps({"a": "<|fim_prefix|>"}), "x" * 5000]
    for s in samples:
        try:
            ref = len(enc.encode(s))
        except ValueError:
            continue
        assert count(s) == tok(s) == ref, s


def test_autotrim_expand_of_a_hidden_text_with_a_special_token(tmp_path):
    tt = AutoTrim(tmp_path, min_runs=2)
    for i in range(2):
        tt.output("t", {"q": i}, output(reason=SPECIAL))
        tt.done(ANSWER.format(i))
    assert tt.trimming
    sent = tt.output("t", {"q": 9}, output(reason=SPECIAL))
    assert "endoftext" not in visible(sent)
    got = tt.expand({"call_id": cid(sent), "fields": [FIELD]})
    assert "<|endoftext|>" in got


def test_proxy_live_counts_a_special_token_in_an_expand_result():
    """The proxy's log line for `expand` counts the returned text with `enc.encode` (proxy.Live), even with --quiet."""
    from tracetrim.proxy import Live
    live = Live(quiet=True)
    live.expand("c1", [FIELD], json.dumps({"data": [{"failure_message": SPECIAL}]}))


def test_proxy_live_counts_a_special_token_without_breakdown():
    """`--no-breakdown`: the engine gives no sizes and Live counts raw and sent itself."""
    from tracetrim.proxy import Live
    live = Live(quiet=True)
    live.call("t", SPECIAL, SPECIAL, None)


# -- finding 4: keys as pairs ------------------------------------------------------------------------------

def test_a_path_with_a_colon_is_kept_for_its_language(tmp_path):
    def out():
        return json.dumps({"meta": {"og:description": REASON + " Please contact your bank for more details today.",
                                    "id": "p1", "count": 3}})
    tt = AutoTrim(tmp_path, min_runs=2, keep_foreign_text=True)
    for i in range(2):
        tt.output("web.fetch:v1", {"q": i}, out())
        tt.done(f"La pagina p1 ha 3 elementi e non dice nulla di utile sul pagamento, run {i}")
    c = config(tmp_path)
    assert c["keep_foreign"] == {"web.fetch:v1": ["meta.og:description"]}, c.get("keep_foreign")
    assert REASON in visible(tt.output("web.fetch:v1", {"q": 9}, out()))
    lang = json.loads((tmp_path / "report.json").read_text())["languages"]
    assert [(f["tool"], f["field"]) for f in lang["fields"]] == [("web.fetch:v1", "meta.og:description")]


def test_tracetrim_report_with_a_colon_in_the_tool_name(tmp_path):
    paths = []
    for i in range(3):
        lines = [{"kind": "prompt", "text": "Rispondi ai ticket"},
                 {"kind": "call", "tool": "billing:list_charges", "arguments": "{}", "output": output()},
                 {"kind": "message", "text": ANSWER.format(i)}]
        p = tmp_path / f"r{i}.jsonl"
        p.write_text("".join(json.dumps(x) + "\n" for x in lines))
        paths.append(str(p))
    out = tmp_path / "rep" / "report.html"
    main(["report", *paths, "-o", str(out), "--keep-foreign-text"])
    c = json.loads(out.with_suffix(".config.json").read_text())
    assert c["keep_foreign"] == {"billing:list_charges": [FIELD]}
    assert REASON in visible(Policy.load(out.with_suffix(".config.json")).apply("billing:list_charges", output()))


def test_report_html_marks_a_reverted_field_and_renders_in_every_language(tmp_path):
    from tracetrim import report as rp
    d = {"languages": {"runs": 4, "answers": {"it": 4}, "runs_with_foreign_removed": 4, "foreign_tokens": 10,
                       "removed_tokens": 100, "share": 0.1, "kept": True,
                       "fields": [{"tool": "t", "field": FIELD, "language": "en", "runs": 4, "values": 12,
                                   "tokens": 10, "kept": False},
                                  {"tool": "t", "field": "data[].x", "language": "en", "runs": 2, "values": 2,
                                   "tokens": 3, "kept": True}]}}
    html = rp._languages_html(d)
    assert "removed (reverted)" in html and "tolto (revertito)" in html and "promotions --revert" in html
