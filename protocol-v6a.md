# Protocol v6a · Does a wrapper written by hand for the task do as well as the learned projection? (offline, no spend)

**Preregistered on 12 December 2026, before the comparison script existed and before any number of this protocol
was computed.** This file, the two wrappers, the module that applies them and its tests are frozen in
`protocol-v6a.lock` (sha256) and committed before `experiments/v6a/wrapper_comparison.py` was written. Nothing is run
against a model or a paid API: every number comes from traces already recorded.

## Why

A reader of the paper (version 5) asked the question a company would ask: *do I need to learn which fields the
agent uses, or is a good parser, written by someone who knows the task, enough?* Study 3 compared the learned
projection with a minifier, a static filter of metadata and Headroom, never with a wrapper written for the task.

## Question

On the held-out calls of Study 3 offline, how many tokens does a wrapper written by hand for the task remove, and in
how many calls does it remove a field the agent used, compared with the learned prudent projection?

## Cases and runs

| Case | Task | Tools | Runs |
|---|---|---|---|
| C4 | billing support: five tickets (`experiments/prompts/c4-*.md`) | 7, simulated Stripe-shaped API (`experiments/simulated/server_c4.py`) | the 8 Phase A runs (`C4/A*.jsonl`) |
| C2 | SEO content gap: three themes for the author's site (`experiments/prompts/c2-*.md`) | DataForSEO SERP and content parsing, through MCP (large outputs) | the 5 Phase A runs (`C2/A*.jsonl`) |

These are the traces of Studies 1–3 (`$TRACETRIM_TRACES`), read only. C4 is the clear task the reader had in mind;
C2 is the case with large outputs. C1 (twelve tools), C3 and C5 are not part of this protocol. C4 is simulated and C2
is real: they are reported separately and never pooled, as in the paper. C2's outputs are DataForSEO responses: the
results publish aggregates and field paths only, never a value.

## Arms

| Arm | What it is |
|---|---|
| raw | the tool outputs as returned (reference) |
| minified | the same JSON written compactly, nothing removed (reference) |
| static | Study 3's static filter, then minified (reference, used to check the inputs) |
| **wrapper** | the hand-written wrapper of the case (`experiments/v6a/wrappers/<case>.json`) |
| **learned** | the library's default prudent projection, learned leave-one-out from the other runs of the case, exactly as Study 3's `learned` arm (`experiments/baselines.py`) |
| wrapper ∪ learned | a field survives if either keeps it (optional arm) |

The wrapper and the learned arm are written by the same code (`Projection.apply`, compact, empty containers kept as
they were): they differ only in the fields they keep. Output that is not JSON passes as it is in every arm.

## The wrapper

- **Who wrote it:** an AI agent (Claude Opus 5.5 in Claude Code), not a human expert of the domain. The author may
  replace it with one written by a person; that would be a new arm under a new protocol version, run by the same
  script.
- **Sources, the only ones allowed:** the text of the task (system and user prompts), the tools' names and
  descriptions, and the documentation of the APIs. For C4: `server_c4.py` (tool docstrings, envelopes),
  `experiments/simulated/SOURCES.md` and the Stripe OpenAPI description it names (pinned commit, sha256 checked),
  schemas `customer`, `charge`, `charge_outcome`, `refund`, `invoice`, `line_item`, `subscription`,
  `subscription_item`. For C2: the DataForSEO v3 documentation of Google Organic SERP Live Advanced and On-Page
  Content Parsing Live, and the README and request tool of the current official DataForSEO MCP server.
- **Not opened before the freeze:** learned projections (`report.projection.json`, `experiments/*/material/policies`),
  `results/*`, `docs/baselines.md`, the paper's sections and tables on fields, telemetry reports, the tool outputs and
  arguments in the traces, and the data behind the simulated outputs (`experiments/simulated/worlds.py`,
  `experiments/v3*/material`). Of the traces, the agent saw the file names and, in one C2 trace, the kinds and keys
  of the records (`prompt`, `call`, `message`), to learn whether tool descriptions were recorded (they are not). The
  same session had earlier reviewed tracetrim 1.7 (the cost split), whose scripts read billed tokens per turn from
  the billing traces of protocols v3 and v5; to the session's record, no tool output or projection was printed.
- **What it keeps, and why:** in each wrapper file (`why`). For C4: what the five tickets need (identity, charges and
  their failure, refunds, invoice lines and totals, the subscription's period and cancellation), errors whole. For
  C2: for every SERP item and every element inside a feature, its type, rank, title, URL, domain and snippet, the PAA
  questions and their sources, the AI overview's text and references, related searches; the titles and main text of a
  parsed page's topics. Layout, envelope metadata, images, prices, ratings and the like are removed.
- **Patterns** (`experiments/v6a/wrapper.py`): a tracetrim field path keeps that leaf; `path.**` keeps everything
  below it; `**.path` lets the path begin at any depth. Every other leaf of a structured output is removed; a tool
  not listed passes whole.
- **The shape of C2's outputs.** The study's MCP server was a deployment of an earlier version of DataForSEO's MCP
  server; the current version no longer has these tool names, and its documentation does not say whether the earlier
  one returned the full envelope or a reduced one. Every C2 pattern therefore starts with `**.` and is written from
  the SERP item or the parsed page down.

## Measures (Study 3's definitions, `experiments/baselines.py`)

Every call of every Phase A run of the case is a held-out call. Tokens are counted with tracetrim's tokenizer
(`tiktoken` `o200k_base`).

1. **Tokens removed** by each arm, summed over the calls: against raw, `1 − arm/raw`; against minified,
   `1 − arm/minified` (the saving a lossless rewrite would not give).
2. **Misses:** structured calls whose output, in that arm, no longer contains a field the agent used, detected as
   Study 1 detects it (`analyse(normalize=False, comma_grouping=False)`: the value reappears later in the run).
   Count and share of the structured calls. Sensitivity: the library's default detection.
3. **Fields missed** per arm, as field paths with their counts (no values).
4. **Per tool:** tokens of each arm.
5. **Shape check (diagnostic, does not change the wrapper):** per tool, the structured calls in which the wrapper
   keeps no leaf, and the patterns that matched no leaf in any call.

## Input checks (before any number is written)

Runs, calls, raw tokens and Study 1's leave-one-out equal `results/phase_a.json`; the minified totals equal
`results/reserialize.json`; the tokens and misses of the static and learned arms equal Study 3's
`results/baselines.json` for these two cases (same definitions, library 1.7.0). A difference stops the script; it is
written below as a deviation, with its cause, before the comparison is reported.

## Reading, fixed now

Per case, descriptive (8 and 5 runs: no test). *Tokens* means removed against minified; *misses* means calls,
Study 1's detection.

- **Equivalent** if the tokens of the two arms are within 5 percentage points and their misses within 2 calls: on
  that case, a wrapper written for the task does as well as learning.
- **Wrapper better** if it removes at least 5 points more with misses no more than 2 calls above the learned arm's,
  or loses at least 3 fewer calls with tokens within 5 points. **Learned better**, symmetrically.
- **Trade-off** otherwise (one removes more, the other loses less): reported with both numbers, no winner.
- The union is reported: whether combining removes less than either alone and loses no more than the better of
  the two.

Whatever the result, it is reported as it comes, including that on a clear task a wrapper can be worth as much as
learning. What learning offers beyond this comparison (no upkeep when tools or tasks change, tasks nobody foresaw,
recovery with `expand`) is not measured here and is discussed apart.

## If the shape check fails

If in C2 a wrapper keeps no leaf in more than half of a tool's structured calls (its patterns do not fit the shape
the server returned), the blind wrapper's result stays the primary result, as recorded. A second arm, *wrapper after
one look*, may then be added as a deviation: the agent sees the field paths (no values, no usage) of the first
structured output of each tool in run A1, revises the paths only, freezes the revision, and it is reported apart and
labelled as such.

## Files

- Frozen now: `protocol-v6a.md`, `experiments/v6a/__init__.py`, `experiments/v6a/wrapper.py`,
  `experiments/v6a/wrappers/C4.json`, `experiments/v6a/wrappers/C2.json`, `tests/test_v6a_wrapper.py`, and the files
  they rest on (prompts, the simulated server and its sources, Study 3's script, the library modules that learn and
  apply).
- Written after the freeze: `experiments/v6a/wrapper_comparison.py`, `results/v6a/wrapper_comparison.json`,
  `docs/measures-v6a.md`.

## Limits

- One wrapper per case, written by an AI agent: a person who knows the domain could write a tighter one, or a safer
  one.
- The wrapper's author knew the exact tickets and themes of the runs: the best case for a hand-written wrapper. The
  learned arm knows only the other runs' traces.
- Two cases, few runs. C4's payloads are generated from the OpenAPI schema with every top-level field present, which
  makes raw outputs large for both arms alike.
- A miss is a used value that disappears, not a worse answer: no run is made with the wrapper, so what the agent
  would do with less data is not observed.

## Deviations

Any change after the freeze is written here, dated, with the reason, before the comparison is reported. The rest of
this file is as frozen in commit `fc670ca` (its sha256 in `protocol-v6a.lock` is that of the frozen text).

1. **12 December 2026, after the freeze, before the comparison ran: C2 has 8 runs, not 5.** The table «Cases and
   runs» and the reading said 5 Phase A runs for C2: the figure came from a file listing cut short while the
   protocol was written. There are 8 (`A1`–`A8`), as in every case of Study 3. The method, every `A*.jsonl` of the
   case, is unchanged; the input check against `results/phase_a.json` holds the count.
2. **12 December 2026, after the freeze, before the comparison ran: a known coincidence of the detection.**
   `docs/baselines.md`, read only after the freeze, shows that in C4 every miss of the static filter is Stripe's type
   tag `data[].object`: its value `customer` or `charge` coincides with the name of an argument of the agent's later
   calls, which the word matcher reads as a reuse. The C4 wrapper does not keep that field. The preregistered misses
   stay the primary measure and decide the reading; the script also reports, for every arm and labelled as not
   preregistered, the misses without that field.
3. **12 December 2026, after the comparison ran: a second measure of misses, not preregistered.** Study 1's miss
   counts a *field*, not a value: when an arm removes a duplicate (the invoice id repeated in every line item,
   `amount_captured` repeating `amount`, a snippet's highlighted words repeating its description) it counts a miss
   although the value is still in the output. Learning keeps every field whose value reappears, duplicates included;
   a wrapper keeps one copy. `experiments/v6a/posthoc_information.py` counts, for every arm, the calls in which a
   used value has none of the forms the run wrote later anywhere in what the arm kept of that output, and whether it
   is anywhere else in the run; it also counts the SERP results whose `url` is a redirect link. Designed after the
   results and reported as such, next to the preregistered misses, which keep deciding the reading.
