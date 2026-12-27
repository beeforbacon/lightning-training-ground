# How we work: project process

The single process for every kind of work in this project: lessons, revisions, LND
updates, refactors and docs. Accepted by Nathaniel on October 22, 2026. If another
document disagrees with this page, this page wins.

## Roles

- **Nathaniel (owner and maintainer):** approves scope, reviews diffs, does hands-on testing and
  gives acceptance. Only explicit words from him accept a checkpoint.
- **Builders (Hermes, other agents, outside contributors):** propose, build,
  verify and document. Outside contributors start from
  [CONTRIBUTING.md](../CONTRIBUTING.md); agents from [AGENTS.md](../AGENTS.md). A builder never accepts their own work, and a passing
  test is not acceptance.
- **Practitioner reviewer (to be found):** someone who runs production nodes
  reviews operator guidance ("On your node" cards, thresholds, procedures)
  before it is presented as advice.
- **Learners:** a small learner test before a lesson pattern is reused (see
  [lesson design](LESSON_DESIGN.md)).

## Kinds of work

Every piece of work is one of these. Each has its own starting point and
"done" gate.

| Kind | Starts with | Extra gate (on top of the common gate) |
| --- | --- | --- |
| **Lesson** | Filled lesson specification ([lesson design](LESSON_DESIGN.md)) naming its competencies from the [competency map](CURRICULUM.md#competency-map) | Capture script run on fresh nodes; recording built from it; "On your node" commands checked on the pinned version; learner test before copying the pattern |
| **Revision** | Numbered findings: confirmed problem vs improvement | Every finding closed or explicitly deferred; recordings re-captured if behavior or evidence changed |
| **Maintenance** (LND / Bitcoin Core update) | Update record (component, old → candidate, release notes, urgency) | [Update ingestion](#lnd-and-bitcoin-core-update-ingestion) below |
| **Refactor** | Short statement of what changes and what must not | Behavior preserved: tests are not weakened, recordings are byte-identical unless re-captured, live checks run for any touched harness code |
| **Docs only** | The doc's purpose | Links and claims checked; version-specific claims registered |

## The lifecycle (same for every kind)

1. **Scope.** Write down in a few lines what is in, what is out and the
   acceptance criteria. Nathaniel approves it before building starts. Anything
   outside the scope is noted as deferred, not done quietly.
2. **Build.** Work in small steps on the working branch. Tests change together
   with the code they cover.
3. **Verify.** Run the common gate plus the extra gate for this kind of work.
   Real-node runs use only disposable loopback regtest nodes, and only as many
   runs as approved. Never touch a mainnet node. An attempted check is not a
   pass; report it as attempted.
4. **Record.** Write the record in the document that already owns the subject.
   For a lesson, that is its file in [lessons/](lessons/) (a short "Revision
   history" entry). For an LND update, it is [MAINTENANCE.md](MAINTENANCE.md).
   Do not create a new file per checkpoint. The record covers:
   - what changed and why
   - verification, with real commands and results
   - what was not verified
   - what is deferred

   For outside contributions, put review notes in the PR. The maintainer
   handles the private handoff.
5. **Review.** Report to Nathaniel: what changed, checks and results,
   limitations or blockers, and the proposed next step. He reviews the diff and
   does hands-on testing. Where relevant, add a learner test or practitioner
   review.
6. **Accept.** Nathaniel gives explicit acceptance. The maintainer records it
   in the status table in [CURRICULUM.md](CURRICULUM.md). Until then the work is
   "awaiting acceptance", however green the tests are. Do not start the next
   checkpoint before acceptance.
7. **Commit.** Use one local commit per piece of work, with a message naming
   it. Do not mix kinds of work in one commit (for example, a revision and a
   refactor). Outside contributors push to their forks and open a PR against `main`.
   Agents working in the maintainer’s checkout push only when Nathaniel asks.

### Common gate (every kind)

- `python3 -m unittest discover -s tests -q` passes, and no test was weakened to
  make it pass. When Python syntax changed, it also passes on Python 3.12
  (`uv run --no-project --python 3.12 python -m unittest discover -s tests -q`).
- Style: `uvx ruff@0.17.8 format --check .`, `uvx ruff@0.17.8 check .` and
  `npx --yes prettier@3.10.3 --check "web/**/*.{js,css,html}"` are clean
  ([coding standard](ARCHITECTURE.md#coding-standard)).
- `node --check` on changed JS, `git diff --check`, and `python3 scripts/build_site.py`
  (or the temporary-directory build the tests do) succeed.
- No credentials, seeds, macaroons, raw pubkeys or private paths in tracked
  files or recordings.
- Learner-facing claims that depend on a version are in the
  [claims register](MAINTENANCE.md#version-specific-lesson-claims).
- Docs touched by the change are updated in the same piece of work.

## Evidence rules (never relaxed)

- Show nothing as a real result, state or timing unless it was observed.
  Models and illustrations are labeled as such.
- Recordings come from scripts anyone can re-run. Each recording names its
  script, versions and run, and the build rejects incomplete evidence.
- A recorded replay is always labeled as recorded. Live mode shows a change
  only after the nodes confirm it.
- A failed capture never overwrites the last good evidence.

## LND and Bitcoin Core update ingestion

The detail (compatibility record, candidate testing, signatures) is in
[MAINTENANCE.md](MAINTENANCE.md). The minimum path:

1. **Notice.** Check releases at least before each release of this project and
   whenever a security advisory appears. Record the check even if the outcome
   is "no change".
2. **Decide.** Read the release notes. Note anything touching the RPCs, flags or
   behaviors in the claims register. If nothing applies and there is no
   security reason, record "deferred" with a revisit date.
3. **Try.** Pin the candidate in a separate branch and verify artifact
   checksums and signatures. Use fresh disposable regtest only.
4. **Re-run everything that produces evidence:**
   - `check_stack.py`, `check_baseline.py`
   - `run_scenario.py` for each Failure Lab scenario
   - `check_dashboard.py` (HTTP lifecycle for all three scenarios)
   - `check_foundations_commands.py`
   - `web_model.py` (rebuilds the Failure Lab recordings from evidence)
   - the unit suite, a static build and a browser smoke check

   Know which scripts write tracked evidence (for example `check_dashboard.py`
   writes `docs/verification/step-8-api.json`). Regenerated evidence is reviewed
   in the diff like code.
5. **Re-check every claim in the register** against the new version, using
   `--help` output, observed runs or source. Update the "verified on" column.
6. **Promote or roll back together.** Move the pin, regenerated recordings,
   changed copy, register and compatibility table in one commit. If something
   broke, keep the old pin and record why. If evidence points to an LND bug,
   follow [suspected LND bugs](#suspected-lnd-bugs).

An update is a **Maintenance** piece of work and goes through the same
lifecycle, including Nathaniel's acceptance.

## Suspected LND bugs

A real LND bug takes priority over new features: pause the affected work and
prepare it for upstream.

1. **Record:** the symptom, exact LND/lncli and Bitcoin Core versions, artifact
   provenance, command or RPC, expected and actual behavior. Rule out our
   harness, an expected rejection, a documentation mismatch or an ambiguous
   timeout first.
2. **Reproduce** in fresh disposable regtest with official binaries. Reduce it
   until it reproduces without our application. Never use mainnet.
3. **Check upstream:** docs, source, release notes and existing GitHub issues.
   Where practical, compare with the candidate release in a separate
   installation. Never silently change the project's pins.
4. **Draft the issue locally:** title, minimal numbered commands,
   expected/actual, versions, frequency/sample size, sanitized evidence and
   references. No credentials, seeds, preimages, real invoices, private logs or
   production identifiers.
5. **Patch if understood:** an upstream-compatible fix with a regression test,
   following LND's current contribution guidelines.
6. **Report** to Nathaniel at the checkpoint. Preparing an issue does not publish
   it.

Keep it labeled "suspected" until evidence supports attribution. A failing test
in our code is not an LND bug: the Step 6 null-HTLC and permission-error problems
were our exporter's defects.

## Contributing upstream (LND and related projects)

- Use the pinned upstream release when finding a problem. Then search existing
  issues and pull requests, and check the development branch for a fix.
- Read the target repository's CONTRIBUTING and AI-use policies first. Discuss
  substantial behavior changes before writing a large patch.
- Submit one focused change: a minimal reproduction with no private data,
  expected vs actual behavior, and relevant tests.
- Report a submitted PR as submitted, not merged. Don't file low-value issues or
  mass-submit AI-generated patches.
- Report suspected vulnerabilities through the project's security policy, never
  as a public issue.
- **AI assistance:** AI may help draft code and explanations. Nathaniel must be
  able to explain, reproduce and defend every change submitted upstream under
  his name, and must follow each repository's disclosure rules.

## Visibility

Development is private. Release readiness does not authorize changing repository
visibility, choosing a license or publishing a website. Those are separate
decisions by Nathaniel (see [MAINTENANCE.md](MAINTENANCE.md)).

## Keeping docs lean

- **Create a new document only when no existing one fits.** Prefer a section or
  a table row in the document that owns the subject.
- **Public lesson status** belongs in the status table in
  [CURRICULUM.md](CURRICULUM.md). Other documents describe; they don't carry
  status or "paused/awaiting" paragraphs.
- **Each document states its single purpose in its first line.**
- **Remove what doesn't add value to the project** (Nathaniel, October 22, 2026):
  dead code, superseded scripts, stale docs. Git keeps the history.
- **History lives in git and `docs/verification/`.** Docs keep only what is
  currently true.
- Create a reusable code framework only after a pattern has appeared in two or
  three real lessons.

Document map: [README](../README.md) (start here) · [Contributing](../CONTRIBUTING.md) · this page (how we work) · [CURRICULUM](CURRICULUM.md) (what we teach) ·
[LESSON_DESIGN](LESSON_DESIGN.md) (how lessons look and behave) · [SETUP](SETUP.md)
(run it) · [ARCHITECTURE](ARCHITECTURE.md) (code structure) ·
[MAINTENANCE](MAINTENANCE.md) (versions, updates, release) ·
[INSPECTOR](INSPECTOR.md) (companion project) · [lessons/](lessons/) (one file per
activity) · [verification/](verification/) (evidence).
