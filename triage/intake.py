"""Takes a customer message from anywhere: pasted, passed on by an assistant's Gmail or helpdesk connector, or saved as a file."""
import re
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr, parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path

from triage.models import Account, Ticket

# Anyone can have an address here, so the domain says nothing about the customer.
SHARED = set("gmail.com googlemail.com outlook.com hotmail.com live.com msn.com yahoo.com icloud.com me.com aol.com proton.me protonmail.com gmx.com gmx.net "
             "mail.com zoho.com yandex.com qq.com 163.com".split())
NOBODY = "unknown"


def account_of(sender: str, accounts: list[Account]) -> str:
    """The account whose contacts hold this address, or its domain. Two matches, or none, means nobody."""
    address = parseaddr(sender or "")[1].lower()
    if address.count("@") != 1:
        return NOBODY
    domain = address.split("@")[1]
    exact = {a.account_id for a in accounts if address in map(str.lower, a.contacts)}
    if not exact and domain not in SHARED:
        exact = {a.account_id for a in accounts if domain in (c.lower().lstrip("@") for c in a.contacts)}
    return exact.pop() if len(exact) == 1 else NOBODY


class Page(HTMLParser):
    """Turns a web page or an HTML email into plain Markdown: headings, text, lists and code."""
    SKIP = {"script", "style", "nav", "footer", "noscript", "svg", "template", "button", "form"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skipping, self.code = [], [], False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skipping.append(tag)
        elif re.fullmatch(r"h[1-4]", tag):
            self.out.append("\n\n" + "#" * int(tag[1]) + " ")
        elif tag == "pre":
            self.code = True
            self.out.append("\n\n```\n")
        elif tag in ("p", "div", "section", "tr", "br", "table", "ul", "ol", "blockquote"):
            self.out.append("\n")
        elif tag == "li":
            self.out.append("\n- ")
        elif tag in ("td", "th"):
            self.out.append(" | ")

    def handle_endtag(self, tag):
        if self.skipping and tag == self.skipping[-1]:
            self.skipping.pop()
        elif tag == "pre":
            self.code = False
            self.out.append("\n```\n")
        elif re.fullmatch(r"h[1-4]|p|table", tag):
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skipping:
            self.out.append(data if self.code else re.sub(r"\s+", " ", data))


def html_to_text(html: str) -> str:
    page = Page()
    page.feed(html)
    page.close()
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+\n", "\n", "".join(page.out))).strip()


def read_message(path: Path, accounts: list[Account]) -> Ticket:
    """Reads one saved message: an .eml from any mail program, or a .txt whose first line is the subject."""
    ident = re.sub(r"[^\w-]+", "-", path.stem).strip("-")[:60] or "message"
    if path.suffix.lower() == ".txt":
        subject, _, body = path.read_text(encoding="utf-8-sig", errors="replace").strip().partition("\n")
        return Ticket(id=ident, account_id=NOBODY, subject=subject.strip() or "(no subject)", body=body.strip() or subject.strip() or "(no text)",
                      created_at=datetime.fromtimestamp(path.stat().st_mtime, timezone.utc))
    with path.open("rb") as f:
        mail = BytesParser(policy=policy.default).parse(f)
    part = mail.get_body(preferencelist=("plain", "html"))
    body = part.get_content() if part else ""
    if part and part.get_content_type() == "text/html":
        body = html_to_text(body)
    try:
        when = parsedate_to_datetime(str(mail["Date"]))
        when = when if when.tzinfo else when.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        when = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
    return Ticket(id=ident, account_id=account_of(str(mail["From"] or ""), accounts), subject=str(mail["Subject"] or "").strip() or "(no subject)",
                  body=body.strip() or "(no text)", created_at=when.astimezone(timezone.utc))
