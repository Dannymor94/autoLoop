# Consolidated cloud package — implementation checkpoint
Date: 2026-12-12. Refs #30, PR #31, GATEWAY_CONSOLIDATED_ACCEPTANCE.md.
Owner request: take full stage, document and progress sequentially, do not request intermediate manual tests. This is an internal checkpoint; no installation release or live queue change.

## BATCH-01: preview recovery
Fixed in a local integrated Gateway candidate, with a reproducible repository patch (gateway-patches/batch01/apply.py + exact helper/test sources). Requires the prior exact ZIP SHA256 3c06525552a77938e967b5ec7028362b8bbe649a2c254d7833a0159b7ee89642; script verifies input and output Git blob hashes. Reproduced into a fresh directory, reran 88/88 Node tests (80 prior + 8 new; additional assertions in existing worker dispatch test). No new Chrome permissions, no auto-send, no clipboard/GitHub write. Explicit owner attestation of NOT sent required; same identity, current fresh observation, same local bound document, STOP and network gates checked; re-display does not create another reservation. Legacy receipt without binding, changed document/route or uncertainty remains blocked. Full browser restart/rebind reconciliation is NOT complete.
New integrated source hashes worker 7ce69620c09ec47f4cae2334aa50ee916140da11, popup c712e79518071b2c2068e9db0ae03168bd977a8f, popup.html 1ce9463ed53f8d2aebd9a00355158c1af028bc18, worker integration test 8b0141beb695bf07947951394d6acb9bbe0297d7. Patch apply blob b5ee5eba96e951bfe9c9271f0846a79a3397538e; helper 4af753a943475cf395d7452270647efd58d73450; helper tests 262d288f0f3c1cf65ef364d8c8dd20a4b55f34e0.

## BATCH-02: central evidence and acceptance
coordinator/al514-evidence-reader.mjs and its tests: fixed repository/branch/epoch, exact current and input ledger, four pinned source blobs at claimed input commit, exact run/attempt/owner, two exact successful jobs/steps, one exact RESULT JSON in designated step time window, complete comments pagination with count/duplicate checks and current snapshot recheck. Read only, no token in browser. Node 18/18 evidence-reader tests PASS, including missing ACK and tampering. Live connector read reached final evidence construction with matching checks but functions harness lacked structuredClone; no complete live collector run claimed. Previous live read of exact run/jobs/log confirmed first round. Legacy mutable ACK comment is still a race; no legacy live writer connected. Action dependency tags are not immutable SHA pins; supply-chain review remains.
browser-loop/acceptance.mjs now recognizes a valid monotonic extension preserving exact ACK after uncertain CAS; no second write or duplicate execution. 27/27 Node cases PASS (25 + two later advancement scenarios). Real CAS adapter and immutable owner-confirmed receipt integration remain gates.

## BATCH-06/07: bounded multi-project central model
coordinator/cloud-batch.mjs (separate proposed epoch al514-batch-2, schema 2; no live ledger created): fixed three project IDs, three sequential tasks each, exact unique run identity, project-bound deterministic digest, receipt stored atomically with ACKED and next READY. Owner-confirmed receipt and independent evidence digest are required inputs from a trusted coordinator, NOT authenticated by pure model itself. No mutable issue comment as authority in proposed epoch. Derived revision counts all state/control transitions; global STOP, independent project pause, monotonic history and unique receipt; record completion of already claimed work after STOP for reconciliation only. Whole-ledger single-CAS interface, conflict/ambiguous state fail closed. 12/12 Node tests PASS: 9 interleaved fixture tasks to revision 36, cross-route and receipt tampering rejection, isolated pause, global stop, duplicate claims, lost response/read-back, later advancement. No real multi-project Actions, browser routing, or active writer yet. Need finalize trusted receipt issuance, dispatch contract (avoid lost workflow events; one run per claim in current model), and actual transport; do not activate until reviewed.

## Reproducibility and CI
Nine newly published code/patch/test files independently fetched; Git blob hashes matched local tested sources:
- evidence reader 437132118a316021d176c0457be777c97957edaa; test 22a58d2af494e93f1cc1366ed44f1edb2439f8f7
- acceptance 4ab57f54d68ffa4f16182a71d9168e84b416d405; test 1bd958c06fcac0a8d08df974437e03f96f346a30
- batch b02974252739efaba68fe0eb230b68684f37cbaa; test 6893ccd426ebdc4ab4b50bc4a58a46529228aad1
- patch files hashes listed above.
Separate branch-only read-only CI workflow .github/workflows/al514-batch-offline.yml commit eeb816469207e5960c077e0a053be9a2f3fd0d7d, run 49025214017 in progress when inspected. Tests Node identity/acceptance and coordinator, patch syntax only; not full integrated browser test. Direct git from container blocked (DNS github.com); exact old ZIP still external to repository, so full self-contained GitHub build NOT COMPLETE.

## Remaining gate before a single owner UAT
BATCH-01 partial: same-document recovery fixed; restart/rebind and old reservations pending.
BATCH-02 partial: trusted read-only evidence and CAS state logic, but authenticated immutable owner attestation, fixed live writer, real transport and dispatch integration outstanding.
BATCH-03 open: uncertain in-flight network marker must fail closed; safe recovery only on durable proof of deadline/no dispatch. Never blindly reset or bypass 403.
BATCH-04 partial: reproducible pinned patch; complete source tree and exact-package CI still required.
BATCH-05 partial: explicit recovery UI; further streamline handoff and actionable errors.
BATCH-06/07 partial: pure model and simulated nine tasks, not integrated into worker, cloud or real chats. Add fixed multi-project transport, scheduler/route integration, combined end-to-end negative tests and independent review.
Then one package installation and combined owner UAT (three projects, three rounds, pause/STOP, restart, consolidated report). No intermediate owner tests. No unsupported automatic chat wake/send.
Original AL-514 queue still b8e06ede21312ff9dd6e735e0dd74b0398f458ac rev3 RESULT/WAITING/WAITING; no matching delivery ACK, no advancement. No changes to main, previous queues, production data, or merge.
