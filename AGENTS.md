# AGENTS.md

Instructions for AI coding agents (and a quick orientation for anyone else) working in this repository. Humans should also read [CONTRIBUTING.md](CONTRIBUTING.md).

Lightning Training Ground teaches people to run and manage LND nodes. Lessons are backed by real, disposable regtest nodes. Its value depends on one promise: **what the learner sees as a node result really happened.**

## Read before changing anything

1. [docs/PROCESS.md](docs/PROCESS.md): how every kind of work is scoped, verified, recorded and accepted. It wins over any other document.
2. [docs/LESSON_DESIGN.md](docs/LESSON_DESIGN.md): the rules for lessons and learner-facing copy. For any interface change, follow the [Command Center design guide](docs/LESSON_DESIGN.md#command-center-design-guide-for-contributors-and-agents) before editing.
3. [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): code structure and the coding standard.
4. [docs/CURRICULUM.md](docs/CURRICULUM.md): stages, lesson scopes and the competency map.

Do not duplicate those rules elsewhere; link to them.

For Playground changes, follow the [Playground checklist](CONTRIBUTING.md#playground) and [architecture](docs/ARCHITECTURE.md#shape). Preserve the boundary between a browser sketch and observed regtest evidence.

## Hard rules

- **Never fake evidence.** Don't present invented command output, node state, balances, errors or timings as observed. Real results come from the regtest lab and its capture scripts. Illustrations and models are labeled as illustrations.
- **Regtest only.** Never connect to, configure, or send any action to a mainnet or testnet node, and never use real funds or real addresses.
- **No secrets.** Seeds, private keys, macaroons, authorization headers and passwords never appear in tracked files, recordings, logs, screenshots, issues or pull requests.
- **Evidence files are byte-exact.** Don't edit or reformat `docs/verification/`, `web/recordings/` or `fixtures/` by hand. Regenerate them with the scripts that produce them.
- **Pinned versions** in `versions.json` change only through the update procedure in [docs/MAINTENANCE.md](docs/MAINTENANCE.md).
- **No new runtime dependencies.** The app is Python standard library plus plain browser HTML, CSS and JavaScript: no frameworks, bundlers, CDNs or package installs at runtime unless the maintainer approves a proposal first.
- **Stay in scope.** One kind of work per pull request (see PROCESS.md). New lessons and substantial changes need an approved issue first. Note anything outside the scope as deferred instead of doing it quietly.
- **Never claim acceptance.** Passing tests are not acceptance. Only the maintainer accepts work.

## Checks before you submit

Run the common gate from [docs/PROCESS.md](docs/PROCESS.md#common-gate-every-kind). None of these need a running node:

```sh
python3 -m unittest discover -s tests -q
uvx ruff@0.17.8 format --check . && uvx ruff@0.17.8 check .
npx --yes prettier@3.10.3 --check "web/**/*.{js,css,html}"
git diff --check
```

Report what you ran and what you could not run. An attempted check is not a pass.

## Learner-facing copy

Plain language, short sentences, and introduce a term only where it becomes useful. Say "Bitcoin" (or "the Bitcoin blockchain" when the ledger itself is meant), not a bare "blockchain". CSS uses the tokens in `web/shared/tokens.css`, not new colour literals.

## Disclosure

State in the pull request that an AI agent helped, which parts it wrote, and what a human verified.
