"""Exports, field types, merged IDs and platform values: prove real faults, refuse weak ones, and never show another customer's."""
from datetime import timedelta
from pathlib import Path

import pytest

from tests.test_facts import NOW, STARTER, call
from tests.test_own import EXAMPLE, change, folder  # noqa: F401
from tests.test_server import body, talk
from triage import own
from triage.engine import Triage
from triage.models import Comparison, Export, FieldType, MergedId, Records, Ticket

OTHER = "acc_1014"
EXPORT_DOC, FIELD_DOC, ID_DOC, API_DOC = "exports.md#export-records", "companies.md#record-fields", "companies.md#merged-records", "data-freshness.md#web-app-and-api"


def ago(hours):
    return NOW - timedelta(hours=hours)


def world(logs=(), text="Help", **records):
    t = Triage()
    t._logs, t._records = sorted((r.model_copy(update={"account_id": STARTER}) for r in logs), key=lambda r: r.time), Records(**records)
    return t, Ticket(id="T-900", account_id=STARTER, subject="Help", body=text, created_at=NOW)


def export(**k):
    return Export(**{"export_id": "ex_1", "account_id": STARTER, "state": "ready", "requested_at": ago(30), "ready_at": ago(29), "rows_expected": 100, "rows_written": 100, **k})


def shape(kind="string", field="employee_count", **k):
    return FieldType(**{"ref": "shape_1", "account_id": "*", "method": "GET", "path": "/companies/{company_id}", "field": field, "type": kind, "first_seen": ago(20), **k})


def compare(platform="340", api="212", changed=48, **k):
    return Comparison(**{"ref": "cmp_1", "account_id": "*", "record_id": "co_77777", "field": "employee_count", "platform_value": platform, "api_value": api,
                         "platform_changed_at": changed and ago(changed), "api_checked_at": ago(1), **k})


def merged(**k):
    return MergedId(**{"old_id": "co_77777", "new_id": "co_88888", "merged_at": ago(10), "account_id": "*", **k})


def names(t, ticket):
    return set(t.case(ticket).proven_failures)


@pytest.mark.parametrize("e, found", [
    (export(), set()),
    (export(rows_written=60), {"export_incomplete"}),
    (export(state="failed", ready_at=None, rows_written=None), {"export_failed"}),
    (export(state="running", ready_at=None, rows_written=10), set()),                    # Still being written.
    (export(state="running", ready_at=None, due_at=ago(5)), {"export_late"}),
    (export(due_at=ago(29.5)), {"export_late"}),
    (export(ready_at=NOW + timedelta(hours=1), rows_written=60), set()),                 # Not ready yet when the ticket came in.
    (export(link_expires_at=ago(5), last_download_at=ago(4), last_download_status=410), {"link_expired"}),
    (export(link_expires_at=ago(5), last_download_at=ago(6), last_download_status=500), set()),  # Failed while the link still worked.
    (export(link_expires_at=ago(5), last_download_at=ago(6), last_download_status=200), set()),
    (export(rows_expected=None, rows_written=5), set()),
    (export(rows_written=60, requested_at=ago(24 * 9)), set()),                          # Too old.
    (export(rows_written=60, account_id=OTHER), set()),
])
def test_exports(e, found):
    assert names(*world(exports=[e])) == found


@pytest.mark.parametrize("f, found", [
    (shape(), {"field_type"}),
    (shape("integer"), set()),
    (shape("null"), set()),
    (shape("absent"), {"field_type"}),              # The spec says this field is always there.
    (shape("absent", "download_url", path="/exports/{export_id}"), set()),  # It says no such thing about this one.
    (shape("string", "nickname"), set()),           # Not in the spec, so nothing was promised.
    (shape("string", "name"), set()),
    (shape(path="/companies/search"), set()),       # This customer did not call it.
    (shape(last_seen=ago(15)), set()),              # Over before the customer's call.
    (shape(account_id=OTHER), set()),
])
def test_field_types(f, found):
    assert names(*world([call("/companies/co_77777", ago=60), call("/exports/ex_1", ago=60)], field_types=[f])) == found


@pytest.mark.parametrize("m, status, found", [
    (merged(), 404, {"merged_id"}),
    (merged(), 200, set()),
    (merged(merged_at=ago(24 * 400)), 404, set()),  # The promise was for 12 months.
    (merged(account_id=OTHER), 404, set()),
    (merged(old_id="co_11111"), 404, set()),
])
def test_merged_ids(m, status, found):
    calls = [call("/companies/co_77777", status, "not_found" if status == 404 else None)]
    assert names(*world(calls, merged_ids=[m])) == found


def test_an_old_id_is_no_fault_unless_the_docs_promise_it():
    t, ticket = world([call("/companies/co_77777", 404, "not_found")], merged_ids=[merged()])
    t.config["merged_ids_work_days"] = 0
    assert names(t, ticket) == set()


@pytest.mark.parametrize("c, found", [
    (compare(), {"api_differs"}),
    (compare(changed=5), {"api_catching_up"}),
    (compare(changed=None), {"api_differs"}),       # Not known, so a person must look.
    (compare(api=None), {"api_differs"}),
    (compare("1,150", "1150"), set()),
    (compare(record_id="co_11111"), set()),         # Not a record this customer asked about.
    (compare(account_id=OTHER), set()),
])
def test_platform_values(c, found):
    assert names(*world([call("/companies/co_77777")], platform=[c])) == found


def test_only_the_newest_comparison_counts():
    fixed = compare(api="340", ref="cmp_2").model_copy(update={"api_checked_at": ago(0.5)})
    assert names(*world([call("/companies/co_77777")], platform=[fixed, compare()])) == set()


def test_another_customers_records_stay_hidden():
    secret = dict(exports=[export(export_id="ex_9", account_id=OTHER, rows_written=1)], platform=[compare(account_id=OTHER)],
                  merged_ids=[merged(account_id=OTHER)], field_types=[shape(account_id=OTHER)])
    t, ticket = world([call("/companies/co_77777")], "What about co_77777 and ex_9?", **secret)
    case = t.case(ticket)
    assert case.records == {} and "co_88888" not in case.model_dump_json()
    d = t.decide(ticket, "delivery", "Your export ex_9 is short.", [EXPORT_DOC, "ex_9"])
    assert not d.passed and any("ex_9" in p for p in d.problems)


def test_a_made_up_ref_in_a_reply_is_still_caught():
    t = Triage()
    problems = t.decide(t.ticket("T-061"), "delivery", "See req_199999 and ex_9999.", [EXPORT_DOC, "ex_4107"]).problems
    assert any("req_199999" in p for p in problems) and any("ex_9999" in p for p in problems)


def test_the_route_depends_on_whose_fault_it_is():
    late = export(link_expires_at=ago(5), last_download_at=ago(4), last_download_status=410)
    ours = late.model_copy(update={"rows_written": 60})
    for e, route in ((late, "draft"), (ours, "escalate")):
        t, ticket = world(exports=[e])
        assert t.decide(ticket, "delivery", "Hello", [EXPORT_DOC, "ex_1"]).route == route
    t, ticket = world(exports=[late])
    d = t.decide(ticket, "delivery", "Hello", [EXPORT_DOC])   # Nothing cited, so nothing shows that a reply is enough.
    assert not d.passed and d.route == "escalate"
    assert t.decide(ticket, "delivery", "Hello", [EXPORT_DOC, "ex_1"], "legal_threat").escalate_to == "support_lead"


@pytest.mark.parametrize("cause, doc", [("delivery", EXPORT_DOC), ("contract_mismatch", FIELD_DOC), ("api_behind_platform", API_DOC)])
def test_new_causes_are_refused_without_proof(cause, doc):
    t, ticket = world([call("/companies/co_77777")])
    assert "does not prove" in t.proof_problems(ticket, cause, [doc])[0]


def test_a_data_problem_must_be_named():
    t = Triage()
    cites = ["data-freshness.md#reporting-a-wrong-or-missing-record", "req_100410"]
    assert not t.decide(t.ticket("T-007"), "data_quality", "We will check it.", cites).passed
    d = t.decide(t.ticket("T-007"), "data_quality", "We will check it.", cites, data_problem="wrong_value")
    assert d.passed and d.details == ["wrong_value"]


def test_a_natural_reply_passes(tmp_path):
    say = {"T-061": ("delivery", "You are right, and your loader is fine. The file holds 31,904 of 48,210 rows, so 16,306 are missing. Our engineers are looking into it.", [EXPORT_DOC, "ex_4107"], "engineering"),
           "T-066": ("api_behind_platform", "The web app changed at 09:10 UTC today. The API can take up to 24 hours to follow, so please check again after 09:10 UTC on 18 December.", [API_DOC, "cmp_502"], None)}
    calls = [("check_answer", {"ticket_id": t, "cause": c, "reply": r, "citations": x}) for t, (c, r, x, _) in say.items()]
    for result, (*_, team) in zip(talk(tmp_path, *calls)[1], say.values()):
        assert body(result)["passed"] and body(result)["escalate_to"] == team, body(result)


def test_another_companys_record_files_work():
    t = Triage(EXAMPLE)
    short, behind = t.case(t.ticket("886")), t.case(t.ticket("885"))
    assert "593 are missing" in " ".join(short.proven_failures["export_incomplete"])
    assert "api_differs" in behind.proven_failures and len(behind.records["platform"]) == 1  # Not the other customer's parcel.


@pytest.mark.parametrize("file, old, new, message", [
    ("triage.yaml", "DONE: ready", "DONE: finished", "finished is not a state we know"),
    ("triage.yaml", "DONE: ready, ", "", "report-files.csv, line 2: the state is not one of"),
    ("report-files.csv", "RF-72", "RF-71", "RF-71 appears more than once"),
    ("portal-compare.csv", "2026-11-03 08:35", "soon", "portal-compare.csv, line 2"),
])
def test_mistakes_in_record_files_get_a_clear_message(folder, file, old, new, message):  # noqa: F811
    change(folder, file, old, new)
    assert message in " ".join(own.check(folder)[0])


def test_field_types_and_merged_ids_load_from_files(folder):  # noqa: F811
    change(folder, "triage.yaml", "exports:", "field_types: {file: types.csv}\nmerged_ids: {file: merged.csv}\nexports:")
    (Path(folder) / "types.csv").write_text("account_id,method,path,field,type,first_seen\n*,get,/parcels,data,Array,2026-11-01\n")
    (Path(folder) / "merged.csv").write_text("account_id,old_id,new_id,merged_at\nW-9999,P1,P2,2026-11-01\n")
    problems, notes = own.check(folder)
    text = " ".join(notes)
    assert problems == [] and "the spec does not describe /parcels data" in text and "merged_ids_work_days" in text and "1 accounts are not in the account list" in text
