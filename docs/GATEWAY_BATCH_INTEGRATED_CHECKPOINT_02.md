# Consolidated cloud package — integrated checkpoint 02
Refs #30, PR #31, GATEWAY_CONSOLIDATED_ACCEPTANCE.md and GATEWAY_BATCH_IMPLEMENTATION_CHECKPOINT.md. Internal candidate only; do not install as a release or activate the writer.

## Integrated browser and coordinator paths
- A third explicit source ALBATCH observes the proposed isolated epoch al514-batch-2 at fixed cloud-batch.json on smoke/al-514-batch-2. That live ledger has not been created or activated. Same single serialized monitor, shared deadlines, no second poller. Separate storage keys ap060_batch_observation/history/receipts; default AL504 and prior AL514 storage preserved.
- Reuse the exact cloud-batch model as browser validator, monotonic history and result digest checks. Three project summaries, per-project result selection and reservation keyed by project:round. Worker checks chosen binding, active tab, exact document, local disable and observed central pause/STOP, identity and freshness. Manual preview/recovery only; no automatic sending, clipboard/GitHub write, private route export or new permissions. Remote control freshness bounded by polling, not instantaneous; central writer must independently enforce STOP. Full Chrome restart/rebind and real cross-tab behavior remain UAT gates.
- Network: reserve durable phase RESERVED then commit DISPATCHED before invoking fetch. Serialized worker can recover only explicitly versioned RESERVED without shortening prior deadline. Legacy pending, DISPATCHED after unknown crash, failed response metadata commit remain blocked (no force reset, unknown Retry-After). Explicit STOP before fetch releases known unsent marker while retaining budget. Five new network recovery tests.
- Coordinator batch-store.mjs: fixed authenticated Contents path/branch, validate exact bytes against Git blob SHA, strict base64/UTF-8, no redirects, read-only by default, explicit allowWrites for one PUT with expected blob SHA; require returned blob and commit SHA. Reconciliation via existing applyOnce, no blind retry. Never place token/adapter in extension. This adapter does not independently authenticate owner or execution evidence; trusted orchestrator must do so. No live PUT or token obtained.

## Evidence and reproducibility
Node v22.16.0: extension full suite 99/99 PASS (88 prior + 6 multi-project integration + 5 network recovery). Actual worker message dispatcher and central model driven on simulated browser/storage/fetch: 9 previews, 9 accepted synthetic tasks, independent routing/receipts, no early GET, final rev36, old stores unchanged. Separate batch-store.test.mjs: 6/6 PASS, 9 tasks through 27 simulated Contents PUTs, disabled write, lost response, conflict, invalid blob and stale writer. No actual GitHub batch execution or browser submission.
Published adapter/test blobs a79bd5535fac70e3101c21568887ddff1d466f18 / 9f70a0d3958e83e3492868ded127a2edb84bd6aa match local tested bytes.
Published gateway-patches/batch02:
- apply.py 499a724d5f6c3b383a38d61d26d5f75f4dd0241a
- batch-view.mjs d29e6d56f0e590009fcca25998f9b7158d84599c
- network.mjs 15fefe2288e4e60caae58efc973e30743d868328
- tests/batch-integration.test.mjs cba04d9f94a3c363a43f9c52bc54603a75f9f6df
- tests/network-recovery.test.mjs ba422d3057c5e110649ec5f8727031c544619cb2
All five independently fetched and hash-matched. Rebuilt fresh from BATCH-01 directory using recipe (pinned before/after hashes), reran 99/99. Original exact v0.5.0 ZIP is still external; this is a reproducible patch chain, not a fully self-contained repository build. Manifest version remains 0.5.0 internal candidate. No release archive for owner.

## Remaining work before one combined owner UAT
1. Trusted coordinator orchestration: verify new epoch's exact workflow, source and run evidence; bind authenticated explicit owner receipt to immutable identity; enforce whole-ledger CAS, no generic callback-driven writes. Define fixed dispatch on isolated new branch and review trigger concurrency (no dropped pending events, no duplicate execution, reconcile without replay). New batch workflow and live ledger not activated.
2. Finish restart/rebind reconciliation and unified control UI. Distinguish locally disabled from central paused; display specific network recovery/blocked reason. Safe unknown network marker remains fail-closed. No unsupported automatic chat wake/send.
3. Full repository source tree or controlled immutable baseline artifact, CI against exact package, independent review and real-browser UAT. Current branch-only CI covers coordinator/tests and recipe syntax, not integrated archive. Rebuild one package only after these gates. Existing AL-504/AL-514 ledgers must remain unchanged, no merge or deployment. Owner manual testing deferred until cohesive package.
