# Setup

This document explains how to install, run and inspect Lightning Training Ground on your own machine, and the safety boundaries that apply.

## Verified environment

The active stack is **standalone LND** (not LiT integrated mode) on Bitcoin Core regtest, run as project-local native processes. No root, global PATH change, system service, container, Go compiler or pip package is required.

| Item | Verified value |
| --- | --- |
| Host | Ubuntu 26.04.1 LTS, x86_64 (kernel 7.0.0-38-generic, glibc 2.43) |
| Python | 3.14.4 tested; project minimum is 3.12 (`python3`; there is no unversioned `python`) |
| Bitcoin Core | 31.3 (`bitcoind`, `bitcoin-cli`) |
| LND | 0.22.0-beta (`lnd`, `lncli`) |
| Other host tools | curl, GnuPG; Node.js 22.22.1 is used only for `node --check` syntax checks |
| Dev PC resources (observed October 19, 2026) | 20 logical CPUs, ~14.7 GiB RAM, ~935.6 GiB disk |

Exact archive hashes, upstream URLs, signing-key fingerprints, platform and archive member paths are in [versions.json](../versions.json). Other platforms and unlisted version combinations are not validated. Minimum hardware has not been benchmarked; the lab needs room for the archives/binaries plus small disposable regtest data. Native Linux is the current baseline; container packaging is a possible future reproducibility option. Compatibility evidence and the standalone-regtest decision are in [MAINTENANCE.md](MAINTENANCE.md).

## Install the pinned tools

Prerequisites: Linux x86_64, Python 3.12+, curl, GnuPG, outbound HTTPS for downloads, and permission to create local sockets and child processes and read Linux `/proc`. No remote node or network scan is needed. From the repository root:

```bash
python3 scripts/install_tools.py            # download, verify and activate into .local/tools/
python3 scripts/install_tools.py --offline  # re-verify cached downloads without network access
python3 -m unittest discover -s tests -v    # full Python test suite
```

- The installer requires both the exact SHA256 pin and signatures from the pinned upstream keys. Bitcoin Core needs the two selected builder signatures (missing signatures from unrelated builders do not invalidate them); LND needs its selected release signer.
- Key identity is bootstrapped from the official upstream HTTPS repositories and the recorded fingerprints. No personal web-of-trust certification or independent reproducible build was performed.
- Archives are cached in separate `.local/downloads/<component>-<version>/` directories so release metadata cannot collide across version updates.
- Both components are verified and staged before the managed tools directory is switched and the install record written; a failed activation restores the previous tools. A shared toolchain lock prevents simultaneous installers and installing while a check runs.
- A signature or hash failure stops installation. Follow the update procedure in [MAINTENANCE.md](MAINTENANCE.md); never bypass verification or silently pick another version.

## Check the stack

```bash
python3 scripts/check_stack.py
```

Starts one Core backend and two LND instances, verifies identity, authentication and listeners, mines one disposable block to leave genesis, and stops everything. It opens no channels and makes no payment. The sanitized result is `.lab/last-check.json` with an explicit passed/failed outcome. Evidence: [step-2-stack-check.json](verification/step-2-stack-check.json), [step-2-fresh-install.json](verification/step-2-fresh-install.json).

## Run the three-node payment baseline

```bash
python3 scripts/check_baseline.py
```

Performs **two complete runs**: builds Alice -> Router -> Bob, verifies a payment, removes the environment, then rebuilds from fresh wallets and chain data. Both environments are removed on success; no nodes are left running. Progress goes to stderr, the structured report to stdout and `.lab/last-baseline.json`. On failure, inspect `.lab/last-baseline-run.json` and the private diagnostic directory the command names.

Each run:
1. Verifies installed executable hashes, takes the toolchain/lab locks, and starts one Core backend plus Alice, Router and Bob on regtest.
2. Checks network identities, TLS/macaroons, authenticated and unauthenticated RPC behavior, and initially empty peers/channels.
3. Creates a disposable Core faucet wallet, mines mature coins and funds each LND wallet with **2,000,000 sat**, then waits for confirmation and sync.
4. Connects only Alice <-> Router and Router <-> Bob and opens **two 1,000,000 sat channels** (funded by Alice and Router) at 2 sat/vbyte.
5. Mines six confirmations, waits for active channels and an actual two-hop route, checks peer degree and capacity.
6. Creates a fresh **10,000 sat invoice** on Bob; Alice pays once with one part, a 20-second timeout and at most **100 sat** routing fee.
7. Requires the payment SUCCEEDED in sender history for the intended hash, exactly one successful HTLC with route entries Router then Bob, and Bob's invoice SETTLED for exactly 10,000,000 msat; waits for pending HTLCs to clear.
8. Captures before/after channel evidence, verifies all **nine** listeners are on loopback, shuts down all four owned processes, and checks exit codes, closed listeners and data removal.

The two runs must have distinct run IDs and node-identity commitments (evidence of a fresh rebuild). "Reset" means discarding and rebuilding the disposable chain, wallets and channels; it does not test cooperative close, seed restore or restart recovery.

**Units and evidence.** Reports use integer sat/msat; Core amounts are exact eight-decimal BTC strings at its RPC boundary. Routing fee is reported in msat, separate from on-chain fees. Channel balances are lab observations and do not by themselves establish spendable capacity after reserves. Reports exclude full invoices, preimages, seeds and authentication material. The lab sees every node's balances; real operators generally cannot see remote balances.

**Regtest timing settings.** LND's default gossip announcement interval is 90 seconds, which made the first attempt time out at the 60-second route-discovery deadline. The lab sets `trickledelay=1000` (one second); six announcement confirmations remain required. Core uses a 0.00002000 BTC/kB fallback fee for faucet transactions. These are regtest teaching settings, not production tuning advice or public-network latency claims.

**Verified result.** Both payments were 10,000 sat with **1,010 msat (1.01 sat)** routing fee; the post-startup operations took 9.232 and 9.176 seconds (two local observations, not benchmarks). Evidence: [step-3-baseline.json](verification/step-3-baseline.json), [step-3-compatibility-check.json](verification/step-3-compatibility-check.json).

## Run lessons from the command line

```bash
python3 scripts/run_scenario.py outbound-liquidity --mode exercise
python3 scripts/run_scenario.py outbound-liquidity --replay --mode guided   # recorded report, no RPCs
python3 scripts/run_scenario.py disconnected-peer
python3 scripts/run_scenario.py expired-invoice
```

Each scenario runs two complete fresh experiments; `--hint 1|2|3` and `--answer` give hints and diagnosis feedback. Lesson content: [outbound liquidity](lessons/outbound-liquidity.md), [disconnected peer](lessons/disconnected-peer.md), [expired invoice](lessons/expired-invoice.md), [foundations](lessons/foundations.md). Evidence: [step-5-results.md](verification/step-5-results.md).

## Run the dashboard

```bash
python3 scripts/serve_dashboard.py   # optional: --port 8765 (default)
# To view from one other computer on your LAN (that client only; live controls included):
# python3 scripts/serve_dashboard.py --host <this-machine-LAN-ip> --allow-client <other-computer-ip>
```

Open the printed numeric-loopback URL, `http://127.0.0.1:8765/` (not `localhost`). `/welcome.html` is the overview, `/help.html` the in-app help, `/foundations.html` the network-foundations lesson. If a preview server already responds on that port, do not start a duplicate. Stop with Ctrl-C in the server terminal; this unwinds its owned session.

- **Recorded demo** (default) replays verified recordings; no node runs.
- **Live local lab** needs the installed tools. No node starts until you build the baseline. Sequence: build baseline -> induce failure -> choose repair -> apply repair -> verify a fresh payment -> reset/shut down.
- Outbound-liquidity repair is a 100,000-sat Router -> Alice test-channel transfer, verified with a fresh 10,000-sat invoice. Expiry repair pays a newly issued invoice. A failed invoice is never automatically resubmitted.
- Reset stops owned daemons, checks listener release and removes the owned run directory. Evidence receipts stay in private ignored `.lab/`. Stop, idle expiry, failed or cancelled runs go through harness cleanup and keep private diagnostics. Cleanup is reported only from the current run's lifecycle receipt.
- Each live pause expires after **three minutes** to bound idle resources and keep the original invoice fresh; polling does not renew it. Closing a tab does not stop nodes immediately. A server restart does not resume a terminated session; inspect the private receipt rather than assuming an old payment failed.
- Refresh only reads state; it never starts or repeats a mutation. A disconnected browser disables live controls until state is fetched again.
- Dashboard colors (always paired with text labels): cyan/blue channel side balances, striped amber reserve (already part of its side's balance), violet payment amount, coral failure, mint verified success. Channel capacity is counted once per channel; capacity outside the two reported balances is shown as "other allocation", never as spendable.

`python3 scripts/check_dashboard.py` drives one fresh real HTTP-controlled lifecycle per scenario (23 lifecycle assertions each). Evidence: [step-7-live.json](verification/step-7-live.json), [step-8-results.md](verification/step-8-results.md), [step-8-api.json](verification/step-8-api.json), [step-8-gui.json](verification/step-8-gui.json). Architecture: [ARCHITECTURE.md](ARCHITECTURE.md).

**Server boundaries.** Buildless HTML/CSS/JS in `web/` with a Python standard-library HTTP API; no runtime package installs. The API binds only 127.0.0.1; Host and Origin must match its numeric URL; state-changing requests require JSON and a per-server same-origin token. Static paths and live actions are enumerated: clients cannot choose a node, network, RPC target, command or filesystem path. Credentials stay inside the harness. One worker serializes mutations; operation IDs, revisions and bounded idempotency keys reject stale, conflicting or duplicate actions. It is a local development server, not a hosted multiuser service. Never expose it on a public interface.

## Build the static preview

```bash
python3 scripts/web_model.py                                  # regenerate the sanitized recorded bundle
python3 scripts/build_site.py                                 # build dist/ with manifest.json
python3 -m http.server 8780 --bind 127.0.0.1 --directory dist
```

Open `http://127.0.0.1:8780/`. All recordings work without the Python API, Bitcoin Core, LND, credentials or an account; live mode explains it needs the local backend. `dist/` is ignored by Git and regenerable.

- The bundle holds only selected sanitized fields from verified reports: no RPC credentials, raw node IDs, invoices, hashes or preimages. It records source path/SHA-256, capture time, run ID, software versions and lifecycle checks. The historical recordings did not record their producing revision; that field is explicitly null. The browser rejects incompatible or incomplete bundles.
- Exercise-mode answer hiding is a learning interaction, not secrecy; lesson data stays inspectable.
- The builder validates source reports, copies only enumerated frontend assets and fonts (with license), and writes SHA-256 for every packaged file to `manifest.json`. No Python backend, `.lab/`, `.local/`, wallet, credential or raw log is packaged.

**Future deployment (not authorized or selected).** No host, domain, deployment, visibility change or license is decided. Before any launch: finish release-readiness checks (independent walkthroughs, clean setup, accessibility, two browser engines); review license, source visibility and help/source links (they currently point to the private repo); review the exact build and manifest; resolve the unknown producing revision explicitly (never substitute the export commit). Publish only `dist/` on an HTTPS static host, never the loopback API or whole project. Set correct MIME types, `X-Content-Type-Options: nosniff`, a CSP matching the local self-only scripts/styles/fonts/connect policy, and do not cache HTML indefinitely. After deploying, verify the real URL in a fresh browser with no local node services (all flows, wrong choices, reset, help, links, asset requests, provenance) and match files to the manifest. **Rollback:** keep each reviewed build and manifest; deploy to distinct version directories; restore the previous known-good version and re-verify; never rebuild an old release from newer recordings under the same name; fix forward with a new commit and build, preferring revert over history rewriting. None of this has been exercised.

## Isolation and safety

- All run data lives in fresh, marked `.lab/check-*` directories inside the repository. Core RPC/ZMQ and LND peer/gRPC listeners bind only to 127.0.0.1 on temporary ports. Core peer discovery/connections, LND bootstrap and LND REST are disabled. LND TLS and macaroon authentication stay on.
- Test wallets use LND `noseedbackup`, which is only appropriate for disposable wallets.
- The harness never reads `.bitcoin`, `.lnd` or `.lit` production paths and accepts no arbitrary endpoint or data directory. A project lock prevents overlapping runs. No service auto-starts at login or reboot.
- This process isolation is a configuration and data boundary, **not** a container/VM sandbox against malicious executables.
- Successful runs delete their data; archives and tools stay in `.local/`. Failed-run logs and config may stay in `.lab/` and are private. Reviewed evidence is copied explicitly into `docs/verification/`. Never publish raw run directories or credentials.

## Environment and access boundaries

- **Development PC (Ubuntu):** source, Git, dashboard, clients and the disposable regtest lab.
- **Real (mainnet) nodes:** any real node, including one on the same local network, is out of scope. The lab never connects to it or sends it actions, and being on the same network does not authenticate access.
- Failure injection, destructive resets and simulated faults run only in the disposable test environment. Never reuse a production datadir, wallet or volume, or copy a live database as a fixture.
- Any future mainnet use is scoped read-only observation (Inspector, Notebook) once access and collection scope are agreed; tools stay read-only even when they inform an operator's separate action. Merchant/paid-API prototypes start on a test network. Planning documents never authorize automated fund movements; any pilot first needs an objective, permissions, cost limits, data rules and stopping conditions.

**Credential policy.** No seeds, private keys, macaroon contents or authorization headers in chat, repo files, screenshots or logs. Configs reference credential file paths; examples use placeholders. Grant only the read permissions each RPC needs; a read-only macaroon still exposes sensitive business data. A public browser frontend never receives macaroons. Keep test and mainnet credentials separate. Git-ignore secrets, local configs, databases, raw exports, logs and private fixtures before collecting anything. If a credential leaks, follow the installed release's revocation procedure; deleting a copy does not revoke it.

**Before any later mainnet access:** record the node's OS, LND, backend and LiT versions, enabled subservices (Loop, Pool, Faraday, tapd), service owner, data directories and backup procedure without exporting secrets; inspect listeners and firewall before proposing changes; keep findings in a private inventory and publish only a sanitized table. Prefer SSH (verified host key) to run tools there or forward only required API ports; a tunnel does not replace TLS or authentication. Direct LAN RPC needs correct bindings, firewall, routing and certificate subject names (a localhost certificate does not validate a LAN IP); keep certificate checks on and open no router ports. LND and LiT session/superadmin credentials are not interchangeable, and tapd and other subservices may need separate permissions. Acceptance: a wrong certificate fails; bad auth fails without dumping tokens; an authorized read returns identity, network and version; network is checked before collection; a disallowed mutation fails for the diagnostic credential; SSH or node disconnect gives a bounded timeout and useful message; a reviewer can use synthetic mode without a real node. References (planning, October 19, 2026; verify against installed releases): [Lightning Terminal](https://github.com/lightninglabs/lightning-terminal), [LiT API](https://lightning.engineering/api-docs/api/lit/), [node security guide](https://docs.lightning.engineering/lightning-network-tools/lnd/secure-your-lightning-network-node), [LND](https://github.com/lightningnetwork/lnd).

## Troubleshooting

- Every readiness, RPC and shutdown wait is bounded. Funding, opening and payment calls are issued once; a timed-out mutation fails the run rather than being retried. A payment timeout is ambiguous, not proof that funds did not move.
- Port reservation has a small allocation-to-start race; a collision fails startup and can be retried after diagnosis.
- A child that will not shut down gracefully is killed through its owned process handle and fails the run. Unrelated processes are never killed by name.
- Interrupts normally run cleanup, but power loss or SIGKILL can leave owned resources. Check actual process/data ownership before manual cleanup; never use broad kill or delete commands.
- A hard kill during tool activation is outside the rollback guarantee: keep any `.local/install-*` directory until the active tools and record are inspected, then rerun the installer.
- On failure, inspect the private run directory; review logs/config for sensitive data before sharing any of it.

History: tool setup and baseline verified October 19, 2026 ([step-2-code-review.md](verification/step-2-code-review.md)); dashboard and static preview verified October 22, 2026 ([step-8-results.md](verification/step-8-results.md), [project-rename.json](verification/project-rename.json)).
