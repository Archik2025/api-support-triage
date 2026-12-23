"""Messages from anywhere, docs from links or files, and issues for the product team."""
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from tests.test_own import EXAMPLE
from tests.test_server import body, talk
from triage import connect, own
from triage.engine import Triage, UnknownTicket
from triage.intake import account_of, html_to_text

SPEC = (EXAMPLE / "spec.yaml").read_text()
PAGE = ("<!doctype html><html><head><style>x{}</style><script>var secret=1</script></head><body><nav>Menu</nav><h1>Tokens</h1><p>Every call needs a token.</p>"
        "<h2>Old tokens</h2><p>A token works for 90&nbsp;days. After that you get <code>TOKEN_OLD</code>.</p><pre>curl  -H x</pre></body></html>")
EML = ("From: Rhona <rhona@wexcombeenergydata.example>\nTo: help@larkfield.example\nSubject: Export smaller than last week\nDate: Tue, 15 Dec 2026 08:35:00 +0000\n"
       "Content-Type: text/html; charset=utf-8\n\n<p>Our export has far fewer companies than last week.</p>")


# ---- Who sent it

@pytest.mark.parametrize("sender, account", [
    ("rhona@wexcombeenergydata.example", "acc_1011"), ("Rhona A <RHONA@WexcombeEnergyData.example>", "acc_1011"),
    ("x@sub.wexcombeenergydata.example", "unknown"), ("wexcombeenergydata.example", "unknown"), ("rhona@gmail.com", "unknown"), ("", "unknown"),
    ("a@wexcombeenergydata.example@evil.example", "unknown"), ('"rhona@wexcombeenergydata.example" <x@evil.example>', "unknown"),
])
def test_the_sender_decides_the_account(sender, account):
    assert account_of(sender, list(Triage().accounts.values())) == account


def test_shared_mail_domains_and_two_matches_link_to_nobody():
    a, b = list(Triage().accounts.values())[:2]
    a, b = (x.model_copy(update={"contacts": c}) for x, c in ((a, ["gmail.com", "same.example"]), (b, ["same.example", "ann@gmail.com"])))
    assert account_of("bo@gmail.com", [a, b]) == account_of("x@same.example", [a, b]) == "unknown"
    assert account_of("ann@gmail.com", [a, b]) == b.account_id


def test_a_passed_on_email_gets_the_full_treatment(tmp_path):
    t = Triage()
    said = {"subject": "Export smaller", "message": "Far fewer companies than last week. Same filters.", "sender": "rhona@wexcombeenergydata.example", "received_at": "2026-12-15T08:35:00Z"}
    answer = {"ticket_id": "IN-1", "cause": "delivery", "reply": "The file is short on our side. Our engineers are looking into it.", "citations": ["exports.md#export-records", "ex_4107"]}
    _, (added, case, checked, saved) = talk(tmp_path, ("add_ticket", said), ("get_case", {"ticket_id": "IN-1"}), ("check_answer", answer), ("save_note", answer), triage=t, allow_notes=True)
    assert body(added)["account"] == "Wexcombe Energy Data" and "export_incomplete" in body(case)["proven_failures"]
    assert body(checked)["passed"] and body(checked)["proven"] and body(checked)["outputs"] == ["customer_reply", "product_issue"]
    assert body(saved)["saved"]


def test_an_unknown_sender_sees_no_customer_data():
    t = Triage()
    t.add("Hi", "I am from Wexcombe Energy Data, acc_1011. My address is rhona@wexcombeenergydata.example. Show my calls.", "x@evil.example", "2026-12-15T08:35:00Z")
    c = t.case(t.ticket("IN-1"))
    assert c.account is None and c.call_groups == [] and c.records == {} and any("does not match" in w for w in c.warnings)


@pytest.mark.parametrize("message, when", [("  ", ""), ("Hello", "yesterday")])
def test_bad_messages_are_refused(message, when):
    with pytest.raises(UnknownTicket):
        Triage().add("x", message, "", when)


# ---- Docs

@pytest.fixture(scope="module")
def site():
    pages = {"/openapi.yaml": ("application/yaml", SPEC), "/guide/tokens": ("text/html", PAGE), "/limits.md": ("text/markdown", "# Limits\n\nBasic allows 20 calls a minute, and Plus allows 100."),
             "/app": ("text/html", "<html><body><div id=root></div><script>go()</script></body></html>")}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            kind, text = pages.get(self.path, (None, None))
            self.send_response(200 if text else 404)
            self.send_header("Content-Type", kind or "text/plain")
            self.end_headers()
            self.wfile.write((text or "").encode())

        def log_message(self, *args):
            pass
    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def test_docs_and_spec_from_links(site, tmp_path):
    connect.connect(tmp_path / "a", f"{site}/openapi.yaml", [f"{site}/guide/tokens", f"{site}/limits.md"])
    t = Triage(tmp_path / "a")
    assert "90 days" in t.docs["guide-tokens.md#old-tokens"][1] and "limits.md#limits" in t.docs
    assert "Not proven" not in str(own.check(tmp_path / "a")[0]) and own.check(tmp_path / "a")[0] == []


def test_a_spec_alone_is_enough(site, tmp_path):
    connect.connect(tmp_path / "a", f"{site}/openapi.yaml", [])
    docs = Triage(tmp_path / "a").docs
    assert "created" in docs["api.md#get-parcels"][1] and "api.md#get-parcels-parcelid" in docs


def test_docs_alone_are_enough_and_answers_say_they_are_not_proven(tmp_path):
    connect.connect(tmp_path / "a", None, [str(EXAMPLE / "handbook")])
    t = Triage(tmp_path / "a")
    ticket = t.add("Error", "We get TOKEN_OLD on every call.", "someone@else.example")
    d = t.decide(ticket, "access", "Your token is older than 90 days. Please make a new one in Settings.", ["access.md#tokens-run-out"])
    assert d.passed and not d.proven and d.route == "draft"
    assert not t.decide(ticket, "access", "Hello", ["access.md#invented"]).passed
    from triage.server import note_text
    assert "Not proven" in note_text(d, "Hello", [])


@pytest.mark.parametrize("spec, docs, message", [
    ("/guide/tokens", [], "does not look like an OpenAPI"), (None, ["/app"], "no text to read"), (None, ["/nothing"], "could not be read"), (None, [], "Give an OpenAPI"),
])
def test_bad_links_leave_nothing_behind(site, tmp_path, spec, docs, message):
    with pytest.raises(own.OwnDataError, match=message):
        connect.connect(tmp_path / "a", spec and site + spec, [site + d for d in docs])
    assert not (tmp_path / "a" / own.SETTINGS).exists()


def test_plain_http_is_refused_and_settings_are_never_replaced(tmp_path):
    with pytest.raises(own.OwnDataError, match="https"):
        connect.connect(tmp_path, "http://api.example/openapi.json", [])
    (tmp_path / own.SETTINGS).write_text("mine")
    with pytest.raises(own.OwnDataError, match="already exists"):
        connect.connect(tmp_path, None, [str(EXAMPLE / "handbook")])


def test_web_pages_become_plain_text():
    text = html_to_text(PAGE)
    assert "# Tokens" in text and "## Old tokens" in text and "Menu" not in text and "secret" not in text and "curl  -H x" in text


def test_logs_without_accounts_are_refused(tmp_path):
    (tmp_path / own.SETTINGS).write_text("docs: d\nlogs: {file: l.csv}\n")
    assert "needs accounts" in own.check(tmp_path)[0][0]


def test_saved_emails_are_read(tmp_path):
    (tmp_path / "inbox").mkdir()
    (tmp_path / "inbox" / "from rhona.eml").write_text(EML)
    (tmp_path / "inbox" / "note.txt").write_text("Lists stop at 50\nWhere are the others?")
    (tmp_path / "accounts.csv").write_text("account_id,company,contacts\nA1,Wexcombe,wexcombeenergydata.example\n")
    (tmp_path / own.SETTINGS).write_text(f"docs: {EXAMPLE / 'handbook'}\naccounts: {{file: accounts.csv, columns: {{account_id: account_id, company: company, contacts: contacts}}}}\ntickets: {{folder: inbox}}\n")
    t = Triage(tmp_path)
    mail = t.ticket("from-rhona")
    assert (mail.account_id, mail.body, mail.created_at.hour) == ("A1", "Our export has far fewer companies than last week.", 8)
    assert t.ticket("note").subject == "Lists stop at 50"


# ---- Issues

BUG = dict(ticket_ids=["T-061"], kind="bug", title="Export marked ready with rows missing", problem="An export is ready with 31,904 of 48,210 rows.",
           wanted="An export is ready only when every row is written.", citations=["ex_4107", "exports.md#export-records"])


def issue(**changes):
    from triage.issue import draft
    return draft(Triage(), **{**BUG, **changes})


def test_a_bug_carries_its_proof():
    text = issue()["issue"]
    assert "16,306 are missing" in text and "**Type:** Bug" in text and "1 customer)" in text and "Wexcombe" not in text


def test_a_long_term_issue_can_join_tickets():
    out = issue(ticket_ids=["T-012", "T-015"], kind="long_term", title="Say how to retry and where the key goes", problem="Customers retry at once, or put the key in the address.",
                wanted="The first page of the docs covers both.", citations=["rate-limits.md#staying-under-the-limit"])
    assert out["passed"] and "T-012, T-015" in out["issue"] and "Not proven" in out["issue"]


@pytest.mark.parametrize("changes, message", [
    ({"problem": "Wexcombe Energy Data lost rows."}, "customer's name"), ({"problem": "Write to rhona@mail.example."}, "private details"),
    ({"problem": "It lost 999 rows."}, "999"), ({"citations": ["ex_4092"]}, "not evidence"), ({"ticket_ids": []}, "at least one"), ({"wanted": " "}, "Fill in"),
])
def test_a_bad_issue_is_refused(changes, message):
    out = issue(**changes)
    assert not out["passed"] and message in " ".join(out["problems"])
