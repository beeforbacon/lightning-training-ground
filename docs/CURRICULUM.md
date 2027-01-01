# Curriculum and product scope

This document defines what Lightning Training Ground teaches and builds: audience, learning stages, competencies, lesson contract, requirements, scope and the status of every activity.

How work is scoped, verified and accepted is in [PROCESS.md](PROCESS.md#the-lifecycle-same-for-every-kind). Accepting one checkpoint authorizes neither the next checkpoint nor the rest of the curriculum. Development stays private: release readiness does not authorize changing repository visibility, licensing or publishing a website; that is Nathaniel's separate decision (Step 10).

## Audience and product goal

**Lightning Training Ground** is the working name (selected October 22, 2026; it may change). **Failure Lab** names the troubleshooting section within it.

- **Goal (accepted October 22, 2026):** the best technical educational experience for Lightning node operators and managers. This is the ambition, not a claim of demonstrated quality.
- **Primary audience:** prospective and early-stage operators preparing to run LND or filling knowledge gaps, including people newly assigned to an operator or manager role who need to get up to speed on Lightning quickly; later, ongoing node management. Every lesson assumes the learner is preparing to run or manage a real node. Experienced operators, support teams, developers and maintainers are secondary. Anyone may explore.
- **Depth:** enough to make an operating decision, understand its consequences, recognize a problem and choose a useful next check. Protocol internals, cryptography, wire formats and source walkthroughs stay in optional references unless needed to explain the decision. Example: learners inspect a payment's fee budget, change it and understand the outcome; they need not implement onion routing. Simplify presentation while keeping mechanisms, units and uncertainty correct. Introduce terminology in the activity where it becomes useful.
- **Feel:** a fun, engaging, simple sandbox that builds intuition through exploration, not a textbook or standardized test.

### Confirmed principles

- Start with universal Lightning concepts; introduce LND settings, commands and behavior after the learner understands the mechanism.
- LND is the sole current implementation and the engine for real regtest labs. Behavior, commands and terminology must match the pinned release ([versions.json](../versions.json)). Other implementations are future work, not a compatibility claim.
- Failure Lab stays a core, named area inside the broader training ground.
- Keep the dark theme, restrained typography, teaching colors and direct labels.
- Invite experimentation in a clearly labeled practice environment.
- Interactivity and visual understanding are mandatory for every topic.
- Real disposable Bitcoin Core/LND regtest nodes are part of the lessons: explain observed consequences rather than animate a predetermined story. Exception: [Stage 0](#stage-0-lightning-basics) is conceptual and uses labeled illustrations instead of real nodes.
- Accounts and saved progress are later work. Define what useful progress means before choosing storage; no authentication, account storage, scoring or service dependency is part of the first lessons.
- The Support Inspector is a separate companion that consumes Failure Lab fixtures; it is not a prerequisite for the curriculum ([INSPECTOR.md](INSPECTOR.md)).

## Lesson contract

A topic is not complete with text alone. Every lesson has:

1. A visual scene of the actual concept: network, channel balance, payment flow, fee budget, invoice timeline, channel state or recovery process.
2. A meaningful learner-controlled action or variable.
3. A visible consequence clearly related to that action.
4. A short contextual explanation and an optional deeper evidence/technical view.
5. A reset, replay or comparison path to try a different approach.

Use a suggested beginner sequence without locking other topics. Prefer exploration, optional prediction and reflection to compulsory correct-answer gates; no grades, speed scores or accounts. Live actions are limited to explicitly supported lab operations; visitor-entered commands are never executed. The extended principles, lesson specification template and learner-test protocol are in [LESSON_DESIGN.md](LESSON_DESIGN.md#lesson-specification-fill-in-before-building).

## Learning stages

A curriculum map, not one checkpoint per stage: each stage is split into small, separately reviewed activities.

| Stage | Topic | What the learner sees | What the learner does | Real regtest connection |
| --- | --- | --- | --- | --- |
| 0 | Lightning basics (conceptual) | Labeled illustrations: on-chain vs Lightning payment, a channel as a shared balance, a payment locked across two hops, what Lightning node software is | Steps through each illustration and compares outcomes | None; see [Stage 0](#stage-0-lightning-basics) |
| 1 | Network foundations | Bitcoin backend, nodes, peer connections, channels and a payment path as distinct objects | Connect/disconnect peers and compare a connection with a funded channel | Inspect real owned node/peer/channel states; do not draw a channel merely because peers connect |
| 2 | Channels and where funds live | On-chain wallet balance, a funding transaction, pending/active channel state and each side's balance | Fund a test wallet, open a channel, mine confirmations and observe the transition | Capture funding, confirmations and LND channel states; introduce basic custody/backup awareness early |
| 3 | Sending, receiving and liquidity | Directional balance changes, inbound/outbound ability, reserves and constrained funds | Send in both directions, vary an amount, and try receiving before/after balances change | Verify sender/receiver agreement and exact amounts; integrate the existing outbound/reserve Failure Lab |
| 4 | Payment lifecycle | Invoice creation/expiry, route, attempt, temporarily committed funds where observable, settlement and rejection | Create/pay invoices, change timing and compare outcomes | Preserve actual persisted payment results versus pre-persistence rejection; reuse the expiry lab; do not invent an in-flight state |
| 5 | Fees and limits | Per-channel fee policy, total payment cost, fee-budget ceiling and separate on-chain fee rates | Change amount, payer fee limit or a supported policy and compare the outcome | Check actual LND request parameters, units and results; teach payer limits separately from the node's own forwarding policy |
| 6 | Peers, connectivity and paths | The same funded channel active/inactive; small networks with different reachable paths | Reconnect a peer, compare alternative paths and examine peer-selection trade-offs | Reuse the disconnect lab; verify any new live topology separately. Long-term peer quality may need clearly labeled illustrative data |
| 7 | Applying the concepts in LND | Familiar visual concepts alongside LND settings, commands and observed fields | Inspect sync/health, interpret history, change supported settings, and explore channel closure and recovery | Add isolated, verified lifecycle/credential/backup demonstrations incrementally; do not present untested restore procedures as working |
| 8 | Combined operator practice | A small practice node with a concrete sending/receiving goal and multiple relevant observations | Explore, choose evidence, try supported actions, diagnose a problem and verify a repair | Combine already validated mechanisms, with optional hints and a reliable reset |

Everyday operation and basic safety appear when first relevant, then get fuller LND-specific treatment in Stage 7. Optional routing specialization (forwarding policy, peer strategy, liquidity replenishment, cost/demand trade-offs) follows the common foundation; personal payment-node users need not complete it.

### Where Failure Lab fits

Keep a visible Failure Lab area with contextual links from foundation lessons. The three working experiments map to stages:

- Outbound reserve constraints → Stage 3.
- Expired invoice / rejected request → Stage 4.
- Disconnected peer → Stage 6.

Add fee-budget, intermediate-liquidity and credential incidents only after their healthy concepts and evidence contracts exist. A lesson may teach normal behavior, invite free experimentation and then deliberately break it; not every interaction needs to be a troubleshooting challenge.

### Noted for later: Lightning security training

Nathaniel flagged basic Lightning network security as an important topic for the
roadmap (October 23, 2026). Not scoped yet. Pieces already exist across the map:
competency rows 10, 12 and 13 (seed and backup, recovery drill, credentials), Stage 7,
and the planned TLS/auth Failure Lab incident. Scoping should decide whether these
become one visible security track and what else it needs.

### Stage 6 candidates

Recorded during the F1/C1 review; each needs its own checkpoint (details in [lessons/foundations.md](lessons/foundations.md)):

- **"Can Alice pay Bob?" route check.** First verify how `queryroutes` treats an inactive first hop on LND 0.21.4.
- **Optional production-like reconnect mode.** Must be chosen before Start, because reconnect backoff is fixed at LND startup, and needs its own recordings. First verify on 0.21.4 which side redials after a manual `disconnect` (the disconnecting node is believed, not verified, to drop the persistent-peer entry) and whether the peer knows a loopback address to dial.
- **"Router goes offline".** Stop/restart Router's LND; the better long-term version of the reconnect idea.

## Competency map

The yardstick for "is the curriculum adequate?". Every lesson names the competencies it serves; a competency with no lesson is a known gap, not an oversight.

Kinds: **C (concept)** understanding; **P (procedure)** a sequence practised as a drill; **J (judgment)** a decision under incomplete information. Audience: **Op** is the hands-on operator, **Mgr** the manager who owns cost and risk.

| # | The learner can… | Kind | Audience | Stage | Covered by |
| --- | --- | --- | --- | --- | --- |
| 0 | Explain why Lightning exists, what a channel is, how a payment can pass through a node you don't trust, and what Lightning node software does | C | Op, Mgr | 0 | Stage 0 (concept page) |
| 1 | Tell a peer connection, a channel and an active channel apart, and read each from a node | C | Op, Mgr | 1 | F1 |
| 2 | Say where funds live (on-chain wallet vs each side of a channel) and what opening and closing cost | C | Op, Mgr | 2 | — |
| 3 | Open a channel and follow it from funding to active, including confirmations | P | Op | 2 | — |
| 4 | Read outbound and inbound liquidity, including reserves, and predict whether a payment can be sent or received | J | Op | 3 | Failure Lab: outbound liquidity (partial) |
| 5 | Follow a payment's lifecycle and tell a rejected request, a failed payment and a pending one apart | C | Op | 4 | Failure Lab: expired invoice (partial) |
| 6 | Set a sending fee limit and a forwarding fee policy, and explain the cost to the business | J | Op, Mgr | 5 | — |
| 7 | Diagnose an inactive channel or disconnected peer and restore it | P | Op | 6 | F1 (state), Failure Lab: disconnected peer |
| 8 | Choose peers and compare paths without seeing remote balances | J | Op, Mgr | 6 | — |
| 9 | Check node health: sync, peers, channels, pending items | P | Op | 7 | — |
| 10 | Know what the seed and the static channel backup each restore, and what they don't | C | Op, Mgr | 7 | — |
| 11 | Choose cooperative vs force close, and understand timelocks and on-chain fees | C, J | Op, Mgr | 7 | — |
| 12 | Recover a node from seed and channel backup (as a drill) | P | Op | 7 | — |
| 13 | Protect credentials: macaroon scopes, TLS, RPC exposure | P, J | Op | 7 | — |
| 14 | Upgrade LND safely | P | Op | 7 | — |
| 15 | Decide what to monitor and when to act | J | Op, Mgr | 7 | — |
| 16 | Handle an incident end-to-end: notice, diagnose, repair, verify | P, J | Op | 8 | — |
| 17 | Estimate operating cost and risk, and know what to ask the operating team | J | Mgr | 5, 7 | — |

Procedures are taught as repeatable drills ([LESSON_DESIGN.md](LESSON_DESIGN.md)). Rows 10–14 carry the highest real-world risk; their lessons need practitioner review before publication.

## Evidence and execution modes

Live-local regtest is a core part of the product, not a future replacement for a mockup; build the visual interaction and live harness together for every mechanism we claim to demonstrate. The general evidence rules are in [PROCESS.md](PROCESS.md).

- **Recorded (no install):** replays verified recordings of real regtest runs and always says so. Nobody should have to install a node to discover what the project offers.
- **Live local:** waits for actual node observations before showing success or a changed balance.
- **Declared model:** some concepts (for example long-term peer reliability) need illustrative data; label the model and its assumptions, and never present a simulated branch as executed LND behavior. Record which controls are supported live and which verified operation each maps to.
- Show all lab-channel balances while explaining that real operators cannot normally see remote balances. Put source, time, units, version and limits in expandable details. Keep seeds, credentials and private node data out of recordings and exports.

## Activity and checkpoint status

The only place status is tracked in this document.

| Item | Status | Details |
| --- | --- | --- |
| Stage 0: Lightning basics | accepted (December 21, 2026) | [lessons/basics.md](lessons/basics.md) |
| F1: nodes, peer connections and channels (Stage 1) | accepted (December 21, 2026) | [lessons/foundations.md](lessons/foundations.md) |
| C1: commands behind foundations controls | accepted (December 21, 2026) | [lessons/foundations.md](lessons/foundations.md) |
| F1/C1 post-review revision | accepted (December 21, 2026) | [lessons/foundations.md](lessons/foundations.md) |
| Failure Lab: outbound liquidity | complete locally (Steps 4, 7, 8) | [lessons/outbound-liquidity.md](lessons/outbound-liquidity.md) |
| Failure Lab: disconnected peer | complete locally (Steps 5, 8) | [lessons/disconnected-peer.md](lessons/disconnected-peer.md) |
| Failure Lab: expired invoice | complete locally (Steps 5, 8) | [lessons/expired-invoice.md](lessons/expired-invoice.md) |
| Bonus round: reserve trivia (optional reading) | written, research checked October 19, 2026 | [lessons/bonus-reserve-trivia.md](lessons/bonus-reserve-trivia.md) |
| Failure Lab command visibility (C1 pattern) | not started | — |
| Stages 2–8 activities | planned, not implemented | [Learning stages](#learning-stages) |
| Stage 6 candidates | deferred | [Stage 6 candidates](#stage-6-candidates) |
| Competency map | draft, awaiting practitioner review | [Competency map](#competency-map) |
| Step 9: release readiness | pending | [Release gates](#release-gates-steps-910) |
| Step 10: review and publish | pending separate decision | [Release gates](#release-gates-steps-910) |
| Support Inspector I1–I3 | complete locally | [INSPECTOR.md](INSPECTOR.md) |
| Support Inspector I4 hands-on review | deferred to the web GUI | [INSPECTOR.md](INSPECTOR.md) |
| Accounts and saved progress | deferred | — |

## Stage 0: Lightning basics

**Purpose:** get operators, managers and people newly assigned to those roles up to speed on the bare basics of Lightning before Stage 1, always framed as preparation for running or managing a real node.

**Kind:** conceptual. No real nodes, commands or captured output. Graphics carry the teaching: as many diagrams as practical, with short text. Every diagram is labeled as an illustration, and principle 9 still applies: no illustration shows command output, node state or timing as observed.

**Terminology:** bare basics only, to avoid overwhelming newcomers. Say "Bitcoin" (or "the Bitcoin blockchain" when the ledger itself is meant), not a bare "blockchain" (Nathaniel, October 28, 2026). Each item introduces only the terms it needs; anything else waits for the stage where it becomes useful. Technical depth (scripts, timelocks, onion routing, gossip) comes in later stages.

| Item | Misconception it corrects | Illustration |
| --- | --- | --- |
| Bitcoin background (short primer, not a lesson; says no bitcoin is needed) | — | Bitcoin and sats, a transaction, a block and confirmations, an on-chain fee, keys and seed; links out for more |
| 0.1 Why Lightning exists | "Lightning is a separate coin" / "every Lightning payment is a blockchain transaction" | Why Bitcoin needs a payments layer (limited block space, waiting for confirmation, fees; Bitcoin stays easy to verify while Lightning carries everyday payments); then the same payment on-chain (waits for a block, pays a fee) and over a channel (settles without touching the chain); the trade-offs: opening a channel is on-chain, the node must stay online and have liquidity |
| 0.2 A channel is a shared balance | "Paying sends coins across the blockchain" / "paying changes the channel's size" | What a channel is in plain words (open: a 2-of-2 multisig recorded on Bitcoin; pay: new signed versions kept off-chain, old ones cancelled; close: latest split recorded); why an old version can't be used (time lock and penalty); one channel with fixed capacity whose split moves with each payment; only opening and closing touch the chain |
| 0.3 Paying through a node you don't trust | "The node in the middle holds my money, or could take it" | A two-hop payment locked until the receiver reveals a secret; settle vs cancel; the middle node gains only its fee. The name "HTLC" is given at the end |
| 0.4 What Lightning node software is | "A Lightning node is just a wallet app" | A Bitcoin node plus Lightning node software (LND as the example), peers and channels; it runs continuously and holds keys. The operator's three responsibilities (stay online, liquidity, keys and backups) each link to the stage that covers them, with the manager's cost and risk view |

**Out of scope:** teaching Bitcoin itself, real-node evidence or commands, protocol internals, channel opening/closing procedure, fee policy, custodial vs self-custody comparisons.

**Acceptance criteria (draft):** each item names its misconception and the few terms it introduces; every visual is labeled as an illustration and none shows real output or timing; each item links forward to the stage that goes deeper; every diagram has a text alternative and meets the baseline accessibility requirements ([LESSON_DESIGN.md](LESSON_DESIGN.md#baseline-requirements-for-every-lesson)); a learner test with a newcomer before the pattern is reused.

## Checkpoints F1 and C1

**F1 scope:** one exploratory activity on the prepared Alice–Router–Bob topology, in the existing visual style. The learner selects any node pair, connects or disconnects it, inspects node counts and channel state, and resets connections. Alice–Bob starts without a direct channel, so a new peer connection can be compared with the two funded channels. No channel-opening, payment, fee or recovery controls.

**F1 acceptance checks:** distinguish a peer connection from a funded channel visually and through an action; verify all supported configurations on real disposable LND nodes; keep channel identities, capacities and balances unchanged; label recorded replay versus live execution; recover observations after refresh; verify reset and owned-resource cleanup; review desktop interaction and keyboard access (narrow screens: usable, not optimized).

**C1 scope** (command visibility approved for both live and recorded modes): show command previews, actual captured invocations/results, selected-output limits and replay status for the foundations connection, reset and inspection controls, with explicit setup/shutdown explanations. No terminal or arbitrary commands. The post-review revision adds recovery after failures, check-pass labels, GetInfo summaries and consistent recorded commands.

## Build order

See the separate [Playground development plan](#playground-development-plan) for free-form local practice.

1. Agree the learning map, lesson contract and a bounded first foundations lesson, without broadly rebuilding the site to express the plan.
2. Build one complete universal-concept loop on real LND regtest: visual state, meaningful controls, consequences and reset (F1/C1).
3. Observe a prospective operator using it; improve the interaction before copying the pattern into the remaining foundations lessons (Stages 1–3).
4. Integrate the existing Failure Lab activities and extend payment, fee and peer lessons (Stages 4–6) with consistent vocabulary.
5. Add deeper LND operation/recovery activities and combined practice (Stages 7–8).
6. Apply release-readiness checks to a clearly stated lesson subset, then make the separate publication/licensing/visibility decision.

There is no calendar promise and no need to build the whole curriculum before releasing a useful, honestly scoped subset. The first release's lesson subset must be agreed; do not advertise complete operator readiness from three scenarios.

**Teaching review:** observe whether a learner can explain what changed, find the next useful action and apply the idea in a related situation. Record the actual sample size and points of confusion. Do not infer teaching effectiveness from an animation, a quiz score or the author's familiarity; passing software tests does not show that a lesson teaches well.

### Playground development plan

**Planning only — no implementation approved.** This is a parallel practice track for OT-11, not a prerequisite for the guided lessons. A learner should be able to build a disposable network, select a node, inspect it visually or by typing `lncli`, change one condition and verify the result from both ends.

**Boundary:** Keep the existing [browser sketch](../CONTRIBUTING.md#playground) usable offline and on GitHub Pages. Its undirected links and cost points are illustrations, never evidence of channels, liquidity or LND fees. Real execution would require an explicit **Start local regtest** action on the learner’s machine. Show a deployment preview and validate it before starting anything. Never deploy on page load, import, selection or refresh. Reuse the existing pinned toolchain and [design guide](LESSON_DESIGN.md#command-center-design-guide-for-contributors-and-agents).

| Checkpoint | Scope | Evidence required before acceptance |
| --- | --- | --- |
| P1 · Local lifecycle | Start with a prepared Alice–Router–Bob network. One owned session shared exclusively with the other labs. Specify resource limits, idle timeout, stop and reset. | Fresh start → refresh → stop → restart. Verify pin and network checks, isolation, released ports and owned-process cleanup, including partial startup failure. Block restart if cleanup is uncertain. |
| P2 · Node inspector | Select a node to see identity, sync, wallet, peers, active/pending channels and last observation. Separate that node’s view from lab-wide information. | Compare each panel with its node’s actual results. Switching nodes during a request must not relabel late results. Show stale/unavailable data explicitly. |
| P3 · Read-only console | Select node → Terminal → type a supported command. First candidates: `lncli getinfo`, `walletbalance`, `listpeers`, `listchannels`, `pendingchannels`, `feereport`. Offer help, completion and sanitized session history. | Verify supported forms against pinned `lncli`. Compare output with inspector and direct lab observations. Reject unsupported input before execution. No writes or automatic retries of mutations. |
| P4 · Network builder | Turn a bounded sketch into a deployment plan. Add named nodes, connect peers, fund wallets, mine blocks, open and cooperatively close channels. Specify capacity and initial allocation separately from connectivity. | Build two distinct topologies from scratch. Confirm funding, pending → active, disconnect vs close, balance accounting and teardown. Reject out-of-bounds plans without starting nodes. |
| P5 · Routing and payments | Configure directional base fees and ppm, create lab invoices and pay between owned nodes. Expose mutations through controls first; enable individual typed equivalents only after separate review. | Verify the intended direction and policy propagation. Compare actual route, amount and fee with sender history and receiver settlement. Include a failure and ambiguous timeout; never resend to resolve uncertainty. |
| P6 · Linked map and console | Both input methods use the same validated action and refresh path. Show command previews, actual results and changed fields. Keep drag, pan and zoom visual only. | Compare equivalent actions from both interfaces on fresh runs. Only animate observed changes and confirmed routes; no invented failing hop. Check reduced motion, keyboard, narrow screens and rapid node switching. |

**Console contract:** A command-shaped input, never an OS shell or unrestricted `lncli` passthrough. The server binds the pinned binary, session, node, regtest network and credentials. Accept only explicitly supported verbs, flags and typed values. No user-supplied endpoints, paths, credentials, external peers or wallets. Keep execution loopback-only, with request protections, bounded output and redaction. Require explicit target, impact preview, confirmation and duplicate protection for mutations. No secrets in browser history, screenshots, logs or exports.

**Later, not in P1–P6:** individual node restarts and fault drills, larger network limits, shareable topology recipes without wallets or credentials, and a recorded console tutorial. No hosted execution or real funds.

**Decision gate:** Before P1, agree the resource budget, cleanup policy and first topology. Before P3, approve the command list and rejection tests. Before each write capability, approve its safety and verification criteria. Each checkpoint needs its own scope agreement, [process checks](PROCESS.md) and explicit maintainer acceptance. No implementation is implied by this plan.

## Delivery history: Steps 1–8

Steps 1–8 built the working three-scenario Failure Lab (recorded and live-local).

| Step | Result | Evidence |
| --- | --- | --- |
| 1. Inspect development environment | Factual inventory of the Ubuntu dev PC and prerequisites; no system services or nodes changed | [SETUP.md](SETUP.md) |
| 2. Choose an isolated test stack | Standalone LND 0.21.4-beta with Bitcoin Core 31.1 passed startup/shutdown and authentication checks on Ubuntu; no LiT integration | [step-2-stack-check.json](verification/step-2-stack-check.json), [MAINTENANCE.md](MAINTENANCE.md) |
| 3. Successful payment baseline | Two fresh Alice → Router → Bob runs each paid 10,000 sat, verified sender history and receiver settlement, and cleaned up | [step-3-baseline.json](verification/step-3-baseline.json) |
| 4. Outbound-liquidity exercise | Two fresh complete runs: reserve-constrained failure, balance repair, fresh-invoice settlement, teardown/rebuild; guided/exercise views, hints, diagnosis feedback | [step-4-outbound-liquidity.json](verification/step-4-outbound-liquidity.json) |
| 5. Disconnected-peer and expired-invoice exercises | Two fresh complete runs each; disconnection reports the pinned INSUFFICIENT_BALANCE reason with unchanged stored balance; expiry is a pre-persistence RPC rejection with no payment enum | [step-5-results.md](verification/step-5-results.md) |
| 6. Reliability and diagnostic evidence handoff | 66 tests, eight accepted fresh lifecycle runs, read-only/restricted-permission and TLS checks, 14 observer fixtures with separate expected labels; two failed attempts exposed exporter defects, since fixed | [step-6-results.md](verification/step-6-results.md) |
| 7. Shared web dashboard | Outbound-liquidity dashboard with recorded/live adapters; 72 tests and one complete GUI-controlled live lifecycle | [step-7-live.json](verification/step-7-live.json) |
| 8. Three-scenario website | All three scenarios recorded/live, catalog, prediction/transfer prompts, static build with deployment/rollback instructions; 77 tests, three fresh HTTP-controlled lifecycles, one browser-controlled live expiry run, three static walkthroughs without a backend | [step-8-results.md](verification/step-8-results.md) |
| Inspector I1–I3 (sibling `02-lnd-support-inspector`) | Reports, scoped read-only HTTPS REST collection, joint validation against all three failures and after repair; six fresh runs, 28 collections, 56 Inspector and 66 lab tests | [inspector-i3-results.md](verification/inspector-i3-results.md) |

The pinned release gives the same INSUFFICIENT_BALANCE enum for outbound liquidity and disconnected peer through different mechanisms; expiry fails before a payment record exists. Those distinctions feed the Inspector's evidence model, not an accuracy claim.

## Release gates (Steps 9–10)

These apply to whatever lesson subset is chosen for release.

**Step 9, release readiness:** visual polish, accessibility, two-browser-engine checks, clean installation, independent learner review and independent public-demo-style and local walkthroughs. Prepare screenshots, video, case study, tagged release, support policy and contribution/security documents appropriate to current visibility. Checks: all [UI acceptance criteria](LESSON_DESIGN.md#ui-acceptance-criteria) except actual publication, plus the [maintenance release gate](MAINTENANCE.md#release-gate). Record publication-only checks separately. Exit: a reviewable private release candidate with test results and known limitations; license and public policies reviewed before any open-source launch.

**Step 10, review and publish:** Nathaniel decides repository visibility, licensing, website launch and hosting costs. If authorized, publish the reviewed artifacts, verify the public URL in a fresh browser and source/bundle agreement, and document rollback. Exit: the authorized launch is verified, or the release stays private by choice.

**Definition of done** (for any release):

- Narrow scope works from documented clean setup; another person can reproduce the main workflow.
- Actual versions and compatibility limits are recorded.
- Important success and failure paths are verified.
- No secrets or private operational data are published.
- The demo shows the released behavior; the case study separates observations, assumptions and results.
- Remaining limitations are explicit.

## Scope

**Core lab:** a local regtest topology with a successful baseline payment and three independently selectable failure scenarios (disconnected peer, insufficient sender outbound liquidity, expired invoice), each with diagnosis, repair and reset.

**Finished release:** a polished public interactive recorded demo and a downloadable live regtest lab sharing one web dashboard, with all three scenarios in both. A CLI-only preview is an intermediate milestone; hosted per-visitor live sessions are optional later work.

**Success:** a second person starts from a clean checkout, reproduces each published scenario, explains the evidence, applies the fix and restores the baseline without touching a real wallet.

**Out of scope:** mainnet fault injection; arbitrary public-network routing failures; high-availability infrastructure; production recovery tooling; protocol changes; claiming a local topology represents all Lightning routing behavior; terminal access or arbitrary command execution (only command visibility is approved).

### Mainnet validation and optional later work

Development uses test or synthetic data; mainnet scope depends on the specific claim being evaluated. Real (mainnet) nodes never receive lab actions ([SETUP.md](SETUP.md)). Optional mainnet observation and hosted live sessions never block the local release.

- **Mainnet incident research:** only after the three lab scenarios are verified; observe natural incidents through scoped read-only access and reproduce mechanisms in regtest. No mainnet fault injection. A lack of incidents does not block release.
- **Hosted live visitor sandbox:** isolate temporary sessions, cap resources/concurrency/cost, verify cleanup and abuse controls, and establish operating ownership before deployment.
- **Extra scenarios:** intermediate bottlenecks, fees, TLS/authentication and version comparisons after the first release scope is complete.
- **Upstream maintenance:** version pins, candidate testing and coordinated updates follow [MAINTENANCE.md](MAINTENANCE.md) and [PROCESS.md](PROCESS.md#lnd-and-bitcoin-core-update-ingestion). Suspected LND defects follow [PROCESS.md](PROCESS.md#suspected-lnd-bugs).

## Requirements

All requirements describe intended behavior; verify API semantics and version support before implementing. Follow [SETUP.md](SETUP.md) for environment and access rules. Public artifacts use only test or synthetic data.

### Failure Lab functional requirements

- **FL-01:** Create a small isolated network with a funded baseline and a successful payment.
- **FL-02:** Select a named scenario; verify its preconditions before changing state.
- **FL-03:** Capture the intended failure and relevant evidence, with software versions.
- **FL-04:** Offer guided and answer-hidden exercise modes using the same fixtures.
- **FL-05:** Provide repair steps and prove a new payment succeeds after repair.
- **FL-06:** Reset safely within explicitly identified project resources.
- **FL-07:** After the first release, add authentication/TLS and insufficient-intermediate-liquidity scenarios.

| Scenario | Controlled cause | Evidence and limits | Repair |
| --- | --- | --- | --- |
| Peer unavailable | Disconnect the only usable peer in a constrained topology | Peer status and route/payment evidence; public networks may offer other routes | Reconnect and verify channel activity before retry |
| Sender lacks spendable outbound | Move sender balance so the amount exceeds available local spendable capacity | Compare amount, reserve constraints, pending HTLCs and channel state; raw local balance is insufficient | Restore test balance with a deliberate lab payment or rebuild |
| Invoice expired | Generate a short-lived invoice and wait beyond its expiry | Invoice creation time, expiry, clock and payment error; no single universal error string | Issue and pay a fresh invoice |
| TLS/auth failure (later) | Wrong test certificate or insufficient test macaroon | Connection/auth failure before payment; distinguish identity from permission failures | Correct trust or scoped credentials |
| Intermediate bottleneck (later) | Constrain the only path's intermediate balance | Known lab ground truth plus local evidence; remote balance is not generally public | Restore intermediate liquidity |

**Acceptance data:** every exercise stores scenario ID, version manifest, setup preconditions, expected observation, actual observation, repair result and reset result. Assert semantic behavior, not exact error text, because traces vary by release. All amounts use explicit sat/msat units. Time-dependent exercises use controlled clocks where feasible and bounded waits otherwise. A wrong network or a configured production datadir stops the harness before any mutation.

### Finished-product requirements

- **FL-08:** Public static interactive demo of all three scenarios with no installation, accounts, credentials or payments.
- **FL-09:** Shared local web dashboard running real isolated regtest scenarios through the harness.
- **FL-10:** Persistent recorded/live labels, provenance, topology, evidence inspection, guided/exercise modes, diagnosis, repair, verification and reset.
- **FL-11:** Accessible, responsive presentation with useful loading/error/partial-result states; serialize conflicting actions and recover operation state across refresh.
- **FL-12:** Meet every [UI acceptance criterion](LESSON_DESIGN.md#ui-acceptance-criteria).
- **FL-13:** Complete the licensing, contributor, security and release gates in [MAINTENANCE.md](MAINTENANCE.md#open-source-licensing-and-release).
- **FL-14:** Keep exact version pins and a tested compatibility record; promote upstream releases only after isolated regression checks, updating affected recordings and docs with accurate provenance ([MAINTENANCE.md](MAINTENANCE.md)).
- **FL-15:** Deliver a workshop with plain-language reasoning beside sourced LND results, progressive hints, meaningful diagnosis/repair choices, feedback, before/after verification and transfer questions; distinguish implemented recorded views from future live interaction ([LESSON_DESIGN.md](LESSON_DESIGN.md)).
- **FL-16:** Supply sanitized, versioned observer-input fixtures for the Support Inspector, with privileged lab ground truth stored separately; include missing, stale, ambiguous and combined-condition cases when validating diagnostic rules. Numerical causal probabilities need a separately calibrated model and evaluation; an LND routing-success estimate is not a root-cause probability ([INSPECTOR.md](INSPECTOR.md)).

### Operator training requirements

- **OT-01:** Primarily serve prospective and early-stage operators; teach universal Lightning concepts before LND-specific operations. LND is the sole current execution implementation.
- **OT-02:** Keep Failure Lab as a core area within the broader training ground.
- **OT-03:** Every topic has a visual representation, meaningful learner interaction, observable consequence and reset/comparison; text alone is not a lesson.
- **OT-04:** Real disposable LND/Bitcoin Core regtest nodes are a core capability; clearly distinguish live observations, verified recordings and declared models.
- **OT-05:** Prefer exploration and optional reflection to grades, speed scores or compulsory correct-answer gates; keep live actions explicitly supported and scoped.
- **OT-06:** Validate lessons with target learners; keep existing release, evidence, privacy and isolation requirements.
- **OT-07:** Aim for the best technical educational experience for operators and managers, starting with a beginner path; choose depth by its value to an operating decision and keep deeper protocol internals optional but accurate.
- **OT-08:** Deliver small checkpoints with agreed scope and acceptance criteria, each accepted explicitly by Nathaniel before the next ([PROCESS.md](PROCESS.md#the-lifecycle-same-for-every-kind)).
- **OT-09:** Maintain the [reference library](#reference-library); verify version-specific lesson behavior against the pinned stack and actual observations ([claims register](MAINTENANCE.md#version-specific-lesson-claims)).
- **OT-10:** Keep the established dark visual design and invite free exploration with contextual feedback. Logins and saved progress are deferred.
- **OT-11:** Connect interactive actions to their commands and observed results, distinguishing live invocations, recorded templates, selected output fields and lifecycle operations. C1 covers foundations only; terminal access and Failure Lab adoption are later checkpoints.

## Reference library

Nathaniel supplied the [Lightning](https://github.com/lightning) and [Mastering the Lightning Network](https://github.com/lnbook) organizations as starting points.

- [Mastering the Lightning Network](https://github.com/lnbook/lnbook): conceptual background; select material relevant to operator decisions.
- [Lightning specifications (BOLTs)](https://github.com/lightning/bolts): primary reference for protocol mechanisms and exactness; deeper sections optional.
- [Lightning Labs documentation](https://docs.lightning.engineering/): LND setup, liquidity and operational guidance.
- [Polar](https://github.com/jamaljsr/polar) (supplied by Nathaniel): reference for visual local-network exploration, node selection and actions placed beside network state. Not a runtime dependency; its developer tooling is not our scope; no Polar code or assets are copied. Keep operator learning goals central.
- [LND repository](https://github.com/lightningnetwork/lnd): version-specific behavior, release context and RPC/CLI documentation for the pinned release.

References support our own concise explanations; the curriculum is not a reading list and does not copy source material wholesale. Distinguish universal protocol concepts from LND-specific behavior. A book or specification is not evidence that a lab action ran: check behavior against the pinned LND version and regtest observations.

Operational starting points (consulted October 22, 2026):

- [Managing liquidity](https://docs.lightning.engineering/the-lightning-network/liquidity/manage-liquidity)
- [Sending payments](https://docs.lightning.engineering/lightning-network-tools/lnd/payments)
- [Channel fees](https://docs.lightning.engineering/lightning-network-tools/lnd/channel-fees)
- [Identifying peers](https://docs.lightning.engineering/the-lightning-network/the-gossip-network/identify-good-peers)
- [Securing an LND node](https://docs.lightning.engineering/lightning-network-tools/lnd/secure-your-lightning-network-node)
- [Recovery planning](https://docs.lightning.engineering/lightning-network-tools/lnd/recovery-planning-for-failure)
