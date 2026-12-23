# API Support Triage

A customer writes "your API is broken". This tool gives your own assistant (Claude today) what it needs to answer: your API docs and, if you have them, that customer's account and logs. The assistant finds the cause and writes the answer. The tool checks it.

```
 customer message                 API Support Triage              what you get
 Gmail, Zendesk, chat,    --->    + your API docs         --->    a reply, drafted
 a file, or pasted text           + accounts and logs             a bug for the product team
                                    (optional)                    a long-term request
```

**Nothing is sent or filed for you.** You get drafts. There is no model inside the tool and it needs no API key.

**All data here is made up**, including the Larkfield Data API, its customers and its logs. This is a portfolio proof of concept.

## Try it in two minutes

You need Python 3.11 or later and Claude Code. Run these in this folder:

```bash
python3 -m venv .venv
.venv/bin/pip install pydantic PyYAML mcp certifi pytest
.venv/bin/python -m authoring.build_data
claude mcp add api-support-triage -- .venv/bin/python -m triage serve
```

The third command writes the 78 sample tickets and their expected answers. The fourth connects Claude Code. Then open Claude Code in this folder and type: *Triage ticket T-061, write a reply and draft the bug.*

## Connect your API docs

Use a link or a file. An OpenAPI spec, docs pages, or both:

```bash
.venv/bin/python -m triage connect ~/my-api --spec https://example.com/openapi.json --docs https://example.com/docs/errors
```

`--docs` also takes a folder of Markdown files. It reads only the pages you name, and does not follow links. If a site builds its pages in the browser, use its Markdown or `llms-full.txt` link.

Then connect Claude. Replace the paths first:

```bash
claude mcp add api-support-triage -e PYTHONPATH=/path/to/api-support-triage -- /path/to/api-support-triage/.venv/bin/python -m triage serve --data ~/my-api
```

## Connect your customer messages

| Where they are | What to do | Tested |
|---|---|---|
| Anywhere | Paste the message and say *triage this* | Yes, with Claude |
| Gmail, Zendesk, Intercom, Slack and others | Connect that app to your assistant, then say *triage the latest email from...* The assistant passes the message on | The hand-over is tested. The apps' own connectors are not |
| Saved emails | Put `.eml` or `.txt` files in a folder, and set `tickets: {folder: inbox}` | Yes |
| An export from any helpdesk | A CSV or JSON file | Yes |
| Zendesk, directly | [docs/zendesk.md](docs/zendesk.md) | Only against a local stand-in |

ChatGPT needs the tool to run at a web address. That is not built yet.

## Add accounts and logs, so it can prove the cause

With docs only, answers rest on the customer's words and are marked **not proven**. With accounts and request logs, the tool checks what really happened. `.venv/bin/python -m triage init ~/some-folder` writes a settings file that explains every option, and `triage check --data ~/some-folder` names anything to fix. A finished example is in `examples/parcel-api`.

A message is linked to an account by the sender's address. An unknown sender sees no customer data. Sender addresses can be faked, so check who you are replying to.

## What it checks

- The evidence is real, belongs to this customer, and fits the cause.
- The reply has no invented numbers, promises, secrets or other customers' names.
- Legal threats, refunds, pasted keys and similar go to a person.
- A bug or request for the product team carries its proof and leaves out the customer's name.

It sorts tickets into ten causes: access, limits, request, outage, delivery, contract mismatch, API behind platform, data quality, how-to and unknown. [The requirements](docs/requirements.md) explain each one.

## How well it works

Final test, on 26 made-up tickets kept aside until the end, one run each, with Claude Sonnet 4.6:

| | Claude alone | Claude with this tool |
|---|---|---|
| Correct cause | 26 of 26 | 26 of 26 |
| Tickets that need a person, escalated | 13 of 13 | 13 of 13 |
| Cited all the expected proof | 12 of 24 | 23 of 24 |
| Tokens for all tickets | 3.16 million | 1.38 million (56% fewer) |
| Typical time per ticket | 45 s | 34 s |

**The tool does not find the cause more often than Claude alone.** It gets there with less than half the tokens, and shows proof you can check. On the 52 main tickets the result was similar: 50 right against 49.

Real tickets will be harder. The tickets, the data and the tool have the same author. The test was run just before `connect`, `add_ticket` and `draft_issue` were added; those have been tried with Claude on two messages. Details: [final test](docs/results-holdout.md), [main tickets](docs/findings-new-causes.md).

## Before you use real messages

Your assistant sees the message, and one customer's account and calls. The tool removes keys, emails and phone numbers that match known patterns, but not names. When the assistant passes on a message itself, it has already seen all of it. Check that your company allows this.

## Commands and folders

| Command, after `.venv/bin/python -m` | What it does |
|---|---|
| `triage connect`, `init`, `check`, `serve` | Connect docs, write settings, check data, start the connection |
| `triage run --ticket T-005` | Shows the facts for a sample ticket. No assistant needed |
| `scoring run`, `scoring report` | Runs and scores the comparison. Uses your Claude plan |
| `authoring.build_data` | Rebuilds the made-up data |
| `pytest` | Runs the tests |

`triage/` is the tool. `data/` is the made-up API, `examples/` a second one, `scoring/` the expected answers, `authoring/` the scripts that write the data, `docs/` the requirements and findings.
