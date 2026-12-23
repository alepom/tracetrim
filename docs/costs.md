# How much trimming can save at most (1.7)

tracetrim removes fields from tool results. How much that saves depends on how much tool results weigh in the cost
of a run, and that varies from agent to agent: on the same ordinary tasks of the paper (version 5, Study 5) they were
an estimated 40% of the cost of a run with `gpt-5.6-terra` and 20% with `gemini-3.8-flash`, whose output, its
reasoning included, was most of its cost. Since 1.7 the report estimates that share for your agent, from the tokens
the model billed at each turn: before trimming, it is the most trimming can save; on trimmed runs, what is left.

## Giving it the billed tokens

**Function calling (`AutoTrim`).** Call `usage` once per model response, in order, the last one (with the final
answer) included, before `done`:

```python
tt = AutoTrim("tracetrim-data/", min_runs=5, prices={"input": 2.5, "cached": 0.25, "output": 15})  # prices: optional

response = client.responses.create(...)
tt.usage(response.usage)          # or the response itself; or tt.usage(input_tokens=..., output_tokens=..., cached_tokens=...)
```

`usage` reads the object as each provider returns it, or its dict:

| Provider | Input | Cached | Output |
|---|---|---|---|
| OpenAI, Responses | `input_tokens` | `input_tokens_details.cached_tokens` | `output_tokens` |
| OpenAI, Chat Completions | `prompt_tokens` | `prompt_tokens_details.cached_tokens` | `completion_tokens` |
| Anthropic | `input_tokens` + `cache_read_input_tokens` + `cache_creation_input_tokens` (its input leaves the cache out) | `cache_read_input_tokens` | `output_tokens` |
| Gemini | `prompt_token_count` + `tool_use_prompt_token_count` | `cached_content_token_count` | `candidates_token_count` + `thoughts_token_count` |
| LangChain `usage_metadata` | `input_tokens` | `input_token_details.cache_read` | `output_tokens` |

A usage it does not recognise, or impossible numbers (negative, more cached than input), raise `ValueError`.

**LangGraph (`TraceTrim`).** Nothing to add: the billed tokens are read from the `usage_metadata` of the AI messages
in the graph's state. A run ends with the turn that calls `tracetrim_done`, where the model writes its answer; the
turn after `Recorded.`, which shows the same answer again, is the cost of the closing and belongs to no run (without
tracetrim the model would have answered one turn earlier). A run closed from code takes its last turn from the
messages: `tt.close(thread_id, answer, messages=out["messages"])`.

**MCP proxy.** It does not see the model's calls, only the tools': there the estimate is not available, and the
section says so.

**Prices** are optional, in any unit (only their ratios count): `{"input": ..., "output": ...}`, and `"cached"` for
cached input (the input price if left out). With them the report gives the share of the cost; without them, the
share of the input, and the output apart, in tokens.

## How it is computed

The method of Study 5 of the paper. The loop sends the whole conversation again at every turn, so what a turn adds
is paid again at every later turn. For a run of *n* turns, from the billed input and output of each:

- **fixed prompt** (system, tool declarations, task): *n* × the first turn's input;
- what turn *k* adds is the input of turn *k*+1 minus the input of turn *k*: the **model's own turn** (its calls,
  thought signatures, any text) is taken as equal to its output, and the **tool results** are the rest;
- each part added at turn *k* counts once for every later turn.

The three parts add up exactly to the billed input. With prices, the run's cached share is applied evenly to its
input, and the output is priced apart. Each figure in the report is the mean of the runs' shares. A run is
**trimmed** when a result the model received differs from the same result written whole (fields hidden, a preview,
the notice); runs while learning, and runs where nothing was hidden, give the split before trimming.

On the traces of Study 5 the library gives exactly the paper's shares: difference 0 in all five arms checked
(`python -m experiments.v17.ceiling_check`, results in `results/v17/ceiling_check.json`).

## What the figure means, and when it holds

It is an estimate, not a measured saving, and the report says so next to it:

- it is the most trimming can save **if trimming leaves the output, the number of turns and the fixed prompt as they
  are**. When the model has to ask for hidden fields back, the turns grow, and the share of tool results on trimmed
  runs need not fall: in the study, with `gpt-5.6-terra` it went from 40% (complete outputs) to 28% (trimmed), while
  with `gemini-3.8-flash`, which took more turns, it went from 20% to 25% with text previews and to 19% with the
  notice inside the JSON;
- it takes the model's own turns as equal to their output, an assumption checked against billing for one model in
  Study 5, not for others;
- it holds at the reasoning level used and, for the share of the cost, at the prices given;
- on runs with nothing hidden, the tool results are already as tracetrim sends them (compact JSON, if on): the share
  is of what removing fields can still touch.

**It does not say whether trimming will save.** On two more models the share was measured first and the outcome predicted
from it (protocol v7a, [measures-v7a.md](measures-v7a.md)): the prediction held for one of the two. What decides is also
how often the agent asks hidden fields back. In automatic mode [the brake](adaptive.md#the-brake) looks at that, and with
the billed tokens it also compares the input of trimmed runs with that of whole ones.

**No partial split.** A run with fewer than two turns has nothing to split and is only counted. So is a run whose
tool results come out negative, because its model's turns weigh more than what its turns added: the assumption does
not hold there (reasoning billed as output but not sent back, or a conversation shortened along the way), and the
report counts it apart rather than averaging it. A run with no tool call is not recorded, and its billed tokens are
dropped. With LangGraph, a run closed without its last turn (the pause of `idle_seconds`, `flush`, `close` without
the messages), one with a response that has no `usage_metadata`, and one whose responses cannot be told from another
run's (a conversation met for the first time by this process, resumed after a closing with no boundary in it, or
whose history was trimmed while its AI messages have no id) save no billed tokens rather than wrong ones.

## Where it is kept

- `savings.json` (`tracetrim/savings@1`): each run gets `"usage": [[input, cached, output], ...]`, one element per
  turn, in order. A key added to the format: earlier readers ignore it.
- `report.json` (`tracetrim/report@1`): the key `costs`, with `measure` (`"cost_share"` or `"input_share"`),
  `parts`, `prices`, `observed` and `trimmed` (each `null` or `{runs, share, turns, output_tokens}`, means over the
  runs), `runs` (one row per run split), `runs_with_usage`, `runs_too_short`,
  `runs_inconsistent`, `runs_total`.
- The report's section *How much trimming can save at most*, in the five languages of the report.
