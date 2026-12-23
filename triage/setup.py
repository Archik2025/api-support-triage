"""The guided setup. It takes a docs link and a log file, works out the rest, and writes the settings itself.

It runs when a person asks their assistant to connect something. Only connect.py touches the network, and it sends nothing but the address.
"""
import json
import re
import shutil
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlsplit

import yaml

from triage import logfile, own
from triage.connect import get, is_link, page_name
from triage.intake import html_to_text
from triage.spec import match_operation

MADE = "# Made by setup. Run setup again to change it.\n"
MOST_PAGES = 60
CODE_LINK = re.compile(r"(openapi|swagger)[\w./-]*\.(json|ya?ml)$", re.I)
PAGING = {"page": "1", "page_number": "1", "pageNumber": "1", "page_no": "1", "offset": "0", "skip": "0", "cursor": "", "page_token": "", "pageToken": "",
          "next_token": "", "starting_after": "", "after": ""}


# ---- Docs

def as_spec(text: str) -> bool:
    if not re.search(r"[\"']?\b(openapi|swagger)\b[\"']?\s*:", text[:20000]):
        return False
    try:
        found = yaml.safe_load(text)
    except (yaml.YAMLError, RecursionError):
        return False
    return isinstance(found, dict) and bool(found.get("paths"))


def is_html(text: str, kind: str) -> bool:
    return kind == "text/html" or text.lstrip()[:15].lower().startswith(("<!doctype html", "<html"))


def links(html: str, url: str) -> list[str]:
    """Pages of the same docs: the same site, under the same folder."""
    base = urlsplit(url)
    folder = base.path if base.path.endswith("/") else base.path.rsplit("/", 1)[0] + "/"
    out = []
    for href in re.findall(r"<a\s[^>]*?href=[\"']([^\"']+)", html, re.I):
        link = urldefrag(urljoin(url, href.replace("&amp;", "&")))[0]
        p = urlsplit(link)
        if p.scheme == base.scheme and p.netloc == base.netloc and (p.path.startswith((folder, base.path.rstrip("/") + "/")) or CODE_LINK.search(p.path)):
            if CODE_LINK.search(p.path) or not re.search(r"\.(png|jpe?g|gif|svg|pdf|zip|css|js|ico|xml)$", p.path, re.I):
                out.append(link)
    return [x for x in dict.fromkeys(out) if x.rstrip("/") != url.rstrip("/")]


def try_get(url: str) -> tuple[str, str, str] | None:
    try:
        return url, *get(url)
    except own.OwnDataError:
        return None


def from_link(url: str) -> tuple[list[tuple[str, str]], str | None, list[str]]:
    """Returns the pages, the API spec if one is found, and what the person should know."""
    text, kind = get(url)
    if as_spec(text):
        return [], text, []
    if not is_html(text, kind):
        return [(url, text)], None, []
    parts, notes = urlsplit(url), []
    site = f"{parts.scheme}://{parts.netloc}"
    folders = list(dict.fromkeys([url.split("?")[0].split("#")[0].rstrip("/"), site]))
    guesses = [f"{f}/{name}" for f in folders for name in ("llms-full.txt", "openapi.json", "openapi.yaml")]
    found = links(text, url)
    with ThreadPoolExecutor(8) as pool:  # One slow page should not hold up the rest.
        tried = [x for x in pool.map(try_get, guesses) if x]
        specs = [t for u, t, k in tried if not u.endswith(".txt") and as_spec(t)]
        whole = next((t for u, t, k in tried if u.endswith(".txt") and not is_html(t, k) and len(t) > 500), None)
        if whole:
            pages = [(url, whole)]
            more = [x for x in pool.map(try_get, [x for x in found if CODE_LINK.search(x)][:3]) if x] if not specs else []
        else:
            more = [x for x in pool.map(try_get, found[:MOST_PAGES]) if x]
            pages = [(url, html_to_text(text))] + [(u, html_to_text(t) if is_html(t, k) else t) for u, t, k in more if not as_spec(t)]
            if len(found) > MOST_PAGES:
                notes.append(f"I read the first {MOST_PAGES} of {len(found)} linked pages. Give me the link to a smaller part of the docs for the rest.")
    specs += [t for _, t, _ in more if as_spec(t)]
    return [(u, t) for u, t in pages if len(t.strip()) >= 40], specs[0] if specs else None, notes


def read_docs(places: list[str]) -> tuple[dict[str, str], str | None, list[str]]:
    pages, spec, notes, taken = {}, None, [], set()
    for place in places:
        place = place.strip().strip("'\"")
        if is_link(place):
            some, found, said = from_link(place)
        else:
            path, found, said = own.find_file(Path.cwd(), place, "docs").resolve(), None, []
            files = [p for p in sorted(path.rglob("*")) if p.suffix.lower() in (".md", ".mdx", ".txt", ".html", ".json", ".yaml", ".yml")] if path.is_dir() else [path]
            some = []
            for f in files:
                try:
                    text = f.read_text(encoding="utf-8-sig")
                except (UnicodeDecodeError, OSError):
                    raise own.OwnDataError(f"{f.name} is not a text file. I can read web links, Markdown, HTML and OpenAPI files.") from None
                if as_spec(text):
                    found = found or text
                elif f.suffix.lower() not in (".json", ".yaml", ".yml"):
                    some.append((f.relative_to(path).as_posix() if path.is_dir() else f.name, html_to_text(text) if is_html(text, "") else text))
        spec, notes = spec or found, notes + said
        if not some and not found:
            raise own.OwnDataError(f"{place} has no text I can read. The site may build its pages in the browser. Try the link to its OpenAPI file, or save the docs as files.")
        for name, text in some:
            pages[page_name(name, taken)] = text
    return pages, spec, notes


# ---- Saving. Work is done in a copy, so a mistake never breaks what already works.

def memory(home: Path) -> dict:
    path = home / "setup.json"
    return json.loads(path.read_text()) if path.exists() else {}


def save(home: Path, change) -> list[str]:
    """Runs change(folder) on a copy, checks the result, then swaps it in."""
    settings = home / own.SETTINGS
    if settings.exists() and not settings.read_text().startswith(MADE):
        raise own.OwnDataError(f"{settings} was written by hand, so I did not change it.")
    new, old = home.with_name(home.name + ".new"), home.with_name(home.name + ".old")
    shutil.rmtree(new, ignore_errors=True)
    new.parent.mkdir(parents=True, exist_ok=True)
    if home.exists():
        shutil.copytree(home, new)
    new.mkdir(mode=0o700, exist_ok=True)
    try:
        change(new)
        config: dict = {}
        if (new / "openapi.yaml").exists():
            config["spec"] = "openapi.yaml"
        if (new / "docs").exists():
            config["docs"] = "docs"
        if (new / "calls.jsonl").exists():
            config |= {"accounts": {"file": "customers.json"}, "logs": {"file": "calls.jsonl"}}
            if base := base_path(new, config):
                config["base_path"] = base
        if page := paging(new, config):
            config["settings"] = page
        (new / own.SETTINGS).write_text(MADE + yaml.safe_dump(config, sort_keys=False))
        problems, notes = own.check(new)
        if problems:
            raise own.OwnDataError(" ".join(problems))
        for p in new.rglob("*"):
            p.chmod(0o700 if p.is_dir() else 0o600)  # It holds customer data.
        shutil.rmtree(old, ignore_errors=True)
        if home.exists():
            home.rename(old)
        new.rename(home)
        shutil.rmtree(old, ignore_errors=True)
    finally:
        shutil.rmtree(new, ignore_errors=True)
    return notes


def base_path(folder: Path, config: dict) -> str | None:
    """The part of each logged path that the spec leaves out, such as /v1. None if the spec already fits."""
    if "spec" not in config:
        return None
    spec = own.load_spec(folder, config)
    if not spec["paths"]:
        return None
    calls = Counter()
    with (folder / "calls.jsonl").open() as f:
        for line in f:
            r = json.loads(line)
            calls[r["method"], r["path"].split("?")[0]] += 1
    top = calls.most_common(500)
    usual = urlsplit(str((spec.get("servers") or [{}])[0].get("url", ""))).path.rstrip("/")
    starts = Counter("/" + "/".join(path.strip("/").split("/")[:n]) for (_, path), _ in top for n in (1, 2, 3))

    def hits(base: str) -> int:
        return sum(n for (m, p), n in top if match_operation(spec, m, (p[len(base):] if base and p.startswith(base + "/") else p).rstrip("/") or "/"))
    best = max([usual, "", *(s for s, _ in starts.most_common(30))], key=hits)
    return None if best == usual or hits(best) == hits(usual) else best or "/"


def paging(folder: Path, config: dict) -> dict | None:
    """Which parameter asks for the next page, if it is not called page."""
    if "spec" not in config:
        return None
    names = Counter(p["name"] for ops in own.load_spec(folder, config)["paths"].values() for op in ops.values() for p in op["parameters"] if p["in"] == "query")
    best = next((n for n in PAGING if names[n]), "page")
    return None if best == "page" else {"page_parameter": best, "first_page": PAGING[best]}


def connect_docs(home: Path, places: list[str]) -> dict:
    if not places:
        raise own.OwnDataError("Give a link to the API docs, or a file.")
    pages, spec, notes = read_docs(places)

    def change(folder: Path) -> None:
        shutil.rmtree(folder / "docs", ignore_errors=True)
        (folder / "openapi.yaml").unlink(missing_ok=True)
        if spec:
            (folder / "openapi.yaml").write_text(spec)
        for name, text in pages.items():
            (folder / "docs").mkdir(exist_ok=True)
            (folder / "docs" / name).write_text(text)
        (folder / "setup.json").write_text(json.dumps(memory(folder) | {"docs": places}))
    save(home, change)
    if not spec:
        notes.append("I found no OpenAPI file, so I can explain the docs but cannot prove that a parameter was wrong. If you have one, give me its link too.")
    return {"connected": True, "pages": len(pages), "api_spec": bool(spec), "good_to_know": notes}


def connect_logs(home: Path, logs: str, customers: str = "", columns: dict | None = None, customer_columns: dict | None = None, error_codes: dict | None = None) -> dict:
    """Leaving out the customer list or the corrections keeps the ones from last time."""
    if not (home / own.SETTINGS).exists():
        raise own.OwnDataError("Connect the API docs first.")
    last = memory(home).get("logs", {})
    customers = customers or last.get("customers", "")
    if customers and not Path(customers).expanduser().exists():
        raise own.OwnDataError(f"The customer list is no longer at {customers}. Give me its new place.")
    kept = {"columns": last.get("columns") or {}, "customer_columns": last.get("customer_columns") or {}, "error_codes": last.get("error_codes") or {}}
    said = {"columns": columns or {}, "customer_columns": customer_columns or {}, "error_codes": error_codes or {}}
    if wrong := sorted({str(v) for v in said["error_codes"].values()} - set(own.CODES)):
        raise own.OwnDataError(f"{', '.join(wrong)} is not a meaning I know. Use: {', '.join(own.CODES)}.")
    use = {k: kept[k] | said[k] for k in said}
    try:
        got = logfile.convert(logs, customers, **use)
    except own.OwnDataError:
        if use == said:
            raise
        use = said  # The new file may have other columns than the last one.
        got = logfile.convert(logs, customers, **use)
    where = lambda p: str(Path(p.strip().strip("'\"")).expanduser().resolve()) if p else ""

    def change(folder: Path) -> None:
        (folder / "calls.jsonl").write_text("".join(json.dumps(r) + "\n" for r in got["calls"]))
        (folder / "customers.json").write_text(json.dumps(got["customers"]))
        (folder / "setup.json").write_text(json.dumps(memory(folder) | {"logs": {"file": where(logs), "customers": where(customers), **use}}))
    checked = save(home, change)
    notes = got["notes"] + [n for n in checked if "not in the spec" in n]
    if checked and memory(home) and not (home / "openapi.yaml").exists():
        notes.append("Without an OpenAPI file I cannot prove that a parameter was wrong.")
    return {"connected": True, "calls": len(got["calls"]), "from": got["first"], "to": got["last"], "customers_with_calls": got["active"], "customers": len(got["customers"]),
            "matched_by": got["matched_by"], "columns_used": got["columns"], "joined_on": got["join"], "good_to_know": notes}


def status(home: Path) -> dict:
    """What is connected, in plain words."""
    ready, was = (home / own.SETTINGS).exists(), memory(home)
    out = {"docs": "connected" if ready else "not connected", "logs": "connected" if (home / "calls.jsonl").exists() else "not connected"}
    if out["logs"] == "connected":
        last = (home / "calls.jsonl").read_text().rstrip().rsplit("\n", 1)[-1]
        out["logs_end"] = json.loads(last)["time"]
        out["log_file"] = was.get("logs", {}).get("file", "")
        source = Path(out["log_file"])
        if source.exists() and source.stat().st_mtime > (home / "calls.jsonl").stat().st_mtime:
            out["newer_logs"] = "The log file changed after it was connected. Call connect_logs with the same file."
    return out
