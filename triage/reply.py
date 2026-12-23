"""Checks a reply that an assistant or a person wrote. Finds problems; never rewrites."""
import re

from triage.escalate import foreign_ids
from triage.redact import redact

NOT = r"(?!'t|not\b|n't|\s+(?:not|never)\b)"
PROMISES = {
    "promises a refund or credit": rf"\b(?:we|i|you)(?:'ll| will| can| have|'ve|'d be happy to| are going to| would like to){NOT}[^.?!\n]{{0,50}}\b(?:refund|credit|compensat|reimburse|waive|discount|free of charge|at no cost)"
        r"|\b(?:refund|credit|discount)\b[^.?!\n]{0,20}\b(?:has been|was|will be|is on its way|issued|applied)(?! not)\b",
    "promises a fix date": r"\b(?:fixed|resolved|restored|corrected|working|back up|back online|updated|sorted)\b[^.?!\n]{0,20}\b(?:by|within|in the next|before|today|tomorrow|tonight|shortly|soon(?! as)|next week)\b"
        r"|(?:\bwill|'ll|\bgoing to) (?:fix|resolve|correct|restore)\b[^.?!\n]{0,40}\b(?:by|within|in the next|before|today|tomorrow|tonight|shortly|soon|next week)\b",
    "promises a plan change": rf"\b(?:we|i)(?:'ll| will| can| have|'ve){NOT}[^.?!\n]{{0,30}}\b(?:(?:upgrad|enabl|activat|switch(?:ed)? on|unlock|increas|extend|reset your|add)\w*|rais\w+[^.?!\n]{{0,20}}\b(?:limit|allowance|quota|plan)s?\b)"
        r"|\b(?:has|have) been (?:upgraded|enabled|activated|switched on|unlocked|increased|extended)\b",
}


def names(company: str, text: str) -> bool:
    return bool(re.search(rf"(?<!\w){re.escape(company)}(?!\w)", text, re.I))


def numbers(text: str) -> set[str]:
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    return {str(int(n)) for n in re.findall(r"\d+", text)}


def check(triage, ticket, reply: str, citations: list[str]) -> list[str]:
    """Returns a list of problems with the words and refs. An empty list means the reply passed."""
    problems = []
    reply = reply.replace("\u2019", "'")
    if not reply.strip():
        return ["The reply is empty."]
    case = triage.case(ticket)
    own = triage.evidence_refs(ticket)
    for ref in citations:
        if ref not in own and ref not in triage.docs:
            problems.append(f"{ref[:60]!r} is not evidence for this ticket.")
    known_text = case.model_dump_json() + " ".join(triage.docs[c][1] for c in citations if c in triage.docs)
    for rid in sorted(foreign_ids(reply, own, triage.request_ids()) | foreign_ids(reply, own, triage.export_ids())):
        problems.append(f"The reply mentions {rid}, which is not evidence for this ticket.")
    for aid in sorted(foreign_ids(reply, ticket.account_id, triage.accounts)):
        problems.append(f"The reply mentions another account, {aid}.")
    for a in triage.accounts.values():
        if a.account_id != ticket.account_id and len(a.company) > 2 and names(a.company, reply) and not names(a.company, known_text):
            problems.append(f"The reply names another customer, {a.company}.")
    if "key" in redact(reply)[1]:
        problems.append("The reply contains an API key or password.")
    for name, pattern in PROMISES.items():
        if m := re.search(pattern, reply, re.I):
            problems.append(f'The reply {name}: "{m.group(0).strip()}".')
    plain = re.sub(r"\b[A-Za-z]+_\w+|\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", "", reply)
    unknown = {n for n in numbers(plain) - numbers(known_text) if int(n) > 10}
    if unknown:
        problems.append(f"These numbers are not in the evidence: {', '.join(sorted(unknown, key=int))}.")
    return problems
