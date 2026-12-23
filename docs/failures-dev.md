# Why the first design failed: main tickets

This is about the first design, where rules chose the cause. Those rules have been removed.

22 December 2026. 40 main tickets, no rules changed since they were written. The holdout has not been run.

| Ticket | Expected | Got | Reason |
|---|---|---|---|
| T-011 | auth | unknown | An outage three days earlier fits equally well. Recent failures get no extra weight |
| T-014 | rate_limit | how_to | The customer describes blank rows, not errors. A question mark then won over 59 rejected calls |
| T-020 | bad_request | rate_limit | A rate limit from five days earlier won over today's failures. Same recency problem |
| T-021 | bad_request | unknown | "batch size to 500" was read as error code 500 |
| T-023 | paging | how_to | "not in it" and "dropping" are not known ways to say results are missing |
| T-031 | data_quality | how_to | Duplicate records are not covered. **Missed escalation to the data team** |
| T-037 | how_to, escalate | how_to, draft | A stolen laptop holding a key is not on the security list. **Missed escalation to the support lead** |
| T-040 | unknown | plan_limit | The message has no support problem, but an old failure was used. It was still escalated correctly |

Right cause, but a required doc section was not cited: T-033 (slow responses), T-036 (bulk exports) and T-037 (exposed key).

## Patterns, most important first

1. **Two missed escalations.** The target is none.
2. **Old failures count as much as new ones** (T-011, T-020, T-040).
3. **A question mark can outweigh failing calls** (T-014).
4. **Numbers read as error codes** (T-021).
5. **Doc search picks weak matches** (T-023, T-031, T-036, T-037).
