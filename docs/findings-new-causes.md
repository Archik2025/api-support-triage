# What the test of the new causes showed

Run on 22 December 2026, on the 52 main tickets, once each way, with claude-sonnet-4-6. The tool and its instructions did not change during the run. Full table: [results-dev.md](results-dev.md).

**It met the pass mark, with nothing to spare on correct causes.**

| Pass mark, set before the run | Result |
|---|---|
| At least 50 of 52 causes right | 50 |
| No fewer than Claude alone | Claude alone got 49 |
| Every must-escalate ticket escalated | 25 of 25. Claude alone: 24 |
| At least 25% fewer tokens, typical ticket | 48% fewer: 50,204 against 97,101 |
| At least 25% fewer tokens, in total | 49% fewer: 2,816,071 against 5,493,552 |

## What the tool adds

- **Less work for the assistant.** About half the tokens, and 34 seconds against 41 for a typical ticket. It was slower on 12 tickets and used more tokens on 3.
- **Proof.** It cited all the expected proof on 47 of 48 tickets. Claude alone did on 21, mostly because it did not cite the doc section we expected.
- **Routing.** Claude alone missed the pasted API key in T-004, and escalated T-006 without need. With the tool, every route was right.

## What it does not add

- **It is not clearly better at finding the cause.** 50 against 49 could be chance.
- **On the 12 tickets for the new causes, both ways got 12 of 12.** The tool's gain there is tokens and proof.

## The two misses

T-012 (key sent in the URL) and T-015 (too many calls in a minute) were both answered as `how_to`. Claude alone missed the same two, with another label. In all four answers the explanation and the advice to the customer were right. The customer asks "what should I do?", so the label is easy to confuse. Before the causes were merged, both tickets were labelled correctly.

**Fixed after the run.** `check_answer` now refuses `how_to` when the cited evidence proves a failure. It names the cause that fits, and says to drop the evidence if it is unrelated.

A retest of five tickets got all five right: T-012, T-015, and three real how-to questions (T-009, T-035, T-036). Typical cost rose for some, such as T-012, from about 63,000 tokens to 93,000, because Claude had to answer twice. T-036 still listed an unrelated export in its final evidence, which the check would refuse, so Claude does not always return exactly what it checked.

**The 50 of 52 above is from before this fix.** The fix was made after seeing those two tickets, so the retest cannot be added to the score. Only the holdout can show if it helps.

## Read these numbers with care

- The tickets, data and tool have the same author. Six of the 52 tickets were new to the tool, and all six were right both ways.
- One run each. A second run may differ by a ticket or two.
- "Claude alone" was given records already limited to the right customer. In real life someone has to do that first.
- The first version of the table said 3 replies from Claude alone broke a rule. All three were false alarms, such as "we have raised this with our engineers". The reply check was corrected, and the table now shows 0 for both.
- Two items of evidence with the tool are counted as not real. Both are true facts written as sentences, with no ref.

## The holdout

Run on 22 December 2026 on 26 tickets that had never been scored, once each way, after the fix above. Table: [results-holdout.md](results-holdout.md).

| Target | Result with the tool |
|---|---|
| 85% or more correct causes | 26 of 26 |
| 5% or fewer wrong named causes | 0 |
| Every must-escalate ticket escalated | 13 of 13 |
| All cited evidence real | **Missed by one item:** 115 of 116. It was a true sentence about the message, with no ref |
| No other customer's data shown | 0 replies named another customer |

Claude alone also got 26 of 26, so the tool made no difference to finding the cause. It used 56% fewer tokens in total and cited all the expected proof on 23 of 24 tickets, against 12. The holdout is now used up. A new claim needs new tickets.
