# Contributing to Lightning Training Ground

Welcome! Lightning Training Ground is an open-source, MIT-licensed training ground for people learning to run and manage LND nodes. **Issues and pull requests are welcome** — this is meant to be built with the community, not by one person alone.

The maintainer is [@beeforbacon](https://github.com/beeforbacon). All participation follows our [Code of Conduct](CODE_OF_CONDUCT.md).

## Where to jump in

You do **not** need Bitcoin Core or LND installed to contribute to docs, tests, Stage 0 illustrations, or frontend polish.

### Good first contributions (no LND install needed)
- **Learner feedback:** try `/basics.html`, `/foundations.html`, or Failure Lab in Recorded mode and open an issue wherever something confused you.
- **Practitioner review:** if you run production LND nodes, review the operator guidance ("On your node" cards, thresholds, caveats) and flag anything inaccurate or misleading.
- **Docs and copy:** fix typos, broken links, or unclear wording. Remember the copy rule: plain language, short sentences, and say "Bitcoin" or "the Bitcoin blockchain" (not a bare "blockchain").
- **Browser & accessibility testing:** test on Firefox, Safari, mobile viewports, or with keyboard/screen-reader navigation and report or fix issues.

### Larger contributions (open an issue first)
- **New lessons:** see the stage roadmap in [docs/CURRICULUM.md](docs/CURRICULUM.md) (for example, Stage 2 / F2: *Channels and where funds live*). Fill out the lesson template in [docs/LESSON_DESIGN.md](docs/LESSON_DESIGN.md) in a `lesson_idea` issue and wait for scope agreement before writing code.
- **New Failure Lab scenarios or LND/Bitcoin Core version upgrades:** follow [docs/PROCESS.md](docs/PROCESS.md) and [docs/MAINTENANCE.md](docs/MAINTENANCE.md).

## Before you start

1. For anything bigger than a small bug or doc fix, **open an issue first** and wait for scope agreement. This saves you from building something that can't be merged.
2. Read [docs/PROCESS.md](docs/PROCESS.md) (kinds of work and verification gates).
3. Lesson work follows [docs/LESSON_DESIGN.md](docs/LESSON_DESIGN.md); code follows [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) (**no new runtime dependencies** — Python 3.12+ standard library and plain HTML/CSS/JS only).

## Local setup

Python 3.12+ and a browser are all you need for tests, static builds, and Recorded mode:

```sh
python3 -m unittest discover -s tests -q
python3 scripts/serve_dashboard.py      # open http://127.0.0.1:8765/
python3 scripts/build_site.py           # builds static recorded demo in dist/
```

For live regtest mode and capturing new evidence (Linux x86_64), see [docs/SETUP.md](docs/SETUP.md). Everything runs on loopback with disposable regtest data.

## Pull requests

- Keep each PR to **one kind of work** (`lesson`, `revision`, `maintenance`, `refactor`, or `docs`) and one topic.
- Run the **common gate** before submitting and report what you ran (and anything you couldn't run):
  ```sh
  python3 -m unittest discover -s tests -q
  uvx ruff@0.17.8 format --check . && uvx ruff@0.17.8 check .
  npx --yes prettier@3.10.3 --check "web/**/*.{js,css,html}"
  git diff --check
  ```
- Include screenshots for visible UI changes.
- Update the docs your change touches in the same PR.
- **Never fake evidence.** Real node results come from capture scripts on fresh regtest nodes; never hand-edit `docs/verification/`, `web/recordings/`, or `fixtures/`.
- **Never include secrets** (seeds, keys, macaroons, auth headers, passwords) or anything from a mainnet node.

## Using AI tools

AI assistance is welcome, with conditions:

- You are responsible for every line you submit and must understand it.
- State in the PR which parts an AI tool wrote and what you verified yourself.
- Don't submit output you haven't run, or explanations you haven't checked.
- Coding agents should follow [AGENTS.md](AGENTS.md).

## Review

The maintainer reviews for correctness, learning value, maintainability, and real evidence. Passing checks is required, not automatic acceptance. Contributors are credited.

## Security

Don't report security problems in public issues. See [SECURITY.md](SECURITY.md).
