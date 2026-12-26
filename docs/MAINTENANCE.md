# Maintenance, Compatibility and Release

This document explains how the project stays correct and releasable over time: pinned versions, the compatibility record, upstream updates, version-specific claims, the stack decision, and the open-source release plan.

The short update path and its place in the project lifecycle are in [PROCESS.md](PROCESS.md#lnd-and-bitcoin-core-update-ingestion). Suspected LND bugs take priority and follow [PROCESS.md](PROCESS.md#suspected-lnd-bugs). Current status and acceptance live only in [HANDOFF.md](HANDOFF.md).

## Pinned stack

The machine-readable pins (archive URLs, SHA-256 digests, signature files and signer fingerprints) are in [versions.json](../versions.json). One combination is tested:

| Component | Tested version/context |
| --- | --- |
| OS | Ubuntu 26.04.1 LTS, x86_64 |
| Python | 3.14.9 (minimum in `versions.json`: 3.12) |
| Bitcoin Core | 31.3 (runtime /Satoshi:31.3.0/) |
| LND / lncli | 0.22.0-beta, official release binaries |
| Runtime | Local native processes; no container runtime |
| Network | Isolated regtest, loopback-only listeners |
| LiT / extra services | Not active; not validated |

Signatures required: two Bitcoin Core builder keys and one LND release signer. Exact artifact checksums must match both signed manifests and the committed pins.

## Compatibility record

### Baseline verification (October 19, 2026)

- Two LND instances and one Core backend start with fresh project-owned data; all report the expected regtest network and version, with no external peers or channels.
- LND generates TLS certificates/macaroons, accepts authenticated `getinfo`, rejects `getinfo` without macaroons, and still accepts authenticated `getinfo` afterwards.
- All seven expected owned TCP listeners are observed on IPv4 loopback through Linux `/proc`; a missing, extra or non-loopback listener fails the check.
- All three processes exit with status 0, listeners close, and successful run data is removed.
- Fresh official HTTPS downloads and an isolated GPG keyring were verified in a temporary directory on the same host; extracted artifacts matched the active installation. The version-specific cache layout also passed offline installation.
- Commands: `python3 scripts/install_tools.py --offline`, `python3 -m unittest discover -s tests -v`, `python3 scripts/check_stack.py`.
- Evidence: [live check](verification/step-2-stack-check.json), [artifact/binary hashes and signing fingerprints](verification/step-2-artifacts.json), [fresh install](verification/step-2-fresh-install.json), [code review](verification/step-2-code-review.md).

Pitfalls found: Core's `connect` setting must be inside the `[regtest]` section; and version/help invocations must pass `-nosettings`, or Core tries to use its default settings directory. No mainnet daemon was started or accessed.

### Later checkpoints on the same pinned stack

| Checkpoint | What passed | Tests | Evidence |
| --- | --- | --- | --- |
| Step 2 stack | Two-node start/stop, auth and listener checks above | 17 | [step-2-stack-check.json](verification/step-2-stack-check.json) |
| Step 3 baseline | Three-node topology, confirmed funding, two channels, routed 10,000 sat payment, receiver settlement, complete fresh rebuild. Lifecycle in `scripts/lab_runtime.py`; `scripts/check_stack.py` stays the two-node check. | 23 | [step-3-baseline.json](verification/step-3-baseline.json), [step-3-compatibility-check.json](verification/step-3-compatibility-check.json) |
| Step 4 outbound liquidity | Two fresh failure/repair/rebuild cycles; payment `FAILED` with `FAILURE_REASON_INSUFFICIENT_BALANCE`; reverse balance transfer restored a routed payment | 35 | [step-4-outbound-liquidity.json](verification/step-4-outbound-liquidity.json), [lesson](lessons/outbound-liquidity.md) |
| Step 5 disconnect + expiry | Two fresh complete experiments each (baseline, failure/rejection, repair, settlement, shutdown, listener release, data removal) | 47 | [step-5-results.md](verification/step-5-results.md) |
| Step 5 cleanup review | All three scenarios twice more; 96 guided/exercise/hint/feedback combinations byte-identical; changed installed binary rejected | 48 | [cleanup record](verification/step-5-results.md#follow-up-cleanup-review) |
| Step 6 permissions/TLS | Six scenario runs plus two permission/TLS runs; read-only macaroon captures, mutation rejected, correct TLS trust succeeds, another node's certificate fails; 14 observer inputs (5 recorded, 9 synthetic) | 66 | [step-6-results.md](verification/step-6-results.md) |
| Inspector I2 | Optional owned TLS REST listeners via `enable_rest=True` (default stays REST-disabled); two routed three-node and one empty two-node collector runs | 66 | [INSPECTOR.md](INSPECTOR.md) |

Later work (dashboard, Foundations, rename) is recorded in [HANDOFF.md](HANDOFF.md) and `docs/verification/` (step-7, step-8, foundations-*, project-rename); the suite reached 87 tests there.

### Stack upgrade: Bitcoin Core 31.3 + LND 0.22.0-beta (December 21, 2026)

- **Status:** Supported default stack (replaces Bitcoin Core 31.1 + LND 0.21.4-beta).
- **Artifacts:** `bitcoin-31.3-x86_64-linux-gnu.tar.gz` and `lnd-linux-amd64-v0.22.0-beta.tar.gz` verified online and `--offline` against signed upstream manifests. Because the `v0.22.0-beta` tag shipped an expired copy of `roasbeef.asc`, `versions.json` pins the refreshed key at commit `b3aca33426062d6d1c61aba51b71ab7d243f5a0f` (same primary fingerprint `A5B61896...`, signing subkey extended to 2028-10-20).
- **Observed upstream behavior change:** LND `0.22.0-beta` ([PR #11555](https://github.com/lightningnetwork/lnd/pull/11555)) keeps ordinary invoices in a transient pre-settlement state (`ACCEPTED` on `lookupinvoice` gRPC / `PENDING_SETTLE` internally) until final HTLC commitment settlement, even after `payinvoice` returns `SUCCEEDED`. Added `settled_invoice()` in `scripts/check_baseline.py` (used by baseline, outbound-liquidity and expired-invoice verification) to wait through `ACCEPTED`/`PENDING_SETTLE` without weakening `validate_payment`'s `SETTLED` requirement.
- **Checks passed:** `install_tools.py` (online + `--offline`), `check_stack.py` (18/18), `check_baseline.py` (2/2 fresh rebuilds, 23/23 each), `check_foundations_commands.py` (24 directed transitions, 8 states, 13/13 assertions — regenerated `docs/verification/foundations-commands-api.json` and `web/recordings/network-foundations.json`), `check_dashboard.py` (all 3 Failure Lab scenarios live — regenerated `docs/verification/step-8-api.json`), and 122 unit tests on Python 3.14.9 and 3.12, plus Ruff 0.17.8 and Prettier 3.10.3.
- **Recording provenance note:** `web/recordings/network-foundations.json` is recorded on Bitcoin Core 31.3 + LND 0.22.0-beta. The three Failure Lab recorded demos (`web/recordings/{outbound-liquidity,disconnected-peer,expired-invoice}.json`) retain their original 0.21.4-beta provenance (unchanged behavior verified live by `check_dashboard.py`).

Version-specific adapter notes:
- Only the disconnect scenario sets one-hour min/max persistent reconnect backoff.
- The pinned ordinary LND build permits `DisconnectPeer` with open channels, despite the generic API description (see [disconnected-peer lesson](lessons/disconnected-peer.md)).
- Expiry classification uses a narrow version-specific description prefix plus gRPC code and separate timing/history controls; revalidate it on every upgrade.

Not yet verified: restart recovery of persistent lab state, CI, other operating systems/runtimes, clean installation on a separate machine or by a second person. Support Inspector accuracy, causal probability calibration and active probing are not implemented or established.

### Record rules

For each tested combination record: lab revision/release; OS/runtime; Bitcoin version/digest; LND/lncli (or LiT/component) versions/digests; test date; check results and evidence; status (candidate, supported, unsupported, retired); limitations; recording bundle versions. Never imply testing on an untested combination.

Support one explicitly tested combination at first. Keep older tagged releases for reproduction without promising ongoing support for them. An upgrade report states the current default, candidate disposition, security relevance, checks passed/failed, behavior changes and follow-up. If no safe supported version remains, mark the affected workflow unsupported and investigate rather than keep advertising compatibility.

## Upstream updates (detail)

**Cadence.** Review upstream releases weekly during active maintenance, before each lab release, and when a relevant security advisory appears. Record the date and outcome even when no upgrade is needed. This is manual; no scheduled monitor or automatic upgrade is configured.

**Scope.** Track what the lab actually uses: Bitcoin Core, LND and lncli, and Lightning Terminal plus its embedded component versions if ever selected. Review tapd, Loop, Pool, Faraday or Aperture only when a selected scenario depends on them. Frontend, harness and runtime dependencies follow the same candidate/test/promote process. Release feeds:
- LND: https://github.com/lightningnetwork/lnd/releases
- Lightning Terminal: https://github.com/lightninglabs/lightning-terminal/releases
- Bitcoin Core: https://github.com/bitcoin/bitcoin/releases

Read the actual release notes, compatibility information, security advisories and artifact-verification instructions. Record upstream tags and exact artifact digests; never rely on a mutable "latest" tag. Do not treat every LND beta suffix as an RC; release candidates and nightlies belong in an exploratory lane unless explicitly selected.

### Per-update checklist

1. **Discover and record:** component, old/candidate version, release link/date, urgency, compatibility notes, affected scenarios. Assess security fixes promptly; record defer/upgrade reasoning and revisit dates.
2. **Prepare a candidate:** update branch, fresh disposable regtest resources; keep the known-good manifest and evidence. Verify checksums and signatures against trusted signing identities. An unsigned checksum alone does not establish publisher identity.
3. **Check the combination:** flags, RPC schemas, permissions, backend requirements, migration/downgrade notes. Verify integrated LiT bundles as a unit. Never upgrade a real node as part of lab maintenance.
4. **Run the upgrade gate** (below). Save exact commands, environment, results and logs with sensitive material removed. A build-only pass does not establish compatibility.
5. **Resolve differences:** separate upstream behavior changes from lab defects. Change assertions and explanations only when new evidence justifies it; never weaken an assertion just to pass. Reproduce suspected upstream defects minimally.
6. **Promote together:** pinned manifest, compatibility record, adapters/scenarios, tests, quickstart, changelog and affected recordings. Re-record when behavior or evidence changes; unchanged bundles keep their original recording-version labels.
7. **Retain or roll back:** failed candidates stay unsupported with a reason. Restore the previous manifest and recreate disposable data. Never assume an older binary can open a migrated database.

### Upgrade gate

- Artifact identity/integrity checks and actual runtime version checks.
- Fresh startup, readiness, explicit regtest identity, three-node baseline payment.
- All three failure -> evidence -> repair -> successful payment -> reset cycles.
- Repeated execution, failed-start cleanup, wrong-network/data-directory rejection, bounded timeout/disconnect behavior.
- CLI and live dashboard compatibility, action serialization, refresh recovery.
- Recorded-bundle schema/fidelity/provenance checks; static build and exercise smoke checks.
- Backend authentication/TLS and denied-action checks.
- Version-specific adapters, including pre-persistence invoice-expiry rejection and disconnect/reconnect behavior. Review code and observed evidence when API descriptions and the pinned build differ. Capability-check deprecated routing-estimate RPCs; never treat them as causal probability APIs or silently depend on them.
- Clean-start documentation check; UI/browser checks when adapters or rendering change.

No candidate is fully supported until the required checks exist and pass; name missing gates explicitly. CI should eventually run lightweight checks on PRs and isolated end-to-end regtest checks for version updates, without private credentials. Automated discovery may propose changes but must never auto-merge or replace the default stack.

### Educational research review

At each weekly review and release, also recheck the primary sources behind the [bonus reserve trivia](lessons/bonus-reserve-trivia.md): proposal status and actual deployment evidence, recorded separately from binary versions; claims about reserves, fees, signature rules and LND support; research dates on recorded content. A new BIP status or experimental branch does not make a supported lab feature.

## Version-specific lesson claims

Every learner-facing statement whose truth depends on the LND or Bitcoin Core version gets a row in this table. On every update candidate, re-check each row and update "Verified on". If a claim changes, the copy and the recordings that show it change in the same commit. Universal protocol facts that do not depend on a version do not need a row, but a lesson may list its sources in its own doc.

| Claim (as taught) | Where it appears | How verified | Verified on |
| --- | --- | --- | --- |
| LND retries connections to persistent (channel) peers; defaults `minbackoff=1s`, `maxbackoff=1h`. The lab sets both to `1h`. | `web/foundations.html` details, `web/foundations.js` inactive text, [lessons/foundations.md](lessons/foundations.md) | `lnd --help` of the pinned binary; `scripts/lab_runtime.py` lab flags | LND 0.22.0-beta, 2026-12-21 |
| `lncli connect` answers "connection to … initiated" before the peer appears; checks repeat until both nodes agree. | Foundations command trace and preview text | Observed in `docs/verification/foundations-commands-api.json` | LND 0.22.0-beta, 2026-12-21 |
| After convergence, `getinfo` `num_peers` / `num_active_channels` / `num_inactive_channels` agree with ListPeers / ListChannels. | Foundations node panel | Enforced by `foundations.observe`; observed in `foundations-commands-api.json` | LND 0.22.0-beta, 2026-12-21 |
| Anchor channels: capacity = local + remote + `commit_fee` + two 330-sat anchor outputs (±1 sat msat truncation). | Foundations capacity note, Failure Lab capacity note (`web/app.js`) | Observed `commitment_type: ANCHORS` and exact sums in `foundations-commands-api.json` | LND 0.22.0-beta, 2026-12-21 |
| A channel peer can be disconnected while channels are open; the channel stays, but inactive. | F1 lesson, Failure Lab disconnected peer | [LND `lncfg/dev.go`](https://github.com/lightningnetwork/lnd/blob/v0.22.0-beta/lncfg/dev.go) (`GetUnsafeDisconnect` returns true in ordinary builds); every F1/C1 and `check_dashboard.py` capture. **Watch:** an upstream TODO says this may be forbidden once a dedicated reconnect RPC exists, which would break F1's disconnect control. | LND 0.22.0-beta, 2026-12-21 |
| An expired invoice is rejected before any payment record is stored. | `web/help.html`, expired-invoice scenario | Verified live in `docs/verification/step-8-api.json` and `step-5-expired-invoice.json` | LND 0.22.0-beta, 2026-12-21 |
| Outbound-reserve and disconnected-peer failures both report `FAILURE_REASON_INSUFFICIENT_BALANCE`. | `web/help.html`, Failure Lab | Verified live in `docs/verification/step-8-api.json` and Step 4/5 evidence | LND 0.22.0-beta, 2026-12-21 |
| Each side's reported balance includes its channel reserve (`local_reserve_sat`). | Failure Lab outbound liquidity | Verified live in `docs/verification/step-8-api.json` and `step-4-outbound-liquidity.json` | LND 0.22.0-beta, 2026-12-21 |
| `lncli listchannels --inactive_only` and `lncli listpeers --list_errors` exist. | Planned "On your node" card ([LESSON_DESIGN.md](LESSON_DESIGN.md)) | `lncli … --help` of the pinned binary | LND 0.22.0-beta, 2026-12-21 |

The rows dated "Step 4/5/8 evidence" were confirmed from the saved evidence in this review. They were not re-observed on fresh nodes on 2026-10-22.

## Decision 0001: project-local native standalone LND

Adopted October 19, 2026. Revisit when a project needs integrated services or a supported container package is introduced.

- **Decision:** official Bitcoin Core 31.1 and standalone LND 0.21.4-beta binaries driven by a Python standard-library harness, installed only under the repository's ignored `.local` directory, running marked disposable regtest data directories. The host had Python, curl and GnuPG but no Docker/Podman or Go, so native release binaries give the smallest verifiable stack with no system daemon or compiler.
- **Containers:** deferred until useful; no container isolation is claimed.
- **LiT integrated mode:** v0.17.7 metadata/configuration and its signed archive were evaluated, but LiT is not needed for the current LND scenarios ("only if necessary"). Its artifacts were removed; no integrated-mode compatibility is claimed.
- **Building from source:** deferred; adds Go/build dependencies.
- **Safety consequences:** loopback bindings, disabled bootstrap, separate data and explicit regtest flags prevent normal accidental mainnet use. Native processes are not a security boundary against hostile binaries. Fresh disposable data avoids relying on database downgrades. Real (mainnet) nodes, including any on the same local network, are not dependencies and are never accessed.
- **Reuse:** later projects can reuse the manifest/verification/lifecycle approach and choose their own LiT/services; L402 also needs Aperture, a separate compatibility gate. Installed software alone does not demonstrate an asset-payment, swap or liquidity workflow.

## Naming and retained identifiers

**Lightning Training Ground** is a working name chosen by Nathaniel on October 22,
2026. It may change. **Failure Lab** is the troubleshooting section.

- Repository: `https://github.com/beeforbacon/lightning-training-ground`
  (private). The active branch is `sandbox-dashboard`; `main` is unmerged.
- The shared local API action header is `X-Lightning-Training-Ground-Token`.
  Clients, server, tests and verification scripts all use it.
- **Kept on purpose:**
  - Historical verification JSON and recordings stay byte for byte, old aliases
    and paths included. Changing them would alter source evidence and its
    checksums.
  - The `.failure-lab-owner` marker and `regtest-check-v1` value are the
    ownership contract for disposable directories. A rename must not weaken
    cleanup ownership checks.
  - The `failure-lab-faucet` wallet, Failure Lab invoice memos and the
    `failure-lab-evidence.json` download are section or compatibility
    identifiers.
- **A future rename** updates branding, source links, the Git remote, local
  references, server/client names and this section together. It keeps the
  historical evidence and re-verifies local startup, API guards and static
  builds.

## Open source, licensing and release

**Visibility.** Develop privately. Public release is a later decision after a complete scenario, reproducible setup, and review of ownership, licensing, dependencies and history. Licensed under the MIT License (`LICENSE`, chosen December 21, 2026).

**What would be published.** The harness, dashboard, scenario definitions, sanitized replay bundles, tests and docs (excluding `docs/HANDOFF.md`, which stays private). Credentials, local configuration, raw node exports and personal infrastructure inventories stay private. Publish only owned or properly licensed material; use generated regtest data and review recordings for secrets. Open source does not mean free hosted compute or unlimited support.

**Before public release:**
1. License chosen: MIT (`LICENSE`, code and docs). Review dependency and bundled-asset notices (e.g. `web/fonts/LICENSE.txt`) before release.
2. Check ownership, dependency licenses, notices, bundled assets, fonts and data permissions; document third-party components and attribution.
3. Policy files added: `LICENSE`, `CONTRIBUTING.md` (open issues and open pull requests), `CODE_OF_CONDUCT.md`, `SECURITY.md`, `AGENTS.md`, issue templates, PR template and CI. Avoid implying Lightning Labs affiliation or endorsement.
4. Document supported environments, pins, quickstart, architecture, test commands, known limitations and realistic support availability.
5. Set up CI for harness, bundle/schema, build and workflow checks, with no credentials in CI or fixtures. Protect the primary branch with passing checks.
6. Verify a clean checkout; inspect tracked files, history, evidence and demo assets.

**Contributions.** Small actionable issues with reproduction, scope and acceptance criteria; discuss substantial architecture changes first; fixture-based checks must work without private nodes. State expected PR testing and any AI-disclosure policy. Review for correctness, learning value, maintainability and evidence; credit contributors.

**Maintainer routine.**
- Triage bugs, questions and PRs; label severity, reproduction status and scope. Publish an honest response cadence. Do not close a valid bug solely because it is old.
- Reproduce bugs on a supported pinned version; turn meaningful fixes into regression scenarios; separate upstream behavior from lab defects.
- Tag releases with changelog, supported versions, checks performed, migration notes and known limitations; verify the website matches its source and evidence bundle release.
- Periodically test a clean install and the public URL; back up release artifacts and document deployment/rollback access.

**Security.** Provide a private reporting route before release; document supported versions and disclosure handling. Never request credentials or unsanitized logs in public issues. Report upstream vulnerabilities through upstream security policies. Fault injection stays limited to disposable test environments.

**Governance.** One clearly identified maintainer at first; state decision ownership, priorities and availability. Add maintainers gradually with least access. A hosted live service needs its own operating policy and budget. If maintenance pauses, say so and point to alternatives or handoff options.

### Release gate

- [x] License selected and applied (MIT, December 21, 2026); ownership and third-party notices reviewed (`web/fonts/LICENSE.txt`, no Lightning Labs affiliation stated in `README.md`).
- [x] Contribution (open issues and open PRs), conduct, security and AI-agent policies written locally (publish at Step 10).
- [x] Clean checkout test and common gate pass (`git archive` export → 122 tests + static build).
- [x] Tracked files scanned for sensitive material (0 matches for local home paths or LAN IPs).
- [x] History strategy decided (December 21, 2026): publish a fresh squashed commit to a clean public repository so early personal/LAN/mainnet-host notes (Oct 28 scan; no secrets found) are not carried over.
- [x] `docs/HANDOFF.md` visibility decided (December 21, 2026): keep private and exclude from the public repository.
- [ ] GitHub settings enabled on the public repository: private vulnerability reporting (`SECURITY.md` depends on it) and branch protection on `main`.
- [ ] A fresh checkout works using only the public instructions.
- [ ] Recorded versus live data is unmistakable everywhere.
- [ ] Screenshots, any video and the README match the actual release.
- [ ] Known limitations and unimplemented features are listed.
- [ ] Tagged source, website and evidence bundles agree.
- [ ] Support cadence, supported versions and maintainer contact are clear.
