"""tracetrim inside a LangGraph graph (1.5): tracetrim.langgraph.TraceTrim around ToolNode. No model, no spend:
each step is an AI message with fixed tool calls, run through a real compiled graph."""
import asyncio
import json
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("langgraph")

from langchain_core.messages import AIMessage, ToolMessage  # noqa: E402
from langchain_core.tools import tool  # noqa: E402
from langgraph.graph import END, START, MessagesState, StateGraph  # noqa: E402
from langgraph.prebuilt import ToolNode  # noqa: E402

from tracetrim.langgraph import TraceTrim  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
NOISE = {f"note_{i}": f"internal remark number {i} about the record" for i in range(12)}


@tool
def search_volume(keyword: str) -> str:
    """Search volumes for a keyword."""
    return json.dumps({"items": [dict(keyword=keyword, search_volume=1600, **NOISE)]})


@tool
def search_volume_blocks(keyword: str) -> list:
    """Search volumes, as langchain-mcp-adapters writes an MCP result: a list of text blocks."""
    text = json.dumps({"items": [dict(keyword=keyword, search_volume=1600, **NOISE)]})
    return [{"type": "text", "text": text[:40]}, {"type": "text", "text": text[40:]}]


@tool
def search_volume_chart(keyword: str) -> list:
    """Text and an image: not only text, so tracetrim leaves it alone."""
    text = json.dumps({"items": [dict(keyword=keyword, search_volume=1600, **NOISE)]})
    return [{"type": "text", "text": text}, {"type": "image", "base64": "iVBORw0KGgo=", "mime_type": "image/png"}]


@tool
def broken(keyword: str) -> str:
    """A tool that fails."""
    raise ValueError(f"upstream refused {keyword}")


def graph_for(tt, **node_options):
    g = StateGraph(MessagesState)
    g.add_node("tools", ToolNode([search_volume, search_volume_blocks, search_volume_chart, broken, *tt.tools], wrap_tool_call=tt.wrap_tool_call,
                                 awrap_tool_call=tt.awrap_tool_call, **node_options))
    g.add_edge(START, "tools")
    g.add_edge("tools", END)
    return g.compile()


def message(thread, calls):
    return AIMessage(content="", tool_calls=[{"name": n, "args": a, "id": f"{thread}-{n}-{i}-{id(a)}"}
                                             for i, (n, a) in enumerate(calls)])


def step(graph, thread, calls):
    out = graph.invoke({"messages": [message(thread, calls)]}, config={"configurable": {"thread_id": thread}})
    return out["messages"][1:]


def traces(workdir):
    return {p.name: [json.loads(line) for line in p.open()] for p in sorted((workdir / "traces").glob("run-*.jsonl"))}


def learn(graph, threads=("t1", "t2")):
    for t in threads:
        step(graph, t, [("search_volume", {"keyword": "spa weekend"})])
        step(graph, t, [("tracetrim_done", {"answer": "spa weekend has 1600 searches"})])


def test_results_are_trimmed_after_learning_and_expand_gives_the_original(tmp_path):
    tt = TraceTrim(tmp_path, min_runs=2)
    graph = graph_for(tt)
    learn(graph)
    [out] = step(graph, "t3", [("search_volume", {"keyword": "thermal baths"})])
    body, line = out.content.split("\n[trimmed] ")
    assert json.loads(body) == {"items": [{"keyword": "thermal baths", "search_volume": 1600}]}
    cid = line.split()[0].removeprefix("call_id=")
    [back] = step(graph, "t3", [("expand", {"call_id": cid, "fields": ["items[].note_0"]})])
    assert json.loads(back.content) == {"items": [{"note_0": NOISE["note_0"]}]}


def test_two_threads_interleaved_and_closed_in_reverse_order_keep_their_own_runs(tmp_path):
    tt = TraceTrim(tmp_path, min_runs=5)
    graph = graph_for(tt)
    step(graph, "A", [("search_volume", {"keyword": "from A"})])
    step(graph, "B", [("search_volume", {"keyword": "from B"})])
    [done_b] = step(graph, "B", [("tracetrim_done", {"answer": "answer of B"})])
    [done_a] = step(graph, "A", [("tracetrim_done", {"answer": "answer of A"})])
    assert done_a.content == done_b.content == "Recorded."
    got = [[(e.get("arguments"), e.get("text")) for e in run] for run in traces(tmp_path).values()]
    assert got == [[({"keyword": "from B"}, None), (None, "answer of B")],
                   [({"keyword": "from A"}, None), (None, "answer of A")]]


def test_a_thread_cannot_expand_another_threads_result(tmp_path):
    tt = TraceTrim(tmp_path, min_runs=2)
    graph = graph_for(tt)
    learn(graph)
    [out] = step(graph, "A", [("search_volume", {"keyword": "x"})])
    cid = out.content.split("call_id=")[1].split()[0]
    [other] = step(graph, "B", [("expand", {"call_id": cid, "fields": ["*"]})])
    assert other.content.startswith("Error: unknown call_id") and NOISE["note_0"] not in other.content


def test_a_list_of_text_blocks_is_trimmed_and_stays_a_list(tmp_path):
    # 1.6: langchain-mcp-adapters gives every MCP result as a list of text blocks; until 1.5 they passed whole.
    tt = TraceTrim(tmp_path, min_runs=2)
    graph = graph_for(tt)
    for t in ("t1", "t2"):
        step(graph, t, [("search_volume_blocks", {"keyword": "spa weekend"})])
        step(graph, t, [("tracetrim_done", {"answer": "spa weekend has 1600 searches"})])
    [out] = step(graph, "t3", [("search_volume_blocks", {"keyword": "thermal baths"})])
    [block] = out.content
    assert block["type"] == "text"
    body, line = block["text"].split("\n[trimmed] ")
    assert json.loads(body) == {"items": [{"keyword": "thermal baths", "search_volume": 1600}]}
    cid = line.split()[0].removeprefix("call_id=")
    [back] = step(graph, "t3", [("expand", {"call_id": cid, "fields": ["items[].note_0"]})])
    assert json.loads(back.content) == {"items": [{"note_0": NOISE["note_0"]}]}
    run = next(iter(traces(tmp_path).values()))
    assert json.loads(run[0]["output"])["items"][0]["note_0"] == NOISE["note_0"]     # recorded joined, whole


def test_with_notice_json_a_trimmed_result_stays_valid_json(tmp_path):
    # 1.6: what langchain-google-genai and langchain-google-vertexai send to Gemini as an object, not as a string.
    tt = TraceTrim(tmp_path, min_runs=2, notice="json")
    assert "last key" in tt.instructions and "last key" in tt.tools[0].description
    graph = graph_for(tt)
    learn(graph)
    [out] = step(graph, "t3", [("search_volume", {"keyword": "thermal baths"})])
    data = json.loads(out.content)
    notice = data.pop("[trimmed]")
    assert data == {"items": [{"keyword": "thermal baths", "search_volume": 1600}]}
    [back] = step(graph, "t3", [("expand", {"call_id": notice["call_id"], "fields": ["items[].note_0"]})])
    assert json.loads(back.content) == {"items": [{"note_0": NOISE["note_0"]}]}


def test_a_list_with_an_image_passes_untouched(tmp_path):
    tt = TraceTrim(tmp_path, min_runs=2)
    graph = graph_for(tt)
    [out] = step(graph, "A", [("search_volume_chart", {"keyword": "spa"})])
    assert isinstance(out.content, list) and out.content[1]["type"] == "image"
    assert json.loads(out.content[0]["text"])["items"][0]["note_0"] == NOISE["note_0"]


def test_errors_pass_untouched_and_are_recorded(tmp_path):
    # ToolNode turns a tool's exception into an error message only when asked to (handle_tool_errors);
    # without it the exception goes through tracetrim untouched, as LangGraph raises it.
    tt = TraceTrim(tmp_path, min_runs=2)
    with pytest.raises(ValueError, match="upstream refused"):
        step(graph_for(tt), "A", [("broken", {"keyword": "x"})])
    graph = graph_for(tt, handle_tool_errors=True)
    [err] = step(graph, "A", [("broken", {"keyword": "x"})])
    assert err.status == "error" and "upstream refused x" in err.content
    step(graph, "A", [("tracetrim_done", {"answer": "nothing"})])
    [run] = traces(tmp_path).values()
    assert run[0]["tool"] == "broken" and "upstream refused x" in run[0]["output"]


def test_a_closing_without_an_answer_is_refused_and_the_run_stays_open(tmp_path):
    tt = TraceTrim(tmp_path, min_runs=2)
    graph = graph_for(tt)
    step(graph, "A", [("search_volume", {"keyword": "x"})])
    [refused] = step(graph, "A", [("tracetrim_done", {"answer": "  "})])
    assert refused.status == "error" and not traces(tmp_path)
    step(graph, "A", [("tracetrim_done", {"answer": "now"})])
    assert len(traces(tmp_path)) == 1


def test_calls_of_one_ai_message_share_a_turn(tmp_path):
    tt = TraceTrim(tmp_path, min_runs=2)
    graph = graph_for(tt)
    step(graph, "A", [("search_volume", {"keyword": "a"}), ("search_volume", {"keyword": "b"})])
    step(graph, "A", [("tracetrim_done", {"answer": "a and b"})])
    [run] = traces(tmp_path).values()
    calls = [e for e in run if e["kind"] == "call"]
    assert len(calls) == 2 and calls[0]["turn"] == calls[1]["turn"]


def test_the_async_path_does_the_same(tmp_path):
    tt = TraceTrim(tmp_path, min_runs=2)
    graph = graph_for(tt)

    async def astep(thread, calls):
        out = await graph.ainvoke({"messages": [message(thread, calls)]},
                                  config={"configurable": {"thread_id": thread}})
        return out["messages"][1:]

    async def go():
        for t in ("t1", "t2"):
            await astep(t, [("search_volume", {"keyword": "spa weekend"})])
            await astep(t, [("tracetrim_done", {"answer": "spa weekend has 1600 searches"})])
        return await astep("t3", [("search_volume", {"keyword": "z"})])

    [out] = asyncio.run(go())
    assert "\n[trimmed] call_id=" in out.content


def test_close_and_flush_from_code(tmp_path):
    tt = TraceTrim(tmp_path, min_runs=2)
    graph = graph_for(tt)
    step(graph, "A", [("search_volume", {"keyword": "a"})])
    step(graph, "B", [("search_volume", {"keyword": "b"})])
    tt.close("A", "closed from code")
    tt.flush()
    names = list(traces(tmp_path))
    assert names == ["run-0001.jsonl", "run-0002-noanswer.jsonl"]
    assert traces(tmp_path)["run-0001.jsonl"][-1]["text"] == "closed from code"


def test_the_tools_and_instructions_offered(tmp_path):
    tt = TraceTrim(tmp_path)
    assert [t.name for t in tt.tools] == ["expand", "tracetrim_done"]
    assert "tracetrim_done" in tt.instructions and "expand" in tt.instructions


def test_tracetrim_does_not_import_langgraph():
    code = "import sys, tracetrim, tracetrim.auto, tracetrim.proxy; print('langgraph' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=ROOT,
                         env={"PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin:/bin"})
    assert out.stdout.strip() == "False", out.stderr


# -- the cases of the independent review (REPORT-16a, revision) ---------------------------------------------------
import time  # noqa: E402

from langchain_core.tools import StructuredTool  # noqa: E402


@tool
def slow(keyword: str) -> str:
    """A slow tool."""
    time.sleep(0.4)
    return json.dumps({"items": [dict(keyword=keyword, search_volume=10, **NOISE)]})


def graph_with(tt, extra=(), **node_options):
    g = StateGraph(MessagesState)
    g.add_node("tools", ToolNode([search_volume, broken, slow, *extra, *tt.tools], wrap_tool_call=tt.wrap_tool_call,
                                 awrap_tool_call=tt.awrap_tool_call, **node_options))
    g.add_edge(START, "tools")
    g.add_edge("tools", END)
    return g.compile()


def test_a_closing_in_the_same_message_as_other_calls_is_refused(tmp_path):
    # Its sibling calls may not have started: the closing would leave them to the next task (second review, 3).
    tt = TraceTrim(tmp_path, min_runs=5)
    graph = graph_with(tt)
    for order in ([("slow", {"keyword": "s"}), ("tracetrim_done", {"answer": "x"})],
                  [("tracetrim_done", {"answer": "x"}), ("slow", {"keyword": "s"})]):
        out = {m.name: m for m in step(graph, "A", order)}
        assert out["tracetrim_done"].status == "error" and "on its own" in out["tracetrim_done"].content
    assert not traces(tmp_path)
    step(graph, "A", [("tracetrim_done", {"answer": "the slow ones"})])
    [run] = traces(tmp_path).values()
    assert [e["kind"] for e in run] == ["call", "call", "message"]


def test_a_closing_waits_for_calls_of_its_thread_still_running(tmp_path):
    import threading as th
    tt = TraceTrim(tmp_path, min_runs=5)
    graph = graph_with(tt)
    worker = th.Thread(target=step, args=(graph, "A", [("slow", {"keyword": "s"})]))
    worker.start()
    time.sleep(0.1)
    tt.close("A", "closed while slow ran")
    worker.join()
    [run] = traces(tmp_path).values()
    assert [e["kind"] for e in run] == ["call", "message"] and run[0]["tool"] == "slow"


def test_async_closings_of_many_threads_do_not_exhaust_the_worker_pool(tmp_path):
    # Second review, 1: waits held worker threads; with 8 conversations on a 2-worker pool it blocked for ever.
    import concurrent.futures
    tt = TraceTrim(tmp_path, min_runs=50)
    graph = graph_with(tt)

    async def one(n):
        cfg = {"configurable": {"thread_id": f"t{n}"}}
        await graph.ainvoke({"messages": [message(f"t{n}", [("slow", {"keyword": str(n)})])]}, config=cfg)
        await graph.ainvoke({"messages": [message(f"t{n}", [("tracetrim_done", {"answer": f"done {n}"})])]}, config=cfg)

    async def go():
        asyncio.get_running_loop().set_default_executor(concurrent.futures.ThreadPoolExecutor(2))
        await asyncio.wait_for(asyncio.gather(*(one(n) for n in range(8))), 30)

    asyncio.run(go())
    assert len(traces(tmp_path)) == 8


def test_a_cancelled_async_call_does_not_block_the_thread(tmp_path):
    # Second review, 2: a call cancelled while entering left its count up, and every later closing hung.
    tt = TraceTrim(tmp_path, min_runs=50)
    graph = graph_with(tt)

    async def go():
        cfg = {"configurable": {"thread_id": "A"}}
        task = asyncio.ensure_future(graph.ainvoke({"messages": [message("A", [("slow", {"keyword": "s"})])]},
                                                   config=cfg))
        await asyncio.sleep(0.05)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await asyncio.wait_for(tt.aclose("A", None), 5)

    asyncio.run(go())
    assert tt._threads["A"].active == 0


def test_after_a_closing_the_thread_starts_a_new_run_and_a_late_expand_goes_to_the_old_one(tmp_path):
    tt = TraceTrim(tmp_path, min_runs=2)
    graph = graph_with(tt)
    learn(graph)
    [out] = step(graph, "A", [("search_volume", {"keyword": "x"})])
    cid = out.content.split("call_id=")[1].split()[0]
    step(graph, "A", [("tracetrim_done", {"answer": "x has 1600"})])
    step(graph, "A", [("search_volume", {"keyword": "y"})])
    [back] = step(graph, "A", [("expand", {"call_id": cid, "fields": ["items[].note_0"]})])
    assert NOISE["note_0"] in back.content
    open_run = tt._threads["A"].run
    assert len(open_run.events) == 1 and not [n for n in open_run.notes if n.get("kind") == "expand"]


def test_an_unknown_call_id_names_no_call_id_of_other_threads(tmp_path):
    tt = TraceTrim(tmp_path, min_runs=2)
    graph = graph_with(tt)
    learn(graph)
    [out] = step(graph, "C", [("search_volume", {"keyword": "x"})])
    cid = out.content.split("call_id=")[1].split()[0]
    [err] = step(graph, "D", [("expand", {"call_id": "c00000000", "fields": ["*"]})])
    assert err.content.startswith("Error: unknown call_id") and cid not in err.content


def test_ai_messages_in_turn_get_increasing_turns(tmp_path):
    tt = TraceTrim(tmp_path, min_runs=2)
    graph = graph_with(tt)
    first = message("A", [("search_volume", {"keyword": "a"})])
    out = graph.invoke({"messages": [first]}, config={"configurable": {"thread_id": "A"}})
    second = message("A", [("search_volume", {"keyword": "b"})])
    graph.invoke({"messages": out["messages"] + [second]}, config={"configurable": {"thread_id": "A"}})
    step(graph, "A", [("tracetrim_done", {"answer": "a and b"})])
    [run] = traces(tmp_path).values()
    turns = [e["turn"] for e in run if e["kind"] == "call"]
    assert turns[0] < turns[1]


def test_a_failed_closing_is_an_error_the_model_can_retry(tmp_path, monkeypatch):
    tt = TraceTrim(tmp_path, min_runs=2)
    graph = graph_with(tt)
    step(graph, "A", [("search_volume", {"keyword": "x"})])
    real = tt.auto.engine.done
    calls = []

    def failing(answer):
        calls.append(answer)
        if len(calls) <= 2:                       # the closing tries once more at once: both fail
            raise OSError("disk full")
        return real(answer)

    monkeypatch.setattr(tt.auto.engine, "done", failing)
    [first] = step(graph, "A", [("tracetrim_done", {"answer": "x"})])
    assert first.status == "error" and "again" in first.content and not traces(tmp_path)
    [second] = step(graph, "A", [("tracetrim_done", {"answer": "x"})])
    assert second.content == "Recorded." and len(traces(tmp_path)) == 1


def test_an_idle_thread_resumes_in_a_new_run(tmp_path):
    tt = TraceTrim(tmp_path, min_runs=5, idle_seconds=0.05)
    graph = graph_with(tt)
    step(graph, "A", [("search_volume", {"keyword": "old task"})])
    time.sleep(0.1)
    step(graph, "A", [("search_volume", {"keyword": "new task"})])
    step(graph, "A", [("tracetrim_done", {"answer": "new task done"})])
    got = {name: [e.get("arguments", {}).get("keyword") for e in run if e["kind"] == "call"]
           for name, run in traces(tmp_path).items()}
    assert got == {"run-0001-noanswer.jsonl": ["old task"], "run-0002.jsonl": ["new task"]}


def test_abandoned_threads_are_closed_in_the_background_and_forgotten(tmp_path):
    tt = TraceTrim(tmp_path, min_runs=50, idle_seconds=0.05)
    graph = graph_with(tt)
    for i in range(30):
        step(graph, f"gone-{i}", [("search_volume", {"keyword": f"task {i}"})])
    time.sleep(0.1)
    step(graph, "Z", [("search_volume", {"keyword": "still here"})])        # any call looks for idle conversations
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and len(traces(tmp_path)) < 30:
        time.sleep(0.02)
    assert sorted(traces(tmp_path)) == [f"run-{i:04}-noanswer.jsonl" for i in range(1, 31)]
    while time.monotonic() < deadline and len(tt._threads) > 1:
        time.sleep(0.02)
    assert list(tt._threads) == ["Z"]
    step(graph, "gone-3", [("search_volume", {"keyword": "back again"})])  # a forgotten conversation starts afresh
    step(graph, "gone-3", [("tracetrim_done", {"answer": "back again, done"})])
    runs = {name: [e.get("arguments", {}).get("keyword") for e in run if e["kind"] == "call"]
            for name, run in traces(tmp_path).items()}
    assert [name for name, calls in runs.items() if calls == ["back again"]] == [max(runs)]     # closed with an answer
    assert not max(runs).endswith("-noanswer.jsonl")


def test_an_expand_is_activity(tmp_path):
    tt = TraceTrim(tmp_path, min_runs=5, idle_seconds=0.3)
    graph = graph_with(tt)
    step(graph, "A", [("search_volume", {"keyword": "first"})])
    for _ in range(4):                                  # 0.6 s in all, never 0.3 s without a call
        time.sleep(0.15)
        step(graph, "A", [("expand", {"call_id": "c00000000", "fields": ["*"]})])
    step(graph, "A", [("search_volume", {"keyword": "second"})])
    step(graph, "A", [("tracetrim_done", {"answer": "both done"})])
    got = {name: [e.get("arguments", {}).get("keyword") for e in run if e["kind"] == "call"]
           for name, run in traces(tmp_path).items()}
    assert got == {"run-0001.jsonl": ["first", "second"]}


def _in_time(fn, seconds=10):
    import threading
    box = {}
    th = threading.Thread(target=lambda: box.setdefault("out", fn()), daemon=True)
    th.start()
    th.join(seconds)
    assert not th.is_alive(), "the call never returned"
    return box.get("out")


def test_an_idle_closing_that_fails_lets_the_call_go_on_in_the_open_run(tmp_path, monkeypatch):
    tt = TraceTrim(tmp_path, min_runs=5, idle_seconds=0.05)
    graph = graph_with(tt)
    step(graph, "A", [("search_volume", {"keyword": "first"})])
    time.sleep(0.1)
    tries = []

    def full_disk():
        tries.append(1)
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(tt.auto.learner, "close_unattended", full_disk)
    with _nothing():
        _in_time(lambda: step(graph, "A", [("search_volume", {"keyword": "second"})]))
    assert 1 <= len(tries) <= 2                  # the call, and at most the sweep: never again at once
    monkeypatch.undo()
    step(graph, "A", [("tracetrim_done", {"answer": "both done"})])
    got = {name: [e.get("arguments", {}).get("keyword") for e in run if e["kind"] == "call"]
           for name, run in traces(tmp_path).items()}
    assert got == {"run-0001.jsonl": ["first", "second"]}


class _nothing:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_the_sweep_relearns_once_for_all_the_runs_it_closes(tmp_path, monkeypatch):
    tt = TraceTrim(tmp_path, min_runs=2, idle_seconds=0.05)
    graph = graph_with(tt)
    for i in range(12):
        step(graph, f"gone-{i}", [("search_volume", {"keyword": f"task {i}"})])
    learned = []
    real = tt.auto.engine.learn_policy
    monkeypatch.setattr(tt.auto.engine, "learn_policy", lambda: learned.append(1) or real())
    time.sleep(0.1)
    step(graph, "Z", [("search_volume", {"keyword": "still here"})])
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and len(traces(tmp_path)) < 12:
        time.sleep(0.02)
    time.sleep(0.2)
    assert len(traces(tmp_path)) == 12 and len(learned) == 1


@pytest.mark.parametrize("traffic", [False, True])
def test_an_answer_after_the_pause_records_nothing_whatever_the_traffic(tmp_path, traffic):
    tt = TraceTrim(tmp_path, min_runs=5, idle_seconds=0.05)
    graph = graph_with(tt)
    step(graph, "A", [("search_volume", {"keyword": "old task"})])
    time.sleep(0.1)
    if traffic:
        step(graph, "B", [("search_volume", {"keyword": "another conversation"})])
        time.sleep(0.1)
    out = step(graph, "A", [("tracetrim_done", {"answer": "late answer"})])
    assert out[0].content == "Recorded."
    names = sorted(traces(tmp_path))
    assert names[0] == "run-0001-noanswer.jsonl" or "run-0001-noanswer.jsonl" in names
    assert not any("late answer" in json.dumps(run) for run in traces(tmp_path).values())


def test_a_sweep_that_cannot_start_a_thread_blocks_nothing(tmp_path, monkeypatch):
    import threading
    tt = TraceTrim(tmp_path, min_runs=5, idle_seconds=0.05)
    graph = graph_with(tt)
    step(graph, "A", [("search_volume", {"keyword": "first"})])
    time.sleep(0.1)

    import types

    import tracetrim.langgraph as lg

    class NoThread(threading.Thread):
        def start(self):
            raise RuntimeError("can't create new thread at interpreter shutdown")
    monkeypatch.setattr(lg, "threading", types.SimpleNamespace(Thread=NoThread))   # only tracetrim's own thread
    _in_time(lambda: step(graph, "Z", [("search_volume", {"keyword": "other"})]))
    monkeypatch.undo()
    _in_time(lambda: step(graph, "A", [("search_volume", {"keyword": "second"})]))


def test_a_users_tool_with_tracetrims_name_is_refused(tmp_path):
    tt = TraceTrim(tmp_path)
    impostor = StructuredTool.from_function(lambda call_id, fields: "mine", name="expand", description="not ours")
    g = StateGraph(MessagesState)
    g.add_node("tools", ToolNode([impostor, tt.tools[1]], wrap_tool_call=tt.wrap_tool_call))
    g.add_edge(START, "tools")
    g.add_edge("tools", END)
    with pytest.raises(ValueError, match="collides"):
        step(g.compile(), "A", [("expand", {"call_id": "c1", "fields": ["*"]})])


def test_flush_keeps_every_open_run_and_skips_empty_ones(tmp_path):
    tt = TraceTrim(tmp_path, min_runs=5)
    graph = graph_with(tt)
    step(graph, "A", [("search_volume", {"keyword": "a"})])
    step(graph, "B", [("search_volume", {"keyword": "b"})])
    tt._thread("empty")
    tt.flush()
    assert sorted(traces(tmp_path)) == ["run-0001-noanswer.jsonl", "run-0002-noanswer.jsonl"]


def test_a_closing_does_not_modify_the_ai_message_in_the_state(tmp_path):
    # Third review, 2: the answer was normalised inside the AI message, altering the conversation's history.
    tt = TraceTrim(tmp_path, min_runs=5)
    graph = graph_with(tt)
    step(graph, "A", [("search_volume", {"keyword": "x"})])
    msg = message("A", [("tracetrim_done", {"answer": {"volume": 1600}})])
    out = graph.invoke({"messages": [msg]}, config={"configurable": {"thread_id": "A"}})
    assert out["messages"][0].tool_calls[0]["args"] == {"answer": {"volume": 1600}}
    assert out["messages"][1].content == "Recorded."
    [run] = traces(tmp_path).values()
    assert json.loads(run[-1]["text"]) == {"volume": 1600}


def test_a_refused_closing_with_siblings_is_counted(tmp_path):
    tt = TraceTrim(tmp_path, min_runs=5)
    graph = graph_with(tt)
    step(graph, "A", [("search_volume", {"keyword": "x"}), ("tracetrim_done", {"answer": "x"})])
    assert tt.auto.learner.state["refused_closings"] == 1


# ---------------------------------------------------------------- 1.7: the billed tokens of each turn

def u(i, c, o):
    return {"input_tokens": i, "output_tokens": o, "total_tokens": i + o, "input_token_details": {"cache_read": c}}


def billed(thread, calls, usage, n=[0]):              # noqa: B006 - a counter for unique ids
    n[0] += 1
    m = message(f"{thread}{n[0]}", calls)
    return m.model_copy(update={"usage_metadata": usage, "id": f"ai-{thread}-{n[0]}"})


def runs_usage(workdir):
    return {k: v.get("usage") for k, v in json.loads((workdir / "savings.json").read_text())["runs"].items()}


def memory_graph(tt):
    from langgraph.checkpoint.memory import MemorySaver
    g = StateGraph(MessagesState)
    g.add_node("tools", ToolNode([search_volume, *tt.tools], wrap_tool_call=tt.wrap_tool_call,
                                 awrap_tool_call=tt.awrap_tool_call))
    g.add_edge(START, "tools")
    g.add_edge("tools", END)
    return g.compile(checkpointer=MemorySaver())


def send(graph, thread, messages):
    return graph.invoke({"messages": messages}, config={"configurable": {"thread_id": thread}})["messages"]


def test_the_usage_of_each_ai_message_is_saved_with_its_run(tmp_path):
    tt = TraceTrim(tmp_path, min_runs=3)
    graph = graph_for(tt)
    for g in (graph.invoke,):
        g({"messages": [billed("A", [("search_volume", {"keyword": "a"})], u(1000, 0, 50))]},
          config={"configurable": {"thread_id": "A"}})
        g({"messages": [billed("A", [("tracetrim_done", {"answer": "a has 1600"})], u(1850, 1000, 30))]},
          config={"configurable": {"thread_id": "A"}})
    assert runs_usage(tmp_path) == {"run-0001": [[1000, 0, 50], [1850, 1000, 30]]}


def test_in_a_conversation_the_turn_after_recorded_belongs_to_no_run(tmp_path):
    """With a checkpointer the state holds the whole conversation: each run takes its own responses, and the one
    that shows the answer again after "Recorded." is the closing's own turn."""
    from langchain_core.messages import HumanMessage
    tt = TraceTrim(tmp_path, min_runs=3)
    graph = memory_graph(tt)
    send(graph, "A", [HumanMessage("volume of a?"), billed("A", [("search_volume", {"keyword": "a"})], u(1000, 0, 50))])
    send(graph, "A", [billed("A", [("tracetrim_done", {"answer": "a has 1600"})], u(1850, 0, 30))])
    send(graph, "A", [AIMessage("a has 1600", id="shown", usage_metadata=u(1900, 0, 10)), HumanMessage("and b?"),
                      billed("A", [("search_volume", {"keyword": "b"})], u(2000, 1024, 40))])
    send(graph, "A", [billed("A", [("tracetrim_done", {"answer": "b has 1600"})], u(2900, 1024, 20))])
    assert runs_usage(tmp_path) == {"run-0001": [[1000, 0, 50], [1850, 0, 30]],
                                    "run-0002": [[2000, 1024, 40], [2900, 1024, 20]]}


def test_close_with_the_messages_takes_the_final_answer_too(tmp_path):
    tt = TraceTrim(tmp_path, min_runs=3)
    graph = memory_graph(tt)
    out = send(graph, "A", [billed("A", [("search_volume", {"keyword": "a"})], u(1000, 0, 50))])
    final = AIMessage("a has 1600", id="final", usage_metadata=u(1700, 0, 25))
    tt.close("A", "a has 1600", messages=out + [final])
    assert runs_usage(tmp_path) == {"run-0001": [[1000, 0, 50], [1700, 0, 25]]}


def test_a_run_without_its_last_turn_saves_no_usage(tmp_path):
    """close without the messages, flush, a response without usage_metadata: no partial split."""
    tt = TraceTrim(tmp_path, min_runs=3)
    graph = graph_for(tt)
    for thread in ("A", "B"):
        graph.invoke({"messages": [billed(thread, [("search_volume", {"keyword": "a"})], u(1000, 0, 50))]},
                     config={"configurable": {"thread_id": thread}})
    tt.close("A", "a has 1600")
    tt.flush()
    graph.invoke({"messages": [message("C", [("search_volume", {"keyword": "c"})])]},     # no usage_metadata
                 config={"configurable": {"thread_id": "C"}})
    graph.invoke({"messages": [billed("C", [("tracetrim_done", {"answer": "c has 1600"})], u(1500, 0, 20))]},
                 config={"configurable": {"thread_id": "C"}})
    assert set(runs_usage(tmp_path).values()) == {None}


def test_after_a_closing_with_no_boundary_unplaced_responses_drop_the_runs_usage(tmp_path):
    """A run closed for telemetry leaves its last responses unread: the next run cannot tell them from its own."""
    from langchain_core.messages import HumanMessage
    tt = TraceTrim(tmp_path, min_runs=3)
    graph = memory_graph(tt)
    send(graph, "A", [billed("A", [("search_volume", {"keyword": "a"})], u(1000, 0, 50))])
    tt.close("A", None)
    send(graph, "A", [AIMessage("a has 1600", id="unread", usage_metadata=u(1900, 0, 10)), HumanMessage("and b?"),
                      billed("A", [("search_volume", {"keyword": "b"})], u(2000, 0, 40))])
    send(graph, "A", [billed("A", [("tracetrim_done", {"answer": "b has 1600"})], u(2900, 0, 20))])
    # and the run after it, closed by tracetrim_done, is placed again
    send(graph, "A", [HumanMessage("and c?"), billed("A", [("search_volume", {"keyword": "c"})], u(3000, 0, 40))])
    send(graph, "A", [billed("A", [("tracetrim_done", {"answer": "c has 1600"})], u(3900, 0, 20))])
    got = runs_usage(tmp_path)
    assert list(got.values()) == [None, None, [[3000, 0, 40], [3900, 0, 20]]]


def test_the_async_path_saves_the_usage_too(tmp_path):
    tt = TraceTrim(tmp_path, min_runs=3)
    graph = graph_for(tt)

    async def go():
        for calls, usage in (([("search_volume", {"keyword": "a"})], u(1000, 0, 50)),
                             ([("tracetrim_done", {"answer": "a has 1600"})], u(1850, 0, 30))):
            await graph.ainvoke({"messages": [billed("A", calls, usage)]}, config={"configurable": {"thread_id": "A"}})
        msgs = [billed("B", [("search_volume", {"keyword": "b"})], u(900, 0, 10))]
        out = await graph.ainvoke({"messages": msgs}, config={"configurable": {"thread_id": "B"}})
        await tt.aclose("B", "b", messages=out["messages"] + [AIMessage("b", id="fb", usage_metadata=u(990, 0, 5))])

    asyncio.run(go())
    assert runs_usage(tmp_path) == {"run-0001": [[1000, 0, 50], [1850, 0, 30]], "run-0002": [[900, 0, 10], [990, 0, 5]]}


def test_the_report_splits_the_cost_of_langgraph_runs(tmp_path):
    tt = TraceTrim(tmp_path, min_runs=3, prices={"input": 1, "cached": 0.1, "output": 8})
    graph = graph_for(tt)
    for i, thread in enumerate(("A", "B")):
        graph.invoke({"messages": [billed(thread, [("search_volume", {"keyword": "a"})], u(1000, 0, 50))]},
                     config={"configurable": {"thread_id": thread}})
        graph.invoke({"messages": [billed(thread, [("tracetrim_done", {"answer": "a has 1600"})], u(1600 + i, 0, 30))]},
                     config={"configurable": {"thread_id": thread}})
    c = json.loads((tmp_path / "report.json").read_text())["costs"]
    assert c["measure"] == "cost_share" and c["observed"]["runs"] == 2


def test_close_takes_the_messages_by_keyword():
    """STABILITY.md: since 1.7 close and aclose take `messages`."""
    import inspect
    for f in (TraceTrim.close, TraceTrim.aclose):
        assert list(inspect.signature(f).parameters)[1:4] == ["thread_id", "answer", "messages"]


def test_a_run_with_no_tool_call_leaves_no_usage_to_the_next_one(tmp_path):
    """REVISIONE-17: the model called only tracetrim_done; the run is not recorded, and the response's billed tokens
    became the first turn of the next run."""
    tt = TraceTrim(tmp_path, min_runs=3)
    graph = graph_for(tt)
    cfg = {"configurable": {"thread_id": "A"}}
    graph.invoke({"messages": [billed("A", [("tracetrim_done", {"answer": "nothing to look up"})], u(800, 0, 40))]},
                 config=cfg)
    graph.invoke({"messages": [billed("A", [("search_volume", {"keyword": "a"})], u(1000, 0, 50))]}, config=cfg)
    graph.invoke({"messages": [billed("A", [("tracetrim_done", {"answer": "a has 1600"})], u(1850, 0, 30))]},
                 config=cfg)
    assert runs_usage(tmp_path) == {"run-0001": [[1000, 0, 50], [1850, 0, 30]]}


def no_id(call, usage, mid=None):
    """An AI message as a hand-built state may hold it: with no id unless given."""
    return AIMessage(content="", id=mid, usage_metadata=usage,
                     tool_calls=[{"name": "search_volume", "args": {"keyword": call}, "id": call}])


def result(call):
    return ToolMessage("{}", tool_call_id=call, name="search_volume")


@pytest.mark.parametrize("with_ids", [False, True])
@pytest.mark.parametrize("reshape", ["shorter", "same length"])
def test_a_rewritten_history_with_messages_without_id_drops_the_runs_usage(tmp_path, with_ids, reshape):
    """REVISIONE-17, minor 7: an AI message without an id is known by its position. When a reducer trims the history
    (shorter, or kept at the same length by dropping the oldest messages), a new response may sit where an old one
    was and was skipped in silence. The run now saves no billed tokens; with ids nothing changes."""
    tt = TraceTrim(tmp_path, min_runs=3)
    t = tt._thread("A")
    mid = (lambda x: x) if with_ids else (lambda x: None)
    a1, a2, a3 = (no_id(c, u(i, 0, o), mid(f"m-{c}")) for c, i, o in (("a", 1000, 50), ("b", 1200, 40), ("c", 1400, 30)))
    later = [a3] if reshape == "shorter" else [a2, result("b"), a3]
    with tt._cond:
        tt._record_usage(t, [a1], "a")
        tt._record_usage(t, [a1, result("a"), a2], "b")
        tt._record_usage(t, later, "c")
    if with_ids:
        assert t.usage_ok and t.run.usage == [[1000, 0, 50], [1200, 0, 40], [1400, 0, 30]]
    else:
        assert not t.usage_ok


def test_after_a_rewritten_history_positions_count_again_from_the_new_one(tmp_path):
    """The next run is placed again: a response at a position read before the rewrite is a new one."""
    from tracetrim.auto import Run
    tt = TraceTrim(tmp_path, min_runs=3)
    t = tt._thread("A")
    a1, a2, a3, a4 = (no_id(c, u(i, 0, 10)) for c, i in (("a", 1000), ("b", 1200), ("c", 1400), ("d", 1600)))
    with tt._cond:
        tt._record_usage(t, [a1], "a")
        tt._record_usage(t, [a1, result("a"), a2], "b")
        tt._record_usage(t, [a3], "c")                                     # the history was cut
        assert not t.usage_ok
        t.run, t.usage_ok = Run(), True                                    # a new run, as after a closing
        tt._record_usage(t, [a3, result("c"), a4], "d")                    # a4 sits where a2 was
    assert t.usage_ok and t.run.usage == [[1600, 0, 10]]
