# Connect Zendesk

Tested against a stand-in on one computer, built from Zendesk's API reference on 22 December 2026. **Not yet tested against a real Zendesk account.**

The tool reads open tickets and, if you turn it on, saves internal notes. It cannot reply to a customer.

## What you need

- A folder with a working `triage.yaml` for your spec, docs, accounts and logs. See [Using it without the plugin](advanced.md).
- A Zendesk admin.

Zendesk is ending API tokens. Accounts made on or after 28 July 2026 cannot use them, so this uses an OAuth client.

## Steps

1. In Zendesk's Admin Center, open **Apps and integrations > APIs > OAuth clients** and add a client. Choose the **confidential** kind. The tool acts as the user linked to the client, so pick one who can only see the tickets it needs.
2. Link each Zendesk organization to your account list. Its `external_id` must be the same as your `account_id`. If you have no organizations, set `account_from: requester` and use the external ID of each user.
3. In `triage.yaml`, replace the `tickets` part:

```yaml
tickets:
  source: zendesk
  account_from: organization
  query: status<solved
  limit: 100
```

4. In your own terminal, set the sign-in. The secret is typed out of sight and is not saved. Do not paste it into a chat or a file.

```bash
export ZENDESK_SUBDOMAIN=acme ZENDESK_CLIENT_ID=your_client_id
```

```bash
read -rs ZENDESK_CLIENT_SECRET && export ZENDESK_CLIENT_SECRET
```

5. In the same terminal, check it:

```bash
.venv/bin/python -m triage check --data /path/to/your/folder
```

Internal notes stay off, and the tool asks Zendesk for read access only, until you set `TRIAGE_ALLOW_NOTES=1`.

## Good to know

- **The account never comes from a ticket field.** A customer could type another customer's account ID there and see their data.
- Only messages written by customers are read. Internal notes and agents' answers are left out.
- If the ticket changes while a note is being saved, the note is refused and nothing is written.
- Your Zendesk triggers may react to an update, even an internal note. Check them before you turn notes on.
- New tickets can take a few minutes to appear in the list, because it uses Zendesk's search. Asking for a ticket by its number works at once.

Sources: [security and sign-in](https://developer.zendesk.com/api-reference/introduction/security-and-auth/), [changelog](https://developer.zendesk.com/api-reference/changelog/changelog/), [tokens](https://developer.zendesk.com/api-reference/ticketing/oauth/grant_type_tokens/), [ticket comments](https://developer.zendesk.com/api-reference/ticketing/tickets/ticket_comments/), [safe updates](https://developer.zendesk.com/documentation/ticketing/managing-tickets/creating-and-updating-tickets/), [search export](https://developer.zendesk.com/api-reference/ticketing/ticket-management/search/).
