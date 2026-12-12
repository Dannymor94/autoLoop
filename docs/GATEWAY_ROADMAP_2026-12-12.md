# autoLoop / Gateway: план от браузерного пилота до эксплуатации
Дата: 2026-12-12. Issue #30 (AL-514). Решение владельца: документировать и продолжать. Эта ветка — кандидат, не релиз. Версии Gateway и серверного autoLoop независимы; существующие серверные PR не заменяются.

## Доказательства v0.4.2
Источник: два предоставленных владельцем локальных отчёта, повторно разобраны 12 декабря. Не публикуем исходные отчёты, маршруты чатов и секреты в публичном репозитории.
- ZIP SHA256 28455f003c8123d6f6ed9820b2128bde5a0201e04e29ebd34e4d728835ce4079.
- Диагностика SHA256 34a9404755a4826bfb94f00a1603a8c4645f524b8d8338b26d5746d2a2e55b67: 8 PASS, 5 OBSERVED, 1 SKIP, 0 FAIL. D05 1/1, bindError null, D06 PASS; скрытая страница документирована; D08 SKIP (EMPTY_DRAFT), D11 OBSERVED (один чат), D12 OBSERVED (worker recreated, browser restart NOT_TESTED), D13 synthetic dedup observed.
- История опросов SHA256 f23cf0f7cb66c8b3d16523493194450744c4b96576ec4db8693bf3c2b2800862: 30 alarm entries, 25 OK / 3 HTTP_403 / 2 QUEUE_UNAVAILABLE_OR_INVALID (~12s each, likely timeout, not proven). Span first to last start 6507.096s (1h48m27s). 27 regular intervals: mean 180.1145s, min 180.076, max 180.282; two extended gaps 1105.855s, 538.149s. No subsequent recorded start before prior nextAt. First two 403 recovered; last pending shared deadline; exact 403 cause unknown. All OK revision 12 of AL-504, not AL-514. STOP after export, full Chrome restart and multi-chat isolation not evidenced. 75 mocked tests previously reported, distinct from real-browser evidence.
- Acceptance: read-only monitor and one-chat diagnosis PASS within observed scope; not production autonomy.

## AL-514 current baseline
Original branch smoke/al-514-chat-loop, head c67678c693fa8f7bf45620eb688868c3eba72251 at inspection. Ledger blob b8e06ede21312ff9dd6e735e0dd74b0398f458ac; epoch al514-loop-1 rev3; R1 RESULT, R2/R3 WAITING. Input 5f3aadafde113928f35ca3f8f7bf88c51c702255, run 46966001364 attempt 1; owner actor/id, push, correct workflow, completed success; checks and execute jobs successful. Result digest 8cf925f1dce9d93e95f3d67288e388d219ab6e80c0d1314e23cfffc0d7ee32b2. Issue #30 has no matching result-bound delivery ACK. Historical write-test is not ACK. Do not advance queue or manufacture receipt.
Audit old browser-loop: periodic alarm plus completion-based nextAt may skip every second poll; forced refresh can bypass ordinary cadence; no shared STOP; local reservation before copy lacks robust reconciliation; no integrated reuse of v0.4.2. Do not deploy old extension as replacement. Existing workflow fixed fixture, scoped branch/path/owner; write permission repository-wide, not path-limited. Callback central CAS protocol still incomplete.

## Roadmap and gates
1. Gateway 0.4.2 diagnostic baseline: accepted within scope above.
2. Gateway 0.5.0 / AL-514 delivery: reuse v0.4.2 scheduler/storage/network/STOP; validate exact fixed synthetic queue, immutable identities and revisions; local route registry; no secrets/real payload in public GitHub; user-initiated preview/copy/manual send; report delivery pending vs observed vs accepted; central CAS before advancement; no blind retries. Gate: one exact result delivered to correct chat and accepted once, including duplicate/ambiguity negatives.
3. Gateway 0.5.1: three bounded synthetic rounds: coordinator submits READY -> fixed Actions claim/result -> Gateway detects -> owner confirms delivery -> coordinator checks exact input/run/attempt/jobs/result -> CAS acceptance and release next round. End after 3. No manual copying of raw reports; one intentional confirmation per callback. Gate: three real rounds and audit trail, no duplicate execution. No automatic chat submission or unsupported wake mechanism.
4. Gateway 0.6: three independently routed synthetic projects x three rounds; project STOP, global STOP, no cross-project routes/receipts; per-project progress. Reuse AL-504, canonical state machine. Gate: 9 isolated results and negative cross-route tests.
5. Gateway 0.7: reuse existing server draft PRs #23/#25/#27/#29 and CLI wrapper; local Mac/Ubuntu Codex and Claude subscription sessions, isolated subprocess, durable attempt, no repeat after uncertain start; independent read-only QA pinned to tested tree/spec/CI. Gate: actual isolated local subscription host and QA evidence. No paid API by default.
6. Gateway 0.8: restore across browser/host restart, quota versus context limits, checkpoint rotation, bounded retries/repair, STOP reconciliation. Gate: fault-injected plus real-host recovery without lost or duplicated tasks.
7. Gateway 0.9: private authenticated mobile console, project controls, approvals, notifications, no credentials or private routes in public GitHub. Gate: phone control with scoped access/CSRF/TLS, private deployment separately approved.
8. autoLoop 1.0: disposable then real-project pilot separately approved, day/week evidence, economics (remaining development and maintenance only, accepted tasks/time saved/risk), security and independent review. Gate: positive net time savings and no unresolved critical issues.
UX: primary screen project status, pending result and STOP; technical D01-D14 behind Diagnostics; no fake percentage. Every new feature must save time, increase accepted output or lower risk.

## LOOP-01..12 package
LOOP-01 audit existing AL-514: completed inspection above.
LOOP-02 delivery protocol: draft in this branch; result identity pinned; central authority separate from delivery.
LOOP-03 isolated queue: existing baseline verified, keep immutable until exact owner evidence; new disposable epoch if changing schema.
LOOP-04 fixed workflow: existing run verified, no workflow changes required now.
LOOP-05 detect result: reuse validator and v0.4.2 scheduler; read-only adapter and fixtures.
LOOP-06 local route: exact project/chat binding, validate on user action; no automatic sending or reading chat responses.
LOOP-07 dedup: central CAS, exact evidence, fail-closed uncertainty; local reservation is not central claim.
LOOP-08 receipt: distinguish copy from user send and verified coordinator receipt; reconcile by immutable identity, no duplicate comments.
LOOP-09 three rounds: pending live handoff.
LOOP-10 backoff: reuse proven monitor, observe 403 cause without bypassing restrictions; no extra polling owner.
LOOP-11 UI: compact status, user confirmation, advanced diagnostics collapsed.
LOOP-12 regression/review/docs: exact branch and tests, explicit NOT_TESTED gates. No merge/deploy.

## Safety / authority
Delivery acknowledgement never means canonical task DONE. Coordinator cannot infer owner delivery from an old write-test, local clipboard or a run alone. No arbitrary commands from public ledger, no automatic browser submit, no bypass of rate limits. Any unattended trigger needs a supported integration and separately reviewed design. Existing ledgers and main unchanged by this planning branch. Do not use real project data or credentials in fixtures.
