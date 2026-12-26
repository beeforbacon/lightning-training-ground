# Disconnected Peer Exercise

**Recorded regtest report — completed automated runs, not a live control panel.**

Learning mode: guided.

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

## Explanation and verified repair

Alice’s only first hop was disconnected. Her stored balance did not disappear, but the inactive channel could not carry this payment.

The controlled reconnect restored the same channel and unchanged balances. A new 10,000 sat invoice then settled Alice -> Router -> Bob.

The original failed invoice remained OPEN and unpaid. A one-hour persistent-reconnect backoff kept the short experiment from silently repairing itself; the peer was checked before and after failure.

A stored channel, a connected peer, and a usable payment path are different observations. An inactive first hop can block this topology without proving that every public-network payment would fail.

**Try another question:** If Alice had another active channel, would losing Router necessarily block every payment? What extra evidence would you inspect?

Both fresh complete runs passed shutdown, listener release, and owned-data removal.

## Limits

- Only one eligible first hop in this topology; alternate public paths are not modeled.
- Backoff is a fixture setting, not a recommended production configuration.
- The pinned release reports INSUFFICIENT_BALANCE when the only local link is inactive; the enum alone does not establish connectivity or a low stored balance.
- Complete teardown/rebuild is the reset; persistent recovery is not tested.
