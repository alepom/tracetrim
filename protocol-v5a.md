# Protocol v5a · Can a model that calls one tool per turn be made to cost less?

**Preregistered on 30 November 2026, before any run, and approved by the author.** The schedule, the scripts and the
library under test are frozen in `protocol-v5a.lock` before the first paid run. Protocols v3–v3e are
unchanged; v5a has its own files (`experiments/v5a/`, `out/v5a/`) and its own private spend caps (`v5a`).

## Why

In Part D of Study 4 (protocol v3d), `gemini-3.8-flash` with the frozen prudent projection and skill version 2 (P2)
lost no hidden fact, but cost 1.66 times complete outputs (R) per run: 15.3 turns against 7.9. Two analyses at no
cost (`experiments/v5/`) found why:

- **Replayed in automatic mode** (`phase0_replay.py`), the same runs never switch a tool off. The switch-off rule
  looks at the share of trimmed calls that are expanded (at least half, over at least 4), and the agent expanded
  213 of 558 trimmed calls (38%).
- **What differs from `gpt-5.6-terra` is not how often the agent expands, but how** (`expand_profile.py`). GPT
  expanded in 80–94% of the stress-test runs too, but alongside other calls: 5.4 calls per turn, 0.4 turns per run
  made only of `expand`. Gemini made 1.8 calls per turn and 4.6 expand-only turns per run. A run with at least two
  expand-only turns and fewer than three calls per turn: 0% of 260 GPT runs, 93% of 72 Gemini runs.

So the cost comes from recovering one field per turn. **Does an instruction to group calls and requests remove that
cost, and does compaction alone, with nothing hidden, cost less than complete outputs with this model?** The answer
decides what release 1.6 does when it sees that pattern.

## Arms

| Arm | Projection | Instructions added | `expand` | Text previews |
|---|---|---|---|---|
| S | frozen prudent policy P of protocol v3 (`experiments/v3/material/policies/C4/P`) | skill version 2 **with its strategy part** («Organising tool calls») | yes | off |
| T | the same | skill version 2 | yes | 40 characters (the default of tracetrim 1.5) |
| C | none: every field kept, JSON written compactly | none | no | — |

S differs from v3d's P2 only in the strategy text; T only in the previews; C is the fallback 1.6 would use.

**Reference, historical:** arms R and P2 of protocol v3d. They used the same model, endpoint, prices, loop, tasks and
worlds, and were run on 23 November 2026. They are not run again. Comparisons with them are declared here, before
any v5a run. The time between the campaigns, and any change of the model behind the same name, is a limit the report
states.

Model `gemini-3.8-flash` on Vertex AI (global endpoint), through `experiments/gemini.py`, thinking at the model's
default level. The loop, guards, retry rule and trace format are those of v3d (`experiments/v3/live.py`, unmodified):
40 turns, 80 calls, one retry of an infrastructure failure, a fresh engine and conversation per run.

## Tasks and runs

The 12 hard tasks of protocol v3b, version 2 (`C4b-01` to `C4b-12`), with their worlds, keys and 54 hidden facts
unchanged. **1 repetition × 3 arms = 36 runs.** The schedule (`experiments/v5a/material/schedule.json`, seed
261130) shuffles the tasks. Each task runs the three arms in one of the six orders, each order used twice, shuffled
with the same seed. The first task is the pilot and counts if the code does not change after it.

## Measures (`experiments/v5a/analysis.py`, written before any run)

- **Primary, per arm:** cost per run over that of R (v3d), averaging v3d's three repetitions of a task first. 95%
  bootstrap interval over tasks (10,000 draws, seed 261130). «Costs less than complete outputs» if the upper bound is
  below 1; «costs more» if the lower bound is above 1; «no difference shown» otherwise. The script gives 1.665
  [1.506; 1.829] for v3d's own P2, the value of the paper.
- **Co-primary, per arm:** hidden facts reported (scorer of v3b), arm minus P2 (v3d), paired by task, bootstrap of
  v3b. «Not worse than P2» if the lower bound is above −0.10.
- **Secondary, descriptive:** turns, expand-only turns, calls per turn, arm minus R in hidden facts, gates.

## Decision rules (fixed now)

- **S costs less than R and is not worse than P2:** release 1.6 turns the strategy text on when it detects the
  pattern (two expand-only turns and fewer than three calls per turn, in two of the last three trimmed runs).
- **Otherwise, if C costs less than R:** release 1.6 falls back to compaction only for that agent when it detects the
  pattern.
- **If neither:** no adaptation is released on this protocol; the paper reports the result.
- T is descriptive: it tells whether the defaults of 1.5 change the cost with this model. No default changes on T
  alone.
- **Where the rule can apply:** it needs to know the model's turns. The function-calling loop (`AutoTrim`) and
  LangGraph have them; the MCP proxy does not. The report says so, and no claim is made for the proxy.

## Stop rules and spend

- Caps: entry `v5a` of the private, git-ignored `experiments/caps.local.json`, set with the author's budget. The
  estimate is in the private report only. No amount appears in versioned files.
- A run that fails twice for infrastructure is missing. If more than 10% of the slots are missing, the analysis
  reports it, and the primary is computed on the tasks with all three arms.
- No judge: every measure is computed by scripts from frozen keys.

## Deviations

Any change after the freeze is written here, dated, with the reason, before the analysis is run.
