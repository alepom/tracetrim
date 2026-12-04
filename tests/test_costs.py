"""1.7: the billed tokens of each turn, and what trimming can save at most (tracetrim.costs, AutoTrim.usage)."""
import json
from types import SimpleNamespace as NS

import pytest

from tracetrim.auto import AutoTrim
from tracetrim.costs import PARTS, Usage, check_prices, shares, split, usage_of

PAYLOAD = json.dumps({"items": [{"keyword": "spa weekend", "search_volume": 1600, "note": "internal remark"}]})


# ---------------------------------------------------------------- reading a provider's usage

def test_numbers():
    assert usage_of(input_tokens=100, output_tokens=20, cached_tokens=30) == Usage(100, 30, 20)
    assert usage_of(input_tokens="100", output_tokens=20) == Usage(100, 0, 20)


def test_openai_responses_object_and_dict():
    u = NS(input_tokens=1200, output_tokens=80, input_tokens_details=NS(cached_tokens=1024))
    assert usage_of(u) == Usage(1200, 1024, 80)
    assert usage_of(NS(id="resp_1", usage=u)) == Usage(1200, 1024, 80)          # the response itself
    assert usage_of({"input_tokens": 10, "output_tokens": 2}) == Usage(10, 0, 2)


def test_openai_chat_completions():
    u = {"prompt_tokens": 900, "completion_tokens": 50, "prompt_tokens_details": {"cached_tokens": 512}}
    assert usage_of(u) == Usage(900, 512, 50)
    assert usage_of({"usage": u}) == Usage(900, 512, 50)


def test_anthropic_input_does_not_include_the_cache():
    u = NS(input_tokens=40, cache_read_input_tokens=1000, cache_creation_input_tokens=200, output_tokens=70)
    assert usage_of(u) == Usage(1240, 1000, 70)


def test_gemini_output_includes_the_thoughts():
    u = NS(prompt_token_count=3000, cached_content_token_count=None, candidates_token_count=90, thoughts_token_count=400)
    assert usage_of(u) == Usage(3000, 0, 490)
    assert usage_of(NS(usage_metadata=u)) == Usage(3000, 0, 490)
    # as langchain-google-genai: server-side tools' prompt is input; a cached count above the prompt is dropped
    assert usage_of({"prompt_token_count": 3000, "tool_use_prompt_token_count": 200, "candidates_token_count": 10,
                     "cached_content_token_count": 2048}) == Usage(3200, 2048, 10)
    assert usage_of({"prompt_token_count": 100, "candidates_token_count": 10,
                     "cached_content_token_count": 900}) == Usage(100, 0, 10)


def test_langchain_usage_metadata():
    msg = NS(content="", usage_metadata={"input_tokens": 500, "output_tokens": 30, "input_token_details": {"cache_read": 100}})
    assert usage_of(msg) == Usage(500, 100, 30)


@pytest.mark.parametrize("bad", [{"foo": 1}, NS(bar=2)])
def test_an_unknown_usage_is_refused(bad):
    with pytest.raises(ValueError):
        usage_of(bad)


def test_impossible_numbers_are_refused():
    with pytest.raises(ValueError):
        usage_of(input_tokens=10, output_tokens=-1)
    with pytest.raises(ValueError):
        usage_of(input_tokens=10, output_tokens=1, cached_tokens=11)
    with pytest.raises(ValueError):
        usage_of(input_tokens=10)


# ---------------------------------------------------------------- the split

# Three turns: a prompt of 1,000; turn 0 answers with 50 tokens of calls, whose results add 800; turn 1 with 30,
# whose results add 400; turn 2 is the final answer, 200 tokens.
TURNS = [[1000, 0, 50], [1850, 0, 30], [2280, 0, 200]]


def test_the_split_by_hand():
    p = split(TURNS)
    assert p == {"fixed_prompt": 3000, "tool_results": 2 * 800 + 1 * 400, "model_turns": 2 * 50 + 1 * 30,
                 "output": 280}
    # the input parts add up to the billed input
    assert p["fixed_prompt"] + p["tool_results"] + p["model_turns"] == sum(t[0] for t in TURNS)


def test_one_turn_has_nothing_to_split():
    assert split([[1000, 0, 50]]) is None and shares([[1000, 0, 50]]) is None


def test_shares_of_the_input_and_of_the_cost():
    s = shares(TURNS)
    assert s["input_share"]["tool_results"] == pytest.approx(2000 / 5130)
    assert "cost_share" not in s
    c = shares(TURNS, {"input": 1.0, "cached": 0.1, "output": 5.0})["cost_share"]
    total = 5130 * 1.0 + 280 * 5.0
    assert c["tool_results"] == pytest.approx(2000 / total) and c["output"] == pytest.approx(1400 / total)
    assert sum(c[p] for p in PARTS) == pytest.approx(1.0)


def test_the_cached_share_lowers_the_input_price_evenly():
    cached = [[t[0], t[0] // 2, t[2]] for t in TURNS]
    c = shares(cached, {"input": 1.0, "cached": 0.0, "output": 1.0})["cost_share"]
    half = sum(t[1] for t in cached) / sum(t[0] for t in cached)
    total = 5130 * (1 - half) + 280
    assert c["tool_results"] == pytest.approx(2000 * (1 - half) / total)


def test_prices():
    assert check_prices(None) is None
    assert check_prices({"input": 2, "output": 12}) == {"input": 2.0, "cached": 2.0, "output": 12.0}
    for bad in ({"input": 1}, {"input": -1, "output": 2}, {"input": 0, "output": 0}, [1, 2]):
        with pytest.raises(ValueError):
            check_prices(bad)


# ---------------------------------------------------------------- AutoTrim.usage and savings.json

def runs_usage(tmp_path):
    return {k: v.get("usage") for k, v in json.loads((tmp_path / "savings.json").read_text())["runs"].items()}


def test_usage_is_saved_with_the_run_in_order(tmp_path):
    tt = AutoTrim(tmp_path, min_runs=3)
    tt.usage(input_tokens=1000, output_tokens=50)
    tt.output("search_volume", {"keywords": ["spa weekend"]}, PAYLOAD, turn=0)
    tt.usage({"input_tokens": 1850, "output_tokens": 30, "input_tokens_details": {"cached_tokens": 1000}})
    tt.done("spa weekend has 1600 searches")
    tt.usage(input_tokens=900, output_tokens=10)
    tt.output("search_volume", {"keywords": ["spa weekend"]}, PAYLOAD, turn=0)
    tt.usage(input_tokens=1100, output_tokens=40)
    tt.done("1600")
    assert runs_usage(tmp_path) == {"run-0001": [[1000, 0, 50], [1850, 1000, 30]],
                                    "run-0002": [[900, 0, 10], [1100, 0, 40]]}


def test_without_usage_savings_json_is_as_before(tmp_path):
    tt = AutoTrim(tmp_path, min_runs=3)
    tt.output("search_volume", {"keywords": ["spa weekend"]}, PAYLOAD)
    tt.done("1600")
    assert runs_usage(tmp_path) == {"run-0001": None}


def test_a_late_expand_does_not_take_the_next_runs_usage(tmp_path):
    """An `expand` after a closing saves its tokens under the closed run; the usage given since belongs to the open
    run and stays there."""
    tt = AutoTrim(tmp_path, min_runs=3)
    tt.usage(input_tokens=1000, output_tokens=50)
    tt.output("search_volume", {"keywords": ["spa weekend"]}, PAYLOAD)
    tt.usage(input_tokens=1200, output_tokens=20)
    tt.done("1600")
    tt.usage(input_tokens=700, output_tokens=5)                       # the next run's first response
    tt.learner.expand_measured(12)                                    # a late expand of run 1
    assert runs_usage(tmp_path)["run-0001"] == [[1000, 0, 50], [1200, 0, 20]]
    tt.output("search_volume", {"keywords": ["spa weekend"]}, PAYLOAD)
    tt.usage(input_tokens=900, output_tokens=8)
    tt.done("1600")
    assert runs_usage(tmp_path)["run-0002"] == [[700, 0, 5], [900, 0, 8]]


def test_a_failed_save_keeps_the_usage_for_the_next_one(tmp_path, monkeypatch):
    from tracetrim import store
    tt = AutoTrim(tmp_path, min_runs=3)
    tt.usage(input_tokens=1000, output_tokens=50)
    tt.output("search_volume", {"keywords": ["spa weekend"]}, PAYLOAD)
    tt.usage(input_tokens=1200, output_tokens=20)
    real = store.write_json
    calls = {"n": 0}

    def flaky(path, data):
        if path.name == "savings.json" and calls["n"] == 0:
            calls["n"] += 1
            raise OSError("disk full")
        return real(path, data)

    monkeypatch.setattr(store, "write_json", flaky)
    with pytest.raises(OSError):
        tt.done("1600")
    tt.output("search_volume", {"keywords": ["spa weekend"]}, PAYLOAD)
    tt.done("1600")
    got = runs_usage(tmp_path)
    assert got["run-0001"] == [[1000, 0, 50], [1200, 0, 20]] and got["run-0002"] is None


def test_prices_are_checked_at_construction(tmp_path):
    assert AutoTrim(tmp_path, prices={"input": 2, "output": 12}).learner.prices["cached"] == 2.0
    with pytest.raises(ValueError):
        AutoTrim(tmp_path, prices={"output": 12})


# ---------------------------------------------------------------- the report's section (summary, HTML)

def entry(usage, hidden=False):
    """A run of savings.json: one tool whose result was sent whole, or with something hidden."""
    return {"tools": {"t": {"calls": 1, "raw": 120, "whole": 100, "sent": 60 if hidden else 100}},
            "expand": {"calls": 0, "tokens": 0}, "usage": usage}


def test_trimmed_means_something_was_hidden():
    from tracetrim.costs import trimmed
    assert not trimmed(entry(TURNS)) and trimmed(entry(TURNS, hidden=True))
    assert not trimmed({"tools": {}})


def test_summary_splits_observed_and_trimmed_runs():
    from tracetrim.costs import summary
    other = [[1000, 0, 50], [1250, 0, 200]]
    runs = {"run-0001": entry(TURNS), "run-0002": entry(other), "run-0003": entry(TURNS, hidden=True),
            "run-0004": entry([[500, 0, 10]]), "run-0005": {"tools": {}, "expand": {"calls": 0, "tokens": 0}}}
    s = summary(runs)
    assert s["measure"] == "input_share" and s["parts"] == ["fixed_prompt", "tool_results", "model_turns"]
    assert (s["runs_total"], s["runs_with_usage"], s["runs_too_short"]) == (5, 4, 1)
    assert [(r["run"], r["trimmed"]) for r in s["runs"]] == [("run-0001", False), ("run-0002", False),
                                                            ("run-0003", True)]
    a, b = shares(TURNS)["input_share"]["tool_results"], shares(other)["input_share"]["tool_results"]
    assert s["observed"]["runs"] == 2 and s["observed"]["share"]["tool_results"] == pytest.approx((a + b) / 2)
    assert s["observed"]["output_tokens"] == pytest.approx((280 + 250) / 2)
    assert s["trimmed"]["runs"] == 1 and s["trimmed"]["share"]["tool_results"] == pytest.approx(a)
    priced = summary(runs, {"input": 1.0, "cached": 0.1, "output": 5.0})
    assert priced["measure"] == "cost_share" and priced["parts"] == list(PARTS)
    assert sum(priced["observed"]["share"].values()) == pytest.approx(1.0)


def test_summary_without_usage():
    from tracetrim.costs import summary
    s = summary({"run-0001": entry([])})
    assert s["runs"] == [] and s["observed"] is None and s["trimmed"] is None and s["runs_with_usage"] == 0


def flow(tmp_path, runs=4, prices=None, with_usage=True, min_runs=3):
    """Runs of the billing agent (tests/fixtures/billing.py), whose tool returns fields it never uses: learning, then
    trimming. The billed tokens are invented, with the tool result as large as what the model received."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent / "fixtures"))
    import billing
    tt = AutoTrim(tmp_path, min_runs=min_runs, prices=prices)
    for i in range(runs):
        if with_usage:
            tt.usage(input_tokens=1000, output_tokens=40)
        out = tt.output(billing.TOOL, billing.arguments(i % 4), billing.output(i % 4))
        if with_usage:
            tt.usage(input_tokens=1040 + tt.learner.count(out), output_tokens=60, cached_tokens=1000)
        tt.done(billing.answer(i % 4))
    return tt, json.loads((tmp_path / "report.json").read_text()), (tmp_path / "report.html").read_text()


def test_the_report_gives_the_split_before_and_after_trimming(tmp_path):
    tt, report, page = flow(tmp_path, runs=5)
    c = report["costs"]
    kinds = [r["trimmed"] for r in c["runs"]]
    # the first runs only observe; once the projection applies, `note` is hidden
    assert kinds[0] is False and kinds[-1] is True, kinds
    assert c["observed"]["runs"] + c["trimmed"]["runs"] == 5
    assert c["trimmed"]["share"]["tool_results"] < c["observed"]["share"]["tool_results"]
    assert c["measure"] == "input_share"
    assert 'id="cost"' in page and "How much trimming can save at most" in page
    assert "Quanto può far risparmiare il taglio, al massimo" in page and "裁剪最多能节省多少" in page
    assert "No prices given" in page and "An estimate, not a measured saving" in page


def test_the_report_with_prices_gives_the_share_of_the_cost(tmp_path):
    _, report, page = flow(tmp_path, runs=2, prices={"input": 2, "cached": 0.2, "output": 12})
    c = report["costs"]
    assert c["measure"] == "cost_share" and c["prices"] == {"input": 2.0, "cached": 0.2, "output": 12.0}
    assert set(c["observed"]["share"]) == set(PARTS) and c["trimmed"] is None
    assert "share of the cost" in page and "No prices given" not in page and "input 2 · cached 0.2 · output 12" in page


def test_without_usage_the_section_says_how_to_get_it(tmp_path):
    _, report, page = flow(tmp_path, runs=2, with_usage=False)
    assert report["costs"]["runs"] == []
    assert 'id="cost"' in page and "No billed tokens recorded yet" in page and "MCP proxy" in page


@pytest.mark.parametrize("lang", ["es", "fr", "zh"])
def test_every_part_has_a_name_in_every_language(lang):
    from tracetrim import i18n
    assert all(i18n.label("part", lang, p) for p in PARTS)


def test_a_run_with_no_tool_call_leaves_no_usage_to_the_next_one(tmp_path):
    """REVISIONE-17: a run whose model answered without calling a tool is not recorded; its billed tokens stayed in
    memory and became the first turns of the next run, whose split was then wrong."""
    tt = AutoTrim(tmp_path, min_runs=3)
    tt.usage(input_tokens=800, output_tokens=40)                     # answered at once, no tool
    tt.done("nothing to look up")
    tt.usage(input_tokens=1000, output_tokens=50)
    tt.output("search_volume", {"keywords": ["spa weekend"]}, PAYLOAD)
    tt.usage(input_tokens=1200, output_tokens=20)
    tt.done("1600")
    assert runs_usage(tmp_path) == {"run-0001": [[1000, 0, 50], [1200, 0, 20]]}


def test_a_run_whose_model_turns_outweigh_what_was_added_is_left_out():
    """REVISIONE-17: when the model's turns weigh more than what the turns added (reasoning billed as output but not
    sent back, or a shortened conversation), the run's tool results come out negative: it entered the means and
    lowered the ceiling. It is now counted apart."""
    from tracetrim.costs import summary
    broken = [[1000, 0, 600], [1100, 0, 10]]                        # added 100, the model's turn 600
    assert split(broken)["tool_results"] < 0
    s = summary({"run-0001": entry(TURNS), "run-0002": entry(broken)})
    assert [r["run"] for r in s["runs"]] == ["run-0001"]
    assert (s["runs_with_usage"], s["runs_inconsistent"], s["runs_too_short"]) == (2, 1, 0)
    assert s["observed"]["share"]["tool_results"] == pytest.approx(shares(TURNS)["input_share"]["tool_results"])


def test_the_report_says_why_no_run_could_be_split(tmp_path):
    """REVISIONE-17: with billed tokens recorded but no run to split, the section said none were recorded."""
    tt = AutoTrim(tmp_path, min_runs=3)
    tt.usage(input_tokens=1000, output_tokens=600)
    tt.output("search_volume", {"keywords": ["spa weekend"]}, PAYLOAD)
    tt.usage(input_tokens=1100, output_tokens=10)
    tt.done("1600")
    report = json.loads((tmp_path / "report.json").read_text())
    page = (tmp_path / "report.html").read_text()
    assert report["costs"]["runs"] == [] and report["costs"]["runs_inconsistent"] == 1
    assert "No billed tokens recorded yet" not in page and "runs left out" in page and "esecuzioni escluse" in page
