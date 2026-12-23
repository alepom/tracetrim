# Changelog

Versions up to 0.3.5 were developed on 2026-11-04, together with the study described in the
[paper](https://doi.org/10.5281/zenodo.23953934). The studies ran on 0.1 (Study 1) and 0.2 (Study 2);
later versions were measured in Studies 3 to 7 of the paper, each under its own protocol, except where an entry says otherwise.

## 1.9.0

Archived on Zenodo with the paper, version 7, whose Study 7 measures it: DOI 10.5281/zenodo.25571627 (paper: 10.5281/zenodo.25571590).

What tracetrim does in front of real MCP servers ([docs/measures-mcp-servers.md](docs/measures-mcp-servers.md)), and
what to do when trimming does not pay ([docs/measures-v7a.md](docs/measures-v7a.md)).

- **Changed behaviour: the brake.** In automatic mode a tool is no longer trimmed while what the agent asks back with
  `expand` costs more than trimming saves, or, when the billed tokens are known, while trimmed runs are billed more input
  than whole ones, beyond what the difference between tasks explains. It is tried again after 10 runs, then 20, 40 and 80 while the trials fail. A tool switched off for too
  many requests, until now for good, is tried again too, and that rule no longer stops a tool that saves more than the
  requests cost. `--no-brake`, `Adaptive(brake=False)`: as before.
  [docs/adaptive.md](docs/adaptive.md#the-brake).
- **Changed behaviour: the proxy asks for the answer only when it learns from it.** To close a run with `tracetrim_done` the
  agent writes its answer twice and takes one more turn: on short runs, more than trimming saves. The tool is now listed
  while tracetrim is learning, then in one run in 10 and after a run in which the agent asked a hidden field back; the
  published skill no longer mentions it. Measured in protocol v9b on a real MCP server: 0.782 [0.691, 0.915] times the
  cost of closing every run ([docs/measures-v9a.md](docs/measures-v9a.md)). The other runs count for the brake and the report, not
  for learning, and their answers are not checked. `--closing always`: as before. If you pasted the skill's text into
  a prompt, print it again with `tracetrim skill --no-done`. [docs/adaptive.md](docs/adaptive.md#the-light-closing).
- **Changed behaviour: the values of hidden fields.** In automatic mode the `[trimmed]` line also gives the value of a hidden
  field that is the same in every record (`data[].footer=null`). On the runs of protocol v7a more than half of what two
  agents asked back was empty or zero. Measured in protocol v9a: trimmed runs cost 0.932 [0.894, 0.973] times those without
  the values, with no loss ([docs/measures-v9a.md](docs/measures-v9a.md)). `--no-hidden-values`,
  `AutoTrim(hidden_values=False)`: as before. With `--config`, off unless the config or `--hidden-values` says so.
- **Changed behaviour: promotion is on by default.** A hidden field the agent asks for by name in two runs, or asks for and writes in one,
  is kept from then on. In the five long sequences in which the agent asked for something back there were 13 promotions, 11 of them of fields never written, which learning alone does not see; replayed
  without it, the same runs would have received 21%, 7% and 0% more tokens of tool results with three models, mostly because the brake then stops the
  whole tool (a replay, not live runs). `--no-promote`, `Adaptive(promote=False)`: as before.
  [docs/adaptive.md](docs/adaptive.md#promotion).
- **LangGraph without the closing tool**: `TraceTrim(..., done_tool=False)`. `tracetrim_done` makes the model write its answer
  twice; with this option the runs are closed from code, with `close`.
- **A run ends with its session**: with `--isolate-sessions`, a client that closes its HTTP session closes its open run at
  once, not after the pause.
- **Fixed: false alarms on grouped numbers.** The check on the answer reported `6,582` when the text of the source had
  `6582`, and `153,902` when it had `153 902`, or the other way round. A space between digits counts as grouping only when the answer groups the
  number too: `2 500 mg tablets` does not make `2500` right.
- **The proxy no longer lists its servers' tools before every call.** On protocol 2026-07-28 the MCP SDK looks the tool's schema up before
  each call with arguments, and asked our listing for it.
- **A saving with two Gemini models** (protocol v10a): on the CI triage tasks, where tool results are most of the cost, automatic mode cost
  0.881 [0.845, 0.922] times complete outputs with `gemini-3.8-flash` and 0.746 [0.694, 0.793] with `gemini-4-hydrogen`, with every gate passed ([docs/measures-v10a.md](docs/measures-v10a.md)).
- **Two more models measured** (protocol v7a): with `gemini-4-hydrogen` and `gemini-helium` trimming lost no gate and cost
  1.09 and 1.10 times complete outputs. The share of tool results in the cost did not predict it: the report gives the
  ceiling only, as before.

- **`tracetrim proxy --structured`, off by default.** The proxy read one form of result only, a text that is JSON. With
  the option it also learns from and trims data that are only in `structuredContent` ("Found 2 trips." and the trips
  beside it), in a JSON text beside images, or both in `structuredContent` and inside a longer text. Images and words
  around the data stay as sent; `expand` works as
  usual. When it is not sure (two copies that differ, the same data told in prose, a page in one field, a file in the result) the result
  goes on whole. The structured copy an interface reads is never touched. Not with `--structural`.
- **The report says what tracetrim does not read**: one suggestion per tool whose data are in those forms.
- **`tracetrim check WRAPPER TRACES`**: what a wrapper written by hand, or by a model, would remove, and which fields the
  recorded runs used and would miss. No model, no spend. It gives the numbers of the paper's Study 6
  (`experiments/v19/wrapper_check.py`). [docs/check.md](docs/check.md).
- **Changed behaviour: a tool with an interface and no structured copy goes whole**, with or without the option: the
  interface has only the text to read.
- **Changed behaviour: a text the server writes for the model is kept.** Some tools send instructions with the data, the
  same long text at the top of every result. The agent never writes it again, so learning took it for unused and removed
  it. It is now kept, by `learn` and `report` too, and the report names it. Only a text that stays the same while the
  request and the rest of the result change: a page read twice is data. `--no-keep-server-text`,
  `AutoTrim(keep_server_text=False)`: as before.
  None of the study's agents has such a field: no result of the paper changes.
- **Fixed: a tool with an interface keeps its structured copy whole.** Tools of MCP Apps and of apps in ChatGPT draw an
  interface from `structuredContent`. The proxy trimmed that copy together with the text, and a missing field could
  break what the person sees. It now trims the text only. In a host that gives the model the structured copy too, the
  model then receives those fields again.
- **Fixed: false alarms of the check on the answer.** Many MCP servers write a sentence in the text ("Found 2 trips.")
  and send the data only in `structuredContent`, which some hosts give to the model. The proxy recorded the text alone,
  so the report said that the prices and codes the agent cited were in no tool output. The structured copy is now
  recorded too, as `"beside"` in the trace, when the text does not carry the same data, and the check reads it.
  Learning and trimming still read the text only. Found by putting the proxy in front of recorded answers of twelve
  public servers: [docs/measures-mcp-servers.md](docs/measures-mcp-servers.md).

## 1.8.1

Documentation, measures and the paper, version 6; **the library behaves as in 1.8.0** (only its version and DOIs
change). Archived on Zenodo with the paper, version 6: DOI 10.5281/zenodo.25139560 (paper: 10.5281/zenodo.25139461).

- **The paper, version 6, adds Study 6, offline.** A wrapper written by hand for the task against the learned
  projection (protocols v6a and v6a2, [docs/measures-v6a.md](docs/measures-v6a.md)): on two tasks, a developer who
  read a few outputs and the agent's answers wrote a wrapper that removed far more than learning from the same runs
  and lost no more of what the tasks needed; one written from documentation alone dropped the field that held the
  page address. And the fields an agent may translate (protocol v6b, [docs/measures-v6b.md](docs/measures-v6b.md)),
  the measure behind 1.8.0.

## 1.8.0

Tools in one language, answers in another. **With the default options, nothing the model receives changes.** Not
archived on Zenodo: no new paper; the archive of the paper, version 5, is 1.6.1.

- **The report's new section, *Fields removed in another language*.** Usage detection finds a value where the agent
  writes it again; a value it translates is not found (Study 2: an English decline reason, written in Italian, looked
  unused and was removed). The report now names the free-text fields the policy removes while they are written in a
  language other than the answer's, in at least one run: with their language, runs, values and tokens, and their
  share of what is removed in those runs. Only when there is one; `report.json` has a `languages` key in any case.
  In the five languages of the report. [docs/languages.md](docs/languages.md).
- **`keep_foreign_text`, off by default** (`AutoTrim`, and so `TraceTrim`; `tracetrim proxy --auto ...
  --keep-foreign-text`; `tracetrim report --keep-foreign-text`): keeps every field the section names. The learned
  projection is unchanged; the config records `"keep_foreign_text": true` and the fields under `"keep_foreign"`,
  which `Policy`, `proxy --config` and `tracetrim apply` read; older versions ignore both keys. In automatic mode the
  option decides, as for `keep_fields`. A field kept for its language settles its `expand` requests; one the operator
  reverted is never kept.
- **`tracetrim.languages`**: the detector (function words for English, Italian, Spanish, French and German, the
  script for Chinese; no dependency) and the analysis. It is the detector of protocol v6b, and on the 172 runs of that
  measure the library gives the same result, run by run (`experiments/v18/language_check.py`).
- **The measures behind it** (offline, no spend), in `docs/measures-v6b.md` and `docs/measures-v6a.md`:
  - *v6b:* on the study's runs with complete outputs, a free-text field in another language than the answer was
    removed in 52 runs of 172; keeping such fields costs 0.13–3.92% of what is removed there;
  - *v6a and v6a2:* a wrapper written by hand for the task, compared with the learned projection. Written blind, from
    the documentation, it removes more but misses what the served outputs differ in. Written by a developer who looks
    at a few outputs and the agent's answers, on these two tasks it is enough, and removes more than learning from the
    same runs.
- **Fixed, found by the review of 1.8.** `tracetrim promotions` relearned without the fields kept by hand (since 1.5)
  and without the prices of the cost section (since 1.7): the config it rewrote dropped `keep_fields`, and the report
  fell back to the share of the input. A tool output that quotes a special-token marker (`<|endoftext|>`, in an issue
  or a page about language models) made the call fail, since 1.0: tokens are now counted as ordinary text, which
  gives the same counts wherever the old count worked.

## 1.7.0

How much trimming can save at most, in the report. **Nothing the model receives changes.** Not archived on
Zenodo: no new study; the archive of the paper, version 5, is 1.6.1.

- **The report's new section, *How much trimming can save at most*.** Trimming only touches tool results, so what
  it can save depends on how much they weigh in the cost of a run (in the paper, version 5, an estimated 40% with
  `gpt-5.6-terra` and 20% with `gemini-3.8-flash` on the same tasks). From the tokens the model billed at each turn,
  the report splits each run into fixed prompt, tool results, the model's own turns and output, with the method of
  Study 5, and gives the share of tool results: on runs with nothing hidden, the most trimming can save; on trimmed
  runs, what is left; with the conditions under which it holds, and a table per run. Shares of the cost with prices,
  of the input without. A run whose tool results come out negative, where the model's turns weigh more than what
  the turns added, is counted apart and left out of the means. On the traces of Study 5 the library gives exactly
  the paper's shares (`experiments/v17/ceiling_check.py`). In the five languages of the report.
  [docs/costs.md](docs/costs.md).
- **`AutoTrim.usage(...)`** takes one model response's usage, as OpenAI (Responses and Chat Completions), Anthropic,
  Gemini or LangChain return it, or the numbers; call it for every response, the last one included, before `done`.
  **`AutoTrim(..., prices={"input", "cached", "output"})`**, optional, in any unit.
- **LangGraph** reads the billed tokens from the `usage_metadata` of the AI messages by itself. A run ends with the
  turn that calls `tracetrim_done`; `close`/`aclose` take `messages=` for a run closed from code. A run without its
  last turn saves none: the report never splits part of a run.
- **Files.** `savings.json` gives each run a `"usage"` key, and `report.json` a `costs` key: both added to their
  formats, which earlier readers ignore. The MCP proxy does not see the model's calls: there the section says that
  the estimate is not available.

## 1.6.1

Documentation, measures and the paper, version 5; **the library behaves as in 1.6.0** (only its version and DOIs
change). Archived on Zenodo with the paper, version 5: DOI 10.5281/zenodo.24741509 (paper: 10.5281/zenodo.24741467).

- **Corrected: the size of the format's cost with Gemini.** The +39.5% of 1.6.0 (a trimmed result with its line,
  sent as a string, against complete results sent as objects) came from Vertex AI's free token count, which weighs
  strings as billed, while objects bill 13% to 24% more than it counts: checked against the billed input of every turn of the 60
  ordinary runs of protocols v5b and v5c (`experiments/v5/count_calibration.py`). Billed, the line costs +14% to +24%,
  and the notice inside the object -6% to -7%. The preregistered results of protocols v5a-v5c are billed costs and
  do not change.
- **Measured: what trimming can save at most.** On the same ordinary tasks, tool results, the only part trimming
  touches, are an estimated 40% of the cost of a run with `gpt-5.6-terra` and 20% with `gemini-3.8-flash`, whose
  output, its reasoning included, is most of its cost (`experiments/v5/input_decomposition.py`). A more generous
  `expand`, replayed on the hard tasks, would remove roughly 10-13% of Gemini's cost (`experiments/v5/generous_expand.py`):
  not enough to make trimming pay with that model. The profile of the runs (`experiments/v5/process_profile.py`) and
  the LangChain check (`experiments/v5/langchain_format.py`) are scripted too. All in
  [docs/measures-v5.md](docs/measures-v5.md), and in Study 5 of the paper (version 5).

## 1.6.0

LangGraph with MCP tools, and what was measured with `gemini-3.8-flash`. **Nothing the model receives changes by
default.** Not archived on Zenodo: the next archive comes with the paper, version 5.

- **What was measured** after the paper, version 4 (not yet part of it): three preregistered protocols (v5a, v5b, v5c)
  and three analyses at no cost on `gemini-3.8-flash`, in `docs/measures-v5.md`. With that model tracetrim lost no
  fact and no gate, but saved no money: 1.11 times complete outputs per run on the ordinary tasks, where on the same
  tasks `gpt-5.6-terra` cost 0.85 times. On those tasks most of that model's cost is output, which trimming does not touch.
- **LangGraph with MCP tools.** `langchain-mcp-adapters` gives the result of an MCP tool as a list of text blocks
  (`[{"type": "text", "text": ...}]`); until 1.5 `TraceTrim` trimmed only text written as a plain string, so these
  results passed whole and were not recorded. A list made only of text blocks now counts as text (joined, as the MCP
  proxy joins the text parts of a result) and goes back as a list of one text block. A list with any other block (an
  image, a file) still passes untouched.
- **`notice="json"`** (`AutoTrim`, and so `TraceTrim`; `Engine(notice=...)`; `"notice": "json"` in a config): when
  a trimmed result is a JSON object, the notice goes inside it as its last key,
  `"[trimmed]": {"call_id": ..., "hidden": [...], "text_preview": ...}`, so that the result stays valid JSON; any
  other result keeps the line. The default, `"line"`, is the form of 1.5. Why: integrations that send a JSON object
  to Gemini as a structured function response and any other text as an escaped string (`langchain-google-genai`,
  `langchain-google-vertexai`, the adapter of the study) sent a trimmed result the expensive way. On the 20 runs of
  arm T of protocol v5b, Gemini counted the trimmed results at +39.5% over the complete ones with the line, -7.3%
  with the notice inside (`experiments/v5/format_count.py`, Vertex AI's free token count). Gemini CLI and Google's
  ADK send MCP results as text and are not affected. With the option on, the texts the model reads about the notice
  (the skill's expand part, the description of `expand`, the error for an unknown call_id) describe that form
  (`engine.for_notice`; the skill's files and `skill.py` are unchanged). **Experimental, not recommended**
  (protocol v5c, rule 4): with `gemini-3.8-flash` it cut the input tokens by 13–15% against the line, but runs on
  ordinary tasks still cost more than complete outputs (1.11 [1.01; 1.24]): on those tasks about 70% of that model's cost is
  output, which trimming does not touch. On the hard tasks it reported every hidden fact, as the line did, and `expand`
  calls with a wrong call_id fell from 0.92 to 0.08 per run.

## 1.5.0

LangGraph, and **one change in what the model receives: text previews on the `[trimmed]` line, on by default**
(*Changed behaviour*, below). With `text_preview=0` the model receives what it received in 1.4.0. Archived on Zenodo
with the paper, version 4: DOI 10.5281/zenodo.24516562.

- **The paper, version 4** (DOI 10.5281/zenodo.24516537) adds two parts to Study 4, scored by scripts under frozen protocols.
  Part D runs the stress test with an agent of another model family, `gemini-3.8-flash`: nothing was lost (100% of
  the hidden facts in every arm); it called `expand` in every run, also with skill version 1; the
  price was more turns, and the projection cost 1.67 times the complete outputs per run. Part E measures the text
  previews below.

- **LangGraph.** `tracetrim.langgraph.TraceTrim` puts automatic mode around LangGraph's `ToolNode`
  (`wrap_tool_call`, `awrap_tool_call`): `expand` and `tracetrim_done` as LangChain tools, one run per
  `thread_id`, closings that wait for the calls of their conversation, `close`/`flush` from code, and
  `idle_seconds` for conversations resumed later (or never: idle ones are closed in the background and forgotten). Extra `langgraph`. Guide: `docs/langgraph.md`; a graph that runs
  with no model: `examples/langgraph_agent.py`. Checked end to end with `gemini-3.8-flash` in a real graph
  (`experiments/langgraph_gemini.py`).
- **Text previews.** The `[trimmed]` line also shows, after ` · text, first characters: `, the start of the hidden
  free-text fields (descriptions, memos, notes), cut after the last whole word within CHARS characters, with `…` when
  there is more; at most 3 distinct starts per field and 5 fields per result. Set with `proxy --text-preview
  CHARS`, `AutoTrim(text_preview=CHARS)` (and so `TraceTrim`), or `"text_preview": CHARS` in a config (`--config`
  only: in automatic mode the option decides); 0 turns them off.
  - **Words, not markup.** HTML and markdown are removed and whitespace collapsed wherever they appear, before the
    cut. A text longer than 500 readable characters is a document (an extracted page, a transcript) and is shown by
    its size, `2 long texts (up to 2389 characters)`, because its first words are often a cookie banner, a menu or
    a greeting. On the real traces of the studies, descriptions, snippets and notes stay under the limit;
    extracted pages and transcripts go over it.
  - **Never at the cost of the saving.** The previews come after the choice between the trimmed and the whole
    result, and may spend at most three quarters of the tokens the cut saves on that result (whole fields, in
    order; the rest counted as `+n more fields`). A result goes on whole exactly when it did in 1.4, and keeps at
    least a quarter of its saving. In protocol v3e the previews used at most 0.55 of it (median 0.30), so the
    bound leaves them as they were tested.
  - **They also feed learning:** a field whose preview the model quotes counts as used, and the next relearning
    keeps it.

- **Fields kept by hand, off unless asked for.** `proxy --keep-field TOOL FIELD` (repeatable),
  `AutoTrim(keep_fields={TOOL: [FIELD, ...]})` (and so `TraceTrim`), or `"keep_fields"` in a config: those fields
  are never hidden, whatever learning finds. For a field that matters to the process even when the agent rarely uses
  it, such as an invoice memo: in Study 4 an agent that did not see such a field sometimes said it was not there.
  - TOOL as the report names it (with several servers, `server__tool`); FIELD as `expand` takes it, the full path
    (`data[].memo`, an index meaning every element), or a group (`data[].metadata`) for every field under it that
    learning saw. An entry that matches nothing is named in a warning, instead of being ignored.
  - Learning goes on as before and the projection file stays as learned; requests for a field kept by hand stop
    counting against its tool, as for a promoted field. The learned config records the fields, so `proxy --config`
    and `tracetrim apply` serve the same (a version before 1.5 ignores the key). In automatic mode the option
    decides: without it, what learning keeps is served again (by then perhaps the field too, if the agent used it
    while it was visible).

### Changed behaviour

- **Text previews are on by default, at 40 characters.** Protocol v3e (`protocol-v3e.md`, preregistered; agent
  `gpt-5.6-terra`, skill version 2, 92 runs, none missing) compared the default of 1.4 with the same policy plus
  40-character previews. On the hard tasks of Study 4 the hidden facts reported rose from 91.3% to 99.5% (+0.083,
  95% interval [+0.046; +0.123]), better in 9 tasks of 12 and worse in none; the cost was 0.92 times on those tasks
  and 1.00 on ordinary ones, with the same gates passed (10 of 10). The preview did not replace `expand`: no fact
  was reported from a preview alone; seeing that a field held something relevant, the agent expanded it. The rule
  decided before the runs (previews on if the hidden facts improved, the ordinary cost stayed within 1.10 and the
  gates were not fewer) held in all three parts. Limits: in those tasks the fact sits at the start of the text; one
  agent model. The rules above on words, documents and the share of the saving came after the runs: replayed on
  the 1,337 results of v3e with the frozen policy, the current library produces exactly what the agent received, in
  both arms (`experiments/v3e/replay.py`, `results/v3e/replay.json`).
  - What they cost where nothing is tested: replayed with `tracetrim compare` on the public traces of Study 1, the
    previews add 0.7%, 7.1% and 1.9% to the tool-output tokens served on three agents, with the same fields hidden
    and the same misses (`experiments/v3e/compare_previews.py`, `results/v3e/compare_previews.json`).
  - A config written before 1.5 has no `text_preview` key: it gets the default, 40.
  - `proxy --text-preview 0`, `AutoTrim(text_preview=0)` and `"text_preview": 0` restore the line of 1.4.
  - `tracetrim compare` replays with the previews too; `--a text_preview=0` (or `--b`) gives the replay of 1.4.
- A field name on the `[trimmed]` line that holds a control character, a line separator or a lone surrogate is
  written escaped (`\u000a`): a key could otherwise open a line of its own that reads as another `[trimmed]` line.

## 1.4.0

Answer quality, measured, and a skill text that acts on what was found. **What the model receives changes in one
place: the text of the skill and of `expand` (version 2, below).** With the other default options it receives
what it received in 1.3.1; the numbers, figures and results files of Studies 1–3 regenerate identical. Archived
on Zenodo with the paper, version 3: DOI 10.5281/zenodo.24446750.

- **The paper, version 3** (*Agents Read More Than They Use: Learning Tool-Output Projections from Execution
  Traces with tracetrim, from Cost to Answer Quality*, DOI 10.5281/zenodo.24446740) adds Study 4: answer quality on tasks
  held out from development, judged blind under three frozen protocols, on synthetic worlds that are released.
  On new ordinary tasks the prudent projection kept the quality of the answers (+0.05 on a 0–4 scale, 95%
  interval [−0.01; +0.13], at a ceiling). A stress test, with tasks built to need exactly the fields it removes,
  found the weak point: the agent reported 83.75% of those facts against 100% with complete outputs, and when a
  free-text field it had not recovered held the fact, it mostly declared the fact absent.

### Changed behaviour

- **Skill version 2, the default.** The skill and the description of `expand` add one rule: before stating that
  information is missing or unknown, check whether a hidden field could hold it, and expand it first. In Study 4,
  Part C, it raised the hidden facts reported from 85.1% to 92.3% (+0.072, 95% interval [+0.003; +0.144]) at the
  same cost (1.00 times on those tasks, 0.94 on ordinary ones). `proxy --skill-version 1`,
  `tracetrim skill --skill-version 1` and `AutoTrim(skill_version="1")` restore the text of 1.3; a text is never
  served under another version's number.
- The pause after an answer (`answered_runs_followed_by_calls`) is measured from the reply to `tracetrim_done` to
  the arrival of the next call, as the agent sees it; a call received before the reply is not counted. Until 1.3
  it ran from the closing to the call's result, which counted the relearning the agent waited for.
- A report reads one moment of the work directory (the runs it lists, with their savings, counters and evidence):
  what is recorded while it is computed is in the next one.
- `tracetrim promotions --revert/--restore` on a work directory that a running proxy or `AutoTrim` holds saves the
  change and leaves the relearning to that process, at its next closing; with no process on it, it relearns at
  once, as before. It waits for another command on the same directory.
- `Learner.done` no longer relearns: `Engine.close`, `AutoTrim.done` and the proxy do.
- A closing writes its files through a journal in every mode (until 1.3 only with `--isolate-sessions`). A closing
  that meets a disk error before its journal (the evidence, the lock, the scan of the traces, the journal itself)
  fails as a whole and stays open for the retry: `AutoTrim.done` tries it again at once, and if it still raises,
  call it again with the same answer; the agent retries `tracetrim_done`. Where no one retries, at shutdown and
  when the pause closes a run, the closing is tried again at once and, if the evidence still cannot be read, kept
  without it, as until 1.3.
- A trace the disk cannot read (an I/O or permission error) stops the relearning with that error, to be tried
  again at the next closing; until 1.3 it was set aside as corrupt. A trace whose content is not valid is still
  set aside.
- The work directory takes file locks (`flock` and POSIX `lockf`; `msvcrt` on Windows): on a file system without
  them, neither the proxy nor `AutoTrim` starts, and they say so.
- `AutoTrim.offered` raises on an error reading `tools.json`, instead of treating it as empty.
- A work directory of 1.4 stopped with a journal still pending does not open with 1.3.1: open it once with 1.4
  before going back.

### Added

- **`proxy --background-relearn`** (`--auto`, off by default): the reply to `tracetrim_done` no longer waits for
  relearning. The proxy records the run, replies `Recorded.`, and relearns in a thread, never on its event loop.
  A request that arrives meanwhile (a tool call, an `expand`, another closing, a tool listing) waits for it and is
  served with the new policy; a call already on its way to the upstream is recorded first. With one agent at a
  time, what the model receives and what the proxy learns are those of the mode without the option, file for
  file. Through the proxy, on the public traces, the reply took under 0.02 s at 20, 100 and 200 runs (median of
  three), against up to 26 s without the option (`experiments/closing_cost.py --reply`, `results/v1/closing_reply.json`).
- **`tracetrim compare ... --html FILE`**: the comparison as one offline page in the five languages of the report,
  with the same numbers as `--json`, which gains `warning_details`. The page never replaces an input trace.

### Fixed

- **A stopped process or a single disk error no longer loses or mixes up learning.** A process stopped at any
  point of a closing leaves all of its files or none, and the next start relearns what no report covers yet; a
  relearning's decisions and a late `expand` are written through the journal as well, once and in full; a write
  after an interrupted publication finishes it first and never writes over the evidence it brings back. A trace
  written by 1.3 before its state is taken into the state, once.
- **`tracetrim promotions` and a running proxy no longer write over each other's evidence**: every change to
  `evidence.json` is made under a lock that both take. A change saved by an interrupted command, or left by
  `tracetrim promotions` of 1.3 and not yet in the config, is applied at the next start, by the next relearning or
  when the command is repeated.
- A retry of `tracetrim_done` after a failure is confirmed only once the report and the policy cover its run; a
  closing whose request is cancelled keeps the next one waiting until its relearning ends; a closing by
  inactivity never fails the call that follows, and a single disk error never leaves its run open for the next
  task to join; a run open at shutdown is kept even if the relearning fails.
- An engine stops trimming when the relearned config no longer trims.
- Files of the work directory are read, not checked first: on Python 3.14 a single disk error made them look
  missing. A read error of the saved policy at start, or of `savings.json`, is raised instead of starting again
  from nothing; a failed scan of the traces never passes for an empty directory.
- Trace records end at a newline only (an answer holding U+2028 was set aside); a trace without its answer, or with
  a line that is not an event, is not counted as a complete run.
- The projection file is written atomically, like the other products of the report.

Developed by the main session (Claude Code) and reviewed in repeated rounds by Astra (Codex, GPT-6.2 Astra) and
by independent reviewer agents. Every blocking problem they raised was fixed with a regression test; the limits
that remain are in `docs/adaptive.md`. Tested on Python 3.13 and on a real Python 3.14.

## 1.3.1

Faster closings. **Nothing changes in what the model receives, in the report, in the configs or in when a new
policy takes effect.** The paper and every measure are unchanged. Archived on Zenodo: DOI 10.5281/zenodo.24406362,
the version to cite (it holds every change since 1.1.0; the paper and the dataset are those of 1.1.0).

- **Leave-one-out from per-run counts.** At every closing in automatic mode, the report learned a projection for
  each held-out run from all the others, so the cost grew with the square of the history. It now reads each
  trace once, counts how many runs support each field, and gets every held-out projection by taking one run's
  share away; the projections are the ones `projection.learn` gives (`tests/test_auto.py`,
  `tests/test_report.py`). On copies of the public runs, a closing at 100 runs went from 15.4 to 5.1 s on the
  billing case and from 36.4 to 14.9 s on the CI case; at 200 runs, from 116 to 31 s
  (`experiments/closing_cost.py`, `results/v1/closing_cost*.json`).

Developed by Astra under the coordination of the main session.

## 1.3.0

A new command. **Nothing changes in what the model receives, in the report or in the configs.** The paper and
every measure are unchanged. Not archived on Zenodo: the archive of 1.1.0 (DOI 10.5281/zenodo.24263018) stays
the version to cite.

- **`tracetrim compare TRACES... --a SETTINGS --b SETTINGS [--json]`** evaluates two trimming configurations
  offline on the same recorded runs, each run with the projection learned from the others (leave-one-out).
  Settings: `protect_ids`, `learning`, `keep_positions`, `unseen`, `compact`. Per tool and in total it shows the
  tokens served, `[trimmed]` lines included, the calls where a field the agent reused would be hidden (by
  name), the calls served whole because cheaper, and examples of divergence. Used fields are judged with the
  rules of 1.1 for both sides; `expand` requests are counted only as recorded in the files given, since a
  replay cannot tell whether the model would have asked for a field. JSON output: `tracetrim/compare@1`. On
  the public billing case, `protect_ids=record` serves 12.4% fewer tokens than `all` (73,942 to 64,764) with
  the same 9 calls of 84 missing a reused field.

Developed by Astra under the coordination of the main session (`tests/test_compare.py`).

## 1.2.0

Sessions of the HTTP proxy. **With the default options, what the model receives does not change**; the proxy
only warns when a run mixes sessions. The paper and every measure are unchanged: their numbers, figures and
results files regenerate identical. Not archived on Zenodo: the archive of 1.1.0 (DOI 10.5281/zenodo.24263018)
stays the version to cite.

- **Diagnostics.** In automatic mode over HTTP, several clients can share one proxy, and up to 1.1.5 their calls
  could land in one run, closed by one client's answer: learning then read the calls of one conversation against
  the answer of another. When a closed run contains calls from more than one identifiable session, the proxy now
  says so on stderr (even with `--quiet`), and the report counts the runs affected and the sessions in them. A
  connection without a transport session id counts only from its second call, so clients of the protocol without
  sessions (2026-07-28), where every request is a new connection, raise no false warning.
- **`--isolate-sessions`** (`proxy --http --auto`, off by default, **experimental**: not yet checked on a real
  host). Each identifiable transport session records and closes its own run, with its own events, counts and
  recoverable tool results (`expand` answers only the session that owns the result); the learned policy stays
  shared. Isolated runs also close when idle with no new request, and on shutdown. Requests without a transport
  session id share one separate context, with one warning per process. `AutoTrim` is unchanged: in function
  calling the calling program sets the runs.

Developed by Astra under the coordination of the main session (`tests/test_isolated_runs.py`,
`tests/test_session_warning.py`, `tests/test_clientlog.py`).

## 1.1.5

A fix to the proxy, and a faster report. **What the model receives changes only where an upstream lists its
tools in pages**: the tools after the first page are now offered too. The paper and every measure are unchanged.
Not archived on Zenodo: the archive of 1.1.0 (DOI 10.5281/zenodo.24263018) stays the version to cite.

- **The whole tool catalogue of every upstream.** The proxy asked each MCP server for one page of tools: a
  server that lists them in pages (`nextCursor`) lost every tool after the first, which the client never saw
  and could not call ("unknown tool"). Every page is now read, a cursor seen twice ends the listing, and the
  servers are asked together; the exposed names follow the servers file, whichever server answers first
  (`tests/test_catalog.py`, with a paging server in `tests/fixtures/paged_server.py`).
- **The report learns each held-out projection once.** To name the fields the aggressive projection missed,
  `report.compute` learned every leave-one-out projection a second time; it now reads them from the
  leave-one-out measure, which already holds them (`Row.missed_fields`). Same report, field by field, on the
  recorded runs; on runs A1–A8 of the billing and CI cases, 19% and 11% less CPU for `report.compute`, so for
  every closing in automatic mode.

Both from the independent technical review.

## 1.1.4

Fixes only. **Nothing changes in what the model receives.** The config, the report and the measure of rows now
follow the settings the engine serves with. The paper and every measure are unchanged: their numbers, figures
and results files regenerate identical. Not archived on Zenodo: the archive of 1.1.0 (DOI
10.5281/zenodo.24263018) stays the version to cite.

- **The config written in automatic mode records what the engine serves.** `AutoTrim(keep_positions=False)` and
  `--no-keep-positions` reached the engine but not the learner: `report.config.json` said nothing of them, so the
  same config read back (`proxy --config`, `tracetrim apply`) kept the positions the engine dropped, and the
  report measured with them. The same held for `compact=False` (`--no-compact`): the config always said
  `"compact": true`. The config now writes `compact` as served and `"keep_positions": false` when it is off (at
  the defaults the file is the one 1.1.3 writes); the report's leave-one-out measure and the measure of
  promotions follow both, and `tracetrim promotions` relearns with them.
- **Rows and fields agree on reuse.** The report measured the list elements an agent reuses with the rules of
  1.0 while fields followed those of learning: a negative number (`-847`) or a long text quoted in part made a
  field used and its row not reused. One test of reuse, `usage.written_after`, now serves both, and the report
  (automatic mode and `tracetrim report`) passes the rules of learning to `lists.element_usage`. Without them,
  `element_usage` keeps the historical rules, those of the studies and of `docs/rows.md`.

Both found by the second pass of the independent technical review (`tests/test_positions.py`,
`tests/test_lists.py`).

## 1.1.3

The fix of 1.1.2, with TOON too. **What the model receives changes only with `--structural toon`** (*Changed
behaviour*, below); with the default options nothing changes. The paper and every measure are unchanged: the
studies encode TOON as before, and the structural arm of the replay counts the same tokens on all four cases.
Not archived on Zenodo: the archive of 1.1.0 (DOI 10.5281/zenodo.24263018) stays the version to cite.

### Changed behaviour

- **With TOON, a list element keeps its place.** Before the encoding, `structural.clean()` dropped the empty and
  null elements of every list, the `{}` that 1.1.2 leaves in place of an element with no field included: the
  rows the model read shifted again, while `expand` reads the original, so `items[0].memo` could bring back
  another record's memo. At run time an empty element is now written as a bare `-` and a null one as `- null`,
  nested lists too; a list with nothing left still goes away. A list holding an empty element is written as a
  list, not as a table, and outputs sent whole keep their null elements as well. `--no-keep-positions` (or
  `"keep_positions": false`) restores 1.1.2 and earlier for TOON too. Found by the second pass of the independent
  technical review (`tests/test_positions.py`).

## 1.1.2

A fix to `expand`. **What the model receives changes only where a list element is left with no field** (*Changed
behaviour*, below; `--no-keep-positions` restores 1.1.1); everything else listed in STABILITY.md holds. The paper and
every measure are unchanged: the studies and the experiments measure without it, and their results regenerate
identical. Not archived on Zenodo: the archive of 1.1.0 (DOI 10.5281/zenodo.24263018) stays the version to cite.

### Changed behaviour

- **A list element left with no field keeps its place**, as an empty object (`{}`; `[]` for a list, `null` for a
  value), as long as something else in the list is left. Up to 1.1.1 the element was dropped, so the positions
  after it shifted, while `expand` reads positions on the original list: `items[1].memo`, asked for the second
  record the model saw, could bring back the memo of another record, with no error. Nested lists too
  (`orders[1].lines[2].note`). A list with nothing left still goes away. On the study's recorded runs, served
  as at run time and with each run left out of learning, it happens in 8 of the 222 calls to a trimmed tool in
  the literature case (the `affiliations` of an author) and in none of the other two cases. To restore 1.1.1:
  `--no-keep-positions` on the proxy, `"keep_positions": false` in a config,
  `AutoTrim(keep_positions=False)` or `Engine(keep_positions=False)`. The report measures what run time serves.
  Found by an independent technical review (`tests/test_positions.py`).

## 1.1.1

Fixes only. **Nothing changes in what the model receives.** Not archived on Zenodo: the archive of 1.1.0
(DOI 10.5281/zenodo.24263018) stays the version to cite.

- Report: the table of values no tool returned, and the list of tools never called, sat outside the box that
  scrolls, and the values stayed on one line: with ten identifiers the whole page grew wider than the window.
  Both tables now scroll inside their card, and the values wrap (`tests/test_review_11.py`).
- Report, Italian: "esecuzione" everywhere, where seven texts still said "run".
- The proxy's log line for a single value of the answer that no tool returned is in the singular ("1 value … appears").

## 1.1.0

A check on the answer, and an option to remove more. **With the default options, what the model receives
changes only where learning missed a field the agent used** (*Changed behaviour*, below; `--learning 1.0`
restores 1.0); everything else listed in STABILITY.md holds. Measured offline on the recorded runs, and the option
live under `protocol-v11.md`: [docs/measures-v1.md](https://github.com/alepom/tracetrim/blob/master/docs/measures-v1.md).
The paper is unchanged.

- **Values of the answer that no tool returned** (`tracetrim.grounding`). At every closing, the numbers of three
  digits or more and the codes containing them that the answer cites are searched in every tool output of the
  run, as the tool returned it (amounts in minor units, dates from timestamps and grouped numbers included), and
  in the agent's arguments; a rounding of a value (`1.600` for 1612) and, written as a percentage, a value times
  100 count as found; years, so any 4-digit number from 1900 to 2099, are not checked. The proxy logs those it
  does not find; the report has a new
  section, with the runs and the values, and `report.json` a new key, `grounding`. When a value appears only in
  runs whose results were filtered, and never where nothing was, a MANUAL suggestion asks to read those
  answers: an agent that no longer sees a field can make one up. On the study's recorded runs it flags the
  identifiers made up in Study 1, and no value elsewhere. It does not see a true value given to the wrong item.
  `tracetrim report` has the section too.
- **`--protect-ids record`** (proxy with `--auto`, `learn`, `measure`, `report`; `AutoTrim(protect_ids="record")`;
  `learn(protect_ids="record")`), off by default. Ids and links are kept whatever the usage only when they belong
  to the record itself (`results[].id`, `items[].url`, and `data.id` when one object wraps the record); names and
  titles at any depth; nested ids and links
  (`results[].concepts[].id`, `data[].refunds.url`) only if the agent was seen to use them. On the study's
  traces: 10.1 more points of tool-output tokens removed on the literature scan, 12.6 on the CI-failure report, 5.9 on
  billing, with no extra miss. Live, under `protocol-v11.md` (30 runs, frozen before the first): +6.6 points on
  the literature scan, +10.6 on the CI-failure report, +5.9 on billing, against the rule of 1.0, with the same
  gates, no value made up, and answers that read the same; cost per run −2.8%, −19.3% and −4.4%. A candidate
  for the default in a later minor release; off by default in 1.1. The default, `all`, is the rule since 0.2; in automatic mode
  the config records `protect_ids` only when it is not the default.
- **The report in five languages**: English, Italian, Spanish, French and Simplified Chinese, chosen from a menu
  (by default the browser's, when the report has it). The suggestions in `report.json` carry the three new
  languages as new keys (`es`, `fr`, `zh`); the texts in the other languages live in `tracetrim.i18n`, and a test
  fails if any is missing.
- **The report, redesigned** (its layout is not part of STABILITY.md; its text, sections and `report.json` are
  unchanged): a sticky bar with the language and a light/dark/automatic theme, navigation by section, the saving
  with its split and the state of automatic mode at the top, suggestions as cards with their counts by level and
  long lists folded, the runtime config folded with a copy button, tables that scroll inside their card instead of
  widening the page. Still one file, with nothing loaded from the network.
- **The live report updates in place.** Served by the proxy over HTTP, the page no longer reloads every 10
  seconds: it asks `/report/stamp` (same token) whether the report changed, and swaps the content when it did,
  keeping scroll position, open sections, language and theme. A "live" mark in the bar; paused while the tab is
  hidden, slower after a failure.
- `tracetrim --version`.

### Changed behaviour

What the model receives can change with these, so each is listed here and `--learning 1.0` (proxy with
`--auto`, `learn`, `measure`, `report`; `AutoTrim(learning="1.0")`) restores the rules of 1.0 for the rest of
1.x. All of them make learning keep a field it was missing, or measure what run time deploys. The studies'
scripts keep the rules of 1.0, so the paper's numbers do not move.

- **Negative numbers are found.** Usage detection read text without the minus sign and looked for numbers with
  it: a negative value the agent wrote was never seen as used, and the prudent projection could remove it.
- **A long text quoted in part counts as used** when any of its pieces is written for the first time after the
  call. Until 1.0 one piece already present before (in the user's request, as search snippets often are)
  cancelled all the others.
- **The report measures as run time writes**: compact JSON, empty containers kept. Until 1.0 it measured with
  the spaces of `json.dumps`, so on outputs already compact the saving came out negative (the page showed
  "−-49%") and a tool could stay untrimmed for it. With `--no-compact` it measures without compact JSON.

### Fixed (an independent review of all the code, before this release)

Each with a test in `tests/test_review_11.py`, `tests/test_coverage_11.py`.

- **Proxy**: over HTTP with a token, an unauthorised request crashed the handler instead of getting 401 (a
  regression of this release's live report, never published); a tool text with a line starting like
  `[trimmed]` raised an error in the log after the tool had run; a new policy could be installed by the
  learning thread while a call was being trimmed, mixing old and new; SIGTERM left upstream servers still
  starting running; `/report` refused `--allowed-host name:*`.
- **Automatic mode**: a failure after a run's trace was written (the evidence, the disk) left `complete_runs`
  behind for good and moved the run's sizes to the next run; a trace or a config written in place by 0.3.5 and
  cut short stopped every later relearning (it is now set aside as `.corrupt`); an `expand` made after a
  closing was counted in the next run, so one task could look like two for the switch-off and promotions;
  turns numbered from 1 made every call look as if it could have been made earlier.
- **The check on the answer**: values rounded to their decimals (`29,46` for 29.456, `4.57%` for 0.04567),
  rounded millions and negative numbers were reported as unsupported.
- **Report**: `"error": null` counted as an error; with no tool output the page showed −100% and suggested
  re-serialising; `-o report.json` overwrote the page with the JSON (now refused).
- **Traces**: a JSONL `output` written as a JSON object stopped the reading; an OpenAI Playground export of an
  agent with function tools (`function_call`, `function_call_output`) loaded with no call.
- **Projection**: an identifier in a list of lists (`ids[][]`) was not recognised.
- **`tracetrim init`**: a tracetrim entry started through a launcher (`uvx tracetrim proxy`, `cmd /c tracetrim
  proxy`, `python …/tracetrim proxy`) was wrapped in a second one; a relative `--servers` or `--auto` in an
  existing entry was resolved from init's directory (now refused, with what to do); if the host's file could not
  be written, the servers file had already been rewritten (now the backup comes first and the servers file goes
  back); stopping the check with Ctrl-C hid the backup and the undo command (the summary now comes before the
  check); a URL ending in `/sse` with no `type` was moved although the host may use SSE for it (now it stays);
  the check of a server that signs in with OAuth started a hidden browser login and failed after two minutes
  (now skipped, with what to run); `"env": []`, `"args": false` stopped the whole run instead of leaving that
  server in the host.
- **OAuth**: two proxies refreshing the same token at once could collide on the temporary file.
- The work directory of 0.6.0 that `tests/test_stability.py` reads had its `traces/` left out of git by
  `.gitignore`, so on a clean checkout that test failed. The fixture's traces are now in the repository.
- Measures, scripts and results of the analysis behind this release: `docs/measures-v1.md`,
  `experiments/remaining.py`, `remaining_detail.py`, `identifiers.py`, `grounding.py`, `results/v1/`. Where the
  saving is not: the JSON format (a columnar encoding saves at most 5% more; TOON is larger than compact JSON on
  these payloads) and the rows (`docs/rows.md`).

## 1.0.0

The first stable release: from here on, what [STABILITY.md](https://github.com/alepom/tracetrim/blob/master/STABILITY.md)
lists does not break within 1.x. It comes with version 2 of the paper. **Nothing changes in what the model receives.**

- **`tracetrim init --write` starts the new entry once** and says whether it answers: as the host will start it, with
  its references resolved from init's own environment; it asks for the tools and calls none. It reports the time and
  the tools; when the entry does not answer within 120 seconds it says so, names the variables it could not pass and
  gives the undo command, with a non-zero exit. `--no-check` skips it. Found on Windows, where the first start right
  after installing exceeded the 30 seconds Claude Code waits for a server.
- **Hosts checked** ([docs/hosts.md](https://github.com/alepom/tracetrim/blob/master/docs/hosts.md)): VS Code
  (Copilot Chat, agent mode) and Claude Code on Windows join the OpenAI Playground and Claude Code on Linux, all with
  an entry written by `init` where the host has a file.
- **The paper, version 2**, subtitled *and When They Pay Off*
  ([DOI 10.5281/zenodo.24189959](https://doi.org/10.5281/zenodo.24189959)): Study 3 (the measures of
  `protocol-v04.md` and `protocol-v04-e3.md`), an offline comparison with a minifier and a static filter fixed in
  advance (`docs/baselines.md`, `experiments/baselines.py`), post-hoc audits of Study 3's answers
  (`experiments/audit_v04.py`), definitions, a comparison with related work, and a table of what can be checked
  independently. Every number is generated from `results/` (`experiments/paper_numbers.py`).
- **The dataset** gains `study3/`: the runs of Study 3 on the simulated servers in full, derived records for the
  search-data cases (`experiments/export_data.py`). No amount spent is published, in the dataset or anywhere.
- `docs/measures-v04.md` and `docs/definitions.md` corrected where they did not match the results files;
  `protocol-v04.md` records, as deviation 6, the billing audit run after the results.

## 0.7.0

The release before 1.0: what is promised not to break, written down and held by tests, and the fixes of
an independent review of everything added since 0.4.0. **Nothing changes in what the model receives.**

- **[STABILITY.md](https://github.com/alepom/tracetrim/blob/master/STABILITY.md)**: what stays stable from
  1.0 on (what the model receives, the command line, the Python API, the files and their formats), how a
  change of behaviour is announced, and how deprecations work. `tests/test_stability.py` holds it, with a
  work directory written by 0.6.0 that every later version must read and go on learning from.
- `state.json` names its format (`tracetrim/state@1`), like every other file of the work directory; a
  state without it loads the same.
- The README is reordered for a first reader.
- **Fixed, `tracetrim init`** (each defect reproduced, each now a test):
  - an existing tracetrim entry in the host showed the values of its other fields (`auth`, `envFile`,
    `cwd`, ...) in the dry run; now only what `init` itself writes is shown;
  - the mask is ASCII (`****`): on a terminal that could not print the old one, `--write` wrote the files
    and then failed without naming the backup;
  - refused now: a servers file holding more than `mcpServers` (it lost the rest), servers left on disk by
    an earlier `init` that was undone (they came back; `--force` keeps them), a `.claude.json` given with
    `--file`, `--http` outside 1–65535 (`--http 0` rewrote the host);
  - a tracetrim proxy entry in any form (`--servers=`, `python -m tracetrim.cli`, without `--servers`) is
    never wrapped in a second one;
  - the git check looks at the servers file actually written;
  - on Windows, values that the proxy's expansion would change keep the server in the host;
  - a host or servers file saved while `init` runs stops everything; `--undo --force` works with an
    unreadable note; a field set to `null` leaves that server in the host instead of stopping the run;
  - temporary files get random names and are created exclusively, never through a link.
- **Fixed, elsewhere**:
  - `--log-client` writes only the names of the capabilities a client declares, never their values
    (`experimental` and the extensions are free-form);
  - tool definitions: Gemini's groups of functions count as the functions they hold, provider built-ins
    weigh but are never named as unused, `tracetrim report --tools` counts only runs that end with an
    answer; the `unused_tools` action lists `{name, tokens}` objects;
  - a `savings.json` of another shape never stops a closing; no `run-0000` from an `expand` before any
    call; a tool output given to `AutoTrim` as bytes is read as UTF-8 text.

## 0.6.0

What tool definitions weigh, measured and reported. **Nothing changes in what the model receives**: tool
lists, outputs and `expand` are those of 0.5, and tracetrim hides no tool.

- **What tool definitions weigh.** The model receives the definition of every listed tool on every
  turn. The report now has a section on them: tokens of the definitions per turn, tools offered,
  tools called in at least one complete run, and tools never called with their weight. The proxy in
  automatic mode records the list it publishes (`WORKDIR/tools.json`); with function calling, pass
  yours with `tt.offered(tools)`; `tracetrim report --tools FILE` for saved traces. The weight per run
  is not estimated: tracetrim does not see the model's turns.
- **A manual suggestion on tools never called**, when there are at least `min_runs` complete runs and
  those tools weigh at least half of the definitions and at least 5,000 tokens per turn: it names
  them, heaviest first, and proposes disabling them in the host or using native tool search where
  there is one (Claude Code, OpenAI Responses API). Never called is not never needed: tracetrim hides
  no tool by itself.
- **[docs/definitions.md](https://github.com/alepom/tracetrim/blob/master/docs/definitions.md)**: the
  measure behind it, on the 138 recorded runs of the v0.4 measures. On the tool sets those agents had,
  definitions were 0.2% to 8.5% of a run's cost (medians per case and model), mostly billed as cached; with a whole 79-tool
  server enabled (a counterfactual), hiding the unused tools would save about 9–20% of a run's cost, and
  a few extra turns would cancel it. Why tracetrim measures and does not hide.
- `docs/hosts.md`: which hosts hide tool definitions by themselves.

## 0.5.0

Easier to put tracetrim in front of the servers you already use. **Nothing changes in what the model
receives**: the engine, the proxy, learning and the skill are untouched.

- **`tracetrim init`.** Reads the MCP configuration of a host (`--host claude-desktop`, `claude-code`,
  `cursor`, `vscode`, or any file with `--file`) and puts tracetrim in front of its servers. Without
  `--write` it is a dry run: it shows which servers go behind tracetrim, which stay in the host and why,
  the host's new entry and the servers file. With `--write` it makes a backup next to the host's file,
  moves the servers to `WORKDIR/servers.json` (mode `0600`) and leaves one `tracetrim` entry in their
  place, with the absolute path of the executable. `tracetrim init --undo BACKUP` restores the file byte
  for byte, and refuses when it changed since. Running `init` again wraps nothing twice and duplicates
  no server. `--http PORT` prints the steps for a host that reaches tracetrim over HTTP, without
  rewriting it.
- **Keys are never shown.** No value of the host's file is printed, in a dry run or in an error: not of
  `env` or `headers`, not an argument, not the path or the query of a URL.
- **References stay references.** `${VAR}` and `${VAR:-default}` (Claude Code) and `${env:NAME}` (Cursor,
  VS Code) are still resolved by the host, which passes them to tracetrim; `servers.json` uses
  `${NAME}`. A server tracetrim cannot start exactly as the host did (a field it does not read, SSE,
  `${input:…}`, `${workspaceFolder}`, …) stays in the host, untouched.
- **One work directory per project**: `~/.tracetrim/HOST` for the user's file,
  `~/.tracetrim/HOST/FOLDER-HASH` for a project's. `init` refuses to write `servers.json` inside a git
  repository that does not ignore it (`--force` to do it anyway). Claude Code's `~/.claude.json` is never
  opened: for the user scope `init` prints the `claude mcp` commands.
- **[docs/hosts.md](https://github.com/alepom/tracetrim/blob/master/docs/hosts.md)**: the format of each
  host with its source, and a table of what was verified host by host (connection, tools,
  `tracetrim_done`, the skill, `expand`), with how to verify a host yourself using `--log-client`. The
  README's short way starts from `tracetrim init`.
- **Hosts checked**: the OpenAI Playground does not ask for the skill; in Claude Code (2.1.322) the model
  reads it as an MCP resource, and an entry written by `init` starts and closes its run with `tracetrim_done`.

## 0.4.1

Clearer reports and diagnostics. **Nothing changes in what the model receives**: the same calls give the
same text and the same traces as 0.4.0, which a test checks with the new counts on and off.

- **Where the saving comes from.** Every call is counted three times with the same tokenizer
  (`o200k_base`): the output as the tool sent it, the same output as tracetrim writes it with nothing
  removed, and what the model receives, the `[trimmed]` line included. The saving is the sum of two
  parts, exactly: *re-serialisation* (compact JSON, nothing removed) and *fields* (what the projection
  removes on top). The proxy's log says both for the run and for the session, as in
  `(-39%: -27% format, -12% fields)`; the report has a section per run and per tool, `report.json` a new
  key `savings`, and the work directory a new file `savings.json`. While learning, the saving from
  fields is zero and the one from re-serialisation is not, and it shows. What `expand` gives back stays
  apart. `Observation.sizes` carries the three counts; `--no-breakdown`, `AutoTrim(breakdown=False)` and
  `Engine(breakdown=False)` turn the count off. `python -m experiments.breakdown_replay TRACES` plays
  recorded runs again and prints the split per run.
- **Runs followed by calls after an answer.** The report now explains its count: it adds up two cases
  tracetrim cannot tell apart, an agent that closed too early and the next task starting within the idle
  pause, whose length it states. On a host where the user opens the next conversation right away it grows
  at every run, and by itself is not a sign of a problem. The counting and the key
  `answered_runs_followed_by_calls` are unchanged; `auto` has a new key `idle_seconds`.
- **Diagnostics of the client: `--log-client FILE`** (off by default). One JSON line per request of the
  client: time, an anonymous id of the session (a salted hash), the method; for `initialize` what the
  client declares (`clientInfo`, `protocolVersion`, `capabilities` with its extensions), for a resource or
  a skill its uri, for a tool call the name of the tool. Never arguments, results, headers or tokens. It
  tells whether a host asked for the tracetrim skill
  ([docs/skill.md](https://github.com/alepom/tracetrim/blob/master/docs/skill.md)). Over stdio and HTTP.
- README and docs no longer call the functions of 0.4 "unreleased".
- `docs/skill.md` records the first host checked with `--log-client`: the OpenAI Playground does not ask
  for the skill, and calls `tracetrim_done` from the tool's description.

## 0.4.0

Developed from 2026-11-11 to 2026-11-12, after the studies of the paper: checked by tests and by the
measures in `docs/measures-v04.md`, which are not part of the paper. Nothing here changes the numbers
of the paper. The version archived on Zenodo, and cited in `CITATION.cff`, is still 0.3.4.

- **The tracetrim skill** ([docs/skill.md](https://github.com/alepom/tracetrim/blob/master/docs/skill.md)).
  The instructions for `tracetrim_done` and `expand` are one versioned text, on two levels: *base*,
  always on, and *strategy* (how to organise tool calls), off unless asked for. The proxy publishes it
  through the MCP Skills extension (`io.modelcontextprotocol/skills`): `skills/list`, `skills/get`, and
  the `SKILL.md` as a resource, with digest and size. `--skill-strategy` adds the strategy, `--no-skill`
  publishes nothing. For function calling, `AutoTrim(strategy=...)` and `AutoTrim.instructions`; for
  hosts that do not load skills, `tracetrim skill` prints the text.
- **One engine.** The MCP proxy and `AutoTrim` are now adapters over `tracetrim.engine`, which speaks a
  small contract with no SDK behind it (`tracetrim.contract`: call, result, observation, evidence). The
  contract keeps apart what tracetrim receives from a tool and what it shows the model.
- **Closing a run is robust.** A repeated or retried `tracetrim_done` changes nothing and gets the same
  reply; closings are serialised. The report counts the two cases in which the boundary of a run may be
  wrong: closings refused for lack of an answer, and runs closed by an answer and followed by calls
  within the idle pause.
- **Adaptive learning** ([docs/adaptive.md](https://github.com/alepom/tracetrim/blob/master/docs/adaptive.md)),
  in automatic mode, for the proxy and `AutoTrim` alike:
  - *Evidence from `expand`*, always recorded: per field, the runs in which it was requested by name,
    recovered, reused after recovery, seen in an unfiltered result, used there. A request for
    everything is not a request for each field. `evidence.json`, `evidence/run-*.jsonl`.
  - *Promotion* (`--promote`, `Adaptive(promote=True)`; off by default): a field with enough evidence is
    kept from then on, before the whole tool is switched off. Reasons and runs are kept;
    `tracetrim promotions WORKDIR [--revert | --restore]` is the way back.
  - *Sampling without filter* (`--sample-rate`; off by default): now and then a result that would be
    trimmed is passed whole. The tool runs once; the sequence depends on a seed; a cost limit ties the
    tokens added to those removed.
  - The report has a section on promotions, their effect on tokens, evidence and sampling.
- **Measures that change nothing**, in every report: list elements reused, with the arguments that fix
  the size of a result (rows are never cut), and the number of distinct values of each argument.
- **Persistence.** Files in the work directory are written aside and renamed; a lock protects the state
  shared by tool calls and the learning thread; a closing whose write fails can be tried again.
- **Protocol of the new measures**: `protocol-v04.md`, frozen on 2026-11-11 before any paid run, apart from
  `protocol.md`, which is unchanged. Its estimate comes from `python -m experiments.budget --v04`, its
  preconditions from `python -m experiments.v04_preconditions`. No paid run has been made.
- **Harness of the new measures**: `python -m experiments.run --v04 schedule | next | dry-run DIR`, with the
  stop rules of the protocol and a dry run that spends nothing. The runs are kept as a data set for later
  offline evaluations ([docs/traces-v04.md](https://github.com/alepom/tracetrim/blob/master/docs/traces-v04.md)).
- **First measures of the new functions** ([docs/measures-v04.md](https://github.com/alepom/tracetrim/blob/master/docs/measures-v04.md)):
  100 runs of `gpt-5.6-terra` under `protocol-v04.md`, frozen before the first paid run. Small experiments on
  one model, reported with the hypotheses stated beforehand.
  - *The skill's strategy* (E1, 50 runs): it did not reduce turns, tool calls or cost, and did not override the
    parameter values the prompts prescribe. That model already issues calls together in about three turns out
    of four; the effect on models that do not was not measured. The strategy stays off by default.
  - *Adaptive learning* (E2, 50 runs): a field the agent recovers with `expand` and writes is kept from the
    next run, in 16 cases of 16. Promotion and sampling made no measurable difference: the situations they are
    for did not occur. Both stay off by default.
  - *Trimming*, in the same runs: tool-output tokens down 44% and the cost of a run down 30% and 24% on the two
    cases with trimmed arms, with the gates passed in 5 runs of 5.
- **The strategy on a second model** (E3, `protocol-v04-e3.md`, frozen on 2026-11-12): 38 runs of
  `gemini-3.8-flash`, with simulated tools and with outputs already recorded in place of the search-data
  provider. The two hypotheses on turns failed as stated. On the agent where that model issues one call per
  turn, the median went from 17 turns to 6 with the strategy, at the same completeness; where it already
  groups its calls, little changed. The strategy stays off by default.
  `python -m experiments.run --e3 ...`, `python -m experiments.analyze_v04 --e3`.
- **`expand` takes the position of an element**: `data[0].url` is `data[].url` for the first element only;
  the reply holds the elements asked for, in their order. As evidence an index counts as `[]`.
- **A hint on the skill's strategy, in the report.** When the runs record their turns, the report measures
  the turns with several calls and estimates, with a declared heuristic, the calls that could have been made
  in an earlier turn. If the agent makes nearly always one call per turn and many calls did not have to
  wait, it suggests trying the strategy: a MANUAL suggestion, with documented thresholds
  (`tracetrim report --strategy-max-several / --strategy-min-earlier / --strategy-min-runs`). Nothing is
  switched on.
- **Switch-off on evidence from more runs** (`--switch-off-runs N`, `Adaptive(switch_off_runs=N)`; default 2):
  a tool stops being trimmed only when its expanded results come from N distinct runs. `--switch-off-runs 1`
  restores the rule up to 0.3.5.
- **Offline analyses of the recorded runs**, none of them in a protocol
  ([docs/measures-v04.md](https://github.com/alepom/tracetrim/blob/master/docs/measures-v04.md)): projections
  per mode of use show no benefit on 18 candidate arguments and are not implemented; a design note on rows
  ([docs/rows.md](https://github.com/alepom/tracetrim/blob/master/docs/rows.md)), which tracetrim still never cuts.
- **Offline demo**: `python -m experiments.adaptive_demo` (scripted agent, simulated tool, both adapters).
- **Compact JSON from the first call.** In automatic mode every JSON output reaches the model without
  indentation and without the spaces after `,` and `:`, from the first call of the first run: lossless,
  so it does not wait for learning. Generated configs carry `"compact": true`; `--no-compact`,
  `AutoTrim(compact=False)` and `Engine(compact=False)` turn it off. Found in a test in the OpenAI
  Playground with DataForSEO's MCP server (six runs, three to learn): of the tokens removed after
  learning, about half came from re-serialisation and half from hidden fields; compact separators would
  have taken off about 24–27% in the three learning runs and about ten more points in the next ones
  (an estimate from the recorded outputs, not a measurement). The experiments of `protocol-v04.md` and the
  offline demo keep the serialisation they were run with.
- **Changed behaviour:**
  - In automatic mode JSON outputs are compacted from the first call: until 0.3.5 the learning runs
    received them exactly as the tool sent them, and later runs as JSON with spaces after separators.
    Text that is not JSON is untouched; traces still record what the tool sent. A config written before
    0.4 (no `compact` key) keeps the spaces when applied with `--config`.
  - The reply of `expand` to an unknown `call_id` now says that only a result with a `[trimmed]` line can be
    expanded and, with one agent (stdio, function calling), names the most recent valid ids with their
    tools. The HTTP proxy, which several clients can reach, never names them. Until 0.3.5 it was
    `Error: unknown call_id.`
  - A tool is switched off only when its expanded results come from at least two distinct runs. Until
    0.3.5 one run was enough, the first one included; `--switch-off-runs 1` restores that rule.
  - *The simple way for small outputs*, always on: when a filtered result, with the line that lists
    what was removed, would count at least as many tokens as the whole result re-serialised, the whole
    result is passed without the line. Small or compact results that 0.3.5 trimmed and annotated now
    arrive whole. Counted in the report as its own kind, apart from filtered and sampled results.
  - The switch-off of a tool counts filtered results that were expanded, each once and only when a
    removed field came back. Until 0.3.5 it counted every `expand` request, repeats and failed ones
    included.
  - `tracetrim_done` without an answer is now refused, and the run stays open. Until 0.3.5 it closed
    the run as one without answer.
  - `AutoTrim(structural=...)` re-encodes outputs from the first call, as the proxy always did. Until
    0.3.5 it waited for the first learned config.
  - In automatic mode, and with `--config`, the proxy now declares the `resources` capability (one
    resource: the skill), announces the Skills extension (in `server/discover`, and in `initialize` to
    clients that declare it) and sets the server's `instructions` to one sentence that points to the
    skill. `--no-skill` restores the previous capabilities and instructions.
  - `serverInfo.version` is tracetrim's version; it was empty.
  - The description of `tracetrim_done`'s `answer` says "the answer only, not the conversation".
- **Fixed, from a code review of 2026-11-12** (each defect reproduced by running code, each now a test):
  - `expand` left out the list elements that lack a requested field, so a model reading the reply in order
    could take one record's value for another's (in 0.3.5 too). An addressed element now keeps its place,
    empty when it has nothing; `"*"` and indexed requests alike.
  - With a projection learned with `--unseen drop`, fields never seen while learning were removed with no
    `[trimmed]` line and could not be asked back (in 0.3.5 too). They are now listed and expandable.
  - A top-level list trimmed to nothing became `{}` (in 0.3.5 too); it stays a list, `[]`.
  - A result passed whole on purpose (sampled, or cheaper whole) went out with a trimmed `structuredContent`.
  - The switch-off counted a run whose `expand` gave nothing back, and an expansion of a result filtered
    before the tool's counters started again; a field the operator reverted was taken as settled by
    ordinary learning, and wiped the tool's counters.
  - `tracetrim promotions --revert/--restore` relearned with the default settings instead of those of the
    work directory, and could switch off a tool the proxy would keep.
  - `expand` called with one field name as a string read it as a list of characters.
  - Two threads writing the same file of the work directory could collide on the temporary file.
  - A tool that returned an empty string stopped the report with a division by zero (in 0.3.5 too).
  - `AutoTrim.structural` can be set again, as up to 0.3.5.
  - Automatic mode without a tokenizer (`tracetrim[measure]`) stopped at its first relearning, in the middle
    of the agent's work (in 0.3.5 too); it now says so at start-up.
  - `tracetrim proxy` accepted adaptive options it then ignored (`--promote-runs` without `--promote`,
    `--sample-max-share` or `--sample-seed` without `--sample-rate`, any of them without `--auto`) and
    answered an out-of-range value with a traceback; it now refuses them with a message.
- **Fixed:** a tool could be switched off one run after its field had come back. When the agent asks a
  field back with `expand` and writes its value, ordinary learning keeps the field from the next run; the
  requests that asked for it still counted against the tool, and a tool called twice a run reached the
  switch-off threshold with them. The count now starts again when a recovered field is kept, as it does
  after a promotion; a tool that goes on asking for other fields is still switched off. Found in the dry
  run of `protocol-v04.md`, before any paid run.
- **Fixed:** `expand` requests made after the last closing were not saved when the proxy stopped; a
  trace written just before a crash could be overwritten by the next run.
- **No spend in versioned files.** The end-to-end checks (`results/checks/auto_check_*.json`) no longer
  carry the cost of their runs, and `experiments.auto_check`, which calls the model, runs only with
  `--paid`.
- Files written by earlier versions (work directories, configs, projections, traces, state) load as
  before: `tests/test_regression_035.py`, written on the untouched 0.3.5 code.

## 0.3.5

Published on PyPI. No change in behaviour from 0.3.4, the version archived on Zenodo.

- Install with `pip install "tracetrim[measure,proxy]"`; installing from GitHub stays as an alternative.
- Package metadata: keywords, classifiers, the software DOI and an SPDX license expression; the
  README's links are absolute, so they work on the PyPI page.
- Wording: descriptions, CLI help and the report's footer say "visibly reuses", as the paper does
  (detected textual reuse, not use).

## 0.3.4

Fixes from three internal reviews and two external review rounds before publication.

- **Proxy security**: DNS-rebinding protection always on (local addresses on the proxy's port, plus
  `--allowed-host`), also for `/report`; tokens compared in constant time; `--token` can come from
  `$TRACETRIM_TOKEN`; `expand` call ids are random, and the store of originals is bounded.
- **Proxy correctness**: upstream errors and non-text content (images, resources) pass through
  unchanged; an upstream tool named `expand` or `tracetrim_done` is prefixed with its server name.
- **Usage detection** also matches numbers written with comma separators (`1,600`); at run time,
  lists and objects that were already empty are kept, so "no results" does not look like "hidden".
  Both are off in the scripts that reproduce the studies.
- The report's suggestion to cache repeated calls is now a manual action: the config never cached.
- The proxy accepts local browser origins on any port (MCP Inspector), never prints the token, warns when
  it is reachable from outside without one, and passes `structuredContent` through with errors.
- The simulated servers download their pinned OpenAPI descriptions on first use and check the hash, so
  a fresh clone runs the demo and the tests; analyses run on the released dataset keep the cases whose
  traces are not released; `experiments/misses_from_derived.py` recomputes the misses of the two
  search-data cases from the released records.
- OAuth token files are created readable by the owner only; `tracetrim learn --v01`; Python 3.10
  compatibility of `tracetrim login`; `AutoTrim.expand` tolerates malformed arguments.
- External review, round 2: the billing audit requires exact amounts, year and outcome (same counts); the full
  minifier is the baseline in Figure 5, with the 0.2 projection measured against minified JSON; H2 on the
  computable part of the protocol's list; abstract and conclusion speak of visible reuse and repaired failures, as an
  exploratory study; the proxy returns untouched results as sent (`_meta` included) and keeps `_meta` when it trims;
  the proxy's blindness to turns is documented.
- External review: usage compared by model turn when traces record it (`"turn"`, also in `AutoTrim.output`),
  with no effect on the study's figures (deviation 14); thermometers and gates measured against the protocol's
  wording, with a stricter audit of the billing diagnoses and of what the gates skip (deviation 15); a full-minifier
  baseline; the proxy keeps `structuredContent` (trimmed with the text when the text is trimmed), records errors
  and non-text results for telemetry, refuses tool-name clashes, and `expand` accepts `"*"` and says what is hidden
  when nothing matches; analyses import without the agent SDKs (`experiments/paths.py`); `requirements-study.txt`.
- Experiments: the gates did not parse projected outputs (they end with the `[trimmed]` line); the line
  is now cut and every Phase C run re-checked, with no gate result changed; a post-hoc re-check finds one
  unsupported volume among 180 reported keyword–volume pairs (deviation 13).
- Paper: real-API and simulated cases are reported separately in every range; the editorial-plan
  measure outside the band is reported without reading a direction into it;
  the lossless part of the savings (re-serialisation alone) is reported; H3 fails in one case;
  misses are reported as calls, and real-API and simulated cases are no longer pooled; the Study 2 band
  uses the frozen thermometers only, and the shift in the editorial plan's keyword choice is reported;
  related work on Headroom and mcp-compressor corrected; prices verified.

## 0.3.3

- **Function calling without MCP**: `tracetrim.auto.AutoTrim` goes into the agent's own loop
  (`output`, `expand`, `done`), with the same rules as the proxy's automatic mode.
- 16 MB SSE events (the SDK default of 1 MB is too small for large search results).
- Demo: one ngrok tunnel with path routing (the free plan has one domain).
- `min_runs` is at least 2: trimming is decided on held-out runs.
- Paper: figures on where tracetrim acts, how usage is detected, where the tokens go per tool, the live
  runs and the comparison with Headroom, all generated from `results/` and `traces/`
  (`experiments/paper_figures.py`). The Headroom version used for the measurements (0.39.1) is now
  read from the results.

## 0.3.2

- **OAuth** towards upstream MCP servers (discovery, dynamic registration, PKCE, refresh), with
  `tracetrim login` / `logout`; tokens in `~/.config/tracetrim/oauth/`.

## 0.3.1

- **One proxy in front of several MCP servers** (`--servers mcp.json`, the `mcpServers` block clients
  already use, with custom headers and `${VAR}` expansion): one `expand`, one `tracetrim_done`, one report.
- An unfinished run is kept on shutdown, over HTTP too.

## 0.3.0

- **Automatic mode** (`--auto WORKDIR`): the proxy observes, learns and trims on its own. The agent
  passes its final answer to `tracetrim_done`; the report is kept up to date from the first run (live at
  `/report` over HTTP); after `--min-runs` runs only the report's automatic actions are applied; a tool
  expanded too often stops being trimmed.

## 0.2.0

- **Safeguards on by default** (Study 2): S1 keeps identifying fields, S2 recognises transformed values
  (dates written from Unix times, amounts from minor units, URL last segments). `--v01` reproduces 0.1.
- MCP proxy (stdio and streamable HTTP, bearer token, allowed hosts), `expand`, live per-call log,
  optional structural compression (TOON-style, or Headroom as an experimental backend).
- Bilingual telemetry report with automatic and manual actions, and the runtime config it generates.

## 0.1.0

- Learned projections from execution traces (prudent and aggressive), leave-one-out measurement,
  readers for JSONL traces and OpenAI Playground exports. Used for Study 1.
