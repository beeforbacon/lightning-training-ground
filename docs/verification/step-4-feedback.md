# Outbound Liquidity Exercise

**Recorded regtest report — completed automated runs, not a live control panel.**

Learning mode: exercise.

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

**Hint 1:** Compare what Alice is allowed to send with the payment amount, rather than looking only at total channel capacity.

**Feedback:** The expiry check found a fresh, open, unpaid invoice. OPEN alone would not prove freshness; creation time and expiry are checked too.

Answers are withheld in this view. Use `--replay --mode guided` to reveal the saved explanation without running nodes again.
