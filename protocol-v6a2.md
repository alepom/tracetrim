# Protocol v6a2 · A wrapper written as a developer writes it, against learning from the same runs (offline, no spend)

**Written on 12 December 2026, before the developer's wrappers exist and before any number of this protocol was
computed; committed on its own.** When the wrappers W1 and W2 are delivered, this file, the wrappers and the record of
what their author saw are frozen in `protocol-v6a2.lock` (sha256) and committed before the comparison script is
written. The script refuses to run if the lock does not match. Protocol v6a and its results are unchanged. Nothing is
run against a model or a paid API.

## Why

Protocol v6a compared the learned projection with a wrapper written blind (W0), from the tasks and the tools'
documentation only. A developer also looks at some responses of the tools, and v6a showed what that costs: in C2 the
served `url` of a search result is often a redirect link, which no documentation said. This protocol gives the
wrapper what a developer has, and gives learning the same examples.

## Question

From the same three development runs, does a wrapper written by a developer who sees the raw tool outputs (W1), or
also the agent's final answers (W2), remove as much as the projection learned from those runs, without losing more
of what the agent uses, on runs neither has seen?

## Runs

C4 (billing support, simulated Stripe-shaped API) and C2 (SEO content gap, DataForSEO), the 8 Phase A runs of each,
as in v6a (`$TRACETRIM_TRACES`, read only).

- **Development set:** `A1`, `A2`, `A3`, the first three runs by name, in both cases (fixed here).
- **Test set:** `A4`–`A8`. **Every measure is made on the test set only.**

## Arms (all on the test set)

| Arm | What it is |
|---|---|
| raw, minified | references, as in v6a |
| W0 | v6a's blind wrapper, unchanged (`experiments/v6a/wrappers/`, hashes in `protocol-v6a.lock`) |
| **W1, developer** | written from the tasks, the tools' documentation (the sources of W0) and the raw tool outputs of the development runs (every call, its arguments and its output); not the agent's answers |
| **W2, developer who reads the answers** | written by the same session after W1 is delivered and its hash recorded, also reading the agent's final answers of the development runs: what tracetrim does, by hand |
| **learned-3** | the library's default prudent projection learned from the three development runs (as Study 3's and v6a's learned arm, with library 1.7.0) |
| learned-LOO | v6a's learned arm: for each test run, learned from the other seven; a reference, since three runs are few for learning too |
| **W1 ∪ learned-3** | a field survives if either keeps it: what `keep_fields` plus learning would give |
| W2 ∪ learned-3 | the same with W2 (secondary) |

Every arm is applied as in v6a (`experiments/v6a/wrapper.py`, `Projection.apply`, compact, empty containers kept as
they were): the arms differ only in the fields they keep. Output that is not JSON passes as it is in every arm.

## Who writes W1 and W2

- **A fresh Claude Code session**, an AI agent and not a person, opened by the author in a folder outside the
  repositories (`~/progetti/v6a2-sandbox`). The author may replace W1 and W2 with wrappers written by a person, under a
  new version of this protocol, with the same script.
- **The agent that ran v6a and wrote this protocol knows v6a's results, so it does not write W1 or W2.** It built the
  folder with a script committed with this protocol (`experiments/v6a2/sandbox.py`). The folder holds complete,
  mechanical copies, never a selection:
  - the task texts, checked against what the agent of each development run received;
  - W0's documentation (for C4: the tool definitions, `SOURCES.md` and the pinned Stripe OpenAPI description; for
    C2: the links to the DataForSEO pages);
  - the pattern format with a made-up example, and a tool to try a wrapper on the outputs, which applies the patterns
    as the comparison does (`tests/test_v6a2_sandbox.py`);
  - in `dev/`, every call of the three development runs, in order: tool, arguments, raw output;
  - in `dev-answers/`, a separate folder, the agent's final answers of the same runs.

  Nothing of v6a is in the folder: no projection, result, report, paper or `worlds.py`. `MANIFEST.json` lists every
  file with its sha256; its hash goes into the lock.
- **Order** (`ISTRUZIONI.md` in the folder):
  1. W1 is written without opening `dev-answers/`, and delivered with its sha256 in `NOTE.md`;
  2. only then is `dev-answers/` opened, and W2 written, with what changed and why.

  The order rests on the session's honesty. The hashes it reports and the hashes frozen in the lock must match.

## Measures (test set only; tokens with tracetrim's tokenizer, `tiktoken` `o200k_base`)

1. **Tokens removed** against raw and against minified.
2. **Field misses:** structured calls in which the arm removes a field the run used later (Study 1's detection, as in
   v6a).
3. **Value misses:** calls in which a used value of a removed field has none of the forms the run wrote later
   anywhere in what the arm kept of that output (v6a, deviation 3, `experiments/v6a/posthoc_information.py`), and
   whether it is anywhere else in the run.
4. **C4: what each lost value is.** A script classifies it, for every arm (rules fixed here, script written after the
   freeze). The world of the Phase A runs is rebuilt with `stripe_world()` (seed 4), recording which fields
   `worlds.py` sets on each object, its post-generation assignments included. Each lost value belongs to the nearest
   enclosing object with an `id`, and is one of:
   - **identifier:** the key is `id`, or the value is the id of an object of the world;
   - **type tag:** the key is `object`;
   - **scenario fact:** that field of that object is set by `worlds.py`;
   - **generated:** anything else, made up by the generator from the schema (filler words, enumeration values,
     random numbers and dates).

   *Task facts* are identifiers and scenario facts. C2's data are real: its lost values are reported by field.
5. **Per tool:** tokens of each arm.

## Reading, fixed now

The primary miss measure *M* is the number of test calls with a lost **task fact** in C4, and with a lost **value**
in C2. For a wrapper *W* against a learned arm *L*:

- *d_tok*: the points of the minified tokens that *W* removes beyond *L*;
- *d_miss* = *M(W)* − *M(L)*.

| Reading | When |
|---|---|
| **a developer's wrapper is enough** on this case | *d_tok* ≥ −2 and *d_miss* ≤ 0 |
| **learning does better** | (*d_tok* < −2 and *d_miss* ≥ 0), or (*d_miss* ≥ 2 and *d_tok* < 5) |
| **trade-off** | otherwise |

- **Primary:** W1 against learned-3.
- **Then:** W2 against learned-3, and W0 against learned-3. The same against learned-LOO is secondary.
- Field misses and the other classes of value misses are reported and decide nothing: v6a showed that duplicates
  and coincidences dominate them.
- For the unions: whether they remove less than either arm alone, and whether *M* is no more than the better of the
  two.

## Input checks

- **v6a reproduced first.** The script recomputes v6a's arms on all eight runs and checks that raw, minified, W0 and
  learned-LOO (tokens and field misses) equal `results/v6a/wrapper_comparison.json`, before restricting to the test
  set.
- **No leak into learned-3.** It learns from the three development runs only, checked by name.
- **The world rebuilt for C4 is the one the runs saw:** every identifier in the test outputs exists in it.
- **The frozen files are unchanged:** W0, W1, W2, the sandbox manifest and `ISTRUZIONI.md` match the lock.

## Limits

- **The developer is an AI agent, one session, one wrapper per case:** a person who knows the domain could do
  better, or worse.
- **Three development runs are few, for learning too:** learned-LOO, which learns from seven, is there for that. The
  test set is five runs per case.
- **The W1-before-answers order rests on the session's honesty.**
- **Offline:** misses are detected, not judged. No run is made with any wrapper, so the quality of the answers is not
  observed.
- **The folder was built by the agent that knows v6a's results.** It is a complete copy made by a committed script,
  and its manifest is frozen.

## Deviations

Any change after the freeze is written here, dated, with the reason, before the comparison is reported. The rest of
this file is as committed in `2a949ce` and frozen in `62b3739`; its sha256 in `protocol-v6a2.lock` is that of the
frozen text.

1. **12 December 2026, after the freeze, before any number: the check on the rebuilt world, as first written, was
   too narrow.** It looked for every identifier of the test outputs among the objects `worlds.py` makes. The
   generator also nests objects with identifiers of the same shape, for instance the subscriptions listed inside a
   customer, so the script stopped at the check. The check now searches the whole rebuilt world, as the protocol
   says («every identifier in the test outputs exists in it»). The classification is unchanged: a key `id` makes an
   identifier either way.
