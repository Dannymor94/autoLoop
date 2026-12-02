# v0.7 durable runner integration

Refs #24 and #3. Based on draft #23, not a merge. The four wrapper modules (attempt_wrapper, attempt_journal, billing_guard, git_snapshot) and their four original test files are copied verbatim from PR #3 HEAD 74f14d775ffed16eb601bdee8782ddfa02cb5dfe. Economics and other #3 files remain separate. No workflow or contract changes.

## Delivered

DurableOfflineRunner accepts only canonical offline-wrapper claims. Reservation pins request, attempt, fence, prompt and manifest digest in the existing SQLite outbox/receipt/event/session model. Private manifest and prompt are exclusive files; a crash before DB commit may leave files that require reconciliation, never automatic overwrite. A durable dispatch.intent prevents respawn, even after an ambiguous response. Only fixed synthetic Python subprocesses run; the selected provider name determines the simulated terminal JSONL format. No provider binary, auth check or API call occurs through this integration.

Reconciliation validates the pinned manifest, exact prompt hash, stored exit receipt, JSONL hash and canonical fencing. The sealed exit is recorded before the existing idempotent runner_completed transition. An interrupted DB completion can be resumed by reconciliation; no retry of the execution. A successful synthetic process reaches VERIFYING, not DONE. Missing/corrupt receipt stays UNKNOWN; failed exit requires reconciliation. Legacy worker and generic delivery acknowledgement refuse offline-wrapper commands.

## Mac / Linux offline test

From an isolated checkout of this branch, with Python 3.12+:

    bash scripts/mac_offline_smoke.sh

This creates and deletes a temporary venv, downloads pinned dependencies using pip, then runs the two synthetic subprocess fixtures in temporary DB and worktree directories. No persistent user DB, no Git push, no real provider. If dependencies are already installed, python scripts/mac_offline_smoke.py runs without downloading dependencies. Expected report: both fixture formats PASS, state VERIFYING, provider_calls 0, merge false. This is a local test launcher, not a production installer.

## Remaining real-host gates

- Actual Mac runtime verification and dedicated local identity/worktree mapping, managed settings/version/auth checks and subscription-only billing preflight. Existing standalone wrapper code is present but not invoked for real providers by the new integration.
- Real process-group quiescence, detached spawn protocol, Stop race and durable real exit/result reconciliation. The short synthetic subprocess deliberately runs under the serialized writer transaction; never use that pattern for a long-running CLI. A crash, filesystem ambiguity or unresolved Stop must fail closed; no automatic recovery of real processes is implemented. The two-phase exit evidence / runner_completed boundary still requires real-host Stop arbitration.
- Real Git snapshot and artifact capture, trusted GitHub CI adapter and independent QA isolation. Do not equate JSONL footer, agent self-report, or mock QA with acceptance. Do not expose a raw completion or merge endpoint.
- Private host/device transport, actual Chrome/Android smoke, final stack reconciliation and independent QA before production. No main modifications, merge or deployment.
