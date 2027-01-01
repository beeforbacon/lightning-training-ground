# Lightning Training Ground

An interactive, visual training ground for Lightning node operators and managers,
built on real disposable LND regtest nodes. **Failure Lab** is its troubleshooting
section.

*Working name, chosen October 22, 2026; it may change. Open-source regtest
education; licensed under the [MIT License](LICENSE).* Owner: Nathaniel Glasky.
Independent educational project; not affiliated with or endorsed by Lightning Labs.

**Try the recorded demo (no install):** https://beeforbacon.github.io/lightning-training-ground/

## Project update — January 1, 2027

**Shipped:** The demo now versions its stylesheets and scripts to prevent stale files
from hiding node graphics. The lightning bolt stays small even if styles fail to load.
In [Playground](https://beeforbacon.github.io/lightning-training-ground/playground.html),
new nodes avoid existing cables, names no longer skip numbers when you add links,
and the map labels and laptop controls are easier to read.
[View the fixes](https://github.com/beeforbacon/lightning-training-ground/commit/c0e8bdf4fe0170b681ee81554d691a3f1282eebf).

**Planned, not built:** The [Playground roadmap](docs/CURRICULUM.md#playground-development-plan)
proposes local regtest nodes, a per-node `lncli` console, channel and fee controls,
and a map that reflects verified payments. Today’s Playground is still a browser-only
sketch. It does not run nodes, execute commands or send payments.

## What it is

Learners explore how Lightning nodes behave by changing things and watching the
consequences: connections, channels, balances, payments and failures. Every reported node result
comes from real Bitcoin Core and LND nodes, either live on your machine or as
a labeled recording of a real run. The goal is practical operator intuition, not a
textbook or a test.

- **Audience:** prospective and early-stage LND operators first, plus managers.
  Experienced operators, support teams and developers are welcome.
- **Implementation:** LND only for now (pinned LND 0.22.0-beta, Bitcoin Core 31.3).
- **Safety:** live actions run only on disposable loopback regtest nodes. Nothing here
  touches mainnet or a real wallet.

## What's in it

| Area | Page | Reference |
| --- | --- | --- |
| Lightning basics: illustrated concepts before the first lab (Stage 0) | `/basics.html` | [lessons/basics.md](docs/lessons/basics.md) |
| Foundations: nodes, peer connections and channels, with the commands behind each action | `/foundations.html` | [lessons/foundations.md](docs/lessons/foundations.md) |
| Failure Lab: outbound liquidity, disconnected peer, expired invoice | `/` | [lessons/](docs/lessons/) |
| Playground: interactive network sketch | `/playground.html` | [Contributing](CONTRIBUTING.md#playground) |
| Bonus round: could Lightning retire the channel reserve? | (written quiz) | [lessons/bonus-reserve-trivia.md](docs/lessons/bonus-reserve-trivia.md) |
| Overview and help | `/welcome.html`, `/help.html` | |

[Open Playground](https://beeforbacon.github.io/lightning-training-ground/playground.html) to sketch a network in your browser. Trace Alice → Bob, switch off Atlas, then trace again. Swap endpoints to explore the reverse direction. Link costs are symmetric points, not routing fees. The sketch runs no nodes or payments and resets on reload.

Foundations and Failure Lab work in two modes: **Recorded demo** (no installation) and **Live
local lab** (real disposable nodes, after [setup](docs/SETUP.md)).

## Quick start

To start on Overview like the hosted demo, run `python3 scripts/serve_dashboard.py`
and open `http://127.0.0.1:8765/welcome.html`. The local root `/` opens Failure Lab.
In the static build, `index.html` opens Overview and `sandbox.html` opens Failure Lab.
Recorded examples need no LND node.

```bash
python3 scripts/serve_dashboard.py          # then open http://127.0.0.1:8765/
python3 scripts/build_site.py               # static recorded-only build in dist/
python3 -m unittest discover -s tests -q    # regression suite
```

Live mode needs the pinned tools installed under `.local/tools/`; see
[SETUP.md](docs/SETUP.md). The Failure Lab scenarios also run from the command line:
`python3 scripts/run_scenario.py outbound-liquidity --mode exercise` (likewise
`disconnected-peer` and `expired-invoice`).

## Contributing

Issues and pull requests are welcome — whether that's learner feedback,
practitioner review, doc fixes, accessibility testing, or helping build the next
stages in [docs/CURRICULUM.md](docs/CURRICULUM.md). Start with
[CONTRIBUTING.md](CONTRIBUTING.md). For design and accessibility fixes, see
[UI and UX changes](CONTRIBUTING.md#ui-and-ux-changes).

## Known limitations & notices

- **Live local lab** currently supports **Linux x86_64** (pinned native binaries
  in `versions.json`, Python 3.12+, `curl`, and `gpg`). **Recorded demo** mode
  and the static build (`dist/`) work in any modern browser on any OS with no
  node installation.
- **LND only** for now; no hosted multi-user backend, logins, or saved progress.
- **Third-party notices:** bundled Ubuntu fonts in `web/fonts/` are licensed
  under the Ubuntu Font Licence 1.0 (see [web/fonts/LICENSE.txt](web/fonts/LICENSE.txt)).

## Documentation

| Read this | For |
| --- | --- |
| [docs/PROCESS.md](docs/PROCESS.md) | How every piece of work is scoped, built, verified and accepted |
| [docs/CURRICULUM.md](docs/CURRICULUM.md) | What we teach: stages, competency map, lesson status, requirements, scope |
| [docs/LESSON_DESIGN.md](docs/LESSON_DESIGN.md) | How lessons look and behave: principles, design system, lesson template |
| [docs/SETUP.md](docs/SETUP.md) | Install, run and inspect locally |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Code structure |
| [docs/MAINTENANCE.md](docs/MAINTENANCE.md) | Pinned versions, LND updates, claims register, naming, release and licensing |
| [docs/INSPECTOR.md](docs/INSPECTOR.md) | The separate Support Inspector companion |
| [docs/lessons/](docs/lessons/) | One file per activity |
| [docs/verification/](docs/verification/) | Saved evidence from real runs |
| [LICENSE](LICENSE), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md), [AGENTS.md](AGENTS.md) | License (MIT), conduct, contributing, security reporting, rules for AI agents |
