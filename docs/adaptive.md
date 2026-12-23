# Adaptive learning

How automatic mode corrects a projection while the agent works: evidence from `expand`, promotion of
fields, sampling without filter. Since 0.4. Everything here was checked by tests and by an offline demo with a
scripted agent, and then measured on one model in a small experiment: [measures-v04.md](measures-v04.md).
In short: fields the agent recovers and writes come back by themselves; promotion and sampling made no
measurable difference there, because what they are for (a value used and never written, a field never asked
for) did not occur. The first did occur later, on CI triage ([below](#promotion)), and promotion is on by default since 1.9.

Promotion and the [brake](#the-brake) are on by default, both since 1.9; sampling is off unless you turn it on. Evidence is always recorded.

```bash
tracetrim proxy --servers mcp.json --auto tracetrim-data/ --no-promote            # promotion off, as up to 1.8
tracetrim proxy --servers mcp.json --auto tracetrim-data/ --sample-rate 0.1       # sampling on
```

```python
from tracetrim.auto import AutoTrim
from tracetrim.evidence import Adaptive

tt = AutoTrim("tracetrim-data/", adaptive=Adaptive(sample_rate=0.1))        # Adaptive(promote=False): promotion off
```

## What already happened before this work

A field the agent gets back with `expand` and then **writes** is found by ordinary learning: its value
is in the run's answer, so the next learning pass keeps it. That needs no promotion and was true in
0.3.5. What ordinary learning cannot see:

- a field the agent needs and never writes (it translates it, or only decides from it);
- a field the agent would use and never asks for, because it does not call `expand`.

Until now the first case ended with the whole tool no longer trimmed. The second had no way out.

## Evidence

During a run tracetrim notes how each result was exposed and every `expand` request: the tool, the
original result (the call's position in the run's trace), the names asked for, the paths given back.
When the run closes this becomes evidence, per field and per kind, as the set of runs that showed it:

| Kind | Meaning |
| - | - |
| `requested` | the agent asked for the field, or for its group, by name |
| `recovered` | an `expand` gave it back, however it was asked for |
| `reused` | after getting it back, the agent wrote its value |
| `seen_full` | the field reached the agent in a sampled, unfiltered result |
| `used_in_full` | ... and the agent then wrote its value |

- **Runs are counted, not requests.** A retry, or five requests for one field in a run, are one piece
  of evidence. For the switch-off of a tool, a result counts as expanded once, and only when a removed
  field came back.
- **Asking for everything is not asking for each field.** `"*"`, or a prefix that spans several of the
  groups listed in the `[trimmed]` line, is `recovered` for what it returned and `requested` for nothing.
- **Not seen reused is not useless.** `seen_full` without `used_in_full` says the value was not written
  again. Reasoning is not visible, so nothing is ever removed on that ground.
- With an MCP proxy the evidence also records the server and the upstream tool a call went to.

### What `expand` accepts

- **A path, a group, or everything**: `items[].title`, `items[]`, `"*"`. A path stands for everything under it.
- **The position of an element**, from zero: `data[0].url` is `data[].url` for the first element of `data`
  only, and `data[2]` is the third element whole. The reply holds the elements asked for and no others, in
  their original order; positions can be nested (`data[0].lines[1].sku`) and mixed with plain paths, which
  still mean every element. As evidence an index counts as `[]`: asking for a field of one element is
  asking for that field. Slices (`items[10:]`) are not paths: `expand` gives back what was removed from a
  result, never more rows than the tool returned ([rows.md](rows.md)). Positions are those of the list the model
  saw: an element left with no field keeps its place as an empty object (since 1.1.2; with TOON as a bare `-`,
  since 1.1.3), so `data[2]` is the third element the model saw and the third of the original.
- **An unknown `call_id`** gets a reply that says so and recalls that only a result ending with a
  `[trimmed]` line can be expanded. With one agent (stdio, function calling) it also names the three most
  recent valid ids with their tools. The HTTP proxy never names them: several clients can reach it, and a
  valid id would let one of them expand another's results; there the reply says to copy the id from the
  `[trimmed]` line. It counts against no tool. Until now the reply was `Error: unknown call_id.` and nothing else; in the measures, agents that
  got it had made up or cut short the id, mostly to ask for more rows of a result that was whole.

## Promotion

On by default since 1.9; `--no-promote`, `Adaptive(promote=False)`: off, as up to 1.8.

**Why it is on.** Promotion was on in the six long sequences of protocols v9a and v10a; in five of them the agent asked for something back. There were 13 promotions (the same
field can appear in two sequences), 11 of them of fields asked for and never written in an answer, which ordinary learning does not see. A replay of the same runs (no model:
`python -m experiments.v19.promotion_replay`, `results/v19/promotion_replay.json`) shows what the library would have sent
without it: after the first requests, 21% more tokens of tool results on the two sequences of `gemini-3.8-flash`, 7% more on
that of `gpt-5.6-terra`, the same on the two of `gemini-4-hydrogen`. Most of it does not come from asking again: without
promotion the brake sees a tool that is asked back in run after run, and passes it whole; with it, one field comes back and the rest stays hidden.
What the model would have done is not in a replay, and the effect on the cost of a run was not measured. Behind the proxy, on a real server, promotion was never on in a measure.

A work directory of an earlier version keeps its evidence: fields already asked for often enough are promoted at the first relearning.

A field the projection removes is kept from then on when:

| Evidence | Runs needed | Option |
| - | - | - |
| reused after recovery, or used in a sampled result | 1 | `Adaptive(promote_reused_runs=...)` |
| requested by name, with no visible reuse | 2 | `--promote-runs`, `Adaptive(promote_requested_runs=...)` |

One run is enough when the agent had the value and wrote it; a request alone could be a whim, so it has
to come back in a second, independent run. Promotion starts once trimming has started.

- **The targeted correction comes first.** Fields are promoted before the tool is judged, and a tool
  that just got a promotion starts counting again. With promotion on, a tool is switched off only if the
  requests also came from as many runs as a promotion needs. Switching the whole tool off stays as the
  last resort: it still happens when requests remain frequent, for example an agent that always asks
  for everything.
- **Evidence from more than one run** (`--switch-off-runs N`, `Adaptive(switch_off_runs=N)`; **default
  2**). The expanded results must come from at least N distinct runs: the switch-off is the last resort
  and waits at least as long as a promotion by request. With `--switch-off-runs 1 --no-promote`, the rule up to 0.3.5, one run is enough: four filtered results of a tool, two of them expanded, and the tool stops being
  trimmed when that run closes, the first run included. The larger of this and the runs a promotion needs
  applies. Recalculated offline on the ten sequences of E2 (`python -m experiments.switch_off_recalc`,
  `results/v04/switch_off.json`): one tool was switched off as run, in the first run of a sequence; with 2
  or 3 runs asked for, none would have been at that point. What the agent would have asked of that tool in
  the later runs, had it stayed trimmed, is not in the traces.
- **A field that came back by itself counts as a correction too.** When a recovered field is written and
  ordinary learning keeps it, the tool's count starts again as after a promotion: the requests that asked
  for it are settled. The report lists these fields.
- **No oscillation.** Evidence only accumulates and nothing demotes a field on its own.
- **The way back.** Every promotion is kept in `evidence.json` with its reason and the runs behind it.

  ```bash
  tracetrim promotions tracetrim-data/                              # list them
  tracetrim promotions tracetrim-data/ --revert list_orders 'data[].refund_note'
  tracetrim promotions tracetrim-data/ --revert                     # all of them
  tracetrim promotions tracetrim-data/ --restore list_orders 'data[].refund_note'
  ```

  A reverted field is removed again and is not promoted a second time. With no proxy or other learner on
  the work directory, the command also rewrites config and report at once; two commands on one directory run
  one after the other. With a proxy running on it (or an `AutoTrim` of the same program), the command only
  saves the change, leaves a mark
  (`.tracetrim-evidence-changed`) and says so: the proxy applies it at its next relearning (its next
  closing, or its next start if it stops first), and never writes it over, since evidence.json is read,
  changed and written under a lock that every process takes. While the command holds that lock (its change
  written to disk, and a closing of the proxy it may have to finish first), the proxy's closings wait for it,
  and so, on the proxy's event loop, does every other request: usually milliseconds, as long as the disk
  takes. The mark is written before the change and names it: a command stopped halfway leaves it, a
  relearning removes it only once it has read the change, and the change is applied by the next relearning,
  or at once when the command is repeated with no proxy on the directory.
  The command tells a running proxy through a
  lock the proxy holds, on Linux and macOS (since 1.4); on Windows it cannot, and relearns at once as up to
  1.3, so stop the proxy before reverting there. The operator's choice prevails: if ordinary learning
  would keep a reverted field (its value was seen written), the field stays removed and the report lists
  it as to review.

## The brake

Since 1.9. A field removed saves its tokens; a field asked back costs a request, a reply and often one more turn, in
which the model reads the whole conversation again. With some models that is more than the cut saves
([measures-v7a.md](measures-v7a.md)). So after every run tracetrim checks, for each tool, whether trimming pays, and
stops trimming the tools for which it does not. The question stays open: later it tries again.

**When it stops**, on the last 10 runs in which the tool was trimmed, at least 3:

| Signal | Stops when | Available |
| - | - | - |
| balance | what the `expand` requests cost, estimated, is more than the tokens removed, with requests from at least 2 runs (the larger of `--switch-off-runs` and, unless `--no-promote`, `--promote-runs`) | always, unless `--no-breakdown` |
| billed input | the last 10 runs (at least 3) that called the tool, with something trimmed, were billed more input than the last 10 (at least 3) that called it with every result whole, by more than the standard error of the difference | with the billed tokens (`AutoTrim.usage`, LangGraph), unless `--no-breakdown` |
| `expand` rate | the rule above: half of the results expanded, at least 4, from at least `--switch-off-runs` runs. Where the tokens are counted, only if the balance is negative too, so with `--no-breakdown` it is the only one | always |

**When it tries again.** After 10 runs the tool is trimmed again, for a trial of 3 runs or more, until the numbers say
whether it pays. If it does (another model, other tasks, a better projection), trimming goes on. If not, the next pause is
twice as long: 20, 40, then 80 runs at most. After 10 trimmed runs that pay, a later stop starts again from 10.

- While stopped, results are still written as compact JSON, which loses nothing.
- The cost of a request is an estimate, on the low side: the proxy sees neither the prompt nor what the model writes. It
  counts the reply, 250 tokens for writing the request, and 40% of what the model had received so far for reading it
  again (`tracetrim.brake`, with the measures behind each number).
- The billed input is that of whole runs: it says that trimming costs, not which tool does. It stops every tool trimmed
  in those runs, together, unless the balance names one; when some were paying and others joined for a trial, those on trial only. A
  tool that costs beside others that save more goes unseen, and so does one called in fewer than 3 runs with whole results.
- A large request that comes rarely, less than twice in 10 trimmed runs, does not stop a tool.
- Tasks differ in size, and the billed input with them: a small loss may go unseen, and a tool that saves may now and
  then be stopped by mistake ([how often](measures-v7a.md#the-brake-simulated-on-every-campaign)).
- A field that comes back, by promotion or by itself, is a correction: the tool is judged on the runs after it.
- A tool switched off by an earlier version, for good, gets a trial too.
- The report says which tools are stopped, why, and after which run they are tried again. `state.json` keeps it.
- `--no-brake`, `Adaptive(brake=False)`: as up to 1.8, only the last rule, whatever the cost, and for good. What the
  brake had stopped is trimmed again at once, and that rule starts counting again: to trim whatever it costs, also give a
  high `--switch-off-runs`. To restore the rule of 0.3.5, `--switch-off-runs 1 --no-brake --no-promote`.

## The light closing

Since 1.9, on by default in the proxy ([measured](measures-v9a.md#e-the-light-closing)); `--closing always` restores the closing of every run. To
close a run with `tracetrim_done` the agent writes its whole answer, reads the reply in one more turn, and writes the answer
again. tracetrim needs the answer to learn, not to trim. So the tool is in the list given to the client:

- while learning, in every run (`--min-runs`);
- then in one run in 10, to keep learning;
- and after a run without an answer in which the agent asked a hidden field back: what is trimmed may no longer fit the tasks.

What to know:

- A run not asked for its answer ends when its session ends (`--isolate-sessions`), after the pause, at shutdown, or at the first call after
  the client lists the tools again, if it does so 10 seconds or more after its last call: that is taken for another task. A client that lists
  them before every turn of the model keeps one run, and the same list, for the whole task; two tasks less than 10 seconds apart count as one run. It counts for the savings and the brake; nothing is learned from it, and its answer is not checked.
- A client that lists the tools once and stays connected for days keeps the list it got. If that was after learning, nothing
  new is learned until it connects again.
- A run asked for its answer and not closed goes on into the next task, as with `--closing always`, and the two are learned from as one. It can happen a
  little more often here, since the skill does not remind the agent.
- With `--sample-rate`, results are sampled only in runs asked for their answer, the only ones that can show whether the field is used: one in 10
  once learned. If you count on sampling, use `--closing always`.
- With several clients at the same time over HTTP, use `--isolate-sessions`: without a closing call, only the session says whose run is whose.
- The published skill does not mention `tracetrim_done`: its description says when to call it. A line in your own prompt that
  asks for it only "if the tool is available", as `tracetrim init` prints, still fits.
- `AutoTrim` never had this call. In LangGraph, `TraceTrim(..., done_tool=False)` and `close` ([langgraph.md](langgraph.md#closing-from-code)).

## The values of hidden fields (`--hidden-values`)

Since 1.9, on in automatic mode ([measured](measures-v9a.md): 0.932 times the cost without them); `--no-hidden-values` turns them off. The `[trimmed]` line names what was removed, and an agent may ask for a field only to find it
empty. So the line also gives the value of a field that is the same in every record of the result, when it
is a number, `true`, `false`, `null`, or one short word:

```
[trimmed] call_id=c97211866 hidden: data[].lines (2 fields), data[].customer_phone=null, data[].footer=null, ...
```

(In a result with one record, that is every hidden field with such a value.) Empty values come first, as many as fit in three quarters of what the cut saves, text previews included. A field that some
record lacks gets no value, nor do the elements of a list: missing is not null. Also `AutoTrim(hidden_values=False)`. With `--config` they are off, unless the config says `"hidden_values": true` or
the option is given.

## Sampling without filter (`--sample-rate`)

Now and then a result that would be trimmed goes to the agent whole, so that the agent can use what is
normally removed and tracetrim can see it. The tool runs once: only what is passed on differs.

| Option | Default | Meaning |
| - | - | - |
| `--sample-rate` | 0 (off) | share of the results that would be trimmed, passed whole |
| `--sample-max-share` | 0.2 | cost limit: the tokens sampling adds stay within this share of the tokens trimming removed, per tool |
| `--sample-seed` | 0 | the sequence is a function of seed, tool and call number |

- With the default limit at most about one result in six is sampled, whatever the rate, and none until
  trimming has removed something.
- **Restarts.** The call number is in `state.json`: the sequence goes on where it was.
- **Schema changes.** A field the server adds passes through, as before. A field it renames is a new
  field. A promotion whose field no longer exists has nothing to apply to and stays on record.
- Sampled results are counted apart: they are not among the filtered results the switch-off counts,
  and the savings the report estimates are computed on the original outputs, sampled or not.

## The simple way for small outputs (always on)

The line that lists what was removed has a fixed cost, some tens of tokens. On a small or already
compact result it can cost more than the cut saves. So, for every result: when the filtered text, line
included, counts **at least as many tokens** as the whole result re-serialised, the whole result is
passed, without the line. Fewer tokens, and nothing removed.

- Counted with tiktoken `o200k_base`; without tiktoken the comparison is on characters, and the report
  names the unit.
- For learning this is an unfiltered exposure that is **not random**. It has its own kind
  (`full_cheaper`), is counted apart from filtered and from sampled results, and uses none of the
  sampling quota. The report counts, per tool, the results passed this way.
- It applies wherever a projection is applied: automatic mode, `--config`, `AutoTrim`.

## Measures that change nothing

- **List elements reused.** For each outermost list of a tool's output: elements received, elements
  with a value the agent wrote afterwards, whether those are the first ones, and how far down the
  deepest is; next to them, the arguments that fix the size (`limit`, `per_page`, `top`, `depth`...,
  recognised by name: a heuristic). Rows are never cut. `tracetrim.lists`.
- **Argument cardinality.** For each argument of a tool, in how many calls it appears and how many
  distinct values it took. Only counts: the values stay in the traces. `tracetrim.arguments`.

Both are in the report page and in `report.json` (`lists`, `arguments`), also from `tracetrim report`.

## Calls per turn, and a hint on the skill's strategy

When the calls of a run say which model turn made them (`AutoTrim.output(..., turn=...)`; an MCP proxy does
not see turns), the report has one more measure per run: the turns, the turns that made several calls, and
an estimate of the calls that could have been made in an earlier turn.

- **The estimate is a heuristic** (`tracetrim.turns`). A call depends on an earlier result only when one of
  its arguments is an identifier that result returned, recognised by the name of the argument or the shape
  of the value; any other argument is taken as known from the start. The longest chain gives the fewest
  turns a run needed. It cannot know that a model wanted to read one result before asking for the next:
  it is a lower bound on the turns.
- **The hint.** When at most 20% of the turns with calls make several calls, and at least 25% of the calls
  could have been made earlier, over at least 2 runs, the report adds a suggestion: the strategy level of
  the skill ([skill.md](skill.md)) might reduce the turns. It points to the measure behind it, E3 in
  [measures-v04.md](measures-v04.md).
- **Manual, always.** The suggestion is marked MANUAL and changes no configuration: tracetrim never turns
  the strategy on. The thresholds are `tracetrim report --strategy-max-several`, `--strategy-min-earlier`
  and `--strategy-min-runs`, and the arguments of `tracetrim.turns.summarise`; in automatic mode the
  defaults apply, and the report records the thresholds it used.
- On the runs of E3 the hint is given for the agent on which the model made one call per turn (5% of the
  turns with several calls, 77% of the calls could have been earlier) and not for the one on which it
  already grouped them (66%, 19%), nor for either agent once the strategy was on.

## Files

| File | Content |
| - | - |
| `state.json` | counters: runs, filtered and expanded results, sampling, closings |
| `evidence.json` | evidence per tool and field (run names), promotions with their reasons |
| `evidence/run-0007.jsonl` | the notes of one run: exposures and `expand` requests |
| `savings.json` | per run and tool: tokens the tools sent, the same outputs re-written whole, tokens the model received; replies of `expand` apart (since 0.4.1) |
| `report.json`, `report.html` | section `savings`: where the saving of each run comes from, re-serialisation and fields; section `adaptive`: promotions, their effect on tokens, evidence, sampling; `turns`: calls per turn |

Every file is written aside and renamed: a process killed while writing leaves the previous content.
Since 1.4 a closing writes its files through a journal (`.tracetrim-pending-close.json`, removed once they are
in place): stopped at any point, the next start finds all of them or none. One lock protects what tool calls
and the learning thread share; two lock files, `.tracetrim-write.lock` and `.tracetrim-open.lock`, coordinate
the processes on one work directory. Work directories of 0.3.5 load as they are.

## The offline demo

```bash
python -m experiments.adaptive_demo        # writes results/checks/adaptive_demo.json
```

A scripted agent and a simulated tool, through both adapters (`AutoTrim` and the MCP proxy), with the
same outcome in both. After five runs the task changes and needs a field that was being removed; ten
runs follow. A check of the mechanism, not a measurement: a real agent decides by itself whether to
call `expand`.

| The agent... | Without the new functions | With |
| - | - | - |
| asks the field back and writes it | kept again from run 2 (ordinary learning) | the same; the promotion is on record |
| asks it back and never writes it | never: after 2 requests the tool is switched off, saving left 11% | promotion: kept from run 3, saving left 54% |
| never asks | never: 10 answers of 10 lack the field | `--sample-rate 0.34`: kept from run 5 to 10 depending on the seed (median 6, twenty seeds), every run closed with its answer |

Before the change the saving on this tool was 61%.

## Limits

- Evidence from `expand` exists only if the agent calls it. Sampling is the only route to a field the
  agent never asks for, and it costs tokens.
- An agent has another way to a removed field: calling another tool that returns it and is not trimmed.
  It was seen in the measures. It leaves no `expand` evidence, though ordinary learning still sees the
  value written; on an API billed per call it has a price.
- Reuse is detected textual reuse, with the blind spots of usage detection.
- One run at a time per proxy or `AutoTrim`.
- An `expand` on a result of an earlier run is recorded as requested and recovered; reuse is not
  looked for.
- **The work directory, with disk errors** (1.4). Closings, relearnings, late `expand` requests and
  `tracetrim promotions` go through journals and locks: a stop or a single disk error at any point leaves the runs,
  the evidence, the counters and the configuration consistent. What can still be lost or delayed is a measure, or
  needs more than one fault:
  - the size of a late `expand` reply (on a result of a run already closed) is added to the savings by a write of
    its own: a stop or a disk error at that moment can leave that reply out of the savings, or count it twice;
  - after a read error of `savings.json` at a closing, the run's savings wait for the next save, and are lost if
    the process ends first; a read error of `savings.json` during a relearning fails that relearning, which stays
    owed;
  - with `--background-relearn`, or after a closing by inactivity (where no one retries), a relearning that fails
    keeps the policy in place until the next closing, with a warning (after `promotions --revert`, the field
    reverted is served until then); a restart relearns at once;
  - where no one retries a closing (at shutdown, or when the pause closes a run), three disk errors in a row keep
    the run without its evidence, as until 1.3, when the evidence is what fails; when the lock, the scan of the
    traces or the journal fails, the run stays open (at shutdown it is lost). A run kept without its evidence has
    no log of requests in `evidence/`: the report's check of the answer treats it as not trimmed;
  - a closing by inactivity recorded at its first try, with a secondary write failing (the savings, say), is
    right on disk, but the proxy's log can miss its line and add its calls to the next run's count;
  - a refused closing (an empty answer) whose state cannot be written counts twice in `refused_closings` if the
    agent repeats it;
  - after a read error, `tracetrim promotions` can say that a change is not applied yet when it is: the next
    relearning applies it either way.
- A work directory of 1.4 stopped with a journal still pending (a relearning's or a late `expand`'s) does not open
  with 1.3.1; open it once with 1.4 before going back.
