# Changing the design

What a pull request that changes the schematic, parts, placement, routing or cost must
include. The owner must say yes to the change first: see [AGENTS.md](../AGENTS.md).
Paths and commands are from the repo root.

## Source files and checks

- The KiCad files are the source of truth (KiCad 10 format; LCSC/MPN/
  Note fields on every part). Schematic v1 was script-generated;
  those scripts are gone.
- After any schematic or board edit run `uv run scripts/check.py` (about
  10 seconds; CI runs it on every PR). It runs ERC, DRC with schematic
  parity, DRC on the pours as saved, the panel zone check, the pin-by-pin netlist compare, and a
  self-test that breaks a copy of the design to prove each rule fires.
  Quote its finding counts by type in the PR. See
  [Design rule checks](design-rule-checks.md).
- The netlist compare is against `netlist-check.txt` (64 nets, 270
  component pins, 11 intentional NC pins. Its 75 components include 4
  PWR_FLAGs that KiCad's netlist omits). ERC alone can miss a net-label short.
  Update `netlist-check.txt` by hand, and only for a deliberate net
  change.
- A change that moves a part, hole, opening or board edge, or that adds height or heat, also updates
  [enclosure-requirements.md](enclosure-requirements.md) and its drawing, with a line in its change log. A unit test compares
  the positions and the case size. After the prototype order such a change needs a new case version.

## Review SVGs and renders

- Regenerate the review SVGs with
  `kicad-cli sch export svg -o <tmpdir> calclock.kicad_sch`, then copy
  the four sheet files over the lowercase `calclock-*.svg` names.
- Any PR that changes schematic parts, footprints, or placement must
  regenerate `renders/` and `calclock-placement.pdf` in the same PR (same
  rule as `BOM.md`): `uv run scripts/render-3d.py`. The script fails if a
  part has no 3D model; add one as described in `3dmodels/README.md`.

## Pictures in the pull request

- **A PR that changes `renders/*.png` must embed at least `iso.png` and
  `front.png`, before and after, in its description.** GitHub's "Files changed"
  page can draw image diffs a few pixels wide. This is a GitHub bug (issue #15);
  changing the PNGs does not help. Use full commit SHAs, because branch URLs
  break when the branch is deleted. Put before (left) and after (right) on one
  line, not in a table, which makes them smaller:
  `<img alt="iso before" width="49%" src="https://raw.githubusercontent.com/jrwagz/cal-clock-v2-schematic/<sha>/renders/iso.png"> <img alt="iso after" width="49%" src="...">`
  Before = the merge base with `main`; after = the pushed commit with the final
  renders. Update the "after" SHA if the renders change again.
- **A PR that mainly changes routing must also embed before/after snapshots of
  the most important copper layer (F.Cu or B.Cu), zoomed in, plus the whole-board
  context picture.** Run `uv run scripts/routing/snapshot.py` and look at the
  pictures in `renders/routing/`. The default pictures color copper by net with
  stable colors across both revisions and both layers, for pours, pads, tracks
  and vias. GND is muted, unassigned copper is neutral, and common HUB signals are
  distinct. If KiCad is outside the default macOS location, set
  `KICAD_PYTHON` as for `scripts/check.py`. The script picks the layer and area that changed most;
  use `--layer` or `--box` if the important change is elsewhere or the zoom is too
  wide to read. Name the layer in the PR. Embed `before.png` and `after.png` side
  by side as above, then `context.png` (`width="49%"`) below.
  **These pictures must not reach `main`:** commit and push them, embed them by
  that commit's SHA, then `git rm -r renders/routing` in the next commit. The
  URLs keep working because GitHub keeps a PR's commits, and squash merging
  leaves the files out. Do not force-push the branch after that.

## Routing, power and signal integrity

- Routing and PI/SI scripts are in `scripts/routing/`; read its `README.md`
  before moving parts or re-routing. `uv run scripts/routing/run.py --check`
  measures the board without changing it. Re-routing discards all copper on
  the board, so put hand-drawn changes in `critical.py`.
- Second opinions on PI/SI (FYPA, atlc, ngspice) are in `scripts/crosscheck/`;
  its `README.md` has the results and the prototype measurements that decide.
  They are not gates. Run them after a stackup, USB or 5 V copper change.

## Fabrication files

- `uv run scripts/fab_outputs.py` makes `renders/ibom.html` and the JLC files
  (in `build/fab/`), and compares the parts with `BOM.md`. Run it in any PR
  that changes parts or placement.
  - JLCPCB leaves off parts whose BOM row it unticks: a part number in two rows, a model or package
    name that is not its own, or a part it marks as difficult processing (the WS2812B-V6). So `bom.csv` has one row per part number, with the names from `cost/parts.yaml`,
    and no J4 (issue #28). Do not go back to KiCad values there.
  - The order files no longer trim the front silkscreen at mask openings, so keep silkscreen off
    openings unless the overlap is on purpose. The script stops if the final zip has erased areas.
  - It widens silkscreen lines under 0.15 mm (JLCPCB's limit) in the order files only. KiCad's library draws them 0.12 mm wide, and the board must match
    the library. So the board file and the renders still show 0.12 mm. `fab_check.py` measures the result, and its distance to the pads.
  - It also compares the rotation of each polarised part with `TURN`, by part number. A new part number is not confirmed: the release checklist then
    asks for a look at JLCPCB's part page. Only JLCPCB's preview proves a rotation.
  - JLCPCB places a part by the centre of its pads. The script fails if a position is more than 0.2 mm from it. Then set the part's field `FT Origin` to
    `Center`, in the schematic and on the board.
- `scripts/fab_outputs.py` refills the pours before it plots, in memory only. It stops if a pour has no copper after that.
- `uv run scripts/fab_check.py build/fab/production/calclock.zip` measures the order files. Run it after `fab_outputs.py` in a PR that changes copper, slots or mask.
- `uv run scripts/release.py` builds the order package in `build/release/`.

## Fresh blind review

Before boards are ordered, someone who did not work on the design reviews the whole board. Do it on the pull request that raises `VERSION` for the
order. Repeat it if nets, parts, footprints, copper or the outline change after that. Text and silkscreen do not need it.

- **Reviewer:** a new session, if possible with a model from another family than the one that did the design.
- **Gets:** the order package without `RELEASE-NOTES.md`, and a copy of the design files, moved out of the repository:
  `mkdir -p build/blind && git archive HEAD '*.kicad_*' CalClock.pretty 3dmodels fp-lib-table sym-lib-table | tar -x -C build/blind`.
  Datasheets and the fab's web pages are allowed.
- **Does not see:** the repository, `BOM.md`, any document, issue or pull request, or earlier findings.
- **Task:** "You did not design this board, and you pay for it. Check pinouts and limits against the datasheets, and drills and slots against the
  fab's live page. What happens when firmware drives a wrong pin, a cable is pulled, the panel is shorted, or two supplies are connected?
  What must change before we order?" Each finding names part, pin, net, number and source.
- **Then**, with the repository open, give each finding one result in the pull request: false, decided, known or new.
- **Close a new finding** with a check that is proved to fire, a row in `panel-verification.md` if it needs hardware, or the owner's decision in
  [design-decisions.md](design-decisions.md). Prefer the check.
- No order while a "must fix" is open.

## Layout review

The person who checks the order answers each question in the pull request with pass, fail or accepted (owner).

1. Vias in pads: is any via in a solder pad other than U3's thermal pad? Fail: such a via, unless filled and capped vias are ordered and priced in `cost/`.
2. Test access: is there a power net or bus without a test pad or connector pin? Fail: one that the owner has not accepted.
3. Land patterns: for each new or changed footprint, do the pads and the thermal vias match the drawing in the datasheet? Fail: a difference without a written reason.
4. Heat: does U2 stay below the limit of its datasheet at (5.5 - 3.3) V times its load, with the copper on the board and the highest ambient temperature? Fail: a case or junction temperature at or above that limit.
5. USB pair: after a change of its width, gap, length or the stackup, is the impedance from `scripts/routing/impedance.py` still accepted? Fail: a faster mode than full speed without a controlled stackup.
6. Supply capacitors: is the copper from each one to its pin short and at least 0.5 mm wide? Fail: a new or longer thin path without a reason.

## Versions

- **Versions:** a PR that changes the schematic, placement, routing or silkscreen
  must raise `VERSION`, or say in the PR why not. The rules are in `README.md`,
  "Versions and releases". Then run `uv run scripts/release.py --stamp`; never
  type the version anywhere else. Merging a changed `VERSION` publishes a release.

## Cost per board

- **Cost per board** (issue #23): `uv run scripts/cost_report.py` estimates the JLCPCB
  cost at 5 boards (the smallest order), 20 and 50, and the change against `main`,
  for two options: JLCPCB assembles, or we buy PCB + parts and assemble them.
  `.github/workflows/cost.yml` posts a short summary on each PR, with a link to a breakdown page
  (`build/cost/cost.html`). Keep details on the page, not in the comment. Report only: the owner
  decides the tradeoffs.
  - Run it before you push a change to parts, outline, layers, finish or mask colour. Explain
    in the PR any change per unit, and every line under "Check these".
  - A new part needs a price first: `uv run scripts/cost_report.py --add-parts`, and
    commit `cost/parts.yaml`.
  - Fees are in `cost/pricing.yaml`, copied by hand. `cost/README.md` says how to refresh
    them (when the report says they are over 30 days old, and before an order) and how
    to read a delta. Never change a price without its source and date.
- `uv run scripts/cost_scenarios.py` prices the "what if" designs of
  `docs/cost-review.md`. Add a scenario there before you argue for a cost change.
