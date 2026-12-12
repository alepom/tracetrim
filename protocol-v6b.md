# Protocol v6b · When the tools speak one language and the agent answers in another (offline, no spend)

**Preregistered on 12 December 2026, before the measure script existed and before any number of this protocol was
computed.** This file, the language detector (`experiments/v6b/language.py`) and its tests are frozen in
`protocol-v6b.lock` (sha256) and committed before `experiments/v6b/language_mismatch.py` is written. Nothing is run
against a model or a paid API: every number comes from traces already recorded.

## Why

Usage detection finds a value where the agent writes it again. A value the agent translates is not found. In
Study 2, the reason of a declined payment came as an English sentence and the agent wrote it in Italian; the field
looked unused, and the projection removed it. For a company whose APIs speak English and whose agents answer in
another language, this is the ordinary case. The text previews of 1.5 soften it, but do not solve it. This measure
says how often the tools' texts and the answers are in different languages in the recorded runs, and what the
learned projection removes in those runs. It is the input of the design of tracetrim 1.8: a warning in the report,
and an option, off by default.

## Questions

1. In how many recorded runs are the free texts of the tool outputs in a language other than the agent's answer?
2. In those runs, how many free-text fields, and how many tokens, does the learned projection remove, and how many of
   them are in a language other than the answer's?
3. Is the known case found: the reason of the declined payment in Studies 2 and 4?

## Runs and projections

Only runs in which the agent saw complete outputs: what the projection removes is then measured on what the agent
had in front of it.

| Group | Runs | Projection applied |
|---|---|---|
| **Studies 1–3** | Phase A, C1–C5, 8 runs each (`$TRACETRIM_TRACES/C*/A*.jsonl`) | the default prudent projection learned from the other seven runs of the case (Study 3's learned arm; for C4's run A3 it is the projection of Study 2's arm `v02`) |
| **Studies 4–5** | arm R, complete outputs: protocol v3 (C4 and C5), v3b (C4b), v3d (C4b), v5b (C4) (`out/*/traces/*/*/R.jsonl`) | the frozen policy P of protocol v3 for the case (`experiments/v3/material/policies/<C4 or C5>/P`; C4's for C4b), the policy those studies served |

## Definitions (`experiments/v6b/language.py`, frozen)

- **Free text:** a string value of a structured tool output with at least 4 words, or at least 4 Han characters.
- **Language of a text:** the detector's rules. Function words of English, Italian, Spanish, French and German, and
  the script for Chinese. At least 4 words and 2 function words, and the winner at least 1.5 times the next language;
  otherwise the text is *undetermined*.
- **Language of the answer:** the run's final message or messages. If a message is JSON, its string values are
  read; otherwise its text. The detector judges their concatenation.
- **Language of a field in a run:** the most frequent language among its determined free-text values in that run;
  undetermined on a tie.
- **Language of the tools in a run:** the most frequent language among all determined free-text values of its
  structured outputs, with its share.
- **Mismatch run:** the answer's language and the tools' language are both determined, and they differ.
- **Removed field:** the projection removes it (`tracetrim.measure.removes`) from a structured output of that run.
- **Foreign removed field:** a removed free-text field whose language in that run is determined and differs from
  the answer's.
- **Tokens:** each removed value counted with tracetrim's tokenizer (`tiktoken` `o200k_base`), then summed. The
  share is taken against the tokens of every value the projection removes in the run, of any type.

## Measures, per group, per case and per run

- **Languages:** the answer's language; the tools' language and its share.
- **Mismatch:** whether the run is a mismatch run.
- **What the projection removes:** free-text fields (distinct paths), their values and tokens; the same for the
  foreign removed fields; and all tokens the projection removes, for the share.
- **Per field:** the runs in which it is a foreign removed field, with its values and tokens. Field paths only, never
  a value.

## Check before any number (positive control)

The measure must find the declined payment the paper describes:
- **Studies 1–3:** in run C4/A3, `data[].failure_message` of `stripe_list_charges` is a foreign removed field (Study 2).
- **Studies 4–5:** in at least one run, `data[].outcome.seller_message` of `stripe_list_charges` is a foreign removed
  field (Study 4).

If either is missing, the definitions do not see the case they were made for. That is reported first, and no number
of this measure is used for the design.

## Reading

Descriptive: no test. The design of 1.8 (`DESIGN-1.8.md`, approved by the author before any code) uses three
things from it:
- how often the warning would fire (mismatch runs, and runs with a foreign removed field);
- which fields it would name;
- how many tokens an option that keeps foreign free texts would give back, against what the projection removes.

## Limits

- **The detector.**
  - Short texts are undetermined: titles, labels, three-word descriptions.
  - Codes are not free text, and so are not covered (`insufficient_funds`, decline codes). A code is mostly copied,
    not translated.
  - Mixed texts are judged by their majority.
  - Languages outside the six are undetermined or misjudged.
- **Translation itself is not detected,** only the conditions in which it can happen. Whether the agent used a
  removed foreign field cannot be known from usage detection: that is the blind spot this measure is about.
- **Outputs that are not JSON are not counted** (page parses, job logs): no projection removes their content.
- **C4's values are simulated.** Its free texts are few, and some are English filler from the generator.

## Files

- **Frozen now:** `protocol-v6b.md`, `experiments/v6b/__init__.py`, `experiments/v6b/language.py`,
  `tests/test_v6b_language.py`, the policies P used, and the library modules that learn and remove.
- **Written after the freeze:** `experiments/v6b/language_mismatch.py`, `results/v6b/language_mismatch.json` and
  `docs/measures-v6b.md`.

## Deviations

Any change after the freeze is written here, dated, with the reason, before the measure is reported. The rest of
this file is as frozen in commit `170b371`.

1. **12 December 2026, after the first run of the measure, before any number was reported or used: the detector read
   URLs, hashes and codes as words.**
   - *The defect.* The frozen `words()` split any text into runs of letters. So the query of a URL (`hl=it`), a
     commit hash (`3f2a9c…`, whose letters read `de`, `e`, `a`) and a code with underscores (`not_subject_to_tax`)
     became "free text" with a language.
   - *What the first run showed.* `check_url`, `channel_logo`, `head_sha`, `hosted_invoice_url` and
     `taxability_reason` came out as foreign free texts. That contradicts this protocol («codes are not free text»)
     and the detector's own docstring («identifiers, URLs and numbers stay undetermined»).
   - *The fix.* A word is now a piece of text between spaces made of letters only, once the punctuation around it is
     stripped; an apostrophe or a hyphen splits it. URLs, hashes, identifiers, codes and numbers give no word. The
     test sentences, the function words and the thresholds are unchanged, and the tests gained the cases above.
   - *Where it is recorded.* `protocol-v6b.lock` keeps the frozen hashes under `deviations` and holds the new ones.
     The first run's numbers are not used anywhere.

   In the same run, the script looked for Study 4's case only in case C4. The protocol says «in at least one run»,
   and Study 4's hard tasks are C4b: the script now looks in every run. This was a mistake in the script, not a
   change of the protocol.
