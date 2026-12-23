# Monthly quotas

Each plan includes a number of successful requests per calendar month.

## Quota by plan

Starter includes 10,000 requests per month, Growth 100,000 and Scale 1,000,000. Only requests that return status 200 or 202 count.

## When the quota runs out

Further requests return 429 with the code `quota_exceeded`. Waiting a few minutes does not help.

## Quota reset

The quota resets at 00:00 UTC on the first day of each month. Unused requests do not carry over.

## Checking your usage

Call `GET /usage` to see requests used and remaining. This call does not count towards the quota and works after the quota runs out.
