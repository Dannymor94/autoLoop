# AL-514 integrated read-only execution pilot — 2026-12-14
Owner authorized the synthetic test contour only. Three first-round fixtures, no real payloads, no merge, no fabricated owner acceptance.

## Verified execution — PASS
Staged immutable source ref cf5800624bd326220b2d227dfd3edf19c1d9c9d5, exact seven-file tree. Original STOP ledger rev4, empty journal. Resume CAS 682c5b2fbb4a7ce7a4ac6f157a796f13cacce300, ledger rev5. Existing protected-write workflow not activated.

| Project | Claim commit | Run | Job | Publication commit | State |
|---|---|---|---|---|---|
| autoLoop | 39ad430bb348b682928c15735029e6ba2934a9e8 | 49303442459 | 151701543403 | 6abfb181821f0df0512c81cc747598d78ffe7932 | RESULT |
| demo-A | 2a607ce17a4124e6aeaee3f623c6b0a57fc2320c | 49304022992 | 151703546055 | cd501bd94233f9530238064598e110ba968f081b | RESULT |
| demo-B | 305403eebea49e5f80edb1c0478e2ddbeb6d6d27 | 49304302046 | 151704527944 | 2bea6a77b7bf20e6300ef2ffb3800abb77e12034 | RESULT |

For all three projects, independent connector verification checked exact current head, source pins, immutable claim input and parent, unique run/attempt, successful job/step, permissions group and deterministic result/hash before one no-force expected-head CAS and exact readback. Live coordinator operations were performed through the connector with these explicit checks, not through an independently deployed runtime adapter. No retry or duplicate execution. No result delivery/ACK asserted. Round 2/3 WAITING.
The first live run exposed an overly broad permission regex: Cache mode: write is unrelated to token privileges. No mutation occurred on initial rejection. Corrected verifier commit 9e0e7267ca2c8d68ccf50712e6a76ac1e6d01e3a; test commit fe716fad1333908ec7c4846e7dbd1391b37e9004 now requires exactly one token permission group, Contents: read, only read permissions, and rejects absent group and actual write privileges. Live permission block Contents: read, Metadata: read. CI run 49303820780 not yet concluded at initial checkpoint.
This report is an intermediate machine-side checkpoint, not a UAT release. No automatic chat send or wake. Live acceptance writer for this new transport still absent; exact human delivery confirmation and independent evidence must precede any acceptance. Do not clear or repeat a reserved ticket just because GitHub runner is queued.

## Final verification
- All three first-round tasks ran exactly once in the checked first-attempt Actions runs. Three central reservation CAS + three publication CAS + one initial RESUME CAS. Publication-triggered workflows 49303932646, 49304211244, 49304723552 skipped; no repeat computation.
- Final head 2bea6a77b7bf20e6300ef2ffb3800abb77e12034; ledger e0d83188fb739e1c9a78c64cf72b22c2bf1bb0e7 revision 11, stopped false; journal 7a121083ed5cb916af39eb7ba0f05fa20f8fa46f revision 6, all three tickets PUBLISHED. Each project has RESULT/WAITING/WAITING and zero receipts. No active ticket.
- Legacy ledger b8e06ede21312ff9dd6e735e0dd74b0398f458ac and separate proof ledger 4347ecb6582c08b3f2ef883886874bfcdaed5441 re-read unchanged.
- Corrected CI 49303820780, commit fe716fad1333908ec7c4846e7dbd1391b37e9004: offline job completed success; 100/100 coordinator tests, 11/11 route guards, two 100/100 extension regressions, built archive compatibility, actual Chromium restart. No live public GET by regular CI. All three live result proofs verified against exact real token permission groups.
- Stop at delivery boundary, with central STOP false to allow observation and future handoffs of the published results. No later task is READY. Do not mark any receipt without actual delivery and specific human authorization. New transport's live ACCEPT writer remains disabled; finish authorization and receipt integration before one consolidated owner UAT. No merge or production deployment.
