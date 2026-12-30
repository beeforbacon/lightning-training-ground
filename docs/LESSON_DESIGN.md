# Lesson design

This document defines how a lesson in Lightning Training Ground should look, feel and behave.

What the curriculum covers, the lesson contract and requirements OT-01 to OT-11 are in [CURRICULUM.md](CURRICULUM.md#lesson-contract); this document extends them and does not replace them. How a lesson moves from idea to acceptance is in [PROCESS.md](PROCESS.md#the-lifecycle-same-for-every-kind). Principles 1–13 are a draft pending Nathaniel's acceptance. Nothing here authorizes new implementation work.

## Audience and direction

- **Who:** new and early-stage Lightning node operators, including people preparing to run their first node and existing operators filling gaps. Managers get the operating cost/risk view (principle 7).
- **Goal:** fun, engaging, educational and simple. Exploratory, not a standardized test. Technical depth stays relevant to operating decisions; deeper protocol internals are optional.
- **Every topic** needs a visual representation, a meaningful learner interaction and an observable consequence. Text alone is not enough. Real disposable regtest nodes are a core capability.
- **Universal concepts first**, then concrete LND behavior, commands, settings and evidence on the pinned version. Label version-specific behavior. Execution targets LND only; no generic multi-implementation adapter or cross-implementation curriculum is in scope.
- Invite free exploration. Defer logins and saved progress. Deliver small, tested GUI checkpoints and wait for explicit acceptance before expanding.

## The axiom

> Every lesson is an experiment on a real node: the learner predicts, acts, sees
> real evidence, and connects it to what they would do on their own node.

Exception: [Stage 0](CURRICULUM.md#stage-0-lightning-basics) is conceptual and uses labeled illustrations instead of real nodes.

Use it as the test for any proposed lesson, screen or sentence. If something does not serve one of those four verbs (predict, act, see, transfer), it is a candidate for removal or for the optional deeper layer.

## Principles

Principles 1–9 are ordered by expected impact for concept lessons. Principles 10–13 add what procedure (drill) and judgment lessons need. Each has a check a reviewer can apply.

1. **One misconception per lesson.** Name the wrong belief the lesson exists to correct, such as "a peer connection is a channel".
   *Check:* the misconception is written in the lesson spec before any UI is designed, and the main action makes it visibly false.
2. **Show first, explain on demand.** The visual change carries the lesson. The text names what just happened in at most two short sentences. Depth, caveats and provenance go behind one click.
   *Check:* the visible text that changes after an action is two sentences or fewer. Caveats that matter for correctness still appear on the main surface, compressed.
3. **Make time and process visible.** Real nodes take steps: a request is accepted, the nodes have not yet agreed, then they converge. Show that sequence; do not jump straight to the end state. Real LND steps are often sub-second (F1 connection changes took 0.24–0.64 s from first to last call), so a replay may be slowed. Label it as slowed and show the real elapsed time.
   *Check:* any animation is driven by recorded timestamps, or labeled illustrative. No step is invented.
4. **Commands and visuals point at each other.** The diagram and the commands behind it are linked in both directions. Selecting a wire or node reveals the commands that touched it; selecting a command highlights what it touched.
   *Check:* from any captured command, a learner can find its node in one interaction, and the reverse.
5. **Optional prediction before consequence.** Before a meaningful action, offer a one-line prompt ("What happens to the channel?") with a visible skip. No score, no gate, no stored answer.
   *Check:* the prompt can be dismissed in one click, and the action works without answering it.
6. **Missions, not grades.** Offer goal-shaped challenges framed as operator situations, e.g. "Leave Alice with a funded channel but no active one." Professionals respond to realistic stakes and control, not badges, points or streaks.
   *Check:* no scoring, ranking or completion pressure. Each mission is optional and resettable.
7. **End with "On your node".** Each lesson ends with what transfers to a real node: the command to run, the field to watch, what normal looks like and when to worry, as a compact card the learner could keep. Managers get the equivalent: the cost or risk involved and the questions to ask the operating team.
   *Check:* every command on the card was verified on the pinned LND version and is in the [claims register](MAINTENANCE.md#version-specific-lesson-claims). A threshold or rule of thumb is labeled as guidance, not LND behavior, and is reviewed by a practitioner.
8. **Universal concept, implementation layer.** The visual concept (peer, channel, liquidity, route) is implementation-neutral. LND commands, field names and defaults live in a clearly separate layer, so lessons stay reusable if Core Lightning or LDK support is ever contributed.
   *Check:* the diagram and its main explanation make sense without the LND layer open.
9. **Fidelity is the product.** Never show an unobserved output, state or timing as real. Recordings come from capture scripts anyone can re-run, and declared models are labeled (OT-04). This promise separates the project from an animation, and contributors will be tempted to bend it for convenience.
   *Check:* every recorded artifact names its capture script, versions and run; the build rejects incomplete evidence.
10. **Drill procedures.** Recovery, force-close handling, credential rotation and upgrades are procedures done under pressure, not concepts. Teach them as a repeatable sequence on a disposable node, where a mistake is safe and the cost on mainnet is stated.
    *Check:* the drill can be repeated from a clean reset, and each step's observable result is shown.
11. **Compress time honestly.** Confirmations, timelocks and fee-market changes are slow. On regtest the learner compresses time by an explicit action such as "mine 6 blocks"; the page shows the real-world equivalent ("≈ 1 hour on mainnet"), and nothing happens off-screen.
    *Check:* no state jumps forward without a visible, labeled cause.
12. **Decide with what an operator can actually see.** Real operators cannot see remote balances, and routing success is uncertain. The lab may show all balances for teaching, but judgment lessons make clear what is hidden from a real operator. Any modeled network beyond our three real nodes is labeled as a model.
    *Check:* every judgment (J) lesson states what the operator would *not* know.
13. **Verified task completion, not grades.** A learner can show competence by completing a task the real node confirms (the channel is active again, the node recovered, the payment settled). No scores, rankings or timers; it stays optional.
    *Check:* "done" is decided by observed node state, never by an answer key.

## Baseline requirements for every lesson

- **Accessibility:** every action works from the keyboard, with visible focus and semantic controls; state is never conveyed by color or animation alone (text labels as well); learner-facing text is at least 9 px at desktop widths; live updates are announced to screen readers; diagrams have text alternatives; reduced motion is respected; contrast is checked; desktop is the primary target (decided by Nathaniel, October 22, 2026), and narrow screens must stay usable without horizontal overflow but are not optimized; checked in two browser engines before release.
- **Privacy:** no credentials, seeds, macaroons, full invoices, preimages, raw private logs or raw node identities in recordings, technical panels or tracked files.
- **Process:** each lesson goes through the [lifecycle](PROCESS.md#the-lifecycle-same-for-every-kind) and names its [competencies](CURRICULUM.md#competency-map).

## Visual and interaction system

- **Dark mode**, consistent typography and spacing, clear hierarchy, readable evidence and one prominent next action.
- **Fonts:** a restrained font with personality. Ubuntu (display, "Lab Display") and Ubuntu Sans ("Lab Sans") are bundled in `web/fonts/` with their license; Ubuntu Mono for code. No third-party font requests.
- **Semantic teaching colors**, always paired with a text label or legend:

  | Surface | Color meanings |
  | --- | --- |
  | Failure Lab | cyan = channel balance; striped amber = reserve; violet = payment amount; coral = failure; mint = verified success |
  | F1 network map | dotted neutral ink = peer connection; solid cyan = active funded channel; dashed amber = inactive funded channel |

  A proportional balance diagram shows reserve, remaining balance and requested payment on the same scale.
- **Direct labels and plain titles.** No promotional slogans. Technical detail (RPC evidence, provenance) goes behind expandable views.
- **States:** represent loading, empty, pending, successful, failed, timed-out, disconnected and partial-data states, each with a useful next step. Disable conflicting operations. Preserve live operation state across refresh without automatically repeating mutations.
- Measure performance before publishing any timing claim. Evaluate usability in the actual GUI, not in documents.

### Command Center design guide for contributors and agents

Start with the task the learner should complete. For a worked example, open **Foundations**, choose Alice ↔ Router, disconnect, then reconnect. On a phone, use the link to jump to the controls. Compare with **Failure Lab → Outbound liquidity** for a payment rather than a connection change.

**Reuse before adding.**

- Use the shared `.console-head` and `.wordmark` from `web/foundations.html`. Keep the home link, link order and `aria-current="page"`. Use relative links so both the local dashboard and the static subpath work. Keep the selected lesson separate from the recorded/live switch.
- Start a lesson with one question or task. Put the network or illustration first, with its controls beside it on wide screens. Stack on narrow screens, preserve reading order and provide a keyboard-accessible jump to distant controls. Keep live stop, recovery and mode information visible. Use a native `details` for secondary evidence.
- Reuse `web/shared/tokens.css` and `web/style.css`. Use `--paper` for the canvas, `--console` for control surfaces, `--grid-lines` only behind diagrams, `--surface-radius` for panels, and the shared font scale. Use amber for the primary action. Keep the evidence palette above; a node light alone is never a channel or payment status.
- A `.rack` is decorative: three empty `i` layers and a `b` initial inside an `aria-hidden` span. Keep a visible name outside it. Interactive nodes use a real button with an accessible action name and a visible selected/focus state. Do not attach events to the artwork. Keep the channel and peer paths independent. If a peer disconnects, remove its peer path, not its funded channel.

In [Playground](../CONTRIBUTING.md#playground), cyan links, dashed interruptions and violet path highlights describe the editable sketch only. Never present graph reachability as proof of liquidity or settlement.

**Motion explains a change.** Never delay an action, focus move or announcement for an animation. No ambient loops, invented progress, or data fetched just for decoration. Use CSS `prefers-reduced-motion` and guard scripted animations too. The still frame must communicate the same result.

| Observed event | Visual response | Do not imply |
| --- | --- | --- |
| A peer returns | Briefly highlight the dotted wire after confirmation | Channel creation, or a new event on every poll |
| A funded channel becomes inactive | Keep capacity visible; use dashed amber and the inactive label | Channel closure or lost funds |
| A payment succeeds and the receiver settles | One violet pulse per recorded hop in route order, about 320 ms per hop. Router → Alice is a reverse transfer. | Measured latency, or settlement from sender status alone |
| Payment fails or the invoice is rejected before submission to the route | Brief coral cue at the sender, no traveling pulse. Keep the recorded error and explanation. | An unobserved failing hop or a stored payment for a rejected invoice |
| Balances change | Interpolate proportional widths for about 300 ms. Set labels to the final values immediately. | Intermediate values were observed on nodes |

**Before submitting:** test the same recorded state at 390, 768, 1024, 1280 and 1440 px. Check keyboard focus, selected state, diagram overlap, reduced motion, fast consecutive actions and recovery. Confirm the static build makes no live API requests. For live behavior changes, follow [PROCESS.md](PROCESS.md); report untested paths. Attach matched screenshots and follow the [UI PR checklist](../CONTRIBUTING.md#ui-and-ux-changes).

## Recorded vs live presentation

The finished product is a polished public website plus a downloadable live regtest lab that use the same web dashboard. A CLI-only release is an intermediate preview.

| Experience | Visitor actions | Execution |
| --- | --- | --- |
| Public browser demo | Choose an exercise, inspect evidence, choose diagnosis and repair, reveal explanations, replay/reset | Static site with sanitized recordings of verified regtest runs; no installation, account, wallet or payment |
| Local live lab | Start the baseline, induce a failure, inspect current evidence, apply an approved repair, verify payment, reset | Local backend and disposable Bitcoin Core/LND nodes |
| Optional hosted live sandbox | Run a real exercise in a temporary visitor environment | Later, separate milestone: session isolation, quotas, cleanup, monitoring, agreed cost ceiling; not required for the first release |

Fidelity rules:

- Always display "Recorded regtest demo" or "Live local regtest". A recording must never imply that a payment or RPC ran for the visitor.
- Live mode preserves real failures and partial results and never shows success unless verified. Show which project resources reset removes and which evidence is retained.
- Distinguish known lab ground truth from what a particular node can observe. An omniscient topology view must not imply that operators can inspect arbitrary remote channel balances.
- Label synthetic illustrations and curated wrong-answer explanations separately from executed evidence.
- Animate payment paths and balance changes only when supported by observed evidence, with equivalent text.

Journeys and screens:

- **Public journey:** landing → scenario selection → successful baseline → failure evidence → diagnosis/repair choice → feedback → recorded verification → reset or next exercise.
- **Local journey:** prerequisites/startup → dependency and network checks → baseline payment → selected failure → actual observations → repair → payment verification → reset/shutdown.
- **Screens:** landing (problem, audience, preview, "Try browser demo", "Run live locally", source, limitations); scenario catalog (learning objectives, guided/exercise choice); exercise workspace (mode/network badge, phase, Alice → Router → Bob topology, primary action, progress, evidence inspector); evidence (peer/channel state, payment attempts, invoice timing, spendable-capacity constraints, timestamps, source node, explicit sat/msat units, expandable details); diagnosis/repair (choices, hints, evidence-linked explanations, limits of inference, approved repairs); results (before/after, verification outcome, sanitized report export, reset, next exercise); setup/help (prerequisites, startup/shutdown/reset, troubleshooting, version manifest, recording provenance, limitations).

## Web architecture contract

- One frontend with a recorded-demo adapter and a live-local adapter sharing scenario IDs, presentation models and explanations.
- The public adapter reads versioned static bundles. The local adapter calls a loopback backend that invokes the scenario harness.
- Credentials stay on the backend. Restrict origins, protect state-changing requests, and expose only enumerated lab actions. Never accept arbitrary commands or caller-selected RPC targets.
- Long operations get IDs and status polling; conflicting actions are serialized per lab; timeouts are bounded.
- Public bundles are captured from verified disposable runs, sanitized and reviewed, and carry software versions, producing revision, timestamps and evidence provenance. Validate bundle compatibility, and compare displayed values and outcomes against the source reports before publication.
- Framework, host, domain and final visual direction are implementation decisions. A working public URL is required; a custom domain is optional. Document build, deployment and rollback. No provider, charge or delivery date is assumed.

## Failure Lab teaching rules

Failure Lab is the break-and-repair area. It must help a learner make and explain a decision, not watch a scripted failure or read an error dump. Diagnosis questions are optional reflection, not a compulsory exam gate; keep the live action allowlist and verified outcomes. Lessons: [outbound liquidity](lessons/outbound-liquidity.md), [disconnected peer](lessons/disconnected-peer.md), [expired invoice](lessons/expired-invoice.md).

**Learning loop**

1. **Encounter:** a short operator story with a payment goal and a symptom; the opening text does not reveal the diagnosis.
2. **Predict:** what should happen before the payment attempt (optional, per principle 5).
3. **Investigate:** topology, node perspective, balances/constraints, payment status, invoice timing and missing evidence, with technical detail exposed progressively.
4. **Diagnose:** plausible alternatives or a written explanation. Feedback names the observation that supports or contradicts the choice; explain why a plausible wrong answer fails rather than only saying "incorrect".
5. **Choose a repair:** explain what it changes and ask for a predicted result. Live controls run only the enumerated disposable-lab actions.
6. **Verify:** compare before/after evidence, sender and receiver outcomes, and any unresolved ambiguity. A green animation alone does not establish success.
7. **Transfer:** one related question, a concise takeaway, reset/replay and the next exercise.

Show a visible phase (baseline, failure, investigation, repair, verification, reset). Hints come one at a time; learners can reveal the explanation, replay and retry with no penalty for taking time. Guided mode explains each step; exercise mode withholds answers until requested or submitted. No scores that reward guessing or speed.

**Explain errors at the right layer.** Put a plain-language summary beside an expandable, sanitized technical result with source RPC and observation time. Distinguish transport/authentication errors, LND payment failure reasons and invoice state. Never invent a gRPC/HTTP error code when the evidence is a terminal payment result. An enum alone is not a diagnosis: the outbound-liquidity lesson connects `FAILED` / `FAILURE_REASON_INSUFFICIENT_BALANCE` (from `Lightning.ListPayments`) to Alice's balance and reserve evidence and the successful repair.

**Evidence and uncertainty.** For every claim show what was observed, what was inferred and what the controlled lab knows. Missing evidence stays unknown. A reserve-only upper bound below the principal rules out sending that amount; a bound above it does not guarantee a usable route. Teach the difference between an observed constraint, a plausible explanation and a calibrated probability; never turn a qualitative ranking into decorative percentages. Use the lessons' contrast: outbound liquidity and disconnection share the same payment enum with different observations, while expiry is an RPC rejection with no payment record. These examples do not justify numerical probabilities for arbitrary incidents.

**Inspector link.** The [Inspector](INSPECTOR.md) is separate and not a prerequisite. A future "Learn this failure" link from it may open the matching exercise without transferring credentials or raw node history.

**Bonus rounds.** After verification, optionally offer a short question with a learner-selected answer, an explanation and primary-source links (start with [reserves and future Lightning](lessons/bonus-reserve-trivia.md)). Keep them separate from the main diagnosis so they do not reveal answers. Label whether a fact concerns the recorded lab, an existing configurable behavior or a proposal/prototype, with its research date. No adoption predictions, speed scores, or unsourced claims that future features remove all liquidity/fee requirements. Recheck proposal status before release ([MAINTENANCE.md](MAINTENANCE.md)).

## UI acceptance criteria

Workshop quality is part of the finished release, not optional polish.

Product and fidelity:

- [ ] All three public exercises work in a fresh browser without installation or credentials, each with baseline, failure evidence, diagnosis/repair choices, feedback, recorded verification and reset.
- [ ] Public site runs as static assets without node RPC or private backend access.
- [ ] Clean local setup runs all three real scenarios through the dashboard, including repair, payment verification and reset.
- [ ] Mode labels and evidence provenance stay visible and accurate; learners can predict and select actions, with labels distinguishing recorded branches from live execution.
- [ ] Evidence values, units, visibility perspective and explanations match verified source runs. The technical panel keeps the actual result layer, source, time, units and versions and excludes sensitive material.
- [ ] Missing bundles, API disconnects, failed operations, timeouts, partial evidence and refresh during an operation have checked behavior.

Learning:

- [ ] Each scenario states an observable learning objective and a short operator problem.
- [ ] Exercise mode withholds diagnosis/repair explanations until requested or submitted; guided mode explains the same evidence.
- [ ] Optional hints and feedback refer to actual evidence and make uncertainty explicit.
- [ ] Before/after comparisons and sender/receiver verification explain whether the repair worked.

Accessibility and review:

- [ ] Keyboard, narrow-screen, contrast, focus, text diagram alternatives and reduced-motion checks pass without breaking the learning flow.
- [ ] Verified in two browser engines; actual versions and supported local environments documented.
- [ ] Independent participants complete public and local exercises, explain the mechanism and justify a repair. Record count, confusion, hint use, feedback, resulting improvements and remaining limitations; report actual sample size before any effectiveness or duration claim.
- [ ] Publish public URL, source/release, quickstart, screenshots, case study, provenance and a short video.

## Lesson specification (fill in before building)

A planning document, not a data schema. Do not build a generic lesson framework until at least two or three lessons exist; extracting the abstraction from one example tends to encode that lesson's accidents.

```text
Lesson ID / title:
Stage (roadmap):
Competencies served (competency map #):
Kind of lesson (concept / procedure drill / judgment):
Misconception it corrects:
What the learner should be able to say afterwards (one sentence):
Visual scene:
Learner actions (each mapped to a supported, named lab operation):
Expected visible consequence for each action:
Optional prediction prompt(s):
Mission(s), optional:
Time/process to make visible (and any honest time compression):
What a real operator could NOT see here:
Verified task completion (optional; node state that proves it):
Commands shown, and which node runs each:
Evidence: capture script, pinned versions, what is recorded vs live:
Declared models or illustrative data, if any:
Reset / comparison path:
"On your node" card: commands, fields, normal vs worrying:
Universal layer vs LND-specific layer:
Deferred / out of scope:
Learner-test questions (see below):
```

## Learner test (before copying a pattern to the next lesson)

Observe a prospective operator before repeating a pattern (roadmap build step 3):

- Two or three people who match the target audience; note honestly how closely each matches.
- Give them the lesson URL and one task, e.g. "Find out whether disconnecting two nodes closes their channel." Do not explain the UI.
- Watch silently. Note where they hesitate, what they click first, what they skip and what they misread.
- Afterwards ask: "What changed when you did X?", "What would you check on a real node if this happened?", "What did you expect that didn't happen?"
- Record sample size and confusions in the lesson's doc. Do not claim teaching effectiveness from this.

## Content and contribution notes

No license decision is made here; see [MAINTENANCE.md](MAINTENANCE.md).

- Lesson content (copy, recordings, diagrams) may warrant a separate content license, e.g. the MIT / Apache-2.0 code-license candidates plus CC BY-SA for lesson text. Decide when the code license is chosen.
- Keep learner-facing copy in HTML or data files rather than JavaScript string literals where practical, so translation needs no code changes. F1 builds much of its copy in `web/foundations.js`; move it gradually, not as a rewrite.
- A future CONTRIBUTING.md should point here and require a filled lesson specification plus a capture script for any new lesson.

## F1 measured against the principles

Audit of [F1/C1](lessons/foundations.md) as of October 22, 2026, including the post-review revision. It lists candidate improvements; none is authorized.

| Principle | F1 today | Gap / candidate improvement |
| --- | --- | --- |
| 1 Misconception | **Met.** "Connected peer ≠ funded channel" is the stated goal. Secondary: "inactive ≠ closed". | Write both explicitly at the top of the F1 doc. |
| 2 Show first | **Partial.** Diagram and pair rows carry the state. The inactive-channel explanation is four sentences since the reconnect caveat was added. | Compress to two sentences; move backoff detail behind "Why?". |
| 3 Time visible | **Gap.** The trace shows pass labels, but recorded replay jumps to the end state and the trace sits in a collapsed bottom panel. Real timings (0.24–0.64 s per change) are recorded but not shown. | Optional slowed replay on the diagram (peer wire fades → channel turns inactive), labeled "slowed ×N, real time 0.4 s", driven by entry timestamps. |
| 4 Two-way links | **Partial.** The next-command preview sits beside the control (visual → command). | Highlight a node/wire when its trace entry is hovered or focused; "commands for this pair" from the pair panel. |
| 5 Prediction | **Gap.** | One optional prompt before the first disconnect of a funded pair. |
| 6 Missions | **Partial.** Three "try" cards are suggestions. | Rephrase one or two as goals with a visible "done" observation (not a score), e.g. "Give Alice two peers but only one channel". |
| 7 On your node | **Gap.** | Card with `lncli listpeers` (and `--list_errors`), `lncli listchannels --inactive_only`, `lncli getinfo` (`num_inactive_channels` as a watch metric), and what a persistent inactive channel suggests. Flags verified on 0.21.4 `lncli --help`. Thresholds labeled as guidance. |
| 8 Layers | **Mostly met.** Diagram universal; commands LND. The pair explanation mixes in LND backoff detail. | Move that sentence into the LND/details layer (same change as 2). |
| 9 Fidelity | **Met.** Real captures, previews equal invocations, schema-validated recordings, labeled provenance. | Keep; apply the same to any slowed replay. |
| 10 Drills | Not applicable (concept lesson). | — |
| 11 Time | Not applicable: nothing slow happens in F1. | — |
| 12 Visibility | **Partial.** The lab shows all three nodes; the copy doesn't say a real operator sees only its own side. | One sentence in the details: "On a real node you see only your own peers and channels." |
| 13 Task completion | **Gap.** | Optional and cheap: the principle-6 missions already end in a node-confirmed state. |

Not yet assessed: a learner test, screen-reader behavior of the new trace headers, and a second browser engine.

Suggested order if the principles are accepted: run a learner test on F1 as it stands (cheaper to learn what confuses people before adding features); then a small "F1.1" checkpoint from that test and this audit (likely the "On your node" card, the shorter inactive explanation and one prediction prompt); then design F2 with a filled lesson specification.
