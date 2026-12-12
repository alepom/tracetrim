"""A hand-written wrapper, as protocol v6a defines it: per tool, the fields an engineer who knows the task keeps.

A wrapper is a JSON file in experiments/v6a/wrappers/ (format "tracetrim-study/wrapper@1"). Its patterns are
tracetrim field paths, the paths `tracetrim.usage.leaves` gives (keys joined by '.', '[]' for a list):

  data[].amount        the leaf with exactly this path
  data[].outcome.**    that path and every leaf below it
  **.items[].title     the path may begin at any depth, after any '.'

Every other leaf of a structured output is removed. The output is written by the same code as the learned arm
(`Projection.apply`, compact, empty containers kept as they were): the arms differ only in the fields they keep.
This module is frozen with the wrappers in protocol-v6a.lock, before any comparison was written.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from tracetrim.projection import Projection
from tracetrim.usage import leaves, parse_output

FORMAT = "tracetrim-study/wrapper@1"
WRAPPERS = Path(__file__).resolve().parent / "wrappers"


def compile_pattern(pattern: str) -> re.Pattern:
    core, below = (pattern[:-3], True) if pattern.endswith(".**") else (pattern, False)
    anywhere = core.startswith("**.")
    if anywhere:
        core = core[3:]
    if not core or "**" in core:
        raise ValueError(f"invalid wrapper pattern: {pattern!r}")
    # After any '.', so that a key is never matched by the tail of a longer key ('id' is not 'customer_id').
    head = r"^(?:.*\.)?" if anywhere else "^"
    # Below the path: the next character starts a key ('.') or a list ('[').
    tail = r"(?:$|[.\[])" if below else "$"
    return re.compile(head + re.escape(core) + tail)


class Wrapper:
    def __init__(self, spec: dict):
        if spec.get("format") != FORMAT:
            raise ValueError(f"not a wrapper: format {spec.get('format')!r}")
        self.case = spec["case"]
        self.patterns = {tool: [compile_pattern(p) for p in ps] for tool, ps in spec["tools"].items()}

    @classmethod
    def load(cls, case: str) -> "Wrapper":
        return cls(json.loads((WRAPPERS / f"{case}.json").read_text(encoding="utf-8")))

    def covers(self, tool: str) -> bool:
        return tool in self.patterns

    def kept(self, tool: str, payload) -> set[str]:
        """The leaf paths of this payload that the wrapper keeps."""
        pats = self.patterns.get(tool, [])
        return {path for path, _ in leaves(payload) if any(p.match(path) for p in pats)}

    def apply(self, tool: str, output: str) -> str:
        payload = parse_output(output)
        if payload is None:
            return output                                  # prose, errors, empty: as in every arm
        if not isinstance(payload, (dict, list)) or not self.covers(tool):
            return Projection("wrapper", "hand", {}, {}, "drop").apply(tool, output, keep_empty=True, compact=True)
        keep = self.kept(tool, payload)
        return Projection("wrapper", "hand", {tool: keep}, {}, "drop").apply(tool, output, keep_empty=True, compact=True)

    def union(self, learned: Projection, tool: str, output: str) -> str:
        """A leaf survives if the wrapper keeps it or the learned projection keeps it (fields never seen
        while learning included, as the prudent projection keeps them)."""
        payload = parse_output(output)
        if payload is None or not isinstance(payload, (dict, list)) or tool not in learned.keep:
            return learned.apply(tool, output, keep_empty=True, compact=True)
        keep = learned.keep[tool] | self.kept(tool, payload)
        both = Projection(learned.mode, learned.source, {tool: keep}, {tool: learned.seen.get(tool, set())},
                          learned.unseen)
        return both.apply(tool, output, keep_empty=True, compact=True)


@lru_cache(maxsize=None)
def load(case: str) -> Wrapper:
    return Wrapper.load(case)
