# Step 5: Disconnection and Expiry Verification

Checked October 19, 2026 on the documented Ubuntu host with Bitcoin Core 31.1 and LND 0.21.4-beta. **Both additional scenarios passed two fresh complete runs each.** All 47 unit tests pass. This completes the three-case CLI core preview; the web UI and operational Inspector are not implemented.

| Lesson | Captured result | Supporting controls | Verified repair |
| --- | --- | --- | --- |
| [Disconnection](../lessons/disconnected-peer.md) | Sender FAILED / FAILURE_REASON_INSUFFICIENT_BALANCE; Bob OPEN, unpaid | Only first hop absent/inactive before and after failure; stored Alice balance 986,528 sat, capacity/reserve/channel IDs unchanged; Router -> Bob active; fresh invoice | Explicit reconnect of the same peer/channel; a new 10,000 sat Alice -> Router -> Bob invoice settled |
| [Expiry](../lessons/expired-invoice.md) | Router.SendPaymentV2 application rejection, gRPC Unknown / sanitized `invoice expired.`; no matching sender payment record; Bob CANCELED, unpaid in both runs | Three-second expiry verified from decoded and receiver fields; submission after expiry with bounded wait; active unchanged channels and balances | New 10,000 sat invoice settled on the same route; original invoice remained unpaid and absent from history |

The [outbound-liquidity lesson](../lessons/outbound-liquidity.md) had already verified the same payment failure enum as disconnection, with a different controlled mechanism. An error alone does not identify the cause or justify a calibrated probability.

## Reproduce

```bash
python3 -m unittest discover -s tests -v
python3 scripts/run_scenario.py disconnected-peer
python3 scripts/run_scenario.py expired-invoice
python3 scripts/run_scenario.py outbound-liquidity --replay --mode guided
```

The last command checked that the completed Step 4 report still replays through the expanded catalog. Each new scenario was also replayed in worksheet mode and with an optional hint and wrong-answer feedback. Unit tests independently verify that replay does not invoke the scenario runner, and reject crossed scenario/network reports and a diagnosis choice from the wrong lesson before starting nodes.

## Evidence

- [Disconnection two-run JSON](step-5-disconnected-peer.json), [guided view](step-5-disconnected-guided.md), [worksheet](step-5-disconnected-exercise.md).
- [Expiry two-run JSON](step-5-expired-invoice.json), [guided view](step-5-expired-guided.md), [worksheet](step-5-expired-exercise.md).

Each successful run verifies the healthy baseline and repaired payment on sender/receiver, fresh environment identity, all owned loopback listeners, four status-0 exits, released listeners, and removed successful-run data. The export was checked for excluded credential, invoice and preimage keys; raw logs/configurations remain private. New source research was read from the official pinned LND repository and informed the behavior notes in each exercise.

## Initial mismatch and correction

The first disconnect experiment stopped because its assertion expected NO_ROUTE. The pinned node's logs showed insufficient available local balance while its only local link was inactive. All owned processes exited 0 and released listeners; that attempt is not counted as a pass. The expected structured reason was corrected, with the topology, activity, unchanged-balance, invoice, reconnect, settlement and cleanup gates retained. The next two complete runs passed.

The generic DisconnectPeer API description differs from the pinned ordinary build's source behavior. The exercise documents the relevant RPC and build accessor rather than adding a deprecated unsafe-disconnect flag. The expiry case requires a narrow version-specific application-error prefix because no typed invoice-expired payment enum exists at that boundary; separate timing/history and success controls are mandatory.

## Limits and next checkpoint

These are single-path, shared-host, disposable regtest experiments. Remote-node views are labeled lab ground truth, and snapshots are sequential RPC observations. Reconnect backoff is a fixture setting. Full rebuild is the reset; persistent restart recovery, other versions/platforms, clean setup by another person, browser experience, operational diagnostic accuracy, numeric probability calibration, and active probes are not established.

Step 6 will address core reliability/teaching review and a sanitized observer-input fixture handoff. Inspector I1–I4 then implement and evaluate a narrow passive diagnostic workflow under [the accepted plan](../INSPECTOR.md). No mainnet connection, probing, automatic repair, or publication was performed.

## Follow-up cleanup review

Reviewed October 19, 2026: the eight application scripts, six test modules, and the portfolio planning documents. Removed an unused import and redundant exception entries; consolidated duplicate lesson rendering and SHA256 hashing. Preserved scenario checks, credentials/network boundaries, existing CLI options, report fields, source evidence, educational material, and maintenance requirements. Updated stale platform assumptions in the sibling project plans; those projects still have no application code.

Verification after cleanup:
- **48 unit tests pass**, including a new installed-binary tampering check.
- **96 recorded view combinations match byte for byte**: all three scenarios, both modes, four hint selections, and four answer selections per lesson, compared against the pre-cleanup renderer using the committed recordings.
- **Six fresh full scenario runs pass**, two per scenario, with receiver settlement, all lifecycle checks, status-0 exits, removed successful-run data, and no remaining project node processes. Report field/type structures match the existing reviewed bundles.
- **Offline installation passes** signature, checksum, extraction and binary verification using the cached pinned releases. All four CLI entry points still display their expected help/options.
- **All local links resolve across 53 Markdown files**. No runtime dependencies were added. AST inspection found no remaining unused-import or unused-local candidates in the application scripts; absence of a static warning is not a claim of complete program correctness.

The fresh full machine reports remain in the ignored `.lab/last-<scenario>.json` files. Original Step 4/5 bundles above retain their recording provenance; they were not rewritten to look newly recorded. This is a maintenance review of the implemented functionality, not completion of Step 6, independent usability testing, or diagnostic-probability validation.
