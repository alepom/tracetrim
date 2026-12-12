"""TraceTrim (LangGraph) with keep_foreign_text: a real compiled graph, no model."""
import json

import pytest

pytest.importorskip("langgraph")

from langchain_core.messages import AIMessage  # noqa: E402
from langchain_core.tools import tool  # noqa: E402
from langgraph.graph import END, START, MessagesState, StateGraph  # noqa: E402
from langgraph.prebuilt import ToolNode  # noqa: E402

from tracetrim.langgraph import TraceTrim  # noqa: E402

REASON = "Your card has insufficient funds."
NOTE = "Pagamento rifiutato dalla banca, il cliente ha ricevuto una email automatica con le istruzioni per pagare."


@tool
def list_charges(customer: str) -> str:
    """Charges of a customer."""
    return json.dumps({"data": [{"id": f"ch_{customer}_{i}", "amount": 2900, "failure_message": REASON, "note": NOTE}
                                for i in range(3)]})


def graph_for(tt):
    g = StateGraph(MessagesState)
    g.add_node("tools", ToolNode([list_charges, *tt.tools], wrap_tool_call=tt.wrap_tool_call,
                                 awrap_tool_call=tt.awrap_tool_call))
    g.add_edge(START, "tools")
    g.add_edge("tools", END)
    return g.compile()


def step(graph, thread, calls):
    msg = AIMessage(content="", tool_calls=[{"name": n, "args": a, "id": f"{thread}-{n}-{i}"}
                                            for i, (n, a) in enumerate(calls)])
    return graph.invoke({"messages": [msg]}, config={"configurable": {"thread_id": thread}})["messages"][1:]


@pytest.mark.parametrize("on", [False, True])
def test_trace_trim_keeps_the_foreign_field_only_with_the_option(tmp_path, on):
    tt = TraceTrim(tmp_path, min_runs=2, keep_foreign_text=on)
    graph = graph_for(tt)
    for t in ("a", "b"):
        step(graph, t, [("list_charges", {"customer": t})])
        step(graph, t, [("tracetrim_done", {"answer": f"Il pagamento di {t} non è andato a buon fine: la carta "
                                                      "non aveva fondi sufficienti, e il cliente è stato avvisato."})])
    [out] = step(graph, "c", [("list_charges", {"customer": "c"})])
    assert "[trimmed]" in out.content
    body = out.content.split("\n[trimmed] ")[0]
    assert (REASON in body) is on
    report = json.loads((tmp_path / "report.json").read_text())
    assert [f["field"] for f in report["languages"]["fields"]] == ["data[].failure_message"]
    assert report["languages"]["kept"] is on
    c = json.loads((tmp_path / "report.config.json").read_text())
    assert ("keep_foreign" in c) is on
