# Outbound Liquidity Exercise

**Recorded regtest report — completed automated runs, not a live control panel.**

Learning mode: guided.

Versions: /Satoshi:31.1.0/; LND 0.21.4-beta commit=v0.21.4-beta.

A payment worked a moment ago. Now a 10,000 sat invoice fails even though Alice still shows more than 10,000 sat locally. What changed?

The healthy baseline paid Alice -> Router -> Bob. After moving test balance
from Alice to Router, a new invoice could not be paid.

| Evidence | Observation |
| --- | --- |
| Bob invoice amount | 10,000 sat |
| Alice local balance | 16,528 sat |
| Alice required reserve | 10,000 sat |
| Channel activity / pending HTLCs | All expected channels active; no pending HTLCs |
| Sender / receiver | FAILED / OPEN, unpaid |
| Invoice timing check | Fresh at the failed-payment check |

**LND evidence:**

```json
{
  "source_rpc": "Lightning.ListPayments",
  "payment_status": "FAILED",
  "failure_reason": "FAILURE_REASON_INSUFFICIENT_BALANCE"
}
```

This is a payment outcome reported by LND, not a connection/authentication RPC error.

What limits this payment? What extra evidence would be needed outside this lab?
Choose a repair that restores outbound balance, then describe how to verify it.

- `reserve`: Alice lacks usable outbound liquidity after her reserve.
- `capacity`: The channel’s total capacity is smaller than the invoice.
- `expiry`: Bob’s invoice expired.

## Explanation and verified repair

The reserve-only upper bound was **6,528 sat**,
below the invoice principal even before fees. This is an upper bound, not an exact spendable balance.

In plain language: Alice has coins on her side of the channel, but she cannot send all of them. Some must remain as the channel reserve.

Router paid Alice **100,000 sat** on their existing test channel.
A fresh **10,000 sat** invoice then settled at Bob through Router.
The original failed invoice remained open and unpaid; it was not resubmitted.

Each complete run passed shutdown and owned-data removal; the exercise was rebuilt with fresh wallets.

Channel capacity, local balance, and usable outbound liquidity are different quantities. Use evidence and verify the repair with sender and receiver results.

**Try another question:** Would adding more coins only to Alice’s on-chain wallet automatically fix this existing channel’s outbound liquidity? Explain why.

## Limits

- Controlled single-path topology only.
- All remote observations are labeled lab ground truth.
- Fresh-invoice verification; the failed invoice remains unpaid.
- Full environment teardown/rebuild is the reset; persistent recovery is not tested.
