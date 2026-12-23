# Gemini where tool results are most of the cost

Protocol v10a (`protocol-v10a.md`, `protocol-v10a-stage2.md`), frozen before the runs; 23 December 2026. Study 7 of the paper, from version 7 ([10.5281/zenodo.25571590](https://doi.org/10.5281/zenodo.25571590)). The 10 CI triage tasks of protocol v3, `AutoTrim` with
the brake, promotion and the values on the line, two Gemini models. 80 runs, none failed. Results in `results/v10a/`.

| Model | Cost over whole results | With the learning runs | Runs passing every gate |
|---|---:|---:|---:|
| `gemini-3.8-flash` (stage 1) | **0.881 [0.845, 0.922]** | 0.949 | 50 of 50 |
| `gemini-4-hydrogen` (stage 2) | **0.746 [0.694, 0.793]** | 0.875 | 30 of 30 |

The same two models never saved on the billing tasks (1.02 to 1.61 and 1.05 to 1.09). Share of the cost of a run with whole results that is tool results, and
cost with trimming:

| Model | Billing: share | Billing: cost | CI triage: share | CI triage: cost |
|---|---:|---:|---:|---:|
| `gpt-5.6-terra` | 40% | 0.857 | 79% | 0.585 |
| `gemini-3.8-flash` | 20% | 1.055 | 70% | 0.881 |
| `gemini-4-hydrogen` | 18% | 1.051 | 73% | 0.746 |
| `gemini-helium` | 14% | 1.124 | - | not run |

Fixed projection on billing and for GPT, automatic mode for the two Gemini models on CI triage. The share is a ceiling and a first filter, not a forecast: on the hard
billing tasks it is 26% with `gemini-3.8-flash`, and trimming cost more there, because hidden fields were needed. And the mode is not the same: automatic mode was not run on the
ordinary billing tasks with Gemini.

Promotion was on in these runs. It was off by default until 1.8 and is on since 1.9 ([why](adaptive.md#promotion)).

## Stage 1: `gemini-3.8-flash`

**Trimming saves: 0.881 [0.845, 0.922] times the cost of whole results, with every gate passed in all 50 runs.** Each task was measured by a policy that had not seen it when
its sequence started. It was the first saving measured with a Gemini model.

| | Whole results | Trimmed |
|---|---:|---:|
| Cost, over whole results | 1 | **0.881** |
| Input tokens per run | 243,024 | 168,774 |
| Output tokens per run | 3,624 | 3,724 |
| Turns | 13.5 | 13.9 |
| `expand` calls per run | - | 0.4 |
| Runs passing every gate | 20 of 20 | 20 of 20 |

- First repetition only: 0.866 [0.821, 0.917]. With the 10 learning runs, where results are only written as compact JSON: 0.949; those runs alone cost 1.079 [1.010, 1.138]. The learning weighs less the longer the use.
- **Why here and not on the billing tasks** (1.06 to 1.32 with the same model and a frozen policy, [measures-v9a.md](measures-v9a.md)): there the output was 73% of the cost of ordinary runs, here 22%.
- **Why less than the 0.61 of `gpt-5.6-terra`** on the same tasks: Gemini calls the tools nearly one at a time, 13.5 turns against 4, and 82% of its input is read from
  the cache, at a tenth of the price. The input falls by 31%, the part billed at full price by 7%. The cache also starts later: in the trimmed runs, after a request shorter than
  6,000 tokens nothing was read from it in 47 of 79 turns, after a longer one in none of the 158. The text sent before does not change, so it is the provider's
  cache that skips short conversations (`python -m experiments.v10a.shares`, `results/v10a/shares.json`; looked at after the results).
- **The corrections worked.** In both sequences the first two trimmed runs asked back the same fields (the date and title of the workflow runs, the text of the pull requests);
  they were promoted, and no run after asked for anything. The brake never stopped a tool.

## Stage 2: `gemini-4-hydrogen`

Chosen after stage 1 and before any run of it here; `gemini-helium` was not run, for its cost. Each task once per arm.

| | Whole results | Trimmed |
|---|---:|---:|
| Cost, over whole results | 1 | **0.746** |
| Input tokens per run | 81,849 | 46,374 |
| Output tokens per run | 1,979 | 2,063 |
| Turns | 4.1 | 4.2 |
| `expand` calls per run | - | 0.8 |
| Runs passing every gate | 10 of 10 | 10 of 10 |

It asks for several tools in one turn, as GPT does: 4 turns instead of 13, less of the input from the cache, and more of the cut reaches the cost. Here too the
first two trimmed runs of each sequence asked fields back (the status and outcome of the job steps, the dates of the workflow runs), they were promoted, and no later run
asked for anything. The brake never stopped a tool.

## Limits

Two models, ten tasks on ten simulated repositories served by the same simulator (the protocol says one, by mistake), written by the agent that develops the library. Expected before the runs: 0.69 to 0.82, "likely to be higher": it was with the first
model, not with the second.
