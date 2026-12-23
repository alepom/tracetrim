"""Part C of protocol-v9a.md: an agent on two open MCP servers, through the real proxy in automatic mode.

  python -m experiments.v9a.servers tasks              # material/tasks_c.json, from the answers of author.py (once)
  python -m experiments.v9a.servers dry                # the same loop on the recorded answers, a scripted model, no spend
  python -m experiments.v9a.servers learn pubmed|aws   # paid: 5 runs through the proxy; then the futility rule
  python -m experiments.v9a.servers compare pubmed|aws # paid: the 6 tasks kept apart, R and T one after the other
  python -m experiments.v9a.servers analysis           # results/v9a/part_c.json

Arm L (learning) and T: one proxy process per server, over HTTP, kept for the whole stage, as an application would; a new
MCP session per run. R: the same agent on the server itself. At most one call a second reaches a server.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from statistics import mean
from types import SimpleNamespace as NS

from tracetrim import skill
from tracetrim.engine import Engine, ToolCall, ToolResult
from tracetrim.measure import tokenizer
from tracetrim.proxy import transport_for
from tracetrim.runtime import Policy
from tracetrim.traces import load

from experiments.caps import caps
from experiments.checks import final_json
from experiments.paths import ROOT
from experiments.tools import DataForSEO
from experiments.v3 import live

from .analysis import ratio
from .author import OUT as SOURCE
from .author import URLS
from .run import DATA, PRIVATE, client_for, committed, cost_at, where

TASKS = DATA / "tasks_c.json"
RESULT = ROOT / "results/v9a/part_c.json"
LEARN = 5
PORTS = {"pubmed": 18931, "aws": 18932}
FUTILE = .10
SYSTEM = {
    "pubmed": "You keep the reading list of a medical journal club. You receive the PMIDs of some papers. Look them up in PubMed "
              "with your tools and answer with one JSON object, nothing else: {\"papers\": [{\"pmid\", \"title\", \"first_author\" (last "
              "name), \"journal\" (abbreviation), \"year\" (of the issue), \"doi\", \"finding\" (one sentence: the main result, with its key number when there "
              "is one)}]}. Add the further keys the request asks for. Take every value from the tools; write null when they do not have it.",
    "aws": "You are the cloud desk of a company. You receive a question on the availability of AWS products in two regions and on one "
           "service limit. Look both up with your tools and answer with one JSON object, nothing else: {\"availability\": "
           "[{\"product\", \"region\", \"available\" (true only if the product is available there today)}], \"limit\" (the value with its unit), "
           "\"source\" (the URL of the page that states it), \"note\" (one or two sentences for the team that asked)}. Take every value from the tools."}
QUESTIONS = [("What is the maximum timeout of a Lambda function?", r"1[,. ]?800|30 min"), ("What is the longest time SQS keeps a message?", r"14 days|1[,. ]?209[,. ]?600"),
             ("What is the largest object S3 accepts in a single PUT?", r"5 ?(GB|GiB|gigabyte)"), ("What is the maximum size of a DynamoDB item?", r"400 ?K"),
             ("What is the default maximum integration timeout of an API Gateway REST API?", r"29 ?s|29[,. ]?000"),
             ("How long can a Standard workflow of Step Functions run at most?", r"(1|one)[- ]year|365 days"),
             ("What is the maximum size of a Secrets Manager secret?", r"65[,. ]?536|64 ?K"), ("For how long at most can Kinesis Data Streams keep data?", r"365 days|8[,. ]?760"),
             ("What is the maximum size of an EventBridge PutEvents entry?", r"256 ?K|1 ?M"), ("How many containers can an ECS task definition hold?", r"\b10\b"),
             ("What is the maximum size of an SNS message?", r"1 ?MiB|1[,. ]?048[,. ]?576|256 ?K")]
EXTRA = {8: ("For each paper add \"article_types\": the publication types PubMed lists.", "article_types"),
         10: ("For each paper add \"volume\" and \"pages\".", "citation")}


def write_tasks() -> None:
    """The first 5 papers of each search signed by a person first, and what PubMed says of them; the pairs and the statuses AWS gives."""
    out = {}
    answers = [json.loads(c["result"]["content"][0]["text"]) for c in json.loads((SOURCE / "pubmed.json").read_text())["calls"][1::2]]
    for n, a in enumerate(answers, 1):
        papers = [p for p in a["articles"] if "last_name" in p["authors"][0]][:5]
        ask, more = EXTRA.get(n, ("", None))
        out[f"pubmed-{n:02}"] = {
            "prompt": f"Papers for the next meeting: PMID {', '.join(p['identifiers']['pmid'] for p in papers)}. {ask}".strip(),
            "key": [{"pmid": p["identifiers"]["pmid"], "year": p["publication_date"]["year"], "doi": p["identifiers"].get("doi"),
                     "journal": [p["journal"]["iso_abbreviation"], p["journal"]["title"]], "first_author": p["authors"][0]["last_name"],
                     **({"article_types": [t for t in p["article_types"] if t != "Journal Article"]} if more == "article_types" else {}),
                     **({"citation": [v for k, v in p["citation"].items() if k in ("volume", "pages")]} if more == "citation" else {})}
                    for p in papers]}
    calls = json.loads((SOURCE / "aws.json").read_text())["calls"]
    for n, (c, (question, right)) in enumerate(zip(calls[::2], QUESTIONS), 1):
        products = json.loads(c["result"]["content"][0]["text"])["content"]["result"]["products"]
        out[f"aws-{n:02}"] = {
            "prompt": f"Which of {', '.join(products)} are available in {' and '.join(c['arguments']['regions'])}? {question}",
            "key": {"limit": right, "available": {f"{p}|{r}": s["status"] == "isAvailableIn" for p, by in products.items() for r, s in by.items()}}}
    TASKS.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(f"{TASKS}: {len(out)} tasks")


def task_data(task: str) -> dict:
    return json.loads(TASKS.read_text())[task]


def tidy(s) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()


def score(trace: Path) -> tuple[int, int]:
    """(facts right, facts asked) of the final answer; an answer that does not parse has none right."""
    task = trace.parent.parent.name
    key, answer = task_data(task)["key"], final_json(load(trace))
    answer = answer if isinstance(answer, dict) else {}
    right = []
    if task.startswith("aws"):
        said = {(tidy(a.get("product")), a.get("region")): a.get("available") for a in answer.get("availability") or [] if isinstance(a, dict)}
        right = [said.get((tidy(k.split("|")[0]), k.split("|")[1])) is v for k, v in key["available"].items()]
        return sum(right) + bool(re.search(key["limit"], str(answer.get("limit")))), len(right) + 1
    papers = {str(p.get("pmid")): p for p in answer.get("papers") or [] if isinstance(p, dict)}
    for k in key:
        p = papers.get(k["pmid"], {})
        right += [str(p.get("year")) == k["year"], tidy(p.get("journal")) in map(tidy, k["journal"]), tidy(k["first_author"]) in tidy(p.get("first_author"))]
        right += [tidy(p.get("doi")) == tidy(k["doi"])] if k["doi"] else []
        for name in ("article_types", "citation"):
            right += [tidy(x) in tidy(json.dumps(p, ensure_ascii=False)) for x in k.get(name, [])]
    return sum(right), len(right)


# ---------------------------------------------------------------------------------------------- the loop

class Remote(DataForSEO):
    """The tools of a server, straight or through the proxy, every tool it lists."""

    def __init__(self, spec: dict):
        super().__init__([])
        self.spec, self.asked_at = spec, 0.0

    def _transport(self):
        return transport_for("v9a", self.spec)

    async def __aenter__(self):
        await self._connect()
        self.schemas = [{"type": "function", "name": t.name, "description": t.description or "", "strict": False,
                         "parameters": {k: v for k, v in (t.input_schema or {"type": "object", "properties": {}}).items() if k != "$schema"}}
                        for t in (await self.session.list_tools()).tools]
        return self

    async def call(self, name, args):
        if name not in ("expand", "tracetrim_done"):
            await asyncio.sleep(max(0, self.asked_at + 1 - time.time()))
            self.asked_at = time.time()
        return await super().call(name, args)


def instructions(arm: str, task: str, skill_version: str = "2") -> tuple[str, str]:
    added = "" if arm == "R" else skill.text(strategy=False, done=True, version="2")
    return SYSTEM[task.split("-")[0]] + ("\n\n" + added if added else ""), added


class Proxy:
    """The proxy as a process of its own, over HTTP, for one server."""

    def __init__(self, name: str, root: Path, upstream: list[str], port: int, values: bool):
        self.url, self.log = f"http://127.0.0.1:{port}/mcp", root / "proxy.log"
        self.args = [sys.executable, "-m", "tracetrim.cli", "proxy", *upstream, "--http", str(port), "--auto", str(root / "work"),
                     "--min-runs", str(LEARN), "--background-relearn", *(["--structured"] if name == "pubmed" else []),
                     *(["--hidden-values"] if values else [])]

    def __enter__(self):
        self.log.parent.mkdir(parents=True, exist_ok=True)
        self.p = subprocess.Popen(self.args, cwd=ROOT, stdout=self.log.open("a"), stderr=subprocess.STDOUT,
                                  env={**os.environ, "PYTHONPATH": "src"})
        import socket
        for _ in range(150):
            if self.p.poll() is not None:
                raise SystemExit(f"the proxy ended: see {self.log}")
            with socket.socket() as s:
                if s.connect_ex(("127.0.0.1", int(self.url.split(":")[2].split("/")[0]))) == 0:
                    return self
            time.sleep(.2)
        raise SystemExit("the proxy does not answer")

    def __exit__(self, *exc):
        self.p.terminate()
        self.p.wait(30)


async def go(slots, w, client, limits, straight: dict, proxied: dict) -> None:
    live.instructions, live.cost, live.engine_for = instructions, cost_at("gpt"), lambda arm, task: None
    for slot in slots:
        spec = straight if slot.endswith("/R") else proxied
        await live.run_slot(slot, w, client, "gpt-5.6-terra", limits, lambda task: Remote(spec), task_data, {})
        await asyncio.sleep(3)            # the background relearning of the run just closed


def learning(name: str) -> list[str]:
    return [f"{name}-{i:02}/1/L" for i in range(1, LEARN + 1)]


def comparison(name: str) -> list[str]:
    return [f"{name}-{i:02}/1/{a}" for i in range(LEARN + 1, 12) for a in ("RT" if i % 2 else "TR")]


def removed_share(root: Path) -> dict:
    """Of the tokens of the learning runs' results, as compact JSON, the share the learned policy's fields take."""
    count, whole, after = tokenizer(), 0, 0
    config = root / "work/report.config.json"
    done = json.loads((root / "work/state.json").read_text())["complete_runs"]
    if not config.exists() or not json.loads(config.read_text())["tools"]:
        return {"complete_runs": done, "tools": [], "removed_share": 0.0}
    policy = Policy.load(config)
    engine = Engine(policy=policy, breakdown=False)
    for f in sorted((root / "work/traces").glob("run-*.jsonl"))[:LEARN]:
        for e in load(f).events:
            if e.kind != "call" or not e.output or e.tool in ("expand", "tracetrim_done"):
                continue
            try:
                compact = json.dumps(json.loads(e.output), ensure_ascii=False, separators=(",", ":"))
            except ValueError:
                compact = e.output
            whole += count(compact)
            after += min(count(compact), count(engine.observe(ToolCall(e.tool, {}, 0), ToolResult(e.output)).text))
    return {"complete_runs": done, "tools": sorted(policy.tools), "removed_share": round(1 - after / whole, 3)}


def analyse(root: Path) -> dict:
    out, logs = {"protocol": "protocol-v9a.md, part C", "servers": {}}, []
    count, price = tokenizer(), cost_at("gpt")

    def one(w, slot):
        trace = w.trace(slot)
        meta, (right, asked) = json.loads(trace.with_suffix(".meta.json").read_text()), score(trace)
        rows = [r for r in map(json.loads, trace.open()) if r["kind"] == "call"]
        return {"cost": price(meta["usage"]), "turns": meta["turns"], "expand": meta["expand_calls"], "right": right, "asked": asked,
                "result_tokens": sum(count(r["output"]) for r in rows if r["tool"] != "tracetrim_done"),
                "errors": sum(r["outcome"] != "ok" for r in rows), "trimmed": any("[trimmed]" in r["output"] for r in rows)}
    for name in URLS:
        w = where("C", root) if root != PRIVATE else where("C")
        done = [s for s in learning(name) if w.trace(s).exists()]
        if not done:
            continue
        rule = removed_share(w.root / name) if not (w.root / name / "rule.json").exists() else json.loads((w.root / name / "rule.json").read_text())
        res = {"rule": rule, "learning": {k: round(mean(one(w, s)[k] for s in done), 2) for k in ("turns", "result_tokens", "right", "asked", "errors")}}
        tasks = [t for t in sorted({s.split("/")[0] for s in comparison(name)}) if all(w.trace(f"{t}/1/{a}").exists() for a in "RT")]
        if tasks:
            arms = {a: [one(w, f"{t}/1/{a}") for t in tasks] for a in "RT"}
            logs.append([math.log(t["cost"] / r["cost"]) for r, t in zip(arms["R"], arms["T"])])
            res["T_over_R"] = ratio([logs[-1]])
            res |= {a: {k: round(mean(x[k] for x in arms[a]), 3) for k in arms[a][0]} for a in arms}
            res["by_task"] = {t: {"T_over_R": round(b["cost"] / a["cost"], 3), "facts_R": f"{a['right']}/{a['asked']}",
                                  "facts_T": f"{b['right']}/{b['asked']}", "expand": b["expand"]} for t, a, b in zip(tasks, arms["R"], arms["T"])}
            for a in arms:
                res[a].pop("cost")
        out["servers"][name] = res
    if logs:
        out["primary_cost_T_over_R"] = ratio(logs)
    return out


# ---------------------------------------------------------------------------------------------- dry run

class Scripted:
    """Makes the calls the source answers were asked with, one `expand` if fields are hidden, `tracetrim_done` if it is
    there, then the right answer, from the key."""

    def __init__(self):
        self.responses, self.steps = self, {}

    async def create(self, *, input, tools, previous_response_id=None, **_):
        if previous_response_id is None:
            rid, prompt = f"s{len(self.steps) + 1}", input[0]["content"]
            task = next(t for t, d in json.loads(TASKS.read_text()).items() if d["prompt"] == prompt)
            self.steps[rid] = {"task": task, "n": 0, "hidden": None}
        else:
            rid = previous_response_id.split(".")[0]
        s, names = self.steps[rid], {t["name"] for t in tools}
        s["n"] += 1
        for i in input:
            m = re.search(r"call_id=(\w+) hidden: ([^\s,·=]+)", i.get("output", ""))
            s["hidden"] = s["hidden"] or m
        key, answer = task_data(s["task"])["key"], None
        if s["task"].startswith("aws"):
            answer = {"availability": [{"product": k.split("|")[0], "region": k.split("|")[1], "available": v} for k, v in key["available"].items()], "limit": "10"}
        else:
            answer = {"papers": [k | {"journal": k["journal"][0]} for k in key]}
        calls = []
        if s["n"] == 1:
            calls = [(c["tool"], c["arguments"]) for c in recorded_calls(s["task"])]
        elif s["n"] == 2 and s["hidden"]:
            calls = [("expand", {"call_id": s["hidden"][1], "fields": [s["hidden"][2]]})]
        elif not s.get("done") and "tracetrim_done" in names:
            s["done"], calls = True, [("tracetrim_done", {"answer": json.dumps(answer)})]
        out = [NS(type="function_call", name=n, arguments=json.dumps(a), call_id=f"{rid}{s['n']}{j}") for j, (n, a) in enumerate(calls)] or \
            [NS(type="message", content=[NS(text=json.dumps(answer))])]
        return NS(id=f"{rid}.{s['n']}", model="scripted", output=out,
                  usage=NS(input_tokens=1000 * s["n"], output_tokens=50, input_tokens_details=NS(cached_tokens=0)))


def recorded_calls(task: str) -> list[dict]:
    name, n = task.split("-")
    calls = json.loads((SOURCE / f"{name}.json").read_text())["calls"][2 * int(n) - 2:2 * int(n)]
    return calls if name == "aws" else calls[1:]


def dry() -> None:
    root = Path(tempfile.mkdtemp(prefix="v9a-c-dry-"))
    w = where("C", root)

    def one(name):
        stdio = [sys.executable, str(ROOT / "experiments/mcp_servers/recorded_server.py"), str(SOURCE / f"{name}.json")]
        with Proxy(name, w.root / name, ["--upstream-cmd", " ".join(stdio)], PORTS[name] + 100, True) as p:
            for slots in (learning(name), comparison(name)):
                asyncio.run(go(slots, w, Scripted(), (1e6, 1e6), {"command": stdio[0], "args": stdio[1:]}, {"url": p.url, "auth": "none"}))
                if slots == learning(name):
                    print(name, removed_share(w.root / name), flush=True)
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor() as pool:
        list(pool.map(one, URLS))
    print(json.dumps(analyse(root), indent=1))
    print(root)


# ---------------------------------------------------------------------------------------------- campaign

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["tasks", "dry", "learn", "compare", "analysis"])
    p.add_argument("server", nargs="?", choices=list(URLS))
    a = p.parse_args(argv)
    if a.command == "tasks":
        if TASKS.exists():
            raise FileExistsError(TASKS)
        return write_tasks()
    if a.command == "dry":
        return dry()
    if a.command == "analysis":
        res = analyse(PRIVATE)
        RESULT.write_text(json.dumps(res, indent=1) + "\n")
        return print(json.dumps(res, indent=1))
    committed("protocol-v9a.md", "protocol-v9a-c.md", "protocol-v9a-c.lock", "experiments/v9a", "src", "results/v9a/part_a.json")
    from .freeze_c import verify
    verify()
    w, limits = where("C"), caps("v9a")
    live.may_start(w, limits)
    rule = w.root / a.server / "rule.json"
    if a.command == "compare" and json.loads(rule.read_text())["removed_share"] < FUTILE:
        raise SystemExit("futility rule: nothing worth trimming on this server; no comparison")
    values = json.loads((ROOT / "results/v9a/part_a.json").read_text())["on_by_default"]
    slots = learning(a.server) if a.command == "learn" else comparison(a.server)
    # "auth": none, or the client would look for a sign-in these servers do not have.
    servers = w.root / f"{a.server}.servers.json"
    servers.parent.mkdir(parents=True, exist_ok=True)
    servers.write_text(json.dumps({"mcpServers": {a.server: {"url": URLS[a.server], "auth": "none"}}}))
    with Proxy(a.server, w.root / a.server, ["--servers", str(servers)], PORTS[a.server], values) as p:
        asyncio.run(go([s for s in slots if not live.done(w, s)], w, client_for("gpt"), limits,
                       {"url": URLS[a.server], "auth": "none"}, {"url": p.url, "auth": "none"}))
    if a.command == "learn":
        rule.write_text(json.dumps(removed_share(w.root / a.server), indent=1) + "\n")
        print(rule.read_text())


if __name__ == "__main__":
    main()
