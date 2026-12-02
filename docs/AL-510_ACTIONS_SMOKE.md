# v0.4 dispatcher smoke — AL-510 / AL-503C

Owner authorized workflow changes for development and testing only. No merge, production rollout or changes to normative task contracts.

## Evidence already observed

- Real Contents API stale-blob CAS: `smoke/al-510-cas/cas-probe.json`. Baseline blob `abec2b17e98661af297a32fc5440c37b7244e7a2`; writer A accepted, commit `04ce299307f8e32924dfd735f917c23c3eb1a0b7`; stale writer B received HTTP 409. Reread matched winner A blob `3d94ef20e05e1ed1aaef955b09bb4dd13725f644`. This was sequential use of the same stale snapshot, not simultaneous HTTP calls.
- Local six-test suite passed against copies whose Git blob hashes match the committed scripts and tests: `scripts/v04_smoke.py` `301f583d44b462f5059726f73e0765d9a9f80925`; `scripts/browser_queue.py` `81ea60a6121e63e89760c598befe67a689664c20`; `tests/test_v04_smoke.py` `8436ff5b8ba99e48502ca73b5d9aaf1a004f4afa`. The mock remote tests simulate contention and a lost response after a committed ACK; no real API calls from local tests.
- Completed prior ledgers were reread unchanged: AL-503 rev10, AL-508 rev4, AL-504 rev12.

## Isolated Actions runtime gate

Workflow `.github/workflows/v04-dispatcher-smoke.yml` runs offline tests with read permission. Separate write job depends on offline success and restricts repository, exact feature ref, owner login/id and push/workflow_dispatch events. It uses repo-scoped contents write permission only for two fixed disposable fixtures in code. The privileged token is not path-scoped by GitHub; never run untrusted PR code with it. No schedule, issue_comment trigger, task execution, merge or arbitrary prompt input.

At last read:
- `smoke/al-510-cas/race-probe.json`: revision 0; simultaneous two-writer race pending.
- `smoke/al-503c-reconcile/queue.json`: CLAIMED revision 1. Owner test ACK [7355408778](https://github.com/Dannymor94/autoLoop/issues/17#issuecomment-7355408778) exists; it deliberately has not been applied manually, so Actions can prove independent reconciliation.

Expected first successful live run: one accepted write and one 409 on identical baseline; exactly one persisted winner, followed by ACK_RECONCILED and revision 2. Subsequent runs report ALREADY_COMPLETED / ALREADY_ACKED; these are recovery evidence, not proof of a new race. Never reset completed fixtures to manufacture evidence. Missing, mismatched or duplicate ACK fails closed; timeout requires a later independent sweep, not blind retry.

No Actions run was observed on the new exact heads at last check. The connector exposes run reads and reruns of existing runs, not a workflow-dispatch operation; feature-only workflow_dispatch may not be available in the UI before it exists on the default branch. A permitted owner push on the existing feature branch can trigger the isolated test without merging, provided Actions and workflow permissions are enabled. Verify the resulting run, job logs, actor, exact head and fixtures before calling it PASS. Do not merge simply to run the test.

## Integration boundary

PR #19 is a separate opt-in private owner API pilot on the existing canonical dispatcher stack. It does not expose a production service or use a public task queue. GitHub Actions is a bounded trigger/worker, not a persistent canonical SQLite writer. Remote host/device auth, actual executor protocol and independent QA remain gates.
