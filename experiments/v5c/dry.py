"""Dry run of protocol v5c (no spend): every slot of the schedule through the real loop, tools and engine, with a
scripted model in place of Gemini, into a temporary directory. It checks, slot by slot, what arm J changes and what
the analysis relies on, and stops at the first slot where one of them fails:

  instructions   the skill's expand part describes the notice inside the object, and only the line nowhere
  expand         `expand` is offered with the description of that form
  notice         every trimmed result whose body is a JSON object is valid JSON, its notice the last key
  adapter        the Gemini adapter (experiments/gemini.py) sends that result as an object, notice included
  recovery       an `expand` with the call_id read from the notice returns values, not an error
  error text     an `expand` with an unknown call_id gets the error text of this form

The scripted model, per run: turn 1 looks up the customer of the first e-mail in the prompt; turn 2 lists that
customer's invoices; turn 3 asks for the first hidden group of the first trimmed result, and for an id that does
not exist; then it answers.
"""
from __future__ import annotations

import asyncio
import json
import re
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS

from tracetrim.engine import NOTICE_KEY, split_notice

from experiments.gemini import function_response_payload
from experiments.v3 import live

from .run import ARMS, task_data, tools_factory

EMAIL = re.compile(r"[\w.]+@example\.test")
CUSTOMER = re.compile(r'"id":\s*"(cus_[0-9a-f]+)"')


class Scripted:
    """The `responses.create` the v3 loop calls, scripted."""

    def __init__(self):
        self.responses = self
        self.n = 0
        self.outputs: list[str] = []
        self.tools: list[dict] = []

    async def create(self, *, model, instructions, tools, input=None, previous_response_id=None, **_):
        self.n += 1
        self.tools = tools
        self.outputs += [i.get("output", "") for i in (input or [])
                         if isinstance(i, dict) and i.get("type") == "function_call_output"]
        usage = NS(input_tokens=1000 * self.n, output_tokens=50, input_tokens_details=NS(cached_tokens=0))
        if self.n == 1:
            return self._calls([("stripe_search_customers", {"email": EMAIL.search(input[0]["content"]).group(0)})], usage)
        if self.n == 2:
            found = next((m.group(1) for o in self.outputs for m in [CUSTOMER.search(o)] if m), None)
            if found:
                return self._calls([("stripe_list_invoices", {"customer": found})], usage)
        if self.n <= 3:
            notice = next((n for o in self.outputs for n in [split_notice(o)[1]] if n), None)
            if notice:
                group = notice["hidden"][0].split(" (")[0]
                return self._calls([("expand", {"call_id": notice["call_id"], "fields": [group]}),
                                    ("expand", {"call_id": "cdeadbeef", "fields": [group]})], usage)
        return NS(id=f"r{self.n}", model="scripted", usage=usage,
                  output=[NS(type="message", content=[NS(type="output_text", text="Scripted answer.")])])

    def _calls(self, calls, usage):
        items = [NS(type="function_call", name=n, arguments=json.dumps(a), call_id=f"fc{self.n}{i}")
                 for i, (n, a) in enumerate(calls)]
        return NS(id=f"r{self.n}", model="scripted", usage=usage, output=items)


def check(slot: str, where: live.Where, client: Scripted) -> dict:
    trace = [json.loads(line) for line in where.trace(slot).open()]
    system = trace[0]["text"]
    calls = [r for r in trace if r.get("kind") == "call"]
    ordinary = [r for r in calls if r["tool"] != "expand"]
    expands = [r for r in calls if r["tool"] == "expand"]
    trimmed = [r.get("sent") or r["output"] for r in ordinary if split_notice(r.get("sent") or r["output"])[1]]
    objects = []
    for sent in trimmed:
        body = split_notice(sent)[0]
        if body.startswith("{"):
            objects.append(sent)
    inside = [s for s in objects if s.endswith("}") and list(json.loads(s))[-1] == NOTICE_KEY]
    adapter = [s for s in objects if NOTICE_KEY in function_response_payload(s)]
    expand_tool = next(t for t in client.tools if t["name"] == "expand")
    row = {"slot": slot,
           "instructions": '"[trimmed]": {"call_id"' in system and "ends with a line" not in system
                           and "`[trimmed]` lines" not in system,
           "expand": "last key of a JSON object" in expand_tool["description"],
           "trimmed": len(trimmed), "objects": len(objects),
           "notice": len(inside) == len(objects) > 0,
           "adapter": len(adapter) == len(objects) > 0,
           "recovery": len(expands) >= 1 and not expands[0]["output"].startswith("Error"),
           "error_text": len(expands) == 2 and "last key of a JSON object" in expands[1]["output"]}
    return row


def run(slots: list[str]) -> None:
    tmp = Path(tempfile.mkdtemp(prefix="v5c-dry-"))
    where = live.Where(tmp)
    rows = []
    for slot in slots:
        client = Scripted()
        asyncio.run(live.run_slot(slot, where, client, "scripted", (1e6, 1e6), tools_factory, task_data, ARMS))
        row = check(slot, where, client)
        rows.append(row)
        if not all(row[k] for k in ("instructions", "expand", "notice", "adapter", "recovery", "error_text")):
            print(json.dumps(row, indent=1))
            raise SystemExit(f"dry run: {slot} fails a check (above); nothing may be frozen")
    print(f"dry run in {tmp}")
    print(f"{'slot':14} {'istruzioni':>10} {'expand':>6} {'ridotti':>7} {'oggetti':>7} {'avviso':>6} {'adattatore':>10} "
          f"{'recupero':>8} {'errore':>6}")
    for r in rows:
        print(f"{r['slot']:14} {str(r['instructions']):>10} {str(r['expand']):>6} {r['trimmed']:>7} {r['objects']:>7} "
              f"{str(r['notice']):>6} {str(r['adapter']):>10} {str(r['recovery']):>8} {str(r['error_text']):>6}")
    print(f"{len(rows)} slots, every check passed")
