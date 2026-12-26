# Inspector I3: collector/rule validation against this lab

Completed October 19, 2026 (America/Chicago), with October 20 UTC recordings.
Pinned Bitcoin Core 31.1 and LND/lncli 0.21.4-beta are unchanged.

The private local sibling `02-lnd-support-inspector` completed I3: six fresh
three-node runs, two per scenario, with 28 actual read-only REST collections.
Each ran the Inspector during the held failure and after a verified repair,
plus actual denied-channel-permission and unsaved-request checks. All runs
passed independent lab preconditions, intended failure/rejection, receiver
checks, fresh-invoice settlement, distinct identities and complete cleanup.

This repository adds an optional `observe(session, incident)` callback to each
scenario runner. It defaults to absent, executes after validated failure and
before repair, and supplies only sender hash/invoice/request context (plus the
captured expiry submission response where applicable). It never passes the lab
diagnosis or remote truth. The Inspector checker uses owned TLS REST listeners;
the Inspector runtime imports no lab code and performs only fixed read RPCs.
Existing CLI lessons and recorded replay remain supported.

- The reserve and disconnected cases both produced
  `FAILURE_REASON_INSUFFICIENT_BALANCE`. Channel observations distinguished a
  reserve-only outbound bound from no active first hop.
- Expiry remained a captured gRPC application rejection with no matching
  bounded-history payment record; no stored payment enum was fabricated.
- Actual channel permission denial left balance/activity unknown. Omitted
  original submission context left historical invoice validity unknown.
- Later healthy channel observations did not erase an earlier failed payment
  or turn current state into an established historical cause.
- All numerical cause probabilities remained null. No new diagnostic rule or
  runtime dependency was needed. No suspected LND bug arose.

**66 lab tests and 56 Inspector tests passed**, zero Inspector skips. The
Inspector stores twelve sanitized new REST regression inputs, separate labels,
three rendered reports, run receipts and timings in its local Git repository.
Its full evidence is at
`02-lnd-support-inspector/docs/I3_RESULTS.md` and `docs/i3-verification.json`;
the Inspector has no GitHub remote yet. These sibling paths are workspace
references, not artifacts contained in this lab repository.

Reproduce from the sibling Inspector directory after installing this lab's
pinned tools:

```bash
python3 scripts/check_scenarios.py
python3 -m unittest discover -s tests -v
```

All six owned environments shut down cleanly and removed successful data.
Lifecycle measurements were 19.485–22.915 seconds; individual collections were
214–220 ms on this host. Lifecycle timing excludes preceding binary integrity
verification. This is one controlled topology/version, not a production
benchmark, independent accuracy study or probability calibration.

Combined fee/reserve cases, stale state and ambiguous remote failures retain
their separately labeled synthetic regression coverage; no new live scenarios
for those mechanisms are claimed. No mainnet/LAN access, active probes,
service/UI or operator feedback was introduced. Next is I4: review the actual
diagnostic workflow with Nathaniel. No worksheet is required.
