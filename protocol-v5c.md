# Protocol v5c · With the notice inside the JSON object, does tracetrim stop costing more with `gemini-3.8-flash`?

**Preregistered on 1 December 2026, before any run. Approved by the author on 1 December 2026, with
the caps of the private report.** The schedule, the scripts and the library under test are frozen in `protocol-v5c.lock` before the first
paid run. Protocols v3–v5b are unchanged; v5c has its own files (`experiments/v5c/`, `out/v5c/`) and its own private
spend caps (`v5c`).

## Why

With `gemini-3.8-flash`, every trimmed arm tested so far cost more than complete outputs: 1.66 times on the hard tasks
(v3d), 1.60–1.75 times (v5a), and 1.11 times [1.02; 1.20] on the ordinary tasks (v5b), where almost nothing removed was
needed. On v5b the trimmed arm sent 35% less text with the same number of turns, yet Gemini counted more input tokens.

The cause is how the result reaches the model. The study's adapter (`experiments/gemini.py`), like
`langchain-google-genai` 4.5.3 and `langchain-google-vertexai` 3.3.0, sends a tool result that parses as a JSON object
as a structured function response, and anything else as an escaped string. A trimmed result followed by its line
`[trimmed] call_id=… hidden: …` is no longer valid JSON, so it went as a string, the expensive way. Gemini CLI 0.31.0
and Google's ADK 2.15.1 send MCP results as text whatever they hold and are not affected.

Counted by Gemini at no cost (`experiments/v5/format_count.py`, `results/v5b/format_count.json`) on the 309 ordinary
calls of the 20 runs of arm T of v5b, the tool results weigh, against the complete results sent as objects: **+39.5%**
as T sent them; **−7.3%** with the notice inside the object, as its last key; −19.6% with no notice at all.

Release 1.6 adds that form as an option, `notice="json"` (`AutoTrim`, `TraceTrim`, `Engine`, `"notice"` in a
config): when a trimmed result is a JSON object, the notice becomes its last key,
`"[trimmed]": {"call_id": …, "hidden": [...], "text_preview": …}`, and the result stays valid JSON; any other result
keeps the line. The texts the model reads about the notice (the skill's expand part, the description of `expand`, the
error for an unknown call_id) describe that form when it is on. The count says what the results weigh, not what the
agent does with them. **With the notice inside the object, does tracetrim stop costing more than complete outputs
with this model, and does the agent still find the call_id and recover what it needs?**

## Arm (run in this campaign)

| Arm | What the model receives |
|---|---|
| J | arm T of v5a and v5b (the frozen prudent policy P of protocol v3, `experiments/v3/material/policies/C4/P`; the skill of version 2 without `tracetrim_done`; text previews at 40 characters) with `notice="json"` and the texts of that form |

J differs from T only in the notice: where it is, and the sentences that describe it.

Model `gemini-3.8-flash` on Vertex AI (global endpoint), through `experiments/gemini.py` (unmodified), in the
environment that ran v3d, v5a and v5b. The loop, guards, retry rule and trace format are those of v3d, v5a and v5b
(`experiments/v3/live.py`, unmodified): 40 turns, 80 calls, one retry of an infrastructure failure, a fresh engine and
conversation per run. The arm is installed as in v5a: the loop's instructions, engine and toolset are replaced through
its module attributes (`experiments/v5c/run.py`, `install`).

## References (not run again)

| Part | Reference | Protocol, date | What it gives |
|---|---|---|---|
| A | R, T | v5b, 1 December 2026 | complete outputs; the same arm with the line |
| B | T | v5a, 30 November 2026 | the same arm with the line |
| B | R, P2 | v3d, 23 November 2026 | complete outputs; the projection without previews |

Same model and endpoint, prices, loop, adapter, tasks, worlds and keys. Running them again would only measure them a
second time: v5b ran on the same day as this protocol. The time between the campaigns, and any change of the model
behind the same name, is a limit the report states; it weighs most on the comparison with v3d, eight days earlier.

## Tasks and runs

- **Part A:** the 10 ordinary billing tasks of protocol v3 (`C4-01` to `C4-10`), worlds and gates unchanged,
  **2 repetitions = 20 runs**, as v5b.
- **Part B:** the 12 hard billing tasks of protocol v3b, version 2 (`C4b-01` to `C4b-12`), with their worlds, keys and
  54 hidden facts unchanged, **1 repetition = 12 runs**, as v5a.

**32 runs.** The schedule (`experiments/v5c/material/schedule.json`, seed 261202) puts the slots of both parts in one
shuffled sequence, so that neither part runs at a time of its own.

**Pilot.** The first slot (`C4b-02/1/J`) is the pilot. After it, the mechanism gate below is checked on its trace
(`python -m experiments.v5c.analysis --mechanism`); the campaign goes on only if it passes. The pilot counts if no frozen file
changes after it.

**Dry run** (`python -m experiments.v5c.run dry`, done before the freeze): every slot through the real loop, tools,
engine and payload of the adapter, with a scripted model. For each slot it checks that the instructions describe the
notice inside the object and nowhere only the line; that `expand` is offered with that description; that every trimmed
result whose body is an object is valid JSON with the notice as its last key; that the adapter sends it as an object,
notice included; that an `expand` with the call_id read from the notice returns values; and that an unknown call_id
gets the error of this form. All 32 slots pass.

## Measures (`experiments/v5c/analysis.py`, written before any run)

Per run, the measures of the protocols the references come from, computed by their own scripts
(`experiments/v5b/analysis.py` for Part A, `experiments/v5a/analysis.py` for Part B). Costs at the prices of
`experiments/prices-e3.json`, as ratios only.

**Mechanism gate.** Every trimmed result of J whose body is a JSON object reached the model as valid JSON with the
notice as its last key. If not, the campaign stops: what was tested is not the arm.

**Part A, ordinary tasks**
- **A1, primary:** cost per run of J over R (v5b), the two repetitions of a task averaged first. 95% bootstrap interval
  over tasks (10,000 draws, seed 261202). «J costs less» if the upper bound is below 1; «J costs more» if the lower
  bound is above 1; «no difference shown» otherwise. The script gives 1.114 [1.024; 1.204] for T over R of v5b with
  this seed (v5b's own analysis, seed 261201: 1.114 [1.023; 1.204]).
- **A2:** the same, J over T (v5b): what moving the notice changes, everything else equal.
- **A3, quality:** runs passing every gate (`experiments.checks.check`, case C4). J is «not worse» if it passes no
  fewer than R (v5b) minus 2, out of 20.

**Part B, hard tasks**
- **B1, co-primary:** hidden facts reported (scorer of v3b), J minus T (v5a), paired by task, bootstrap of v3b. «Not
  worse» if the lower bound is above −0.10. T (v5a) reported every hidden fact (1.0), so this asks whether J keeps
  the agent finding and expanding what it needs.
- **B2:** cost per run of J over T (v5a), and over R (v3d) with its three repetitions averaged first, as A1. The script
  gives 1.603 [1.508; 1.713] for T (v5a) over R (v3d), and 1.665 [1.504; 1.833] for P2 (v3d) over R (v3d).

**Descriptive, both parts:** input tokens per run over the references, turns, expand-only turns, calls per turn,
`expand` calls, `expand` errors per run (T of v5a: 0.92), and in Part A the J runs showing the pattern of v5a.

## What the result is used for (fixed now)

1. **Mechanism gate failed:** no conclusion; the fault is fixed and recorded as a deviation before any other run.
2. **A1 is not «J costs more», A3 not worse and B1 not worse:** the documentation of 1.6 recommends `notice="json"`
   for Gemini through integrations that send JSON objects as structured responses (`langchain-google-genai`,
   `langchain-google-vertexai`). If A1 is «J costs less», the paper reports that with the notice inside the object
   tracetrim costs less than complete outputs with this model on ordinary tasks.
3. **B1 worse:** `notice="json"` is not recommended, whatever the cost: the option stays documented as experimental,
   and the report says what the agent did with the notice.
4. **A1 «J costs more»:** `notice="json"` is not recommended; the paper reports that the format explains only part of
   the cost with this model.
5. **In every case:** the default stays `"line"` (the form of 1.5); making `"json"` the default for every model needs a
   protocol with another model family, preregistered separately. The paper's reading of Part D (v3d), v5a and v5b is
   corrected for the format of the adapter, which the free count measures whatever this campaign finds. A2, B2 and
   the descriptive measures are reported, and decide nothing.

## What this protocol does not test

- **The MCP proxy:** `notice="json"` is not an option of the proxy in 1.6; MCP clients receive text, and the hosts
  read (Gemini CLI, ADK) send it as text.
- **LangChain itself:** J goes through the study's adapter, which follows the rule of `langchain-google-genai` and
  `langchain-google-vertexai` (a JSON object as an object, anything else as a string), not through LangChain. The
  rule was read in their code (versions above), not run.
- **Other model families.** With GPT the function output is text in every form.

## Stop rules and spend

- Caps: entry `v5c` of the private, git-ignored `experiments/caps.local.json`, set with the author's budget. Without
  it every paid run is refused. The estimate is in the private report only. No amount appears in versioned files.
- A run that fails twice for infrastructure is missing. If more than 10% of the slots of a part are missing, the
  analysis reports it, and the measures of that part are computed on the tasks that have runs.
- No judge: every measure is computed by scripts from frozen keys.

## Deviations

Any change after the freeze is written here, dated, with the reason, before the analysis is run.
