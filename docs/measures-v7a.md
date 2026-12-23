# Two more models, and why trimming cost more (protocol v7a)

`protocol-v7a.md`, `results/v7a/`. Not in the paper. `gemini-4-hydrogen` and `gemini-helium` on the ten ordinary billing
tasks of Study 5, two repetitions, complete outputs (R) against the projection of Study 4 with text previews (T). The
question fixed before the runs: does the share of the cost that goes to tool results predict what trimming does?

| | Hydrogen | Helium |
|---|---:|---:|
| Tool results, share of the cost with complete outputs | 18.4% | 14.4% |
| Cost of T over R, predicted from that share | 1.141 | 1.194 |
| **Cost of T over R, measured** (95% interval) | **1.089** [1.042; 1.143] | **1.095** [1.043; 1.145] |
| Runs passing every gate, R and T | 20 and 20 of 20 | 20 and 20 of 20 |
| Turns per run, R and T | 3.05 and 4.0 | 3.1 and 5.1 |
| `expand` calls per run | 7.05 | 13.5 |

- **Trimming cost more with both models**, and lost no gate.
- **The share did not predict the outcome.** The side of 1 was right for both models, the value for one of the two: by
  the rule fixed before the runs the report keeps the ceiling only, and gives no threshold above which trimming pays.
- **The cause is the turns `expand` adds**, not the size of the results: both agents asked fields back in every run.

## What they asked back

`python -m experiments.v19.asked_back`, `results/v19/asked_back.json`. Offline, on the same runs, counted by name asked
for and result.

| | Hydrogen | Helium |
|---|---:|---:|
| Names asked back | 248 | 520 |
| of which empty or zero in that result | 55% | 58% |
| Written with their value on the line by `--hidden-values` | 67% | 71% |
| Tokens that adds per trimmed result | 11.0 | 10.4 |

The `[trimmed]` line named `data[].footer` and `data[].description`; the agents checked them, and they were null. What
they would have asked had they seen the values is not in the traces: the option is off by default until it is measured.

## The brake, simulated on every campaign

`python -m experiments.v19.brake`, `results/v19/brake.json`. 1,000 sequences of 100 runs drawn from the recorded ones:
five with whole results while learning, then the rule of [adaptive.md](adaptive.md#the-brake) after each run. Cost over
complete outputs:

| Model and tasks | Always trimming | With the brake | With the brake and the billed tokens | Runs trimmed, last column |
|---|---:|---:|---:|---:|
| `gpt-5.6-terra`, ordinary billing | 0.861 | 0.866 | 0.866 | 91% |
| `gpt-5.6-terra`, SEO | 0.606 | 0.617 | 0.617 | 92% |
| `gpt-5.6-terra`, hard billing | 1.004 | 1.002 | 1.002 | 52% |
| `gemini-3.8-flash`, hard billing | 1.632 | 1.148 | 1.080 | 12% |
| `gemini-3.8-flash`, ordinary billing | 1.108 | 1.101 | 1.043 | 38% |
| `gemini-4-hydrogen`, ordinary billing | 1.084 | 1.049 | 1.024 | 27% |
| `gemini-helium`, ordinary billing | 1.090 | 1.035 | 1.014 | 15% |

- Where trimming saves, the brake leaves nearly all of the saving; where it costs, it removes most of the extra cost.
  What is left is the price of the trials.
- **It is a check of the rule, not evidence.** The thresholds were chosen after seeing these runs, tasks are drawn at
  random, and the projections are the studies', fixed: automatic mode also keeps the fields an agent recovers and writes.
- With `gemini-3.8-flash` on ordinary tasks almost nothing is asked back: the extra cost comes from how the provider
  bills a result that is no longer JSON ([measures-v5.md](measures-v5.md)). Only the billed tokens show it, so the MCP
  proxy, which does not have them, does not stop there.
