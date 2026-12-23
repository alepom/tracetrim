# Stability

What tracetrim promises not to break, from 1.0 on, and how a change is announced when it has to come.
Versions follow [semantic versioning](https://semver.org/): within 1.x nothing listed here as stable
breaks; a break waits for 2.0. The promises are held by tests: `tests/test_stability.py` (this page)
and `tests/test_regression_035.py` (files written by 0.3.5).

## What the model receives

tracetrim sits between an agent and its tools, so its most important interface is what the model sees.

**Stable**
- The tools tracetrim adds: `expand` (arguments `call_id`, `fields`) and `tracetrim_done` (argument
  `answer`), with their names and required arguments. The reply to `tracetrim_done` is `Recorded.`
  Since 1.9 the proxy lists `tracetrim_done` only in the runs it asks for an answer (`--closing always`: in every run); a call is
  always accepted.
- The line after a trimmed result: it starts with `[trimmed] call_id=` and lists what was removed after
  ` hidden: `. Since 1.5 the list is followed, on the same line, by ` · text, first characters: ` and the text
  previews (on by default; `text_preview=0` turns them off). With `hidden_values` (since 1.9, on in automatic mode; `--no-hidden-values`) a name in
  the list may be followed by `=` and its value, as JSON.
- The skill's address, `skill://tracetrim/SKILL.md`. Its text may be improved within 1.x; every change
  to the text gets a new skill version (`tracetrim.skill.VERSION`), so a host never sees two texts under
  one version.

**Changes in behaviour.** What the model receives with the default options can change in a minor
release only when a measure or a test shows it is better. Each such change:
- is listed in the CHANGELOG under *Changed behaviour*;
- comes with an option that restores the previous behaviour for the rest of 1.x (as `--no-compact`
  and `--switch-off-runs 1`, since 1.9 with `--no-brake`, do for the changes of 0.4).

New functions that change what the model receives arrive **off by default**. One is turned on by default only after
a preregistered measurement shows that it improves the answers without raising the cost; it is then listed under
*Changed behaviour*, with the option that turns it off. Text previews (1.5, protocol v3e) are the first case: they
were measured off by default and ship on, with `text_preview=0`. The values of hidden fields (1.9, protocol v9a) are the
second: the answers were as good and the cost lower.

Stopping is not a new function in this sense: the brake (1.9) only gives the model whole results, what it would receive
without tracetrim, and then trims again as before. It is on by default, and `--no-brake` turns it off.

## Command line

**Stable**: the commands `learn`, `apply`, `measure`, `report`, `proxy`, `promotions`, `skill`, `init` and, since 1.9,
`check`, with the options their `--help` lists, and their meaning. New options may be added.

**Not stable**: the log lines on standard error, the layout of `report.html`, and the wording of the
report's suggestions. They are written for people, and they improve. The lines of `--log-client` are
diagnostics: fields may be added to them, but one promise holds, since it is about privacy: they never
hold arguments, results, headers, tokens or the values of what a client declares.

## Python

**Stable**
- The names exported by `tracetrim`: `Projection`, `learn`, `project`, `Trace`, `Event`, `load`,
  `analyse`.
- `tracetrim.auto.AutoTrim`, the adapter for function calling:
  - the first two arguments, `workdir` and `min_runs`;
  - the keyword arguments `structural`, `strategy`, `adaptive`, `compact`, `breakdown`, and, since 1.1,
    `protect_ids` (`"all"`, the default, or `"record"`) and `learning` (`"1.1"`, the default, or `"1.0"`, the
    rules of 1.0: see the CHANGELOG's *Changed behaviour* for 1.1), and, since 1.5, `text_preview` (characters
    of hidden free text shown on the `[trimmed]` line; 40 by default, 0 is off) and `keep_fields` (fields never
    hidden, `{tool: [field, ...]}`; none by default);
  - since 1.7, `prices` (`{"input", "output"}` and optionally `"cached"`, in any unit; none by default);
  - since 1.8, `keep_foreign_text` (`False` by default): keep the free-text fields the policy would remove while
    they are written in another language than the answers (`tracetrim.languages`). It changes what the model
    receives, so it arrives off. The learned config records it, as `"keep_foreign_text": true` and the fields under
    `"keep_foreign"` (`{tool: [field, ...]}`), and `Policy` keeps them only while `"keep_foreign_text"` is true;
  - since 1.9, `keep_server_text` (`True` by default): keep a long text at the top of a result that is the same while
    the request and the rest of the result change. `False` is written in the config, under `"auto"`.
  - `output`, `expand`, `done`, `offered`, `instructions`, `report`, `expand_tool`, `trimming`, and, since 1.7,
    `usage` (one model response's billed tokens: the provider's usage object or dict, or `input_tokens`,
    `output_tokens`, `cached_tokens`).

  Pass every argument after `min_runs` by keyword.
- `learn(..., protect_ids=...)`: `True` and `False` keep their meaning; since 1.1 it also takes `"all"`
  (the same as `True`), `"record"` and `"none"` (the same as `False`).
- `tracetrim.langgraph.TraceTrim` (since 1.5, with the `langgraph` extra): the constructor (`workdir`, then by
  keyword `idle_seconds`, `messages_key` and the keyword arguments of `AutoTrim`), `tools`, `instructions`,
  `report`, `wrap_tool_call`, `awrap_tool_call`, `close`, `flush`, `aclose`, `aflush`; since 1.7, `close` and
  `aclose` take `messages` by keyword.
- `tracetrim.costs` (since 1.7): `usage_of`, `Usage`, `split`, `shares`, `summary`, `PARTS`.
- `tracetrim.languages` (since 1.8): `detect`, `is_free_text`, `answer_text`, `removal`, `run`, `summarise`,
  `fields_of`. The detector's word lists and thresholds may grow within 1.x, with a note in the CHANGELOG.
- `tracetrim.evidence.Adaptive` and its fields.
- `tracetrim.runtime.Policy`: `Policy.load`, `apply`.
- `tracetrim.contract`: `ToolCall`, `ToolResult`, `Observation`, `Sizes`, `Evidence` and the exposure
  constants.

**Provisional**: `tracetrim.engine.Engine`, the core the adapters share. It may change in a minor
release, with a note in the CHANGELOG. Also provisional, being experimental: `notice="json"` (since 1.6, in
`AutoTrim`, and so `TraceTrim`, in `Engine` and as `"notice"` in a config), which puts the notice of a trimmed JSON
object inside it as its last key, `"[trimmed]": {"call_id": ..., "hidden": [...]}`, and the texts that describe it
(`tracetrim.engine.for_notice`). The default, `"line"`, is the stable line above.

**Internal**: every other module and name, and every name that starts with `_`.

## Files

Everything tracetrim learns lives in files that a later version has to read.

**The promise.** Every 1.x version reads the work directories, configs and traces written by 0.3.5
and later, and goes on learning from them.

| File | Format |
|---|---|
| `report.config.json` (also any config passed with `--config`) | `tracetrim/config@1` |
| `report.projection.json` | `tracetrim/projection@1` |
| `report.json` | `tracetrim/report@1` |
| `state.json` | `tracetrim/state@1` (since 0.7; earlier files have no `format` and load the same; since 1.9 it may hold `"brake"`; an earlier version that reads it keeps the tools the brake stopped off for good) |
| `evidence.json` | `tracetrim/evidence@1` |
| `savings.json` | `tracetrim/savings@1` (since 1.7 a run may hold `"usage"`, the billed tokens of each turn; since 1.9 `"cut"`, the tools trimmed in that run, and `"expand"` may hold `"by_tool"`) |
| `tools.json` | `tracetrim/tools@1` |
| backup note written by `init` | `tracetrim/init-backup@1` |
| `traces/run-*.jsonl` | one JSON object per line: `{"kind": "call", "tool", "arguments", "output"}`, optionally with `"turn"` and, since 1.8.2, `"beside"` (data the server sent beside the output) and, since 1.9, `"aside"` (what keeps the proxy from reading or trimming them: `"image"`, `"interface"`, `"resource"`), then `{"kind": "message", "text"}` |
| `evidence/run-*.jsonl` | read back by tracetrim; its fields are not a public schema |

**Rules for a format**
- A format's version changes only when an older reader would misread the file. Adding a key is not
  such a change: readers ignore keys they do not know.
- A key of `report.json` keeps its meaning. Keys may be added, not removed or reused. Added in 1.7: `costs`; in
  1.8: `languages` (the answers' languages, and the free-text fields removed while written in another language).
- `report.html` is a page for people, not a format.

## Deprecations

Something stable that has to go is first **deprecated**, in a minor release:
- it keeps working, with a warning on standard error or a `DeprecationWarning`;
- the CHANGELOG says what replaces it;
- it is removed no earlier than the next major release.

## Dependencies

Python 3.10 or later. The extras (`measure`, `proxy`, `langgraph`, `headroom`) keep their names; their version
ranges may move in a minor release, and the CHANGELOG says so. `headroom` is experimental and outside
these promises.
