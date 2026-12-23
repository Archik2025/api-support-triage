"""Zendesk, tested against a small stand-in on this computer. Nothing here reaches the internet."""
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest

from tests.test_own import EXAMPLE
from tests.test_server import body, talk
from triage import data, own, zendesk
from triage.engine import Triage
from triage.zendesk import Zendesk, ZendeskError

SECRET = "not-a-real-secret"


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def answer(self, code, value, **headers):
        self.send_response(code)
        for k, v in headers.items():
            self.send_header(k.replace("_", "-"), v)
        self.end_headers()
        self.wfile.write(json.dumps(value).encode())

    def handle_any(self):
        s, url = self.server.state, urlsplit(self.path)
        size = int(self.headers.get("Content-Length") or 0)
        sent = json.loads(self.rfile.read(size)) if size else None
        s["calls"].append((self.command, url.path, sent))
        if url.path == "/oauth/tokens":
            if sent["client_secret"] != SECRET:
                return self.answer(401, {})
            s["tokens"] += 1
            return self.answer(200, {"access_token": f"tok{s['tokens']}"})
        if s["fail"]:
            code, headers = s["fail"].pop(0)
            return self.answer(code, {}, **headers)
        if self.headers.get("Authorization") != f"Bearer tok{s['tokens']}":
            return self.answer(401, {})
        t, query = s["ticket"], parse_qs(url.query)
        if self.command == "PUT":
            if sent["ticket"]["updated_stamp"] != t["updated_at"]:
                return self.answer(409, {})
            return self.answer(200, {"audit": {"events": [{"type": "Comment", "public": s["saved_as"] or sent["ticket"]["comment"]["public"]}]}})
        if url.path == "/api/v2/search/export":
            second = "page[after]" in query
            return self.answer(200, {"results": [{**t, "id": 901 + second, "subject": "Help ann.other@mail.example"}], "meta": {"has_more": not second, "after_cursor": "c"}})
        if url.path == "/api/v2/tickets/901":
            return self.answer(200, {"ticket": t})
        if url.path == "/api/v2/tickets/901/comments":
            return self.answer(200, {"comments": s["comments"], "users": [{"id": 1, "role": "end-user"}, {"id": 2, "role": "agent"}, {"id": 3, "role": "end-user"}], "meta": {"has_more": False}})
        if url.path == "/api/v2/organizations/55":
            return self.answer(200, {"organization": {"id": 55, "external_id": "W-4403"}})
        return self.answer(404, {})

    do_GET = do_PUT = do_POST = handle_any


def comment(author, text, day="03", public=True):
    return {"author_id": author, "public": public, "plain_body": text, "created_at": f"2026-11-{day}T10:30:00Z"}


@pytest.fixture
def fake():
    server = HTTPServer(("127.0.0.1", 0), Fake)
    server.state = {"calls": [], "tokens": 0, "fail": [], "saved_as": None,
                    "ticket": {"id": 901, "subject": "Refused", "description": "first", "requester_id": 1, "organization_id": 55, "created_at": "2026-11-03T10:00:00Z", "updated_at": "2026-11-03T11:00:00Z"},
                    "comments": [comment(1, "Refused since this morning"), comment(2, "INTERNAL do not share", public=False), comment(2, "Agent answer"), comment(3, "Our lawyer is asking too", "04")]}
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def connect(fake, notes=True, secret=SECRET):
    waits = []
    z = Zendesk(f"http://127.0.0.1:{fake.server_port}", "id", secret, notes, wait=waits.append)
    z.waits = waits
    return z


def test_reads_customer_messages_only(fake):
    t = connect(fake).get("901")
    assert t.account_id == "W-4403" and t.created_at.day == 4
    assert "this morning" in t.body and "lawyer" in t.body
    assert "INTERNAL" not in t.body and "Agent answer" not in t.body


def test_lists_every_page_with_secrets_removed(fake):
    rows = Triage(EXAMPLE, source=connect(fake)).list_tickets()
    assert {r["ticket_id"] for r in rows} == {"901", "902"}
    assert "ann.other" not in str(rows)


def test_a_full_run_saves_an_internal_note(fake, tmp_path):
    t = Triage(EXAMPLE, source=connect(fake))
    call = next(r for r in t._logs if r.error_code == "expired_key")
    answer = {"ticket_id": "901", "cause": "access", "reply": "Your token ran out. Please make a new one in Settings.", "citations": ["access.md#tokens-run-out", call.request_id]}
    _, (found, checked, saved) = talk(tmp_path, ("get_case", {"ticket_id": "901"}), ("check_answer", answer), ("save_note", answer), allow_notes=True, triage=t)
    assert "auth" in body(found)["proven_failures"] and body(found)["must_escalate"] == ["legal threat"]
    assert body(checked)["passed"] and body(saved)["saved"], body(checked)
    writes = [c for c in fake.state["calls"] if c[0] == "PUT"]
    assert len(writes) == 1 and writes[0][2]["ticket"]["comment"]["public"] is False
    assert set(writes[0][2]["ticket"]) == {"comment", "safe_update", "updated_stamp"}
    assert "not sent" in writes[0][2]["ticket"]["comment"]["body"]


def test_notes_off_means_read_only_access(fake):
    z = connect(fake, notes=False)
    z.get("901")
    with pytest.raises(ZendeskError, match="off"):
        z.save_note("901", "x")
    assert fake.state["calls"][0][2]["scope"] == "read"
    assert "PUT" not in [c[0] for c in fake.state["calls"]]


def test_a_public_result_is_reported_loudly(fake):
    fake.state["saved_as"] = True
    with pytest.raises(ZendeskError, match="did not confirm"):
        connect(fake).save_note("901", "x")


def test_waits_when_limited_and_renews_an_old_token(fake):
    fake.state["fail"] = [(429, {"Retry_After": "2"})]
    z = connect(fake)
    assert z.raw("901")["id"] == 901 and z.waits == [2]
    fake.state["tokens"] += 1  # The old token no longer works.
    assert z.raw("901")["id"] == 901


@pytest.mark.parametrize("code, words", [(403, "not allowed"), (404, "no such ticket"), (409, "changed while"), (422, "Closed"), (500, "error 500"), (302, "error 302")])
def test_errors_are_plain_and_hold_no_secret(fake, code, words):
    fake.state["fail"] = [(code, {"Location": "http://127.0.0.1:9/steal"})]
    with pytest.raises(ZendeskError, match=words) as e:
        connect(fake).raw("901")
    assert SECRET not in str(e.value) and e.value.__cause__ is None


def test_a_wrong_secret_is_explained(fake):
    with pytest.raises(ZendeskError, match="refused the sign-in"):
        connect(fake, secret="wrong").raw("901")


def test_ticket_ids_cannot_change_the_address(fake):
    with pytest.raises(ZendeskError):
        connect(fake).raw("901/../../users/1")
    assert fake.state["calls"] == []


def test_an_unlinked_ticket_shows_no_calls(fake):
    fake.state["ticket"]["organization_id"] = None
    t = Triage(EXAMPLE, source=connect(fake))
    c = t.case(t.ticket("901"))
    assert c.account is None and c.calls_total == 0


def test_the_sign_in_comes_from_the_environment(monkeypatch, tmp_path):
    for name in ("SUBDOMAIN", "CLIENT_ID", "CLIENT_SECRET"):
        monkeypatch.delenv(f"ZENDESK_{name}", raising=False)
    with pytest.raises(ZendeskError, match="ZENDESK_SUBDOMAIN"):
        zendesk.from_settings({}, False)
    for name in ("CLIENT_ID", "CLIENT_SECRET"):
        monkeypatch.setenv(f"ZENDESK_{name}", "x")
    for bad in ("evil.example/", "a.b", "https://acme.zendesk.com"):
        monkeypatch.setenv("ZENDESK_SUBDOMAIN", bad)
        with pytest.raises(ZendeskError, match="first part"):
            zendesk.from_settings({}, False)
    monkeypatch.setenv("ZENDESK_SUBDOMAIN", "acme")
    assert zendesk.from_settings({}, False).base == "https://acme.zendesk.com"


def test_only_one_module_uses_the_network_and_it_cannot_reply():
    source = (data.DATA.parent / "triage/zendesk.py").read_text()
    assert source.count('"PUT", f') == 1 and '"DELETE"' not in source
    assert re.findall(r'"public": (\w+)', source) == ["False"]
