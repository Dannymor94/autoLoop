# AL-504A — Gateway v0.3.0 controlled multi-project pilot

## Scope
Three synthetic streams autoLoop, demo-A, demo-B, two ACK-only commands each, fixed epoch al504-smoke-1, all in smoke/al-504-queue/queue.json. No real project tasks, URLs, credentials or arbitrary prompts are stored there. The AL-503 and AL-508 completed ledgers are immutable evidence. This ledger is not canonical task state.

One read per polling cycle retrieves all streams. Each project has independent predecessor chain and at most one ready/claimed/unknown command. Command IDs and claim/ACK evidence globally unique within epoch; exact project and generation validated. Central writer uses old blob SHA CAS and reread, not blind retry. ACK only releases successor within same stream. A conflict with another project's write requires reconciliation before proceeding. No background execution or auto-submit.

## Route persistence
gatewayRegistryV030 in chrome.storage.local has schema version, random installation marker, selected project and separate routes. First use migrates only allowlisted legacy routes. Existing registry is validated, never silently overwritten; writes under local Web Lock and verified by readback. The marker and Chrome extension ID are shown in local diagnostics, never transmitted. New unpacked directory/profile, uninstall or clearing browser data can still remove storage; no claim that persistence survives these. Root cause of v0.2.1 unbound screenshot is not proven. Duplicate URL bindings rejected, no route changes or generation rotation yet. Selected project can change, but copy requires exact route, project, generation, fresh snapshot and same revision; one global revision may conservatively require refresh when another stream advances.

## Controlled live validation
Update the SAME unpacked directory, reload, preserve extension identity. First open this chat and select autoLoop. If legacy route absent, explicitly bind. Reopen popup and verify marker/ID and selected project. Bind demo-A and demo-B only to separate disposable ChatGPT chats (not other real project chats). Test wrong route with fresh command: copy unavailable. Switch selected project and confirm its own queue. Send one command from each stream, verify independent advancement; then second per stream. Confirm completed queue, no duplicate execution, same registry after Chrome restart. Do not copy test commands into real production chats. Background alarm and live persistence not assumed until evidence.

## Actions handoff (not activated)
scripts/multi_queue.py reconcile scans at most 10 pages of comments for Issue #15, requires unique exact owner ACK per claimed/unknown command, then uses CAS + reread; never creates a claim or ACK. An Actions runner may only reconcile already-authored evidence. Proposed workflow_dispatch and trusted issue_comment event on default branch, filter owner and issue, no checkout of PR head, contents:write/issues:read, concurrency load shedding not a queue. Protected workflow file changes require explicit owner approval; no workflow modification or merge here. Private authenticated control plane, actual CAS contention, durable dispatcher integration, and session generation rotation remain production gates.

## Tests
Existing AL-508 tests retained; additional tests cover independent streams, cross-project rejection, duplicate ACK IDs, CAS and post-write reread, unique ACK reconciliation, shared poller, registry migration, duplicate routes, popup reopen and selection persistence with mocked Chrome. No claim of live Chrome or CI until observed.
