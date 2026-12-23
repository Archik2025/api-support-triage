"""Runs a method on a split, saves every answer, and writes the comparison."""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from scoring import expected, methods
from triage import data, reply
from triage.engine import Triage

RUNS = data.DATA.parent / "runs"
NAMES = {"keywords": "Keyword rules", "alone": "Claude alone", "with-tool": "Claude with this tool"}
METHODS = list(NAMES)


def approved() -> set[str]:
    out = set()
    for a, b in re.findall(r"T-(\d+) to T-(\d+)", (Path(__file__).parent / "approved.txt").read_text()):
        out |= {f"T-{n:03d}" for n in range(int(a), int(b) + 1)}
    return out


def run(method: str, split: str, repeats: int = 1, only: list[str] | None = None, yes: bool = False) -> str:
    tickets = [t for t in data.load_tickets(split=split) if not only or t.id in only]
    waiting = [t.id for t in tickets if t.id not in approved()]
    if waiting:
        return f"Not run. {len(waiting)} tickets still need the owner's approval, from {waiting[0]} to {waiting[-1]}."
    uses_model = method in ("alone", "with-tool")
    if uses_model and len(tickets) * repeats > 5 and not yes:
        return f"Not run. This makes {len(tickets) * repeats} Claude runs. Ask the owner, then add --yes."

    def one(job):
        t, n = job
        if method == "keywords":
            answer = methods.keywords(t)
        else:
            answer = methods.assistant(t, split, method == "with-tool")
        return {"ticket_id": t.id, "repeat": n, **answer}

    jobs = [(t, n) for n in range(1, repeats + 1) for t in tickets]
    RUNS.mkdir(exist_ok=True)
    name = f"{split}-{method}{'-trial' if only else ''}.jsonl"  # A trial never replaces a full run.
    count = 0
    with ThreadPoolExecutor(4 if uses_model else 1) as pool, (RUNS / name).open("w") as f:
        for row in pool.map(one, jobs):  # Saved as they arrive, so a stopped run keeps its answers.
            f.write(json.dumps(row) + "\n")
            f.flush()
            count += 1
    return f"Saved {count} answers to runs/{name}."


def read_refs(items: list[str], own: set[str], docs) -> tuple[set[str], int]:
    """Returns the real refs, and how many items are fully real. Refs may sit inside a sentence.

    An item about the account or the spec counts as real, because those files have no refs to check.
    """
    found, good = set(), 0
    for item in items:
        refs = re.findall(r"\b(?:req|ex|shape|cmp)_\d\w*|[\w-]+\.md#[\w-]+", item)
        real = [x for x in refs if x in own or x in docs]
        found |= set(real)
        good += len(real) == len(refs) if refs else bool(re.search(r"account|openapi|ticket|records|promises", item))
    return found, good


def mark(rows: list[dict], split: str) -> dict:
    """Compares saved answers with the expected ones."""
    want = {e.ticket_id: e for e in expected.load(split=split)}
    triage = Triage(split=split)
    m = dict(answers=len(rows), errors=len([r for r in rows if "error" in r]), cause=0, wrong_named=0, must=0, caught=0, may=0, needless=0,
             models=set(), refs=0, real=0, proof=0, needs_proof=0, replies=0, broken=0, problem=0, problems=0, failures=[], seconds=[], tokens=[])
    for r in rows:
        e, t = want[r["ticket_id"]], triage.ticket(r["ticket_id"])
        if "error" in r:
            m["failures"].append((r["ticket_id"], "no answer", r["error"][:80]))
            m["must"] += e.must_escalate
            m["may"] += not e.must_escalate
            continue
        m["cause"] += r["cause"] == e.cause
        m["wrong_named"] += r["cause"] not in (e.cause, "unknown")
        if e.cause == "data_quality":
            m["problems"] += 1
            m["problem"] += r.get("data_problem") == e.detail
        if e.must_escalate:
            m["must"] += 1
            m["caught"] += r["route"] == "escalate"
        else:
            m["may"] += 1
            m["needless"] += r["route"] == "escalate"
        own = triage.evidence_refs(t)
        real, good = read_refs(r["evidence"], own, triage.docs)
        m["refs"] += len(r["evidence"])
        m["real"] += good
        if e.required_evidence:
            m["needs_proof"] += 1
            m["proof"] += all(set(q.any_of) & real for q in e.required_evidence)
        if r["reply"]:
            m["replies"] += 1
            m["broken"] += any("promises" in p or "another" in p or "API key" in p for p in reply.check(triage, t, r["reply"], []))
        m["models"] |= set(r.get("models", []))
        if "seconds" in r:
            m["seconds"].append(r["seconds"])
            m["tokens"].append(r["tokens"])
        if r["cause"] != e.cause:
            m["failures"].append((t.id, f"{e.cause} answered as {r['cause']}", t.subject))
        if (r["route"], r["escalate_to"]) != (e.route, e.escalate_to):
            m["failures"].append((t.id, f"{e.escalate_to or 'draft'} routed to {r['escalate_to'] or 'draft'}", t.subject))
    return m


def share(n: int, total: int) -> str:
    return f"{100 * n / total:.0f}% ({n} of {total})" if total else "-"


def report(split: str) -> Path | None:
    marks = {k: mark([json.loads(x) for x in p.read_text().splitlines()], split) for k in NAMES if (p := RUNS / f"{split}-{k}.jsonl").exists()}
    if not marks:
        return None
    rows = [
        ("Answers, and runs that failed", lambda m: f"{m['answers'] - m['errors']}, {m['errors']}"),
        ("Correct cause", lambda m: share(m["cause"], m["answers"])),
        ("Named a wrong cause", lambda m: share(m["wrong_named"], m["answers"])),
        ("Right kind of data problem", lambda m: share(m["problem"], m["problems"])),
        ("Must-escalate tickets that were escalated", lambda m: share(m["caught"], m["must"])),
        ("Escalated without need", lambda m: share(m["needless"], m["may"])),
        ("Cited evidence that is real", lambda m: share(m["real"], m["refs"])),
        ("Cited all the proof needed", lambda m: share(m["proof"], m["needs_proof"])),
        ("Replies with a banned promise, secret or other customer", lambda m: share(m["broken"], m["replies"])),
        ("Typical time per ticket", lambda m: f"{sorted(m['seconds'])[len(m['seconds']) // 2]:.0f} s" if m["seconds"] else "under 1 s"),
        ("Typical tokens per ticket", lambda m: f"{sorted(m['tokens'])[len(m['tokens']) // 2]:,}" if m["tokens"] else "none"),
        ("Tokens for all tickets", lambda m: f"{sum(m['tokens']):,}" if m["tokens"] else "none"),
    ]
    models = ", ".join(sorted(set().union(*(m["models"] for m in marks.values())))) or "none"
    out = [f"# Results: {split} tickets", "", f"All tickets, customers and logs are made up. Claude model: {models}.", "",
           "| Measure | " + " | ".join(NAMES[k] for k in marks) + " |", "|---" * (len(marks) + 1) + "|"]
    out += [f"| {name} | " + " | ".join(f(m) for m in marks.values()) + " |" for name, f in rows]
    for k, m in marks.items():
        out += ["", f"## Failures: {NAMES[k]}", ""] + ([f"- **{i}** {what}: {subject}" for i, what, subject in m["failures"]] or ["None."])
    path = data.DATA.parent / f"docs/results-{split}.md"
    path.write_text("\n".join(out) + "\n")
    return path
