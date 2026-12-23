# Authentication

Every request needs an API key.

## Sending your key

Send the key in the `X-Api-Key` header. Keys in the URL are ignored. A request with no key returns 401 with the code `missing_key`.

## Key format

Live keys start with `lf_live_`, followed by a part that identifies your account and a secret part. If the secret part is wrong, the request returns 401 with the code `invalid_key`.

## Key expiry

Keys expire 365 days after they are created. From then on, every request with that key returns 401 with the code `expired_key`. Account admins get an email 14 days before a key expires.

## Replacing a key

An account admin can create a new key in the console under Settings, then API keys. Update your application with the new key, then revoke the old one. An expired key cannot be renewed.

## If a key is exposed

Revoke the key in the console straight away and create a new one. Never send a full key in email or a support ticket.
