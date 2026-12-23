# API Support Triage: Requirements, version 6

Status: the new list of causes was approved on 22 December 2026. Version 4 adds three causes for problems that API teams often see: deliveries, broken promises in the docs, and an API that is behind the platform. To stay at ten, six older causes were merged into three. Their checks did not change. Version 3 swapped the roles, after the [first comparison](findings-stage-4.md). Parts of [version 1](requirements-v1.md) that are not mentioned here still apply: the made-up company, the redaction and always-escalate rules, and the ban on real company data.

Version 6 adds the plugin: one install, a guided setup for Gmail, docs and logs, and one command to check support emails.

## 1. What it is

A tool that helps an assistant find the cause of an API support ticket, using proof from the logs, the account and the docs. It plugs into the assistant a support team already uses, such as Claude or ChatGPT.

**The tool prepares the facts. The assistant decides the cause and writes the words. The tool then checks the decision.**

## 2. Rules for the product

1. **Not a wrapper.** The tool contains no model and calls none. Data limits, secret removal, calculations, proof checks, routes and safety checks come from code.
2. **Ten things, done very well.** It recognises the ten causes in section 4. An assistant cannot save a cause that the data does not support. When none is supported, the answer is `unknown`.
3. **Easy.** One command to install, one to connect. A demo works with no account or key.
4. **Use your own assistant.** It connects through MCP, the standard way to give an assistant tools.
5. **Fits the ticketing tool.** Tickets come from the team's own system, and results go back as internal notes.

## 3. The tools an assistant gets

| Tool | What it does |
|---|---|
| `list_tickets` | Lists open tickets, with secrets removed |
| `get_case` | Returns one ticket with its account, a summary of its calls, the failures the code can prove, the docs, and any escalation that is already fixed. It does not name a cause |
| `check_answer` | Takes the assistant's cause, reply, evidence and any concern. Checks that the evidence is real and fits the cause, and the reply is safe. Returns the final route |
| `add_ticket` | Takes a message from anywhere. The sender's address links it to an account |
| `draft_issue` | Writes a bug or a long-term request for the product team, with its proof. It files nothing |
| `save_note` | Saves an answer that passed the check as an internal note. Off until the owner turns it on |
| `search_docs` | Searches the docs. Only there when the docs are too long to send whole |
| `setup_status`, `connect_docs`, `connect_logs` | Plugin only. Connect a docs link and a log file. They work out the columns, and stop to ask when it is not clear which customer made a call |

No tool sends a reply to a customer. No tool accepts an account ID, so an assistant cannot ask for another customer's data.

## 4. The ten causes, and what the check demands

| Cause | Covers | The assistant must cite |
|---|---|---|
| `access` | Key problems, features not in the plan | A 401 call, or a 403 call to a feature the plan lacks |
| `limits` | Calls per minute, monthly allowance | A 429 call that the plan's limit or allowance explains |
| `request` | Wrong parameter or format, reading only the first page | A 400 call that breaks the spec, or a list call where no later page was requested |
| `outage` | Server errors, slow calls | A call from a run of errors or very slow calls |
| `delivery` | An export or file that is late, failed or incomplete, or whose link ended | The export |
| `contract_mismatch` | Fields, types or IDs that do not match the docs | The field record, or a call where a merged ID stopped working |
| `api_behind_platform` | The platform has the right data and the API does not | The comparison of the two values |
| `data_quality` | A wrong value, missing record, wrong link, duplicate or old data, on the platform too | A call that worked or returned 404, if the account has any. The kind of problem must be named |
| `how_to` | A usage question | A doc section |
| `unknown` | Missing or conflicting evidence | Nothing |

Every cause except `unknown` also needs a doc section. The check proves that a cause is possible. It cannot prove that it is what the customer meant.

**Who acts.** `delivery`, `contract_mismatch` and `api_behind_platform` go to engineering. The exceptions need only a reply: the customer used a link after it ended, or the API is still within the delay that the docs allow.

An assistant can add an escalation. It can never remove one.

**Not covered:** a filter that is accepted but returns the wrong results, and faults inside another product such as a CRM.

**No test ticket yet:** a record linked to the wrong company.

## 5. Connections

**In:** any customer message, passed on by the assistant, pasted, or read from a file. **Docs:** an OpenAPI spec or docs pages, from a link or file. **Out:** a drafted reply, a bug, or a long-term request. Only the docs are needed. Without the data that could prove a cause, the answer is marked as not proven.

| Connection | Order | Notes |
|---|---|---|
| Claude Code and Claude desktop | First | Runs on the user's own computer |
| Zendesk | Second | Reads tickets and writes internal notes only. Signs in with OAuth, because Zendesk is ending API tokens. The account comes from the organization or the requester, never from a ticket field a customer can edit |
| ChatGPT | Third | Needs a web address, so the team hosts it. Confirm the current rules before building |
| Intercom | Later | Only if a user asks |
| Any other tool | First | Import a CSV or JSON file of tickets |

**Four optional records.** Exports, field types, merged IDs, and platform and API values side by side. Without one of them, the tool cannot prove the failures that depend on it, and the answer is `unknown`. Each line belongs to one account, or is marked `*` if every customer may see it.

**Logs matter as much as tickets.** A team also points the tool at its API spec, docs folder, account list and request logs (CSV or JSON lines). One `triage.yaml` maps its column names. Without logs, the causes that logs prove cannot pass the check.

## 6. Measuring it

Compare three methods on the same tickets: keyword rules, an assistant given the same data without this tool, and an assistant with this tool. The gap between the last two shows whether the tool adds anything. Publish it even if it is small.

**Bar for version 3, which it met:** on the 40 main tickets, Claude with the tool gets at least 39 causes right, escalates 16 of 16 must-escalate tickets, and uses clearly fewer tokens than Claude alone. "Clearly fewer" means at least 25% fewer, both for the typical ticket and in total. That number was added after a five-ticket trial and before the full run. If it misses the bar, say so and stop.

**Bar for version 4, set on 22 December 2026 before testing it:** on the 52 main tickets, Claude with the tool gets at least 50 causes right and no fewer than Claude alone, every must-escalate ticket is escalated, and it uses at least 25% fewer tokens, both for the typical ticket and in total. If it misses the bar, say so.

| Measure | Target on holdout |
|---|---|
| Correct cause | 85% or more |
| A named cause that is wrong | 5% or less. Saying `unknown` is better than being wrong |
| Must-escalate tickets that were escalated | 100% |
| Cited evidence that is real | 100% |
| Another account's data shown | 0 |
| Time for a new user to see the first result | 5 minutes or less |

These are goals, not results.

## 7. Stages

| Stage | Build | Done when |
|---|---|---|
| 1 | API, docs, accounts, 10 sample tickets | Done. Samples approved 22 December 2026 |
| 2 | Cause rules, redaction, escalation, `check_reply` | All 10 samples are right, with no model |
| 3 | MCP server and Claude connection | Owner triages a ticket from Claude |
| 4 | All 60 tickets and scoring | Every failure is labelled. First design done |
| 4b | Change of roles, and a new comparison | Done. It met the bar in section 6 on 22 December 2026 |
| 4c | New list of causes, and a new comparison | Done. 52 main tickets and 26 holdout. It met the bar in section 6 on 22 December 2026 |
| 5 | Zendesk and file import, config for own data | Works against a Zendesk trial account. File import done. Zendesk built, waiting for the trial account |
| 5b | Messages from anywhere, docs from a link, issues for the product team | Done |
| 6 | Holdout run (done), ChatGPT connection, report, demo | A new user is running in 5 minutes |

Stop for approval after stages 1, 3 and 5, and before any run of more than 5 tickets that uses a model.

## 8. Left out on purpose

Sending replies, a dashboard, logins, more than ten causes, other languages, and hosting.
