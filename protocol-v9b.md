# Protocol v9b: the light closing, and the brake's retry

23 December 2026, frozen before the runs. It completes protocol v9a, on what its parts C and B left open, under the same cap.

## E. The light closing on PubMed

Part C of v9a: behind the proxy trimmed runs cost 1.176 times whole ones, because the agent closed each with `tracetrim_done`. With `--closing light`
(new, off by default) the tool is offered only while learning, then in one run in 10 and after a run that asked a hidden field back.

- Model, tasks, prompts, server and prices of Part C: `gpt-5.6-terra`, `pubmed-06` to `-11`. Hidden values on, as v9a decided.
- The work directory holds the five learning runs of Part C and nothing else: the policy of Part C, checked, not what it learned later from these tasks.
- T: 12 runs, each task twice, one proxy process, one session per run. R: 6 runs, each task once, alternated with the first 6 of T. The skill text is the
  one this mode publishes, without the part on closing.
- **Primary:** cost of T over the T of Part C (closing always), paired by task, 95% bootstrap interval. Secondary: over R (these and those of Part C), facts right, turns, `expand`.
- Facts: the key of Part C, with one correction: a DOI written as a link is the DOI (there 9 right answers of R were counted wrong).
- **Rule.** `light` becomes the default if the upper end of the primary interval is below 1, the share of right facts of T is at least that of R minus 0.02,
  and every run of T is recorded by the proxy, with its answer when the tool was offered.
- Expected: over R between 0.70 and 0.85; one or two runs of 12 asked for the answer.

## F. The brake's retry

In Part B of v9a the brake stopped three tools after run 15, to try again after run 25, and the sequence ended at 24. Here it goes on, on a copy of its work directory:
runs 25 to 34, ten hard tasks (third repetition, seed 261224), `gemini-3.8-flash`, same options.

- Expected: trimmed again from run 26; then either trimming pays and goes on, or a new stop, with a pause of 20 runs.
- A description, with no rule: it shows whether the retry happens live, and what it decides.

## Cap and exclusions

The cap of v9a, spend so far included. Infrastructure failures: one retry, as in v9a. No run is left out for its result. At most 100 requests to PubMed in the day.
