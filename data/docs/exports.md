# Bulk exports

Exports need the Scale plan.

## Creating an export

`POST /exports` with the same filters as `GET /companies`. It returns 202 and an `export_id`.

## Checking an export

Call `GET /exports/{export_id}` until `state` is `ready`, then use the `download_url`. Links work for 24 hours.

## Export records

`GET /exports/{export_id}` also shows `due_at`, `rows_expected` and `rows_written`. An export is ready by `due_at`, which is 6 hours after you create it. When `state` is `ready`, the two row counts are equal.

## Expired links

After 24 hours a download link returns 410. The file is not kept. Create a new export to get a new link.
