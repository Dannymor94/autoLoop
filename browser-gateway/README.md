# Gateway v0.2.1

Update in place, keep browser storage. Compact single-project popup, explicit interrupted-copy recovery, background worker owns queue observation, backoff and revision guards. Uses separate two-command AL-508 smoke fixture; the completed AL-503 ledger remains unchanged. See [AL-508](../docs/AL-508_GATEWAY.md).

# Browser Gateway v0.2.0

Current installation and smoke protocol: [AL-503](../docs/AL-503_BROWSER_QUEUE.md). This version supersedes the fixed v0.1 command. Update existing unpacked directory in place and reload, preserving route and receipts. New permission: alarms and GitHub REST host. No chat DOM or automatic submission. Central ledger is public synthetic data only.

## Historical v0.1 documentation

# AL-502 disposable Browser Gateway
Owner-confirmed handoff only. Install: download the smoke branch ZIP, extract, open chrome://extensions, enable Developer mode, Load unpacked, choose browser-gateway (manifest.json must be inside). Open the intended existing autoLoop project chat, click extension, verify alias autoLoop and check confirmation, bind. Fetch GitHub command, inspect preview, copy, paste and send manually. Brain records ACK in #5. To verify wrong-tab rejection before copying, bind in target, navigate to a different existing chat, fetch, attempt copy: rejected. Return to target and fetch again. After successful copy, reopen popup and try copy again: rejected. No automatic retry/reset. Do not copy real chat URLs to public GitHub.
Supports only observed route shapes /c/id and /g/g-p-id/c/id; project membership for /c/id is owner-attested, not inferred. URL query/hash ignored; route path exact. One test command, no dispatcher polling, no chat DOM, no injection, no automatic sending, no response extraction, no model-limit detection or session rotation. Local browser storage only. Public synthetic command is not authenticated production traffic. Copy reservation is NOT submission or ACK; manual paste can still be misdirected. No independent live Chrome evidence yet.

## v0.1.1 update after owner smoke
Status, route match and command receipt now appear at the top. The copy button is disabled if the route is wrong, storage is unavailable or a receipt already exists; fetching the same command does not re-enable it. To preserve existing local routes and receipts, overwrite the files in the original unpacked browser-gateway directory, then click Reload on the existing extension in chrome://extensions. Do not remove and reinstall it or clear its storage. The existing receipt should remain blocked. Live negative test: copy TEST-123 outside the popup, reopen the extension in the registered chat, fetch the command, confirm copy is disabled and the clipboard still contains TEST-123. No live verification claimed until owner confirms.
