# A wrapper written by hand for the task, against the learned projection (protocol v6a)

Study 6 of the paper, from version 6 ([10.5281/zenodo.25139461](https://doi.org/10.5281/zenodo.25139461)).

Measured on 12 December 2026, offline, with no spend: the traces of Studies 1–3 were replayed, and no model or paid
API was called. The protocol is [`protocol-v6a.md`](../protocol-v6a.md). It was frozen with the two wrappers, the
module that applies them and its tests in `protocol-v6a.lock`, and committed (`fc670ca`) before the comparison
script was written. There are two results files:

- `results/v6a/wrapper_comparison.json`: the preregistered comparison;
- `results/v6a/posthoc_information.json`: a second measure of misses, not preregistered (deviation 3).

```bash
export TRACETRIM_TRACES=$HOME/progetti/tracetrim/traces
PYTHONPATH=src .venv/bin/python -m experiments.v6a.wrapper_comparison
PYTHONPATH=src .venv/bin/python -m experiments.v6a.posthoc_information
```

## The question

A reader of the paper asked what a company would ask: *do I need to learn which fields the agent uses, or is a
parser written by someone who knows the task enough?*

An AI agent wrote one wrapper per case, before seeing any result, from three sources only: the task, the tools'
descriptions and the APIs' documentation. Projections, results and tool outputs were not opened. Each wrapper keeps,
per tool, the fields the task needs (`experiments/v6a/wrappers/C4.json`, `C2.json`). It was compared with the
learned prudent projection on the same held-out calls as Study 3:

- every call of the 8 Phase A runs of C4 (billing support, Stripe-shaped API, simulated);
- every call of the 8 Phase A runs of C2 (SEO content gap, DataForSEO, real).

The input checks passed: runs, calls, raw tokens and Study 1's figures equal `results/phase_a.json`, the minified
totals equal `results/reserialize.json`, and the static and learned arms equal Study 3's `results/baselines.json`.

## Results

**Tokens removed against minified** (against raw in brackets):

| Case | Calls (structured) | Minified tokens | static | **wrapper** | **learned** | wrapper ∪ learned |
|---|---:|---:|---:|---:|---:|---:|
| C4† | 84 (84) | 103,366 | −20.1% (−46.7%) | **−68.5%** (−79.0%) | **−39.0%** (−59.3%) | −35.3% (−56.8%) |
| C2 | 136 (90) | 479,838 | −0.2% (−9.2%) | **−19.0%** (−26.3%) | **−4.3%** (−12.9%) | −3.8% (−12.5%) |

**Misses** are structured calls in which the arm removes something the run used later. Raw and minified lose
nothing.

| Case | Measure | static | **wrapper** | **learned** | wrapper ∪ learned |
|---|---|---:|---:|---:|---:|
| C4† | used *field* removed (preregistered) | 45 | **84** (100%) | **9** (11%) | 4 (5%) |
| C4† | the same, without `data[].object`* | 0 | 61 | 9 | 4 |
| C4† | used *value* no longer in the output* | 0 | 78 | 8 | 3 |
| C4† | … nor anywhere else in the run* | 0 | 61 | 7 | 0 |
| C2 | used *field* removed (preregistered) | 0 | **59** (66%) | **8** (9%) | 1 (1%) |
| C2 | used *value* no longer in the output* | 0 | 16 | 7 | 0 |
| C2 | … nor anywhere else in the run* | 0 | 7 | 0 | 0 |

\*Not preregistered (deviations 2 and 3 of the protocol). †Simulated tools. With the library's default usage
detection, the preregistered misses are the same in every cell.

**Preregistered reading: a trade-off in both cases.** In C4 the wrapper removes 29.5 points more of the minified
tokens and has 75 more misses; in C2, 14.8 points more and 51 more misses. Neither arm is better on both measures.
The union removes less than either arm alone, and misses no more than the better of the two.

## What is behind the misses

**Most of the wrapper's misses are artefacts of the measure.** Study 1 counts a field, not a value, and it detects
use by words and numbers that reappear later in the run.

- *Duplicates.* A wrapper keeps one copy of a value and drops the others, and the measure counts every copy it drops:
  - the invoice id repeated in every line item;
  - `amount_captured`, which repeats `amount`;
  - in C2, the words of a snippet highlighted (`highlighted[]`), which the wrapper still keeps in the description.

  Counting values instead of fields, the wrapper's misses fall from 84 to 78 in C4 and from 59 to 16 in C2.
- *Coincidences on simulated data (C4).* Almost every value the wrapper loses in C4 is filler made up by the
  generator of the simulated API (`experiments/simulated/synth.py`): random words (`storage`, `monthly`), values
  drawn from an enumeration (`card_error`, `processing`, `failed`) and random amounts. They coincide with words and
  amounts the agent writes about other things. The fields involved are:
  - `phone`, `transfer`, `payment_method`, `tax_ids`, `statement_descriptor_suffix` and
    `default_tax_rates[].display_name`;
  - `last_finalization_error.type`, `tax.automatic_tax`, `amount_overpaid` and the `pending_reason` of a nested
    refund;
  - the type tag `object`, which Study 3 already flagged.

  The scenario of the tickets (`experiments/simulated/worlds.py`) sets the facts the tickets turn on. Of those, the
  wrapper loses one value, the reason of a refund (`requested_by_customer`). It drops it from the refunds nested in
  `stripe_list_charges` (4 calls) and keeps it in `stripe_list_refunds`.

  The learned arm, for its part, loses facts the scenario sets that the wrapper keeps:
  - the failure message and the reason of the declined charge (`failure_message`, `outcome.reason`, 1 call each);
  - a `status` (2 calls);
  - a refund's `reason` (1 call).

  The learned projection keeps those filler fields because it learned the same coincidences from the other runs:
  the detection that trains it is also the detection that scores it. **In C4 the comparison of misses favours
  learning by construction, and the tokens are the informative measure.**

**One real loss, in C2, and it is the interesting one.** In the SERP the server returned, the `url` of 452 of the
778 organic results is a redirect link. For those results the page's real address can be read only in
`breadcrumb`. The agent took addresses from there, those of the site's own pages among them, and wrote them in its
answer. The documentation does not say this. The wrapper, written from the documentation, keeps `url` and drops `breadcrumb`.
In 7 calls, the value the agent used is nowhere else in the run.

The learned projection keeps `breadcrumb` because the traces show it is used. Its own misses in C2 (`items[].type`,
7 calls) are values that can still be read in other calls of the same run.

**The wrapper was right only for the shape its author expected.** Of its C2 patterns, these never matched a field in
the served outputs:
- `keyword` and `item_types`: the server returned a reduced envelope (`id`, `items`, `status_code`,
  `status_message`, `total_count`), as Study 3 had noted;
- `featured_title` and the PAA expanded elements.

The `**.` patterns, written from the item down, held the shape: every SERP call kept something. The 46 outputs that
are not JSON (page parses and failed searches) pass as they are in every arm.

## What this says, and what it does not

- **On a clear task with a well-documented API, a wrapper written for the task can remove far more than learning,
  without losing more of what the task turns on.** In C4 it removes 68.5% of the minified tokens, against 39.0%. Set the artefacts aside,
  and of the facts the scenario sets it drops one value, which it keeps in another tool. The learned arm drops a few
  that the wrapper keeps. That is the honest answer to the reader for this case.
- **Where the served output differs from the documentation, the wrapper drops what carries the information.** In C2
  that was the page address in the breadcrumb. Learning sees the served shape and the agent's real use. Any engineer
  who looked at one response would have caught this; the protocol forbade it, to keep the wrapper blind. The point
  is that a wrapper fits the shape its author saw, and has to be redone when the shape changes.
- **Combining them is the prudent choice.** The union of the wrapper and the learned projection loses a used value in
  3 calls in C4 and none in C2. It removes slightly less than the learned projection alone, because the wrapper adds
  fields that learning had dropped.
- **Not measured here:** what learning offers beyond this comparison. That is no upkeep when tools or tasks change,
  tasks nobody foresaw, and recovery with `expand`.

## Limits

- **One wrapper per case, written by an AI agent.** A person who knows the domain could write a tighter one or a
  safer one. The author may replace it under a new version of the protocol, with the same script.
- **The wrapper's author knew the exact tickets and themes:** the best case for a hand-written wrapper.
- **The misses are detected, not judged.** On simulated data the detection rewards the arm that learned it.
- **The measure on values is post hoc.** It was designed after the preregistered numbers were seen.
- **Two cases and 8 runs each, offline.** No run was made with the wrapper, so what the agent would do with less data,
  and whether its answers would be worse, is not observed.

# A wrapper written as a developer writes it (protocol v6a2)

Measured on 12 December 2026, offline, with no spend. The protocol is [`protocol-v6a2.md`](../protocol-v6a2.md), and
the results are in `results/v6a2/wrapper_comparison.json`.

```bash
PYTHONPATH=src .venv/bin/python -m experiments.v6a2.wrapper_comparison
```

**Why a second comparison.** The wrapper above (W0) was written blind, from documentation only. A developer also
looks at some responses, and in C2 that is how one learns that `url` is often a redirect link. Protocol v6a2 gives a
developer what a developer has, and gives learning the same examples:

- **Development runs:** `A1`–`A3` of each case. **Test runs:** `A4`–`A8`. Every number below is measured on the test
  runs, which neither the developer nor learned-3 saw.
- **W1** was written by a fresh Claude Code session, in a folder outside the repositories built by
  `experiments/v6a2/sandbox.py`. It saw the tasks, W0's documentation and every call of the development runs (tool,
  arguments, raw output), and nothing of v6a. It delivered W1 with its sha256.
- **W2** was written by the same session afterwards, after it also read the agent's final answers of the development
  runs. It is what tracetrim does, by hand. The hashes the session reported equal those frozen in
  `protocol-v6a2.lock` (commit `62b3739`), before the comparison script was written.
- **learned-3** is the default prudent projection learned from the same three runs. **learned-LOO**, the arm of v6a,
  learns from the other seven runs and is there as a reference.
- **Primary measure of misses.** In C4 it counts the test calls that lose a *task fact*: an identifier, or a field
  that the ticket scenario (`worlds.py`) sets. A script classifies every lost value (`experiments/v6a2/classify.py`);
  the generator's filler and the type tag do not count. In C2 it counts the calls that lose a used value.

**Tokens removed against minified** (against raw in brackets), test runs:

| Case | Test calls | W0 | **W1** | **W2** | **learned-3** | learned-LOO | W1 ∪ learned-3 | W2 ∪ learned-3 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| C4† | 53 | −68.5% (−79.0%) | **−60.9%** (−73.9%) | **−61.8%** (−74.5%) | **−40.4%** (−60.3%) | −39.1% (−59.4%) | −33.7% (−55.8%) | −34.3% (−56.2%) |
| C2 | 89 | −19.4% (−26.9%) | **−16.9%** (−24.6%) | **−15.7%** (−23.5%) | **−3.9%** (−12.8%) | −4.6% (−13.4%) | −3.4% (−12.3%) | −3.4% (−12.3%) |

**Misses**, in test calls:

| Case | Measure | W0 | **W1** | **W2** | **learned-3** | learned-LOO | W1 ∪ learned-3 | W2 ∪ learned-3 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| C4† | **task fact lost (primary)** | 3 | **0** | **0** | **1** | 1 | 0 | 0 |
| C4† | value lost (any class) | 49 | 46 | 42 | 1 | 1 | 0 | 0 |
| C4† | … of which type tag / generated | 27 / 32 | 27 / 30 | 27 / 26 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| C4† | field lost (Study 1) | 53 | 53 | 53 | 2 | 2 | 1 | 1 |
| C2 | **value lost (primary)** | 8 | **1** | **0** | **0** | 0 | 0 | 0 |
| C2 | field lost (Study 1) | 38 | 29 | 28 | 2 | 1 | 2 | 2 |

†Simulated tools. A call may lose values of several classes.

**Reading, fixed in the protocol.** The point difference is in minified tokens removed beyond learned-3.

| Case | W1 against learned-3 | W2 against learned-3 | W0 against learned-3 |
|---|---|---|---|
| C4 | **enough**: +20.5 points, −1 miss | **enough**: +21.3 points, −1 miss | trade-off: +28.1 points, +2 misses |
| C2 | **trade-off**: +13.0 points, +1 miss | **enough**: +11.8 points, 0 misses | trade-off: +15.5 points, +8 misses |

Against learned-LOO the readings are the same.

**What is behind the numbers.**

- **C4.**
  - The developer's wrappers lose no task fact. What they drop that the run reused is the type tag `object` and
    values the simulator's generator made up (filler words, enumeration values, random amounts), which the agent's
    words match by chance.
  - W0 loses the refund's reason in 3 calls.
  - learned-3 loses a `status` set by the scenario in one call.
- **C2.**
  - W1 keeps `breadcrumb`: its author saw in the outputs that `url` is a redirect link.
  - W1 loses one sitelink title in one call, which W2 adds back after reading the answers.
  - W0 loses `breadcrumb` in 6 calls.
- **Learning from the same three runs removes much less:** 40.4% of the minified tokens in C4, against W1's 60.9%,
  and 3.9% in C2, against 16.9%. By design, the prudent projection keeps every field whose use it cannot judge
  (nulls, flags, small numbers) and every field it never saw. A developer drops whatever the task does not need,
  judged or not. Learning from seven runs (learned-LOO) removes about as much as learning from three.
- **The unions lose nothing** on either primary measure, and remove less than either arm alone.

**What this says.** On these two tasks, an AI agent session in a developer's place, after looking at a few responses, wrote a wrapper that removed far
more than learning from the same responses, and lost no more of what the task needs: one call in C2 for W1, none
for W2. The reader's question has a plain answer here: when someone who knows the task can look at the tool's
outputs, a hand-written wrapper is enough, and it is better on tokens.

What learning offers is not measured here: no upkeep when a tool or a task changes, tasks nobody wrote a wrapper
for, recovery with `expand`, and no developer at all.

**Limits.**

- The developer is an AI agent, one session: a person could do better or worse.
- The wrappers were judged on runs of the same tasks they were written for, with three development runs and five
  test runs per case; C4's data are simulated.
- The misses are detected, not judged. No run was made with any wrapper, so the quality of the answers is not
  observed.
- The folder the developer worked in was built by the agent that knew v6a's results, as a complete copy made by a
  committed script, with its manifest frozen. The order «W1 before the answers» rests on the session's honesty.
