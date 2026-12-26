# Exercise: A Stored Channel Without a Usable First Hop

Scenario ID: `disconnected-peer`. Disposable local regtest only, with the [pinned versions](../../versions.json). This is a controlled single-path exercise, not a general diagnosis of public routing failures.

## Run and replay

After [setup](../SETUP.md), run from the repository root:

```bash
python3 scripts/run_scenario.py disconnected-peer --mode exercise
python3 scripts/run_scenario.py disconnected-peer --replay --mode exercise --hint 1
python3 scripts/run_scenario.py disconnected-peer --replay --mode exercise --answer balance
python3 scripts/run_scenario.py disconnected-peer --replay --mode guided
```

The first command automatically runs two complete experiments, including repair and fresh rebuild, then renders a recorded worksheet. Replay reads only the completed saved report and invokes no RPCs. Diagnosis choices are `connectivity`, `balance`, and `capacity`; hints are numbered 1–3. Live learner-selected web actions remain future work.

## Learning objective

Distinguish stored channel capacity/balance from peer connectivity and active first-hop eligibility. Support the explanation with topology, channel activity, a fresh unpaid invoice, and a controlled reconnect. Explain why a failure enum alone cannot distinguish mechanisms.

## Controlled sequence

1. Build Alice -> Router -> Bob and verify a settled 10,000 sat baseline payment. Require the expected topology, active channels, no pending/unsettled HTLCs, and Alice/onward reserve-only bounds above the principal plus the configured 100 sat fee ceiling. Those bounds are controls, not exact spendability calculations.
2. Disconnect Alice from Router. The official pinned LND build permits this even with an open channel; see the source notes below. Observe Alice with no connected peers, Alice -> Router inactive on both endpoints, and Router -> Bob still active. Require stored balances, reserves, capacity and channel IDs to remain unchanged.
3. Create a fresh 10,000 sat Bob invoice and submit payment exactly once. Require the intended hash and amount, terminal `FAILED`, the pinned version's `FAILURE_REASON_INSUFFICIENT_BALANCE`, and no successful or in-flight HTLC. Bob's invoice must remain fresh, OPEN and unpaid.
4. Check that the peer is still absent and the expected first-hop channel remains inactive after the failed payment, with balances unchanged. The disconnected fixture configures `minbackoff=1h` and `maxbackoff=1h` on its disposable nodes so persistent retries do not silently restore the short experiment. No firewall, mainnet node, or system service is changed.
5. Explicitly reconnect Alice to Router, require the same channels to become active and settled, and verify unchanged balances through reconnect. Issue and pay a new 10,000 sat invoice; verify sender history, the actual two-hop route, receiver settlement, and cleared HTLCs. The original failed payment remains failed and its invoice unpaid.
6. Shut down all four owned processes, check exit codes and released loopback listeners, remove successful run data, then repeat with fresh chain/wallet identities.

## Why does the error mention balance?

Alice still has stored local balance after disconnecting, but her only local link is inactive. The pinned LND release reports insufficient available local balance for this fixture. The outbound-reserve lesson produces the **same payment enum through a different mechanism**. Activity and balance observations plus the controlled intervention distinguish them.

The first implementation expected NO_ROUTE and stopped when the observed reason differed. Its owned processes stopped cleanly; after checking the private logs, the version-specific expectation was corrected. The final verification must pass the entire experiment; changing the expected enum alone cannot establish connectivity as the explanation.

This is why the [future Inspector](../INSPECTOR.md) must preserve supporting evidence and competing explanations. It must not assign a universal “liquidity probability” from an INSUFFICIENT_BALANCE string. Losing one peer also need not block a node that has alternative eligible routes.

## Pinned source notes

The generic [DisconnectPeer API description](https://lightning.engineering/api-docs/api/lnd/lightning/disconnect-peer/) says peers with open channels cannot be disconnected. In LND 0.21.4-beta, [the RPC implementation](https://github.com/lightningnetwork/lnd/blob/v0.21.4-beta/rpcserver.go) gates this through `Dev.GetUnsafeDisconnect`; [the ordinary-build implementation](https://github.com/lightningnetwork/lnd/blob/v0.21.4-beta/lncfg/dev.go) returns true. The harness does not enable a deprecated unsafe-disconnect flag or require a development build. Review this behavior on upgrades; an unsupported candidate must fail rather than substitute another fault mechanism silently.

## Evidence and limits

Reviewed evidence: [two-run report](../verification/step-5-disconnected-peer.json), [guided explanation](../verification/step-5-disconnected-guided.md), [recorded worksheet](../verification/step-5-disconnected-exercise.md).

All snapshots are sequential observations on disposable nodes. Intermediate/receiver observations are labeled lab ground truth, not information available about arbitrary remote nodes. Reconnect is an explicit regtest action, not an automatic production repair. The backoff is a fixture setting, not production guidance. Reset rebuilds everything; persistent restart recovery and diagnostic accuracy on real incidents are not claimed.
