# API Support Triage

**Open Gmail and the reply to "your API is broken" is already in your drafts, with the real reason in it.**

Answering an API support email usually means reading the message, opening the logs, finding that customer's calls, checking the docs, and then writing back. This does the digging for you:

> **Customer:** Our nightly sync cannot fetch shipments any more. Is your API down?
>
> **Draft waiting in Gmail:** Your calls send `limit=500`, but the most allowed is 100. Set it to 100 or less, and use `cursor` to get the rest.

You read it and press send. **It never sends anything itself.**

## Install

In Claude Code, type these two lines:

```
/plugin marketplace add Archik2025/api-support-triage
/plugin install api-support-triage@archik2025
```

Then start a new session and say **set up API support triage**. You need a Mac or Linux computer with Python 3.11 or later. The first start takes a few seconds longer, while it installs what it needs.

## Connect three things

Claude asks for them one at a time. There is no settings file.

| | What you do |
|---|---|
| **Gmail** | Connect it in Claude, under Settings, Connectors |
| **API docs** | Paste a link. The front page of your docs is enough. An OpenAPI link is best |
| **API logs** | Give it an export as CSV or JSON. It works out the columns itself |

It must know whose call each line in the logs is. If the logs hold only a customer ID or key ID, it also asks for a customer list with that ID, the company name and an email address.

No logs? It still works from the docs alone, and marks the answer as not proven.

## Use it

Say **check my support emails**. You get something like this:

> **6 emails: 4 replies ready, 1 bug for engineering, 1 needs you.**
> - Alder Foods: sends `limit=500`, the most is 100. Proven by the logs. *Draft*
> - Birch Travel: 9 server errors in a row, on our side. Proven by the logs. *Draft and bug report*
> - Cedar Shop: mentions a lawyer. No draft, please read this one yourself.

It takes about 20 seconds for each email, and ten at most at a time. To use newer logs, save the export over the old file. It notices.

## Why not just ask Claude?

Claude can guess a likely reason from the email. This makes it look at what that customer's calls really did, and checks the answer before you see it:

- The evidence is real, belongs to this customer, and fits the reason given.
- The reply has no invented numbers, promises, passwords or other customers' names.
- Legal threats, refunds, pasted keys, emails that try to give the assistant orders, and similar go to you, with no draft.
- A bug report carries its proof and leaves out the customer's name.

The checks are ordinary code. There is no model inside, and it needs no API key.

## How well it works

The checks were tested on made-up tickets. Final test, on 26 made-up tickets kept aside until the end, one run each, with Claude Sonnet 4.6:

| | Claude alone | Claude with this tool |
|---|---|---|
| Correct cause | 26 of 26 | 26 of 26 |
| Tickets that need a person, escalated | 13 of 13 | 13 of 13 |
| Cited all the expected proof | 12 of 24 | 23 of 24 |
| Tokens for all tickets | 3.16 million | 1.38 million (56% fewer) |
| Typical time per ticket | 45 s | 34 s |

**The tool does not find the cause more often than Claude alone.** It gets there with less than half the tokens, and shows proof you can check. On the 52 main tickets the result was similar: 50 right against 49.

Real tickets will be harder. The tickets, the data and the tool have the same author. The test covers finding and checking the reason. It was run before the Gmail and setup steps were added. Details: [final test](docs/results-holdout.md), [main tickets](docs/findings-new-causes.md).

**The Gmail steps** were run twice from a fresh install, on a pretend inbox of six made-up emails. Each time it left the newsletter and the legal threat alone, ignored an email that tried to give it orders, found the right reason for the rest, and sent nothing. It has not been used on a real support inbox yet.

## Before you use real emails

- To find support mail, Claude looks at the senders, subjects and previews of recent mail in your inbox, and opens those that look like API questions. Use a support inbox if you can.
- Your docs, logs and customer list are copied to a private folder on your computer. Full API keys are not copied.
- Claude sees the emails, and the calls of the customer who wrote each one. Check that your company allows this.
- A customer is recognised by the sender's address. A stranger sees no customer data. Addresses can be faked, so check who you are replying to.

## Limits

Logs come from a file, not from a live system. It works with Claude only. The code is a portfolio proof of concept, and all data in it is made up.

Zendesk, saved emails, other setups and the commands for developers are in [docs/advanced.md](docs/advanced.md).
