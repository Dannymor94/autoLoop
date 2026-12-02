# v0.8 — exact CI observation and QA handoff

Refs #26. Based on draft PR #25. No merge, production rollout, real agent execution, or changes to workflow/contract files.

## CI observer
Read-only GET adapter, currently restricted to Dannymor94/autoLoop (repository ID 1464553691) and the existing owner-trusted Contract integrity workflow (ID 424234982; blob 78c092f3e7b5667b5a31c92fc9a6cea11d4c39de). Requires open same-repository PR, exact head/base association, current successful run and run attempt, successful required job steps, checkout SHA and CPython version in the setup log, exact merge commit parents and tree, pinned workflow blob and requirements digest. Rereads PR and run before returning; stale, incomplete or changed evidence fails closed. HTTP redirects for log downloads are restricted to HTTPS known GitHub/Azure storage suffixes and never receive the API bearer token. No raw log, token or URL is written in the report.

Local command (requires existing dependencies and network):
    python scripts/observe_ci.py --pr 25 --run 46962718888

Optional AUTOLOOP_CI_READ_TOKEN is a least-privilege read-only token supplied privately on the trusted dispatcher host; never include it in chat, QA input or public repo. It is not required if the public endpoints are available anonymously. Network/permission/redirect errors block observation.

Observed CI success is NOT final CIProof: mutable action tags, incomplete transitive dependency lock and missing signed runtime provenance are recorded limitations. Do not equate this with independent QA or authorize merge. Parsing the existing checkout/setup log is an observational pilot, not cryptographic attestation. The exact current merge commit is intentionally required even if a historical CI run passed; regenerated merge commits can require a new CI run.

## QA handoff
An optional local command creates a new exclusive 0600 file in a private directory:
    python scripts/observe_ci.py --pr <number> --run <id> --db <existing-local-db> --task <task-id> --attempt <attempt-id> --spec <acceptance-file> --output <private-dir>/qa.json

Requires the current completed attempt in VERIFYING, released lease, matching fencing and acceptance SHA-256, explicit project repository binding. Includes only the request identity, exact CI observation, acceptance spec, artifact digest and isolation requirements. The file is not an approval and does not change task state. Recheck identity before using it. Actual artifact-to-PR/tree mapping, independent fresh read-only QA environment, suite/toolchain completeness, authenticated verdict ingestion and repair/merge authority remain separate gates. Never give the QA agent the dispatcher database, owner token, developer reasoning or push credentials. Existing canonical repair gate (two cycles maximum, repeated fingerprint escalates) remains unchanged; no automatic ingestion of external reports yet.

## Mac pilot
Reuse scripts/mac_offline_smoke.sh from v0.7. It creates a disposable venv, installs pinned direct dependencies and tests synthetic runner exit reconciliation. It is not a production installer. Real Claude/Codex sessions, actual Stop arbitration, remote host/device security and browser runtime remain unverified. For the next pilot, verify real-host settings/identity and process isolation before any subscription call.

## Acceptance boundary
CI regression tests use a synthetic GitHub transport and real SQLite. The production HTTP adapter has not been exercised on an authorized local host. The owner-facing evidence report must distinguish actual connector observations from synthetic regression tests. No autonomous development loop or merge is enabled.
