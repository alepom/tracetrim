# Protocol v7a · Does the share of tool results predict whether trimming pays?

**DRAFT of 22 December 2026: not approved, not frozen. No run is made before the author approves it.**

## Why

In Study 5, tool results were an estimated 40% of the cost of a run with `gpt-5.6-terra` and 20% with
`gemini-3.8-flash`. On the ordinary tasks trimming cost 0.85 times complete outputs with the first and 1.114 times with
the second. Since 1.7 the library reports that share, and says that it bounds what trimming can save. Two models cannot
show that it also **predicts** whether trimming pays. Two newer models of the second family, `gemini-4-hydrogen`
(12 November 2026) and `gemini-helium` (18 December 2026), can test it: the provider presents Helium as more efficient
in output, and where a model writes less, tool results weigh more.

## Arms, tasks, runs

As in protocol v5b, unchanged: the 10 ordinary billing tasks of protocol v3 (`C4-01` to `C4-10`), 2 repetitions, arms R
(complete outputs) and T (frozen policy P, skill version 2, text previews at 40 characters), the same loop, adapter,
worlds and gates. For each of the two models, at its default thinking level: 20 runs of R and 20 of T, 80 in all.

Before the freeze, at no cost: the library under test gives, on the recorded results of v5b, the same trimmed texts as
the release that ran v5b, call ids aside.

## Two stages, so that the prediction comes first

1. **R only, both models.** `tracetrim.costs` gives the share of the cost that goes to tool results, *s*, at the
   providers' list prices.
2. **The prediction is committed**, before any run of T: the cost of T over R read on the straight line through the two
   models of Study 5, (40.2%, 0.85) and (20.4%, 1.114). The line crosses 1 at about 29%.
3. **T, both models**, whatever the prediction.

## Measures

- **Primary, per model:** cost per run of T over R, repetitions of a task averaged first, 95% bootstrap interval over
  tasks (10,000 draws). «T costs less» if the upper bound is below 1, «T costs more» if the lower bound is above 1, «no
  difference shown» otherwise.
- **The prediction holds** for a model if its predicted ratio is inside the interval. It is **useful** if, besides, the
  side of 1 is the right one wherever the interval excludes 1.
- **Quality:** runs passing every gate, per arm. T is «not worse» if it passes no fewer than R minus 2, out of 20.
- **Descriptive:** output tokens per run, turns, `expand` calls, cached share, and the same shares at one common price
  list, so that a difference of prices is not read as a difference of models.

## What the result is used for

- **The prediction holds for both models:** the report may state, beside the ceiling, the share above which trimming paid
  in the study, with the number of models behind it.
- **It fails for one or both:** the report keeps the ceiling only, and the documentation says that the share did not
  predict the outcome.
- In both cases each model's result is reported as it is, and no default changes.

## Known limits, stated before the runs

Four models, three of one family; one simulated case; the line rests on two points. In Study 5 the T arm of the first
model had no text previews. The two new models have the same prices for input and output, and cached input at a
twentieth of the input price, against a tenth for `gemini-3.8-flash`.

## Stop rules

Private caps, entry `v7a` of `experiments/caps.local.json`; no amount in versioned files. A run that fails twice for
infrastructure is missing; above 10% of the slots, the analysis says so.

## Deviations

None: not frozen.
