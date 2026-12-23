# Using it without the plugin

For other mail and ticket tools, for data the guided setup does not read, and for work on the code. Most people only need the [README](../README.md).

All commands run in the project folder and need Python 3.11 or later:

```bash
python3 -m venv .venv
.venv/bin/pip install pydantic PyYAML mcp certifi pytest
```

## Try the made-up tickets

```bash
.venv/bin/python -m authoring.build_data
claude mcp add api-support-triage -- .venv/bin/python -m triage serve
```

The first command writes the 78 sample tickets and their expected answers. The second connects Claude Code. Then open Claude Code in this folder and type: *Triage ticket T-061, write a reply and draft the bug.*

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
| Zendesk, directly | [docs/zendesk.md](zendesk.md) | Only against a local stand-in |

ChatGPT needs the tool to run at a web address. That is not built yet.

## Accounts and logs

With docs only, answers rest on the customer's words and are marked **not proven**. With accounts and request logs, the tool checks what really happened. `.venv/bin/python -m triage init ~/some-folder` writes a settings file that explains every option, and `triage check --data ~/some-folder` names anything to fix. A finished example is in `examples/parcel-api`.

A message is linked to an account by the sender's address. An unknown sender sees no customer data. Sender addresses can be faked, so check who you are replying to.

## Commands and folders

| Command, after `.venv/bin/python -m` | What it does |
|---|---|
| `triage connect`, `init`, `check`, `serve` | Connect docs, write settings, check data, start the connection |
| `triage run --ticket T-005` | Shows the facts for a sample ticket. No assistant needed |
| `scoring run`, `scoring report` | Runs and scores the comparison. Uses your Claude plan |
| `authoring.build_data` | Rebuilds the made-up data |
| `pytest` | Runs the tests |

`triage/` is the tool. `data/` is the made-up API, `examples/` a second one, `scoring/` the expected answers, `authoring/` the scripts that write the data, `docs/` the requirements and findings.
