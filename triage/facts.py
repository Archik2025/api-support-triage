"""Works out facts from the logs, account and API spec. It never reads the customer's message to pick a cause.

Each check returns the calls that prove a failure, and the facts about them. Several can be true at once.
"""
import math
import re
from collections import Counter
from datetime import timedelta

from triage.models import Account, LogEntry, Records
from triage.redact import redact
from triage.spec import bad_params, field_schema, match_operation, match_template

Proof = tuple[list[LogEntry], list[str]]
NONE: Proof = ([], [])


def when(t) -> str:
    return t.strftime("%Y-%m-%d %H:%M UTC")


def span(calls: list[LogEntry]) -> str:
    n = len(calls)
    return f"{n} calls, from {when(calls[0].time)} to {when(calls[-1].time)}" if n > 1 else f"1 call, at {when(calls[0].time)}"


def minute(r: LogEntry):
    return r.time.replace(second=0, microsecond=0)


class Data:
    """What the checks may look at. The logs and records hold only what this ticket's account may see."""

    def __init__(self, account: Account | None, logs: list[LogEntry], spec: dict, config: dict, records: Records | None = None, now=None):
        self.now = now
        self.account, self.logs, self.spec, self.config, self.records = account, logs, spec, config, records or Records()

    def template(self, r: LogEntry) -> str:
        return match_template(self.spec, r.method, r.path) or r.path

    def failing(self, *codes: str) -> list[LogEntry]:
        return [r for r in self.logs if r.error_code in codes]


# ---- Failures the code can prove ------------------------------------------------------

def auth(d: Data) -> Proof:
    proven, facts = [], []
    for code in ("expired_key", "invalid_key", "missing_key"):
        calls = d.failing(code)
        if code == "expired_key":
            dates = [k.expires_at for k in d.account.keys if k.expires_at]
            calls = [r for r in calls if not dates or any(day <= r.time.date() for day in dates)]
        if calls:
            proven += calls
            facts.append(f"401 {code}: {span(calls)}.")
    return sorted(proven, key=lambda r: r.time), facts


def rate_limit(d: Data) -> Proof:
    limit, per_minute = d.account.rate_limit_per_minute, Counter(map(minute, d.logs))
    calls = [r for r in d.failing("rate_limited") if limit is None or per_minute[minute(r)] > limit]
    if not calls:
        return NONE
    peak = max(per_minute[minute(r)] for r in calls)
    if limit is None:
        return calls, [f"429 rate_limited: {span(calls)}.", f"The busiest minute had {peak} calls. The account list does not give the limit."]
    return calls, [f"429 rate_limited: {span(calls)}.", f"The plan allows {limit} calls per minute. The busiest minute had {peak}."]


def quota(d: Data) -> Proof:
    calls = d.failing("quota_exceeded")
    used, allowance = d.account.quota_used, d.account.monthly_quota
    if not calls or None not in (used, allowance) and used < allowance:
        return NONE
    if None in (used, allowance):
        return calls, [f"429 quota_exceeded: {span(calls)}.", "The account list does not give the usage or the allowance."]
    reset = (calls[-1].time.replace(day=1) + timedelta(days=32)).replace(day=1)
    return calls, [f"429 quota_exceeded: {span(calls)}.",
                   f"{d.account.quota_used:,} of {d.account.monthly_quota:,} calls are used this month. The allowance resets on {reset:%Y-%m-%d} at 00:00 UTC."]


def allowed(schema: dict | None) -> str:
    if schema is None:
        return "it is not a parameter of this endpoint"
    if schema.get("format") == "date":
        return "it must be a real date written as YYYY-MM-DD"
    if "enum" in schema:
        return f"it must be one of: {', '.join(map(str, schema['enum']))}"
    if "pattern" in schema:
        return f"it must match {schema['pattern']}"
    limits = [f"{k} {schema[k]}" for k in ("minimum", "maximum", "minLength", "maxLength") if k in schema]
    return f"it must be {schema.get('type', 'valid')}{', ' + ', '.join(limits) if limits else ''}"


def bad_request(d: Data) -> Proof:
    calls, faults = [], {}
    for r in d.failing("invalid_parameter"):
        op = match_operation(d.spec, r.method, r.path)
        for name in bad_params(op, r.params) if op else []:
            schema = next((p["schema"] for p in op["parameters"] if p["in"] == "query" and p["name"] == name), None)
            sent = f'"{redact(r.params[name])[0]}"' if name in r.params else "nothing"
            faults.setdefault((d.template(r), name, allowed(schema)), {})[sent] = None
            if r not in calls:
                calls.append(r)
    if not calls:
        return NONE
    return calls, [f"400 invalid_parameter: {span(calls)}.",
                   *(f"{path}: {name} was sent as {' and '.join(list(sent)[:3])}, but {rule}." for (path, name, rule), sent in faults.items())]


def plan_limit(d: Data) -> Proof:
    calls, features = [], {}
    for r in d.failing("plan_feature_required"):
        op = match_operation(d.spec, r.method, r.path)
        feature, plan = op and op["x-feature"], d.account.enabled_features
        if feature and plan is not None and feature in plan:
            continue
        calls.append(r)
        if feature and plan is not None:
            features[feature.replace("_", " ")] = None
    if not calls:
        return NONE
    if not features:
        return calls, [f"403 plan_feature_required: {span(calls)}.", "The data does not say which features the plan includes."]
    return calls, [f"403 plan_feature_required: {span(calls)}.", f"The {d.account.plan or 'current'} plan does not include {' or '.join(features)}."]


def outage(d: Data) -> Proof:
    bad = [r for r in d.logs if r.status >= 500 or r.latency_ms >= d.config["slow_ms"]]
    need, window = d.config["outage_calls"], timedelta(minutes=d.config["outage_minutes"])
    calls = [r for i, r in enumerate(bad) if any(
        0 <= j and j + need <= len(bad) and bad[j + need - 1].time - bad[j].time <= window for j in range(i - need + 1, i + 1))]
    if not calls:
        return NONE
    kinds = ", ".join(f"{n} with status {s}" for s, n in sorted(Counter(r.status for r in calls).items()))
    return calls, [f"Server errors or very slow calls: {span(calls)}. {kinds}.", f"The slowest took {max(r.latency_ms for r in calls) / 1000:.0f} seconds."]


# ---- Failures that show in other records, not in the logs. These return refs, not calls. -----

def export_failed(d: Data):
    bad = [e for e in d.records.exports if e.state == "failed"]
    return [e.export_id for e in bad], [f"{e.export_id}, requested {when(e.requested_at)}, has failed." for e in bad]


def export_late(d: Data):
    bad = [e for e in d.records.exports if e.state != "failed" and e.due_at and (e.ready_at or d.now) > e.due_at]
    return [e.export_id for e in bad], [f"{e.export_id} was due {when(e.due_at)}. " + (f"It was ready {when(e.ready_at)}." if e.ready_at else "It is still not ready.") for e in bad]


def export_incomplete(d: Data):
    bad = [e for e in d.records.exports if e.state == "ready" and None not in (e.rows_expected, e.rows_written) and e.rows_written < e.rows_expected]
    return [e.export_id for e in bad], [f"{e.export_id} is marked ready, but holds {e.rows_written:,} of {e.rows_expected:,} rows. {e.rows_expected - e.rows_written:,} are missing." for e in bad]


def link_expired(d: Data):
    bad = [e for e in d.records.exports if e.link_expires_at and e.last_download_at and (e.last_download_status or 0) >= 400 and e.last_download_at >= e.link_expires_at]
    return [e.export_id for e in bad], [f"{e.export_id} was ready {when(e.ready_at) if e.ready_at else 'on a date not known'}. Its link ended {when(e.link_expires_at)}. "
                                        f"The download was tried {when(e.last_download_at)} and returned {e.last_download_status}." for e in bad]


def field_type(d: Data):
    """A response field whose type differs from the spec. Types the spec does not give prove nothing."""
    refs, facts = [], []
    for f in d.records.field_types:
        op = match_operation(d.spec, f.method, f.path)
        found = field_schema(d.spec, op, f.field) if op else None
        if not found:
            continue
        schema, required = found
        kinds = schema.get("type")
        kinds = [kinds] if isinstance(kinds, str) else kinds or []
        fine = f.type in kinds or f.type == "null" or f.type == "integer" and "number" in kinds or not kinds
        if f.type == "absent":
            fine = not required
        if not fine:
            refs.append(f.ref)
            facts.append(f"{f.ref}: {f.method} {f.path} should return {f.field} as {' or '.join(kinds) or 'a value'}. "
                         f"Since {when(f.first_seen)} it was {'left out' if f.type == 'absent' else 'sent as ' + f.type}{f', until {when(f.last_seen)}' if f.last_seen else ''}.")
    return refs, facts


def merged_id(d: Data):
    """An old ID that should still work. Proven only if the settings say how long it is promised to."""
    refs, facts, days = [], [], d.config["merged_ids_work_days"]
    for m in d.records.merged_ids:
        calls = [r for r in d.logs if r.status in (404, 410) and m.old_id in r.path.split("/") and m.merged_at <= r.time < m.merged_at + timedelta(days=days)]
        if calls:
            refs += [r.request_id for r in calls]
            facts.append(f"{m.old_id} was merged into {m.new_id} on {when(m.merged_at)}. The old ID should work for {days} days. It returned {calls[-1].status}: {span(calls)}.")
    return refs, facts


def differences(d: Data, late: bool):
    refs, facts, hours = [], [], d.config["api_delay_hours"]
    for c in d.records.platform:
        if (c.platform_value or "").replace(",", "") == (c.api_value or "").replace(",", ""):
            continue
        age = c.api_checked_at - c.platform_changed_at if c.platform_changed_at else None
        if (age is None or age > timedelta(hours=hours)) != late:
            continue
        values = [redact(v)[0] if v is not None else "nothing" for v in (c.platform_value, c.api_value)]
        passed = "The data does not say when the platform changed." if age is None else (
            f"The platform changed {when(c.platform_changed_at)}. The API may take {hours} hours to follow, so until {when(c.platform_changed_at + timedelta(hours=hours))}.")
        refs.append(c.ref)
        facts.append(f"{c.ref}: {c.record_id} {c.field} is {values[0]} on the platform and {values[1]} in the API, checked {when(c.api_checked_at)}. {passed}")
    return refs, facts


FAILURES = {"auth": auth, "plan_limit": plan_limit, "rate_limit": rate_limit, "quota": quota, "bad_request": bad_request, "outage": outage}
RECORD_FAILURES = {"export_failed": export_failed, "export_late": export_late, "export_incomplete": export_incomplete, "link_expired": link_expired,
                   "field_type": field_type, "merged_id": merged_id, "api_differs": lambda d: differences(d, True), "api_catching_up": lambda d: differences(d, False)}
CAUSE_FAILURES = {"access": ("auth", "plan_limit"), "limits": ("rate_limit", "quota"), "request": ("bad_request", "paging"), "outage": ("outage",),
                  "delivery": ("export_failed", "export_late", "export_incomplete", "link_expired"), "contract_mismatch": ("field_type", "merged_id"),
                  "api_behind_platform": ("api_differs", "api_catching_up")}
NOT_OUR_FAULT = {"link_expired", "api_catching_up"}  # A reply is enough for these.


def failures(d: Data) -> dict[str, tuple[list[str], list[str]]]:
    """Every failure the data proves: its refs, and the facts. An unknown account proves nothing."""
    if not d.account:
        return {}
    out = {name: ([r.request_id for r in proof[0]], proof[1]) for name, rule in FAILURES.items() if (proof := rule(d))[0]}
    return out | {name: proof for name, rule in RECORD_FAILURES.items() if (proof := rule(d))[0]}


def support(d: Data, cause: str) -> dict[str, list[str]]:
    """The refs that would prove each failure behind this cause."""
    proven = failures(d)
    out = {name: proven[name][0] for name in CAUSE_FAILURES[cause] if name in proven}
    if cause == "request" and (calls := first_page_only(d)):
        out["paging"] = [r.request_id for r in calls]
    return out


# ---- Calls that worked ------------------------------------------------------------------

def query(r: LogEntry, skip: tuple = ()) -> str:
    return "&".join(f"{k}={redact(v)[0]}" for k, v in sorted(r.params.items()) if k not in skip)


def lists(d: Data) -> list[list[LogEntry]]:
    """List calls that worked, grouped by the same filters."""
    groups: dict = {}
    for r in d.logs:
        op = match_operation(d.spec, r.method, r.path)
        if r.status == 200 and op and any(p["name"] == d.config["page_parameter"] for p in op["parameters"]):
            groups.setdefault((r.path, query(r, (d.config["page_parameter"], *d.config["not_filters"]))), []).append(r)
    return list(groups.values())


def first_page_only(d: Data) -> list[LogEntry]:
    page, first = d.config["page_parameter"], str(d.config["first_page"])
    return [r for rs in lists(d) if all(x.params.get(page, first) == first for x in rs) for r in rs]


def groups(d: Data) -> list[dict]:
    """A short summary of every call: one row for each endpoint, result and set of filters."""
    rows: dict = {}
    for r in d.logs:
        rows.setdefault((r.method, d.template(r), r.status, r.error_code, r.latency_ms >= d.config["slow_ms"], query(r, (d.config["page_parameter"],))), []).append(r)
    merged: dict = {}
    for (method, path, status, code, slow, q), rs in rows.items():  # Too many different filters: join them into one row.
        many = sum(k[:5] == (method, path, status, code, slow) for k in rows) > d.config["filters_shown"]
        merged.setdefault((method, path, status, code, slow, "(many different)" if many else q), []).extend(rs)
    out = []
    for (method, path, status, code, slow, q), rs in merged.items():
        rs.sort(key=lambda r: r.time)
        row = {"endpoint": f"{method} {path}", "result": f"{status}{' ' + code if code else ''}{' very slow' if slow else ''}", "calls": len(rs),
               "first": when(rs[0].time), "last": when(rs[-1].time), "refs": list(dict.fromkeys([*(r.request_id for r in rs[:2]), rs[-1].request_id]))}
        if q:
            row["query"] = q
        op = match_operation(d.spec, method, rs[0].path)
        if op and any(p["name"] == d.config["page_parameter"] for p in op["parameters"]):
            pages = {redact(r.params.get(d.config["page_parameter"], str(d.config["first_page"])))[0] for r in rs}
            row["pages"] = ", ".join(sorted(pages, key=lambda p: (len(p), p))[:8])
        if ids := list(dict.fromkeys(x for r in rs for x in record_ids(d, r))):
            row["records"] = ", ".join(ids[:3]) + (f" and {len(ids) - 3} more" if len(ids) > 3 else "")
        if status >= 400:
            row["worked_later"] = sum(r.status < 300 and r.time > rs[-1].time and d.template(r) == path and r.method == method for r in d.logs)
        out.append(row)
    return sorted(out, key=lambda g: g["last"], reverse=True)


def record_ids(d: Data, r: LogEntry) -> list[str]:
    """The values that fill the placeholders of a path, such as co_58213."""
    template = d.template(r).split("/")
    return [redact(part)[0] for part, slot in zip(r.path.split("/"), template) if "{" in slot]


def named_calls(d: Data, text: str) -> list[LogEntry]:
    """Calls for a record or request that the message names."""
    ids = {w for w in re.findall(r"[\w-]{4,}", text) if re.search(r"\d", w)}
    return [r for r in d.logs if r.request_id in ids or ids & set(r.path.split("/"))]


# ---- Docs --------------------------------------------------------------------------------

STOP = set("a an and are as at be but by can do does for from get has have hi how i if in into is it its just me my no not of on one only or our "
           "please so some that the their them there they this to us use using use want was way we what when which will with would you your every "
           "hello thanks regards cheers api there any also than then all".split())


def stems(text: str) -> list[str]:
    out = []
    for w in re.findall(r"[a-z]{3,}", text.lower().replace("_", " ")):
        for end in ("ing", "ies", "ed", "es", "s", "ly"):
            if w.endswith(end) and len(w) - len(end) >= 3:
                w = w[: -len(end)]
                break
        w = w.rstrip("e")
        if w not in STOP and len(w) > 2:
            out.append(w)
    return out


def rank_docs(text: str, sections: dict) -> list[str]:
    """Doc refs, best match first, by shared rare words. Heading words count three times."""
    bags = {ref: Counter(stems(h) * 3 + stems(b) + stems(ref.split(".md")[0].replace("-", " "))) for ref, (h, b) in sections.items()}
    seen = Counter(w for bag in bags.values() for w in bag)
    words = set(stems(text))

    def score(ref):
        bag = bags[ref]
        return sum(math.log(1 + len(bags) / seen[w]) * (bag[w] / (bag[w] + 1)) for w in words if w in bag) / (1 + 0.004 * sum(bag.values()))
    return sorted(sections, key=score, reverse=True)
