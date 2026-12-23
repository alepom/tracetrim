# Protocol v10a, stage 2: one model instead of two

**Approved by the author on 23 December 2026, after the result of stage 1 (0.881 [0.845, 0.922]) and before any run of stage 2.** Design, analysis, verdicts
and lock are those of `protocol-v10a.md`; this page states the only change.

- **Change:** only `gemini-4-hydrogen` is run (10 whole, 10 learning, 10 measured). `gemini-helium` is not, for its cost: on these tasks the agent
  makes more turns than the estimate assumed. The choice was made without any run of either model on these tasks.
- **Why this one:** on the billing tasks trimming cost it 1.05 to 1.09 times whole results, with fields asked back in most runs. On tasks where tool results
  weigh more, the same model tells whether the tasks decide.
- **With one repetition** the interval is wider than in stage 1: a saving below about 10% may stay *not established*.
- The result is reported whatever it is, beside that of stage 1, and the two are not pooled.
