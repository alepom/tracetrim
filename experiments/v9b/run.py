"""Protocol v9b, on the runners of v9a.

  python -m experiments.v9b.run dry        # part E on recorded answers with a scripted model, no spend
  python -m experiments.v9b.run seal       # protocol-v9b.lock (once)
  python -m experiments.v9b.run E|F        # paid: needs the lock, the commit and the caps
  python -m experiments.v9b.run analysis   # results/v9b/closing.json, results/v9b/retry.json

Private and git-ignored: out/v9b/.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import random
import re
import shutil
import sys
import tempfile
from pathlib import Path
from statistics import mean

from tracetrim import skill
from tracetrim.measure import tokenizer

from experiments.caps import caps
from experiments.paths import ROOT
from experiments.v3 import live
from experiments.v3.coordinator import digest
from experiments.v9a import analysis as a9
from experiments.v9a import run as r9
from experiments.v9a import servers as s9

PRIVATE, V9A, RESULTS, LOCK = ROOT / "out/v9b", ROOT / "out/v9a", ROOT / "results/v9b", ROOT / "protocol-v9b.lock"
TASKS = [f"pubmed-{i:02}" for i in range(6, 12)]
E = [f"{t}/1/{a}" for i, t in enumerate(TASKS) for a in ("RT" if i % 2 else "TR")] + [f"{t}/2/T" for t in TASKS]
F_OLD = r9.slots("B", "flash")
F_NEW = [f"{t}/3/U" for t in random.Random(261224).sample(r9.HARD, 10)]
FROZEN = ["protocol-v9b.md", "experiments/v9b/run.py", "experiments/v9a/run.py", "experiments/v9a/servers.py", "experiments/v9a/analysis.py",
          "experiments/v9a/material/tasks_c.json", "experiments/v9a/material/schedule.json", "experiments/v3/live.py", "experiments/gemini.py",
          "experiments/tools.py", "experiments/checks.py", "experiments/caps.py", "experiments/prices.json", "experiments/prices-e3.json"]
_tidy = s9.tidy
s9.tidy = lambda s: _tidy(re.sub(r"^\s*https?://(dx\.)?doi\.org/", "", str(s)))      # a DOI written as a link is the DOI


def where(folder: str, root: Path = PRIVATE) -> live.Where:
    every = [V9A / f / "ledger.jsonl" for f in r9.FOLDERS] + [root / f / "ledger.jsonl" for f in "EF"]
    return live.Where(root / folder, also=tuple(p for p in every if p != root / folder / "ledger.jsonl"))


def manifest() -> dict:
    paths = {*(ROOT / p for p in FROZEN), *(p for p in (ROOT / "src/tracetrim").rglob("*") if p.is_file() and "__pycache__" not in p.parts)}
    return {str(p.relative_to(ROOT)): digest(p) for p in sorted(paths)}


def instructions(arm: str, task: str, skill_version: str = "2") -> tuple[str, str]:
    added = "" if arm == "R" else skill.text(strategy=False, done=False, version="2")
    return s9.SYSTEM["pubmed"] + ("\n\n" + added if added else ""), added


def learned(root: Path) -> None:
    """The five learning runs of Part C, alone: the proxy learns from them when it starts."""
    if not root.exists():
        (root / "work/traces").mkdir(parents=True)
        for n in range(1, 6):
            shutil.copy(V9A / f"C/pubmed/work/traces/run-{n:04}.jsonl", root / "work/traces")


def closing(root: Path, upstream: list[str], port: int, client, limits, straight: dict) -> None:
    w = where("E", root)
    learned(w.root / "pubmed")
    proxy = s9.Proxy("pubmed", w.root / "pubmed", upstream, port, False)
    proxy.args += ["--closing", "light"]
    s9.instructions = instructions
    with proxy as p:
        share, before = s9.removed_share(w.root / "pubmed"), json.loads((V9A / "C/pubmed/rule.json").read_text())
        if (share["tools"], share["removed_share"]) != (before["tools"], before["removed_share"]):
            raise SystemExit(f"not the policy of Part C: {share}")
        asyncio.run(s9.go([s for s in E if not live.done(w, s)], w, client, limits, straight, {"url": p.url, "auth": "none"}))


def analyse_closing(root: Path) -> dict:
    w, old, price, count = where("E", root), r9.where("C"), r9.cost_at("gpt"), tokenizer()

    def one(where_, slot):
        trace = where_.trace(slot)
        meta, (right, asked) = json.loads(trace.with_suffix(".meta.json").read_text()), s9.score(trace)
        rows = [r for r in map(json.loads, trace.open()) if r["kind"] == "call"]
        return {"cost": price(meta["usage"]), "turns": meta["turns"], "expand": meta["expand_calls"], "right": right, "asked": asked,
                "closed": sum(r["tool"] == "tracetrim_done" for r in rows), "errors": sum(r["outcome"] != "ok" for r in rows),
                "result_tokens": sum(count(r["output"]) for r in rows if r["tool"] != "tracetrim_done")}
    gone = [s for s in E if not w.trace(s).exists()]
    if gone:
        raise SystemExit(f"{len(gone)} runs are not there yet")
    arms = {"T": {t: [one(w, f"{t}/{r}/T") for r in (1, 2)] for t in TASKS}, "R": {t: [one(w, f"{t}/1/R")] for t in TASKS},
            "T_always": {t: [one(old, f"{t}/1/T")] for t in TASKS}, "R_v9a": {t: [one(old, f"{t}/1/R")] for t in TASKS}}
    both = {t: arms["R"][t] + arms["R_v9a"][t] for t in TASKS}
    state = json.loads((w.root / "pubmed/work/state.json").read_text())
    names = sorted(p.name for p in (w.root / "pubmed/work/traces").iterdir())
    facts = {k: sum(r["right"] for v in x.values() for r in v) / sum(r["asked"] for v in x.values() for r in v) for k, x in arms.items()}
    offered = sum(r["closed"] for v in arms["T"].values() for r in v)
    res = {"protocol": "protocol-v9b.md, part E", "primary_T_over_T_always": a9.ratio([a9.pairs(arms["T"], arms["T_always"])]),
           "T_over_R": a9.ratio([a9.pairs(arms["T"], arms["R"])]), "T_over_R_both_days": a9.ratio([a9.pairs(arms["T"], both)]),
           "R_over_R_v9a": a9.ratio([a9.pairs(arms["R"], arms["R_v9a"])]),
           "arms": {k: {n: round(mean(mean(r[n] for r in v) for v in x.values()), 3) for n in ("turns", "expand", "result_tokens", "errors", "closed")}
                    | {"facts": round(facts[k], 3)} for k, x in arms.items()},
           "by_task": {t: {"T": [round(r["cost"] / mean(x["cost"] for x in both[t]), 3) for r in arms["T"][t]],
                           "closed": [r["closed"] for r in arms["T"][t]], "expand": [r["expand"] for r in arms["T"][t]]} for t in TASKS},
           "runs_recorded": state["runs"], "with_an_answer": state["complete_runs"], "traces_without_answer": sum("noanswer" in n for n in names)}
    recorded = state["runs"] == 5 + 12 and state["complete_runs"] == 5 + offered
    res["on_by_default"] = res["primary_T_over_T_always"]["ci95"][1] < 1 and facts["T"] >= facts["R"] - .02 and recorded
    return res


def analyse_retry() -> dict:
    """The analysis of Part B of v9a on the longer sequence; the other sequence stays as it was."""
    a9.where = lambda folder: where("F") if folder == "B/flash" else r9.where(folder)
    a9.slots = lambda part, model: F_OLD + F_NEW if model == "flash" else r9.slots(part, model)
    seq = a9.part_b()["sequences"]["flash"]
    new = seq["by_run"][len(F_OLD):]
    return {"protocol": "protocol-v9b.md, part F", "runs": len(new), "brake_events": [e for e in seq["brake_events"] if e["after_run"] > len(F_OLD)],
            "cost_over_R": {k: round(math.exp(mean(math.log(r["over_R"]) for r in x)), 3) for k, x in
                            (("trimmed", [r for r in new if r["trimmed"]]), ("whole", [r for r in new if not r["trimmed"]])) if x},
            "expand": sum(r["expand"] for r in new), "by_run": new}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["dry", "seal", "E", "F", "analysis"])
    a = p.parse_args(argv)
    if a.command == "dry":
        root = Path(tempfile.mkdtemp(prefix="v9b-dry-"))
        stdio = [sys.executable, str(ROOT / "experiments/mcp_servers/recorded_server.py"), str(s9.SOURCE / "pubmed.json")]
        closing(root, ["--upstream-cmd", " ".join(stdio)], 19041, s9.Scripted(), (1e6, 1e6), {"command": stdio[0], "args": stdio[1:]})
        return print(json.dumps(analyse_closing(root), indent=1), root)
    if a.command == "seal":
        if LOCK.exists():
            raise FileExistsError(LOCK)
        return LOCK.write_text(json.dumps(manifest(), indent=1) + "\n")
    if a.command == "analysis":
        RESULTS.mkdir(parents=True, exist_ok=True)
        for name, res in (("closing", analyse_closing(PRIVATE)), ("retry", analyse_retry())):
            (RESULTS / f"{name}.json").write_text(json.dumps(res, indent=1) + "\n")
            print(json.dumps(res, indent=1))
        return
    r9.committed("protocol-v9b.md", "protocol-v9b.lock", "experiments", "src")
    if json.loads(LOCK.read_text()) != manifest():
        raise SystemExit("frozen materials differ from protocol-v9b.lock")
    limits, w = caps("v9a"), where(a.command)
    live.may_start(w, limits)
    if a.command == "E":
        servers = PRIVATE / "pubmed.servers.json"
        servers.parent.mkdir(parents=True, exist_ok=True)
        spec = {"url": s9.URLS["pubmed"], "auth": "none"}
        servers.write_text(json.dumps({"mcpServers": {"pubmed": spec}}))
        closing(PRIVATE, ["--servers", str(servers)], 18941, r9.client_for("gpt"), limits, spec)
    else:
        if not w.root.exists():
            for part in ("work", "states", "traces"):
                shutil.copytree(V9A / "B/flash" / part, w.root / part)
        live.instructions, live.cost = r9.instructions, r9.cost_at("flash")
        asyncio.run(r9.sequence("flash", F_OLD + F_NEW, w, r9.client_for("flash"), True, limits))
    print("spent", round(live.spent(w), 2))


if __name__ == "__main__":
    main()
