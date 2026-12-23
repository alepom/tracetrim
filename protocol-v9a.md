# Protocol v9a · One campaign for version 1.9: values on the line, automatic mode, real MCP servers

**DRAFT, second version, not approved and not frozen. No run has been made.**

## Why

One campaign answers what is open for the release and for the paper. Each part feeds the next, so no run is spent on a
configuration already known to be worse.

| Question | Part | What it decides |
|---|---|---|
| Does writing trivial hidden values on the line (`hidden_values`) lower the cost where agents ask fields back? | A | on or off by default in 1.9 |
| Does the brake stop what does not pay, try again, and leave alone what pays? | B | whether 1.9 may say so of live runs |
| Does a promoted field stop being asked back (`promote`)? | B | described only: it stays an option |
| Does automatic mode work with an agent on servers that took no part in development? | C | the first limit stated in the paper |
| Do the proxy with a remote server, `--structured`, background relearning and LangGraph work live? | C, D | release checks |

## Part A · Values on the line

Arm V: arm T of protocols v5a, v5b and v7a (frozen policy P, skill version 2, text previews at 40 characters) with
`hidden_values`. T and R are those campaigns' runs, not run again.

| Model | Tasks | Runs of V | Pairs with T |
|---|---|---:|---:|
| `gemini-helium` | 10 ordinary, 2 repetitions | 20 | 10 |
| `gemini-4-hydrogen` | 10 ordinary, 2 repetitions | 20 | 10 |
| `gemini-3.8-flash` | 10 ordinary, 2 repetitions | 20 | 10 |
| `gemini-3.8-flash` | the 12 hard tasks of v5a, 1 repetition | 12 | 12 |

Plus 10 new runs of T, `gemini-3.8-flash`, one per ordinary task: those of v5b are the oldest reference, and these say
whether the model behind the name has changed. If their cost differs from v5b's by more than 10%, the report says it
beside the result.

- **Primary:** cost of V over T, geometric mean over the 42 pairs of model and task, repetitions averaged first; 95%
  bootstrap interval over pairs, within each of the four rows.
- **Secondary, per row:** V over T and over R; `expand` calls and turns per run; runs passing every gate.
- **Use:** on by default if the upper bound of the primary is below 1 and, over all rows, V passes at least as many runs
  as T minus 2 (T counted on the same tasks and repetitions). Otherwise it stays an option.

## Part B · Automatic mode, long sequences

`AutoTrim` as a user has it: 5 runs to learn, brake on, billed tokens given by `usage`, `promote` on, background
relearning on, `hidden_values` as Part A decides. One sequence each:

| Sequence | Runs | Expected, stated now |
|---|---:|---|
| `gpt-5.6-terra`, billing and CI tasks mixed in one directory, 20 + 20 | 40 | tools of both agents trimmed in at least 80% of the runs after learning |
| `gemini-3.8-flash`, the 18 hard tasks, twice | 36 | stopped at least once and tried again; cost over R below 1.3 (always trimming: 1.63) |
| `gemini-helium`, 10 ordinary tasks, twice | 20 | if trimming costs more, stopped at least once; if Part A has removed the cost, none |

Reported: tools trimmed in each run, every stop and trial with its reason and numbers, requests for a field before and
after its promotion, gates, cost over the R runs of the same tasks. One sequence describes; it does not estimate.

## Part C · Real MCP servers, kept apart from development

Three open servers that need no account, through the real proxy in automatic mode, `gpt-5.6-terra`: PubMed (JSON in the
text), AWS documentation (JSON in the text), Cloudflare documentation (fields only in `structuredContent`, with
`--structured`). No rule, threshold or safeguard was chosen on an agent using them; their answers were read once, for form
and weight (`docs/measures-mcp-servers.md`).

1. **Tasks.** 13 per server, with the facts that a right answer must contain, taken from the server's own answers and
   fixed before any run: 5 to learn, 8 kept apart.
2. **Learning:** 5 runs, results whole.
3. **Futility rule:** if the policy learned removes less than 10% of the tokens of those 5 runs' results, stage 4 is not
   run for that server, and that is its result: nothing worth trimming.
4. **Comparison:** the 8 tasks with whole results (R) and through the proxy that learned (T), one after the other, the
   order alternating.

- **Primary:** cost of T over R, geometric mean over the tasks of the servers that reach stage 4, 95% bootstrap interval
  over tasks within server. Reported whatever it is; it decides no default.
- **Secondary:** per server, tokens of the results, `expand` calls, required facts present in T and in R, handling errors.

## Part D · LangGraph

`experiments/langgraph_gemini.py` with the 1.9 configuration: 7 conversations, with and without promotion. A check, not a
measure.

## Order

A, B, C, D, except that every `gemini-3.8-flash` run comes before 1 January 2027 when the order allows, since its list
prices change then; costs are computed at one set of prices for every arm. Within A, the four rows are interleaved. No
result of A is read before A is complete.

## Known limits, stated before the runs

- T and R of parts A and B are earlier runs. The new T runs check one model of three.
- Two repetitions of one arm differ by about 10% (standard deviation, log scale, one run), so on 42 pairs an effect of
  less than about 3 points will stay unproven.
- Part A runs on simulated billing tasks only.
- Part C: three servers, one model, 8 tasks each, written by the agent that develops the library. Live servers may change
  between the two runs of a pair.
- Facts present are not the quality of an answer; no human rates the answers.

## Stop rules

Private caps, entry `v9a` of `experiments/caps.local.json`; no amount in versioned files. If the cap comes first, what is
missing is, in this order: D, the Helium sequence, the last server of Part C. A run that fails twice for infrastructure is
missing; above 10% of the slots of a part, the analysis says so.

## Before the freeze

Terms of use of the three servers read; runner, tasks, analysis and a dry run with a scripted model written and passed;
then the lock.
