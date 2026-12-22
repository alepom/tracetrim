"""The offline checks on real MCP servers (experiments/mcp_servers): their readings of an answer, on invented ones."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from experiments.mcp_servers.composition import form, heaviest  # noqa: E402
from experiments.mcp_servers.replay import quote, subset  # noqa: E402

DATA = {"trips": [{"id": "T-4410", "price": 5250, "note": "x" * 300}, {"id": "T-4411", "price": 6100, "note": None}]}


def answer(text, structured=None, image=False):
    r = {"content": [{"type": "text", "text": text}] + ([{"type": "image", "data": "", "mimeType": "image/png"}] if image else [])}
    return r | ({"structuredContent": structured} if structured is not None else {})


def test_the_form_says_where_the_data_are():
    assert form(answer(json.dumps(DATA), DATA)) == "json"
    assert form(answer("Found 2 trips.", DATA)) == "structured only"
    assert form(answer(json.dumps(DATA), DATA, image=True)) == "with images"
    assert form(answer("A page. " * 40, {"result": "A page. " * 40})) == "prose"


def test_heaviest_field():
    h = heaviest(DATA)
    assert h["field"] == "trips[].note" and 0.5 < h["share_of_values"] < 1


def test_subset_and_quote():
    assert subset({"trips": [{"id": "T-4410"}]}, DATA) and not subset({"trips": [{"id": "T-9999"}]}, DATA)
    said = quote([answer("Found 2 trips.", DATA)])[0]
    assert "T-4410" in said and "xxx" not in said


def test_the_results_name_no_commercial_service_and_hold_no_values():
    for f in (ROOT / "results/mcp_servers").glob("*.json"):
        d = json.loads(f.read_text())
        rows = d["rows"] if "rows" in d else [c | {"kind": s["kind"]} for m in d.values() for s in m for c in s["calls"]]
        assert all(x["tool"].startswith("tool ") for x in rows if x["kind"] == "commerce")
        assert "expand_reply" not in f.read_text() and "http" not in f.read_text()
