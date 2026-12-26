# Exercise: A Rejection That Never Becomes a Payment Record

Scenario ID: `expired-invoice`. Disposable local regtest only, using the [pinned versions](../../versions.json).

## Run and replay

After [setup](../SETUP.md), run from the repository root:

```bash
python3 scripts/run_scenario.py expired-invoice --mode exercise
python3 scripts/run_scenario.py expired-invoice --replay --mode exercise --hint 1
python3 scripts/run_scenario.py expired-invoice --replay --mode exercise --answer unpaid
python3 scripts/run_scenario.py expired-invoice --replay --mode guided
```

Each non-replay command automatically executes two complete experiments, repairs and rebuilds. Replay renders only the completed saved evidence and invokes no RPCs. Diagnosis choices are `expiry`, `connectivity`, and `unpaid`. Hints are numbered 1–3. The worksheet is a recorded learning view; learner-selected web actions are not implemented yet.

## Learning objective

Establish invoice validity at submission time, distinguish an RPC application rejection from a persisted payment failure, and verify a fresh invoice. An unpaid state or absent history entry alone cannot establish expiry.

## Controlled sequence

1. Build and verify the same 10,000 sat routed baseline. Check the active single-path topology, settled HTLCs, and adequate Alice/onward balance controls.
2. Bob creates a new 10,000 sat invoice with a three-second expiry. Decode it at Alice, verify destination/amount/expiry, and compare decoded creation/expiry fields with Bob LookupInvoice. Require it to be fresh and OPEN at the initial check.
3. Wait beyond creation plus expiry with a one-second margin and a 15-second deadline. The host clock is shared by the local processes; this does not simulate clock skew. Require the original invoice to remain unpaid. It can be OPEN or CANCELED after expiry, depending on watcher timing.
4. Recheck active settled channels and unchanged balances. Verify that no matching outgoing payment exists. Record submission time and require it to be after the expiry timestamp. Submit the original invoice exactly once with the same fee ceiling and payment settings as the healthy path.
5. Require the pinned RPC's application rejection and no matching payment record afterward, including incomplete payments. Verify the receiver remains unpaid, decoded/receiver timing still establishes expiry, and the channels/balances remain healthy and unchanged.
6. Issue a new invoice and verify a fresh 10,000 sat Alice -> Router -> Bob payment with sender history, route, receiver settlement, and cleared HTLCs. The expired invoice stays unpaid and absent from sender history; there is no automatic retry.
7. Verify clean shutdown, released listeners and owned-data removal; rebuild and repeat from fresh wallets/chain.

## Explain the right result layer

The pinned `Router.SendPaymentV2` rejects an expired payment request while validating it, before payment persistence. `lncli payinvoice` reports a gRPC application error with code `Unknown` and an invoice-expiry description. There is no `PaymentFailureReason` to quote for that submission. This differs from the two other lessons, which have terminal sender payment records.

The adapter extracts only the allowlisted description prefix `invoice expired.` plus the gRPC code; raw stdout/stderr, full invoice, credentials and preimages are excluded. Classification also requires independently checked timestamps, the intended amount/destination, a fresh initial invoice, healthy unchanged channels, absent payment history, and successful payment of a new invoice. A nonzero CLI exit or arbitrary Unknown error is insufficient.

There is no dedicated typed invoice-expired enum at this boundary. The narrow description-prefix adapter is pinned behavior, not a universal text rule: an upstream change stops the exercise for review. See [the pinned backend's ExtractIntentFromSendRequest and ValidatePayReqExpiry](https://github.com/lightningnetwork/lnd/blob/v0.21.4-beta/lnrpc/routerrpc/router_backend.go), [the CLI payment entry point](https://github.com/lightningnetwork/lnd/blob/v0.21.4-beta/cmd/commands/cmd_payments.go), and [the update process](../MAINTENANCE.md).

## Evidence and limits

Reviewed evidence: [two-run report](../verification/step-5-expired-invoice.json), [guided explanation](../verification/step-5-expired-guided.md), [recorded worksheet](../verification/step-5-expired-exercise.md).

This is a controlled invoice-validity example, not a general inference from missing history. A collector arriving later may not know that a rejected request happened, its original settings, or whether the invoice was expired at that earlier time. The [diagnostic plan](../INSPECTOR.md) requires those unknowns to remain explicit. All remote observations are lab ground truth, snapshot RPCs are sequential, and reset is full teardown/rebuild. A shared-host clock, pinned error adapter, and these three lessons do not establish real-network diagnostic probabilities.
