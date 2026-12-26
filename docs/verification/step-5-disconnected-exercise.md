# Disconnected Peer Exercise

**Recorded regtest report — completed automated runs, not a live control panel.**

Learning mode: exercise.

Versions: /Satoshi:31.1.0/; LND 0.21.4-beta commit=v0.21.4-beta.

The baseline worked. A new payment now fails, even though Alice still has ample local balance. Which connection and channel observations matter?

| Evidence | Observation |
| --- | --- |
| Invoice amount | 10,000 sat |
| Alice local balance before attempt | 986,528 sat |
| Alice peers | None before and after failed payment |
| Alice -> Router channel | Stored, inactive; no pending HTLCs |
| Router -> Bob channel | Active lab control |
| Invoice | Fresh, OPEN, unpaid |
| Sender history | FAILED / FAILURE_REASON_INSUFFICIENT_BALANCE |

The enum is a payment outcome from Lightning.ListPayments; it is not a complete diagnosis.

Which explanation fits? Which evidence would be unavailable on an ordinary operator’s node?

- `connectivity`: Alice’s only first hop is unavailable.
- `balance`: Alice’s raw balance is below the invoice amount.
- `capacity`: Disconnecting permanently deletes the channel capacity.

Use `--replay --mode guided` to reveal the saved explanation and repair without starting nodes again.
