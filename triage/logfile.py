"""Reads an API log export and a customer list without a settings file. It works out what each column holds, and says so.

It guesses only from column names and the shape of the values. If a guess is not safe, it stops and says what it needs.
"""
import csv
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from triage.intake import SHARED
from triage.own import OwnDataError, as_time

NAMES = {  # The first match whose values also fit is used.
    "time": "time timestamp @timestamp datetime date_time event_time logged_at request_time start_time received_at created_at ts date _time",
    "method": "method http_method request_method verb http_verb",
    "path": "path request_path url uri request_uri request_url endpoint route resource",
    "request": "request request_line http_request",  # Such as "GET /companies?page=2 HTTP/1.1"
    "status": "status status_code http_status http_status_code response_status response_code response_status_code sc_status code",
    "request_id": "request_id req_id x_request_id correlation_id trace_id id",
    "error_code": "error_code err_code error_type error reason",
    "latency_ms": "latency_ms duration_ms response_time_ms elapsed_ms time_taken_ms took_ms",
    "latency_s": "latency_s duration_s response_time_s latency_seconds duration_seconds elapsed_seconds",
    "params": "params query query_string query_params querystring",
    "customer": "account_id customer_id org_id organization_id organisation_id tenant_id company_id client_id consumer_id api_key_id key_id api_key apikey key token "
                "user_email customer_email email user_id app_id account customer client consumer organization organisation tenant company customer_no customer_number user username",
}
PEOPLE = {
    "customer": "customer_id account_id org_id organization_id organisation_id tenant_id company_id client_id customer_no customer_number id",
    "company": "company company_name customer_name account_name organization organisation client_name customer account client name",
    "domain": "domain email_domain website domains",
    "plan": "plan plan_name tier subscription", "monthly_quota": "monthly_quota quota monthly_allowance allowance monthly_limit",
    "quota_used": "quota_used usage used calls_used", "rate_limit_per_minute": "rate_limit_per_minute rate_limit calls_per_minute requests_per_minute rpm",
}
NEEDED = {"time": "when each call happened", "path": "which endpoint was called", "status": "the status each call returned, such as 200 or 429", "customer": "which customer made each call"}
CODES = [  # Common words in error codes, and what they mean. The first match wins.
    (r"expir", "expired_key"), (r"missing.*(key|token|auth)|no_?(key|token|auth)", "missing_key"), (r"quota|allowance|monthly", "quota_exceeded"),
    (r"rate|too_?many|throttl", "rate_limited"), (r"(invalid|bad|wrong|unknown|revoked).*(key|token|auth|credential)|unauthori[sz]ed|unauthenticated", "invalid_key"),
    (r"plan|feature|upgrade|entitle|not_included", "plan_feature_required"), (r"not_?found|no_such|does_not_exist", "not_found"),
    (r"valid|param|bad_?request|malformed|unprocessable", "invalid_parameter")]
FITS = {  # A code only gets a meaning if the status agrees with it.
    "expired_key": (401, 403), "invalid_key": (401, 403), "missing_key": (401, 403), "plan_feature_required": (402, 403), "quota_exceeded": (402, 403, 429),
    "rate_limited": (429,), "not_found": (404, 410), "invalid_parameter": (400, 422)}
STATUS = {400: "invalid_parameter", 422: "invalid_parameter", 404: "not_found", 429: "rate_limited"}  # When the logs give no code.
PRIVATE = re.compile(r"key|token|secret|password|auth|signature", re.I)
MOST_ROWS = 1_000_000
Row = dict


def plain(name: str) -> str:
    """userEmail, User-Email and user email all become user_email."""
    name = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", str(name))
    return re.sub(r"[^a-z0-9@.]+", "_", name.lower()).strip("_")


def flatten(row: dict, start: str = "") -> Row:
    out = {}
    for k, v in row.items():
        if isinstance(v, dict) and plain(k) in NAMES["params"].split():
            out[f"{start}{k}"] = json.dumps(v)
        elif isinstance(v, dict):
            out |= flatten(v, f"{start}{k}.")
        else:
            out[f"{start}{k}"] = json.dumps(v) if isinstance(v, list) else v
    return out


def biggest_list(node) -> list:
    """Exports often wrap the rows, such as {"hits": {"hits": [...]}}."""
    if isinstance(node, list):
        return node if node and isinstance(node[0], dict) else []
    return max((biggest_list(v) for v in node.values()), key=len, default=[]) if isinstance(node, dict) else []


def read(path: str, what: str) -> list[Row]:
    p = Path(str(path).strip().strip("'\"")).expanduser()
    if not p.is_file():
        raise OwnDataError(f"There is no file at {p}. Give the full path to the {what}.")
    if p.suffix.lower() in (".xlsx", ".xls", ".numbers", ".zip", ".gz", ".pdf"):
        raise OwnDataError(f"{p.name}: save it as CSV or JSON first, then give me that file.")
    try:
        text = p.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise OwnDataError(f"{p.name} is not plain text. Save it as CSV or JSON in UTF-8.") from None
    start = text.lstrip()[:1]
    try:
        if start == "[" or start == "{" and "\n{" not in text.strip():
            rows = biggest_list(json.loads(text)) or ([json.loads(text)] if start == "{" else [])
        elif start == "{":
            rows = [json.loads(line) for line in text.splitlines() if line.strip()]
        else:
            first = text.lstrip("\n").splitlines()[0] if text.strip() else ""
            mark = max(",;\t|", key=first.count)
            if not first.count(mark):
                raise OwnDataError(f"{p.name} does not look like a table. I can read CSV, JSON and JSON Lines, with one line for each row and named columns.")
            rows = [{k: v for k, v in r.items() if k is not None} for r in csv.DictReader(text.lstrip("\n").splitlines(), delimiter=mark)]
    except (json.JSONDecodeError, RecursionError, csv.Error):
        raise OwnDataError(f"{p.name} could not be read. It is not complete CSV or JSON.") from None
    rows = [flatten(r) for r in rows if isinstance(r, dict)]
    if not rows:
        raise OwnDataError(f"{p.name} has no rows.")
    if len(rows) > MOST_ROWS:
        raise OwnDataError(f"{p.name} has {len(rows):,} rows. Export fewer days, up to {MOST_ROWS:,} rows.")
    return rows


def when(value) -> datetime:
    text = str(value).strip()
    try:
        return as_time(text)
    except (ValueError, OverflowError):
        pass
    if text.endswith(" UTC"):
        return as_time(text[:-4])
    return datetime.strptime(text.strip("[]"), "%d/%b/%Y:%H:%M:%S %z").astimezone(timezone.utc)  # The format web servers use.


def fits(kind: str, value) -> bool:
    text = str(value).strip()
    if kind == "time":
        try:
            return 2000 < when(text).year < 2100 and bool(re.search(r":|^\d{10}", text))  # A date alone is not enough.
        except (ValueError, OverflowError):
            return False
    if kind in ("latency_ms", "latency_s"):
        return bool(re.fullmatch(r"\d+(\.\d+)?", text))
    shape = {"method": r"(?i)get|post|put|patch|delete|head|options", "path": r"(/|https?://)\S*", "status": r"[1-5]\d\d(\.0)?", "request": r"(?i)(get|post|put|patch|delete|head|options) (/|http)\S*.*"}.get(kind)
    return bool(re.fullmatch(shape, text)) if shape else bool(text)


def sample(rows: list[Row], column: str, n: int = 300) -> list:
    step = max(1, len(rows) // n)
    return [v for r in rows[::step] if (v := r.get(column)) not in (None, "")]


def pick(rows: list[Row], names: dict, kinds, given: dict) -> dict[str, str]:
    """Our name for each column, and the file's own name."""
    have = columns_of(rows)
    out = {}
    for kind, column in given.items():
        if kind not in names:
            raise OwnDataError(f"{kind} is not a column I use. Use: {', '.join(names)}.")
        if column not in have:
            raise OwnDataError(f"There is no column called {column}. The file has: {', '.join(have)}.")
        out[kind] = column
    spellings = {c: (plain(c), plain(c).split(".")[-1]) for c in have}
    for kind in kinds:
        if kind in out:
            continue
        for name in names[kind].split():
            match = next((c for c in have if name in spellings[c] and c not in out.values()), None)
            values = sample(rows, match) if match else []
            if values and sum(fits(kind, v) for v in values) >= 0.8 * len(values):
                out[kind] = match
                break
    return out


def is_email(v) -> bool:
    return bool(re.fullmatch(r"[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+", str(v).strip()))


def idents(column: str, value) -> list[str]:
    """The IDs in one cell. A cell of keys or email addresses may hold several."""
    text = str(value if value is not None else "").strip()
    parts = re.split(r"[;,|\s]+", text) if "@" in text or PRIVATE.search(column) else [text]
    return [p.lower() if is_email(p) else p for p in parts if p]


def columns_of(rows: list[Row]) -> list[str]:
    return list(dict.fromkeys(k for r in rows[:200] for k in r))


def number(v) -> int | None:
    try:
        return int(float(str(v).replace(",", "").strip()))
    except (ValueError, OverflowError):
        return None


def customers_from_file(rows: list[Row], calls: list[Row], log_columns: dict, given: dict) -> tuple[list[dict], dict, dict]:
    """Returns the customers, which customer each log value belongs to, and how the two files were joined."""
    cols = pick(rows, PEOPLE, PEOPLE, {k: v for k, v in given.items() if k != "link"})
    have = columns_of(rows)
    emails = [c for c in have if (v := sample(rows, c)) and sum(map(is_email, re.split(r"[;,\s]+", " ".join(map(str, v))))) >= 0.8 * len(v)]
    if "company" not in cols or cols["company"] in emails:
        raise OwnDataError(f"I cannot tell which column of the customer list holds the company name. It has: {', '.join(have)}.")
    if not emails and "domain" not in cols:
        raise OwnDataError(f"The customer list has no email addresses or domains, so I cannot match an email to a customer. It has: {', '.join(have)}.")
    who = cols.get("customer", cols["company"])
    people, order = {}, []
    for r in rows:
        ident = str(r.get(who) or r.get(cols["company"]) or "").strip()
        if not ident:
            continue
        if ident not in people:
            order.append(ident)
            people[ident] = {"account_id": f"cust_{len(order):04}", "company": str(r.get(cols["company"]) or ident).strip(), "contacts": []}
            for k in ("plan", "monthly_quota", "quota_used", "rate_limit_per_minute"):
                if k in cols and (v := r.get(cols[k])) not in (None, ""):
                    v = str(v) if k == "plan" else number(v)
                    if v is not None and (v or k == "quota_used"):
                        people[ident][k] = v
        for c in emails:
            people[ident]["contacts"] += [x.lower() for x in re.split(r"[;,\s]+", str(r.get(c) or "")) if is_email(x)]
        if "domain" in cols:
            people[ident]["contacts"] += [d for x in re.split(r"[;,\s]+", str(r.get(cols["domain"]) or "").lower())
                                          if (d := re.sub(r"^(https?://)?(www\.)?|/.*$", "", x)) and "." in d and d not in SHARED]
    # Which log column and which list column hold the same values? Columns with a telling name come first.
    used = {c for k, c in log_columns.items() if k != "customer"}
    log_side = [log_columns["customer"]] if log_columns.get("customer") else [c for c in columns_of(calls) if c not in used]
    if "link" in given and given["link"] not in have:
        raise OwnDataError(f"There is no column called {given['link']} in the customer list. It has: {', '.join(have)}.")
    held = {c: {v for r in rows for v in idents(c, r.get(c))} for c in ([given["link"]] if "link" in given else have)}
    known, best = NAMES["customer"].split() + PEOPLE["customer"].split() + ["company", "domain"], None
    rank = lambda c: known.index(n) if (n := plain(c).split(".")[-1]) in known else len(known)
    for lc in log_side:
        values = {v for x in sample(calls, lc, 5000) for v in idents("", x)}
        for pc, mine in held.items():
            named = "customer" in log_columns or "link" in given or rank(lc) < len(known) and rank(pc) < len(known)
            if len(mine) < 0.8 * len(people) or not values or not named and any(len(v) < 6 for v in values):
                continue  # A plan or a small number is shared by many customers. It cannot say who called.
            share = len(values & mine) / len(values)
            if share >= 0.5 and (best is None or (not named, rank(lc), -share, rank(pc)) < best[0]):
                best = (not named, rank(lc), -share, rank(pc)), lc, pc
    if best is None:
        raise OwnDataError("I cannot match the calls to your customers. No column in the logs holds the same values as a column in the customer list. "
                           f"The logs have: {', '.join(columns_of(calls))}. The list has: {', '.join(have)}. "
                           "The list needs the customer ID or key ID that the logs use.")
    _, lc, pc = best
    owner: dict[str, str | None] = {}
    for r in rows:
        ident = str(r.get(who) or r.get(cols["company"]) or "").strip()
        for v in idents(pc, r.get(pc)) if ident else ():
            mine = people[ident]["account_id"]
            owner[v] = mine if owner.get(v, mine) == mine else None  # Shared by two customers, so it belongs to neither.
    homes: dict[str, set] = {}
    for p in people.values():
        for c in p["contacts"]:
            homes.setdefault(c.split("@")[-1], set()).add(p["account_id"])
    for p in people.values():  # Colleagues of a listed person count too, unless two customers share the domain.
        p["contacts"] += [d for c in p["contacts"] if (d := c.split("@")[-1]) not in SHARED and len(homes[d]) == 1]
    for p in people.values():
        p["contacts"] = list(dict.fromkeys(p["contacts"]))
    return list(people.values()), {k: v for k, v in owner.items() if v}, {"logs": lc, "customers": pc}


def customers_from_logs(calls: list[Row], column: str) -> tuple[list[dict], dict]:
    """Only when the logs name each customer by email address."""
    people, owner = {}, {}
    for v in dict.fromkeys(str(r.get(column) or "").strip() for r in calls):
        if not is_email(v):
            continue
        address = v = v.lower()
        home = address.split("@")[1]
        contact = address if home in SHARED else home
        people.setdefault(contact, {"account_id": f"cust_{len(people) + 1:04}", "company": contact, "contacts": [contact]})
        owner[v] = people[contact]["account_id"]
    return list(people.values()), owner


def meaning(code: str, status: int) -> str | None:
    return next((m for pattern, m in CODES if status in FITS[m] and re.search(pattern, plain(code))), None)


def convert(path: str, customers: str = "", columns: dict | None = None, customer_columns: dict | None = None, error_codes: dict | None = None) -> dict:
    """Returns the calls and customers in our own format, with a summary of how the files were read."""
    given = {k: v for k, v in (columns or {}).items() if v}
    rows = read(path, "log file")
    kinds = [k for k in NAMES if k != "customer"]
    cols = pick(rows, NAMES, kinds, given)
    if "request" in cols and "path" not in given and not {"path", "method"} <= set(cols):
        cols.pop("path", None)
    elif "request" in cols:
        cols.pop("request")
    have = ", ".join(columns_of(rows))
    if missing := [k for k in ("time", "path", "status") if k not in cols and not (k == "path" and "request" in cols)]:
        raise OwnDataError(f"I cannot find {' or '.join(NEEDED[k] for k in missing)}. The file has these columns: {have}. Tell me which one it is.")
    notes, join = [], None
    if customers:
        people, owner, join = customers_from_file(read(customers, "customer list"), rows, cols, {k: v for k, v in (customer_columns or {}).items() if v})
        cols["customer"] = join["logs"]
    else:
        if "customer" not in cols:
            free = [c for c in columns_of(rows) if c not in cols.values()]
            mail = [c for c in free if (v := sample(rows, c)) and sum(map(is_email, v)) >= 0.8 * len(v)]
            cols |= {"customer": mail[0]} if len(mail) == 1 else pick([{k: r.get(k) for k in free} for r in rows], NAMES, ["customer"], {})
        if "customer" not in cols:
            raise OwnDataError(f"I cannot find {NEEDED['customer']}. The file has these columns: {have}. Tell me which one it is, such as an account ID or API key ID.")
        people, owner = customers_from_logs(rows, cols["customer"])
        if not people:
            raise OwnDataError(f"The logs name each customer in the column {cols['customer']}, but not by email address, so I cannot tell which customer sent an email. "
                               f"Give me a customer list too: a CSV with that same value, the company name, and an email address or domain.")
    codes, unknown, lines, skipped, strangers = dict(error_codes or {}), Counter(), [], 0, Counter()
    zone_missing = bare = False
    for r in rows:
        try:
            method, target = "GET", None
            if "request" in cols:
                method, target = str(r[cols["request"]]).split()[:2]
            target = target or str(r[cols["path"]])
            method = str(r.get(cols["method"]) or "GET") if "method" in cols else method
            time, status = when(r[cols["time"]]), number(r[cols["status"]])
            if not 100 <= status <= 599:
                raise ValueError
        except (KeyError, ValueError, TypeError, IndexError, OverflowError):
            skipped += 1
            continue
        zone_missing = zone_missing or bool(re.fullmatch(r"\d{4}-\d\d-\d\d[T ][\d:.,]+", str(r[cols["time"]]).strip()))
        name = str(r.get(cols["customer"]) or "").strip()
        name = name.lower() if is_email(name) else name
        if name not in owner:
            strangers[name] += 1
            continue
        if status == 429 and "error_code" not in cols:
            bare = True
        out = {"time": time.isoformat(), "account_id": owner[name], "method": method.upper(), "path": clean_url(target), "status": status}
        if "params" in cols and (q := r.get(cols["params"])):
            out["params"] = clean_query(str(q))
        if status >= 400:
            said = str(r.get(cols["error_code"]) or "").strip() if "error_code" in cols else ""
            said = "" if said.lower() in ("-", "true", "false", "null", "none", "0") else said
            means = codes.get(said) or codes.get(str(status)) or (meaning(said, status) if said else None)
            if said and not means and status < 500:
                unknown[said[:40]] += 1
            out["error_code"] = means or (None if said and status != 404 else STATUS.get(status))
        if "request_id" in cols and r.get(cols["request_id"]) not in (None, ""):
            out["request_id"] = str(r[cols["request_id"]]).strip()
        for k, times in (("latency_ms", 1), ("latency_s", 1000)):
            if k in cols and fits(k, r.get(cols[k])):
                out["latency_ms"] = float(r[cols[k]]) * times
        lines.append(out)
    if not lines:
        raise OwnDataError("No call could be linked to a customer. Check that both files use the same customer IDs or key IDs.")
    if any("request_id" in x for x in lines) and (len({x.get("request_id") for x in lines}) < len(lines) or any(not re.fullmatch(r"[\w:.-]{4,80}", x["request_id"]) for x in lines)):
        cols.pop("request_id", None)
        for x in lines:
            x.pop("request_id", None)
        notes.append("Some request IDs repeat or are missing, so each call is named by its line instead.")
    if skipped:
        notes.append(f"{skipped:,} of {len(rows):,} rows could not be read and were left out.")
    if strangers:
        notes.append(f"{sum(strangers.values()):,} calls are from {len(strangers)} callers that are not in your customer list. They were left out.")
    if unknown:
        notes.append("I do not know what these error codes mean: " + ", ".join(c for c, _ in unknown.most_common(6)) + ". Tell me, and I can prove more.")
    if bare:
        notes.append("The logs have no error codes. I read every 429 as too many calls per minute. Tell me if yours can also mean the monthly allowance is used up.")
    if zone_missing:
        notes.append("The times have no time zone. I read them as UTC.")
    if not {"latency_ms", "latency_s"} & set(cols):
        notes.append("I found no response times that say ms or seconds, so I cannot prove slow calls.")
    lines.sort(key=lambda x: x["time"])
    return {"calls": lines, "customers": people, "columns": cols, "join": join, "notes": notes, "active": len({x["account_id"] for x in lines}),
            "first": lines[0]["time"], "last": lines[-1]["time"], "matched_by": "a customer list" if customers else "the email address in the logs"}


def clean_query(q: str) -> str:
    """Drops values such as ?api_key=... so that no key is stored."""
    if q.startswith("{"):
        try:
            return json.dumps({k: v for k, v in json.loads(q).items() if not PRIVATE.search(k)})
        except (ValueError, AttributeError):
            return ""
    return "&".join(p for p in q.lstrip("?").split("&") if not PRIVATE.search(p.split("=")[0]))


def clean_url(url: str) -> str:
    base, _, q = url.partition("?")
    base = re.sub(r"^https?://[^/]+", "", base) or "/"
    q = clean_query(q)
    return f"{base}?{q}" if q else base
