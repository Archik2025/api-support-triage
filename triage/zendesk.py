"""Reads tickets from Zendesk and writes internal notes. It has no way to reply to a customer.

This is the only module that uses the network. It signs in with an OAuth client, because Zendesk is
ending API tokens: accounts made on or after 28 July 2026 cannot use them.
"""
import json
import os
import re
import time
from datetime import datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

from triage import certificates
from triage.models import Ticket

HINTS = {401: "Zendesk refused the sign-in. Check the client ID and secret.", 403: "This Zendesk user or client is not allowed to do that.",
         404: "Zendesk has no such ticket, or this user cannot see it.", 409: "The ticket changed while the note was being saved. Look at it again, then retry.",
         422: "Zendesk refused the change. Closed tickets cannot take notes.", 429: "Zendesk is limiting calls. Wait a minute and try again."}


class ZendeskError(ValueError):
    pass


class NoRedirects(HTTPRedirectHandler):
    """A redirect could carry the sign-in to another website."""
    def redirect_request(self, *args):
        return None


class Zendesk:
    def __init__(self, base: str, client_id: str, secret: str, allow_notes: bool = False, account_from: str = "organization",
                 query: str = "status<solved", limit: int = 100, wait=time.sleep):
        self.base, self.client_id, self.secret, self.allow_notes = base, client_id, secret, allow_notes
        self.account_from, self.query, self.limit, self.wait = account_from, query, limit, wait
        self.token, self.open = None, build_opener(NoRedirects, HTTPSHandler(context=certificates.context())).open

    # ---- Calls ----

    def request(self, method: str, path: str, body: dict | None = None) -> dict:
        headers = {"Accept": "application/json", "Content-Type": "application/json", "User-Agent": "api-support-triage"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        req = Request(self.base + path, method=method, headers=headers, data=json.dumps(body).encode() if body is not None else None)
        with self.open(req, timeout=20) as answer:
            return json.load(answer)

    def sign_in(self) -> None:
        """Asks for the least access that works: read only, unless notes are on. The token stays in memory."""
        self.token = None
        self.token = self.request("POST", "/oauth/tokens", {
            "grant_type": "client_credentials", "client_id": self.client_id, "client_secret": self.secret,
            "scope": "read tickets:write" if self.allow_notes else "read", "expires_in": 3600})["access_token"]

    def call(self, method: str, path: str, body: dict | None = None) -> dict:
        renewed = False
        for attempt in range(4):
            try:
                if not self.token:
                    renewed = True
                    self.sign_in()
                return self.request(method, path, body)
            except HTTPError as e:
                if e.code == 401 and not renewed:
                    self.token = None  # The token ran out. Get a new one, once.
                    continue
                if e.code == 429 and attempt < 3:
                    pause = e.headers.get("Retry-After", "")
                    if (seconds := int(pause) if pause.isdigit() else 5) <= 30:
                        self.wait(seconds)
                        continue
                raise ZendeskError(HINTS.get(e.code, f"Zendesk answered with error {e.code}.")) from None
            except (URLError, TimeoutError, OSError):
                # A note may have been saved before the connection broke, so nothing is retried here.
                raise ZendeskError("Zendesk could not be reached." + (" Check the ticket before you save the note again." if method == "PUT" else "")) from None
            except (KeyError, ValueError):
                raise ZendeskError("Zendesk sent an answer that could not be read. Check the subdomain.") from None
        raise ZendeskError(HINTS[429])

    # ---- Reading ----

    def open_tickets(self) -> list[dict]:
        """The newest open tickets, up to the limit."""
        found, cursor = [], None
        for _ in range(20):
            args = {"filter[type]": "ticket", "query": self.query, "page[size]": 100} | ({"page[after]": cursor} if cursor else {})
            page = self.call("GET", f"/api/v2/search/export?{urlencode(args)}")
            found += page["results"]
            cursor = page.get("meta", {}).get("after_cursor")
            if not page.get("meta", {}).get("has_more") or not cursor:
                break
        found.sort(key=lambda t: t["created_at"], reverse=True)
        return [{"ticket_id": str(t["id"]), "subject": t.get("subject") or "(no subject)", "created_at": t["created_at"]} for t in found[:self.limit]]

    def raw(self, ticket_id: str) -> dict:
        if not re.fullmatch(r"\d{1,20}", ticket_id):
            raise ZendeskError("A Zendesk ticket ID is a number.")
        return self.call("GET", f"/api/v2/tickets/{ticket_id}")["ticket"]

    def account_of(self, t: dict) -> str:
        """The customer's account ID, from a field that only the support team can edit.

        A ticket field is not offered here. A customer could type another customer's account into it.
        """
        kind, ident = ("organizations", t.get("organization_id")) if self.account_from == "organization" else ("users", t.get("requester_id"))
        if not ident:
            return "unknown"
        return str(self.call("GET", f"/api/v2/{kind}/{int(ident)}")[kind[:-1]].get("external_id") or "unknown")

    def messages(self, t: dict) -> tuple[list[str], str]:
        """Everything customers wrote on the ticket, oldest first, and the time of the last message. Internal notes and agents are left out."""
        out, last, cursor = [], t["created_at"], None
        for _ in range(20):
            args = {"include": "users", "page[size]": 100} | ({"page[after]": cursor} if cursor else {})
            page = self.call("GET", f"/api/v2/tickets/{int(t['id'])}/comments?{urlencode(args)}")
            customers = {u["id"] for u in page.get("users", []) if u.get("role") == "end-user"} | {t.get("requester_id")}
            for c in page["comments"]:
                if c.get("public") and c.get("author_id") in customers:
                    out.append(c.get("plain_body") or c.get("body") or "")
                    last = max(last, c["created_at"])
            cursor = page.get("meta", {}).get("after_cursor")
            if not page.get("meta", {}).get("has_more") or not cursor:
                break
        return [m for m in out if m.strip()], last

    def get(self, ticket_id: str) -> Ticket:
        t = self.raw(ticket_id)
        texts, last = self.messages(t)
        return Ticket(id=str(t["id"]), account_id=self.account_of(t), subject=t.get("subject") or "(no subject)",
                      body="\n\n---\n\n".join(texts) or t.get("description") or "(no text)", created_at=datetime.fromisoformat(last))

    # ---- Writing. Internal notes only. ----

    def save_note(self, ticket_id: str, text: str) -> None:
        if not self.allow_notes:
            raise ZendeskError("Saving notes is off.")
        now = self.raw(ticket_id)
        comment = {"body": text, "public": False}
        done = self.call("PUT", f"/api/v2/tickets/{int(now['id'])}", {"ticket": {"comment": comment, "safe_update": True, "updated_stamp": now["updated_at"]}})
        saved = [e for e in done.get("audit", {}).get("events", []) if e.get("type") == "Comment"]
        if not saved or any(e.get("public") is not False for e in saved):
            raise ZendeskError("Zendesk did not confirm that the note is internal. Open the ticket and check it now.")


def from_settings(part: dict, allow_notes: bool) -> Zendesk:
    """Reads the sign-in from the environment only. It is never read from a file, printed or saved."""
    if missing := [n for n in ("ZENDESK_SUBDOMAIN", "ZENDESK_CLIENT_ID", "ZENDESK_CLIENT_SECRET") if not os.environ.get(n)]:
        raise ZendeskError(f"Set these environment variables first: {', '.join(missing)}.")
    subdomain = os.environ["ZENDESK_SUBDOMAIN"]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,62}", subdomain):
        raise ZendeskError("ZENDESK_SUBDOMAIN is only the first part of the address: use acme for acme.zendesk.com.")
    account_from = part.get("account_from", "organization")
    if account_from not in ("organization", "requester"):
        raise ZendeskError("account_from must be organization or requester.")
    return Zendesk(f"https://{subdomain}.zendesk.com", os.environ["ZENDESK_CLIENT_ID"], os.environ["ZENDESK_CLIENT_SECRET"], allow_notes,
                   account_from, str(part.get("query", "status<solved")), int(part.get("limit", 100)))
