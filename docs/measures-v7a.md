# Two more models, and why trimming cost more (protocol v7a)

`protocol-v7a.md`, `results/v7a/`. Study 7 of the paper, from version 7 ([10.5281/zenodo.25571590](https://doi.org/10.5281/zenodo.25571590)). `gemini-4-hydrogen` and `gemini-helium` on the ten ordinary billing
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
five with whole results while learning, then the rules of [adaptive.md](adaptive.md#the-brake) after each run. Cost over
complete outputs:

| Model and tasks | Always trimming | With the brake | With the brake and the billed tokens | Runs trimmed, last column |
|---|---:|---:|---:|---:|
| `gpt-5.6-terra`, ordinary billing | 0.861 | 0.866 | 0.866 | 91% |
| `gpt-5.6-terra`, CI triage | 0.606 | 0.618 | 0.618 | 92% |
| `gpt-5.6-terra`, hard billing | 1.004 | 1.002 | 1.002 | 53% |
| `gemini-3.8-flash`, hard billing | 1.632 | 1.119 | 1.089 | 13% |
| `gemini-3.8-flash`, ordinary billing | 1.108 | 1.101 | 1.060 | 53% |
| `gemini-4-hydrogen`, ordinary billing | 1.084 | 1.048 | 1.032 | 36% |
| `gemini-helium`, ordinary billing | 1.090 | 1.034 | 1.014 | 15% |

- Where trimming saves, the brake leaves nearly all of the saving; where it costs, it removes a good part of the extra
  cost, more with the billed tokens. What is left is the price of the trials and of the runs before a stop.
- **It is a check of the rule, not evidence.** The thresholds were chosen after seeing these runs, tasks are drawn at
  random, and the projections are the studies', fixed: automatic mode also keeps the fields an agent recovers and writes.
- With `gemini-3.8-flash` on ordinary tasks almost nothing is asked back: the extra cost comes from how the provider
  bills a result that is no longer JSON ([measures-v5.md](measures-v5.md)). Only the billed tokens show it, so the MCP
  proxy, which does not have them, hardly ever stops there: 89% of the runs stay trimmed.

**When tasks differ.** The tasks of a campaign are of one kind. So the same script plays made-up agents that ask nothing
back, where trimming changes the input of a run by a known amount and only the billed tokens can tell. Share of the runs
that call the tool in which it is trimmed (95% is the most: five go to learning); the size of the tasks varies by the
standard deviation of its logarithm:

| Spread of the size of tasks | Saves 20% | Saves 5% | Costs 10% more | Costs 30% more |
|---|---:|---:|---:|---:|
| same size | 95% | 95% | 12% | 12% |
| 0.25 | 94% | 87% | 52% | 18% |
| 0.5 | 91% | 83% | 67% | 44% |
| 0.8 | 89% | 82% | 72% | 58% |
| 0.25, and half of the runs never call the tool | 94% | 91% | 80% | 61% |

A tool that saves a lot is rarely stopped by mistake; one that saves little, a little more often. The price is that a tool
that costs is stopped less often the more the tasks differ: with very different tasks the brake cannot see a small loss.

**With several tools** the billed tokens cannot tell which one costs: they stop all of them together. Made-up agents
again, every tool called in every run, spread 0.25; input over that of whole results:

| Tools | Always trimming | With the brake | Good tools trimmed |
|---|---:|---:|---:|
| 1 tool saving 10%, one costing 30% | 1.200 | 1.058 | 29% |
| 1 tool saving 20%, one costing 10% | 0.900 | 0.910 | 90% |
| 5 tools saving 3% each, one costing 30% | 1.150 | 1.056 | 37% |
| 5 tools saving 3% each | 0.850 | 0.861 | 93% |
| 5 tools saving 3% each; from run 60 every input is 30% larger | 0.850 | 0.873 | 85% |

A bad tool that only the billed tokens can see takes the good ones with it when the sum is a loss, and goes unseen when
the sum is a saving. A tool whose fields are asked back is seen by itself, from the balance.

Each tool is judged on the runs that called it, since another tool's tasks may be of another size. With two tools of
different tasks, one ten times the other, where the small one costs 30% more until run 30 and then both save 20%, the
small one is trimmed again in 98% to 100% of its runs from run 50 on.
