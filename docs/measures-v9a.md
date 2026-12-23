# Version 1.9, measured live

Protocol v9a (`protocol-v9a.md`, `protocol-v9a-c.md`), frozen before the runs; 23 December 2026. Study 7 of the paper, from version 7 ([10.5281/zenodo.25571590](https://doi.org/10.5281/zenodo.25571590)). Results in `results/v9a/` and `results/v9b/`. Costs are ratios
to the runs with whole results, at list prices.

## A. The values of hidden fields on the line

52 runs with `hidden_values`, against the same tasks and policy without it (earlier campaigns).

| Model, tasks | Without, over whole | With, over whole | With over without | `expand` calls per run |
|---|---:|---:|---:|---:|
| `gemini-3.8-flash`, hard | 1.605 | 1.318 | 0.821 [0.751, 0.899] | 6.1 → 4.9 |
| `gemini-3.8-flash`, ordinary | 1.111 | 1.055 | 0.950 [0.850, 1.065] | 0.3 → 0.25 |
| `gemini-4-hydrogen`, ordinary | 1.086 | 1.051 | 0.967 [0.909, 1.048] | 7.1 → 2.6 |
| `gemini-helium`, ordinary | 1.095 | 1.124 | 1.027 [0.996, 1.065] | 13.5 → 6.5 |
| **all, 42 pairs (primary)** | | | **0.932 [0.894, 0.973]** | |

Every run on ordinary tasks passes the gates, and every hidden fact of the hard ones is reported. By the rule set before the runs, the option goes on
by default. Most of the gain comes from the hard tasks: on the ordinary ones alone it is 0.981 [0.938, 1.028] (computed afterwards).
Helium asks for half the fields and makes the same turns: one field asked back costs a turn as ten do.

## B. Automatic mode, long sequences

| Sequence | Cost over whole results, after learning | Runs with a trimmed result, after learning | `expand` per run |
|---|---:|---:|---:|
| `gpt-5.6-terra`, billing (mixed with CI) | 0.862 | 11 of 11 | 0.33 |
| `gpt-5.6-terra`, CI (mixed with billing) | 0.608 | 13 of 14 | 0.27 |
| `gemini-3.8-flash`, hard billing | 1.022 | 10 of 19 | 0 |

- With GPT the brake never stopped a tool, as expected. Four fields asked back were promoted, and never asked for again.
- With Gemini the policy learned on the hard tasks themselves hides 41 fields, none asked back; the frozen policy of Part A,
  learned on other and simpler tasks, hides 183. Most of the extra cost measured until now came from trimming with what was learned on other tasks.
- The brake stopped the three trimmed tools after run 15, on the billed input (1.10 times that of whole runs). It was to try again at
  run 26, and the sequence ended at 24 (the retry is in part F). No field was asked back, so the stop may be a false alarm.

## C. Real MCP servers

- **AWS documentation:** after 5 runs there was nothing to hide: the text of the pages is the answer. The futility rule stopped there.
- **PubMed:** the learned policy hides affiliations, first names and a few more: 30.8% of the results. On the 6 tasks kept apart the results weigh 40% less (compact JSON included),
  every fact is right, `expand` was called once, no call failed, and **the run costs more: 1.176 [1.012, 1.340]**.

**Why.** Behind a proxy the agent closes each run with `tracetrim_done`: it writes the whole answer as an argument, reads the reply in one more
turn, and writes the answer again. That takes 40% of the cost of these runs. Without it they would cost 0.71 to 0.79 times whole results:
an estimate from the recorded tokens (`experiments/v9a/closing_call.py`), not a measure: measured the same day, 0.915 (part E). Function calling and `AutoTrim` do not have this call: there the program closes the run.

The arm with whole results wrote DOIs as links in two answers and the check counted 9 of them wrong; they are right. The facts are the same in the two arms.

## D. LangGraph

14 conversations with a real model, half with promotion: a check of the integration, not a measure. Every run was closed by the model, with no
error. In both series the runs after the third were trimmed and the last one, the only asynchronous one, was not: the brake had stopped both tools
(their runs were billed 3.0 and 2.5 times the input of whole ones, for the fields asked back).

## E. The light closing

Protocol v9b (`protocol-v9b.md`), frozen after the results above and before these runs. With `--closing light` the proxy asks for the answer only while
learning, then in one run in 10 and after a run that asked a hidden field back. PubMed, the tasks and the policy of part C; 12 runs trimmed, 6 whole.

| | Cost |
|---|---:|
| **over the closing of part C (primary)** | **0.782 [0.691, 0.915]** |
| over whole results | 0.915 [0.778, 1.122] |
| over whole results, the 10 runs not asked for the answer | 0.832 |
| over whole results, the 2 runs asked for it | 1.447 |

By the rule set before the runs it becomes the default. The saving over whole results is not established: 8% on average, with an interval that includes no saving. The estimate of
part C was too good: the answers of these runs were longer than it assumed (813 output tokens in the last turn against 576). The two runs asked for the answer both followed an `expand` on the task before.
The check counted 5 facts of 278 wrong in the trimmed runs: five DOIs written as Markdown links, all right.

## F. The brake's retry

The flash sequence of part B, continued for ten runs. The brake trimmed the three tools again from run 26, as planned; after three runs, billed 1.32 times the input
of whole ones, it stopped them again, for 20 runs. The three trimmed runs cost 1.058 times whole results, the seven whole ones 0.961. No field was asked back. So the
retry works live; whether it judged well cannot be said: the tasks differ in size and the verdict rests on three runs.

## Limits

One sequence per case in Part B, six pairs on one server in Part C, tasks written by the agent that develops the library. Parts A and B are compared with
earlier runs: five repeated runs of the oldest reference cost 0.984 times the old ones.
