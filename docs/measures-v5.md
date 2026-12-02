# What was measured for 1.6: `gemini-3.8-flash`

In Part D of the paper (version 4), an agent on `gemini-3.8-flash` lost nothing behind tracetrim, but cost 1.67 (P1)
and 1.66 (P2) times complete outputs per run, in more turns. Three preregistered protocols and analyses at no cost
looked for why, and for a way out. They are Study 5 of the paper, from version 5 ([10.5281/zenodo.24741467](https://doi.org/10.5281/zenodo.24741467)). Every number below comes from a
script in `experiments/` and a file in `results/`; each protocol was frozen, with its analysis, before its first run.
The analyses at no cost are descriptive.

## How the runs spend their turns (no model called)

`python -m experiments.v5.process_profile`, `results/v5/process_profile.json`; `python -m experiments.v5.phase0_replay`,
`results/v5/phase0.json`.

On the same hard tasks, `gpt-5.6-terra` expanded about as much as `gemini-3.8-flash`: 19% to 28% of its trimmed
results in its projection arms, against 22% (P1) and 28% (P2), with 1.2 to 1.7 fields per `expand` call against 1.6
and 1.7. What differs is how: `gpt-5.6-terra` made its `expand` calls alongside its other calls, 5.1 to 5.3 calls per
turn, 0.3 to 0.5 turns per run made only of `expand`; `gemini-3.8-flash` made 1.8 calls per turn and 3.6 (P1) and 4.6
(P2) expand-only turns per run, nearly all with a single call (160 of 167 in P2). It recovers one result per turn, and
every turn sends the whole conversation again.

The automatic mode switches a tool off when the agent expands at least half of its trimmed results. In the recorded
P2 runs no tool reached it (at most 44%). Replayed in that mode, the runs never switch a tool off; the replay's
counter counts a result once, and only when `expand` returns a field that the projection learned in the replay had
hidden: the 213 recorded requests, replayed, made it count 26 of the 558 trimmed results as expanded (4.7%). Protocol v5a cites 38%: the requests over the
trimmed results.

## Grouping the calls, or compaction only (protocol v5a)

`protocol-v5a.md`, `results/v5a/analysis.json`. The 12 hard tasks, 1 repetition per arm; references R and P2 of v3d.
Cost per run over complete outputs, 95% bootstrap interval over tasks:

| Arm | Cost over complete outputs | Hidden facts reported |
|---|---|---|
| P2 of v3d (the paper) | 1.665 [1.506; 1.829] | 100% |
| S: the skill's strategy part on (group independent calls) | 1.750 [1.604; 1.909] | 100% |
| T: text previews at 40 characters (the default of 1.5) | 1.603 [1.509; 1.713] | 100% |
| C: compaction only, nothing hidden, no `expand` | 1.047 [0.959; 1.143] | 100% |

The strategy text grouped the agent's ordinary calls (2.2 calls per turn against 1.8) but not its recoveries (4.1
expand-only turns per run); no adaptation is released on this protocol.

## Ordinary tasks (protocol v5b)

`protocol-v5b.md`, `results/v5b/analysis.json`. The 10 ordinary tasks, where almost nothing removed is needed, 2
repetitions, both arms run together. tracetrim cost **1.114 [1.023; 1.204]** times complete outputs, with the same
gates passed (20 of 20 in both arms) and almost the same turns (4.3 against 4.1).

## How a trimmed result reaches the model (no model called)

`python -m experiments.v5.format_count`, `results/v5b/format_count.json`, Vertex AI's free token count;
`python -m experiments.v5.count_calibration`, `results/v5c/count_calibration.json`, that count checked against billing;
`experiments/v5/langchain_format.py`, `results/v5c/langchain_format.json`.

The trimmed results of v5b held 36% less text than the complete ones, yet the trimmed arm's input was 1.396 [1.188;
1.667] times that of complete outputs. The study's adapter (`experiments/gemini.py`) sends a tool result that parses
as a JSON object as a structured function response, and anything else as a string; a trimmed result followed by its
`[trimmed]` line is no longer valid JSON, so it went as a string while complete results went as objects.
`langchain-google-genai` does the same (its converter run offline, version 4.5.2), and so does
`langchain-google-vertexai` 3.3.0 by its code. Gemini CLI 0.31.0 and Google's ADK 2.15.1, by their code, send every
MCP result as text: with them complete and trimmed results both go as strings, a comparison that was not run. The rest
of the extra input came from the texts tracetrim adds to every turn, its `expand` replies and a few more turns.

The free count does not weigh the two forms as billing does. Rebuilding what each turn added to the conversation and
comparing it with the billed input, on the 60 ordinary runs of R, T and J: taking the model's own turn (calls, thought
signatures, any text, which the traces do not keep) as billed as many tokens as its output, a counted token of
results bills 1.13 tokens sent as an object and 1.00 sent as a string; a joint fit without that assumption gives 1.22
and 1.24 for objects and 1.00 for strings. The count weighs strings as billed; objects bill 13% to 24% more than it counts.
On the 309 ordinary calls of v5b's trimmed arm, tool-result tokens against complete results sent as objects:

| How the results reach Gemini | Counted | Billed, estimated |
|---|---:|---:|
| complete, as objects | — | — |
| trimmed with the line, as strings (what v5b sent) | +39.5% | +14% to +24% |
| trimmed, the notice inside the object (`notice="json"`, 1.6) | −7.3% | −6% to −7% |
| trimmed, with no notice at all | −19.6% | — |
| complete, as strings (integrations that send text) | +51.9% | — |

The direction holds; the size of the format's cost was overstated by the free count. The figure for the notice
inside the object depends on the assumption (0% to −9% as the model's turn goes from 0 to 1.2 times its output); the
line's does not (+23% to +24%). Of the 19.6 points a trimmed result saves without any notice, the notice inside the
object costs 12.3.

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

## Where the cost goes (descriptive)

`python -m experiments.v5.input_decomposition`, `results/v5c/input_decomposition.json`. Ordinary tasks, mean per run;
input parts counted every time they are sent, the model's own turns taken as equal to their output and the tool
results as the rest; each run's cached share spread evenly over its input; shares of the cost at each model's list
prices, in each model's own tokens:

| Part | R (v5b) | T (v5b) | J (v5c) | R, `gpt-5.6-terra` (v3) | P, `gpt-5.6-terra` (v3) |
|---|---:|---:|---:|---:|---:|
| fixed prompt (system, tools, task) | 4.6% | 5.4% | 5.8% | 6.5% | 8.1% |
| tool results | 20.4% | 24.8% | 19.1% | 40.2% | 27.7% |
| the model's own turns (calls included), sent back | 1.9% | 2.0% | 2.6% | 1.4% | 1.6% |
| output | 73.1% | 67.8% | 72.6% | 51.8% | 62.7% |

With complete outputs the tool results took about the same tokens with the two models (19,649 and 20,734 sent per
run), but `gemini-3.8-flash` wrote 3.4 times as many output tokens (10,238 against 3,042), its reasoning included. So
the tool results, the only part trimming touches, are an estimated 40% of the cost with GPT and 20% with Gemini. If
trimming left output, turns and fixed prompt unchanged, that share would bound what it can save, at these price
ratios and the model's default thinking level; for `gpt-5.6-terra` the assumption about the model's own turns is not
checked.

What the lighter form saves per result is much smaller: with the notice inside, trimmed results weighed an estimated
7% less than complete ones, about 1.4% of the cost of a run, while the output of a run differed between the two repetitions of a task by 12% (about 9% of its cost). J's
input was 1.181 [0.993; 1.415] times that of complete outputs, no difference shown; per run it added 1,922 tokens of
fixed prompt (the texts it adds to every turn: 1,424 billed tokens on the first turn against 1,059), 1,354 of its own
turns sent back and 1,413 of tool results, sent more times over 4.4 turns per run against 4.1.

## A more generous `expand` (descriptive, replayed)

`python -m experiments.v5.generous_expand`, `results/v5c/generous_expand.json`. On the hard tasks the agent spends
about 5 turns per run only on `expand`. Replayed on the recorded calls, an `expand` that returned at once everything
hidden in the call it names, or in every earlier trimmed call of the same tool, would make some of those calls ask
for nothing new, and the turns made only of such calls would vanish:

| Arm (hard tasks) | Expand-only turns per run | Turns gone, whole call | Turns gone, whole tool | Cost gone, whole tool |
|---|---:|---:|---:|---:|
| P2 (v3d) | 4.6 | 1.4 | 2.4 | 12.6% |
| T (v5a) | 4.8 | 0.6 | 2.0 | 12.4% |
| J (v5c) | 5.1 | 0.2 | 1.5 | 9.5% |

The cost gone counts those turns' requests, input and output, and what they added that later requests sent again.
The projection would still cost 1.35 to 1.46 times complete outputs. A rough estimate, not a bound: the agent is
assumed to do everything else the same, and the larger answers are not added to later turns. No protocol is proposed
on it.

## What this means

- With `gemini-3.8-flash`, through the study's adapter, tracetrim lost no hidden fact and no gate, but none of the
  three changes tested made it save: on the hard tasks the agent recovers fields one result per turn; on the ordinary
  ones the tool results are a fifth of the cost and the output most of the rest. With `gpt-5.6-terra`, on the same
  ordinary tasks, the projection of Study 4 cost 0.85 times complete outputs (Study 4, protocol v3,
  `results/v3/quality.json`): there the tool results are 40% of the cost.
- If you run Gemini through `langchain-google-genai` or `langchain-google-vertexai`, `notice="json"` keeps trimmed
  results in the form billed less and made `expand` errors rarer in these runs; it is experimental, and the default
  stays the line.
