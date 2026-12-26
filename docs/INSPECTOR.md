# Support Inspector companion

This document defines how this repository relates to the separate Support Inspector companion: what the Inspector is for, its boundaries, and the observer-fixture contract this lab supplies to it.

Inspector checkpoints I1–I3 are complete for loopback regtest ([I3 evidence](verification/inspector-i3-results.md)); I4 is not. Current status lives only in [HANDOFF.md](HANDOFF.md).

## Relationship

- **Support Inspector** is a separate local project in the sibling folder `../02-lnd-support-inspector/` (workspace path, not part of this repository; it has no GitHub remote yet). It is a companion, not a prerequisite for the training ground.
- **Purpose:** an LND operator selects a failed outgoing payment and asks what the evidence establishes, which explanations remain plausible, and what to check next. The downloadable Inspector runs locally against an explicitly configured endpoint with verified TLS and narrowly scoped read permissions, and produces a plain-language incident report with technical evidence, timing, limitations and suggested next checks. A public website may show sanitized examples but never accepts node credentials.
- **This lab supplies** reproducible cases, independently known ground truth, regression fixtures and an optional learning path per mechanism. Diagnostics and lessons may share tested definitions; real-node collection must never expose the lab's fault-injection actions.
- **Integration hook:** each scenario runner accepts an optional `observe(session, incident)` callback (absent by default). It runs after the validated failure and before repair, and passes only sender hash/invoice/request context (plus the captured expiry submission response where applicable), never the lab diagnosis or remote truth. The Inspector runtime imports no lab code and performs only fixed read RPCs.
- Operators are not expected to complete worksheets. Human review targets the actual diagnostic report and next-check workflow at I4; optional teaching worksheets do not block it.

## Scope and boundaries

- **Read-only (passive) mode:** reads existing evidence only. It never sends probes, retries payments, changes fees, or resets/imports Mission Control. A missing datum may produce a suggested operator action; the report never executes it.
- **No real-node faults:** fault injection exists only in this lab's disposable regtest harness.
- **Probing is a separate, unapproved capability.** A later active mode would need separate selection, write permissions, named destinations/amounts, bounded attempts/time/concurrency, fee/resource limits, recorded observations, stopping conditions and a reviewed operating scope, prototyped first in disposable regtest after the passive version is evaluated. General interest in probes does not authorize sending them on a user's mainnet node. A random-hash probe can show that an amount reached a destination at that time if the failure source supports it; it does not guarantee a later payment, a different amount or an MPP strategy. Probes occupy HTLC resources and change routing observations; they are interventions, not queries. Sources: [prepay probes](https://docs.lightning.engineering/lightning-network-tools/lnd/payments#prepay-probes), [pathfinding](https://lightning.engineering/posts/2024-04-11-pathfinding-1/).
- **No production collector, service/UI or probability model is implemented.** A working collector, passing fixtures or an attractive UI alone does not establish diagnostic accuracy. Review RPC changes and deprecated estimate interfaces through the [update process](PROCESS.md#lnd-and-bitcoin-core-update-ingestion).

## Evaluating explanations without invented precision

| Question | Intended output | What supports it |
| --- | --- | --- |
| What condition did we observe? | Supported, contradicted, possible or unknown, with scope and timestamps | Direct observations and deterministic constraints |
| How likely is an explanation given the evidence? | Ranked hypotheses first; later, maybe a calibrated probability of a precisely defined condition | Independently labeled cases, a documented model, held-out evaluation |
| Would a specified payment/attempt succeed? | A separately labeled routing estimate, if available | A versioned routing model, amount, route/node pair, settings, recent observations |

- Never convert a rule score into a percentage. A configured prior or LND routing probability is not the probability that a past failure was caused by liquidity. `QueryProbability` estimates node-pair/amount success and is deprecated in the reviewed API ([source](https://lightning.engineering/api-docs/api/lnd/router/query-probability/)).
- Several blocking conditions can coexist. Model condition presence separately from single-cause claims; do not force liquidity, fee budget, connectivity and invoice problems into percentages summing to 100%. Keep an "unknown/unmodeled" state visible and show unavailable or unimplemented checks. "No evidence" never means zero probability.
- A calibrated estimate that a condition was present does not measure its causal contribution.
- Some conclusions are constraints, not guesses: an invoice expired at the attempted-send time, or a principal above an observed applicable outbound bound, establishes a blocking condition for that exact context, but not a complete historical cause from a later snapshot.
- Fee direction: for a fixed route and amount, a higher payer fee budget does not exclude that route; a lower ceiling can. High advertised forwarding fees can exceed the ceiling; the on-chain fee rate is a different quantity. Do not promise monotonic success when a setting also changes route choice ([SendPaymentV2](https://lightning.engineering/api-docs/api/lnd/router/send-payment-v2/)).

## Coverage catalog

An evaluation target, not a list of implemented checks. Unsupported cases and unsaved request parameters are reported as missing evidence. The first release focuses on local balance/activity context and stored outgoing-payment attempts, with explicit unknowns for the rest.

| Factor | Required evidence or context | Limits and next useful check |
| --- | --- | --- |
| Local outbound balance | Amount, active eligible first hops, reserves, commitment/fee constraints, pending HTLCs, observation time | A reserve-only bound can rule out an amount but cannot guarantee sending it; account for fees and splitting |
| Remote directional liquidity | Attempt route, amount, failure source and code; recent history if available | Remote balances are not generally known; a transient channel error is not a unique liquidity diagnosis |
| Payer fee budget | Original fee limit and units, amount, route/policy context, capture time | A low maximum can exclude routes; an unknown original limit stays unknown, never inferred from fees paid |
| Routing-node fee policy | Base/proportional/inbound policy fields and timestamp, returned channel updates | Distinguish advertised fees, stale fee knowledge and the payer's ceiling |
| Connectivity / eligibility | Peer and channel activity, allowed first/last hops, topology/route hints, features | One inactive peer does not rule out other paths; current state does not reconstruct past state |
| Invoice / destination | Validity at attempt time, amount/features, secret/address compatibility, receiver evidence if available | Payment-details errors deliberately combine explanations; do not assume access to the receiver |
| HTLC / time / splitting | Min/max HTLC, in-flight limits, CLTV budget, timeout, max parts, shard settings | Name unavailable request settings; distinguish whole payment, failed attempt and pre-dispatch rejection |
| Pathfinding state | Version, Mission Control configuration/history, exclusions, freshness | No selected route is not proof of no physical path |
| Local backend / collection | Chain sync, RPC availability, schema, permission and TLS results | A collector error is not a payment failure or unhealthy-node finding |

## Report contract

- Each incident records network/version, payment/attempt identity via private local references, original request parameters when supplied, collection start/end, per-observation times and data source. Fields distinguish unavailable, absent, redacted, zero and stale. Current and historical evidence are never silently combined.
- Each hypothesis records condition definition; status (supported/contradicted/possible/unknown); supporting and opposing evidence; time and amount scope; missing evidence; alternatives; and a next check. Numerical probability is `null` with a reason, and a null shows no percentage or progress bar. An enabled probability would also need model/version, target event, assumptions, evaluation scope, sample count and uncertainty.
- Routing estimates use a separate field (amount, route/node pair, source/model, observation time, freshness limits), are never labeled causal confidence, and are not multiplied across hops without validated dependence assumptions. Repeated attempts on one route are not independent evidence by default.
- Pair plain-language findings with actual LND fields. A remote `TEMPORARY_CHANNEL_FAILURE` may reflect capacity or in-flight limits; final payment-details errors combine causes for privacy ([BOLT 4](https://github.com/lightning/bolts/blob/master/04-onion-routing.md#failure-messages)).

## Numerical probability gate

No numerical causal model or calibration dataset exists. Before any percentage is shown:

1. Define the predicted event (a condition present at a stated time, or success of a specified payment under stated settings); each target is evaluated separately.
2. Build labeled single-condition, combined, and ambiguous/unknown cases (fee-budget exclusion, sufficient raw balance with insufficient outbound, disconnected peers, expiry, stale snapshots, missing request parameters). Repeated runs of the three lab cases validate mechanisms but do not calibrate real-network prevalence.
3. Establish ground truth independently of the error enum and the engine. Keep uncertain labels for real incidents; a successful retry does not prove the earlier cause. Record interventions and simultaneous changes.
4. Separate development, calibration and held-out data; group correlated attempts per incident; use node/time holdouts suited to the claim; document sampling bias and regtest-vs-operations differences.
5. Evaluate reliability by probability range, Brier score and/or log loss against a documented baseline, with sample counts and uncertainty. Choose release thresholds before seeing held-out results.
6. Publish where probabilities are useful and where the system abstains; recheck drift after version/model changes; otherwise stay unknown or qualitative.

## Checkpoint definitions

- **I1:** offline report for failed outgoing payments: local constraints, alternatives, evidence time, unknowns, no invented percentages; exercises fee-limit direction, incomplete history and historical/current confusion.
- **I2:** scoped read-only collector with TLS/network checks, bounded collection, redacted exports, capability detection and denied-mutation verification in regtest; no production credentials in a public frontend.
- **I3:** collector and rules validated against lab states, including observer-only views and confounders; uncaptured request settings stay unknown.
- **I4:** evaluate one narrow real operator workflow after the access/privacy gates; record useful findings, false claims, missing evidence and changes; keep uncertain ground truth.
- **Later:** local diagnostic UI, linked workshop/static demo, more mechanisms, a separately gated numerical-model experiment. Probes remain a separate decision. Add ambiguous/missing-evidence fixtures before claiming coverage beyond the current cases.

## Observer-fixture contract (supplied by this repo)

Fixtures are sender-side evidence for offline Inspector development. They implement no diagnostic rules, service, UI or probabilities.

### Collection boundaries

- [`scripts/observer_evidence.py`](../scripts/observer_evidence.py) reads only Alice, using her disposable `readonly.macaroon`. It verifies regtest identity first, then reads GetInfo, ListPeers, ListChannels and a bounded ListPayments window (`--include_incomplete --max_payments=20`). DecodePayReq runs only when the invoice is available locally. It never queries Bob or Router, sends a payment or probes. Lab actions and privileged receiver observations stay in the scenario harness and its ground-truth reports.
- Captures happen after the failed attempt and before repair; current channel state is not an authoritative reconstruction of attempt-time state. Reads are sequential, each with its own UTC completion time; `captured_at_utc` is the capture completion time, not a substitute for them.
- Request context comes from the actual sender command when captured. Fees paid do not reveal the original fee budget. Healthy baseline captures have no saved request context and mark it unknown. Expiry captures include only the allowlisted RPC code/description from the actual submission. Other payment results come from sender history, not CLI exit codes.

### Input contract, version 1

Each input has `network`, `observer_id`, `payment_history_limit`, a capture time and an `evidence` map. Each source has `state`, `at_utc` and `value`:

| State | Meaning |
| --- | --- |
| `present` | Allowlisted typed value was collected |
| `not_collected` | No collection attempted; time and value are null |
| `permission_denied` | RPC explicitly rejected access; value is null |
| `unavailable` | Read failed or hit its five-second deadline; value is null |
| `absent_in_window` | Selected payment not among at most 20 returned records; not a global absence claim |

- Missing data stays null; numeric zero is a real observed/configured value. Staleness is judged from per-source times and the question's time scope, never replaced with current state.
- Node and channel IDs are local aliases, stable only within one input. No raw public keys, payment hashes, preimages, invoices, addresses, credentials, paths or stderr. An exact nested allowlist rejects unexpected fields and invalid units/types. This is a lab-fixture contract, not a production RPC schema.

### Files and ground-truth separation

- `fixtures/observer/case-NNN.json`: opaque inputs (14 files); the **only** files a diagnostic engine may receive.
- [`fixtures/expected.json`](../fixtures/expected.json): condition labels, unknowns, scope and null probabilities. Not an engine input.
- [`fixtures/catalog.json`](../fixtures/catalog.json): which inputs are actual regtest captures vs synthetic adaptations, their derivation and normalized JSON hashes. Not an engine input.
- **5 actual captures:** healthy payment, the three failure cases, and an info-only credential showing denied reads while GetInfo succeeds. **9 synthetic adaptations:** low/high/unknown fee budget, overlapping constraints, ambiguous remote error, delayed evidence, unavailable reads, unsynced state and missing invoice context. Synthetic fee/error cases have not been reproduced live. All are development cases: not representative, not held-out, not a calibration dataset.

### Reproduce and verify

Offline, without node software or credentials:

```bash
python3 -m unittest discover -s tests -v
python3 scripts/build_fixtures.py --check
```

To regenerate actual observations with the pinned, verified installation ([SETUP.md](SETUP.md)), run each command separately from the repository root:

```bash
python3 scripts/run_scenario.py outbound-liquidity --mode exercise
python3 scripts/run_scenario.py disconnected-peer --mode exercise
python3 scripts/run_scenario.py expired-invoice --mode exercise
python3 scripts/check_reliability.py
python3 scripts/build_fixtures.py
```

These create fresh project-owned regtest state. Successful state is removed; failed runs keep private diagnostics under `.lab/check-*`; the last complete reports stay private under `.lab/last-*.json`. Run IDs and measurements are in the [Step 6 results](verification/step-6-results.md). The exporter accepts no production endpoint or external credential. The reliability check also verifies read-only mutation denial, real partial permissions, TLS success with the correct certificate, and verification failure with another disposable node's trust file; its restricted test credential is created only inside the owned run directory.

### Recovery and limitations

- **Mutation deadline:** inspect sender history before acting; the harness never resends automatically. Killing the CLI does not prove the server abandoned the operation.
- **Permission failure:** fix the intended read scope; never substitute admin access to make a report look complete.
- **TLS mismatch:** verify the endpoint certificate locally; never disable verification. **Network mismatch:** stop and correct configuration.
- **Startup failure or Ctrl-C:** cleanup stops every owned child, keeps failed-run diagnostics and marks the report failed. The next run starts fresh; retained data is not a persistence mechanism.
- **Partial capture:** cannot diagnose what it could not read. The standalone capture rejects an unverified GetInfo/network identity rather than export a plausible-looking snapshot.
- **Sensitivity:** read-only permissions still expose sensitive history. This exporter grants no permission to connect to the separate mainnet node, export its data, or make the repository public.
- No independent workshop, clean-machine install or real-incident evaluation is claimed.
