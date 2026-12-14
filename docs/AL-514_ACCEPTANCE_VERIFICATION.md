# AL-514 central acceptance candidate — verification record
Status: offline candidate PASS; live acceptance BLOCKED; no queue advancement.

## Implementation
- browser-loop/acceptance.mjs reuses the full ledger validator and the result-bound delivery identity. It checks the immutable input snapshot, owner-origin run/attempt/repository/workflow, exact successful jobs/steps, execute result blob, and an independently published exact unedited owner delivery ACK.
- ACK format (single line): AL-514 OWNER DELIVERY ACK <repository> <branch> <path> <epoch> <revision> <round> <input_commit> <run_id> <run_attempt> <result_sha256>. This is a format specification, not an actual acknowledgement. Do not generate or post an owner ACK on behalf of the coordinator.
- A successful plan preserves existing claims/results/ACKs and transitions RESULT -> ACKED plus next WAITING -> READY, or ends at rev12. A single atomic blob-SHA CAS is the only write. After error read back exact full snapshot; no retry or comment creation. Ambiguous/later-advanced state requires reconciliation. Local copy does not prove delivery.
- Trusted GitHub reader and CAS adapter not implemented in this candidate. Evidence objects must be derived independently from exact provider responses, never supplied by a callback. Before connecting a writer, pin workflow/source bytes, exact log step and attempt, full comment pagination, recheck receipt and branch at write boundary; address comment edit/delete race (owner evidence is mutable), and test reconciliation if next run already advanced. A normalized evidence flag is not an attestation. Do not attach this writer to browser or expose tokens.

## Tests executed locally
Node 22.16.0: node acceptance.test.mjs => AL-514 acceptance: 25 cases PASS.
Exact Git blob equality confirmed against the branch:
- acceptance.mjs fd5c98826f5eb2472712114240f43835feb8cb95
- acceptance.test.mjs 1d592893736cdc7991e9528e41497e7178e88222
- core.mjs 766ba0ab953c1551e0f0b9aafb35f8e2c5a4e213
- delivery-identity.mjs 924da9a37950c11cb203767c31dca4b155644c3a
These are mocked transport tests, not live CAS or independent QA. All three round transitions, rejection of wrong evidence, duplicate/missing ACK, stale precondition, lost CAS response, conflict and failed readback covered. Existing 21 identity assertions are a separate prior check. No CI claim.

## Live read-only inspection (12 Dec 2026)
- Original ledger rev3 RESULT/WAITING/WAITING blob b8e06ede21312ff9dd6e735e0dd74b0398f458ac.
- Immutable input commit 5f3aadafde113928f35ca3f8f7bf88c51c702255 has rev1 READY/WAITING/WAITING blob 0a40cbc4103fbd97b5e065dd1e7a411743b3900f.
- Exact run 46966001364 attempt 1, completed success; checks job 143766978884 and execute job 143767089432, both designated steps success. Execute log emitted RESULT round1, run 46966001364, rev3 and exact current blob. Read from Actions, not inferred from issue comment.
- Issue #30 comments examined: status records and old WRITE_TEST only, no exact owner delivery ACK. Therefore no callback acceptance, no release of round2, no claim of live browser handoff.
- Next: integrate AL-514 observation with single v0.4.2 monitor and manual handoff UI; trusted evidence/acceptance adapter review; actual Chrome confirmation; three live rounds. Keep AL-504 and old AL-514 queue intact until gate.
