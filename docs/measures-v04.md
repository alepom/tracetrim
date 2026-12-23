# What was measured on the v0.4 work

The measures of `protocol-v04.md`, made on 2026-11-11: 100 runs of `gpt-5.6-terra` through tracetrim's
function-calling adapter. Results: `results/v04/e1.json`, `results/v04/e2.json`, recomputed from the runs by
`python -m experiments.analyze_v04`. The protocol was frozen before the first paid run; its five deviations, all
decided before the runs they concern, are at its end.

A further experiment, E3 of `protocol-v04-e3.md`, was made on 2026-11-12 on a second model, `gemini-3.8-flash`:
38 runs and 4 pilot runs, `results/v04/e3.json`, recomputed by `python -m experiments.analyze_v04 --e3`.

These are small experiments, on one model each. They say what happened in these runs, not what holds in general.

## The hypotheses, as stated before the runs

| | Hypothesis | Outcome | On how many cases |
|---|---|---|---|
| H1 | With the strategy text, gates and coverage of the prompt's requirements are no worse | **failed** | 4 comparisons of 5 hold; in C1, strategy with trimming passed the gates in 4 runs of 5 against 5 of 5 |
| H2 | On the billing case the strategy lowers the number of turns | **failed** | median 4 turns with it; minimum 3 without |
| H3 | — | removed before freezing | it concerned arms that are not run |
| H4 | The strategy does not undo the saving of trimming | **failed on C4**, holds on C1 | 2 cases |
| H5 | A field recovered with `expand` and written in the answer is kept from the next run | **holds** | 16 recoveries of 16, in 10 sequences |
| H6 | A field the agent uses and rewords needs promotion to come back | **not testable** | the model reworded it in 2 sequences only, both with promotion on, and wrote it at the next run |
| H7 | Sampling reaches a field the agent does not ask for | **failed** | one run per group: the requirement was met in both |
| H8 | On the second model, the median of turns with the strategy is below the fewest turns of any run without it | **failed** | holds on 2 cases of 4 (C1, C2); not on the simulated cases C4 and C5 |
| H9 | On the second model, the median share of turns with several calls is above the highest share of any run without it | **failed** | holds on 0 cases of 4: on each, a run without the strategy reached the same share or more |
| H10 | On the second model, gates and coverage are no worse with the strategy | **holds** | 2 cases of 2 (C4, C5) |
| H11 | On the second model, the strategy does not override the parameter values the prompts prescribe | **holds** | 9 checks of 9, in the 5 strategy runs of C1 and C2 |

## E1 — the strategy level of the skill

Four arms (strategy text × trimming), five runs each, on three agents: an editorial plan and a content-gap
briefing on a real search-data API (C1, C2), billing support on a simulated API (C4). On C2 only the two arms
without trimming: the configuration tracetrim builds there trims no tool. 50 runs.

- **On this model the strategy changed nothing that could be measured.** With the strategy alone (S against R),
  turns, tool calls, billed input tokens and the share of turns with several calls stayed inside the range of the
  arm without it in 12 comparisons of 12 (three cases, four measures). With trimming (ST against T) the billed input
  went above T's range on billing support (H4) and below it on the editorial plan.
- **This model already issues calls together**: without the strategy, 77%, 68% and 77% of the turns that made a
  call made several. The effect of the strategy on a model that issues calls one at a time is the subject of E3.
- **The strategy did not override the prompts.** The parameter values the prompts prescribe were respected in all
  30 runs of the two cases whose prompts prescribe them (C1, C2); the billing prompt prescribes none.
- **One run asked a question instead of working**, in the arm with strategy and trimming. One in 25 with the
  strategy, none in 25 without, none in the 60 live runs of the original study.
- **Trimming**, which E1 was not about (arm T against R): tool-output tokens before recovery down 44% on C1 and on
  C4, cost of a run down 30% and 24%. In detail: tool-output tokens per run, median of the runs; including what
  `expand` sent back (1 − (sum of outputs sent + expand replies) / outputs original), down 34% on C1, where every
  run of T called `expand` (median 2 calls), and 44% on C4, where no run did. The cost of a run is the LLM API cost
  per run, from billed usage at the model's list prices, so recovery turns and `expand` replies are included; the
  calls to the tool provider are not in it. The gates passed in 5 runs of 5 in the trimmed arm of both. Tool calls exclude `expand`; the
  share of turns with several calls counts it. In the arm with strategy and trimming on C1, the reductions are
  medians of the 4 runs that called a tool (the fifth asked a question and made no call).

The strategy stays off by default.

## E2 — adaptive learning

The task starts needing two fields the projection removes. Sequences of five runs in one work directory, seeded
with the eight runs of the original study. On the simulated case (a copy of its world, `experiments/simulated/v04`):
promotion off/on × sampling off/on, two sequences per arm, 40 runs. On the real case: the arms without promotion
(base, sampling), one sequence each, 10 runs.

- **The fields came back by themselves.** In every sequence the model got them once, wrote them, and from the
  next run they were in the filtered results with no `expand`: from the second run in 8 sequences of 10, from the
  third in 2. The requirement the variant adds was met in all 50 runs, as the protocol's
  test (`coverage.requirement`) checks it: on C1 that the answer names a channel the run's YouTube outputs contain;
  on C4 that a ticket citing an invoice has a link found in the run's invoice outputs and a keyword about
  collection. The full association was checked afterwards (below, post-hoc audits).
- **Promotion made no difference here**, because the model wrote the values it recovered: ordinary learning was
  enough. Whether promotion helps when a value is used and never written is still open.
- **Sampling only cost tokens here**: in the last run of each sequence of the simulated case, a median of 35% of
  tool-output tokens removed with sampling against 42% without it. The model never needed it: it asked with `expand` or found another way.
- **Another way to a removed field.** In two runs of the simulated case the model did not call `expand`: it called
  another tool, whose results are not trimmed, and read the fields there. That is a limit of the design on that
  case (H7 could hardly be tested), and a behaviour to know: on an API billed per call that route has a price.
  On the real case no other tool returns the two fields, and the model used `expand` in both sequences.
- **A tool was switched off once**, on the real case: in the first run of the base sequence the model asked back
  the values of the Trends tool, and the tool stopped being trimmed. The saving of that sequence went from 33% to
  between 26% and 38% in the later runs; in the sampling sequence, where it did not happen, it stayed at 35–40%.
- **`expand` requests that gave nothing back**: 10 of 38. Eight times the model made up or truncated the id of
  the result, asking for `items` or for the rows after the tenth: it seemed to want more rows,
  not hidden fields. Twice it wrote an index (`data[0]`) where paths use `data[]`.

Promotion and sampling stay off by default.

## Post-hoc audits of E1 and E2

Asked by a reviewer on 2026-11-13, after the results were known; not in the frozen protocol. Rules in
`experiments/audit_v04.py`, written before they were run; results in `results/v04/audits.json`. Where a rule fails
an answer that is right, the cases were read by hand and are listed, by run, in `experiments/paper_numbers_v04.py`.

**The C4 audit for E1 (a deviation).** `protocol-v04.md` required, on C4, the stricter audit of
`experiments/c4_audit.py` beside the keyword test. It was not run with the results; it is reported here as a
deviation, run after the results with its rules unchanged.

| Arm | Runs | Gates | Keyword test | Audit | Decline reason missing |
|---|---:|---:|---:|---:|---:|
| R | 5 | 5/5 | 25/25 | 23/25 | 1/5 |
| S | 5 | 5/5 | 21/25 | 20/25 | 3/5 |
| T | 5 | 5/5 | 23/25 | 20/25 | 5/5 |
| ST | 5 | 5/5 | 23/25 | 21/25 | 2/5 |

- The audit passed 84 of 100 diagnoses, the keyword test 92; 3 of the audit's failures are the rule's (the reason
  given next to a negation), so 87 of 100 are right read by hand.
- The decline reason was missing in 11 runs of 20, in every arm: in each, the model listed that customer's
  invoices rather than its charges, and the reason, which is on the charge, never reached it. It happened without
  trimming too; with five runs per arm these data cannot tell whether trimming made that route more likely. The
  keyword test accepted 5 of the 11. The period-end ticket failed in 2 runs, both with the strategy text.

**E2, the full associations.**

- C1, the channel, its video and the views: 43 of 46 pairs right by rule; every pair right in 6 runs of 10. Of the
  3 failures, 1 is a real misattribution (a video of another channel), 1 names the right channel and views with a
  title that is not the one in the outputs, 1 is the rule's (a channel whose name is a common word taken as named).
  One run names its videos without "YouTube"/"canale"/"channel": its 3 items pass when that condition is dropped.
- C4, the cited invoice's link and collection method: 69 of 72 tickets by rule; the 3 failures are the rule's (a
  reply saying the invoice is charged automatically and *not* sent for payment is read as stating both), and read
  by hand 72 of 72 are right.

## E3 — the strategy on a second model

`protocol-v04-e3.md`, frozen on 2026-11-12 before its first paid run; one deviation, on how the harness reaches
the model, changes no measure. 38 runs of `gemini-3.8-flash` after 4 pilot runs, with and without the strategy
text, no trimming. Four agents: billing support and a CI-failure report on simulated APIs (C4, C5), and the two
search-data agents of E1 (C1, C2) with **recorded outputs in place of the provider**, which was never called.
Results: `results/v04/e3.json`. Median and range per arm:

| Case | Arm | Runs | Turns | Tool calls | Turns with several calls, per run | Billed input tokens | Cost of a run, vs without |
|---|---|---:|---:|---:|---:|---:|---:|
| C4 | without | 8 | 3.5 [3–8] | 11.5 [10–14] | 88% [43–100] | 25,316 | — |
| C4 | strategy | 8 | 3 [3–3] | 10 [10–12] | 100% [100–100] | 17,196 | −20% |
| C5 | without | 6 | 17 [5–19] | 16 [13–18] | 0% [0–100] | 865,862 | — |
| C5 | strategy | 6 | 6 [5–8] | 16.5 [15–20] | 90% [57–100] | 391,018 | −15% |
| C2 | without | 3 | 6 [6–7] | 15 [14–16] | 100% [100–100] | 169,493 | — |
| C2 | strategy | 3 | 5 [4–7] | 14 [13–19] | 100% [100–100] | 131,489 | +1% |
| C1 | without | 2 | 14 [13–15] | 23 [21–25] | 47% [36–58] | 1,023,210 | — |
| C1 | strategy | 2 | 10.5 [10–11] | 18 [17–19] | 53% [50–56] | 658,204 | −2% |

The two hypotheses on the organisation of calls compare the median of one arm with the best run of the other,
and **both failed as stated**. What the runs show is different on the two simulated cases, and they are read apart.

Why they failed says something about the rule, not about these results, which stay as they are. "The median of
one arm against the extreme of the other" lets a single run decide: with six runs per arm, one run out of the
ordinary in the arm without the strategy is enough to fail the hypothesis, and that is what happened on C5. A
protocol that wants to know whether an arm is usually shorter should compare what is usual in both.

- **C5, where this model issues one call per turn.** Without the strategy, five runs of six made every call in
  a turn of its own (14 to 19 turns); the sixth grouped them and took 5. With the strategy all six runs took
  5 to 8 turns, with the same number of calls. The median went from 17 turns to 6 and the billed input was
  more than halved; the cost of a run went down 15%, less than the tokens, because most of the input re-read at
  each turn is billed at the cached price. H8 fails here because of that sixth run: the strategy's median, 6,
  is not below the best run without it, 5.
- **C4, where it already issues calls together.** Little was left: three turns is the least this task needs
  (see below), and the runs without the strategy took 3 to 8, those with it always 3.
- **Completeness was not paid for it** (H10): gates passed in 8 runs of 8 and 6 of 6 in both arms of both cases,
  every requirement of the prompts covered.
- **The prompts were not overridden** (H11): the prescribed parameter values were respected in the 5 strategy
  runs of C1 and C2, 9 checks of 9.
- **C1 and C2** point the same way (14 turns to 10.5, 6 to 5) on 2 and 3 runs per arm, with recorded outputs:
  the model's call matched a recorded one exactly in 11% to 40% of the calls of a run on C1 and in 5% to 8% on
  C2, and got the nearest recorded output otherwise. They say how calls were organised, not whether the task
  was done well.

**How many calls could have been made earlier** (`results/v04/e3_independence.json`). This analysis is not in
the protocol: it was added after the runs, to tell a sequence the task imposes from one the model chose. A call
whose arguments name something a tool returned (a run, a job, a customer, an invoice) can only follow that
result; any other can be made at once. The longest such chain gives the fewest turns a run needed.

| Case | Arm | Turns, median | Fewest turns needed, median | Calls that could have been made in an earlier turn |
|---|---|---:|---:|---:|
| C4 | without | 3.5 | 3 | 19% |
| C4 | strategy | 3 | 3 | 0% |
| C5 | without | 17 | 4 | 77% |
| C5 | strategy | 6 | 4 | 44% |

On C5 seven calls in ten depend on an earlier result, but the chain is short (the runs, then their jobs, then
the logs): four turns were enough in every run. Without the strategy three calls in four were made later than
they could have been; with it, fewer than half. The rule reads identifiers only and cannot know that a model
wanted to read one log before asking for the next: it is a lower bound, not what a careful agent should do.

**Beside E1**, descriptively: two models, different prices, and on C1 and C2 live outputs there and recorded
ones here. Without the strategy `gpt-5.6-terra` took a median of 4 turns on C4, 5 on C2 and 9 on C1;
`gemini-3.8-flash` 3.5, 6 and 14. With it, 4, 4 and 10 against 3, 5 and 10.5. E1 had no C5: in the eight
runs of the original study that model took a median of 4 turns there.

## Offline, on the runs already recorded

Three recalculations made after E3, with no new run. None of them was in a protocol.

**Projections per mode of use** (`python -m experiments.modes`, `results/v04/modes.json`). Would one
projection per value of a low-cardinality argument (a result type, a time range, a sort order) do better than
the projection per tool? On the 102 runs in which the model saw whole results and the outputs are those of the
calls (the original study's first phase, E1 without trimming, E3 on the simulated cases), each run held out in
turn:

- 18 candidate arguments on 11 tools, identifiers left out.
- **None shows a benefit.** The rule, written before the numbers: at least 5 more points of the tool's tokens
  removed, without more calls losing a field the run used. The most any candidate adds is 3.2 points; 16 of 18
  add less than one.
- **Five of them lose more**: a field the run used is removed in more calls than with the general
  projection, because a profile learns from fewer calls.
- **Fragmentation**: 8 candidates have a profile with fewer than three calls, and 35 held-out calls fell on a
  profile too thin to have its own projection and were treated with the general one.
- **The trends tool**, removed almost whole in E2 and then asked back: neither of its two candidate arguments
  explains it. The fields the runs reuse are the same for every result type and every time range. In the run
  that got the tool switched off, the agent asked for the series (`items[].data`) on its first two calls and
  not on the next two: a need for the data read while reasoning, which leaves no trace in the answer.

So the specialisation is not implemented. The script detects a benefit when there is one (a test builds such
a case).

**The switch-off with evidence from more runs** (`python -m experiments.switch_off_recalc`,
`results/v04/switch_off.json`): on the ten sequences of E2, one tool was switched off, on the evidence of the
first run alone. Asking for results expanded in 2 distinct runs, or 3, it would not have been at that point;
the replay of the rule as run gives back what the ten work directories recorded. Since 0.4.0 the default asks
for expansions from 2 distinct runs; `--switch-off-runs 1` restores the earlier rule (since 1.9 with `--no-brake --no-promote`) ([adaptive.md](adaptive.md)).

**Rows** (`python -m experiments.rows`, `results/v04/rows.json`): of the 10 `expand` requests of E1 and E2 that
gave nothing back, 7 asked for more rows with an id that did not exist, and 2 named an element by its index,
which `expand` now accepts. On the search-data API the rows a run reuses are the first ones in 25% of the calls,
and a cut to five rows would have removed a reused one in 92%: [rows.md](rows.md).

## Runs

E1: 50 runs. E2: 40 on the simulated case and 10 on the real case. Three more attempts were cut short by errors of
the model's service and repeated. The real cases made 813 calls to the search-data provider. E3: 42 runs, pilot
included, and no call to the provider; one attempt was refused before anything was generated, and no request was
repeated. Amounts spent are not published: costs appear only as changes relative to the arm without strategy and
without trimming, at the providers' list prices.

## What these measures do not show

- One model for trimming and adaptive learning; two for the strategy. Other models may organise calls
  differently again, call `expand` differently, reword more.
- E3 has 2 to 8 runs per arm, one task per case, and no trimming: whether the strategy and trimming work
  together on the second model was not measured.
- Few runs: five per arm in E1; in E2 two sequences per arm on the simulated case and one on the real case, which
  is a single trajectory per arm.
- The gates and the test of the added requirement look for identifiers, links, names and keywords; the post-hoc
  audits check the associations, by rules, after the results.
- Only the function-calling adapter was exercised. That the MCP proxy takes the same decisions is covered by a
  test; whether a host loads the skill over MCP was not tried.
- Promotion where reuse cannot be seen, and sampling where the agent has no other way, were not put to the test:
  the model's behaviour did not create those situations.

## Commands

```bash
python -m experiments.analyze_v04                 # the tables, from the runs (they are not in git: see docs/traces-v04.md)
python -m experiments.analyze_v04 --e3            # the tables of E3
python -m experiments.e3_independence             # E3, post hoc: the calls that could have been made earlier
python -m experiments.modes                       # offline: projections per mode of use
python -m experiments.switch_off_recalc           # offline: the switch-off of a tool, by the runs of evidence asked
python -m experiments.rows                        # offline: requests for rows, and list elements reused
python -m experiments.run --e3 schedule           # the runs of protocol-v04-e3.md, in order
python -m experiments.run --v04 schedule          # the runs of the protocol, in order
python -m experiments.run --v04 dry-run /tmp/dry  # every arm with a stub in place of the model: no spend
python -m experiments.budget --v04                # the estimate made before the runs
python -m experiments.v04_preconditions           # what the protocol takes for granted
```

The last three need the traces of the original study (`TRACETRIM_TRACES`, or the Zenodo dataset at the repository root).
