# Step 6: reliability and diagnostic evidence handoff

Verified October 19, 2026 in America/Chicago; machine timestamps are UTC on
October 20. Private development on the same Ubuntu 26.04.1 x86_64 host, Python
3.14.4, Bitcoin Core 31.1 and LND/lncli 0.21.4-beta. Pins are unchanged.

Step 6 is complete under the clarified scope: reliable lab evidence for the
troubleshooting side-service. Support Inspector I1, the offline diagnostic
report, is next. No operational Inspector, website, numerical causal model,
mainnet observation, or active probing was implemented in this checkpoint.

## Results

- **66 unit/contract tests passed**, including existing functionality and new
  wrong-backend-before-mutation, startup interruption cleanup, actual subprocess
  timeout/reaping, read-only capture, redaction, explicit unknowns, selected
  payment/invoice consistency, and fixture integrity checks.
- **Eight accepted fresh regtest runs:** two for each of the three scenarios,
  plus two read-only/partial-permission/TLS runs. All used distinct run directories
  and node identity commitments; all passed shutdown, exit codes, loopback
  listener release, and successful-data removal. All six scenario runs verified
  their intended failure/rejection and successful fresh-invoice repair.
- **Read-only sender capture:** GetInfo, ListPeers, ListChannels, bounded
  ListPayments, and DecodePayReq succeeded without querying another node.
  Read-only NewAddress was denied and GetInfo remained usable afterward.
- **Actual partial permissions:** an info-only disposable macaroon permitted
  GetInfo while peer/channel/history reads returned explicit permission errors.
  Missing observations remain null, not zero balances or unhealthy-node findings.
- **Actual TLS check:** the correct disposable endpoint certificate succeeded;
  trusting another node's certificate raised `SSLCertVerificationError`. A
  timeout/refused connection would not satisfy that assertion.
- **14 offline observer fixtures:** five recorded regtest captures and nine
  clearly cataloged synthetic adaptations. Input files exclude ground-truth
  labels, remote balances, receiver state, credentials, raw invoices, hashes,
  public keys, preimages, addresses, paths, and stderr. Expected conditions and
  provenance are stored separately. All probabilities are null.
- Existing guided/exercise rendering and old recorded reports remain supported.
  New captures and timing fields are additive; unit replay tests still use the
  historical reports without node access.

The [machine-readable record](step-6-results.json) contains run IDs, version
strings, lifecycle assertions, timings, source input hashes, and the failed
development attempts. The [fixture catalog](../../fixtures/catalog.json) links
recorded inputs to their actual source runs. Complete private execution reports
remain in ignored `.lab/last-*.json`; previous committed verification reports
retain their original provenance.

## Measurements

These are measured per fresh run on one host, **n = 8 accepted runs**. They do
not estimate reliability rates, user task duration, diagnostic accuracy, or
performance on another machine.

| Phase | Minimum seconds | Median seconds | Maximum seconds |
| --- | ---: | ---: | ---: |
| Daemon startup/authenticated readiness | 6.924 | 6.950 | 6.964 |
| Baseline, exercise/checks, listener verification | 8.957 | 10.696 | 14.484 |
| Shutdown and cleanup | 0.393 | 0.468 | 0.525 |
| Total | 16.364 | 18.117 | 21.916 |

The exercise phase includes funding, channel setup and baseline payment, then
the relevant scenario or permission/TLS checks. Timings start after artifact
integrity checking and run-directory allocation. Installation/download time,
queue/lock time, and human review are excluded. Startup readiness is not a
claim that channels/routes are already available.

## Development failures and corrections

Two additional live reliability attempts failed before the accepted pair:

1. The exporter expected every HTLC failure field to be an object. LND correctly
   supplies `null` for successful attempts. The exporter now preserves missing
   failure details, with a regression test.
2. The exporter recognized gRPC PermissionDenied but missed the pinned
   interceptor's `Unknown` with the narrow description `permission denied`.
   The adapter now recognizes that form without exporting arbitrary stderr;
   a regression test covers it. Transport/read failures remain unavailable.

Both attempts stayed failed, stopped all four owned processes with exit code 0,
released listeners, and retained private diagnostic directories. They are not
counted as passes or evidence of an LND defect. Bug suspicion now follows the
[upstream reproduction/issue/patch workflow](../PROCESS.md#suspected-lnd-bugs).

## Product and human-review clarification

Nathaniel found the worksheet request confusing because the intended product
is a troubleshooting side-service. We updated the plan to state that priority
explicitly and withdrew the worksheet request. Completed worksheet reviews:
**0**; no independent teaching-effectiveness claim is made. Optional workshop
review remains a later workshop release gate. The relevant operator review is
Inspector I4: using the actual diagnostic report to choose a useful next check.

## Reproduction and recovery

```bash
python3 -m unittest discover -s tests -v
python3 scripts/build_fixtures.py --check
```

Those commands run offline. Regenerating recorded observations requires the
verified binaries and separate runs of all three scenario commands, then
`python3 scripts/check_reliability.py` and `python3 scripts/build_fixtures.py`.
See [the exact contract, commands, and recovery guidance](../INSPECTOR.md).

Wrong-network and cleanup interruption paths are controlled tests; production
directories/nodes were not used as test targets. The actual command timeout
test launches only its own sleeping Python child. Persistent crash recovery,
SIGKILL/power loss, a separate clean installation, CI, and UI/accessibility
checks remain unverified. Fee-budget, remote-error, stale, and combined-condition
fixtures are synthetic development cases; they are not live-validated mechanisms,
real-world prevalence samples, or held-out accuracy/calibration evidence.
