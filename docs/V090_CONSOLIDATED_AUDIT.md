# v0.9 consolidated pilot audit

Scope: first-party review, not independent QA. Based on exact PR #27 head 3a418b353044fe13fc9633976cd4b232c9c88473. No merge, real provider calls, production installation or changes to protected files.

## Branch topology
- Local candidate stack: #2 -> #19 -> #21 -> #23 -> #25 -> #27 -> this branch. Includes the canonical SQLite dispatcher, authenticated owner UI, private chat routes, private Chrome popup, copied durable wrapper modules and CI observer.
- Public synthetic gateway stack: #8 -> #12 -> #14 -> #16 -> #18. Completed real GitHub ACK/CAS smoke, not the private runtime. Keep as historical/test evidence; do not make public queue authoritative for real tasks.
- #6 and #10 standalone smoke/dashboard; #3 wrapper/economics branch: wrapper files/tests selectively reused in #25, remaining economics artifacts are not integrated. No branch merged or retired. Actual protected workflow integration into main requires separate owner-approved release review.
- GitHub Actions is a bounded cloud execution environment; cannot replace a persistent SQLite writer or a subscription-authenticated local runner.

## Findings and disposition
| ID | Severity | Finding | Disposition |
|---|---|---|---|
| A1 | P0 | A pending owner Stop could lose to delayed completion after exit evidence committed. | Recheck Stop inside canonical completion transaction; fail closed. Actual quiescence/checkpoint confirmation remains real-host gate. |
| A2 | P0 | Browser delivery ACK or wrapper hash alone could call trusted completion boundary. | Browser completion denied pending execution adapter; wrapper must have exact DB exit event, session, outbox and receipt. No new public completion endpoint. |
| A3 | P1 | Rotation checked gateway/STARTING but not WRAPPER_RESERVED or RUNNING session. | Add unresolved session statuses to rotation barrier. No automatic release. |
| A4 | P1 | QA PASS session reuse across tasks and altered FAIL replay identities. | Reject reused session globally, bind full QA proof and repair worker to report hash. Independent adapter still not deployed. |
| A5 | P0 | Legacy Codex adapter and standalone vendor wrapper do not establish host isolation, effective managed settings or complete subscription billing proof. | NOT CLOSED. Do not call provider commands through pilot. |
| A6 | P0 | Real detached spawn, process-tree quiescence, owner Stop and lease reconciliation incomplete. | NOT CLOSED. No real execution enabled through pilot. |
| A7 | P0 | CI observation lacks signed runtime proof, artifact-to-tree mapping and fully pinned toolchain; QA handoff has no trusted verdict ingress. | NOT CLOSED. Existing observer is not merge authorization. |
| A8 | P1 | Private Chrome origin/clipboard and Android runtime not exercised; localhost ticket not remote device enrollment. | NOT CLOSED. Local UI only; no public host or credentials in browser. |
| A9 | P1 | No-merge DONE/next-task protocol and continuous dispatcher not integrated. | NOT CLOSED. Synthetic task ends VERIFYING, no fabricated acceptance. |

## One-command local pilot
From a checkout of this branch, with Python 3.12+:
    bash scripts/local_pilot.sh
For the owner dashboard:
    bash scripts/local_pilot.sh --ui
Optional private Chrome integration: load browser-private/ unpacked, then add --extension-id <extension-id> to the UI invocation. Password entered via getpass, not argv/environment. The local service binds 127.0.0.1:8765 only. A temporary venv downloads existing pinned direct dependencies; the temporary database contains two offline format fixtures in VERIFYING and one browser delivery demo READY. No real GitHub writes, real agent calls or production data. Ctrl-C removes disposable data on normal cleanup. Abrupt process termination may leave temporary files; never use real data here. This is a runnable disposable test launcher, not a production installer. For already installed dependencies use python scripts/local_pilot.py.

## Readiness
First-party CI tests and historical smoke evidence are distinct from an independent review or actual Mac runtime. Before real host trial: run the disposable pilot on owner Mac, validate CLI versions and subscription auth in a dedicated identity, prove actual process containment, Stop and recovery; connect trusted result/QA adapters; review no-merge completion semantics; only then authorize narrowly scoped real execution. No new features should be prioritized over these gates.
