"""Turns tickets into an issue for the product team. It checks the words and adds the proof. It files nothing."""
from typing import Literal

from triage import facts
from triage.redact import redact
from triage.reply import names, numbers

Kind = Literal["bug", "long_term"]
LABELS = {"bug": "Bug", "long_term": "Long-term improvement"}


def draft(triage, ticket_ids: list[str], kind: str, title: str, problem: str, wanted: str, citations: list[str]) -> dict:
    if not ticket_ids:
        return {"passed": False, "problems": ["Name at least one ticket."], "issue": None}
    tickets = [triage.ticket(i) for i in dict.fromkeys(ticket_ids)]
    text, problems, known, refs, proof = "\n".join((title, problem, wanted)), [], "", set(), []
    if not all(x.strip() for x in (title, problem, wanted)):
        problems.append("Fill in the title, problem and wanted.")
    for t in tickets:
        refs |= triage.evidence_refs(t)
        known += triage.case(t).model_dump_json()
        for name, (found, lines) in facts.failures(triage.data_for(t)).items():
            if set(found) & set(citations):
                proof += [f"- {name.replace('_', ' ')}: {line}" for line in lines]
    for c in citations:
        if c in triage.docs:
            known += triage.docs[c][1]
        elif c not in refs:
            problems.append(f"{c[:60]!r} is not evidence for these tickets.")
    problems += [f"Leave out the customer's name, {a.company}." for a in triage.accounts.values() if len(a.company) > 2 and names(a.company, text)]
    if hidden := redact(text)[1]:
        problems.append(f"Leave out private details: {', '.join(sorted(hidden))}.")
    if unknown := {n for n in numbers(text) - numbers(known) if int(n) > 10}:
        problems.append(f"These numbers are not in the evidence: {', '.join(sorted(unknown, key=int))}.")
    if problems:
        return {"passed": False, "problems": problems, "issue": None}
    customers = {t.account_id for t in tickets if t.account_id in triage.accounts}
    docs = [c for c in citations if c in triage.docs]
    lines = [f"# {title.strip()}", "", f"**Type:** {LABELS[kind]}", f"**Reported in:** {', '.join(t.id for t in tickets)}"
             + (f" ({len(customers)} customer{'s' if len(customers) > 1 else ''})" if customers else ""), "", "## Problem", "", problem.strip(), "", "## What should be true", "", wanted.strip(), "",
             "## Evidence", "", *(dict.fromkeys(proof) or ["- Not proven by the data. It rests on what customers said."]), *([f"- Docs: {', '.join(docs)}"] if docs else [])]
    return {"passed": True, "problems": [], "issue": "\n".join(lines)}
