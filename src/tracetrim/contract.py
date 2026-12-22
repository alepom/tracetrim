"""The four things tracetrim's core reasons about, in a form no SDK owns.

  ToolCall      what the agent asked for
  ToolResult    what the tool sent back: the data tracetrim RECEIVES
  Observation   what goes on to the model: the data tracetrim EXPOSES
  Evidence      a sign that the model needed a field

The MCP proxy and `AutoTrim` (function calling) translate their own events
into these and hand them to `tracetrim.engine.Engine`; nothing here, or in
the engine, imports an MCP or model-provider SDK. The two sides of a call
are kept apart on purpose: learning reads the result, the model reads the
observation, and a field can be in one and not in the other.
"""
from __future__ import annotations

from dataclasses import dataclass

# How a result reached the model.
FULL = "full"            # nothing removed (it may have been re-serialised, which loses nothing)
FILTERED = "filtered"    # fields removed by the projection
SAMPLED = "sampled"      # the projection would have removed fields; this once, on purpose, it did not
# The filtered result, with the line that lists what was removed, would have
# been no shorter than the whole one: the whole one is passed. Not random, and
# not a cut: counted apart from both FILTERED and SAMPLED.
FULL_CHEAPER = "full_cheaper"

# Kinds of evidence about a field the projection removes. They are kept apart:
# each says something different, and none is proof that a field is needed.
REQUESTED = "requested"        # the model asked for it by name (or for its group) with `expand`
RECOVERED = "recovered"        # an `expand` gave it back, however it was asked for ("*" included)
REUSED = "reused"              # after getting it back, the model wrote its value
SEEN_FULL = "seen_full"        # it reached the model in a sampled, unfiltered result
USED_IN_FULL = "used_in_full"  # ... and the model then wrote its value
KINDS = (REQUESTED, RECOVERED, REUSED, SEEN_FULL, USED_IN_FULL)


@dataclass(frozen=True)
class ToolCall:
    tool: str                  # the tool as tracetrim names it in traces, config and report
    arguments: dict
    turn: int | None = None    # the model turn that emitted the call, when the integration knows it
    # Where the call really went, when the integration knows: an MCP proxy in
    # front of several servers does, a function-calling loop leaves both empty.
    server: str | None = None
    upstream_tool: str | None = None
    session_key: str | None = None  # anonymous, in-memory provenance for the HTTP run warning


@dataclass(frozen=True)
class ToolResult:
    output: str                # the text the tool returned, untouched
    # True when the result must reach the model exactly as sent: an error, or
    # content that is not plain text. It is recorded, never rewritten.
    verbatim: bool = False
    # Data the server sent beside the text and that the text does not carry (MCP's `structuredContent`), or None.
    # Recorded for the check on the answer only (1.8.2): learning and trimming read `output`.
    beside: object = None
    # What keeps the proxy from reading or trimming the data, recorded so that the report advises `--structured` only
    # where it helps (1.9): "image", "interface", "resource", or None.
    aside: str | None = None


@dataclass(frozen=True)
class Sizes:
    """One call, counted three times with the same counter (tokens, o200k_base;
    characters without a tokenizer). The saving `raw - sent` is the sum of two
    parts, exactly: what re-writing the output saves with nothing removed, and
    what removing fields saves on top of it."""
    raw: int                   # the output as the tool sent it
    whole: int                 # the same output as tracetrim writes it with nothing removed
    sent: int                  # what the model receives, the `[trimmed]` line included

    @property
    def reserialisation(self) -> int:
        return self.raw - self.whole

    @property
    def fields(self) -> int:
        return self.whole - self.sent


@dataclass(frozen=True)
class Observation:
    text: str                          # what the model receives
    exposure: str = FULL               # FULL, FILTERED, SAMPLED or FULL_CHEAPER
    call_id: str | None = None         # the handle `expand` takes, when it can give something back
    # The paths the projection removes from this result: actually removed when
    # FILTERED, let through when SAMPLED or FULL_CHEAPER.
    hidden: tuple[str, ...] = ()
    # The three counts of this call, when the engine measures them (since 0.4.1).
    # A measure only: it never changes `text`.
    sizes: Sizes | None = None


@dataclass(frozen=True)
class Evidence:
    kind: str                  # one of KINDS
    tool: str                  # the tool whose result it is about
    call_id: str | None        # the observation it refers to (a sampled result has no handle)
    paths: tuple[str, ...]     # the fields concerned
