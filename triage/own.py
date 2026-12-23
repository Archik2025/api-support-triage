"""Loads a team's own spec, docs, accounts, logs and tickets. One triage.yaml says where they are and what the columns are called."""
import csv
import json
import re
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import yaml
from pydantic import ValidationError

from triage.intake import read_message
from triage.models import Account, Comparison, Export, FieldType, Key, LogEntry, MergedId, Records, Ticket
from triage.spec import field_schema, match_operation, normalise, resolve
from triage.zendesk import ZendeskError

SETTINGS = "triage.yaml"
CODES = ("expired_key", "invalid_key", "missing_key", "rate_limited", "quota_exceeded", "invalid_parameter", "plan_feature_required", "not_found")
FIELDS = {  # Our name for each column. True means it is needed.
    "accounts": {"account_id": True, "company": True, "plan": False, "monthly_quota": False, "quota_used": False, "rate_limit_per_minute": False,
                 "enabled_features": False, "account_manager": False, "contacts": False},
    "keys": {"account_id": True, "key_id": True, "status": False, "created_at": False, "expires_at": False},
    "logs": {"time": True, "account_id": True, "method": True, "path": True, "status": True, "request_id": False, "params": False, "error_code": False,
             "latency_ms": False, "latency_s": False},
    "tickets": {"id": True, "account_id": True, "subject": True, "body": True, "created_at": True},
    # The rest is optional. Each one lets the tool prove one more kind of failure.
    "exports": {"export_id": True, "account_id": True, "state": True, "requested_at": True, "due_at": False, "ready_at": False, "rows_expected": False,
                "rows_written": False, "link_expires_at": False, "last_download_at": False, "last_download_status": False},
    "field_types": {"account_id": True, "method": True, "path": True, "field": True, "type": True, "first_seen": True, "last_seen": False, "ref": False},
    "merged_ids": {"account_id": True, "old_id": True, "new_id": True, "merged_at": True},
    "platform": {"account_id": True, "record_id": True, "field": True, "platform_value": False, "api_value": False, "platform_changed_at": False,
                 "api_checked_at": True, "ref": False},
}
STATES = ("running", "ready", "failed")
TYPES = ("integer", "number", "string", "boolean", "array", "object", "null", "absent")
TOP = {"spec", "base_path", "docs", *FIELDS, "features", "failure_docs", "settings"}
EXTRA = {"logs": {"error_codes"}, "exports": {"states"}, "tickets": {"source", "account_from", "query", "limit", "folder"}}
SECTION_LIMIT = 4000

TEMPLATE = """# Tells API Support Triage where your data is. Paths start from this folder.
# On the left is our name for a column. On the right is yours. Delete the lines you do not have.
# Only spec or docs is truly needed. Accounts and logs let the tool prove a cause. Without them, delete those parts.
# In each part you keep, lines marked "needed" must stay. Times without a time zone are read as UTC.

spec: openapi.yaml            # needed. OpenAPI 3, as YAML or JSON
docs: docs                    # needed. A folder of Markdown files

accounts:
  file: accounts.csv          # needed. .csv, .json or .jsonl
  columns:
    account_id: account_id    # needed
    company: company          # needed
    plan: plan
    monthly_quota: monthly_quota
    quota_used: quota_used
    rate_limit_per_minute: rate_limit_per_minute
    enabled_features: enabled_features   # separated by ;
    contacts: contacts        # email addresses or domains, separated by ;. They link an email to its account

# Never put a full API key in this file. A short ID is enough.
#keys:
#  file: keys.csv
#  columns:
#    account_id: account_id   # needed
#    key_id: key_id           # needed
#    status: status
#    created_at: created_at
#    expires_at: expires_at

logs:
  file: logs.csv              # needed. One line for each API call
  columns:
    time: time                # needed
    account_id: account_id    # needed
    method: method            # needed
    path: path                # needed. It may include the ?query
    status: status            # needed
    request_id: request_id
    error_code: error_code
    latency_ms: latency_ms    # or latency_s, for seconds
  # Your error codes, or statuses if you have no codes, and what they mean. Allowed meanings:
  # expired_key, invalid_key, missing_key, rate_limited, quota_exceeded, invalid_parameter, plan_feature_required, not_found
  error_codes:
    #KEY_EXPIRED: expired_key
    #429: rate_limited

# For saved emails, replace this part with "folder: inbox". It reads .eml and .txt files.
# Leave this part out if your assistant will pass on messages from Gmail or a helpdesk.
# For Zendesk, replace this part with:
#   tickets:
#     source: zendesk
#     account_from: organization   # or requester. Its external_id in Zendesk must be your account_id
tickets:
  file: tickets.csv           # needed, unless you use Zendesk
  columns:
    id: id                    # needed
    account_id: account_id    # needed
    subject: subject          # needed
    body: body                # needed
    created_at: created_at    # needed

# Optional records. Each one lets the tool prove one more kind of problem.
# In field_types, merged_ids and platform, write * as the account_id only if every customer may see that line.
#exports:                     # late, failed or incomplete exports, and links that ended
#  file: exports.csv          # columns: export_id, account_id, state, requested_at, and if you have them due_at, ready_at,
#                             # rows_expected, rows_written, link_expires_at, last_download_at, last_download_status
#  states:                    # your words for running, ready and failed
#    DONE: ready
#field_types:                 # fields that differ from your spec. Never put values here, only types
#  file: field_types.csv      # columns: account_id, method, path (as in your spec), field, type, first_seen, last_seen
#merged_ids:                  # old IDs that should still work. Also set merged_ids_work_days below
#  file: merged_ids.csv       # columns: account_id, old_id, new_id, merged_at
#platform:                    # the same field in your web app and in your API
#  file: platform.csv         # columns: account_id, record_id, field, platform_value, api_value, platform_changed_at, api_checked_at

# Endpoints that need a feature, using the paths from your spec.
#features:
#  financials: ["/companies/{company_id}/financials"]

#settings:
#  page_parameter: page       # the query parameter that asks for the next page
#  first_page: "1"
#  not_filters: [per_page, sort]
#  log_days: 7
#  slow_ms: 10000
#  merged_ids_work_days: 365  # how long your docs say an old ID works
#  api_delay_hours: 24        # how long your docs say the API may take to follow the web app
"""


class OwnDataError(ValueError):
    """Something in the person's files needs fixing. The message says what and where."""


def read_config(root: Path) -> dict:
    try:
        config = yaml.safe_load((root / SETTINGS).read_text(encoding="utf-8-sig")) or {}
    except yaml.YAMLError as e:
        raise OwnDataError(f"{SETTINGS} is not valid YAML: {str(e).splitlines()[0]}") from None
    if not isinstance(config, dict):
        raise OwnDataError(f"{SETTINGS} should be a list of settings such as 'docs: docs'.")
    if wrong := set(config) - TOP:
        raise OwnDataError(f"{SETTINGS} has settings that do not exist: {', '.join(sorted(wrong))}.")
    if not config.get("spec") and not config.get("docs"):
        raise OwnDataError(f"{SETTINGS} needs a spec, docs, or both.")
    if (need := [k for k in ("logs", "exports", "field_types", "merged_ids", "platform") if config.get(k)]) and not config.get("accounts"):
        raise OwnDataError(f"{SETTINGS}: {need[0]} needs accounts too, so that each customer's data stays apart.")
    for name in FIELDS:
        part = config.get(name) or {}
        if not isinstance(part, dict):
            raise OwnDataError(f"{SETTINGS}: {name} needs its own lines, such as 'file: {name}.csv'.")
        if wrong := set(part) - {"file", "columns"} - EXTRA.get(name, set()):
            raise OwnDataError(f"{SETTINGS}: {name} has settings that do not exist: {', '.join(sorted(map(str, wrong)))}.")
        if wrong := set(part.get("columns") or {}) - set(FIELDS[name]):
            raise OwnDataError(f"{SETTINGS}: {name} has columns we do not use: {', '.join(sorted(map(str, wrong)))}. Allowed: {', '.join(FIELDS[name])}.")
    return config


def find_file(root: Path, name: str, what: str) -> Path:
    path = root / Path(str(name)).expanduser()
    if not path.exists():
        raise OwnDataError(f"{what}: {name} was not found in {root}.")
    return path


def rows(root: Path, name: str, part: dict):
    """Yields (line number, row) with our column names. Empty values become None."""
    if not part.get("file"):
        raise OwnDataError(f"{SETTINGS}: {name} needs a file.")
    path = find_file(root, part["file"], name)
    columns = part.get("columns") or {f: f for f in FIELDS[name]}
    if missing := [f for f, needed in FIELDS[name].items() if needed and f not in columns]:
        raise OwnDataError(f"{SETTINGS}: {name} needs a column for {', '.join(missing)}.")
    with path.open(newline="", encoding="utf-8-sig") as f:
        try:
            if path.suffix == ".csv":
                reader = csv.DictReader(f)
                have = reader.fieldnames or []
                # Without a column list, only the needed columns must exist.
                wanted = [c for ours, c in columns.items() if part.get("columns") or FIELDS[name][ours]]
                if missing := [str(c) for c in wanted if c not in have]:
                    raise OwnDataError(f"{path.name} has no column called {', '.join(missing)}. It has: {', '.join(have)}.")
                source = ((reader.line_num, r) for r in reader)
            elif path.suffix == ".jsonl":
                source = ((n, json.loads(line)) for n, line in enumerate(f, 1) if line.strip())
            elif path.suffix == ".json":
                source = enumerate(json.load(f), 1)
            else:
                raise OwnDataError(f"{path.name}: use a .csv, .json or .jsonl file.")
            for n, row in source:
                if not isinstance(row, dict):
                    raise OwnDataError(f"{path.name}, line {n}: expected named values.")
                yield n, {ours: (None if row.get(theirs) in ("", None) else row[theirs]) for ours, theirs in columns.items()}
        except json.JSONDecodeError as e:
            raise OwnDataError(f"{path.name} is not valid JSON near line {e.lineno}.") from None
        except UnicodeDecodeError:
            raise OwnDataError(f"{path.name} is not saved as UTF-8 text.") from None


def as_time(value) -> datetime:
    """Reads ISO times and Unix seconds or milliseconds. No time zone means UTC."""
    text = str(value).strip()
    if re.fullmatch(r"\d{10}(\.\d+)?|\d{13}", text):
        number = float(text)
        return datetime.fromtimestamp(number / 1000 if number > 10**11 else number, timezone.utc)
    t = datetime.fromisoformat(text)
    return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)


def as_number(value) -> int | None:
    return None if value is None else int(float(str(value).replace(",", "").strip()))


def as_date(value) -> date | None:
    return None if value is None else as_time(value).date()


def reason(e: Exception) -> str:
    """A short reason that never repeats the value, which could be a secret."""
    if isinstance(e, ValidationError):
        return "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()[:3])
    return "a date, time or number could not be read" if isinstance(e, (ValueError, OverflowError)) else "a value is missing"


def build(root: Path, name: str, part: dict, make) -> list:
    """Makes one object for each row. Every row must be right."""
    out, problems = [], []
    for n, row in rows(root, name, part):
        empty = [f for f, needed in FIELDS[name].items() if needed and row.get(f) is None]
        try:
            if empty:
                raise OwnDataError(f"no {', '.join(empty)}")
            out.append(make(row))
        except (ValueError, TypeError, KeyError, OverflowError) as e:
            problems.append(f"{part['file']}, line {n}: {e if isinstance(e, OwnDataError) else reason(e)}.")
    if problems:
        raise OwnDataError("\n".join(problems[:10] + ([f"and {len(problems) - 10} more."] if len(problems) > 10 else [])))
    return out


def load_accounts(root: Path, config: dict) -> list[Account]:
    if not config.get("accounts"):
        return []
    keys: dict[str, list[Key]] = {}

    def key(row):
        keys.setdefault(str(row["account_id"]), []).append(Key(key_id=str(row["key_id"]), status=row.get("status"), created_at=as_date(row.get("created_at")),
                                                               expires_at=as_date(row.get("expires_at"))))

    def account(row):
        features = row.get("enabled_features")
        if isinstance(features, str):
            features = [x.strip() for x in re.split(r"[;,|]", features) if x.strip()]
        elif features is None and "enabled_features" in (config["accounts"].get("columns") or {}):
            features = []  # The column exists and is empty, so this account has no extra features.
        ident = str(row["account_id"])
        contacts = row.get("contacts") or []
        contacts = [x.strip() for x in re.split(r"[;,|\s]", contacts) if x.strip()] if isinstance(contacts, str) else [str(x) for x in contacts]
        return Account(account_id=ident, company=str(row["company"]), plan=row.get("plan"), monthly_quota=as_number(row.get("monthly_quota")),
                       quota_used=as_number(row.get("quota_used")), rate_limit_per_minute=as_number(row.get("rate_limit_per_minute")),
                       enabled_features=features, keys=keys.get(ident, []), account_manager=row.get("account_manager"), contacts=contacts)

    if config.get("keys"):
        build(root, "keys", config["keys"], key)
    accounts = build(root, "accounts", config["accounts"], account)
    if twice := [a for a, n in Counter(a.account_id for a in accounts).items() if n > 1]:
        raise OwnDataError(f"accounts: {', '.join(twice[:5])} appears more than once.")
    return accounts


def load_logs(root: Path, config: dict, spec: dict) -> tuple[list[LogEntry], int, Counter]:
    """Returns the calls, how many lines were left out, and the error codes with no known meaning."""
    if not config.get("logs"):
        return [], 0, Counter()
    meaning = {str(k): v for k, v in (config["logs"].get("error_codes") or {}).items()}
    if wrong := sorted({str(v) for v in meaning.values() if v not in CODES}):
        raise OwnDataError(f"{SETTINGS}: {', '.join(wrong)} is not a meaning we know. Allowed: {', '.join(CODES)}.")
    servers = spec.get("servers") or [{}]
    base = str(config.get("base_path") or urlsplit(str(servers[0].get("url", ""))).path).rstrip("/")
    out, skipped, unknown = [], 0, Counter()
    for n, row in rows(root, "logs", config["logs"]):
        try:
            url = urlsplit(str(row["path"]))
            params = dict(parse_qsl(url.query, keep_blank_values=True))
            given = row.get("params")
            if isinstance(given, str):
                given = json.loads(given) if given.strip().startswith("{") else dict(parse_qsl(given.lstrip("?"), keep_blank_values=True))
            params |= {str(k): str(v) for k, v in (given or {}).items()}
            path = url.path[len(base):] if base and url.path.startswith(base + "/") else url.path
            status, code = as_number(row["status"]), row.get("error_code")
            if code is not None:
                code = meaning.get(str(code), str(code))
            elif status >= 400:
                code = meaning.get(str(status), {400: "invalid_parameter", 404: "not_found"}.get(status))
            if status >= 400 and status < 500 and code not in CODES:
                unknown[str(code or status)] += 1
            slow = float(row["latency_ms"]) if row.get("latency_ms") is not None else 1000 * float(row.get("latency_s") or 0)
            if row["account_id"] is None:
                raise ValueError
            out.append(LogEntry(request_id=str(row.get("request_id") or f"line_{n}"), time=as_time(row["time"]), account_id=str(row["account_id"]),
                                method=str(row["method"]).upper(), path=path.rstrip("/") or "/", params=params, status=status, error_code=code, latency_ms=slow))
        except (ValueError, TypeError, AttributeError, OverflowError):
            skipped += 1  # Real logs have odd lines. They are counted and reported, never hidden.
    if twice := sum(n - 1 for n in Counter(r.request_id for r in out).values()):
        raise OwnDataError(f"logs: {twice} request IDs appear more than once. Each call needs its own ID, or leave request_id out.")
    return sorted(out, key=lambda r: r.time), skipped, unknown


def load_records(root: Path, config: dict) -> Records:
    states = {str(k): v for k, v in ((config.get("exports") or {}).get("states") or {}).items()}
    if wrong := sorted({str(v) for v in states.values() if v not in STATES}):
        raise OwnDataError(f"{SETTINGS}: {', '.join(wrong)} is not a state we know. Allowed: {', '.join(STATES)}.")
    kinds, out, counts = {"exports": Export, "field_types": FieldType, "merged_ids": MergedId, "platform": Comparison}, {}, Counter()

    def make(name):
        def one(row):
            counts[name] += 1
            row = {k: v for k, v in row.items() if v is not None}
            for k in row:
                if k.endswith("_at") or k in ("first_seen", "last_seen"):
                    row[k] = as_time(row[k])
                elif k.startswith("rows_") or k == "last_download_status":
                    row[k] = as_number(row[k])
                else:
                    row[k] = str(row[k])
            if name == "exports":
                row["state"] = states.get(row["state"], row["state"].lower())
                if row["state"] not in STATES:
                    raise OwnDataError("the state is not one of running, ready or failed. Say what it means under states")
            elif name == "field_types":
                row["type"], row["method"] = row["type"].lower(), row["method"].upper()
                if row["type"] not in TYPES:
                    raise OwnDataError(f"the type is not one of {', '.join(TYPES)}")
            if name in ("field_types", "platform"):
                row.setdefault("ref", f"{'shape' if name == 'field_types' else 'cmp'}_{counts[name]}")
            return kinds[name](**row)
        return one

    for name in kinds:
        out[name] = build(root, name, config[name], make(name)) if config.get(name) else []
    refs = Counter([e.export_id for e in out["exports"]] + [x.ref for x in [*out["field_types"], *out["platform"]]])
    if twice := [r for r, n in refs.items() if n > 1]:
        raise OwnDataError(f"exports, field_types and platform: {', '.join(twice[:5])} appears more than once.")
    return Records(**out)


def load_tickets(root: Path, config: dict, accounts: list[Account]) -> list[Ticket]:
    if not config.get("tickets"):
        return []
    if folder := config["tickets"].get("folder"):
        files = [p for p in sorted(find_file(root, folder, "tickets").iterdir()) if p.suffix.lower() in (".eml", ".txt")]
        try:
            tickets = [read_message(p, accounts) for p in files]
        except (LookupError, ValueError):
            raise OwnDataError(f"tickets: a message in {folder} could not be read.") from None
        if twice := [t for t, n in Counter(t.id for t in tickets).items() if n > 1]:
            raise OwnDataError(f"tickets: two files are both called {twice[0]}.")
        return tickets
    tickets = build(root, "tickets", config["tickets"], lambda row: Ticket(
        id=str(row["id"]), account_id=str(row["account_id"]), subject=str(row["subject"]), body=str(row["body"]), created_at=as_time(row["created_at"])))
    if twice := [t for t, n in Counter(t.id for t in tickets).items() if n > 1]:
        raise OwnDataError(f"tickets: {', '.join(twice[:5])} appears more than once.")
    return tickets


def load_spec(root: Path, config: dict) -> dict:
    if not config.get("spec"):
        return {"paths": {}}
    path = find_file(root, config["spec"], "spec")
    try:
        spec = yaml.safe_load(path.read_text(encoding="utf-8-sig"))  # YAML also reads JSON.
    except yaml.YAMLError:
        raise OwnDataError(f"{path.name} is not valid YAML or JSON.") from None
    if not isinstance(spec, dict) or not spec.get("paths"):
        raise OwnDataError(f"{path.name} has no paths, so it does not look like an OpenAPI 3 spec.")
    features = config.get("features") or {}
    if wrong := sorted({p for paths in features.values() for p in paths} - set(spec["paths"])):
        raise OwnDataError(f"{SETTINGS}: features names paths that are not in the spec: {', '.join(wrong)}.")
    return normalise(spec, features)


def slug(heading: str) -> str:
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def spec_sections(spec: dict) -> list[tuple[str, str, str]]:
    """With no docs, the spec becomes the docs: one section for each endpoint."""
    out = []
    for path, ops in spec["paths"].items():
        for method, op in ops.items():
            lines = [op.get("summary", ""), op.get("description", "")]
            for p in op["parameters"]:
                s = p["schema"]
                rules = [str(s.get("type", ""))] + [f"{k} {s[k]}" for k in ("format", "enum", "pattern", "minimum", "maximum", "default") if k in s]
                lines.append(f"- `{p['name']}` ({p['in']}{', needed' if p['required'] else ''}): {', '.join(x for x in rules if x)}. {p.get('description', '')}".rstrip())
            for status, r in op["responses"].items():
                lines.append(f"- Returns {status}: {resolve(spec, r).get('description', '')}")
            heading = f"{method.upper()} {path}"
            out.append((f"api.md#{method}{re.sub(r'[^A-Za-z0-9]+', '-', path).rstrip('-').lower()}", heading, "\n".join(x for x in lines if x.strip())[:SECTION_LIMIT] or heading))
    if about := str(spec.get("info", {}).get("description") or "").strip():
        out.insert(0, ("api.md#about", "About", about[:SECTION_LIMIT]))
    seen: Counter = Counter()
    unique = []
    for ref, heading, text in out:
        seen[ref] += 1
        unique.append((ref if seen[ref] == 1 else f"{ref}-{seen[ref]}", heading, text))
    return unique


def load_sections(root: Path, config: dict) -> list[tuple[str, str, str]]:
    """Splits every Markdown file at its headings. Lines inside code blocks are not headings."""
    folder, out = find_file(root, config["docs"], "docs"), []
    for page in sorted([*folder.rglob("*.md"), *folder.rglob("*.mdx")]):
        text = re.sub(r"\A---\n.*?\n---\n", "", page.read_text(encoding="utf-8-sig"), flags=re.S)
        heading, lines, code, parts = page.stem, [], False, []
        for line in text.splitlines():
            if re.match(r"\s*(```|~~~)", line):
                code = not code
            if not code and (m := re.match(r"#{1,4}\s+(.+?)\s*#*$", line)):
                parts.append((heading, lines))
                heading, lines = m[1], []
            else:
                lines.append(line)
        parts.append((heading, lines))
        if len(parts) > 1 and not "".join(parts[0][1]).strip():
            parts.pop(0)  # Nothing was written above the first heading.
        seen: Counter = Counter()
        for head, body in parts:
            name = slug(head)
            seen[name] += 1
            if content := "\n".join(body).strip():
                ref = f"{page.relative_to(folder).as_posix()}#{name}{f'-{seen[name] - 1}' if seen[name] > 1 else ''}".replace(" ", "%20")
                out.append((ref, head, content if len(content) <= SECTION_LIMIT else content[:SECTION_LIMIT] + " [cut]"))
    if not out:
        raise OwnDataError(f"docs: no Markdown text was found in {config['docs']}.")
    return out


def check_or_raise(root: Path) -> None:
    if problems := check(root)[0]:
        raise OwnDataError("\n".join(problems))


def check(root: Path) -> tuple[list[str], list[str]]:
    """Returns (problems to fix, what the person should know)."""
    from triage.engine import Triage
    try:
        t = Triage(root)
    except (OwnDataError, ZendeskError) as e:
        return str(e).splitlines(), []
    except OSError as e:
        return [f"A file could not be read: {e.strerror}."], []
    accounts, logs, spec, notes = list(t.accounts.values()), t._logs, t.spec, []
    notes.append(f"Read {len(accounts)} accounts, {len(logs)} calls, {len(t.docs)} doc sections and {sum(map(len, spec['paths'].values()))} endpoints.")
    if t.skipped:
        notes.append(f"{t.skipped} log lines were left out because a value was missing or could not be read.")
    if t.unknown_codes:
        notes.append("Error codes with no meaning set: " + ", ".join(f"{c} ({n} calls)" for c, n in t.unknown_codes.most_common(8)) + f". Add them to error_codes in {SETTINGS}.")
    lost = Counter(f"{r.method} {r.path}" for r in logs if not match_operation(spec, r.method, r.path))
    if lost:
        notes.append(f"{sum(lost.values())} calls are to endpoints that are not in the spec, such as {', '.join(p for p, _ in lost.most_common(3))}. If they share a prefix, set base_path.")
    if t.files is not None:
        notes.append(f"Read {len(t.files)} tickets." + ("" if t.files else " Your assistant can add them one at a time."))
        if strangers := [x.id for x in t.files.values() if t.accounts and x.account_id not in t.accounts]:
            notes.append(f"{len(strangers)} tickets have an account that is not in the account list, such as {', '.join(strangers[:3])}.")
        if quiet := [x.id for x in t.files.values() if t._logs and not t.logs_for(x)]:
            notes.append(f"{len(quiet)} tickets have no calls in the {t.config['log_days']} days before them, such as {', '.join(quiet[:3])}.")
    else:
        try:
            some = t.list_tickets()
            notes.append(f"Zendesk works. {len(some)} open tickets found.")
            if some and t.ticket(some[0]["ticket_id"]).account_id not in t.accounts:
                notes.append(f"Ticket {some[0]['ticket_id']} is not linked to an account in your list. Check the external_id in Zendesk.")
        except ZendeskError as e:
            return [str(e)], notes
    if "accounts" not in t.connected or "logs" not in t.connected:
        notes.append("No request logs are connected. Answers will rest on the docs and the customer's words, and will say they are not proven.")
        return [], notes
    gaps = {"key expiry dates": not any(k.expires_at for a in accounts for k in a.keys), "the limit per minute": all(a.rate_limit_per_minute is None for a in accounts),
            "usage and allowance": all(a.monthly_quota is None or a.quota_used is None for a in accounts), "plan features": all(a.enabled_features is None for a in accounts)}
    if missing := [name for name, gap in gaps.items() if gap]:
        notes.append(f"Not given: {', '.join(missing)}. The tool will take the word of the error code there, and say so.")
    given, r = [], t._records
    for name, rows_, what in (("exports", r.exports, "late or incomplete exports"), ("field_types", r.field_types, "fields that differ from the spec"),
                              ("merged_ids", r.merged_ids, "old IDs that stopped working"), ("platform", r.platform, "an API that is behind the platform")):
        if not rows_:
            given.append(f"{what} ({name})")
        elif strangers := {x.account_id for x in rows_} - set(t.accounts) - {"*"}:
            notes.append(f"{name}: {len(strangers)} accounts are not in the account list. Their lines will not be used.")
    if given:
        notes.append(f"Not given, so these cannot be proven: {', '.join(given)}.")
    if r.field_types and (lost := {f"{f.path} {f.field}" for f in r.field_types if not (op := match_operation(spec, f.method, f.path)) or not field_schema(spec, op, f.field)}):
        notes.append(f"field_types: the spec does not describe {', '.join(sorted(lost)[:3])}, so those lines prove nothing.")
    if r.merged_ids and not t.config["merged_ids_work_days"]:
        notes.append("Set merged_ids_work_days to what your docs promise. Without it, a dead old ID is not proven to be a fault.")
    page = t.config["page_parameter"]
    if not any(p["name"] == page for ops in spec["paths"].values() for op in ops.values() for p in op["parameters"]):
        notes.append(f"No endpoint has a parameter called {page}, so paging cannot be proven. Set page_parameter if yours has another name.")
    return [], notes


def init(folder: Path) -> str:
    path = folder / SETTINGS
    if path.exists():
        return f"{path} already exists. It was not changed."
    folder.mkdir(parents=True, exist_ok=True)
    path.write_text(TEMPLATE)
    return f"Wrote {path}. Fill it in, then run: python -m triage check --data {folder}"
