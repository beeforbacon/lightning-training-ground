# Step 8: three-scenario web sandbox

Verified October 22, 2026 (America/Chicago). Private local implementation.

## Completed behavior

All three experiments use the shared dashboard, channel-side balance presentation,
guided/exercise modes, hints, diagnosis feedback, enumerated repair choices,
verification, reset, evidence export, and next-scenario navigation. Desktop sidebar
buttons and the narrow-screen scenario selector share state. The baseline offers
an optional prediction and the result offers a transfer question. No score or
teaching-effectiveness claim is made. The existing dark palette and direct labels
are retained. Disconnection marks the first channel inactive; expiry adds the
original invoice's validity/submission timestamps and an explicit rejection view.

New Overview and Setup & help pages explain the learning flow, local prerequisites,
recorded versus live mode, versions, provenance, source links, reset and recovery.
A deterministic builder produces a backend-free `dist/` preview with a per-file
SHA-256 manifest. Build and future deploy/rollback instructions are in
[STATIC_PREVIEW.md](../SETUP.md). No host or public deployment was created.

The peer and expiry harnesses now accept optional stage callbacks, preserving the
CLI and observer interface. Peer repair reconnects the existing peer/channel without
changing balances. Expiry repair creates a new signed invoice before the repair
pause; verification pays that exact newly issued invoice. The failed/expired invoice
is not resubmitted. All three runtime cases use existing scoped disposable regtest
ownership, integrity, network, deadline and cleanup checks.

## Checks performed

- `python3 -m unittest discover -s tests -v`: **77 passed**. New checks cover all
  scenarios' result layers and repair snapshot limits, permitted/blocked scenario
  selection, three recording/help routes, and a complete static manifest/link audit.
  Existing tests cover duplicate/stale actions, timeout unwind, origin/token guards,
  privacy/path restrictions, recorded balance accounting and raw-identifier exclusion.
- `node --check web/app.js` and `git diff --check` passed.
- `python3 scripts/check_dashboard.py`: three fresh real HTTP-controlled lifecycles,
  one per scenario, passed all 23 lifecycle assertions each. Scenario switching was
  rejected while a run was active. Read-only state recovery, expected failure/rejection,
  repair, fresh sender success, receiver settlement and reset were checked. Full
  sanitized receipts: [step-8-api.json](step-8-api.json). Measured lifecycles were
  18.110, 18.939 and 20.650 seconds on this host; these are not public-network benchmarks.
- In-app browser: the peer scenario completed in Exercise mode, including a prediction,
  wrong diagnosis, hint, wrong repair, correct reconnect, fresh verification, reset and
  next-scenario selection. Exercise mode withheld the explanation and repair until
  a correct answer or explicit reveal. The expiry recording completed with timing,
  absent payment history, actual gRPC rejection, incorrect-answer/repair feedback,
  new-invoice repair and recorded settlement. Outbound liquidity retained its existing
  interactions and completed in the static walkthrough below.
- One additional fresh **browser-controlled live expiry** run passed. Refresh at the
  baseline recovered the active scenario and its original observations without starting
  a new environment. The selected scenario/mode controls remained disabled while active.
  A new invoice was created at repair, then verified and reset. All 23 lifecycle checks
  passed. [GUI receipt](step-8-gui.json); its 133.224 seconds include interaction pauses.
- The packaged `dist/` site was served by a plain static HTTP server, with no live API.
  The landing page opened the expiry experiment. All three complete guided recorded
  walkthroughs reached SUCCEEDED / SETTLED and reset. These browser actions ran no nodes.

## Evidence fidelity and remaining limits

The two new recordings come from their original verified two-run reports. Selected
fields are allowlisted; raw hashes/invoices/preimages/node identities/credentials stay
out of bundles. Capacity is counted once per physical channel. The disconnected
snapshot retains capacity/balances while activity changes. Expiry preserves null
PaymentFailureReason and absent payment history; it is not rendered as a stored FAILED
payment. A repaired peer/new-invoice action does not fabricate a successful payment.

Historical reports did not capture a producing revision, so that provenance remains
explicitly unknown. The historical expiry report lacks a separate repair-time channel
snapshot; that stage labels its reused rejection snapshot and has no invented capture
time. Live expiry does capture the staged repair time. Static lesson answers are
inspectable source data; hiding is an educational interface behavior, not secrecy.

Only the in-app browser engine has been exercised. Independent learner review, two
browser engines, full accessibility/contrast checks, clean installation and public
publication remain Steps 9–10. No production Inspector, mainnet/LAN access, active
probing, variable-route benchmark or calibrated numerical diagnosis was added.

Next: Step 9, release-readiness verification. Stop after reporting this checkpoint.
