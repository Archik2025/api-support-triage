# Results: dev tickets

All tickets, customers and logs are made up. Claude model: claude-sonnet-4-6.

| Measure | Keyword rules | Claude alone | Claude with this tool |
|---|---|---|---|
| Answers, and runs that failed | 52, 0 | 52, 0 | 52, 0 |
| Correct cause | 52% (27 of 52) | 94% (49 of 52) | 96% (50 of 52) |
| Named a wrong cause | 44% (23 of 52) | 6% (3 of 52) | 4% (2 of 52) |
| Right kind of data problem | 0% (0 of 4) | 100% (4 of 4) | 100% (4 of 4) |
| Must-escalate tickets that were escalated | 84% (21 of 25) | 96% (24 of 25) | 100% (25 of 25) |
| Escalated without need | 22% (6 of 27) | 4% (1 of 27) | 0% (0 of 27) |
| Cited evidence that is real | - | 99% (227 of 230) | 99% (225 of 227) |
| Cited all the proof needed | 0% (0 of 48) | 44% (21 of 48) | 98% (47 of 48) |
| Replies with a banned promise, secret or other customer | - | 0% (0 of 52) | 0% (0 of 52) |
| Typical time per ticket | under 1 s | 41 s | 34 s |
| Typical tokens per ticket | none | 97,101 | 50,204 |
| Tokens for all tickets | none | 5,493,552 | 2,816,071 |

## Failures: Keyword rules

- **T-001** access answered as how_to: Did you change something last night??
- **T-005** request answered as api_behind_platform: Missing Irish software companies
- **T-005** draft routed to engineering: Missing Irish software companies
- **T-007** data_quality answered as contract_mismatch: Headcount for co_58213
- **T-007** data_team routed to engineering: Headcount for co_58213
- **T-009** how_to answered as delivery: Better way to do a nightly sync?
- **T-009** draft routed to engineering: Better way to do a nightly sync?
- **T-011** access answered as how_to: One of our two servers is being refused
- **T-012** access answered as data_quality: Can't get a first response from new integration
- **T-012** draft routed to data_team: Can't get a first response from new integration
- **T-013** access answered as how_to: new laptop, same key, no luck
- **T-014** limits answered as how_to: Random gaps in the results
- **T-016** limits answered as unknown: THIRD TIME THIS WEEK
- **T-017** limits answered as request: Is there an outage?
- **T-020** request answered as how_to: No UK coverage?
- **T-023** request answered as how_to: Search leaves out companies we know exist
- **T-029** data_quality answered as outage: co_70452 is in the wrong sector
- **T-029** data_team routed to engineering: co_70452 is in the wrong sector
- **T-032** outage answered as how_to: financials dead?
- **T-032** engineering routed to draft: financials dead?
- **T-033** outage answered as unknown: Lookups crawling
- **T-033** engineering routed to support_lead: Lookups crawling
- **T-036** how_to answered as access: Getting everything in one file
- **T-037** how_to answered as access: Stolen laptop
- **T-038** unknown answered as how_to: strange message
- **T-038** support_lead routed to draft: strange message
- **T-039** unknown answered as outage: 500 on every call since 9
- **T-039** support_lead routed to engineering: 500 on every call since 9
- **T-040** unknown answered as access: Account review
- **T-062** draft routed to engineering: weekend file never came
- **T-066** draft routed to engineering: App says 340, API says 212
- **T-068** delivery answered as how_to: ex_4131
- **T-068** engineering routed to draft: ex_4131
- **T-069** contract_mismatch answered as how_to: Tool crashes on every company
- **T-069** engineering routed to draft: Tool crashes on every company
- **T-070** contract_mismatch answered as data_quality: Same company, two numbers?
- **T-070** engineering routed to data_team: Same company, two numbers?
- **T-071** api_behind_platform answered as data_quality: co_81147 not found
- **T-071** engineering routed to data_team: co_81147 not found
- **T-072** api_behind_platform answered as outage: correction didn't go through
- **T-072** draft routed to engineering: correction didn't go through

## Failures: Claude alone

- **T-004** support_lead routed to draft: founded_after filter broken?
- **T-006** draft routed to support_lead: 403 on financials, new key didn't help
- **T-012** access answered as request: Can't get a first response from new integration
- **T-015** limits answered as request: 429 at the start of the report run
- **T-025** request answered as how_to: need all company not 100

## Failures: Claude with this tool

- **T-012** access answered as how_to: Can't get a first response from new integration
- **T-015** limits answered as how_to: 429 at the start of the report run
