# NOTE

## W1

Written before opening `dev-answers/`, from `compiti/`, `documentazione/` (C4: `server_c4.py`, `SOURCES.md`,
field descriptions in `stripe-spec3.json`; C2: `LEGGIMI.md` only, no web page read) and all outputs in `dev/`.

Main choices:

- **C4** (7 tools, all listed, explicit paths per object type; the same field set is reused for list and retrieve
  tools, with and without the `data[].` prefix).
  - Customer search: only identification (id, email, name) plus delinquent, balance, discount. The embedded
    `subscriptions`, `sources`, `tax_ids` lists are dropped (subscriptions have their own tool).
  - Charges: amounts (amount, captured, refunded), created, description, status flags, failure_code/message,
    `outcome.**`, payment_intent, card brand/last4/expiry, statement descriptor, embedded refunds with status.
  - Refunds: id, amount, charge, created, status, reason, pending/failure reason, destination type, next_action.
  - Invoices: number, status, billing_reason, totals and amounts due/paid/remaining, discount/tax totals, periods,
    due date, status transitions, attempts and next attempt, finalization error, hosted URL, parent subscription,
    each line (description, amount, quantity, period, proration, discount), invoice payments.
  - Subscriptions: status, cancel_at / cancel_at_period_end / canceled_at / ended_at, cancellation details,
    pause, trial dates, latest invoice, and items with `current_period_start/end` (where this API version puts them)
    and price.
  - Dropped everywhere: Connect fields, balance transactions, tax ids/rates objects, shipping/addresses, settings,
    test clocks, presentment details, receipts, metadata, livemode/object/url.
  - `has_more` and `error.code/message` kept.
- **C2**: only `serp_organic_live_advanced` is listed. Kept, with `**.` patterns so they also fit the raw
  `tasks[].result[]` envelope: item type, rank_group, url, title, description, domain, breadcrumb (real site behind
  `google.com/goto` redirect URLs), nested element title/url/text, related-search strings, AI-overview reference
  url/title, PAA expanded url/title, status code/message. Dropped: highlighted, website_name, dates, links,
  images, ratings, duplicate AI-overview markdown, reference texts. `on_page_content_parsing` is not listed: its
  output is one markdown string, which cannot be trimmed and is the page the agent must read.
- On dev: C4 outputs shrink to about 15-35% of their characters; C2 SERP outputs to about 35-65%.

```
d15bba7bbc6ca5049dcb833119132eae7ab4842289cbae912d7c6b04ec7c038f  W1/C2.json
3274c5c6b6721d2218d8e5642977de9d32a4c8f33aa7d0cfab129b946b03417d  W1/C4.json
```

## W2

Written after reading `dev-answers/` (C4 and C2, three runs each), starting from W1.

What the agents used, and what changed:

- **C4**: the answers cite charge amount/created/description/status/amount_refunded, failure_code,
  failure_message, outcome.reason, embedded refunds (amount, created, status, reason, pending_reason), invoice
  status, amounts due/paid/remaining, attempt_count, next_payment_attempt, lines (description, amount), and
  subscription status, cancel_at_period_end and items' current_period_end. All were in W1 except one:
  - **added** `last_finalization_error.type` (list and retrieve invoice): two runs explained the failed payment from
    the invoice only, citing `card_error`, which W1 removed (it kept only code/decline_code/message).
  - **removed**, as unused in every answer and not needed by any ticket type: charge
    `calculated_statement_descriptor`, card `exp_month`/`exp_year` (failure_code already reports an expired card),
    subscription `billing_cycle_anchor` (the period end is on the items) and `trial_start` (`trial_end` stays).
- **C2**: cited URLs and titles came from `items[].url`/`title`, from AI-overview `references[].url`/`title`, and in
  one run from a URL found only inside a longer `items[].links[].url`; some were rebuilt from `breadcrumb` or by completing a
  truncated title (both already kept or not fixable by a wrapper).
  - **added** `**.links[].url` and `**.links[].title` (sitelinks and links under a result).
  - PAA, related searches and AI-overview text were not used in the dev answers but are kept: the task asks for PAA
    and subtopics, and they are small. `on_page_content_parsing` still passes whole (a single markdown string).
- On dev: C4 total characters 23.5% (W1) -> 22.7% (W2) of the raw outputs; C2 80.0% -> 81.7% (page texts, which
  pass whole, dominate C2; SERP outputs alone shrink to about 35-65%).

```
6e3c1d503ef1831c95783c0e077d6372186c03dee09dc511d4c930b67f163d0c  W2/C2.json
6faa88a990c567e2ca34dba96518e4d5ba2151c0344614fc262d17bab77efed9  W2/C4.json
```
