# Errors

Errors return a JSON body with `code`, `message` and `request_id`.

## Error codes

| Status | Code | Meaning |
|---|---|---|
| 400 | `invalid_parameter` | A parameter has the wrong name, type or format |
| 401 | `missing_key`, `invalid_key`, `expired_key` | The API key was not accepted |
| 403 | `plan_feature_required` | The endpoint is not in your plan |
| 404 | `not_found` | No record has that ID |
| 429 | `rate_limited` | Too many requests in the current minute |
| 429 | `quota_exceeded` | The monthly allowance is used up |
| 500 | `internal_error` | Something failed on our side |
| 503 | `service_unavailable` | The service cannot take the request right now |
| 504 | `timeout` | The request took longer than 30 seconds on our side |

## Two kinds of 429

Status 429 has two causes. Read the `code` field to tell them apart. `rate_limited` clears within a minute. `quota_exceeded` lasts until the monthly reset.

## Retrying safely

Retry 500, 503 and 504 with increasing waits: 1, 2, 4, then 8 seconds. Do not retry 400, 401 or 403 without changing the request.
