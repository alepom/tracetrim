# Checking a hand-written wrapper

If someone who knows the task can look at a tool's results, a wrapper written by hand can remove more than learning
does (paper, Study 6). It can also drop what nobody thought of: in the study, a wrapper written from an API's
documentation removed the only field that held the real address of a page. `tracetrim check` replays a wrapper on
recorded runs and says so before it is in use. It calls no model.

```bash
tracetrim check wrapper.json tracetrim-data/traces/run-*.jsonl
```

The wrapper says, per tool, the fields to keep:

```json
{"tools": {"list_invoices": ["data[].id", "data[].amount_due", "data[].customer.**", "**.description"]}}
```

`data[].amount_due` is one field, written as in the report; `data[].customer.**` is a field and everything under it;
`**.description` begins at any depth. A tool the wrapper does not name is left whole.

It prints the tokens removed per tool, then what to look at:

- **fields the wrapper removes and the runs used later**, with the calls, and in how many the value is in no other
  result of the run. A value still readable elsewhere in the same result is no loss, nor is one kept in the form the
  agent wrote (4,821.50, for an amount of 482150 cents);
- **patterns that match no field**: a typo, or a result with another shape than expected;
- **runs that do not end with the agent's answer**: what the answer used cannot be seen there, so a loss may be missed;
- **results of which nothing is kept**, results that are not JSON, which are left whole, and tools never called in these runs, which are not checked.

`--json` prints the same as JSON. `--strict` exits with status 1 when a used field is lost, or when no
run has an answer to check against, for a CI job.

## What it does not say

Losses are detected as learning detects use: a value the agent wrote after the call, in one of the forms tracetrim
knows. A value that reappears by chance counts; a field used only to reason, or translated, does not. The runs say what
those tasks needed: another task may need other fields. A wrapper that passes has lost nothing *seen*, and was not
tried with a model.

On the wrappers and runs of Study 6, with the study's detection, the command gives the study's numbers exactly
(`python -m experiments.v19.wrapper_check`, `results/v19/wrapper_check.json`).
