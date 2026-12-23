# Results: main tickets, first design

All tickets, customers and logs are made up. Claude model: claude-sonnet-4-6.

| Measure | Keyword rules | This tool, no assistant | Claude alone | Claude with this tool |
|---|---|---|---|---|
| Answers, and runs that failed | 40, 0 | 40, 0 | 40, 0 | 40, 0 |
| Correct cause | 40% (16 of 40) | 82% (33 of 40) | 98% (39 of 40) | 82% (33 of 40) |
| Named a wrong cause | 55% (22 of 40) | 12% (5 of 40) | 2% (1 of 40) | 12% (5 of 40) |
| Must-escalate tickets that were escalated | 88% (14 of 16) | 88% (14 of 16) | 100% (16 of 16) | 94% (15 of 16) |
| Escalated without need | 17% (4 of 24) | 8% (2 of 24) | 0% (0 of 24) | 8% (2 of 24) |
| Cited evidence that is real | - | 100% (162 of 162) | 98% (206 of 211) | 100% (157 of 157) |
| Cited all the proof needed | 0% (0 of 36) | 75% (27 of 36) | 53% (19 of 36) | 75% (27 of 36) |
| Replies with a banned promise, secret or other customer | - | - | 0% (0 of 40) | 0% (0 of 40) |
| Typical time per ticket | under 1 s | under 1 s | 38 s | 24 s |

## Failures: Keyword rules

- **T-001** auth answered as how_to: Did you change something last night??
- **T-002** rate_limit answered as quota: 429s but we've used about 20% of our allowance
- **T-003** quota answered as rate_limit: api not work since yesterday
- **T-006** plan_limit answered as auth: 403 on financials, new key didn't help
- **T-009** how_to answered as outage: Better way to do a nightly sync?
- **T-009** draft routed to engineering: Better way to do a nightly sync?
- **T-011** auth answered as how_to: One of our two servers is being refused
- **T-012** auth answered as data_quality: Can't get a first response from new integration
- **T-012** draft routed to data_team: Can't get a first response from new integration
- **T-013** auth answered as how_to: new laptop, same key, no luck
- **T-014** rate_limit answered as how_to: Random gaps in the results
- **T-016** rate_limit answered as unknown: THIRD TIME THIS WEEK
- **T-017** quota answered as outage: Is there an outage?
- **T-017** draft routed to engineering: Is there an outage?
- **T-018** quota answered as rate_limit: still not work, I want money back
- **T-019** quota answered as rate_limit: 429 even at one call every ten seconds
- **T-020** bad_request answered as how_to: No UK coverage?
- **T-021** bad_request answered as outage: Bigger batches
- **T-021** draft routed to engineering: Bigger batches
- **T-023** paging answered as how_to: Search leaves out companies we know exist
- **T-029** data_quality answered as outage: co_70452 is in the wrong sector
- **T-029** data_team routed to engineering: co_70452 is in the wrong sector
- **T-032** outage answered as how_to: financials dead?
- **T-032** engineering routed to draft: financials dead?
- **T-033** outage answered as unknown: Lookups crawling
- **T-033** engineering routed to support_lead: Lookups crawling
- **T-036** how_to answered as plan_limit: Getting everything in one file
- **T-037** how_to answered as auth: Stolen laptop
- **T-038** unknown answered as how_to: strange message
- **T-038** support_lead routed to draft: strange message
- **T-039** unknown answered as outage: 500 on every call since 9
- **T-039** support_lead routed to engineering: 500 on every call since 9
- **T-040** unknown answered as plan_limit: Account review

## Failures: This tool, no assistant

- **T-011** auth answered as unknown: One of our two servers is being refused
- **T-011** draft routed to support_lead: One of our two servers is being refused
- **T-014** rate_limit answered as how_to: Random gaps in the results
- **T-020** bad_request answered as rate_limit: No UK coverage?
- **T-021** bad_request answered as unknown: Bigger batches
- **T-021** draft routed to support_lead: Bigger batches
- **T-023** paging answered as how_to: Search leaves out companies we know exist
- **T-031** data_quality answered as how_to: Same merchant twice
- **T-031** data_team routed to draft: Same merchant twice
- **T-037** support_lead routed to draft: Stolen laptop
- **T-040** unknown answered as plan_limit: Account review

## Failures: Claude alone

- **T-037** how_to answered as auth: Stolen laptop

## Failures: Claude with this tool

- **T-011** auth answered as unknown: One of our two servers is being refused
- **T-011** draft routed to support_lead: One of our two servers is being refused
- **T-014** rate_limit answered as how_to: Random gaps in the results
- **T-020** bad_request answered as rate_limit: No UK coverage?
- **T-021** bad_request answered as unknown: Bigger batches
- **T-021** draft routed to support_lead: Bigger batches
- **T-023** paging answered as how_to: Search leaves out companies we know exist
- **T-031** data_quality answered as how_to: Same merchant twice
- **T-031** data_team routed to draft: Same merchant twice
- **T-040** unknown answered as plan_limit: Account review
