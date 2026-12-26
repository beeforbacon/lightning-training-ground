# F1: Nodes, peer connections and channels (with the C1 command view)

This is the single reference for the F1 foundations activity and its C1 command view: behavior, rules, safety, evidence, gaps and deferred ideas.

## What the learner does and learns

- Goal: tell a connected peer apart from a funded channel. Each pair shows peer connection and channel
  state as separate labeled rows; `No peer connection` does not imply `No channel`.
- Three Lightning nodes (Alice, Router, Bob), two prepared funded channels and a shared Bitcoin backend.
- Learners select a node or pair, connect or disconnect peers, inspect the consequences and reset, in
  any order. No quiz, grade, account or progress requirement blocks an action.
- Connection controls never open or close channels or send payments. Channel activity is not a promise
  that any payment will succeed. The page keeps the dark theme, local fonts and teaching colors.
- Design reference: [Polar](https://github.com/jamaljsr/polar) (visual network exploration, node actions
  beside network state); no Polar runtime, code or assets. See the
  [reference library](../CURRICULUM.md#reference-library).

## Open it: recorded demo vs live local lab

From the repository root run `python3 scripts/serve_dashboard.py`, then open
`http://127.0.0.1:8765/foundations.html`. The overview and the Failure Lab link to it.

| | Recorded demo | Live local lab |
| --- | --- | --- |
| Source | One real regtest run: all 24 directed connection changes, plus reset and node checks from all 8 peer configurations; no unobserved branch is invented | Real disposable Bitcoin Core/LND nodes on loopback, prepared only after the learner chooses **Start live lab**; setup prepares both channels and verifies one baseline payment |
| Clicking | Replays the trace and the `result_snapshot` that trace produced; runs no command or node | Runs the named action on the nodes |
| Identities | Shell-variable placeholders (`$BOB_PUBKEY`, `$BOB_PEER_PORT`) | Current disposable-node public keys and peer addresses |
| Labels | Feedback prefixed "Recorded result:"; trace label `RECORDED · <date> · LND <version>` | Trace label `LIVE · YOUR DISPOSABLE NODES` |

Activity state is a last-checked snapshot; **Check nodes** refreshes it.

## Try it

1. Select Alice–Bob and connect them. The peer count rises; no channel is created, no funds move.
2. Select Alice–Router and disconnect them. The channel stays funded but becomes inactive, and a link to
   Failure Lab → Disconnected peer appears (`#pair-next`). Reconnect and compare.
3. Change several pairs in any order. Inspect a node and compare LND's own `getinfo` counts (peers,
   active and inactive channels). Reset restores the Alice–Router–Bob connections.
4. In live mode, make a change and refresh the page: the operation, last checked topology and command
   trace remain. Then stop the session and read the cleanup checks.

**Reconnect caveat.** LND normally retries connections to channel peers (0.21.4 defaults, verified with
`.local/tools/lnd --help`: `minbackoff=1s`, `maxbackoff=1h`). The disposable nodes set both to `1h` so
learner changes stay observable; the pair explanation, try-card 02 and evidence panel say so. The copy
deliberately does not say which side redials after a manual `disconnect` (not verified on 0.21.4).

## C1 command view

C1 adds command previews and observed results to both modes. It adds no terminal, arbitrary command
endpoint, account system or new lesson.

**Preview.** Beside the selected pair's control, the preview names the source node and shows the `lncli`
subcommand and arguments in that node's regtest context, e.g.
`connect $BOB_PUBKEY@127.0.0.1:$BOB_PEER_PORT`. Lab-managed RPC connection, TLS and authentication options are
omitted and described once as managed context; the line is not a claim that it works in an unconfigured
host shell. Live: the displayed mutation matches the actual invocation's subcommand and arguments.
Recorded: each preview is identical to its recorded invocation (`build_recording` rejects any transition
whose single `change` entry differs from the preview).

**Trace.** **View commands & results** shows the planned first pass and the observed trace for the
connection button, reset or node check (chosen in the preview selector).

- Each entry names the executing node, command, result scope and observation time, and expands to its
  response. Live responses are captured by the `lncli` wrapper, not synthesized from the diagram. Read
  responses show an explicitly labeled projection of JSON fields.
- Entries carry `step` (`info`, `precheck`, `change`, `check`, `recheck`), `section` (pair) and `pass`;
  the log carries `passes[{number, section, converged, note}]`. Calls are grouped under headers such as
  "Check · pass 1 · not yet converged (LND summary counts have not converged), so checked again". Notes
  come from a fixed allowlist: "Peer observations have not converged", "LND summary counts have not
  converged", "Channel activity has not converged with connectivity".
- Each check pass runs `lncli getinfo` on all three nodes; `num_peers`, `num_active_channels` and
  `num_inactive_channels` must agree with ListPeers/ListChannels for the pass to converge (shown in the
  node panel). Changed fields are highlighted: "Changed: channel with Router: active true → false".
- ListChannels projections include `commit_fee` and `commitment_type`; each result explains capacity,
  e.g. "986,528 local + 10,001 remote + 2,811 commitment fee + 660 sat in two 330-sat anchor outputs =
  1,000,000 capacity". Anchor wording appears only when the remainder is 660–661 sat (≤1 sat msat
  truncation); otherwise the remainder is shown as not itemized. Capacity is the observed `capacity_sat`.
- Repeated readiness calls are included. Live traces are bounded at 128 calls; omissions are declared.

**What is not a command.** Selecting a node or pair sends no RPC. Start and stop are lifecycle
operations; shutdown uses owned-process signals, not an invented `lncli stop`. The trace starts with the
checks after lab preparation and is not a setup transcript.

## Safety, isolation and recovery

- The loopback server keeps Host/Origin/token checks and exposes only named pair actions. A shared gate
  and the existing lab lock prevent overlapping live activities.
- Live sessions stop after five minutes idle. State survives a page refresh, not a server restart.
- **One action fails** (`RuntimeError`, `TimeoutError`, `JSONDecodeError`) while every owned process is
  alive: the session stays open, the trace gets a labeled re-check pass marked `failed`, the controller
  returns to Ready with `last_action.verified=false`, and the page says the nodes did not confirm the
  change and shows what they report now. It never claims success.
- **Invariant break** (`ValueError`: balances or topology changed) or a dead process ends the session.
  Reset also verifies that the final topology key is `110`.
- **After a failed session** the controller accepts the run receipt only if it is newer than this run.
  If `owned_processes_stopped` and `listeners_released` are true, `restart_allowed` is set and Start
  works again; otherwise the page shows "Cleanup is unconfirmed; restart the server after checking
  .lab". Each cleanup check is shown (`#foundation-cleanup`), as in the Failure Lab rule in
  `serve_dashboard.py`. Failed-run data stays private under `.lab`.
- Exports exclude credentials and raw node/channel/payment identifiers; placeholder replacement runs
  longest-first (port `4000` cannot rewrite part of `40001`).

## Run and regenerate evidence

- `python3 -m unittest discover -s tests -q`: covers recording integrity, named-control boundaries, idle
  cleanup, stop during startup, stale cleanup receipts, cross-activity exclusion and preview==invocation.
- `python3 scripts/check_foundations_commands.py`: runs fresh disposable loopback regtest nodes and
  regenerates [the C1 API evidence](../verification/foundations-commands-api.json) and the derived
  `web/recordings/network-foundations.json` (command schema 2, with the source SHA-256, versions and
  lifecycle results). On failure it writes `.lab/last-foundations-commands.failed.json` and keeps the
  last good evidence. Re-run it only when recorded behavior changes.
- `serve_dashboard.py` re-reads `web/` per request but keeps Python in memory: restart it after
  controller changes and before any live-mode review.

## Verification evidence

**Current capture (October 22, 2026, after the revision):** one `check_foundations_commands.py` run
(`check-uf89ef4g`) passed on loopback-only disposable regtest, LND 0.21.4-beta, Bitcoin Core 31.1.

- 44.3 s total (startup 6.9 s, exercise 36.9 s, teardown 0.5 s; not a performance guarantee); all 23
  lifecycle checks true; no node process remained. 24 directed transitions plus reset and inspect from
  all 8 states; 16 unconverged passes labeled (13 peer observations, 2 LND summary counts, 1 channel
  activity); largest trace 45 calls, none omitted.
- Capacity accounting exact on both channels: local + remote + commit fee + 660 = 1,000,000. 92 unit
  tests OK; `node --check` (`web/foundations.js`, `web/app.js`) and `git diff --check` OK.
- Static recorded build in headless Chrome via CDP at 1440 px and 375 px: no console errors, no
  horizontal overflow; disconnecting Alice–Router shows pass headers, changed fields, inactive
  explanation, Failure Lab link and node GetInfo summary; reset shows per-pair sections.

**Earlier verification (before the revision; describes the earlier UI):**

- F1 [API run](../verification/foundations-api.json) (historical; captured by the retired state-only `check_foundations.py`): all 8 configurations on real nodes via loopback
  HTTP; endpoints agree; channels and balances unchanged; retries do not repeat mutations; stale
  requests rejected; reset and reinspection work; 23 lifecycle checks pass.
- F1 [GUI run](../verification/foundations-gui.json): fresh live run (prepare, connect, disconnect,
  refresh recovery, reset, reinspect, stop, cleanup); recorded counts for all 8 configurations at
  1440/375 px; keyboard controls; static-only run with unavailable-live guidance.
- [Failure Lab regression](../verification/foundations-failure-lab-regression.json): outbound liquidity
  baseline/failure/repair/verification/reset with receiver settlement and owned cleanup.
- C1 [GUI verification](../verification/foundations-commands-gui.json): live preview matched the Connect
  invocation; refresh recovered it; inspection captured six reads; reset 34 calls; stop verified
  cleanup; all 24 recorded branches shown; static-only replay had no console errors. The earlier C1
  capture took 39.757 s; 87 unit tests passed then.

## Revision history

- **October 22, 2026, commit `771d9ce`:** initial F1 activity and C1 command view.
- **October 22, 2026, commit `35cb576`:** revision after an independent review.
  - Recovery: Start returns after verified cleanup; one failed action no longer ends the session.
  - Honesty: backoff caveat in the main copy; recorded labels; each trace shows its own snapshot.
  - Fidelity: shell variables replace `'<router_pubkey>@…'` (shell redirection characters);
    `training-ground-*` aliases; observed capacity.
  - Teaching: pass labels, changed fields, GetInfo summaries, capacity accounting, Disconnected-peer
    link; de-duplicated caveats; mobile map text ≥ 9 px; tests build `dist/` in a temp directory.
- **December 21, 2026:** accepted by Nathaniel; small code-review revision:
  - Copy: replaced bare "blockchain" with "Bitcoin regtest blockchain" in `web/foundations.html` (backed by a new regression test in `tests/test_static_site.py`).
  - Live-mode robustness: guarded `poll()` against stale responses after switching back to Recorded mode; cleared cached CSRF `config` on `start` and action errors so server restarts do not stick open tabs on HTTP 403.
  - Accessibility: routed mode-switch disabling through `setUnavailable()`, and moved focus to `#command-details > summary` when clicking `View commands & results`.
  - Verification: 121 unit tests, Ruff, Prettier, `node --check`, `git diff --check`. Not re-verified in a live browser yet.
- **December 21, 2026 (F1.1 polish):**
  - Added the **On your node** operator reference card (`lncli listpeers --list_errors`, `lncli listchannels --inactive_only`, `lncli getinfo` `num_inactive_channels`, plus labeled operator guidance).
  - Shortened the inactive-channel explanation in `web/foundations.js` from 4 sentences to 2, pointing to Observations for the reconnect-backoff caveat (and updated the Observations backoff default note to LND 0.22.0).
  - Resolved the violet colour conflict: peer connections on the Foundations map, legend, counts and pair-facts now use neutral `--ink`, leaving `--violet` exclusively for payment amounts across the site.
  - Verification: 122 unit tests, Ruff 0.17.8, Prettier 3.10.3, `node --check`, `git diff --check`. Not re-verified in a live browser yet.

## Known gaps

- Live mode in a browser after the revision (restart after failure, cleanup line, unverified-change
  message, live pass labels) is covered only by controller unit tests with simulated failures; no real
  RPC failure was induced mid-action. The two GUI evidence files describe the earlier UI.
- Second browser engine, screen reader, keyboard pass on the new trace headers, independent learner
  review, and full clean-install/release checks.
- `num_inactive_channels` behavior outside this three-node topology (only cross-checked here).
- Mobile text under 9 px remains in shared `style.css` chrome and the evidence table (`brand-second`,
  `mode-label`, table headers), left because it also affects the Failure Lab.
- The three Failure Lab exercises have not adopted the command UI.
- These checks establish technical fidelity, not learning effectiveness or operator readiness.

## Deferred ideas (each needs its own checkpoint)

- **"Can Alice pay Bob?" route check.** First verify how `queryroutes` treats an inactive first hop on 0.21.4.
- **Production-like reconnect mode.** Chosen before Start (backoff is fixed at LND startup), with its
  own recordings. First verify on 0.21.4 which side redials after a manual `disconnect` (the
  disconnecting node is believed to drop the persistent-peer entry) and whether the peer knows a
  loopback address to dial. Better long-term: "Router goes offline" (stop/start Router's LND).
- Network view vs this node's view of a channel (gossip `disabled` flags vs local `active`); a setup
  transcript; a full `lncli` console.
- Small ideas: an optional prediction prompt (not a gate); hide the faint wire for an unconnected pair;
  a note that the shared bitcoind is a lab convenience.
