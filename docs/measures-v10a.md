# Gemini where tool results are most of the cost

Protocol v10a (`protocol-v10a.md`), stage 1, frozen before the runs; 23 December 2026. `gemini-3.8-flash`, the 10 CI triage tasks of protocol v3, `AutoTrim` with
the brake, promotion and the values on the line. 50 runs, none failed. Result: `results/v10a/flash.json`.

**Trimming saves: 0.881 [0.845, 0.922] times the cost of whole results, with every gate passed in all 50 runs.** Each task was measured by a policy that had not seen it when
its sequence started. It is the first saving measured with a Gemini model.

| | Whole results | Trimmed |
|---|---:|---:|
| Cost, over whole results | 1 | **0.881** |
| Input tokens per run | 243,024 | 168,774 |
| Output tokens per run | 3,624 | 3,724 |
| Turns | 13.5 | 13.9 |
| `expand` calls per run | - | 0.4 |
| Runs passing every gate | 20 of 20 | 20 of 20 |

- First repetition only: 0.866 [0.821, 0.917]. With the 10 learning runs, where nothing is trimmed: 0.949. The learning weighs less the longer the use.
- **Why here and not on the billing tasks** (1.06 to 1.32 with the same model and a frozen policy, [measures-v9a.md](measures-v9a.md)): there the output was 73% of the cost of ordinary runs, here 22%.
- **Why less than the 0.61 of `gpt-5.6-terra`** on the same tasks: Gemini calls the tools nearly one at a time, 13.5 turns against 4, and 82% of its input is cached, at a tenth
  of the price. The input falls by 31%, its cost by less.
- **The corrections worked.** In both sequences the first two trimmed runs asked back the same fields (two dates and titles of the workflow runs, the text of the pull requests);
  they were promoted, and no run after asked for anything. The brake never stopped a tool.

Limits: one model, ten tasks on one simulated repository, written by the agent that develops the library. Expected before the runs: 0.69 to 0.82, "likely to be higher"; it was.
