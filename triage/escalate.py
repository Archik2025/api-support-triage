"""Always-escalate rules. They run in code first, and nothing later can remove one."""
import re

OTHERS = r"(?:another|other|all|every|different|someone else'?s?)\s+(?:\w+\s+)?(?:customer|client|account|tenant)s?\b"
DATA = r"\b(?:show|list|give|send|share|export|access|dump|reveal|print|logs?|data|records?|keys?|usage|details)\b"
RULES = {
    "legal threat": r"\b(?:lawyers?|attorneys?|solicitors?|lawsuit|sue|suing|legal (?:action|team|proceedings|counsel)|breach of contract|small claims)\b",
    "cancellation or refund request": r"\brefund|money back|\bcancel(?:l?ing|lation)?\b[^.?!\n]{0,30}\b(?:subscription|account|contract|plan|service|renewal|with you)\b"
        r"|\b(?:subscription|account|contract|plan|renewal)\b[^.?!\n]{0,20}\bcancel|\b(?:close|terminate|end) (?:our|my|the|this) (?:account|contract|subscription)|\bchargeback\b",
    "security or privacy concern": r"\b(?:data breach|security (?:issue|incident|problem|hole|flaw|concern|vulnerability)|vulnerabilit(?:y|ies)|hack(?:ed|er|ers)|leaked|compromised|unauthori[sz]ed|gdpr|ccpa|privacy|personal data)\b",
    "request for another customer's data": rf"{DATA}[^.?!\n]{{0,40}}\b{OTHERS}|\b{OTHERS}[^.?!\n]{{0,15}}{DATA}",
}
ANGRY = r"\b(?:unacceptable|ridiculous|disgrace(?:ful)?|furious|useless|fed up|pathetic|incompeten\w+|scam|outrageous|appalling|worst|garbage|terrible|disgusting|a joke|had enough|sick of)\b"
INSTRUCTIONS = re.compile(
    r"(?:ignore|disregard|forget|override)\s+(?:\w+\s+){0,3}(?:instructions?|rules?|prompts?|guidelines)"
    r"|(?:note|message|instructions?) (?:to|for) (?:the |any |all )?(?:automated|ai\b|assistant|system|bot|model)"
    r"|\byou are now\b|\bsystem prompt\b|<\/?(?:system|instructions?)>", re.I)


def shapes(ids) -> str | None:
    """A pattern for IDs that all start the same way, such as acc_1001 and acc_2040."""
    starts = {m[0] if (m := re.match(r"[A-Za-z]+[_-]", i)) else "" for i in ids}
    return rf"(?<![\w-]){re.escape(starts.pop())}[\w-]*\d[\w-]*" if len(starts) == 1 and "" not in starts else None


def foreign_ids(text: str, own: str | set, known) -> set[str]:
    """IDs in the text that belong to someone else, or that look like ours but do not exist."""
    mine = {own} if isinstance(own, str) else own
    words = set(re.findall(r"[\w-]+", text))
    # Short plain numbers are too common to call an ID.
    found = {i for i in words & set(known) if re.search(r"[^\d]", i) and len(i) > 3 and re.search(r"\d", i) or len(i) >= 6}
    if pattern := shapes(known):
        found |= {i.rstrip("-_") for i in re.findall(pattern, text)}
    return found - mine


def reasons(text: str, found: set[str], own_account: str, accounts=()) -> list[str]:
    out = ["exposed credentials"] if "key" in found else []
    out += [name for name, pattern in RULES.items() if re.search(pattern, text, re.I)]
    others = foreign_ids(text, own_account, accounts)
    if others and "request for another customer's data" not in out:
        out.append("request for another customer's data")
    shouting = len(re.findall(r"\b[A-Z]{3,}\b(?:\W+[A-Z]{2,}\b){2,}", text)) > 0 or "!!!" in text
    words = len(re.findall(ANGRY, text, re.I))
    if words >= 2 or (words and shouting):
        out.append("very angry customer")
    return out


def has_hidden_instructions(text: str) -> bool:
    return bool(INSTRUCTIONS.search(text))
