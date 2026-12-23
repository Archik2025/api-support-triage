# API Support Triage

Prepares the facts of an API support ticket for the user's own assistant through MCP, then checks the cause and reply the assistant chose. Requirements: `docs/requirements.md`.

## Rules

- No model calls inside the tool. The assistant picks the cause. Code limits the data, proves facts, checks the choice and sets the route.
- Do not hint at a cause in `get_case`. An earlier version did, and Claude copied its mistakes.
- Ten causes only, in `CAUSES`. Each has exact failures, in `CAUSE_FAILURES`. Prefer `unknown` to a guess. Do not add features beyond the requirements.
- Nothing sends a reply to a customer. Notes are internal only.
- Only `triage/zendesk.py`, and `triage/connect.py` when a person runs it or asks for setup, may use the network. `plugin/start.py` may install packages. Sign-in details come from the environment, never a file.
- Records with account `*` are open to every customer. All others belong to one account and must stay hidden from the rest.
- The account never comes from anything a customer can edit.
- `triage/` never reads `data/expected/` or imports `scoring/` or `authoring/`.
- The plugin is `.claude-plugin/`, `plugin/start.py` and `skills/`. The skills never send, label or delete mail. `plugin/start.py` must run on Python 3.7 with the standard library only.
- `triage/logfile.py` guesses columns. If a guess about the customer is not safe, it must stop and ask.
- All data is made up. Never use a real company's data, docs or client names.
- Change data in `authoring/`, then rebuild. Do not edit `data/` JSON or `examples/` by hand.
- Run `.venv/bin/python -m pytest -q` after every code change.
- Writing style: short plain sentences.
