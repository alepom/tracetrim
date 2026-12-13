# Tools in one language, answers in another (protocol v6b)

Study 6 of the paper, from version 6 ([10.5281/zenodo.25139461](https://doi.org/10.5281/zenodo.25139461)).

Measured on 12 December 2026, offline, with no spend. The protocol is [`protocol-v6b.md`](../protocol-v6b.md), frozen
with the language detector in commit `170b371`; it has one deviation (below). Results are in
`results/v6b/language_mismatch.json`.

```bash
export TRACETRIM_TRACES=$HOME/progetti/tracetrim/traces
PYTHONPATH=src .venv/bin/python -m experiments.v6b.language_mismatch
```

## The question

Usage detection finds a value where the agent writes it again. A value the agent *translates* is not found: in
Study 2, the reason of a declined payment came as an English sentence and the agent wrote it in Italian. The field
looked unused, and the projection removed it. This measure asks how often the tools' free texts and the agents'
answers are in different languages in the recorded runs, and what the projection removes then.

- **Runs:** only runs in which the agent saw complete outputs.
  - *Studies 1–3:* the Phase A runs of the five cases, with the default prudent projection learned from the other
    seven runs (for C4's run A3, the projection of Study 2's arm `v02`).
  - *Studies 4–5:* arm R of protocols v3, v3b, v3d and v5b, with the frozen policy P those studies served.
- **Language:** a deterministic detector with no dependency (`experiments/v6b/language.py`). It uses function words
  for English, Italian, Spanish, French and German, and the script for Chinese.
  - *Free text* is a string of at least four words; shorter texts, URLs, identifiers and codes have no language.
  - A field's language in a run is the majority language of its free-text values.
  - A *foreign removed field* is one the projection removes while it is in a language other than the answer's.

**Positive control, passed.** The measure finds the declined payment of the paper:
- `failure_message` of `stripe_list_charges` in C4's run A3 (Study 2);
- `outcome.seller_message` in 42 runs of the hard billing tasks (Study 4).

**Deviation 1.** The detector as frozen read URLs, hashes and codes as words: `hl=it` in a URL, the letters of a
commit hash, `not_subject_to_tax`. The first run counted them as foreign free texts. A word is now a piece of text
between spaces made of letters only. The first run's numbers are used nowhere, and the protocol records the change.

## Results

| Group | Case | Runs | Answers | Tools' free texts | Mismatch runs | Runs with a foreign removed field |
|---|---|---:|---|---|---:|---:|
| Studies 1–3 | C1 editorial plan | 8 | it 8 | it 7, en 1 | 1 | 3 |
| | C2 content gap | 8 | it 8 | it 6, en 2 | 2 | 5 |
| | C3 literature scan | 8 | en 8 | en 8 | 0 | 0 |
| | C4 billing† | 8 | it 8 | undetermined 6, en 2 | 2 | 2 |
| | C5 CI triage† | 8 | en 8 | en 8 | 0 | 0 |
| Studies 4–5 | C4 billing† | 40 | it 40 | undetermined 40 | 0 | 0 |
| | C4b hard billing† | 72 | it 72 | it 72 | 0 | **42** |
| | C5 CI triage† | 20 | en 20 | en 20 | 0 | 0 |

†Simulated tools.

**What the projection removes when a field is foreign**, over the runs with a foreign removed field:

| Group | Case | Runs | Tokens of the foreign removed fields | Of all tokens the projection removes there |
|---|---|---:|---:|---:|
| Studies 1–3 | C1 | 3 | 92 | 0.13% of 71,139 |
| | C2 | 5 | 412 | 3.92% of 10,517 |
| | C4 | 2 | 36 | 1.03% of 3,484 |
| Studies 4–5 | C4b | 42 | 378 | 0.88% of 42,825 |

| Group | Case | Foreign removed field | Runs | Values | Tokens |
|---|---|---|---:|---:|---:|
| Studies 1–3 | C1 | `serp_organic_live_advanced` `items[].items[].seed_question` | 3 | 10 | 92 |
| | C2 | `serp_organic_live_advanced` `items[].items[].images[].alt` | 5 | 5 | 65 |
| | C2 | `serp_organic_live_advanced` `items[].items[].source` | 3 | 31 | 305 |
| | C2 | `serp_organic_live_advanced` `items[].items[].alt` | 1 | 3 | 42 |
| | C4 | `stripe_list_charges` `data[].outcome.seller_message` | 2 | 2 | 24 |
| | C4 | `stripe_list_charges` `data[].failure_message` | 1 | 2 | 12 |
| Studies 4–5 | C4b | `stripe_list_charges` `data[].outcome.seller_message` | 42 | 42 | 378 |

## What this says

- **A run's language says too little; a field's language says what matters.** In C4b the free texts of the tools are
  mostly Italian, like the answers, so no run is a mismatch. Yet the reason of the declined payment is an English
  sentence, and the policy removes it in 42 runs of 72. A warning must look at each removed field, not at the run.
- **The warning would fire rarely, and where it should.** It fires in 52 of the 172 runs. In the billing runs it
  names the decline reason, the case of the paper. In the search runs it names a few SERP fields: the seed question
  of a PAA box, the alt text of an image, the name of a source. It never fires where tools and answers share a
  language (C3, C5).
- **Keeping foreign free texts would cost little.** In the runs where the warning fires, the foreign removed fields
  are 0.13–3.92% of the tokens the projection removes. An option that keeps them would give back almost all the
  saving.
- **The measure does not say the agent used those fields.** A translated use is exactly what detection cannot see.
  The measure says where it could have happened, and how much keeping those fields would cost.

## Limits

- **The detector.**
  - Short texts are undetermined.
  - Codes (`insufficient_funds`) are not free text: an agent mostly copies them, but it can also explain them.
  - Mixed texts go by their majority.
  - Languages outside the six are not covered.
- **Outputs that are not JSON are not counted** (page parses, job logs): no projection removes their content.
- **C4's simulated texts are few.** The generator's filler has no function words, so most C4 runs have no tools'
  language at all.
- **Only the projections the studies used are measured:** a projection learned elsewhere would remove other fields.
