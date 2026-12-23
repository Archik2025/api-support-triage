# What the first comparison showed

22 December 2026. 40 main tickets, one run each, Claude Sonnet 4.6. All data is made up. Full table: [results-dev-first-design.md](results-dev-first-design.md).

**Claude alone chose the right cause on 39 of 40 tickets. With this tool it got 33.** The tool tells Claude to trust its cause, so Claude repeats the tool's mistakes.

| | Claude alone | Claude with this tool |
|---|---|---|
| Correct cause | 39 of 40 | 33 of 40 |
| Must-escalate tickets escalated | 16 of 16 | 15 of 16 |
| Escalated without need | 0 of 24 | 2 of 24 |
| Typical tokens per ticket | about 93,000 | about 45,000 |
| Typical time per ticket | 38 s | 24 s |

## Reading it fairly

- Claude alone was given a prepared folder: one customer's account and seven days of their logs. This project's code did that filtering. A real team would have to do it safely too.
- "Cited all the proof needed" (53% against 75%) flatters the tool. Claude alone always cited the right log lines. Its 17 misses are all a missing or different doc section, and it often cited the account or API spec instead.
- These are main tickets, one run each, written by the same author as the rules.

## Change of roles (approved 22 December 2026)

The rules should not choose the cause. The assistant is better at reading what a customer means.

1. The tool fetches only this customer's data, removes secrets and works out the facts, such as calls per minute against the limit.
2. The assistant chooses the cause.
3. The tool checks that choice: the evidence is real and fits the cause, nothing is promised, and no escalation is dropped.

**Set before testing:** keep the tool only if Claude with it gets at least 39 of 40 causes, escalates 16 of 16, and uses clearly fewer tokens than Claude alone. If not, say so and stop.

## Five-ticket trial of the new design

22 December 2026. T-011, T-014, T-031, T-037 and T-040, one run each. These were picked because the first design's rules got them wrong. Five tickets do not show that the bar is met.

| | Claude alone | First design | New design |
|---|---|---|---|
| Correct cause | 4 of 5 | 1 of 5 | 5 of 5 |
| Tokens, all five | 538,796 | 236,993 | 286,808 |
| Tokens, typical ticket | 84,812 | 44,287 | 60,319 |
| Time, typical ticket | 31 s | 26 s | 39 s |

The new design used more tokens than Claude alone on two of the five, T-011 and T-040. It was also slower on three of the five.

Offline, the expected answer passes the tool's check on all 40 main tickets, and the needed evidence is always in the case.

## Full run of the new design

22 December 2026. All 40 main tickets, one run each, same model, no failed runs. No code or instructions changed after the five-ticket trial. Full table: [results-dev-second-design.md](results-dev-second-design.md).

**It meets the bar.**

| | Bar | Result | Claude alone |
|---|---|---|---|
| Correct cause | 39 of 40 | 40 of 40 | 39 of 40 |
| Must-escalate tickets escalated | 16 of 16 | 16 of 16 | 16 of 16 |
| Tokens, typical ticket | 25% fewer | 38% fewer (58,000) | 93,000 |
| Tokens, all tickets | 25% fewer | 50% fewer (2.19 million) | 4.36 million |

Typical time was 33 seconds against 38. The tool used more tokens than Claude alone on 6 tickets, and took longer on 11.

### What this does and does not show

- **It does not show better accuracy.** One ticket more out of 40, in one run, could be chance.
- **It does show less work for the same accuracy.** Fewer tokens is the clearest gain.
- **The main tickets are not fresh.** The redesign was made after studying results on these tickets. The holdout is the fair test.
- The tickets and the tool have the same author. Real tickets will be messier.
- All 40 final answers pass the tool's check. No banned reply was found for either method, so this run does not show that the reply check prevents harm.
- Two of 195 evidence items were not refs. Both are in T-003 and are true account facts written as sentences. T-003 also cited a different doc section from the expected one.
