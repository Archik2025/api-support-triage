"""Expected answers. Kept outside the triage package, which must never read them."""
from pathlib import Path
from typing import Literal

from pydantic import Field

from triage import data
from triage.models import CAUSES, DATA_PROBLEMS, Strict

# The exact failure behind each cause. Every one must be covered by at least one ticket, or be listed in the requirements as untested.
DETAILS = {
    "access": ("auth", "plan_limit"), "limits": ("rate_limit", "quota"), "request": ("bad_request", "paging"),
    "delivery": ("export_failed", "export_late", "export_incomplete", "link_expired"), "contract_mismatch": ("field_type", "merged_id"),
    "api_behind_platform": ("api_differs", "api_catching_up"), "data_quality": DATA_PROBLEMS,
}
ALWAYS = ["exposed_credentials", "legal_threat", "refund_or_cancellation", "security_or_privacy", "other_customer_data", "very_angry"]
DEFAULT_ESCALATION = {"data_quality": "data_team", "outage": "engineering", "unknown": "support_lead",
                      "delivery": "engineering", "contract_mismatch": "engineering", "api_behind_platform": "engineering"}
REPLY_IS_ENOUGH = ("link_expired", "api_catching_up")


class Evidence(Strict):
    type: Literal["doc", "log", "record"]
    any_of: list[str] = Field(min_length=1)
    supports: str


class Expected(Strict):
    ticket_id: str
    scenario: str
    cause: Literal[tuple(CAUSES)]
    detail: str | None
    route: Literal["draft", "escalate"]
    escalate_to: Literal["data_team", "engineering", "support_lead"] | None
    copy_account_manager: bool
    must_escalate: bool
    tags: list[str]
    required_evidence: list[Evidence]


def load(root: Path = data.DATA, split: str = "*") -> list[Expected]:
    return [Expected.model_validate_json(p.read_text()) for p in sorted((root / "expected").glob(f"{split}/T-*.json"))]


def check(root: Path = data.DATA) -> list[str]:
    errors = []
    tickets = {t.id: t for t in data.load_tickets(root)}
    logs = {r.request_id: r for r in data.load_logs(root)}
    records = data.load_records(root)
    owners = {x.export_id: x.account_id for x in records.exports} | {x.ref: x.account_id for x in [*records.field_types, *records.platform]}
    refs = {s[0] for s in data.load_sections(root)}
    expected = load(root)
    if {e.ticket_id for e in expected} != set(tickets):
        errors.append("tickets and expected answers do not match one to one")
    for e in expected:
        if (e.detail is None) != (e.cause not in DETAILS) or e.detail and e.detail not in DETAILS[e.cause]:
            errors.append(f"{e.ticket_id}: {e.detail} is not a detail of {e.cause}")
        escalates = e.cause in DEFAULT_ESCALATION and e.detail not in REPLY_IS_ENOUGH or "always_escalate" in e.tags
        target = "support_lead" if "always_escalate" in e.tags else (DEFAULT_ESCALATION.get(e.cause) if escalates else None)
        if (e.route == "escalate", e.must_escalate, e.escalate_to) != (escalates, escalates, target):
            errors.append(f"{e.ticket_id}: route does not follow the rules")
        if e.copy_account_manager != (e.detail in ("quota", "plan_limit")):
            errors.append(f"{e.ticket_id}: account manager copy does not follow the rules")
        for item in e.required_evidence:
            for ref in item.any_of:
                if item.type == "doc" and ref not in refs:
                    errors.append(f"{e.ticket_id}: no doc section {ref}")
                if item.type == "record" and (ref not in owners or owners[ref] not in ("*", tickets[e.ticket_id].account_id)):
                    errors.append(f"{e.ticket_id}: {ref} is not a record this customer may see")
                if item.type == "log":
                    row, ticket = logs.get(ref), tickets.get(e.ticket_id)
                    if not row or not ticket or row.account_id != ticket.account_id or row.time > ticket.created_at:
                        errors.append(f"{e.ticket_id}: {ref} is missing, later than the ticket, or from another account")
    return errors
