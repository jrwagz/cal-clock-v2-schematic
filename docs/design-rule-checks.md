# Design rule checks

Read this before you edit the board, a rule, a severity, `known-violations.txt` or a check
script. Paths and commands are from the repo root.

- `scripts/check.py` runs these, then compares the findings with
  `known-violations.txt`. New findings fail, and so do listed ones that
  no longer occur. To see KiCad's own report:
  `kicad-cli sch erc --format json --severity-error --severity-warning --exit-code-violations calclock.kicad_sch`
  `kicad-cli pcb drc --format json --severity-error --severity-warning --schematic-parity --refill-zones --exit-code-violations calclock.kicad_pcb`
- **Owner approval is needed** to add a line to `known-violations.txt`, add
  a KiCad exclusion, lower a severity, or loosen a rule. List every change
  to `calclock.kicad_dru`, severities and `known-violations.txt` in the PR.
  Fix a finding before you ask for a waiver.
- `calclock.kicad_dru` overrides Board Setup, even with looser values. Put
  only tighter limits in it, and read its header first. For a new rule, add
  a break in `scripts/break_board.py`.
- Before you commit a board edit, refill the zones and save. Fill only a file
  named `calclock.kicad_pcb` beside its rules: under another name, KiCad
  ignores the solid-pad rules without a message, and the checks refill first.
- Check fab values against the live JLCPCB and PCBWay pages, not from memory.
- `scripts/panel_check.py` holds the panel zones and edge gaps. Keep its
  values the same as `panel-verification.md`.
- Project symbols are in `CalClock.kicad_sym`. No pin may be Unspecified: ERC
  treats that as an error. Give imported symbols real pin types.

## What the checks do not see

`scripts/check.py` does not check part values. On Dec 24, 2026, seven wrong values, each set in both
the schematic and the board, all passed: R1 10k, C4 100nF, C2 6.8uF, R6 510k, R12 33, R3 1M and C6 1nF.
Compare every changed value with [design-decisions.md](design-decisions.md) and the datasheet by hand.
