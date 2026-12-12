# Tools in one language, answers in another (since 1.8)

## The blind spot

tracetrim learns which fields an agent uses by finding their values again: in its answer, or in the arguments of its
later calls. **A value the agent translates is not found.**

The study's billing agent shows it. The reason of a declined payment comes from the API as an English sentence,
«Your card has insufficient funds.». The agent answers the customer in Italian: «la carta non aveva fondi
sufficienti». Usage detection sees no use, the field looks unused, and the projection removes it (Study 2 of the
paper). For a company whose APIs speak English and whose agents answer in another language, this is the ordinary
case.

Text previews (1.5, on by default) soften it: the `[trimmed]` line shows the first characters of the hidden free
texts (up to five fields), so a reason that holds the answer does not look empty. 1.8 adds two things:
- a **warning in the report**, on by default;
- an **option**, off by default.

## The warning

The report has a section, *Fields removed in another language*. It appears only when there is something to say.

| What | Detail |
|---|---|
| Which runs | those learning reads, the ones that end with an answer |
| What it compares | the language of the answer, and the language of each free-text field the policy removes |
| When it fires | a field is in another language than the answer in at least one run |
| What it lists | each field, its language, the runs, its values and tokens, and the share of the tokens removed in those runs |

`report.json` has the same under `languages`, always.

```
Fields removed in another language
In 42 of 72 runs with an answer, the projection removes free-text fields written in a language other than the
answer's. [...]
Answers: Italian 72
Field                                                Language  Runs  Values  Tokens  Now
stripe_list_charges · data[].outcome.seller_message  English     42      42     378  removed
They are 0.9% of the tokens removed in those runs.
```

The warning changes nothing the model receives. It is the same in every mode: `AutoTrim`, `TraceTrim` (LangGraph),
the MCP proxy, and `tracetrim report`.

## Keeping those fields

There are two ways:
- **List them by hand** (1.5): `keep_fields={"stripe_list_charges": ["data[].outcome.seller_message"]}`, or
  `--keep-field stripe_list_charges data[].outcome.seller_message`.
- **Turn on `keep_foreign_text`**, and every field the warning names is kept, run after run, as learning finds them:

  ```python
  tt = AutoTrim("tracetrim-data", keep_foreign_text=True)        # also TraceTrim(..., keep_foreign_text=True)
  ```
  ```bash
  tracetrim proxy --auto tracetrim-data --keep-foreign-text ...  # automatic mode
  tracetrim report traces/*.jsonl --keep-foreign-text            # in the config written next to the report
  ```

  The learned projection stays as learning found it. The config records the option and the fields it keeps
  (`"keep_foreign_text": true`, `"keep_foreign": {tool: [field, ...]}`), so `proxy --config` and `tracetrim apply`
  serve the same.
  - *Turning it on or off:* in automatic mode the option decides from the start. Turned on over a work directory
    learned without it, the directory is relearned when the process starts; turned off, nothing is kept for its
    language, even before the next relearning rewrites the config. In a config, set `"keep_foreign_text": false`.
  - *`tracetrim promotions`* relearns with the option the config records, so a revert keeps it.
  - *Older versions:* they ignore both keys, and remove those fields.
  - *Promotion and `keep_fields`:* a field kept for its language settles the `expand` requests made for it, as a field
    kept by hand does. A field the operator reverted (`tracetrim promotions --revert`) is never kept for its
    language.

**Why it is off by default.** It changes what the model receives. STABILITY.md says such a function arrives off, and
is turned on only after a preregistered measure shows that the answers improve without the cost rising. Keeping
those fields costs little: 0.13–3.92% of what the projection removes in the study's runs (0.9% in the hard billing
tasks). Whether they improve the
answers has not been measured.

## How a language is told

The detector is `tracetrim.languages`, deterministic and with no dependency. It is the one measured in protocol v6b
of the study.
- **Which languages.** It uses function words for English, Italian, Spanish, French and German, and the script for
  Chinese.
- **When a text has a language.** It needs at least four words, two function words, and 1.5 times more of them than
  the next language. Otherwise the text is undetermined.
- **What a word is.** A word is a piece of text between spaces made of letters only. URLs, hashes, identifiers and
  codes (`insufficient_funds`) give no word, so they never have a language.
- **What decides.** A field's language in a run is the majority of its values; the answer's is that of its texts (a
  JSON answer is read by its string values).

**Limits:**
- Short texts have no language: titles, labels, three-word descriptions.
- Codes are not covered. An agent mostly copies a code, but it can also explain it.
- Other languages are not recognised.
- Outputs that are not JSON are not looked at, since no projection removes their content.
- A field that is in the answer's language but rephrased is not covered either: the warning is about languages.

## What the study measured

Protocol v6b, offline, on the 172 recorded runs whose agent saw complete outputs:
[measures-v6b.md](measures-v6b.md).
- **How often.** A free-text field written in another language than the answer was removed in 52 runs. The billing
  case's decline reason is the main one (42 runs of the hard billing tasks); a few SERP fields are the others.
- **What keeping them costs.** 0.13% to 3.92% of the tokens removed in those runs.
- **Look at fields, not runs.** Judged by the run's prevailing language, only 5 runs differ. In the hard billing tasks
  the tools' texts are mostly Italian, like the answers, and the English decline reason is still removed. That is why
  the warning looks at each field.
- **The library reproduces the measure exactly,** run by run (`experiments/v18/language_check.py`,
  `results/v18/language_check.json`).
