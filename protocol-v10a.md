# Protocol v10a · Does tracetrim save with Gemini where tool results are most of the cost?

**Stage 1 approved by the author on 23 December 2026, before any run, and frozen in `protocol-v10a.lock`. Stage 2 needs an approval of its own.**

## Why

Every run with a Gemini model so far was on the billing tasks (protocols v3d, v5a to v5c, v7a, v9a, v9b). There what the model writes is 73% to 82% of
the cost of a run with whole results, and trimming touches the rest only: it never saved. On the CI triage tasks of protocol v3, tool results are
larger and answers short: with `gpt-5.6-terra` the output was 14% of the cost, and automatic mode cost 0.608 times whole results (v9a, part B). No Gemini model
has run them. If trimming saves there, what decides is the share of tool results in the cost, not the family of the model.

## Design

- **Tasks:** the 10 CI tasks of protocol v3 (`C5-01` to `-10`), their prompts, simulated tools and checks, unchanged.
- **R:** whole results, without tracetrim. Its runs are new: there is no earlier Gemini run to compare with.
- **A:** `AutoTrim` with the options of part B of v9a: 5 runs to learn, brake on, billed tokens given, `promote` on, hidden values on the line.
- **Two sequences,** each on a work directory of its own: one learns on a random half of the tasks and is measured on the other half, the other the reverse
  (seed 261225). So every task is measured by a policy that had not seen it when it started. Within a sequence learning goes on, as in use.

| Stage | Model | R | Learning | A, measured |
|---|---|---:|---:|---:|
| 1 | `gemini-3.8-flash` | 20 (each task twice) | 10 | 20 (each task twice) |
| 2 | `gemini-4-hydrogen` | 10 | 10 | 10 |
| 2 | `gemini-helium` | 10 | 10 | 10 |

R and the two sequences of a model run at the same time. **Stage 2 is run only if in stage 1 the point estimate of the primary is below 0.95**, and with an
approval of its own.

## Analysis, per model

- **Primary:** cost of A over R at list prices, geometric mean over the 10 tasks, repetitions averaged first; 95% bootstrap interval over tasks.
- **Quality:** the share of runs that pass every gate. No saving is claimed if that of A is more than 5 points below that of R.
- **Verdict:** *saves* if the upper end is below 1 and quality holds; *costs more* if the lower end is above 1; otherwise *not established*. A verdict is per
  model: nothing is said of Gemini as a family on one model.
- **Secondary:** first repetition only (the task never seen by the policy); the whole sequences with their learning runs; the runs with a trimmed result only (a
  selection, described and not tested); turns, `expand`, tokens of the results; share of the output in the cost; every stop and trial of the brake.
- Nothing is read before all the runs of a model are complete.

**Expected, stated now.** With the input tokens GPT used in protocol v3 and 3.4 to 8 times its output, A would cost 0.69 to 0.82 times R. That assumes no added
turn and no more `expand` than GPT made, so the result is likely to be higher. The brake may stop by mistake: it has only 5 whole runs to compare with.

## What this cannot say

- The tasks were written by the agent that develops the library, on simulated tools; all ten share one repository.
- Two of the largest results are lists: the notice inside the JSON (`notice="json"`, protocol v5c) needs an object, so that form is not tested here.
- The list prices of `gemini-3.8-flash` change on 1 January 2027. Its runs are planned before, and costs are ratios at one set of prices.

## Rules

Infrastructure failures: one retry, then the run is missing and its pair is left out, and said. No run is left out for its result. Caps: the `v10a` entry of
the local file, with a warning and a stop.
