"""Loads the sample data. A team's own data is loaded by own.py."""
import json
import re
from pathlib import Path

from triage.models import Account, LogEntry, Records, Ticket

DATA = Path(__file__).resolve().parent.parent / "data"


def slug(heading: str) -> str:
    """Turns 'Reading all pages' into 'reading-all-pages', as GitHub does."""
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def load_spec(root: Path = DATA) -> dict:
    return json.loads((root / "openapi.json").read_text())


def load_accounts(root: Path = DATA) -> list[Account]:
    return [Account.model_validate(a) for a in json.loads((root / "accounts.json").read_text())]


def load_logs(root: Path = DATA) -> list[LogEntry]:
    lines = (root / "logs.jsonl").read_text().splitlines()
    return [LogEntry.model_validate_json(line) for line in lines if line.strip()]


def load_records(root: Path = DATA) -> Records:
    return Records.model_validate({name: json.loads((root / f"{name}.json").read_text()) for name in Records.model_fields})


def load_tickets(root: Path = DATA, split: str = "*") -> list[Ticket]:
    return [Ticket.model_validate_json(p.read_text()) for p in sorted((root / "tickets").glob(f"{split}/T-*.json"))]


def load_sections(root: Path = DATA) -> list[tuple[str, str, str]]:
    """Returns (ref, heading, text) for each '## ' section, such as paging.md#page-size."""
    out = []
    for page in sorted((root / "docs").glob("*.md")):
        for part in re.split(r"^## ", page.read_text(), flags=re.M)[1:]:
            heading, _, text = part.partition("\n")
            out.append((f"{page.name}#{slug(heading)}", heading.strip(), text.strip()))
    return out
