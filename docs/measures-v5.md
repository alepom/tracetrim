# What was measured for 1.6: `gemini-3.8-flash`

In Part D of the paper (version 4), an agent on `gemini-3.8-flash` lost nothing behind tracetrim, but cost 1.67 times
complete outputs per run, in more turns. Three preregistered protocols and three analyses at no cost looked for why, and
for a way out. Every number below comes from a script in `experiments/` and a file in `results/`; each protocol was
frozen, with its analysis, before its first run. These measures are not yet part of the paper.

## Why the runs take more turns (no model called)

`python -m experiments.v5.expand_profile`, `python -m experiments.v5.phase0_replay`, `results/v5/`.

`gpt-5.6-terra` also called `expand` in most stress-test runs, but alongside its other calls: 5.4 calls per turn,
0.4 turns per run made only of `expand`. `gemini-3.8-flash` made 1.8 calls per turn and 4.6 expand-only turns per
run: it recovers one field per turn. Replayed in automatic mode, the same runs never switch a tool off: the agent
expanded 38% of the trimmed calls, below the rule's threshold of half.

## Grouping the calls, or compaction alone (protocol v5a)

`protocol-v5a.md`, `results/v5a/analysis.json`. The 12 hard tasks, 1 repetition per arm; references R and P2 of v3d.
Cost per run over complete outputs, 95% bootstrap interval over tasks:

| Arm | Cost over complete outputs | Hidden facts reported |
|---|---|---|
| P2 of v3d (the paper) | 1.665 [1.506; 1.829] | 100% |
| S: the skill's strategy part on (group independent calls) | 1.750 [1.604; 1.909] | 100% |
| T: text previews at 40 characters (the default of 1.5) | 1.603 [1.509; 1.713] | 100% |
| C: compaction only, nothing hidden, no `expand` | 1.047 [0.959; 1.143] | 100% |

Asking the agent to group its calls did not change how it recovers fields; no adaptation is released on this protocol.

## Ordinary tasks (protocol v5b)

`protocol-v5b.md`, `results/v5b/analysis.json`. The 10 ordinary tasks, where almost nothing removed is needed, 2
repetitions, both arms run together. tracetrim cost **1.114 [1.023; 1.204]** times complete outputs, with the same
gates passed (20 of 20 in both arms) and almost the same turns (4.3 against 4.1).

## The format of a trimmed result (no model called)

`python -m experiments.v5.format_count`, `results/v5b/format_count.json`, Gemini's own free token count.

The trimmed arm of v5b sent 35% less text, yet Gemini counted more input tokens. The study's adapter
(`experiments/gemini.py`), like `langchain-google-genai` 4.5.3 and `langchain-google-vertexai` 3.3.0, sends a tool
result that parses as a JSON object as a structured function response, and anything else as an escaped string. A
trimmed result followed by its `[trimmed]` line is no longer valid JSON, so it went the expensive way. Gemini CLI 0.31.0
and Google's ADK 2.15.1 send MCP results as text and are not affected. On the 309 ordinary calls of v5b's trimmed arm,
tool-result tokens against complete results sent as objects:

| How the results reach Gemini | Tokens | Against complete results as objects |
|---|---:|---:|
| complete, as objects | 177,240 | — |
| trimmed with the line, as strings (what v5b sent) | 247,211 | +39.5% |
| trimmed, the notice inside the object (`notice="json"`, 1.6) | 164,319 | −7.3% |
| trimmed, with no notice at all | 142,575 | −19.6% |
| complete, as strings (integrations that send text) | 269,298 | +51.9% |

## The notice inside the object (protocol v5c)

`protocol-v5c.md`, `results/v5c/analysis.json`. Arm J: arm T with `notice="json"`, on the ordinary tasks (2
repetitions) and the hard ones (1). References not run again: R and T of v5b, T of v5a, R of v3d. Every trimmed object
reached the model with its notice inside (477 of 477).

| Measure | Result |
|---|---|
| Ordinary tasks, cost over complete outputs (primary) | **1.114 [1.014; 1.235]**: costs more |
| Ordinary tasks, cost over the same arm with the line | 1.000 [0.909; 1.113] |
| Ordinary tasks, gates passed | 20 of 20, as complete outputs |
| Hard tasks, hidden facts reported | 100%, as with the line |
| Hard tasks, cost over the same arm with the line | 0.930 [0.886; 0.977]: costs less |
| Hard tasks, `expand` calls with a wrong call_id, per run | 0.08, against 0.92 with the line |

By the rule fixed before the runs, `notice="json"` stays experimental and is not recommended.

## Why: where the cost goes (descriptive)

`python -m experiments.v5.cost_structure`, `results/v5c/cost_structure.json`. Mean tokens per run:

| Ordinary tasks | Input | Output | Output's share of the cost |
|---|---:|---:|---:|
| complete outputs (R, v5b) | 25,847 | 10,238 | 73% |
| trimmed, the line (T, v5b) | 36,081 | 10,548 | 68% |
| trimmed, the notice inside (J, v5c) | 30,536 | 11,336 | 73% |

The notice inside the object does what it should on the input: 0.846 [0.70; 1.006] times the input of the same arm with
the line on the ordinary tasks, 0.873 [0.788; 0.974] on the hard ones. But on the ordinary tasks about 70% of this
model's cost is output, its reasoning, which trimming does not touch, and the output varies from run to run more than
the input saves (J over R: 1.107 [0.98; 1.25]). What is left of the saving on results that Gemini already counts
compactly is about what the added texts cost on every turn: 215 tokens of skill and 125 of the `expand` declaration,
counted by Gemini.

## What this means

- With `gemini-3.8-flash`, tracetrim lost no fact and no gate, but saved no money: neither on the hard tasks, where the
  agent recovers fields one per turn, nor on the ordinary ones, where the structure of the model's cost leaves little
  to save. With `gpt-5.6-terra`, on the same ordinary tasks, the same projection cost 0.85 times complete outputs
  (Study 4, protocol v3, `results/v3/quality.json`): there the tool results are text, and output is a small part
  of the cost.
- If you run Gemini through `langchain-google-genai` or `langchain-google-vertexai`, `notice="json"` keeps trimmed
  results in the cheaper format and made `expand` errors rarer in these runs; it is experimental, and the default
  stays the line.
