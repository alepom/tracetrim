# tracetrim in front of real MCP servers

Recorded on 22 December 2026 from twelve public remote MCP servers that answer with no account: 40 read-only calls,
409,551 tokens. No model was called. Servers and calls were chosen before any answer was read
(`experiments/mcp_servers/calls.json`); three commercial services are not named, because their terms have not been
checked. The answers stay in `out/` (git-ignored): only counts and field names are here.

```bash
python -m experiments.mcp_servers.collect        # records the answers, once
python -m experiments.mcp_servers.composition    # results/mcp_servers/composition.json
python -m experiments.mcp_servers.replay         # results/mcp_servers/replay.json
```

## Where the data of an answer are

| Form | Answers | Tokens | Share | tracetrim 1.8 | 1.9 with `--structured` |
|---|---:|---:|---:|---|---|
| JSON in the text | 19 | 221,206 | 54.0% | reads, learns, trims | the same |
| images beside the data | 3 | 96,870 | 23.7% | passes the answer whole | reads and trims the data in the text; images stay |
| fields only in `structuredContent` | 4 | 18,344 | 4.5% | passes them whole | one answer read; the other three whole (below) |
| prose | 14 | 73,131 | 17.9% | whole: no fields | the same |

Until now the proxy had been tried on servers that write JSON in the text. In 7 answers of 40, 28.1% of the tokens,
there are fields that 1.8 does not reach.

**Interfaces.** Five tools of two servers draw an interface from `structuredContent` (MCP Apps, apps in ChatGPT). A field
removed there could break what the person sees, so that copy is never trimmed (since 1.8.2). The three answers with
images are of this kind: `--structured` trims their text, which holds the same data. It saves in a host that gives the
model the text; a host that gives it the structured copy too sends everything anyway. Which one a host does is seldom
documented. Of the four answers with fields only in `structuredContent`, one belongs to an interface, and two tell the
same data in prose in the text.

## What holds, and what does not

The recorded answers were served again behind the real proxy in automatic mode, two runs to learn and one trimmed, without and with `--structured`.
On every answer: the data arrive whole while learning; a trimmed answer holds only what the server sent; text and
structured copy lose the same fields; `expand` gives back every hidden field; images arrive as sent. The slowest call,
an answer of 107,559 tokens, took about 0.2 seconds in the proxy.

**A defect, fixed in 1.8.2: false alarms.** When the fields are only in `structuredContent`, tracetrim 1.8.1 recorded the text alone. If
the agent then cited a price that is in the structured part, the report said that no tool output contains it. It
happened for all the numbers and codes cited from two servers (4 of 4 and 6 of 6). With 1.8.2 there is none, and an
invented value is still reported.

## What the answers are made of

JSON texts written compactly weigh 15.3% less, with nothing removed. Thirteen answers carry the same data twice, as
text and as `structuredContent`; whether the model pays for both depends on the host.

In the heaviest answers one field takes most of the weight: the list of authors, 97% of the values in an answer on five
scientific articles; the offers of each hotel, 79% to 81% in three answers.

This describes answers, not waste. Without an agent and a task, no field can be called useless.

## Limits

Few calls per server, chosen by hand, on one day: these shares describe these 40 answers, not MCP servers in general.
One of the five articles has a very long list of authors. The answers that close the replayed runs are made by a script:
they test the handling, and say nothing about which fields an agent uses.
