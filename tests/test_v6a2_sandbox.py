"""The developer's sandbox of protocol v6a2: the tool it gets to try a wrapper (strumenti/prova_wrapper.py) applies
the patterns exactly as the comparison does (experiments/v6a/wrapper.py), and the example of FORMATO.md says what
the rules do. Made-up payloads only: no trace is read."""
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from experiments.v6a import wrapper as W  # noqa: E402

FILES = ROOT / "experiments" / "v6a2" / "sandbox_files"
spec = importlib.util.spec_from_file_location("prova_wrapper", FILES / "prova_wrapper.py")
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)

PAYLOADS = [
    {"request_id": "x", "data": [{"id": "a", "amount": 1, "outcome": {"type": "t", "reason": None}, "tags": ["p", "q"]},
                                 {"id": "b", "outcome": {}, "tags": []}], "has_more": False},
    {"tasks": [{"result": [{"items": [{"type": "organic", "title": "T", "url": "u", "xpath": "/x",
                                       "items": ["r1"]}]}]}]},
    [{"name": "n", "nickname": "k"}, {"other": 1}],
]
PATTERNS = [["data[].id", "data[].outcome.**", "data[].tags.**", "has_more"],
            ["**.items[].title", "**.items[].items[]", "**.type"],
            ["**.name"], ["nothing.matches"]]


@pytest.mark.parametrize("payload", PAYLOADS)
@pytest.mark.parametrize("patterns", PATTERNS)
def test_the_sandbox_tool_applies_the_patterns_as_the_comparison_does(payload, patterns):
    w = W.Wrapper({"format": W.FORMAT, "case": "X", "tools": {"t": patterns}})
    pats = {"t": [P.compile_pattern(p) for p in patterns]}
    text = json.dumps(payload, indent=2)
    assert P.apply(pats, "t", text)[0] == w.apply("t", text)
    # a tool not listed, and prose, pass whole in both
    assert P.apply(pats, "other", text)[0] == w.apply("other", text)
    assert P.apply(pats, "t", "Error: blocked")[0] == w.apply("t", "Error: blocked") == "Error: blocked"


def test_the_example_of_the_format_page_is_what_the_rules_give():
    page = (FILES / "FORMATO.md").read_text(encoding="utf-8")
    blocks = re.findall(r"```json\n(.*?)```", page, re.S)
    payload, patterns, kept = json.loads(blocks[1]), json.loads("{" + blocks[2] + "}"), blocks[3].strip()
    pats = {"get_forecast": [P.compile_pattern(p) for p in patterns["get_forecast"]]}
    assert P.apply(pats, "get_forecast", json.dumps(payload))[0] == kept


@pytest.mark.parametrize("bad", ["", "**", "a.**.b"])
def test_the_sandbox_tool_refuses_the_patterns_the_comparison_refuses(bad):
    with pytest.raises(ValueError):
        P.compile_pattern(bad)
    with pytest.raises(ValueError):
        W.compile_pattern(bad)
