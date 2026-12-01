# What was measured for 1.6: `gemini-3.8-flash`

In Part D of the paper (version 4), an agent on `gemini-3.8-flash` lost nothing behind tracetrim, but cost 1.67 times
complete outputs per run, in more turns. Three preregistered protocols and analyses at no cost looked for why, and
for a way out. Every number below comes from a script in `experiments/` and a file in `results/`; each protocol was
frozen, with its analysis, before its first run. These measures are not yet part of the paper.

## Why the runs take more turns (no model called)

`python -m experiments.v5.process_profile`, `results/v5/process_profile.json`; `python -m experiments.v5.phase0_replay`,
`results/v5/phase0.json`.

On the same hard tasks, `gpt-5.6-terra` also called `expand` (2.8 to 4.4 times per run in its projection arms), but
alongside its other calls: 5.1 to 5.3 calls per turn, 0.3 to 0.5 turns per run made only of `expand`.
`gemini-3.8-flash` made 1.8 calls per turn and 3.6 (P1) and 4.6 (P2) expand-only turns per run: it recovers one call,
often one field, per turn. Replayed in automatic mode, the same runs never switch a tool off: at the end of the replay
the counters held 26 expanded results out of 558 trimmed (4.7%, at most 9.7% for one tool), against the rule's
threshold of half.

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

`python -m experiments.v5.format_count`, `results/v5b/format_count.json`, Gemini's own free token count;
`python -m experiments.v5.count_calibration`, `results/v5c/count_calibration.json`, that count checked against billing.

The trimmed arm of v5b sent 35% less text, yet Gemini billed more input tokens. The study's adapter
(`experiments/gemini.py`), like `langchain-google-genai` (4.5.2, its converter run offline; 4.5.3 read) and
`langchain-google-vertexai` 3.3.0 (read), sends a tool result that parses as a JSON object as a structured function
response, and anything else as an escaped string. A trimmed result followed by its `[trimmed]` line is no longer
valid JSON, so it went the expensive way. Gemini CLI 0.31.0 and Google's ADK 2.15.1 send MCP results as text and are
not affected.

The free count does not weigh the two forms as billing does. Rebuilding what each turn added to the conversation (the
function calls and their results) and comparing it with the billed input, on the 60 ordinary runs of R, T and J, a
counted token of results bills 1.09 tokens sent as an object and 0.97 sent as a string. The estimate takes what is left
over, the model's own turn sent back (its thought signatures and any text, not in the traces), as equal to that turn's
output: in T and J it follows it closely (slope 1.10 and 0.95, R² 0.98 and 0.93), in R less (0.78, R² 0.11).
On the 309 ordinary calls of v5b's trimmed arm, tool-result tokens
against complete results sent as objects:

| How the results reach Gemini | Counted | Billed, estimated |
|---|---:|---:|
| complete, as objects | — | — |
| trimmed with the line, as strings (what v5b sent) | +39.5% | +24% |
| trimmed, the notice inside the object (`notice="json"`, 1.6) | −7.3% | −7% |
| trimmed, with no notice at all | −19.6% | — |
| complete, as strings (integrations that send text) | +51.9% | — |

The direction holds; the size of the format's cost was overstated by the free count. The billed figures are
estimates that rest on the assumption above.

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

`python -m experiments.v5.cost_structure`, `results/v5c/cost_structure.json`;
`python -m experiments.v5.input_decomposition`, `results/v5c/input_decomposition.json`. Ordinary tasks, mean per run;
input parts counted every time they are sent, shares of the cost at each model's prices:

| Part | R (v5b) | T (v5b) | J (v5c) | R, `gpt-5.6-terra` (v3) | P, `gpt-5.6-terra` (v3) |
|---|---:|---:|---:|---:|---:|
| fixed prompt (system, tools, task) | 4.6% | 5.4% | 5.8% | 6.5% | 8.1% |
| tool results | 19.8% | 24.2% | 18.4% | 40.2% | 27.7% |
| the model's own turns and calls, sent back | 2.6% | 2.6% | 3.3% | 1.4% | 1.6% |
| output | 73.1% | 67.8% | 72.6% | 51.8% | 62.7% |

On the same tasks, `gemini-3.8-flash` wrote 10,238 output tokens per run with complete outputs, `gpt-5.6-terra`
3,042; the tool results weighed about the same (19,020 and 20,734 tokens sent per run). So tool results, the only part
trimming touches, are 40% of the cost with GPT and 20% with Gemini: removing all of them, at no cost, would save at
most a fifth with Gemini.

Against complete outputs, J's input grew in two ways: the texts it adds to every turn (215 tokens of skill and 125 of
the `expand` declaration, counted by Gemini; 1,424 against 1,059 billed tokens on the first turn), and more turns,
4.40 against 4.10 per run, with 0.35 `expand` calls per run; every turn sends the whole conversation again. Each trimmed
result weighed less, but the extra turns sent the results more times (20,337 tokens of results per run against
19,020). The output, which trimming does not touch, varies from run to run more than the input saves (J over R:
1.107 [0.98; 1.25]).

## A more generous `expand` (descriptive, replayed)

`python -m experiments.v5.generous_expand`, `results/v5c/generous_expand.json`. On the hard tasks the agent spends
about 5 turns per run only on `expand`. Replayed on the recorded calls, an `expand` that returned at once everything
hidden in the call it names, or in every earlier trimmed call of the same tool, would make some of those calls ask
for nothing new, and the turns made only of such calls would vanish. An upper bound: the agent is assumed to do
everything else the same, and the larger answers are not added to later turns.

| Arm (hard tasks) | Expand-only turns per run | Turns gone, whole call | Turns gone, whole tool | Input gone, whole tool |
|---|---:|---:|---:|---:|
| P2 (v3d) | 4.6 | 1.4 | 2.4 | 15.3% |
| T (v5a) | 4.8 | 0.6 | 2.0 | 16.5% |
| J (v5c) | 5.1 | 0.2 | 1.5 | 11.1% |

Input is about half of the cost on these tasks (`results/v5c/cost_structure.json`), so even the wider rule would cut
less than a tenth of a cost that is 1.5–1.7 times that of complete outputs. Most expand-only turns ask for fields of
calls of other tools, or of later calls. No protocol is proposed on it.

## What this means

- With `gemini-3.8-flash`, tracetrim lost no fact and no gate, but saved no money: neither on the hard tasks, where the
  agent recovers fields one per turn, nor on the ordinary ones, where the structure of the model's cost leaves little
  to save. With `gpt-5.6-terra`, on the same ordinary tasks, the same projection cost 0.85 times complete outputs
  (Study 4, protocol v3, `results/v3/quality.json`): there the model writes less, and the tool results are 40% of the
  cost, against 20% with Gemini.
- If you run Gemini through `langchain-google-genai` or `langchain-google-vertexai`, `notice="json"` keeps trimmed
  results in the cheaper format and made `expand` errors rarer in these runs; it is experimental, and the default
  stays the line.
