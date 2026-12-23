"""The facts code must prove real failures, and refuse a cause the data does not support."""
from datetime import datetime, timedelta, timezone

import pytest

from scoring import expected
from triage.engine import Triage
from triage.models import LogEntry, Ticket

NOW = datetime(2026, 12, 11, 12, tzinfo=timezone.utc)
STARTER, FULL, GROWTH, EXPIRED = "acc_1013", "acc_1003", "acc_1014", "acc_1001"


def call(path="/companies", status=200, code=None, ago=60, params=None, ms=200, account=STARTER):
    call.n += 1
    return LogEntry(request_id=f"req_{900000 + call.n}", time=NOW - timedelta(minutes=ago), account_id=account, method="GET",
                    path=path, params=params or {}, status=status, error_code=code, latency_ms=ms)


call.n = 0


def world(logs, account=STARTER, text="Help"):
    t = Triage()
    t._logs = sorted((r.model_copy(update={"account_id": account}) for r in logs), key=lambda r: r.time)
    return t, Ticket(id="T-900", account_id=account, subject="Help", body=text, created_at=NOW)


def proven(logs, account=STARTER):
    t, ticket = world(logs, account)
    return t.case(ticket).proven_failures


def problems(logs, cause, cites, account=STARTER):
    t, ticket = world(logs, account)
    return t.proof_problems(ticket, cause, cites)


def burst(n=80, ago=30):
    return [call(f"/companies/co_{10000 + i}", 200 if i < 60 else 429, None if i < 60 else "rate_limited", ago) for i in range(n)]


def expired(ago=30):
    return [call("/companies", 401, "expired_key", ago - i) for i in range(4)]


def plan(ago=30):
    return [call("/companies/co_11111/financials", 403, "plan_feature_required", ago - i) for i in range(3)]


def down(n=5, ago=30):
    return [call("/companies/search", 503, "service_unavailable", ago - i, {"q": "oak"}) for i in range(n)]


def pages(last, n=1, **params):
    return [call("/companies", ago=50 - p - 10 * k, params={**params, "page": str(p)}) for k in range(n) for p in range(1, last + 1)]


DOC = "paging.md#reading-all-pages"


def test_the_right_answer_passes_for_every_sample():
    t = Triage()
    for e in [x for x in expected.load(split="dev") if x.ticket_id <= "T-010" or "T-061" <= x.ticket_id <= "T-066"]:  # The rest are scored, not tested, so tests cannot be used to tune on them.
        ticket, cites = t.ticket(e.ticket_id), [q.any_of[0] for q in e.required_evidence]
        assert t.proof_problems(ticket, e.cause, cites) == [], e.ticket_id
        d = t.decide(ticket, e.cause, "Hello", cites, data_problem=e.detail if e.cause == "data_quality" else None)
        assert (d.passed, d.route, d.escalate_to, d.copy_account_manager) == (True, e.route, e.escalate_to, e.copy_account_manager), e.ticket_id


@pytest.mark.parametrize("logs, account, found", [
    (expired(), EXPIRED, {"auth"}),
    ([call(status=401, code="missing_key")], STARTER, {"auth"}),
    (burst(), STARTER, {"rate_limit"}),
    ([call(status=429, code="quota_exceeded")], FULL, {"quota"}),
    (plan(), STARTER, {"plan_limit"}),
    (down(), STARTER, {"outage"}),
    ([call("/companies/search", 200, None, 20 - i, {"q": "oak"}, 14000) for i in range(4)], STARTER, {"outage"}),
    ([call(params={"country": "Germany"}, status=400, code="invalid_parameter")], STARTER, {"bad_request"}),
    (plan() + burst(ago=300), STARTER, {"plan_limit", "rate_limit"}),  # Both are shown. Neither is chosen.
    # Not proven: the account or the spec contradicts the code, or there is too little.
    ([call(status=429, code="rate_limited")], STARTER, set()),
    ([call(status=429, code="quota_exceeded")], STARTER, set()),
    ([call(status=401, code="expired_key")], STARTER, set()),
    ([call("/companies/co_1/financials", 403, "plan_feature_required")], GROWTH, set()),
    ([call(params={"country": "GB"}, status=400, code="invalid_parameter")], STARTER, set()),
    ([call("/companies/search", 500, "internal_error", params={"q": "oak"})], STARTER, set()),
    # After the ticket, or too old.
    ([call(status=401, code="expired_key", ago=-30)], EXPIRED, set()),
    ([call(status=401, code="expired_key", ago=60 * 24 * 9)], EXPIRED, set()),
    ([], STARTER, set()),
])
def test_proves_only_what_the_data_shows(logs, account, found):
    assert set(proven(logs, account)) == found


@pytest.mark.parametrize("params, words", [
    ({"country": "Germany"}, '"Germany"'), ({"per_page": "500"}, "maximum 100"), ({"min_employees": "50"}, "not a parameter"),
    ({"founded_after": "01/02/2020"}, "YYYY-MM-DD"),
])
def test_names_the_exact_bad_parameter(params, words):
    assert any(words in line for line in proven([call(params=params, status=400, code="invalid_parameter")])["bad_request"])


def test_a_cause_needs_calls_that_fit_it():
    calls = expired() + [call()]
    bad, good = calls[0].request_id, calls[-1].request_id
    assert problems(calls, "access", [DOC, bad], EXPIRED) == []
    assert problems(calls, "access", [DOC, good], EXPIRED)       # This call worked.
    assert problems(calls, "access", [bad], EXPIRED)             # No doc section.
    assert "does not prove limits" in problems(calls, "limits", [DOC, bad], EXPIRED)[0]
    assert problems([], "outage", [DOC])                       # The customer says so, but nothing shows it.


def test_paging_needs_a_list_that_was_never_read_further():
    one, all_pages = pages(1, 3, country="ES"), pages(4, 2, country="ES")
    assert problems(one, "request", [DOC, one[0].request_id]) == []
    assert problems(all_pages, "request", [DOC, all_pages[0].request_id])


def test_other_causes():
    record = call("/companies/co_77777")
    assert problems([record], "data_quality", [DOC, record.request_id]) == []
    assert problems([record], "data_quality", [DOC])
    assert problems([], "data_quality", [DOC]) == []           # No calls to cite, for example when they use the console.
    assert problems([record], "how_to", [DOC]) == [] and problems([record], "how_to", [])
    assert problems([], "unknown", []) == []


def test_an_unknown_account_is_handled():
    t, ticket = world([call()], "acc_9999")
    c = t.case(ticket)
    assert c.account is None and c.proven_failures == {} and c.warnings
    assert t.decide(ticket, "unknown", "We will look into it.", []).escalate_to == "support_lead"
    assert t.proof_problems(ticket, "access", [DOC])


def test_the_call_summary_adds_up_and_stays_short():
    t, ticket = world(burst(80) + [call("/companies/search", ago=90, params={"q": f"name{i}"}) for i in range(50)])
    c = t.case(ticket)
    assert sum(g["calls"] for g in c.call_groups) == c.calls_total == 130
    assert c.calls_failed == 20 and len(c.call_groups) == 3


def test_secrets_in_calls_are_removed():
    t, ticket = world([call("/companies/search", params={"q": "ann.other@mail.example"})])
    assert "ann.other" not in t.case(ticket).model_dump_json()


def test_large_docs_are_cut_to_the_best_matches():
    t, ticket = world(expired(), EXPIRED)
    t.config["doc_characters"] = 1500
    c = t.case(ticket)
    assert "authentication.md#key-expiry" in c.docs and c.more_docs
    assert sum(map(len, c.docs.values())) <= 1500


def test_a_how_to_answer_may_not_rest_on_a_failure():
    calls = burst() + [call("/usage", ago=5)]
    failed, worked = calls[-2].request_id, calls[-1].request_id
    assert "the cause is limits" in problems(calls, "how_to", [DOC, failed])[0]
    assert problems(calls, "how_to", [DOC, worked]) == [] == problems(calls, "how_to", [DOC])  # Old failures alone do not block it.
