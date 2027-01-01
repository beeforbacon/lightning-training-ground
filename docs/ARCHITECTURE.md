# Lightning Training Ground: Architecture

How the code is built and the coding standard every change follows. Lesson behavior and
evidence live in [lessons/](lessons/); the way of working in [PROCESS.md](PROCESS.md).

## Shape

Two runtimes, no third-party code at run time:

- **Python 3.12+ standard library** drives project-local, pinned Bitcoin Core and
  standalone LND binaries through their CLIs (see [SETUP.md](SETUP.md) and
  [decision 0001](MAINTENANCE.md#decision-0001-project-local-native-standalone-lnd)).
  Integrated LiT was evaluated and deferred: the lessons need none of its other
  services. An existing LiT install is an experience reference, never a fault target.
- **A browser** runs a buildless plain HTML/CSS/JS frontend. No framework, no bundler.

`web/playground.html`, `playground.css` and `playground.js` implement a browser-only graph sketch. Nodes and weighted, undirected links live in memory. The path search excludes disabled nodes and links and minimizes the sum of positive integer costs. The sketch is independent of the live controller and recordings. See [Playground contribution checks](../CONTRIBUTING.md#playground).

The prepared live lab topology is fixed: Alice → Router → Bob on disposable loopback regtest nodes that the
project starts, owns and removes. No real node is ever a target; no arbitrary RPC,
configuration or shell input is accepted anywhere.

Two ways to show a lesson, one presentation model (`web_model.py`):

- **Recorded**: the static build (`build_site.py`) serves recordings derived from saved,
  re-runnable evidence, with a SHA-256 manifest. It never contains the live server or
  private run data, and makes no API request (`data-static-build` on `<html>`).
- **Live**: `serve_dashboard.py` runs on loopback and drives real nodes one action at a
  time, showing a change only after the nodes confirm it. The command line and the live
  server call the same scenario code; neither duplicates it.

## Module map (`scripts/`)

Lab lifecycle and guards
- `lab_runtime.py`: owned process lifecycle (start, wait, stop, cleanup receipt), regtest
  and config guards, integrity checks, the lab lock, `LabNotStarted`, private `rpc.log`.
- `common.py`: hashing, locks, private file creation, atomic and evidence-safe JSON
  writes, `require()`, and `cli_main()` (signals become interrupts so cleanup runs).
- `install_tools.py`: verifies and installs the pinned binaries, without root.
- `topology.py`: node names and selectable peer pairs, defined once.

Workflows on owned nodes
- `check_baseline.py`: fund, open channels, pay through Router; the `lightning()` client.
- `outbound_liquidity.py`, `peer_and_expiry.py`: the three Failure Lab scenarios
  (precondition, induce, observe, repair, verify). Only the disconnect scenario and the
  foundations lesson set a fixed reconnect backoff (`LESSON_BACKOFF_SECONDS`).
- `foundations.py`: the F1 peer-exploration controller and its recording builder.
- `command_trace.py`: observed `lncli` invocations and their public projection (C1).
  Live traces cap at 128 calls and declare omissions; recordings reject incomplete ones.
- `observer_evidence.py`, `build_fixtures.py`: observer-limited evidence for the future
  Inspector. Its boundary (read-only, never a lab target, no probabilities without a
  calibration gate) is in [INSPECTOR.md](INSPECTOR.md).

Presentation and serving
- `catalog.py`: authored lesson text; never treated as observed evidence.
- `web_model.py`: allowlisted presentation of observed phases, shared by both modes.
- `live_activity.py`: base class for both live activities: request envelope, retry
  replay, stale-state rejection, revisioned updates, cleanup receipt, shutdown.
- `serve_dashboard.py`: loopback HTTP server, Host/Origin/token checks, the Failure Lab
  controller, and mutual exclusion between activities. It keeps Python in memory:
  restart it after Python changes (web files are re-read per request).
- `site_assets.py`: the one list of web assets, used by the server and the static build.
- `build_site.py`: the static recorded build. Local CSS and JS URLs get a content-derived
  `?v=` key at build time so a cached stylesheet cannot mask changed graphics. Keep
  intrinsic logo dimensions on each page even when the stylesheet is unavailable.
- Playground places new nodes away from existing nodes and cable segments. Display
  names are independent of internal link IDs. At fit zoom, the map compensates for
  shrinking labels; use zoom controls for dense sketches.

Entry points that create evidence (each runs only on disposable regtest nodes)
- `check_stack.py`, `check_baseline.py`, `check_reliability.py`, `run_scenario.py`.
- `check_dashboard.py`, `check_foundations_commands.py`: drive the live server over real
  HTTP through `live_api.py`, the way the browser does.

## Frontend (`web/`)

- Pages: `welcome.html` (overview), `basics.html` + `basics.js` (Stage 0 concept
  illustrations; no API calls), `index.html` + `app.js` (Failure Lab), `foundations.html` +
  `foundations.js` (F1), `help.html`.
- `shared/tokens.css` holds every colour, font stack and text size; `style.css` and
  `foundations.css` use only these variables.
- `shared/dom.js`, `shared/api.js`, `shared/format.js`: classic deferred scripts that
  expose one namespace, `window.LTG`. Page scripts keep their own lesson logic.
- New web files go in `site_assets.py`; a test fails otherwise.

## Invariants

- Evidence: a failed capture writes `*.failed.json` beside the last good report and
  never replaces it. Writes are atomic. Per-run `.lab/last-*-run.json` files are
  cleanup receipts, not evidence.
- Ownership: the lab lock serializes all node work. Owned processes are recorded with
  PID, start time and executable, and stopped even after a second interrupt.
- Privacy: learner-facing messages are fixed strings; exception text, stderr and paths
  stay in private `.lab` files. Recordings carry no pubkeys, addresses or macaroons.
- Live state: every change bumps `revision`; actions echo the current `operation_id`
  and `revision`, except Stop, which needs only the operation.
- Desktop is the primary target; phones are not a priority (LESSON_DESIGN.md).

## Lesson-specific evidence notes

- Expired invoice: LND rejects the payment at the RPC with a null payment failure reason
  and no payment record. The narrow, pinned error-description match is gated by decoded
  and receiver timestamps, an unpaid receiver invoice, unchanged active channels, no
  sender history before or after, and settlement of a fresh invoice. The replacement
  invoice is created at repair and that exact invoice is verified later.
- Disconnection and reserve depletion can produce the same payment failure enum, so the
  observed context always stays attached. These are controlled lessons, not an
  operational inference engine or calibration dataset.

## Coding standard

Tools are dev-only and pinned; nothing is installed into the project:

```
uvx ruff@0.17.8 format . && uvx ruff@0.17.8 check .
npx --yes prettier@3.10.3 --write "web/**/*.{js,css,html}"
```

Configuration lives in `pyproject.toml` and `.prettierrc.json`. Line length 100; the
formatter owns line length, so long string literals are allowed.

Python
- Standard library only. Target the oldest supported version (3.12) and run the tests
  on it as well as the current one; formatters can introduce newer syntax.
- A module docstring's first line states the module's single purpose.
- Errors: `ValueError` for invalid input or a failed precondition, `RuntimeError` for
  "not ready or failed, may retry", `Conflict` (HTTP 409) for state conflicts. Never
  `assert` for runtime checks; use `require()`.
- Entry points use `cli_main()`. Progress goes to stderr; JSON to stdout or files.
- Evidence is written with `write_evidence()` or `write_json_atomic()`.
- Closures in loops bind loop variables explicitly (`lambda alias=alias: ...`).
- Shared names live in the module that owns them (`topology.py`, `site_assets.py`,
  `live_activity.py`); never copy them.

JavaScript, CSS, HTML
- Plain classic scripts with `'use strict'`, no dependencies; build DOM with
  `LTG.dom.element`, never `innerHTML` with data.
- Relative URLs only (`api/...`, `recordings/...`).
- Colours, fonts and sizes come from `tokens.css`; no new hex literals.
- Accessibility: never disable or hide the focused control without moving focus;
  status text goes into a persistent polite live region; learner text is at least
  9 px at desktop width.

Tests
- For a behavior change, write the test first and check it fails without the change.
- A restructuring commit proves no change: tests pass, recordings rebuild
  byte-for-byte, and pages are pixel-identical (headless Chrome at 1440 and 375 px).

## Next structural step

A shared Failure Lab scenario skeleton (one payment-helper module and a common
precondition, induce, observe, repair, verify contract) waits for fresh captures of
all three scenarios, because the saved evidence predates the current code.

## Decisions

Record a decision in [MAINTENANCE.md](MAINTENANCE.md) with date, question, options,
choice, reason, evidence, consequences, and when to revisit. Keep it small.
