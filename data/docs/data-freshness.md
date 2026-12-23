# Data freshness

Records come from public registers and are refreshed on a schedule.

## Refresh schedule

Core company fields are refreshed every 7 days. Employee counts are refreshed every 90 days.

## Syncing only what changed

Call `GET /companies?updated_since=YYYY-MM-DD` with the date of your last sync. Read every page, then store the new date. This avoids downloading the full list again.

## Reporting a wrong or missing record

Send support the company ID, the field, the value you see and the value you expect, with a public source if you have one. The data team checks the record.

## Web app and API

The web app and the API show the same records. A change in the web app reaches the API within 24 hours.
