# Design rule checks

Read this before you edit the board, a rule, a severity, `known-violations.txt` or a check
script. Paths and commands are from the repo root.

- `scripts/check.py` runs these, then compares the findings with
  `known-violations.txt`. New findings fail, and so do listed ones that
  no longer occur. To see KiCad's own report:
  `kicad-cli sch erc --format json --severity-error --severity-warning --exit-code-violations calclock.kicad_sch`
  `kicad-cli pcb drc --format json --severity-error --severity-warning --schematic-parity --refill-zones --exit-code-violations calclock.kicad_pcb`
- The other checks refill the pours in memory. So SAVED in `scripts/check.py` runs DRC once more without `--refill-zones`, and
  fails on each finding that a refill removes, and on each pour without copper in the file. Refill the zones and save. It cannot be
  waived. It does not see a stale pour that causes no finding; `scripts/fab_outputs.py` refills before it plots, so the order files are right.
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
- `scripts/panel_check.py` holds the panel zones and edge gaps. A unit test compares them with
  [placement-constraints.yaml](placement-constraints.yaml), the place to look up any placement limit.
- `scripts/copper_paths.py` (PATHS in `check.py`) finds leftover copper, and 5 V and 3.3 V paths that are thinner than their
  current needs (`need_mm`, from IPC-2221 for 1 oz copper) or hang on one via. A new load needs a line in its `PATHS` table
  with its current and width; a path from 0.3 A must not use one via alone.
- `scripts/pad_copper.py` (COPPER in `check.py`) checks how each pad joins its pour, and that the hole of each via is at least 0.10 mm
  (`HOLE_TO_PASTE`) from each pad with solder paste, also of its own net, where DRC is silent. A hole may lie wholly in a ground pad that `SOLID` lists for heat.
- LAYOUT in `scripts/check.py` runs `scripts/score/gate.py` and fails when a layout-score limit for ground or vias, the keys in `gate.BLOCKING`, is missed. The other layout-score limits stay report only in `scripts/score/report.py`.
  A ground via counts only if copper on the side of the pad joins it to the pad. C2, C9, D1, U4 and U5 need two such vias at each ground pad in `VIA_PADS` (`scripts/score/parts.py`), so that one cracked via does not cut them off.
- DRAWING in `scripts/drawing_check.py` reports every schematic wire drawn through a symbol body. It never fails;
  correct the drawing with the next schematic change.
- `scripts/circuit_check.py` (CIRCUIT in `check.py`) checks the `PULLS`, `PULL_RANGE`, `EN_CAP_RANGE`,
  `ADC_FILTERS`, `ADC_CAP_MIN`, `POINT_TO_POINT`, `NO_CAPACITOR`,
  `I2C_NETS`, `I2C_RANGE`, `BUFFERS`, `BUFFER_INPUT_PINS`, `BUFFER_POWER_PINS`, `SUPPLY`, `SUPPLY_EXEMPT`,
  `SUPPLY_EXTRA_NETS`, `JOINED` (button legs that are one contact), `POLARITY` (pin 1 of the parts with a plus or a band), `TESTPAD_NETS` and `TESTPAD_USB_PREFIX` tables against the netlist.
- `scripts/value_check.py` (VALUES in `check.py`) rejects chip parts smaller than 0805, empty values, and
  capacitor MPNs with a Y5V or unknown dielectric.
- `scripts/tests/test_board_file.py` holds nine decisions about the board and project: the board name text, printed part names, fitted through-hole parts, the part numbers in `DECIDED`, the smallest drills of J2 and J4 (`DRILL`), the solder paste and the heat holes under U3, the USB net class and the core layer. A new through-hole part needs an entry in `THROUGH_HOLE`.
  `DECIDED` lists the parts that have a twin with the same pads and another pin order, gain or limit. **Another part there needs the owner's yes and a read data sheet**, not only a new line.
- `scripts/tests/test_printed_names.py` compares the names printed at the test pads, J2, J6, BOOT and RESET with the nets of their pads, and looks for the two warnings "SOCKET FACES PANEL" and "NOT WITH USB".
- `scripts/fab_check.py` measures the finished Gerber zip against the fab's limits where DRC is blind: gaps inside one net, copper bridges, slots and
  mask webs. It also compares the copper on each layer with `COPPER_SHARE`, to find a missing pour: measure again after a deliberate change of the pours. `scripts/release.py` runs it. Read the limits in its header again on the live pages before an order.
  It also checks that the order files are present and not empty, each plated hole lies in copper, each solder hole is open in the mask, and no paste lies under the mask.
- `scripts/order_check.py` reads the finished zip, `bom.csv` and `positions.csv` as the factory does, without the board file, and compares nets, holes, pads, paste, parts and rotations with the schematic. `scripts/fab_outputs.py` runs it at its end, so each release does too.
  It stops at a list that JLCPCB would not read in full: a part number in two rows, a package that is not JLCPCB's own (Excel turns 0805 into 805), or other columns. Change a list only in a text editor.
  It compares rotations with JLCPCB's own part drawings in `scripts/jlc_pads.json`. After a new part number, run `uv run scripts/order_check.py --add-drawings`. An approved substitute also needs a line in its `SUBSTITUTES`.
  Only JLCPCB's order preview can decide these: the turn of C2, D1, D3, D4 and D7 (two pads, so a wrong turn still looks well soldered), the four plated slots of J1, and pin 1 of J5 if its substitute C51940129 is fitted (JLCPCB has no drawing of it). Look at pin 1 of U3 too if its substitute C2913201 is fitted: it fits JLCPCB's drawing, but it is not in `TURN` of `scripts/fab_outputs.py`.
- Project symbols are in `CalClock.kicad_sym`. No pin may be Unspecified: ERC
  treats that as an error. Give imported symbols real pin types.

## What the checks do not see

[review-checklist.yaml](review-checklist.yaml) lists 570 design rules from 30 checklists: 133 name the check that covers them, 437 are questions
for the person who reviews, sorted into the stages parts, schematic, layout, enclosure, bring-up and production.

`scripts/check.py` now compares the value of every resistor and capacitor with its part number, and
each part number with JLCPCB's name for its LCSC number. It still does not see a wrong part that is
wrong consistently, for example `Value`, `MPN` and `LCSC` all changed to another resistor, nor the
values of other parts. For the parts in `DECIDED`, a unit test does. Compare every changed value with [design-decisions.md](design-decisions.md)
and the datasheet by hand. An entry in `FOOTPRINTS` is an approval: a new entry means the datasheet
drawing was read, and the check cannot see whether it was.

No check sees a pad of one of our own footprints that gets narrower in the board and in `CalClock.pretty/` alike. The checks were
tried with one planted mistake at a time, so two at once, where one hides the other, may pass.

## Static discharge

LAYOUT checks the two button clamps D5 and D6 and the USB protection chip U1.
A clamp diverts a spark to ground. Long wires in that path raise the voltage at the processor.

- For each button contact, follow the shortest copper path to the processor.
  Measure the shortest way from the clamp pad to that path. Use the worse contact.
  A pad on the path gives zero. Ignore a missing button and clamp only if both are absent.
- Both USB data lines go through U1. Each has separate input and output pins.
  Check that both socket contacts reach the input and that the output reaches the processor.
  This leaves no side branch. D1 shares a wide sheet of 5 V copper with several loads.
  There is no single branch to measure there, so inspect D1 separately.
- From each clamp's ground pad, follow copper on the same side to the first ground via.
  Both distances start at pad edges. The check uses the same 0.1 mm grid as the capacitor check.
  A missing path fails. Positions are in mm from the panel's top left as seen from behind.

**Allow at most 1 mm each for the branch and the return.** This is a layout target.
[The button diode data sheet, page 6](https://assets.nexperia.com/documents/data-sheet/PESD5V0S1BA.pdf#page=6)
asks for a short return and small loops.
[The USB example, section 2.2](https://www.st.com/resource/en/datasheet/usblc6-2.pdf#page=4)
uses 6 nH per 10 mm of 0.5 mm wide trace and 24 A/ns for an 8 kV contact discharge.
That adds about 14.4 V per mm. We budget about 15 V per leg, roughly the size of the
example's 13 V negative clamp voltage. Trace width, the ground plane and the via itself
change the actual voltage. Test a real board for resets and damage.
