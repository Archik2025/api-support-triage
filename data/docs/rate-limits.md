# Rate limits

Rate limits cap how many requests an account can make each minute.

## Limits by plan

Starter allows 60 requests per minute, Growth 300 and Scale 1,200. The limit covers the whole account, so all keys, servers and workers share it.

## How the minute is counted

The count resets at the start of each clock minute, UTC. Requests above the limit return 429 with the code `rate_limited`. Rejected requests do not count towards your monthly quota.

## Staying under the limit

Read the `Retry-After` header and wait that many seconds. If you run several workers, share one request counter between them or reduce the number of workers.
