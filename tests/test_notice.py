"""Where the notice of a trimmed result goes (1.6): `notice="json"` puts it inside a JSON object as its last key.

Protocol v5b found that Gemini integrations which send a JSON object as a structured function response and any other
text as an escaped string (langchain-google-genai, langchain-google-vertexai, the study's adapter) sent a trimmed
result, no longer JSON with its line after it, the expensive way: +14% to +24% billed tokens over the complete
results, -6% to -7% with the notice inside (experiments/v5/format_count.py, corrected for billing by
experiments/v5/count_calibration.py). The default stays "line", the form of 1.5."""
import json
import re

import pytest

from tracetrim.engine import (FULL_CHEAPER, MARK, MAX_GROUPS, NOTICE_KEY, TEXT_LABEL, Engine, Trimmer, for_notice,
                              notice, split_notice)
from tracetrim.grounding import _body
from tracetrim.projection import Projection
from tracetrim.runtime import Policy

NOISE = {f"n{i}": f"value number {i} of the record" for i in range(8)}
CREDIT = "Accredito di cortesia di 14,78 EUR registrato il 20 gennaio 2027"


def trimmer(form=None, compact=None, text_preview=0) -> Trimmer:
    seen = {"data[].id", "data[].description", "object", *(f"data[].{k}" for k in NOISE)}
    proj = Projection("prudent", "full", {"t": {"data[].id"}}, {"t": seen})
    config = {"format": "tracetrim/config@1", "tools": {"t": {"trim": "auto", "expand": True}},
              "text_preview": text_preview}
    if form is not None:
        config["notice"] = form
    if compact is not None:
        config["compact"] = compact
    return Trimmer(Policy(config, proj))


def output(descriptions=(None, None), wrap=True) -> str:
    rows = [{"id": f"cbtxn_{i}", "description": d, **NOISE} for i, d in enumerate(descriptions)]
    return json.dumps({"object": "list", "data": rows} if wrap else rows)


def test_the_default_is_the_line_of_1_5():
    obs = trimmer().observe("t", output())
    assert MARK + f"call_id={obs.call_id} hidden: " in obs.text
    assert Policy({"format": "tracetrim/config@1", "tools": {}}, None).notice == "line"


@pytest.mark.parametrize("compact", [False, True])
def test_json_puts_the_notice_inside_the_object_as_its_last_key(compact):
    t = trimmer("json", compact)
    obs = t.observe("t", output())
    data = json.loads(obs.text)                            # valid JSON: what Gemini integrations send as an object
    assert list(data)[-1] == NOTICE_KEY and MARK not in obs.text
    assert data[NOTICE_KEY]["call_id"] == obs.call_id
    assert set(data[NOTICE_KEY]["hidden"]) == {"data[].description", "data[].n0", "data[].n1", "data[].n2", "data[].n3",
                                               "data[].n4", "data[].n5", "data[].n6", "data[].n7", "object"}
    assert data["data"] == [{"id": "cbtxn_0"}, {"id": "cbtxn_1"}]
    assert (", " in obs.text) is not compact               # written as the rest of the result
    assert json.loads(t.expand(obs.call_id, ["data[].n0"])) == {"data": [{"n0": NOISE["n0"]}, {"n0": NOISE["n0"]}]}


def test_the_same_result_says_the_same_in_both_forms():
    line = trimmer("line").observe("t", output())
    inside = trimmer("json").observe("t", output())
    body_l, found_l = split_notice(line.text)
    body_j, found_j = split_notice(inside.text)
    assert body_l == body_j
    assert {**found_l, "call_id": "x"} == {**found_j, "call_id": "x"}
    assert found_l["call_id"] == line.call_id and found_j["call_id"] == inside.call_id


def test_previews_go_inside_too():
    obs = trimmer("json", text_preview=40).observe("t", output([None, CREDIT]))
    value = json.loads(obs.text)[NOTICE_KEY]
    assert value["text_preview"].startswith('data[].description "Accredito di cortesia di 14,78 EUR')
    assert TEXT_LABEL not in obs.text
    assert split_notice(obs.text)[1] == value


def test_a_list_keeps_the_line():
    t = Trimmer(Policy({"format": "tracetrim/config@1", "tools": {"t": {"trim": "auto", "expand": True}},
                        "text_preview": 0, "notice": "json"},
                       Projection("prudent", "full", {"t": {"[].id"}},
                                  {"t": {"[].id", "[].description", *(f"[].{k}" for k in NOISE)}})))
    obs = t.observe("t", output(wrap=False))
    assert obs.call_id and MARK + f"call_id={obs.call_id}" in obs.text


def test_an_object_that_already_has_the_key_keeps_the_line():
    seen = {"data[].id", "data[].n0", NOTICE_KEY}
    t = Trimmer(Policy({"format": "tracetrim/config@1", "tools": {"t": {"trim": "auto", "expand": True}},
                        "text_preview": 0, "notice": "json"},
                       Projection("prudent", "full", {"t": {"data[].id", NOTICE_KEY}}, {"t": seen})))
    out = json.dumps({NOTICE_KEY: "the tool's own", "data": [{"id": i, "n0": NOISE["n0"] * 4} for i in range(6)]})
    obs = t.observe("t", out)
    assert obs.call_id and MARK in obs.text
    assert json.loads(split_notice(obs.text)[0])[NOTICE_KEY] == "the tool's own"


def test_a_tools_own_field_named_like_the_key_is_not_a_notice():
    text = json.dumps({"data": [], NOTICE_KEY: "nothing to do with tracetrim"})
    assert split_notice(text) == (text, None)
    text = json.dumps({NOTICE_KEY: {"call_id": "c12345678", "hidden": []}, "data": []})   # not the last key
    assert split_notice(text) == (text, None)


def test_the_size_check_uses_the_form_that_will_be_sent():
    # A small result: the notice costs more than the cut saves, in either form, and the whole result goes on.
    small = json.dumps({"data": [{"id": "a", "n0": "x"}]})
    for form in ("line", "json"):
        assert trimmer(form).observe("t", small).exposure == FULL_CHEAPER


def test_more_groups_than_shown_are_counted_in_both_forms():
    groups = [f"g{i}" for i in range(MAX_GROUPS - 1)] + [f"g{MAX_GROUPS - 1} (+3 more groups)"]
    line = notice("{}", "c1", groups)
    inside = notice('{"a":1}', "c1", groups, form="json", compact=True)
    assert split_notice(line)[1]["hidden"] == groups == split_notice(inside)[1]["hidden"]
    assert line.endswith("(+3 more groups)")


def test_an_empty_object_takes_the_key_without_a_comma():
    text = notice("{}", "c1", ["a"], form="json", compact=True)
    assert text == '{"[trimmed]":{"call_id":"c1","hidden":["a"]}}'
    assert split_notice(text) == ("{}", {"call_id": "c1", "hidden": ["a"]})


def test_groups_with_commas_inside_brackets_are_split_right():
    text = notice('{"a":1}', "c1", ["data[].x (5 fields)", "object"])
    assert split_notice(text)[1]["hidden"] == ["data[].x (5 fields)", "object"]


def test_grounding_reads_the_body_without_the_notice():
    obs = trimmer("json").observe("t", output())
    assert json.loads(_body(obs.text)) == {"data": [{"id": "cbtxn_0"}, {"id": "cbtxn_1"}]}


def test_engine_option_wins_over_the_config():
    e = Engine(policy=Policy({"format": "tracetrim/config@1", "tools": {}, "notice": "line"}, None), notice="json")
    assert e.policy.notice == "json"
    with pytest.raises(ValueError, match="notice"):
        Engine(notice="inside")
    with pytest.raises(ValueError, match="notice"):
        Policy({"format": "tracetrim/config@1", "tools": {}, "notice": True}, None)


def test_compare_swaps_the_id_inside_the_object():
    from tracetrim.compare import _served
    t = trimmer("json", compact=True)
    count = len
    size, hidden, cheaper = _served(t, type("C", (), {"tool": "t", "output": output()})(), "c99999999", count)
    assert hidden and not cheaper
    assert size == len(re.sub(r"c[0-9a-f]{8}", "c99999999", trimmer("json", compact=True).observe("t", output()).text))


def test_the_texts_the_model_reads_describe_the_form_in_use():
    from tracetrim import skill
    from tracetrim.engine import expand_tool
    for version in skill.VERSIONS:
        assert for_notice(skill.text(version=version), "line") == skill.text(version=version)   # 1.5 unchanged
        assert expand_tool(version) == expand_tool(version, "line")
        inside = for_notice(skill.text(version=version), "json")
        assert '`"[trimmed]": {"call_id": ..., "hidden": [...]}`' in inside and "ends with a line" not in inside
        assert "the last key of a JSON object" in expand_tool(version, "json")["description"]
    assert "`[trimmed]` notices" in for_notice(skill.text(), "json")


def test_autotrim_gives_the_texts_of_its_form(tmp_path):
    from tracetrim.auto import AutoTrim
    on = AutoTrim(tmp_path / "a", notice="json")
    assert "last key" in on.instructions and "last key" in on.expand_tool["description"]
    off = AutoTrim(tmp_path / "b")
    assert "last key" not in off.instructions and "last key" not in off.expand_tool["description"]


def test_the_error_for_an_unknown_call_id_names_the_notice_of_its_form():
    assert "last key of a JSON object" in trimmer("json").expand("cdeadbeef", ["x"])
    assert "ends with a line" in trimmer("line").expand("cdeadbeef", ["x"])


def test_a_changed_skill_file_cannot_leave_a_sentence_on_the_line_only():
    with pytest.raises(ValueError, match="only the line"):
        for_notice("A trimmed result always ends with a line `[trimmed] call_id=...`.", "json")
