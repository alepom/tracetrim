# Protocol v9a, Part C · the details fixed after `protocol-v9a.md` and before any run of this part

**Frozen on 23 December 2026 in `protocol-v9a-c.lock`. Approval, arms, futility rule, outcomes and limits are those of
`protocol-v9a.md`; here is what it left open.**

- **Servers.** PubMed and AWS documentation, both open and with no account. The AWS server is documented for any MCP client; for
  neither did we find a term against a test like this. At most one call a second, and fewer than 100 calls to PubMed in a day outside
  the hours NCBI asks for longer series.
- **Tasks** (`experiments/v9a/material/tasks_c.json`), 11 per server, 1 to 5 to learn and 6 to 11 kept apart. PubMed: the
  reading list of a journal club, five papers by PMID, the first five signed by a person in the answer to a neutral search.
  AWS: three products in two regions and one service limit. Two of the six PubMed tasks kept apart ask for a field no
  learning task asks for (publication types; volume and pages): what trimming hides must come back through `expand`.
- **Facts.** PubMed: year, journal, first author and DOI of each paper, plus the fields asked for in those two tasks. AWS: the six availabilities and the
  limit. All from the servers' own answers, collected once by `experiments/v9a/author.py`. AWS's pages give two values for the
  size of an EventBridge entry: either counts.
- **Arms.** R: the agent on the server itself. Learning and T: through one proxy over HTTP per server, with the skill text in the
  system prompt, as a host that loads it. A proxy cannot see the final answer, so the agent closes each run with
  `tracetrim_done`: a call, and a turn, that R does not have. It is part of what the proxy costs and is counted.
- **Futility rule.** The share is that of removed fields over the results as compact JSON, `expand` and `tracetrim_done` left out: what
  re-serialising saves does not count.
- **Expected.** PubMed: most of the weight is authors' affiliations and indexing terms, so trimming should remove well over 10%. AWS: the text of
  the pages is the answer itself, so the futility rule should stop it.
