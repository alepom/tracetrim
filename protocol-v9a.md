# Protocol v9a · Values on the line, and the brake at work

**DRAFT, not approved and not frozen. No run has been made.**

## Why

In protocol v7a trimming cost 1.09 and 1.10 times complete outputs with `gemini-4-hydrogen` and `gemini-helium`: both
asked hidden fields back in every run, and more than half of what they asked was empty or zero. Version 1.9 adds two
answers. `hidden_values` writes those values on the `[trimmed]` line; it is off by default until it is measured
(STABILITY.md). The brake stops trimming a tool while it does not pay, and tries again later; it was checked only on
recorded runs, the same its thresholds were chosen on.

## Part 1: does `hidden_values` remove the extra turns?

Arm V: arm T of protocol v7a (frozen policy P, skill version 2, text previews at 40 characters) with `hidden_values`. The
same 10 ordinary billing tasks, 2 repetitions, both models: 40 runs. Compared with R and T of v7a, not run again.

- **Primary:** cost per run of V over T, repetitions averaged first, the two models pooled (20 pairs of task and model),
  95% bootstrap interval over pairs.
- **Secondary, per model:** V over T, V over R; `expand` calls and turns per run; runs passing every gate.
- **Use:** `hidden_values` becomes the default only if the upper bound of the primary is below 1 and V passes no fewer
  gates than T minus 2, per model. Otherwise it stays an option, and the result is reported as it is.

## Part 2: does the brake do live what it does in the simulation?

Automatic mode as a user has it (`AutoTrim`, 5 runs to learn, the brake on, the billed tokens given by `usage`), plus
`hidden_values`. One sequence of 30 runs per model, the 10 tasks three times, each time in a shuffled order:

- `gemini-helium`, where trimming cost more: **expected** to be stopped at least once, and tried again;
- `gpt-5.6-terra`, where it cost 0.85 times: **expected** to stay trimmed in at least 80% of the runs after learning.

Reported for each: which tools were trimmed in each run, every stop with its reason and numbers, every trial, the gates, and
the cost of the sequence over R of the same model (v7a, v3). One sequence per model describes; it does not estimate.

## Known limits, stated before the runs

R and T are not run again: a change of the providers since then would weigh on every ratio. In v7a the interval of a model
was about 5 points on each side, so an effect of a few points may stay unproven even with the two models pooled. One
simulated case. If Helium asks nothing back thanks to `hidden_values`, the brake may rightly not fire: the first
expectation then fails for a good reason, and the report says so.

## Stop rules

Private caps, entry `v9a` of `experiments/caps.local.json`; no amount in versioned files. A run that fails twice for
infrastructure is missing; above 10% of the slots, the analysis says so.

## Before the freeze

Runner, analysis and a dry run with a scripted model, written and passed before the first paid run; then the lock.
