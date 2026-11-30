"""Dry run of protocol v5a (no spend): every slot of the schedule through the real loop, tools and engine, with a
scripted model in place of Gemini, into a temporary directory. It checks what the arms change: the instructions
added, whether `expand` is offered, what the results look like (trimmed, with or without previews, or only compact).

The scripted model, per run: turn 1 looks up the customer of the first e-mail in the prompt and lists their
invoices; turn 2, if `expand` is offered and a result was trimmed, asks for its first hidden field; then answers.
"""
from __future__ import annotations

import asyncio
import json
import re
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS

from experiments.v3 import live

EMAIL = re.compile(r"[\w.]+@example\.test")
CALL_ID = re.compile(r"call_id=(c[0-9a-f]+) hidden: ([^\s,·]+)")


class Scripted:
    """The `responses.create` the v3 loop calls, scripted."""

    def __init__(self):
        self.responses = self
        self.n = 0
        self.seen: list[str] = []

    async def create(self, *, model, instructions, tools, input=None, previous_response_id=None, **_):
        self.n += 1
        names = {t["name"] for t in tools}
        outputs = [i.get("output", "") for i in (input or []) if isinstance(i, dict) and i.get("type") == "function_call_output"]
        self.seen += outputs
        usage = NS(input_tokens=1000 * self.n, output_tokens=50, input_tokens_details=NS(cached_tokens=0))
        if previous_response_id is None:
            prompt = input[0]["content"]
            email = EMAIL.search(prompt).group(0)
            calls = [("stripe_search_customers", {"email": email})]
            return self._calls(calls, usage, names, instructions)
        hidden = next((m for o in outputs for m in [CALL_ID.search(o)] if m), None)
        if self.n == 2 and "expand" in names and hidden:
            return self._calls([("expand", {"call_id": hidden.group(1), "fields": [hidden.group(2)]})], usage, names,
                               instructions)
        return NS(id=f"r{self.n}", model="scripted", usage=usage,
                  output=[NS(type="message", content=[NS(type="output_text", text="Scripted answer.")])])

    def _calls(self, calls, usage, names, instructions):
        items = [NS(type="function_call", name=n, arguments=json.dumps(a), call_id=f"fc{self.n}{i}")
                 for i, (n, a) in enumerate(calls)]
        return NS(id=f"r{self.n}", model="scripted", usage=usage, output=items)


def run(slots: list[str], arms: dict, tools_factory, data) -> None:
    tmp = Path(tempfile.mkdtemp(prefix="v5a-dry-"))
    where = live.Where(tmp)
    rows = []
    for slot in slots:
        client = Scripted()
        meta = asyncio.run(live.run_slot(slot, where, client, "scripted", (1e6, 1e6), tools_factory, data, arms))
        trace = [json.loads(line) for line in where.trace(slot).open()]
        system = trace[0]["text"]
        calls = [r for r in trace if r.get("kind") == "call"]
        first = next((r for r in calls if r["tool"] != "expand"), {})
        sent = first.get("sent") or first.get("output", "")
        rows.append({"slot": slot, "strategy_text": "## Organising tool calls" in system,
                     "skill_text": "expand" in system, "expand_offered": "expand" in json.dumps(meta.get("tools", [])) if meta else None,
                     "expand_calls": sum(1 for r in calls if r["tool"] == "expand"),
                     "trimmed": "[trimmed]" in sent, "preview": "first characters:" in sent,
                     "compact": sent.startswith("{\"") and ", \"" not in sent[:200]})
    print(f"dry run in {tmp}")
    print(f"{'slot':16} {'strategia':>9} {'skill':>5} {'expand':>6} {'ridotto':>7} {'anteprima':>9} {'compatto':>8}")
    for r in rows:
        print(f"{r['slot']:16} {str(r['strategy_text']):>9} {str(r['skill_text']):>5} {r['expand_calls']:>6} "
              f"{str(r['trimmed']):>7} {str(r['preview']):>9} {str(r['compact']):>8}")
