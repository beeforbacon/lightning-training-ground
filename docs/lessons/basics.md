# Stage 0: Lightning basics

This is the single reference for the Stage 0 concept page: what it teaches, its rules, files, verification and deferred ideas. Scope and acceptance criteria are in [CURRICULUM.md](../CURRICULUM.md#stage-0-lightning-basics).

## What the learner does and learns

Page: `/basics.html`. One part is shown at a time (URL hash `#bitcoin`, `#why`, `#channel`, `#through`, `#node`), and every part links to the next. Each part has one illustration with light interaction, a two-sentence-or-shorter status line, a "Common mix-up" box (the misconception), a few terms, and a "Read more" link to the matching chapter of [Mastering the Lightning Network](https://github.com/lnbook/lnbook) (CC BY-SA 4.0; linked, not copied).

| Part | Interaction | What it shows |
| --- | --- | --- |
| Bitcoin background | None (primer cards) | Sats, transactions, blocks and confirmations, on-chain fees, keys and seed. States that no bitcoin is needed for the course |
| 0.1 Why Lightning exists | Pay 5,000 sats on-chain, add blocks, pay over Lightning (once or ten times) | First, why Bitcoin needs a payments layer: a two-layer diagram (Lightning for payments, Bitcoin for settlement), three problem cards (limited space, waiting, fees) and why it matters for Bitcoin. Then the interaction: the on-chain payment waits for a block and pays a fee; Lightning payments move the channel split with no new block. Counters keep "blockchain transactions for Lightning payments" at 0 |
| 0.2 A channel is a shared balance | Choose an amount, pay either way, close the channel, "What if Alice broadcasts an old version?", start over; quick-question reveal | Three plain steps first (open: 2-of-2 multisig recorded on Bitcoin; pay: new signed versions kept off-chain, old ones cancelled; close: latest split recorded). In the scene, each payment adds a signed version and cancels the previous one; the cheat path broadcasts Alice's best old version and Bob takes all 100,000 sats. "Total moved" grows past the capacity, which the quick question (no lifetime limit; why network volume is unknown) points to. Capacity stays fixed while the split moves; the sender can't exceed their side; closing writes the latest split to the chain (two on-chain transactions in total) |
| 0.3 Paying through a node you don't trust | Four-step stepper; then Bob reveals the secret or cancels; or, at step 2, "What if Router just keeps Alice's sats?" | Locked (striped violet) amounts on both hops; settle pays everyone and Router gains 10 sats; cancel or Router withholding returns everything. "HTLC" is named only at the end; preimage, payment hash and decreasing deadlines sit behind "The technical names" |
| 0.4 What Lightning node software is | Select a part of the node diagram; switch Operator / Manager view | What each part does and why it matters; operator responsibilities (online, liquidity, keys and backups) linking to F1 and Failure Lab; manager costs, risks and questions for the team |

## Rules

- Conceptual: no API calls, nodes, commands or captured output. The page is labeled "Concept illustration", every figure carries an "ILLUSTRATION" tag, and the banner says the amounts are examples.
- Nothing claims an observed timing. "About 10 minutes on average" for a block is a general Bitcoin fact, not a lab measurement.
- Colours follow the teaching palette with labels: cyan = a side's balance, striped violet = a payment amount locked in transit, amber = on-chain, mint = success. Router's side is a neutral slate so the locked amount stands out.
- Wording: "Bitcoin" or "the Bitcoin blockchain", never a bare "blockchain" (Nathaniel, October 28).
- Simplifications are stated on the page: channel reserves (0.2 note, linking to Failure Lab), liquidity on Router's outgoing channel (0.3 details).

## Files

`web/basics.html` (copy), `web/basics.js` (illustration state; copy that changes with state), `web/basics.css` (tokens only). Navigation links were added to `welcome.html` (primary button and a "New to Lightning?" card), `foundations.html` (sidebar 00) and `index.html` (workspace link). Registered in `scripts/site_assets.py`; the static build writes `basics.html` with Failure Lab links rewritten to `sandbox.html`.

## Revision history

- October 28, 2026, first build (Hermes Agent). Scope approved by Nathaniel the same day.
  - Verification: unit suite passed on Python 3.14.4 and 3.12; Ruff and Prettier clean; `node --check`; `git diff --check`; temporary static build. `test_only_built_pages_carry_the_static_build_flag` was updated to expect `basics.html` and failed before the build change. Headless Chrome on the live preview server: every interaction path in all four parts was clicked through and its status text and numbers checked (for example 0.3 settle leaves Alice 39,990 / Router 60,010 and Router 40,000 / Bob 60,000, Router +10). No horizontal overflow at 1440 or 375 px. No console errors apart from the existing site-wide `favicon.ico` 404. The static build page also loads from `file://` with the static flag and no errors.
  - Not verified: Nathaniel's hands-on review, a learner test with a newcomer, a screen reader, a second browser engine, a full accessibility review, and practitioner review of the 0.4 operator and manager guidance.
  - Deferred: diagram animation beyond the bar-width transition; translations (copy is mostly in HTML, but status lines live in `basics.js`).
- October 28, 2026, revision from Nathaniel's first review.
  - Changes: primer renamed "Bitcoin background" and says no bitcoin is needed; 0.1 now opens with why an instant payments layer matters for Bitcoin; 0.2 explains what a channel is (2-of-2 multisig open, signed versions off-chain, old versions cancelled, penalty with a time lock) with signed-version cards, a cheat path and a quick question on lifetime volume; "blockchain" replaced by "Bitcoin" or "the Bitcoin blockchain". Accuracy note agreed with Nathaniel: the funding transaction is broadcast; only the later versions stay off-chain.
  - Deferred (Nathaniel, October 28): a bitcoin address vs Lightning invoice comparison, for a later part rather than Stage 0. Cover what each looks like (`bc1q`/`bc1p` vs BOLT11 `lnbc`, plus the regtest prefixes `bcrt1`/`lnbcrt` learners see in the labs), reuse (an address can be paid again but reuse hurts privacy; an invoice is single-use because it is tied to one payment hash), invoice expiry and amount, and a pointer to reusable options (BOLT12 offers, Lightning addresses). Ideas floated: annotated example strings and a "pay it again?" toggle.
  - Verification: headless Chrome clicked through the new 0.2 paths (five payments then cheat: version 1 broadcast and highlighted, Bob takes 100,000, three Bitcoin transactions; trivia reveal; focus moves to Start over). No overflow at 1440 or 375 px.
- December 21, 2026, accepted by Nathaniel; small code-review revision (Hermes Agent).
  - Changes: moved keyboard focus before disabling 0.1 Lightning buttons (`why-ln` / `why-ln-many`), removed unused `confirmed` state, updated 0.2 balance bar and amount labels (`Alice gets` / `Bob gets`) to show the actual closed/penalty split, and added a conceptual-only static test in `tests/test_static_site.py`.
  - Verification: 121 unit tests, Ruff, Prettier, `node --check`, `git diff --check`. Not re-verified in a live browser yet.
