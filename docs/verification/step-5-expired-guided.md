# Expired Invoice Exercise

**Recorded regtest report — completed automated runs, not a live control panel.**

Learning mode: guided.

Versions: /Satoshi:31.1.0/; LND 0.21.4-beta commit=v0.21.4-beta.

A healthy route paid Bob successfully. Alice later submits another invoice, but no new payment appears in her history. Which evidence explains the rejection?

| Evidence | Observation |
| --- | --- |
| Invoice amount | 10,000 sat |
| Alice local balance before attempt | 986,528 sat |
| Channels before/after submission | Expected topology active; no pending HTLCs |
| Invoice valid until (UTC) | 2026-10-20T00:24:39+00:00 |
| Attempt started (UTC) | 2026-10-20T00:24:40.283057+00:00 |
| Receiver | CANCELED, unpaid |
| Sender payment record | Absent before and after submission |
| Submission RPC | Router.SendPaymentV2, gRPC Unknown |

Sanitized application rejection: `invoice expired.`.

There is no stored PaymentFailureReason for this rejection. Missing history alone would not establish why it happened.

Which explanation fits? Which evidence would be unavailable on an ordinary operator’s node?

- `expiry`: The invoice had expired before submission.
- `connectivity`: Alice had no active first hop.
- `unpaid`: Every unpaid invoice is expired.

## Explanation and verified repair

The invoice validity window ended before submission. The pinned Router.SendPaymentV2 rejected it before persisting a payment, so there is no terminal payment enum to display.

A new 10,000 sat invoice then settled Alice -> Router -> Bob without a balance repair or reconnect. The original invoice remained unpaid.

Check invoice validity at the attempt time. An application rejection can occur before a payment/HTLC record exists; do not invent a payment failure enum for that case.

**Try another question:** Would an invoice that is expired now prove that it was already expired when a payment was attempted yesterday?

Both fresh complete runs passed shutdown, listener release, and owned-data removal.

## Limits

- Host clock is shared by the local test processes; remote clock skew is not modeled.
- The pinned expiry error adapter uses gRPC code plus a narrow description prefix, separately gated by decoded times, receiver state and absent history.
- An absent payment record alone does not establish expiry.
- Complete teardown/rebuild is the reset; persistent recovery is not tested.
