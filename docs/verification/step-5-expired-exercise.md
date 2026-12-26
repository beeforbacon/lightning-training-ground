# Expired Invoice Exercise

**Recorded regtest report — completed automated runs, not a live control panel.**

Learning mode: exercise.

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

Use `--replay --mode guided` to reveal the saved explanation and repair without starting nodes again.
