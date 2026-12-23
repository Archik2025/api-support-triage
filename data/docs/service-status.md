# Service status

How to tell a problem on our side from one in your request.

## Server errors

Status 500, 503 and 504 mean the problem is on our side. Your request does not need to change.

## Slow responses

Most requests finish in under 1 second. Requests are stopped at 30 seconds and return 504 with the code `timeout`.

## Reporting a problem

Send support the request IDs, the endpoint and the time the problem started in UTC.
