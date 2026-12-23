"""Writes examples/parcel-api: a second made-up company whose files look nothing like the sample data.

It shows and tests triage.yaml: CSV files, other column names, other error codes, a /v2 prefix, cursor paging.
"""
import csv
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "examples" / "parcel-api"
START = datetime(2026, 11, 3, 9, tzinfo=timezone.utc)

SPEC = """openapi: 3.1.0
info: {title: Wrenfold Parcel API, version: "2"}
servers: [{url: "https://api.wrenfold.example/v2"}]
components:
  parameters:
    Cursor: {name: cursor, in: query, schema: {type: string}}
    Limit: {name: limit, in: query, schema: {type: integer, minimum: 1, maximum: 50}}
  schemas:
    State: {type: string, enum: [created, moving, delivered]}
paths:
  /parcels:
    parameters: [{$ref: "#/components/parameters/Cursor"}, {$ref: "#/components/parameters/Limit"}]
    get:
      summary: List parcels
      parameters: [{name: state, in: query, schema: {$ref: "#/components/schemas/State"}}]
      responses: {"200": {description: OK}}
  /parcels/{parcelId}:
    get: {summary: Get one parcel, responses: {"200": {description: OK}}}
  /labels:
    post: {summary: Make a label, responses: {"201": {description: Made}}}
  /webhooks:
    get: {summary: List webhooks, responses: {"200": {description: OK}}}
"""
SETTINGS = """spec: spec.yaml
docs: handbook

accounts:
  file: customers.csv
  columns: {account_id: Customer No, company: Customer, plan: Tier, monthly_quota: Included calls, quota_used: Calls this month, rate_limit_per_minute: Per minute, enabled_features: Add-ons}
keys:
  file: keys.csv
  columns: {account_id: Customer No, key_id: Key, expires_at: Valid until}
logs:
  file: requests.csv
  columns: {time: ts, account_id: cust, method: verb, path: url, status: http, request_id: trace, error_code: err, latency_s: secs}
  error_codes: {TOKEN_OLD: expired_key, SLOW_DOWN: rate_limited, NO_CALLS_LEFT: quota_exceeded, BAD_FIELD: invalid_parameter, 403: plan_feature_required}
tickets:
  file: tickets.csv
  columns: {id: Case, account_id: Customer No, subject: Title, body: Text, created_at: Opened}

exports:
  file: report-files.csv
  columns: {export_id: File No, account_id: Customer No, state: Status, requested_at: Ordered, ready_at: Finished, rows_expected: Lines due, rows_written: Lines in file}
  states: {DONE: ready, IN PROGRESS: running, BROKEN: failed}
platform:
  file: portal-compare.csv
  columns: {account_id: Customer No, record_id: Parcel, field: Item, platform_value: Portal, api_value: API, platform_changed_at: Portal changed, api_checked_at: Checked}

features:
  webhooks: [/webhooks]
failure_docs:
  auth: [access.md#tokens-run-out]
settings:
  page_parameter: cursor
  first_page: ""
  not_filters: [limit]
  api_delay_hours: 2
"""
DOCS = {
    "access.md": "# Access\n\nEvery call needs a token.\n\n## Tokens run out\n\nA token works for 90 days. After that, calls fail with `TOKEN_OLD`. Make a new one in Settings.\n",
    "guides/reading-lists.md": "---\ntitle: Lists\n---\n# Reading lists\n\nA list returns up to 50 parcels and a `next` value. Send it as `cursor` to get more. Stop when `next` is empty.\n\n"
                               "```bash\n# This comment is not a heading\ncurl https://api.wrenfold.example/v2/parcels\n```\n\n### Filter by state\n\nUse `created`, `moving` or `delivered`.\n",
    "limits.md": "# Limits\n\nBasic allows 20 calls a minute and Plus allows 100. Above that, calls fail with `SLOW_DOWN`. Wait for the next minute.\n\n## Monthly calls\n\nWhen the calls in your tier are used up, calls fail with `NO_CALLS_LEFT` until the first of the month.\n",
    "reports.md": "# Reports\n\nA report file holds every parcel you asked for. Its status is DONE when it is complete.\n",
    "portal.md": "# Portal and API\n\nThe API follows the portal within 2 hours.\n",
    "webhooks.md": "# Webhooks\n\nWebhooks are an add-on. Without it, calls to `/webhooks` return 403. Ask your account manager about add-ons.\n",
}


def write(name: str, head: list[str], rows: list) -> None:
    with (OUT / name).open("w", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerows([head, *rows])


def build() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "triage.yaml").write_text(SETTINGS)
    (OUT / "spec.yaml").write_text(SPEC)
    for name, text in DOCS.items():
        path = OUT / "handbook" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    write("customers.csv", ["Customer No", "Customer", "Tier", "Included calls", "Calls this month", "Per minute", "Add-ons"], [
        ["W-4401", "Osterlind Books", "Basic", "5,000", "812", 20, ""], ["W-4402", "Pell & Mako", "Basic", "5,000", "5,000", 20, ""],
        ["W-4403", "Dunmarrow Tea", "Plus", "50,000", "9,120", 100, "webhooks"]])
    write("keys.csv", ["Customer No", "Key", "Valid until"], [["W-4401", "tok-a1", "2027-01-20"], ["W-4402", "tok-b1", "2027-01-05"], ["W-4403", "tok-c1", "2026-11-02"]])
    calls = []

    def call(minutes, cust, url, http=200, err="", secs="0.21", verb="get", seconds=0):
        ts = START + timedelta(minutes=minutes, seconds=seconds)
        calls.append([ts.strftime("%Y-%m-%d %H:%M:%S"), cust, verb, "/v2" + url, http, str(uuid.UUID(int=0xA1B2C3D4 << 96 | 0x4000 << 64 | 0x8000 << 48 | len(calls) + 1)), err, secs])
    for i in range(28):  # Over 20 a minute.
        call(0, "W-4401", f"/parcels/P{7000 + i}", *((200, "") if i < 20 else (429, "SLOW_DOWN")), seconds=i)
    for i in range(3):
        call(30 + i, "W-4401", "/webhooks", 403)
        call(40 + i, "W-4402", "/parcels?state=moving", 429, "NO_CALLS_LEFT")
        call(50 + i, "W-4403", "/parcels?limit=50", 401, "TOKEN_OLD")
        call(-60 + i, "W-4403", "/parcels?state=delivered&limit=50")
        call(60 + i, "W-4401", "/parcels?state=lost", 400, "BAD_FIELD")
    calls.append(["not a time", "W-4401", "get", "/v2/parcels", 200, "", "", ""])
    write("requests.csv", ["ts", "cust", "verb", "url", "http", "trace", "err", "secs"], calls)
    write("tickets.csv", ["Case", "Customer No", "Title", "Text", "Opened"], [
        ["881", "W-4401", "Some parcels come back empty", "When our morning job runs, the last few parcels have no data.\nThe first ones are fine.", "2026-11-03 09:20"],
        ["882", "W-4402", "Nothing loads", "Your API stopped for us today.", "2026-11-03 10:00"],
        ["883", "W-4403", "Only 50 delivered parcels", "We sent far more than that last month. Where are the others?", "2026-11-03 08:30"],
        ["884", "W-4403", "Refused since this morning", "Same code as yesterday.", "2026-11-03 10:30"],
        ["885", "W-4403", "P8123 state", "The portal says delivered. Your API still says moving.", "2026-11-03 08:40"],
        ["886", "W-4401", "October file is short", "Around half of our parcels are in it.", "2026-11-03 09:25"]])
    write("report-files.csv", ["File No", "Customer No", "Status", "Ordered", "Finished", "Lines due", "Lines in file"], [
        ["RF-71", "W-4401", "DONE", "2026-11-02 15:00", "2026-11-02 15:20", "1,204", "611"], ["RF-72", "W-4402", "DONE", "2026-11-02 16:00", "2026-11-02 16:05", "88", "88"]])
    write("portal-compare.csv", ["Customer No", "Parcel", "Item", "Portal", "API", "Portal changed", "Checked"], [
        ["W-4403", "P8123", "state", "delivered", "moving", "2026-11-02 18:00", "2026-11-03 08:35"], ["W-4402", "P9001", "state", "delivered", "moving", "2026-11-02 18:00", "2026-11-03 08:35"]])


if __name__ == "__main__":
    build()
    print(f"Wrote {OUT}")
