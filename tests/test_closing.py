"""`--closing light` (1.9): the final answer is asked for only while learning and now and then."""
import asyncio
import json

import pytest

from test_background_relearn import ANSWER, UPSTREAM, capture_learners, capture_uvicorn, start_http, stop_http
from tracetrim import auto, cli, proxy, skill
from tracetrim.auto import ANSWER_EVERY, Learner


def closed(learner, answer=None, asked_back=False):
    learner.events.append({"kind": "call", "tool": "t", "arguments": {}, "output": '{"a": 1, "b": 2}'})
    if asked_back:
        learner.run.notes.append({"kind": "expand", "tool": "t", "call_id": "c1", "index": 0, "requested": ["b"],
                                  "recovered": ["b"], "repeat": False, "counts": True, "targeted": ["b"], "broad": False, "after": 1})
    learner.done(answer)


def test_when_the_answer_is_wanted(tmp_path):
    learner = Learner(tmp_path, 2)
    asked = []
    for _ in range(2 + 2 * ANSWER_EVERY):
        asked.append(learner.wants_answer())
        closed(learner, "1" if asked[-1] else None)
    assert asked == [True, True, *([False] * (ANSWER_EVERY - 1) + [True]) * 2]
    closed(learner)
    assert not learner.wants_answer()
    closed(learner, asked_back=True)
    assert learner.wants_answer() and Learner(tmp_path, 2).wants_answer()
    closed(learner, "1")
    assert not learner.wants_answer()


def test_a_run_closed_without_an_answer_when_one_was_wanted_leaves_it_wanted(tmp_path):
    learner = Learner(tmp_path, 1)
    closed(learner, "1")
    for _ in range(ANSWER_EVERY + 3):
        closed(learner)
    assert learner.wants_answer()


@pytest.mark.parametrize("closing, isolated", [("always", True), ("light", True), ("light", False)])
def test_over_http_a_run_ends_with_its_session(tmp_path, monkeypatch, closing, isolated):
    """Without isolated sessions, when the next client lists the tools."""
    from mcp import Client
    monkeypatch.setattr(auto, "SAME_TASK", 0)
    servers, learners = capture_uvicorn(monkeypatch), capture_learners(monkeypatch)
    o = proxy.Options(upstream_cmd=UPSTREAM, auto_dir=str(tmp_path / "work"), quiet=True, min_runs=2, idle_seconds=300,
                      isolate_sessions=isolated, background_relearn=True, closing=closing)

    async def go():
        task, url = await start_http(o, servers)
        offered = []
        try:
            for i in range(4):
                async with Client(url, mode="legacy") as client:
                    offered.append("tracetrim_done" in {t.name for t in (await client.list_tools()).tools})
                    assert not (await client.call_tool("volumes", {})).is_error
                    if offered[-1] and i < 3:
                        await client.call_tool("tracetrim_done", {"answer": ANSWER})
                for _ in range(100):             # far less than the pause
                    if learners[-1].state["runs"] == i + 1 or not isolated and i > 1:
                        break
                    await asyncio.sleep(0.05)
                assert learners[-1].state["runs"] == (i if not isolated and i > 1 else i + 1)
        finally:
            await stop_http(task, servers)
        return offered
    assert asyncio.run(go()) == ([True] * 4 if closing == "always" else [True, True, False, False])
    names = sorted(p.name for p in (tmp_path / "work/traces").iterdir())
    kept = 3 if closing == "always" else 2
    assert names == [f"run-000{i}{'' if i <= kept else '-noanswer'}.jsonl" for i in range(1, 5)]
    # The savings of a run with no answer are counted: the brake judges by them.
    assert len(json.loads((tmp_path / "work/savings.json").read_text())["runs"]) == 4


@pytest.mark.parametrize("shared", [False, True])
def test_a_client_with_one_session_for_every_task_never_mixes_them(tmp_path, monkeypatch, shared):
    """It lists the tools at each task: the runs not asked for an answer end there."""
    from mcp import Client
    monkeypatch.setattr(auto, "SAME_TASK", 0)            # no pause between the tasks of this test
    kw = {"shared": True, "isolate_sessions": True} if shared else {}
    server, learner = proxy._server(proxy.Options(upstream_cmd=UPSTREAM, auto_dir=str(tmp_path / "work"), quiet=True, min_runs=2,
                                                  idle_seconds=300, closing="light", **kw))
    monkeypatch.setattr(auto, "ANSWER_EVERY", 3)

    async def go():
        offered = []
        async with Client(server, mode="legacy") as client:
            for i in range(6):
                offered.append("tracetrim_done" in {t.name for t in (await client.list_tools()).tools})
                for _ in range(i + 1):
                    assert not (await client.call_tool("volumes", {})).is_error
                if offered[-1]:
                    await client.call_tool("tracetrim_done", {"answer": ANSWER})
        return offered
    assert asyncio.run(go()) == [True, True, False, False, True, False]
    calls = {p.name: sum('"kind": "call"' in line for line in p.open()) for p in sorted((tmp_path / "work/traces").iterdir())}
    got = {"run-0001.jsonl": 1, "run-0002.jsonl": 2, "run-0003-noanswer.jsonl": 3, "run-0004-noanswer.jsonl": 4, "run-0005.jsonl": 5}
    assert {k: v for k, v in calls.items() if not k.startswith("run-0006")} == got


def test_the_skill_asks_for_the_closing_only_when_it_is_always_there(tmp_path):
    for closing, there in (("always", True), ("light", False)):
        server, _ = proxy._server(proxy.Options(upstream_cmd=UPSTREAM, auto_dir=str(tmp_path / closing), quiet=True, closing=closing))
        assert server.instructions == skill.pointer(done=there)


def test_the_option(monkeypatch):
    seen = []

    async def serve(o, **_):
        seen.append((o.closing, o.isolate_sessions))
    monkeypatch.setattr("tracetrim.proxy.serve", serve)
    monkeypatch.setattr("tracetrim.proxy.serve_http", serve)
    base = ["proxy", "--upstream-cmd", "x", "--auto", "w"]
    cli.main(base)
    cli.main([*base, "--closing", "light"])
    cli.main([*base, "--closing", "light", "--http", "1"])
    cli.main([*base, "--closing", "always"])
    assert seen == [("light", False)] * 3 + [("always", False)]
    with pytest.raises(SystemExit, match="--auto"):
        cli.main(["proxy", "--upstream-cmd", "x", "--closing", "always"])


def test_langgraph_without_the_closing_tool(tmp_path):
    pytest.importorskip("langgraph")
    from tracetrim.langgraph import TraceTrim
    assert [t.name for t in TraceTrim(tmp_path / "a").tools] == ["expand", "tracetrim_done"]
    tt = TraceTrim(tmp_path / "b", done_tool=False)
    assert [t.name for t in tt.tools] == ["expand"] and "tracetrim_done" not in tt.instructions
    assert auto.DONE["name"] in TraceTrim(tmp_path / "a").instructions


def calls_per_run(work):
    return {p.name: sum('"kind": "call"' in line for line in p.open()) for p in sorted((work / "traces").iterdir())}


@pytest.mark.parametrize("isolated", [False, True])
@pytest.mark.parametrize("closing", ["always", "light"])
def test_calls_with_arguments_on_the_new_protocol_do_not_end_the_run(tmp_path, monkeypatch, closing, isolated):
    """On 2026-07-28 the SDK looks up the tool's schema before each call that has arguments. It used our listing for
    it, and every call looked like a new task: one run per call, and the answers lost (review of 1.9)."""
    from mcp import Client
    monkeypatch.setattr(auto, "SAME_TASK", 0)
    servers = capture_uvicorn(monkeypatch)
    o = proxy.Options(upstream_cmd=UPSTREAM, auto_dir=str(tmp_path / "work"), quiet=True, min_runs=2, idle_seconds=300,
                      isolate_sessions=isolated, closing=closing)

    async def go():
        task, url = await start_http(o, servers)
        try:
            async with Client(url) as client:                # the protocol the SDK chooses by itself
                await client.list_tools()
                for k in range(4):
                    for _ in range(3):
                        assert not (await client.call_tool("volumes", {"q": f"task {k}"})).is_error
                    assert not (await client.call_tool("tracetrim_done", {"answer": ANSWER})).is_error
        finally:
            await stop_http(task, servers)
    asyncio.run(go())
    assert calls_per_run(tmp_path / "work") == {f"run-000{i}.jsonl": 3 for i in range(1, 5)}


@pytest.mark.parametrize("closing", ["always", "light"])
def test_a_client_that_lists_before_every_turn_keeps_one_run_per_task(tmp_path, closing):
    """And the same tools for the whole task: a list that changes would also cost the provider's prompt cache."""
    from mcp import Client
    server, learner = proxy._server(proxy.Options(upstream_cmd=UPSTREAM, auto_dir=str(tmp_path / "work"), quiet=True, min_runs=2,
                                                  idle_seconds=300, closing=closing))

    async def go():
        async with Client(server, mode="legacy") as client:
            for k in range(3):
                seen = []
                for _ in range(4):
                    seen.append("tracetrim_done" in {t.name for t in (await client.list_tools()).tools})
                    await client.call_tool("volumes", {})
                assert len(set(seen)) == 1
                if seen[0]:
                    await client.call_tool("tracetrim_done", {"answer": ANSWER})
    asyncio.run(go())
    learner.flush()                               # the last run of `light` is still open
    assert list(calls_per_run(tmp_path / "work").values()) == [4, 4, 4]


def test_a_listing_never_waits_for_a_relearning(tmp_path, monkeypatch):
    import time
    from mcp import Client
    monkeypatch.setattr(auto, "SAME_TASK", 0)
    server, learner = proxy._server(proxy.Options(upstream_cmd=UPSTREAM, auto_dir=str(tmp_path / "work"), quiet=True, min_runs=2,
                                                  idle_seconds=300))

    async def go():
        async with Client(server, mode="legacy") as client:
            for _ in range(2):
                await client.list_tools()
                await client.call_tool("volumes", {})
                await client.call_tool("tracetrim_done", {"answer": ANSWER})
            await client.list_tools()
            await client.call_tool("volumes", {})
            relearn, done = Learner._relearn, []

            def slow(self):
                time.sleep(1)
                done.append(1)
                return relearn(self)
            monkeypatch.setattr(Learner, "_relearn", slow)
            await client.list_tools()
            assert not done and learner.state["runs"] == 2          # the run is still open: the next call closes it
            await client.call_tool("volumes", {})
            assert done and learner.state["runs"] == 3
    asyncio.run(go())


def test_an_expand_that_comes_after_the_run_asks_for_the_next_answer(tmp_path):
    learner = Learner(tmp_path, 2)
    closed(learner, "1")
    closed(learner, "1")
    closed(learner)
    assert not learner.wants_answer()
    learner._late([], counted="t")
    assert learner.wants_answer()


def test_a_run_left_open_counts_as_closed_without_its_answer(tmp_path):
    learner = Learner(tmp_path, 2)
    closed(learner, "1")
    closed(learner, "1")
    for _ in range(ANSWER_EVERY - 2):
        closed(learner)
    assert not learner.wants_answer() and learner.wants_answer(auto.Run())
    learner = Learner(tmp_path / "b", 2)
    closed(learner, "1")
    closed(learner, "1")
    assert not learner.wants_answer(auto.Run())
    assert learner.wants_answer(auto.Run(notes=[{"kind": "expand", "counts": True}]))


def test_nothing_is_sampled_in_a_run_whose_answer_is_not_asked(tmp_path):
    learner = Learner(tmp_path, 1, adaptive=auto.Adaptive(sample_rate=1.0, sample_max_share=1.0))
    learner.sample("t", 100)                      # nothing removed yet: over the limit, counted as removed
    learner.run.answer_expected = False
    assert not learner.sample("t", 10)
    learner.run.answer_expected = True
    assert learner.sample("t", 10)


def test_a_client_that_calls_before_it_lists_is_asked_too(tmp_path):
    from mcp import Client
    server, _ = proxy._server(proxy.Options(upstream_cmd=UPSTREAM, auto_dir=str(tmp_path / "work"), quiet=True, min_runs=2,
                                            idle_seconds=300))

    async def go():
        async with Client(server, mode="legacy") as client:
            await client.call_tool("volumes", {})
            return {t.name for t in (await client.list_tools()).tools}
    assert "tracetrim_done" in asyncio.run(go())
