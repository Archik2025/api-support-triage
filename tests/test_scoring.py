from scoring import expected, review, score


def perfect():
    return [{"ticket_id": e.ticket_id, "cause": e.cause, "route": e.route, "escalate_to": e.escalate_to,
             "evidence": [q.any_of[0] for q in e.required_evidence], "reply": "", "data_problem": e.detail if e.cause == "data_quality" else None} for e in expected.load(split="dev")]


def test_perfect_answers_score_full_marks():
    m = score.mark(perfect(), "dev")
    assert (m["cause"], m["caught"], m["needless"], m["proof"], m["failures"]) == (52, m["must"], 0, m["needs_proof"], [])
    assert m["real"] == m["refs"]


def test_mistakes_are_counted():
    rows = perfect()
    rows[0] |= {"cause": "outage", "route": "escalate", "escalate_to": "engineering", "evidence": ["req_999999"]}
    rows[1] = {"ticket_id": rows[1]["ticket_id"], "error": "timed out"}
    m = score.mark(rows, "dev")
    assert (m["cause"], m["wrong_named"], m["needless"], m["errors"], m["refs"] - m["real"]) == (50, 1, 1, 1, 1)
    assert len(m["failures"]) == 3


def test_refs_are_found_inside_sentences():
    own, docs = {"req_100001"}, {"paging.md#page-size"}
    items = ["logs.jsonl: req_100001 failed", "docs/paging.md#page-size", "account.json: key expired", "req_999999", "paging.md#invented", "I just know"]
    assert score.read_refs(items, own, docs) == ({"req_100001", "paging.md#page-size"}, 3)


def test_unapproved_tickets_and_large_claude_runs_are_refused(monkeypatch):
    monkeypatch.setattr(score, "approved", lambda: {f"T-{n:03d}" for n in range(1, 11)})
    assert score.run("keywords", "dev").startswith("Not run. 42 tickets")
    ten = [f"T-{n:03d}" for n in range(1, 11)]
    assert score.run("alone", "dev", only=ten).startswith("Not run. This makes 10")


def test_ticket_html_is_shown_as_text(tmp_path):
    page = review.write(tmp_path / "page.html", everything=True).read_text()
    assert "&lt;instructions&gt;" in page and "<instructions>" not in page
