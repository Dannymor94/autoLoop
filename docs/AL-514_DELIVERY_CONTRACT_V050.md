# AL-514 delivery and acceptance contract (candidate)
Scope: synthetic AL-514 only, 3 bounded rounds, manual owner-confirmed chat submission. No new workflow or real data.
 
## Identity and evidence
Public ledger identity: repository, branch, path, epoch, round, revision, input commit, run id, run attempt and result SHA256. Read through fixed GitHub endpoint; exact validated schema and monotonic previous observation. A callback is only a notification; never authority for a write. Local private route binding includes exact chat and document/session generation; route and document must still match when owner confirms. Unknown, stale, changed, disabled or STOP => refuse. No private routes in callback or repository.
Coordinator independently loads current ledger/blob, immutable input, workflow/run metadata, exact attempt jobs/logs and result. Require successful owner-origin push on fixed ref, exact workflow and commit, verified successful fixed tests and execution step, expected deterministic digest and matching claim. Do not equate run success with result or copy with receipt. Owner ACK in Issue #30 must match exact result identity, unique and immutable; old write-test is not ACK. 
   
## Two-stage handoff
1. Observe RESULT using v0.4.2 single network owner, shared deadlines, durable reservation before fetch, STOP, fresh valid observation. Keep old AL-504 and AL-514 histories; choose one active source, not a second poller. Reuse monitor on new build; do not activate independently polling legacy browser-loop.
2. On explicit user interaction, show preview, check pinned identity and route; owner manually sends. Local delivery states PREVIEW / RESERVED / COPIED_NOT_SENT / OWNER_CONFIRMED / RECONCILE_REQUIRED. No automatic insert or send; a clipboard operation is not a central claim and never proves actual send. Interrupted operation can only be reconciled, no blind replay.
3. Before any coordinator side effects, acquire a central durable callback claim (new epoch/schema if needed). Legacy AL-514 rev3 has no callback claim. For legacy use independently published exact owner ACK as read-only evidence and a single ledger CAS for ACKED + next READY (no comment posting in the acceptance operation); preserve old epoch if no evidence. For future epochs atomic acceptance receipt in ledger can replace comment side effects. An optional audit comment is non-authoritative; if ambiguous, reconcile rather than repeat.
4. Only after proof and current blob comparison, CAS update RESULT to ACKED, retaining claim and result unchanged; next WAITING becomes READY if present; +1 revision per state transition. At round 3 no READY. On conflict/timeout, read back and compare the entire intended transition; never repeat an execution or publish another ACK. If uncertain, stop.
5. The coordinator must distinguish acceptance from canonical task DONE, independent QA and merge. No automatic chat wake promised.

## Test matrix
- valid RESULT identity, wrong repo/branch/epoch/round/run/attempt/digest/input, stale revision, wrong or changed route, STOP, expired observation, local reservation.
- duplicate notification, already accepted, competing CAS, write succeeded but reply lost, missing or duplicated owner receipt, failed run/step, wrong attempt, invalid fixture, future round, final round.
- scheduler regression (v0.4.2), restart, no early GET, rate limit, stable 30-record history, no extra permissions.
- live gate: one owner-confirmed callback, verified acceptance, two more synthetic rounds; no new run until verified prior acceptance. Chrome and live CAS integration still NOT_TESTED for candidate.
