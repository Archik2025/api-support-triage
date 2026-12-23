"""Input formats. Unknown fields are rejected, so mistakes in the data show up early."""
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Ticket(Strict):
    id: str = Field(pattern=r"^[\w-]{1,60}$")  # Also used in a file name.
    account_id: str
    subject: str = Field(min_length=1)
    body: str = Field(min_length=1)
    created_at: datetime


class Key(Strict):
    """None means the data does not say."""
    key_id: str = Field(min_length=1)
    masked: str | None = Field(default=None, pattern=r"^\w+_\*{4}\w{4}$")
    status: str | None = None
    created_at: date | None = None
    expires_at: date | None = None


class Account(Strict):
    """None means the data does not say. A check then takes the word of the error code, and says so."""
    account_id: str = Field(min_length=1)
    company: str
    plan: str | None = None
    monthly_quota: int | None = Field(default=None, gt=0)
    quota_used: int | None = Field(default=None, ge=0)
    usage_as_of: datetime | None = None
    rate_limit_per_minute: int | None = Field(default=None, gt=0)
    enabled_features: list[str] | None = None
    keys: list[Key] = []
    account_manager: str | None = None
    contacts: list[str] = []  # Email addresses or domains, such as acme.example. They link a message to its account.


class LogEntry(Strict):
    request_id: str = Field(min_length=1)
    time: datetime
    account_id: str
    method: str
    path: str
    params: dict[str, str]
    status: int
    error_code: str | None
    latency_ms: float = Field(ge=0)


class Export(Strict):
    """One export or file delivery."""
    export_id: str = Field(min_length=1)
    account_id: str
    state: Literal["running", "ready", "failed"]
    requested_at: datetime
    due_at: datetime | None = None
    ready_at: datetime | None = None
    rows_expected: int | None = Field(default=None, ge=0)
    rows_written: int | None = Field(default=None, ge=0)
    link_expires_at: datetime | None = None
    last_download_at: datetime | None = None
    last_download_status: int | None = None


class FieldType(Strict):
    """The type a response field really had, over a period. It never holds the value. Account "*" means every customer."""
    ref: str = Field(min_length=1)
    account_id: str
    method: str
    path: str
    field: str
    type: str
    first_seen: datetime
    last_seen: datetime | None = None


class MergedId(Strict):
    old_id: str = Field(min_length=1)
    new_id: str = Field(min_length=1)
    merged_at: datetime
    account_id: str


class Comparison(Strict):
    """One field, as the platform shows it and as the API returns it. None means it is not there."""
    ref: str = Field(min_length=1)
    account_id: str
    record_id: str = Field(min_length=1)
    field: str
    platform_value: str | None = None
    api_value: str | None = None
    platform_changed_at: datetime | None = None
    api_checked_at: datetime


class Records(Strict):
    """What a team knows besides its request logs. Any part may be empty."""
    exports: list[Export] = []
    field_types: list[FieldType] = []
    merged_ids: list[MergedId] = []
    platform: list[Comparison] = []


CAUSES = ("access", "limits", "request", "outage", "delivery", "contract_mismatch", "api_behind_platform", "data_quality", "how_to", "unknown")
DATA_PROBLEMS = ("wrong_value", "missing", "wrong_link", "duplicate", "out_of_date")
DataProblem = Literal[DATA_PROBLEMS]
CONCERNS = ("none", "legal_threat", "cancellation_or_refund", "security_or_privacy", "exposed_credentials", "other_customers_data", "very_angry", "other")
Cause = Literal[CAUSES]
Concern = Literal[CONCERNS]


class CaseFile(Strict):
    """What the assistant gets. It holds facts, and no cause."""
    ticket_id: str
    created_at: datetime
    subject: str
    message: str
    account: dict | None
    calls_total: int
    calls_failed: int
    call_groups: list[dict]
    named_calls: list[str]
    proven_failures: dict[str, list[str]]
    records: dict[str, list[dict]]
    must_escalate: list[str]
    warnings: list[str]
    docs: dict[str, str]
    more_docs: list[str]


class Decision(Strict):
    """The checked answer. The route comes from code."""
    passed: bool
    problems: list[str]
    cause: Cause
    details: list[str]
    proven: bool
    route: Literal["draft", "escalate"]
    escalate_to: Literal["data_team", "engineering", "support_lead"] | None
    escalation_reasons: list[str]
    copy_account_manager: bool
    outputs: list[str]
