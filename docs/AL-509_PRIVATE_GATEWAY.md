# v0.4 AL-509 / AL-511 — private gateway pilot

This branch is stacked on draft PR #2 (canonical SQLite/WAL dispatcher), not the separate browser smoke stack. No merges or production changes. The owner authorized workflow edits only for development/testing. This code is opt-in and not activated in the existing CLI serve command.

## One authoritative database
Reuse Task, Attempt, Lease, Outbox, CommandReceipt, RunnerSession and write_tx. Explicit worker_id browser-gateway only; the ordinary RunnerWorker and generic acknowledge_delivery reject these commands. Owner API lists metadata without instructions. Reserve once in BEGIN IMMEDIATE after exact project, attempt, fence, request ID, payload/instructions hashes, current task/lease, and pending stop checks. Only then return one payload for manual copy/send. A lost response leaves durable GATEWAY_RESERVED, requires explicit reconciliation and cannot be reserved again. ACK is owner attestation of delivery, requires same identity/fence and reservation, sets transport receipt and outbox DELIVERED; repeated ACK is idempotent while attempt is current. No task/attempt/lease transition, no QA bypass, no execution result. Existing canonical runner completion and QA gates remain authoritative.

## Authentication and threat boundary
Reuse existing owner login, HttpOnly cookie, CSRF, same-origin API; require explicit Origin and strict boolean confirmation for both writes. No CORS, no tokens in source, extension or public GitHub ledger, no raw command payloads in public repository. Existing owner auth is local pilot only: sessions/rate limits in process memory, no remote TLS/tunnel, no device enroll/revoke or durable multi-user RBAC. Endpoint disabled by default (gateway_pilot=True only in controlled tests). No public hosting, real projects or remote browser transport enabled. Do not copy real data to public GitHub, even in a private-looking branch.

## Remaining integration gates
- Verify tests/CI on exact head; review reserve-vs-owner-stop and actual execution boundary, add project-specific allocation and session-generation binding before exposing real payloads.
- Private host with one durable dispatcher writer, TLS/private network, owner/device authentication and revocation. GitHub Actions cannot host a persistent SQLite writer; Actions is a bounded event/worker trigger, never second canonical state. No GitHub PAT in Chrome. Choose private HTTPS endpoint or explicitly approved private repo only for sanitized delivery evidence, not canonical DB.
- A production extension needs a separately reviewed authenticated read/claim transport and exact project+generation routing; current v0.3 remains synthetic only.
- Browser recipient must prove actual execution identity/receipt and runner quiescence. Manual ACK does not prove execution or task DONE. A crashed reservation is not automatically released. STOP confirmation and result/QA integration need a separate approved protocol.
- Integrate both draft stacks after independent QA and explicit merge approval. No real CLI agents or mobile remote tests here.
