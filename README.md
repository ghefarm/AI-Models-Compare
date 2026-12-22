# AI Models Compare

Four Claude models got the same task: fix the bugs in `invoice_processor.py`
and extend the tests. Each result is on its own branch; `main` holds the
original code.

## Result: how easy is each fix for a human to read?

| | Haiku 5.5 | Sonnet 5.5 | Opus 5.5 | Opus 5.6 |
|---|---|---|---|---|
| Branch | `Model-Haiku5_5` | `Model-Sonnet5_5` | `Model-Opus5_5` | `Model-Opus5_6` |
| For a human reader | Very easy, shortest path | Easiest to understand, most to read | Good, tests denser | Hardest to follow |
| Bugs fixed (of 13) | 10 | 10 | 11 | 11 |
| Tests that fail on the original code | 12 of 16 | 20 of 30 | 27 of 40 | 29 of 38 |

The last row shows how many of each branch's tests go red when run against the
unfixed code on `main`. Those tests detect a bug; the rest also pass on the
original, so they only confirm what already worked.

**Sadly, in this task Opus 5.6 cost us readability as human readers. Easy to
read and thorough did not go together here: the two Opus branches fix and test
the most, and are the harder ones to follow.**

I found the Opus 5.6 code hard to follow, so I asked Claude Fable 5.2 for a
review, and it came to the same conclusion. This is one run per model on one
small file, so it says little about the models in general.

This repo might grow with further tasks. Feel free to fork or reuse it.
