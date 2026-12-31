# HUB75 CalClock V2: instructions for coding agents

**Visibility: PUBLIC.** This repo holds the KiCad 10 design of an ESP32-S3 board that plugs onto a
64x32 HUB75 LED panel to make a calendar clock, with the scripts that check, price and package it.
Everything here is public, pull requests and comments too: no names, personal details, home paths or secrets.

## Layout

| Path | Holds |
|---|---|
| `calclock.kicad_*`, `{power,mcu,hub75,peripherals}.kicad_sch`, `CalClock.kicad_sym`, `CalClock.pretty/` | The design: the source of truth |
| `calclock.kicad_dru`, `known-violations.txt`, `netlist-check.txt` | Board rules, accepted findings, expected netlist |
| `BOM.md` | The source of truth for parts |
| `renders/`, `3dmodels/`, `calclock-*.svg`, `calclock-placement.pdf` | Generated pictures, and the 3D models they use |
| `scripts/`, `cost/` | Checks, fabrication files, routing, releases; price data |
| `firmware/board-test/` | The firmware for testing a new board, not the clock's own, and the guided test of a board |
| `docs/`, `README.md`, `layout-notes.md`, `panel-verification.md`, `hub75-timing.md` | Documents |
| `build/` | Script output. Git ignores it |

Read these when the task needs them:

- [docs/placement-constraints.yaml](docs/placement-constraints.yaml): before you explore or change placement, board size or outline. The one place for what is fixed, how sure we are, and what is free. `uv run scripts/constraints.py [BOARD]` checks a board against it.
- [docs/design-decisions.md](docs/design-decisions.md): before you propose or change anything in the design. Pin map, circuit, parts and fab standards, open items.
- [docs/enclosure-requirements.md](docs/enclosure-requirements.md): before you design, change or check the case, and before you move anything that the case has to follow.
- [docs/board-changes.md](docs/board-changes.md): before a pull request that changes the schematic, parts, placement, routing or cost. Renders, pictures, fabrication files, version, cost.
- [docs/design-rule-checks.md](docs/design-rule-checks.md): before you edit the board, a rule, a severity, a waiver or a check script.
- [docs/kibot-and-kigit.md](docs/kibot-and-kigit.md): before you use KiBot or make a design diff. Two unrelated tools are called `kigit`.
- [docs/kicad-agent-setup.md](docs/kicad-agent-setup.md): on a new machine, and before you edit with the KiCad MCP server. Install, write mode, a safe place to play, traps.
- [docs/prototype-repairs.md](docs/prototype-repairs.md): when a prototype does not work. Faults, tests, smallest repairs.
- [docs/thermal-camera.md](docs/thermal-camera.md): at the bench with a thermal camera. Calculated pictures of a good board, hot places and their likely faults.
- [scripts/routing/README.md](scripts/routing/README.md): before you move a part or re-route. Re-routing discards all copper on the board.
- [cost/README.md](cost/README.md): before you change a price or read a cost change.
- [cost/requirements.yaml](cost/requirements.yaml): before you swap a part or suggest one. What each BOM line must do, and what could replace it.
- [hub75-timing.md](hub75-timing.md): for HUB75 clock limits, starting firmware settings and display troubleshooting.
- [firmware/board-test/README.md](firmware/board-test/README.md): before you change or load the board test firmware. After a pin of U3 moves, run its `gen_pins.py`.
- [firmware/board-test/guided-test.md](firmware/board-test/guided-test.md): before you test a board, and before you change a number or an instruction in the test plan or in `panel-verification.md`: `steps.toml` quotes them.
- [README.md](README.md): for the sheets, the version rules and the release steps.

## Run and test

Run from the repo root. You need [uv](https://docs.astral.sh/uv/), and KiCad 10.0.9 or later for the design check.
If KiCad is not in the macOS default place, set `KICAD_CLI` and `KICAD_PYTHON`.

Full design check, about 10 seconds. CI runs it on every pull request, and `scripts/constraints.py`, which alone checks the exact place of the window:

```sh
uv run scripts/check.py
```

The same in a sandbox that cannot read the home folder. Keep it on one line:

```sh
export KICAD_CONFIG_HOME="$PWD/build/kicad" && mkdir -p "$KICAD_CONFIG_HOME/10.0" && cp /Applications/KiCad/KiCad.app/Contents/SharedSupport/template/*-lib-table "$KICAD_CONFIG_HOME/10.0/" && uv run scripts/check.py
```

Fast script tests, without KiCad:

```sh
uv run --python 3.13 --with pyyaml==6.0.3 --with shapely==2.1.2 --with numpy==2.3.5 --with scipy==1.17.1 python -m unittest discover -s scripts/tests -v
```

Cost report, without KiCad. It compares with `origin/main`, so fetch first:

```sh
uv run scripts/cost_report.py
```

Layout score, needs KiCad. Add `--base REF` to compare with another commit:

```sh
uv run scripts/score/report.py
```

## Deploy

Merging a changed `VERSION` to `main` publishes a GitHub release with the order files
(`.github/workflows/release.yml`). Other merges publish nothing. `uv run scripts/release.py` builds the same
package in `build/release/`. Order boards only from that package, never from KiBot's files.

## Secrets

None in the repo, and no script needs one. The workflows use only GitHub's own `github.token`.
Never commit a key, a login or a `.env` file.

## Rules

### How changes are made

- Agents do not commit or push to `main`, and do not edit the main checkout.
- Make every change on a branch in its own worktree, and send it through a pull request.
- Whoever opens a pull request owns it until it is ready to merge: fix red checks and answer reviews.
- Builders do not merge. The coordinator or the owner validates and merges, by squash, after reading the diff,
  rerunning the checks on the pull request merged with `main`, and mutation-testing new logic.
- The owner's own manual commits are not covered by these rules.
- Start read-only, and write only in your worktree. Commit before and after each change, so that every edit can be
  compared and reverted.
- In KiCad Python, a wrong call ends the process without an error message. Use `board.Delete(item)`, not
  `board.Remove(item)`. Fill `zone.Outline()` in place, never `zone.SetOutline()`. Write
  `pcbnew.LoadBoard(p) or sys.exit(...)`. Never hide stderr or the exit code: 139 means crashed, not clean.

### What needs the owner's yes

Get the yes before the change is built or merged. If your task does not state it, stop and ask.

| Needs the owner's yes | Routine |
|---|---|
| `*.kicad_*`, `CalClock.pretty/`, `3dmodels/`, `fp-lib-table`, `sym-lib-table` | `scripts/`, except as listed on the left |
| `netlist-check.txt`, `BOM.md`, `renders/`, `VERSION` | `cost/` |
| `.github/`, `.claude/`, `.mcp.json`, `calclock.kibot.yaml`, `scripts/release.py` | `docs/`, except a locked decision |
| Any line added to `known-violations.txt` | Other Markdown |
| Any loosened check in `scripts/check.py`, `scripts/panel_check.py`, `scripts/break_board.py`, `scripts/routing/netcheck.py` or `scripts/tests/` | |
| `calclock-*.svg`, `calclock-placement.pdf`, `LICENSE.txt` | |
| Any locked decision in `docs/design-decisions.md`, any hard constraint in `docs/placement-constraints.yaml` | |

A KiCad exclusion, a lower severity, a looser rule, a KiBot ERC or DRC filter, a switch from our scripts to KiBot,
and making either `kigit` tool a gate also need it.

### Design

- If a decision conflicts with something you find, stop and flag it. Do not change the design silently.
- Keep net names stable: firmware and `BOM.md` refer to them.
- After any schematic or board edit, run `uv run scripts/check.py` and quote its finding counts by type in the pull
  request. Fix a finding before you ask for a waiver.
- Change `netlist-check.txt` only by hand, and only for a deliberate net change.
- Update `BOM.md`, `renders/` and `calclock-placement.pdf` in the same pull request as the parts or placement.
- A change to the schematic, placement, routing or silkscreen raises `VERSION`, or the pull request says why not.
  Never type the version anywhere else: run `uv run scripts/release.py --stamp`.
- Check fab values against the live JLCPCB and PCBWay pages, not from memory.
- Never change a price without its source and date.
- Never run KiBot on the repo folder, and never run a bare `pip install kigit` or `uvx kigit`.
