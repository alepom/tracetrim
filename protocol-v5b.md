# Protocol v5b · Does tracetrim save with `gemini-3.8-flash` where the removed fields are not needed?

**Preregistered on 1 December 2026, before any run, and approved by the author.** The schedule, the scripts and the
library under test are frozen in `protocol-v5b.lock` before the first paid run. v5b has its own
files (`experiments/v5b/`, `out/v5b/`) and its own private spend caps (`v5b`).

## Why

With `gemini-3.8-flash`, every trimmed arm tested so far cost more than complete outputs: 1.66 times in Part D
(v3d), and 1.60–1.75 times in v5a. Compaction alone was not different from complete outputs (1.05 [0.96; 1.14]).
All those runs used the hard tasks of Study 4, built so that the removed fields are **needed**: the agent recovered
them one per turn. The ordinary tasks, where the removed fields are not needed, were never run with this model.
**On those tasks, does tracetrim cost less than complete outputs with this model, without passing fewer gates?**
The answer says whether the loss of v3d and v5a belongs to the model or to tasks that need what was removed.

## Arms (both run in this campaign)

| Arm | What the model receives |
|---|---|
| R | complete tool outputs; no tracetrim, no `expand`, no added instructions |
| T | the frozen prudent policy P of protocol v3 (`experiments/v3/material/policies/C4/P`), the skill of version 2, text previews at 40 characters: what tracetrim 1.5 gives with that configuration |

Model `gemini-3.8-flash` on Vertex AI (global endpoint), through `experiments/gemini.py`, in the environment that ran
v3d and v5a. The loop, guards, retry rule and trace format are those of v3d and v5a (`experiments/v3/live.py`,
unmodified).

## Tasks and runs

The 10 ordinary billing tasks of protocol v3 (`C4-01` to `C4-10`), with their worlds and gates unchanged. **2
repetitions × 2 arms = 40 runs.** The schedule (`experiments/v5b/material/schedule.json`, seed 261201) shuffles the
blocks (task, repetition); each block runs both arms, in an order balanced across blocks and shuffled with the same
seed. The first block is the pilot and counts if the code does not change after it.

## Measures (`experiments/v5b/analysis.py`, written before any run)

- **Primary:** cost per run of T over R, the two repetitions of a task averaged first. 95% bootstrap interval over
  tasks (10,000 draws, seed 261201). «T costs less» if the upper bound is below 1; «T costs more» if the lower bound
  is above 1; «no difference shown» otherwise.
- **Quality:** runs passing every gate (`experiments.checks.check`, case C4), per arm. T is «not worse» if it passes
  no fewer than R minus 2, out of 20.
- **Descriptive:** turns, expand-only turns, calls per turn, `expand` calls. Also the T runs that show the pattern
  of v5a (at least two expand-only turns and fewer than three calls per turn): a run with the pattern on these
  tasks would be a false alarm for a safety rule built on it.

## What the result is used for (fixed now)

- **T costs less and is not worse:** the paper reports that, with this model, tracetrim saves where the removed
  fields are not needed, and that the loss of v3d and v5a comes from tasks that need them.
- **Otherwise:** the paper reports that with this model tracetrim does not save, even where nothing removed is
  needed.
- In both cases no default of the library changes on this protocol. The count of runs showing the pattern feeds the
  design of the safety rule, to be preregistered separately.

## Stop rules and spend

- Caps: entry `v5b` of the private, git-ignored `experiments/caps.local.json`, set with the author's budget. The
  estimate is in the private report only. No amount appears in versioned files.
- A run that fails twice for infrastructure is missing. If more than 10% of the slots are missing, the analysis
  reports it and the primary is computed on the tasks with both arms.
- No judge: every measure is computed by scripts.

## Deviations

Any change after the freeze is written here, dated, with the reason, before the analysis is run.
