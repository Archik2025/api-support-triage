"""Connects an API's docs from links or files, and writes the settings. It runs only when a person types the command.

This is the only module besides zendesk.py that uses the network. It signs in nowhere and sends nothing but the address.
"""
import re
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

import yaml

from triage import certificates, own
from triage.intake import html_to_text

LIMIT = 15_000_000


def get(url: str) -> tuple[str, str]:
    """Returns the text and its content type."""
    parts = urlsplit(url)
    if parts.scheme != "https" and parts.hostname not in ("localhost", "127.0.0.1"):
        raise own.OwnDataError(f"{url}: use an https link.")
    try:
        with urlopen(Request(url, headers={"User-Agent": "api-support-triage", "Accept": "text/markdown, application/json, text/html, */*"}), timeout=30, context=certificates.context()) as answer:
            raw = answer.read(LIMIT + 1)
            kind = answer.headers.get_content_type()
    except (URLError, TimeoutError, OSError, ValueError) as e:
        raise own.OwnDataError(f"{url} could not be read: {getattr(e, 'reason', None) or e}.") from None
    if len(raw) > LIMIT:
        raise own.OwnDataError(f"{url} is too large.")
    return raw.decode("utf-8", errors="replace"), kind


def is_link(text: str) -> bool:
    return bool(re.match(r"https?://", text))


def page_name(url: str, taken: set[str]) -> str:
    parts = urlsplit(url)
    name = re.sub(r"[^\w-]+", "-", re.sub(r"\.(md|mdx|html?|txt)$", "", parts.path)).strip("-")[-60:].strip("-") or "docs"
    n, out = 1, name
    while out in taken:
        n += 1
        out = f"{name}-{n}"
    taken.add(out)
    return out + ".md"


def connect(folder: Path, spec: str | None, docs: list[str]) -> str:
    if not spec and not docs:
        raise own.OwnDataError("Give an OpenAPI spec with --spec, docs with --docs, or both.")
    settings = folder / own.SETTINGS
    if settings.exists():
        raise own.OwnDataError(f"{settings} already exists. It was not changed. Use another folder, or edit it by hand.")
    config: dict = {}
    pages: dict[str, str] = {}
    spec_text = None
    if spec:  # Read everything first, so a bad link leaves nothing half done.
        spec_text = get(spec)[0] if is_link(spec) else own.find_file(Path.cwd(), spec, "spec").read_text(encoding="utf-8-sig")
        try:
            parsed = yaml.safe_load(spec_text)
        except yaml.YAMLError:
            parsed = None
        if not isinstance(parsed, dict) or not parsed.get("paths"):
            raise own.OwnDataError(f"{spec} does not look like an OpenAPI spec. If it is a docs page, use --docs.")
        config["spec"] = "openapi.yaml"
    taken: set[str] = set()
    local = [d for d in docs if not is_link(d)]
    if len(local) == 1 and len(docs) == 1 and (path := own.find_file(Path.cwd(), local[0], "docs")).is_dir():
        config["docs"] = str(path.resolve())  # Used where it is, so later edits count.
    else:
        for d in docs:
            if is_link(d):
                text, kind = get(d)
                text = html_to_text(text) if kind == "text/html" or text.lstrip()[:15].lower().startswith(("<!doctype html", "<html")) else text
                if len(text.strip()) < 40:
                    raise own.OwnDataError(f"{d} has no text to read. The site may build its pages in the browser. Try its Markdown or llms-full.txt link.")
                pages[page_name(d, taken)] = text
            else:
                path = own.find_file(Path.cwd(), d, "docs")
                for p in sorted(path.rglob("*.md")) if path.is_dir() else [path]:
                    pages[page_name(p.name, taken)] = p.read_text(encoding="utf-8-sig")
        if pages:
            config["docs"] = "docs"
    folder.mkdir(parents=True, exist_ok=True)
    if spec_text is not None:
        (folder / "openapi.yaml").write_text(spec_text)
    for name, text in pages.items():
        (folder / "docs").mkdir(exist_ok=True)
        (folder / "docs" / name).write_text(text)
    settings.write_text("# Made by: triage connect. Add accounts, logs and more when you have them. `triage init` in an empty folder shows every setting.\n"
                        + yaml.safe_dump(config, sort_keys=False))
    try:
        own.check_or_raise(folder)
    except own.OwnDataError:
        settings.unlink()  # So the command can be run again.
        raise
    return f"Connected. Settings are in {settings}."
