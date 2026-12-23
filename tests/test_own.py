"""A team's own data: other names, codes and formats, and clear messages when something is wrong."""
import shutil
from pathlib import Path

import pytest

from triage import own
from triage.engine import Triage

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "parcel-api"


@pytest.fixture
def folder(tmp_path):
    return shutil.copytree(EXAMPLE, tmp_path / "mine")


def change(folder, file, old, new):
    path = folder / file
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new))


def refs(t, ticket_id, code):
    return [r.request_id for r in t.logs_for(t.ticket(ticket_id)) if r.error_code == code]


@pytest.mark.parametrize("case, proven, cause, code, doc", [
    ("881", {"rate_limit", "export_incomplete"}, "limits", "rate_limited", "limits.md#limits"),
    ("882", {"quota"}, "limits", "quota_exceeded", "limits.md#monthly-calls"),
    ("884", {"auth"}, "access", "expired_key", "access.md#tokens-run-out"),
])
def test_another_companys_files_work(case, proven, cause, code, doc):
    t = Triage(EXAMPLE)
    c = t.case(t.ticket(case))
    assert set(c.proven_failures) == proven
    assert t.proof_problems(t.ticket(case), cause, [doc, refs(t, case, code)[0]]) == []


def test_cursor_paging_is_proven():
    t = Triage(EXAMPLE)
    ticket = t.ticket("883")
    ref = t.logs_for(ticket)[0].request_id
    assert t.proof_problems(ticket, "request", ["guides/reading-lists.md#reading-lists", ref]) == []


def test_status_codes_features_and_shared_parameters():
    t = Triage(EXAMPLE)
    late = t.ticket("881").model_copy(update={"created_at": max(r.time for r in t._logs)})
    proven = t.case(late).proven_failures
    assert "webhooks" in " ".join(proven["plan_limit"])           # A 403 with no code, from the features list.
    assert "created, moving, delivered" in " ".join(proven["bad_request"])  # An enum behind two refs.


def test_docs_are_split_at_headings_but_not_inside_code():
    names = set(Triage(EXAMPLE).docs)
    assert {"access.md#access", "access.md#tokens-run-out", "guides/reading-lists.md#filter-by-state"} <= names
    assert not any("comment" in n for n in names)


def test_check_says_what_was_left_out():
    problems, notes = own.check(EXAMPLE)
    assert problems == [] and any("1 log lines were left out" in n for n in notes)
    t = Triage(EXAMPLE)
    assert any("could not be read" in w for w in t.case(t.ticket("881")).warnings)


def test_other_customers_ids_are_caught():
    t = Triage(EXAMPLE)
    ticket = t.ticket("883")
    foreign = refs(t, "881", "rate_limited")[0]
    problems = t.decide(ticket, "how_to", f"See W-4401 and W-9999, call {foreign}. Osterlind Books had it too.", ["limits.md#limits", foreign]).problems
    text = " ".join(problems)
    assert all(x in text for x in ("W-4401", "W-9999", "Osterlind", "is not evidence"))
    asks = ticket.model_copy(update={"body": "What did W-4401 do?"})
    assert "request for another customer's data" in t.case(asks).must_escalate


def test_missing_account_details_are_stated_not_guessed(folder):
    change(folder, "triage.yaml", ", monthly_quota: Included calls, quota_used: Calls this month, rate_limit_per_minute: Per minute, enabled_features: Add-ons", "")
    t = Triage(folder)
    assert "does not give the usage" in " ".join(t.case(t.ticket("882")).proven_failures["quota"])
    assert "Not given" in " ".join(own.check(folder)[1])


@pytest.mark.parametrize("file, old, new, message", [
    ("triage.yaml", "Customer No, company", "Client, company", "has no column called Client. It has: Customer No"),
    ("triage.yaml", "TOKEN_OLD: expired_key", "TOKEN_OLD: too_old", "too_old is not a meaning we know"),
    ("triage.yaml", "docs: handbook", "docs: manual", "manual was not found"),
    ("triage.yaml", "spec: spec.yaml", "spec: customers.csv", "does not look like an OpenAPI"),
    ("triage.yaml", "[/webhooks]", "[/hooks]", "not in the spec: /hooks"),
    ("triage.yaml", "[access.md#tokens-run-out]", "[access.md#nope]", "access.md#nope"),
    ("triage.yaml", "page_parameter: cursor", "page_param: cursor", "page_param"),
    ("triage.yaml", "features:", "feature:", "feature"),
    ("triage.yaml", "spec: spec.yaml", "spec: [", "not valid YAML"),
    ("tickets.csv", "2026-11-03 10:00", "yesterday", "tickets.csv, line 4"),
    ("tickets.csv", "882,", "881,", "881 appears more than once"),
    ("customers.csv", "W-4402", "W-4401", "W-4401 appears more than once"),
])
def test_mistakes_get_a_clear_message(folder, file, old, new, message):
    change(folder, file, old, new)
    problems, _ = own.check(folder)
    assert message in " ".join(problems)


def test_unmapped_codes_are_reported(folder):
    change(folder, "triage.yaml", "SLOW_DOWN: rate_limited, ", "")
    assert "SLOW_DOWN (8 calls)" in " ".join(own.check(folder)[1])


def test_a_bad_value_is_never_repeated(folder):
    change(folder, "keys.csv", "2026-11-02", "sk-secretsecretsecret99")
    assert "secret" not in " ".join(own.check(folder)[0])


def test_a_full_key_in_the_key_list_is_hidden(folder):
    change(folder, "keys.csv", "tok-c1", "sk-abcdEFGH1234567890xyz")
    t = Triage(folder)
    assert "abcdEFGH" not in t.case(t.ticket("884")).model_dump_json()


def test_the_template_is_valid_and_never_replaced(tmp_path):
    own.init(tmp_path)
    (tmp_path / "docs").mkdir()
    assert own.read_config(tmp_path)["spec"] == "openapi.yaml"
    (tmp_path / own.SETTINGS).write_text("mine")
    assert "not changed" in own.init(tmp_path) and (tmp_path / own.SETTINGS).read_text() == "mine"


@pytest.mark.parametrize("value", ["2026-11-03T09:00:00Z", "2026-11-03 09:00", "2026-11-03T10:00:00+01:00", "1793696400", 1793696400000])
def test_times(value):
    assert own.as_time(value).isoformat() == "2026-11-03T09:00:00+00:00"


def test_large_docs_can_be_searched(folder, tmp_path):
    from tests.test_server import body, talk
    change(folder, "triage.yaml", "settings:", "settings:\n  doc_characters: 300")
    tools, (found,) = talk(tmp_path, ("search_docs", {"query": "webhooks add-on"}), triage=Triage(folder))
    assert "search_docs" in tools and next(iter(body(found))).startswith("webhooks.md")
    assert "search_docs" not in talk(tmp_path, triage=Triage(EXAMPLE))[0]
