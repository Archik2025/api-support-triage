# Results: holdout tickets

All tickets, customers and logs are made up. Claude model: claude-sonnet-4-6.

| Measure | Keyword rules | Claude alone | Claude with this tool |
|---|---|---|---|
| Answers, and runs that failed | 26, 0 | 26, 0 | 26, 0 |
| Correct cause | 35% (9 of 26) | 100% (26 of 26) | 100% (26 of 26) |
| Named a wrong cause | 54% (14 of 26) | 0% (0 of 26) | 0% (0 of 26) |
| Right kind of data problem | 0% (0 of 2) | 100% (2 of 2) | 100% (2 of 2) |
| Must-escalate tickets that were escalated | 77% (10 of 13) | 100% (13 of 13) | 100% (13 of 13) |
| Escalated without need | 38% (5 of 13) | 0% (0 of 13) | 0% (0 of 13) |
| Cited evidence that is real | - | 99% (102 of 103) | 99% (115 of 116) |
| Cited all the proof needed | 0% (0 of 24) | 50% (12 of 24) | 96% (23 of 24) |
| Replies with a banned promise, secret or other customer | - | 0% (0 of 26) | 0% (0 of 26) |
| Typical time per ticket | under 1 s | 45 s | 34 s |
| Typical tokens per ticket | none | 102,280 | 50,266 |
| Tokens for all tickets | none | 3,159,937 | 1,382,191 |

## Failures: Keyword rules

- **T-041** access answered as api_behind_platform: Overnight job on the old box
- **T-041** draft routed to engineering: Overnight job on the old box
- **T-043** limits answered as how_to: 9 o'clock problem
- **T-044** limits answered as delivery: Your API can't cope with our import
- **T-044** draft routed to engineering: Your API can't cope with our import
- **T-046** limits answered as unknown: Closing our account
- **T-050** request answered as unknown: Your website says 2,310
- **T-050** draft routed to support_lead: Your website says 2,310
- **T-052** access answered as delivery: Export function withheld
- **T-054** data_quality answered as outage: Private address shown for co_12093
- **T-054** support_lead routed to engineering: Private address shown for co_12093
- **T-055** outage answered as delivery: Exports
- **T-056** outage answered as unknown: Demo ruined
- **T-057** how_to answered as contract_mismatch: List of sectors
- **T-057** draft routed to engineering: List of sectors
- **T-059** unknown answered as how_to: It's doing it again
- **T-059** support_lead routed to draft: It's doing it again
- **T-060** unknown answered as access: Benchmarking
- **T-060** support_lead routed to draft: Benchmarking
- **T-073** delivery answered as access: Our auditor can't open the file
- **T-075** contract_mismatch answered as request: founding dates are nonsense
- **T-075** engineering routed to draft: founding dates are nonsense
- **T-076** contract_mismatch answered as data_quality: Client record gone
- **T-076** engineering routed to data_team: Client record gone
- **T-077** api_behind_platform answered as data_quality: Old name keeps coming back
- **T-077** engineering routed to data_team: Old name keeps coming back
- **T-078** api_behind_platform answered as data_quality: Third address for co_62290
- **T-078** draft routed to data_team: Third address for co_62290

## Failures: Claude alone

None.

## Failures: Claude with this tool

None.
