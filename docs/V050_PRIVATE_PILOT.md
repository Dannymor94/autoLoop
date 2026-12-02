# v0.5 private owner pilot

Refs #20. Based on draft #19; no merge or deployment. SQLite remains authoritative; all examples/tests synthetic.

## Delivered in this branch
- AL-504B: additive 0002 migration for private chat route history. One active generation per project; exact HTTPS ChatGPT route, no reused chat identity. Owner-confirmed initial binding. Rotation requires quiescent project, no unresolved delivery/start, latest checkpoint hash tied to current attempt and spec, and explicit reason CONTEXT_LIMIT or OWNER_CHANGE. Subscription/model/rate limits are not rotation reasons.
- Checkpoint transfer is manual and owner-attested, not inferred from ChatGPT DOM. A new generation is pending until the owner confirms the exact checkpoint. Claims and owner resume are blocked during handoff. No new task-state transitions. No blind /clear or automatic chat creation.
- AL-509B: owner-authenticated same-origin API for project claim, route binding, checkpoint save/read/confirm and generation-fenced reserve/ACK. Project, attempt, request ID, fencing token and payload hash stay bound. Delivery is not execution or completion. Route mode is opt-in in create_app(gateway_pilot=True, route_pilot=True); default CLI serve unchanged. The earlier Chrome extension is NOT connected to this private API.
- AL-505B: existing responsive owner console enhanced with project selector, exact chat link, route controls, manual checkpoint and instruction preview, owner-confirmed reserve/ACK. No browser storage of command payload, no shell endpoint, no automatic sending. The API can save checkpoints; the UI expects a checkpoint hash from that API or existing core. Local private pilot only.
- Existing Codex adapter and mock worker remain unchanged. Claude CLI remains unsupported until an authorized host protocol smoke. No paid API or subscription quota bypass.

## Manual smoke sequence (not yet executed in browser)
1. Use disposable DB, synthetic projects and tasks, opt-in flags, owner login on loopback or approved private TLS tunnel. Do not expose public port.
2. Bind a disposable ChatGPT chat to project A and another to B; same chat cannot be reused.
3. Claim one READY task for A. Verify B unchanged. Reserve exactly once; verify instruction hash and generation. Manually copy/send only in the bound chat. Confirm delivery; verify task remains RUNNING, not DONE.
4. Save checkpoint through authenticated API. Stop must be confirmed by actual quiescence evidence, not by delivery ACK. Rotate only when quiescent with latest checkpoint.
5. Checkpoint preview is for the new chat only. Manually transfer and confirm; only then resume or claim. Old generation rejected. Verify restart preserves route history.
6. Verify lost response, pending Stop, invalid origin/CSRF, wrong project, wrong generation, duplicate ACK, quota limit, and auth expiration fail closed.

## Gates
CI and independent QA on exact head; browser/mobile smoke; explicit private host/device authentication and revocation; actual extension transport with generation and exact tab identity; real recipient result/stop protocol; secure credential isolation and local Claude/Codex host smoke. The opt-in console does not prove that the correct chat received the text; owner attestation is the current trust boundary. Unknown reservations require reconciliation; no automatic release or resend. Route history and checkpoints are private DB contents, never public GitHub payloads. No production changes.
