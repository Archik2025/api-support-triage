"""Removes keys, tokens, emails and phone numbers before any text leaves the tool."""
import re

SECRETS = [
    r"\b(?:lf|sk|pk|rk)[_-](?:live|test|proj|ant)[_-][A-Za-z0-9_\-]{8,}",
    r"\bsk-[A-Za-z0-9_\-]{16,}",
    r"\bgh[pousr]_[A-Za-z0-9]{20,}",
    r"\bxox[abprs]-[A-Za-z0-9\-]{10,}",
    r"\bAKIA[A-Z0-9]{16}\b",
    r"\beyJ[\w\-]+\.[\w\-]+\.[\w\-]+",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)",
    r"(?<=bearer )[A-Za-z0-9._\-]{12,}",
    # "password: x", "api_key=x", "X-Api-Key: x". The value needs a digit, so ordinary words are kept.
    r"(?:(?<=key: )|(?<=key=)|(?<=key is )|(?<=token: )|(?<=token=)|(?<=token is )|(?<=secret: )|(?<=secret=))(?=[^\s'\"]*\d)[^\s'\"&]{12,}",
    r"(?:(?<=password: )|(?<=password=)|(?<=password is ))[^\s'\"&]{4,}",
]
SECRET = re.compile("|".join(f"(?:{p})" for p in SECRETS), re.I | re.S)
EMAIL = re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+")
PHONE = re.compile(r"(?<![\w/\-.])(?:\+\d|\(?0)[\d\s().\-]{7,}\d(?![\w/])")


def redact(text: str) -> tuple[str, set[str]]:
    """Returns the cleaned text and the kinds of thing removed."""
    found = set()
    for kind, pattern in (("key", SECRET), ("email", EMAIL), ("phone", PHONE)):
        text, n = pattern.subn(f"[{kind} removed]", text)
        if n:
            found.add(kind)
    return text, found
