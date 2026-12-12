"""Tools in one language, answers in another (1.8, tracetrim.languages): the report names the free-text fields the
projection removes while they are written in another language than the answers, and `keep_foreign_text` keeps them.

The case of the paper (Study 2): the reason of a declined payment comes in English, the agent writes it in Italian,
usage detection does not see the use, and the field is removed."""
import json
import sys
from pathlib import Path

import pytest

from tracetrim import languages
from tracetrim.auto import AutoTrim
from tracetrim.engine import MARK
from tracetrim.projection import Projection
from tracetrim.runtime import Policy
from tracetrim.traces import load

ROOT = Path(__file__).resolve().parent.parent

REASON = "Your card has insufficient funds."
NOTE = "Pagamento rifiutato dalla banca, il cliente ha ricevuto una email automatica con le istruzioni per pagare. " * 3
ANSWER = "Il pagamento ch_0 di 2900 non è andato a buon fine: la carta non aveva fondi sufficienti, run {}"


NOTE_EN = "The payment was declined by the bank, and the customer got an automatic email with the steps to pay. " * 3


def output(n=3, note=NOTE) -> str:
    return json.dumps({"data": [{"id": f"ch_{i}", "amount": 2900, "failure_message": REASON, "note": note}
                                for i in range(n)]})


def trace(tmp_path, name, outputs, answer) -> object:
    lines = [{"kind": "prompt", "text": "Rispondi ai ticket"}]
    lines += [{"kind": "call", "tool": "t", "arguments": "{}", "output": o} for o in outputs]
    if answer is not None:
        lines.append({"kind": "message", "text": answer})
    p = tmp_path / f"{name}.jsonl"
    p.write_text("".join(json.dumps(x) + "\n" for x in lines))
    return load(p)


PROJ = Projection("prudent", "full", {"t": {"data[].id", "data[].amount"}},
                  {"t": {"data[].id", "data[].amount", "data[].failure_message", "data[].note"}})


def count(text):
    return len(text.split())


# -- the detector -------------------------------------------------------------------------------------------------

def test_the_detector_is_the_one_measured_in_protocol_v6b():
    sys.path.insert(0, str(ROOT))
    from experiments.v6b import language as measured
    assert languages.FUNCTION_WORDS == measured.FUNCTION_WORDS
    assert (languages.MIN_WORDS, languages.MIN_HITS, languages.MARGIN, languages.MIN_HAN, languages.HAN_SHARE) == (
        measured.MIN_WORDS, measured.MIN_HITS, measured.MARGIN, measured.MIN_HAN, measured.HAN_SHARE)
    texts = [REASON, NOTE, "Pro plan, monthly", "not_subject_to_tax", "https://x.example/a?hl=it&q=la+de",
             "La carte a été refusée pour fonds insuffisants.", "您的银行卡余额不足，付款被拒绝。",
             "Die Karte wurde wegen fehlender Deckung abgelehnt.", "3f2a9cde0b1c deadbeef", ""]
    for t in texts:
        assert languages.detect(t) == measured.detect(t) and languages.is_free_text(t) == measured.is_free_text(t)


# -- one run, the summary -------------------------------------------------------------------------------------------

def test_a_removed_field_in_another_language_is_named(tmp_path):
    t = trace(tmp_path, "r1", [output()], ANSWER.format(1))
    r = languages.run(t, languages.removal(PROJ), count)
    assert r["answer_language"] == "it" and list(r["foreign_removed_fields"]) == [("t", "data[].failure_message")]
    f = r["foreign_removed_fields"][("t", "data[].failure_message")]
    assert f == {"language": "en", "values": 3, "tokens": 3 * count(REASON)}
    # the Italian note is removed too, but in the answer's language: not named


@pytest.mark.parametrize("why", ["same language", "no answer language", "kept by hand", "tool not trimmed",
                                 "field kept by learning"])
def test_nothing_is_named_when_the_field_stays_or_shares_the_language(tmp_path, why):
    answer = {"same language": "The payment ch_0 failed: the card was declined, as the bank said to us."}.get(
        why, ANSWER.format(1))
    if why == "no answer language":
        answer = "ch_0 2900"
    proj, trimmed, kept = PROJ, None, None
    if why == "kept by hand":
        kept = {"t": {"data[].failure_message"}}
    if why == "tool not trimmed":
        trimmed = set()
    if why == "field kept by learning":
        proj = Projection("prudent", "full", {"t": {"data[].id", "data[].failure_message"}}, PROJ.seen)
    t = trace(tmp_path, "r", [output(note=NOTE_EN if why == "same language" else NOTE)], answer)
    assert languages.run(t, languages.removal(proj, trimmed, kept), count)["foreign_removed_fields"] == {}


def test_the_summary_counts_runs_with_an_answer_and_the_share_of_tokens(tmp_path):
    runs = [trace(tmp_path, f"r{i}", [output()], ANSWER.format(i)) for i in range(3)]
    runs.append(trace(tmp_path, "open", [output()], None))           # no answer: not a run of the summary
    s = languages.summarise(runs, languages.removal(PROJ), count)
    assert s["runs"] == 3 and s["answers"] == {"it": 3} and s["runs_with_foreign_removed"] == 3
    assert s["fields"] == [{"tool": "t", "field": "data[].failure_message", "runs": 3, "values": 9,
                            "tokens": 9 * count(REASON), "language": "en"}]
    assert s["share"] == pytest.approx(9 * count(REASON) / (9 * count(REASON) + 9 * count(NOTE)))
    assert languages.fields_of(s) == {"t": ["data[].failure_message"]}


def test_a_json_answer_is_read_by_its_texts():
    class T:
        events = [type("E", (), {"kind": "message", "text": '```json\n{"diagnosi": "La carta è stata rifiutata '
                                 'per fondi insufficienti", "customer_id": "cus_123"}\n```'})()]
    assert languages.detect(languages.answer_text(T())) == "it"


# -- the runtime policy -----------------------------------------------------------------------------------------------

def config(**extra):
    return {"format": "tracetrim/config@1", "tools": {"t": {"trim": "auto", "expand": True}}, **extra}


def test_the_policy_keeps_the_recorded_fields_only_when_the_option_is_on():
    kept = Policy(config(keep_foreign_text=True, keep_foreign={"t": ["data[].failure_message"]}), PROJ)
    assert REASON in kept.apply("t", output())
    off = Policy(config(keep_foreign_text=False, keep_foreign={"t": ["data[].failure_message"]}), PROJ)
    plain = Policy(config(), PROJ)                                    # a config of 1.7: no key
    assert REASON not in off.apply("t", output()) and REASON not in plain.apply("t", output())
    assert kept.learned_projection.keep == PROJ.keep                  # the learned projection is not changed


def test_a_config_of_1_8_read_as_1_7_reads_it_ignores_the_keys():
    """1.7's Policy reads only the keys it knows: written here as it does, from `keep_fields` alone."""
    c = config(keep_foreign_text=True, keep_foreign={"t": ["data[].failure_message"]})
    older = Policy({k: v for k, v in c.items() if k not in ("keep_foreign_text", "keep_foreign")}, PROJ)
    assert REASON not in older.apply("t", output())


# -- automatic mode -------------------------------------------------------------------------------------------------

def learn(tmp_path, **kw) -> AutoTrim:
    tt = AutoTrim(tmp_path, min_runs=2, **kw)
    for i in range(2):
        tt.output("t", {"q": i}, output())
        tt.done(ANSWER.format(i))
    return tt


def test_automatic_mode_names_the_field_and_hides_it_by_default(tmp_path):
    tt = learn(tmp_path)
    assert tt.trimming
    report = json.loads((tmp_path / "report.json").read_text())
    lang = report["languages"]
    assert lang["kept"] is False and lang["runs"] == 2 and lang["answers"] == {"it": 2}
    assert [(f["tool"], f["field"], f["language"], f["runs"]) for f in lang["fields"]] == [
        ("t", "data[].failure_message", "en", 2)]
    config = json.loads((tmp_path / "report.config.json").read_text())
    assert "keep_foreign" not in config and "keep_foreign_text" not in config
    sent = tt.output("t", {"q": 9}, output())
    assert MARK in sent and REASON not in sent.split(MARK)[0]
    html = (tmp_path / "report.html").read_text()
    assert 'id="languages"' in html and "data[].failure_message" in html
    for lg in ("en", "it", "es", "fr", "zh"):
        assert f'<span lang="{lg}">' in html


def test_with_the_option_the_field_is_kept_and_recorded_for_proxy_config_and_apply(tmp_path):
    tt = learn(tmp_path, keep_foreign_text=True)
    config = json.loads((tmp_path / "report.config.json").read_text())
    assert config["keep_foreign_text"] is True and config["keep_foreign"] == {"t": ["data[].failure_message"]}
    sent = tt.output("t", {"q": 9}, output())
    assert MARK in sent and REASON in sent.split(MARK)[0]             # still trimmed, the reason visible
    assert REASON in Policy.load(tmp_path / "report.config.json").apply("t", output())
    lang = json.loads((tmp_path / "report.json").read_text())["languages"]
    assert lang["kept"] is True and lang["fields"][0]["kept"] is True
    learned = json.loads((tmp_path / "report.projection.json").read_text())
    assert "data[].failure_message" in learned["dropped"]["t"]        # learning still says it was not used
    plain = AutoTrim(tmp_path, min_runs=2)                            # same work directory, option off
    assert REASON not in plain.output("t", {"q": 10}, output()).split(MARK)[0]


def test_the_option_is_checked(tmp_path):
    with pytest.raises(ValueError, match="keep_foreign_text"):
        AutoTrim(tmp_path, min_runs=2, keep_foreign_text="yes")


def test_no_section_when_tools_and_answers_share_a_language(tmp_path):
    tt = AutoTrim(tmp_path, min_runs=2)
    for i in range(2):
        tt.output("t", {"q": i}, output(note=NOTE_EN))
        tt.done(f"The payment ch_0 of 2900 failed, as the bank told us in run {i}.")
    assert json.loads((tmp_path / "report.json").read_text())["languages"]["fields"] == []
    assert 'id="languages"' not in (tmp_path / "report.html").read_text()


# -- command line -----------------------------------------------------------------------------------------------------

def test_tracetrim_report_names_the_fields_and_writes_the_option_in_its_config(tmp_path):
    from tracetrim import cli
    paths = []
    for i in range(3):
        trace(tmp_path, f"r{i}", [output()], ANSWER.format(i))
        paths.append(str(tmp_path / f"r{i}.jsonl"))
    out = tmp_path / "rep" / "report.html"
    cli.main(["report", *paths, "-o", str(out)])
    d = json.loads(out.with_suffix(".json").read_text())
    assert "t" in d["config"]["tools"] and "keep_foreign" not in d["config"]
    assert [f["field"] for f in d["languages"]["fields"]] == ["data[].failure_message"]
    cli.main(["report", *paths, "-o", str(out), "--keep-foreign-text"])
    c = json.loads(out.with_suffix(".config.json").read_text())
    assert c["keep_foreign_text"] is True and c["keep_foreign"] == {"t": ["data[].failure_message"]}
    assert REASON in Policy.load(out.with_suffix(".config.json")).apply("t", output())


def test_the_proxy_option_needs_automatic_mode(tmp_path):
    from tracetrim import cli
    with pytest.raises(SystemExit, match="needs --auto"):
        cli.main(["proxy", "--upstream-cmd", "python -m nothing", "--keep-foreign-text"])


def test_langgraph_passes_the_option_to_automatic_mode(tmp_path):
    pytest.importorskip("langgraph")
    from tracetrim.langgraph import TraceTrim
    assert TraceTrim(tmp_path / "on", keep_foreign_text=True).auto.learner.keep_foreign_text is True
    assert TraceTrim(tmp_path / "off").auto.learner.keep_foreign_text is False
