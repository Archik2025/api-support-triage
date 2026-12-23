"""Checks that the inputs are valid and agree with each other. No model calls."""
import re
from collections import Counter, defaultdict
from pathlib import Path

from triage import data
from triage.spec import bad_params, field_schema, match_operation

PLAN_LIMITS = {"starter": (10_000, 60), "growth": (100_000, 300), "scale": (1_000_000, 1_200)}


def check_logs(spec, accounts, logs) -> list[str]:
    errors = []
    by_id = {a.account_id: a for a in accounts}
    if [r.time for r in logs] != sorted(r.time for r in logs):
        errors.append("logs: not in time order")
    for rid, n in Counter(r.request_id for r in logs).items():
        if n > 1:
            errors.append(f"logs: {rid} appears {n} times")
    accepted: dict = defaultdict(int)
    for r in logs:
        where = f"logs: {r.request_id}"
        account, op = by_id.get(r.account_id), match_operation(spec, r.method, r.path)
        if not account or not op:
            errors.append(f"{where} has an unknown {'account' if not account else 'endpoint'}")
            continue
        response = op["responses"].get(str(r.status))
        if response is None or (r.error_code not in response.get("x-error-codes", [None])):
            errors.append(f"{where} has status {r.status} with code {r.error_code}, which the spec does not list")
        ok = r.status in (200, 202)
        bad, has_feature = bad_params(op, r.params), op["x-feature"] in account.enabled_features
        if ok and bad:
            errors.append(f"{where} succeeded with bad parameters {bad}")
        if r.status == 400 and not bad:
            errors.append(f"{where} is a 400 but its parameters are valid")
        if ok and not has_feature or r.status == 403 and has_feature:
            errors.append(f"{where} does not match the account's plan")
        if ok and not any(k.created_at <= r.time.date() < k.expires_at for k in account.keys):
            errors.append(f"{where} succeeded without a working key")
        if r.error_code == "expired_key" and not any(k.expires_at <= r.time.date() for k in account.keys):
            errors.append(f"{where} says expired_key but no key had expired")
        if r.error_code == "quota_exceeded" and account.quota_used < account.monthly_quota:
            errors.append(f"{where} says quota_exceeded but quota is left")
        minute = (r.account_id, r.time.replace(second=0, microsecond=0))
        if r.error_code == "rate_limited" and accepted[minute] < account.rate_limit_per_minute:
            errors.append(f"{where} is rate_limited after only {accepted[minute]} calls that minute")
        accepted[minute] += r.status not in (401, 429)
        if ok and accepted[minute] > account.rate_limit_per_minute:
            errors.append(f"{where} succeeded above the rate limit")
    return errors


def check_records(spec, accounts, logs, records) -> list[str]:
    errors, by_id = [], {a.account_id: a for a in accounts}
    refs = [e.export_id for e in records.exports] + [x.ref for x in [*records.field_types, *records.platform]]
    errors += [f"records: {ref} appears {n} times" for ref, n in Counter(refs).items() if n > 1]
    for x in [*records.exports, *records.field_types, *records.merged_ids, *records.platform]:
        if x.account_id != "*" and x.account_id not in by_id:
            errors.append(f"records: unknown account {x.account_id}")
    for e in records.exports:
        if e.account_id in by_id and "exports" not in by_id[e.account_id].enabled_features:
            errors.append(f"records: {e.export_id} belongs to an account without exports")
        if not any(r.account_id == e.account_id and r.path == f"/exports/{e.export_id}" for r in logs):
            errors.append(f"records: {e.export_id} was never checked by its customer")
        if e.ready_at and not e.requested_at <= e.ready_at < (e.link_expires_at or e.ready_at.replace(year=9999)):
            errors.append(f"records: {e.export_id} has dates in the wrong order")
    for f in records.field_types:
        op = match_operation(spec, f.method, f.path)
        if not op or not field_schema(spec, op, f.field):
            errors.append(f"records: {f.ref} is about a field the spec does not describe")
    return errors


def check_docs(root: Path, spec: dict, sections) -> list[str]:
    errors = []
    pages = len(list((root / "docs").glob("*.md")))
    if not 10 <= pages <= 15:
        errors.append(f"docs: {pages} pages, expected 10 to 15")
    for ref, n in Counter(s[0] for s in sections).items():
        if n > 1:
            errors.append(f"docs: heading {ref} appears {n} times")
    errors += [f"docs: {ref} is empty" for ref, _, text in sections if not text]
    text = "\n".join(p.read_text() for p in (root / "docs").glob("*.md"))
    codes = {c for ops in spec["paths"].values() for op in ops.values()
             for r in op["responses"].values() for c in r.get("x-error-codes", [])}
    errors += [f"docs: error code {c} is not documented" for c in sorted(codes) if f"`{c}`" not in text]
    for method, path in re.findall(r"`(GET|POST) (/[^`?]*)", text):
        if not match_operation(spec, method, path):
            errors.append(f"docs: {method} {path} is not in the spec")
    return errors


def run(root: Path = data.DATA) -> tuple[list[str], str]:
    """Returns (errors, summary)."""
    try:
        spec, accounts, logs = data.load_spec(root), data.load_accounts(root), data.load_logs(root)
        tickets, sections, records = data.load_tickets(root), data.load_sections(root), data.load_records(root)
    except (OSError, ValueError) as e:
        return [f"could not read the data: {e}"], ""
    errors = check_docs(root, spec, sections)
    endpoints = sum(len(ops) for ops in spec["paths"].values())
    if not 10 <= endpoints <= 12:
        errors.append(f"spec: {endpoints} endpoints, expected 10 to 12")
    ids = {a.account_id for a in accounts}
    if len(accounts) != 15 or len(ids) != 15:
        errors.append(f"accounts: expected 15 different accounts, found {len(ids)}")
    for a in accounts:
        if (a.monthly_quota, a.rate_limit_per_minute) != PLAN_LIMITS[a.plan]:
            errors.append(f"accounts: {a.account_id} has limits that do not match its plan")
        if a.quota_used > a.monthly_quota:
            errors.append(f"accounts: {a.account_id} is over its quota")
        for k in a.keys:
            if (k.status == "expired") != (k.expires_at <= a.usage_as_of.date()) and k.status != "revoked":
                errors.append(f"accounts: {k.key_id} status does not match its expiry date")
    if not tickets:
        errors.append("tickets: none found")
    for tid, n in Counter(t.id for t in tickets).items():
        if n > 1:
            errors.append(f"tickets: {tid} appears {n} times")
    for t in tickets:
        if t.account_id not in ids:
            errors.append(f"tickets: {t.id} has an unknown account")
        elif not any(r.account_id == t.account_id and r.time <= t.created_at for r in logs):
            errors.append(f"tickets: {t.id} has no logs before it was created")
    errors += check_logs(spec, accounts, logs) + check_records(spec, accounts, logs, records)
    summary = (f"{endpoints} endpoints, {len(sections)} doc sections, {len(accounts)} accounts, "
               f"{len(logs)} log lines, {len(tickets)} tickets")
    return errors, summary
