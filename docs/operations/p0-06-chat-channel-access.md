# P0-06 — existing chat channel access acceptance (2026-12-12)

Read-only Radist channel metadata check: Actions run 48948192380, success.
- 81082 MAX Avenue Fiziki: good, one integration.
- 87228 MAX Rassylki: not good, one integration; inspect exact status in RadistWeb.
- 76759 TG Avenue: good, one integration.

All three connections are visible to the configured Radist key. This does not certify the amoCRM integration identity or permission to read existing chat history.

## Access blocker
The collector previously received HTTP 400 / Channel must be linked to your client from GET /api/v4/contacts/chats. According to the official contacts API documentation the caller must be an administrator and the integration UUID must be authorized for the existing channel. A new empty channel does not restore access to existing conversations. Do not disconnect, replace, re-register or delete working channels or modify message routing.

## Operator steps
1. Inspect the existing integrations in RadistWeb; diagnose channel 87228 and use the existing connection's reauthorization procedure only if needed.
2. In amoCRM account avenue1 identify the exact integration UUID corresponding to the existing collector token. Do not publish or transmit the token or channel secret.
3. Ask amoCRM support and, where required, Radist support whether the existing channels can authorize read access for this collector integration, without changing their current routing or ownership. If unsupported, document the provider limitation and use existing Radist history and proven cross-source identifiers instead. Do not claim full amoCRM coverage on that basis.
4. After the current Collect terminates, test GET /api/v4/contacts/chats for a known contact with an existing chat from each target channel, using only existing authorized credentials. A successful empty response alone is not proof of coverage. Verify talks, chat IDs and historical pagination separately. Resume missing records using checkpoints; preserve A2 and exclude tasks.

Sources:
- https://www.amocrm.ru/developers/content/crm_platform/contacts-api
- https://www.amocrm.ru/developers/content/chats/chat-start
- https://www.amocrm.ru/developers/content/chats/chat-api-reference
- https://docs.radist.online/ru/api/v2/podklyucheniya/

Status: BLOCKED on provider-side authorization; no channel configuration or production data modified.

## Reconnection verification — 2026-12-12 07:53 UTC
Operator reconnected MAX Rassylki. Actions run 48949325840 SUCCESS: 76759, 81082 and 87228 all report good status, each with one integration. Radist channel health 3/3 PASS. The separate amoCRM collector authorization gate remains unverified. No channel settings were changed by the audit.
