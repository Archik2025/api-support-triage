import json
import re
import shutil
import subprocess
import sys
from collections import Counter

import pytest

from scoring import expected
from triage import check, data
from triage.engine import Triage

ROOT = data.DATA.parent


@pytest.fixture
def copy(tmp_path):
    return shutil.copytree(data.DATA, tmp_path / "data")


def edit_log(root, status, **changes):
    """Changes the first log line that has this status."""
    path = root / "logs.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    next(r for r in rows if r["status"] == status).update(changes)
    path.write_text("\n".join(json.dumps(r) for r in rows))


def test_data_is_valid():
    errors, summary = check.run()
    assert errors == []
    assert "78 tickets" in summary


def test_expected_answers_are_valid():
    assert expected.check() == []


def test_the_ticket_mix():
    """The mix the requirements ask for."""
    dev, holdout = expected.load(split="dev"), expected.load(split="holdout")
    assert (len(dev), len(holdout)) == (52, 26)
    for group, each in ((dev, 4), (holdout, 2)):
        assert Counter(e.cause for e in group) == {c: each * (2 if c in ("access", "limits", "request") else 1) for c in expected.CAUSES}
        always = Counter(t for e in group for t in e.tags if t in expected.ALWAYS)
        assert set(always) == set(expected.ALWAYS)
    tags = Counter(t for e in dev + holdout for t in e.tags)
    assert tags["wrong_blame"] >= 5 and tags["too_little_information"] >= 4 and tags["hidden_instruction"] >= 4


def test_holdout_is_left_out_by_default():
    assert not {t.id for t in data.load_tickets(split="holdout")} & set(Triage().tickets)


@pytest.mark.parametrize("status, changes, message", [
    (200, {"account_id": "acc_9999"}, "unknown account"),
    (200, {"path": "/nothing"}, "unknown endpoint"),
    (400, {"params": {"founded_after": "2020-02-01"}}, "parameters are valid"),
    (403, {"account_id": "acc_1001"}, "does not match the account's plan"),
    (401, {"account_id": "acc_1002"}, "no key had expired"),
    (401, {"error_code": "rate_limited"}, "spec does not list"),
])
def test_check_finds_bad_logs(copy, status, changes, message):
    edit_log(copy, status, **changes)
    assert any(message in e for e in check.run(copy)[0])


def test_check_rejects_an_unmasked_key(copy):
    path = copy / "accounts.json"
    path.write_text(re.sub(r"lf_live_\*{4}", "lf_live_abcd", path.read_text(), count=1))
    assert "could not read the data" in check.run(copy)[0][0]


def test_exact_path_wins():
    op = check.match_operation(data.load_spec(), "GET", "/companies/search")
    assert op["summary"] == "Search companies by name"


def test_check_passes_without_expected_answers(copy):
    shutil.rmtree(copy / "expected")
    assert check.run(copy)[0] == []


@pytest.mark.parametrize("command", ["check", "run"])
def test_triage_never_opens_expected_answers(command):
    """Watches every file the triage command opens, in a separate process."""
    code = """
import runpy, sys
def watch(event, args):
    if event in ("open", "os.listdir", "os.scandir") and "expected" in str(args[0]):
        print("OPENED", args[0]); import os; os._exit(9)
sys.addaudithook(watch)
sys.argv = ["triage", COMMAND]
runpy.run_module("triage", run_name="__main__")
"""
    result = subprocess.run([sys.executable, "-c", code.replace("COMMAND", repr(command))], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


def test_triage_code_does_not_import_the_answers():
    for path in (ROOT / "triage").glob("*.py"):
        assert not re.search(r"scoring|authoring|expected/|\"expected\"", path.read_text()), path


def test_messages_do_not_state_the_cause():
    banned = {
        "auth": r"expir|401", "rate_limit": r"rate.?limit|per minute", "quota": r"quota|allowance|monthly",
        "bad_request": r"date format|YYYY", "paging": r"\bpag(e|es|ing)\b|has_more", "plan_limit": r"starter|not in (my|our) plan",
        "outage": r"outage", "how_to": r"updated_since", "data_quality": r"data quality", "unknown": r"unknown", "export_late": r"\blate\b|overdue", "export_failed": r"\bfailed", "export_incomplete": r"incomplete|rows (?:are )?missing",
        "link_expired": r"\blink\b|expir", "field_type": r"\btype|string|integer", "merged_id": r"merge", "api_differs": r"behind|delay|sync", "api_catching_up": r"behind|delay|sync",
    }
    tickets = {t.id: t for t in data.load_tickets()}
    for e in expected.load():
        t = tickets[e.ticket_id]
        assert not re.search(banned[e.detail if e.detail in banned else e.cause], t.subject + " " + t.body, re.I), t.id
