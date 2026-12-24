# HUB75 CalClock V2 — project context for Claude Code

Desk/nightstand calendar clock: P2.5 64×32 HUB75 panel
(160×80 mm, 1/16 scan, dual HUB75 IDC, 5 V up to ~2.5 A) driven by a
custom plug-on PCB, behind a purchased Chemcast Black LED diffuser
front (self-cut; printed diffuser is experiment only).
Follow-on to github.com/jrwagz/marquee-scroller. Small production run.
Workstreams still open: case/ID, firmware, packaging/shipping.

## How to work in this folder

- This folder is git-tracked. Commit before and after each change so
  every AI edit is diffable and revertible. Work read-only first;
  enable write tools only for this folder.
- The KiCad files are the source of truth (KiCad 10 format; LCSC/MPN/
  Note fields on every part). Schematic v1 was script-generated;
  those scripts are gone.
- After any schematic or board edit run `uv run scripts/check.py` (about
  10 seconds; CI runs it on every PR). It runs ERC, DRC with schematic
  parity, the panel zone check, the pin-by-pin netlist compare, and a
  self-test that breaks a copy of the design to prove each rule fires.
  Quote its finding counts by type in the PR. See "Design rule checks".
- The netlist compare is against `netlist-check.txt` (53 nets, 204
  component pins, 14 intentional NC pins; its 57 components include 3
  PWR_FLAGs that KiCad's netlist omits). ERC alone can miss a net-label short.
  Update `netlist-check.txt` by hand, and only for a deliberate net
  change.
- Regenerate the review SVGs with
  `kicad-cli sch export svg -o <tmpdir> calclock.kicad_sch`, then copy
  the four sheet files over the lowercase `calclock-*.svg` names.
- Any PR that changes schematic parts, footprints, or placement must
  regenerate `renders/` and `calclock-placement.pdf` in the same PR (same
  rule as `BOM.md`): `uv run scripts/render-3d.py`. The script fails if a
  part has no 3D model; add one as described in `3dmodels/README.md`.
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
  pictures in `renders/routing/`. It picks the layer and area that changed most;
  use `--layer` or `--box` if the important change is elsewhere or the zoom is too
  wide to read. Name the layer in the PR. Embed `before.png` and `after.png` side
  by side as above, then `context.png` (`width="49%"`) below.
  **These pictures must not reach `main`:** commit and push them, embed them by
  that commit's SHA, then `git rm -r renders/routing` in the next commit. The
  URLs keep working because GitHub keeps a PR's commits, and squash merging
  leaves the files out. Do not force-push the branch after that.
- Routing and PI/SI scripts are in `scripts/routing/`; read its `README.md`
  before moving parts or re-routing. `uv run scripts/routing/run.py --check`
  measures the board without changing it. Re-routing discards all copper on
  the board, so put hand-drawn changes in `critical.py`.
- Second opinions on PI/SI (FYPA, atlc, ngspice) are in `scripts/crosscheck/`;
  its `README.md` has the results and the prototype measurements that decide.
  They are not gates. Run them after a stackup, USB or 5 V copper change.
- `uv run scripts/fab_outputs.py` makes `renders/ibom.html` and the JLC files
  (in `build/fab/`), and compares the parts with `BOM.md`. Run it in any PR
  that changes parts or placement.
  - JLCPCB leaves off parts whose BOM row it unticks: a part number in two rows, a model or package
    name that is not its own, or a part it marks as difficult processing (the WS2812B-V6). So `bom.csv` has one row per part number, with the names from `cost/parts.yaml`,
    and no J4 (issue #28). Do not go back to KiCad values there.
- **KiBot is in shadow mode** (issue #19). `calclock.kibot.yaml` makes the same
  kinds of file as the scripts, and `.github/workflows/kibot.yml` compares the two
  on each PR that changes the design. Order only from `scripts/release.py`. Locally, run
  `uv run scripts/fab_outputs.py`, then `uv run scripts/kibot.py` (needs Docker).
  - Pinned: KiBot 1.9.1-2 with KiCad 10.0.9, by digest in `scripts/kibot.py` and
    `kibot.yml`. Change both together, and keep KiCad the same as in `checks.yml`.
  - Never run KiBot on the repo folder: some preflights rewrite the design files.
  - No ERC or DRC filters without owner approval, as for `known-violations.txt`.
  - Cutover needs owner approval, matching results on two releases or PRs in a
    row, and every difference in its table explained. The PI/SI scripts,
    `calclock.kicad_dru`, `check.py` and `render-3d.py` stay in any case.
- **Design diffs: two unrelated tools are both called `kigit`** (issue #20). Say
  which one you mean, and never run a bare `pip install kigit` or `uvx kigit`. Both
  are report-only: making either a gate needs owner approval. On a PR that changes
  the design, `.github/workflows/kigit.yml` runs both and keeps one PR comment up to
  date with the text diff and a link to the picture. Do not paste them in by hand.
  - **kigit-semantic** (PyPI `kigit` 1.0.0, github.com/ilyd1628/kigit; tested with
    KiCad 10.0.9) lists changed parts, fields, nets and placement as text. On any
    PR that changes a `.kicad_*` file, run this before you push and check that it
    lists only what you meant to change:
    `PATH="$PATH:/Applications/KiCad/KiCad.app/Contents/MacOS" uvx --from kigit==1.0.0 kigit diff -c1 "$(git merge-base origin/main HEAD)" -v`
    It does not see tracks, vias or silkscreen; those show at most as a copper area
    change. Its "drill holes" counts kinds of hole, not holes.
  - **kigit-visual** (v0.3.1, github.com/KhalidOwlWalid/kigit) draws the board and
    schematic with changes coloured, in one HTML file. It has no macOS release, so
    it runs only in CI. Do not commit the HTML. Its text summary leaves out
    silkscreen changes; look at the picture.
- **Versions:** a PR that changes the schematic, placement, routing or silkscreen
  must raise `VERSION`, or say in the PR why not. The rules are in `README.md`,
  "Versions and releases". Then run `uv run scripts/release.py --stamp`; never
  type the version anywhere else. Merging a changed `VERSION` publishes a release.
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
- `uv run scripts/release.py` builds the order package in `build/release/`.
- HUB75 clock limits, starting firmware settings and display troubleshooting
  are in `hub75-timing.md`.
- Keep net names stable — firmware and BOM notes refer to them.
- When a decision below conflicts with something you find, stop and
  flag it rather than silently changing the design. Locked decisions
  change only with the project owner's explicit say-so.

## Design rule checks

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

## Locked decisions (Dec 20–22, 2026)

### Module and pins

- **ESP32-S3-WROOM-1-N8R8** primary. Dual-antenna footprint: lay out
  for WROOM-1 (edge placement, antenna overhang/keepout, both outlines
  silkscreened) so WROOM-1U drops in with no respin. 1U is never
  powered without an antenna (≤2.33 dBi; antenna is a separate BOM
  line only on 1U builds).
- GPIO35–37 NC (octal PSRAM), GPIO47/48 NC, strapping GPIO3/45/46 NC,
  BOOT on GPIO0 with pull-up. With those NC, every ≥8 MB-flash
  WROOM-1/1U variant is drop-in. 4 MB-flash variants excluded.
- Pin map: HUB75 R1=GPIO4, G1=5, B1=6, R2=7, G2=15, B2=16, A=18, B=8,
  **C=17 (locked)**, D=42, E unused, LAT=40, OE=2, CLK=41.
  I2C SDA=GPIO13 / SCL=14 (one 5.1 kΩ pull-up pair, for STEMMA QT
  only). User button GPIO21. Light sensor ALS_OUT=GPIO10 (ADC1, works
  with Wi-Fi on). RGB LED data=GPIO1. Spares GPIO11/12/38/39 labelled.
- Native USB on GPIO19/20; UART pogo pads; test points
  +5V/+3V3/GND/HUB_OE/CLK/SDA/SCL.

### Circuit

- 2× **74HCT245D** (C5979; wide 7.5 mm SOIC-20 body — narrow SOP-20 is
  not interchangeable; chosen Dec 23, 2026 over SN74AHCT245DWR for cost and stock.
  Slower: 10 or 20 MHz is decided on the prototype, `hub75-timing.md`. The
  SN74AHCT245DWR fits the same pads), DIR=+5 V (A→B), /OE=GND, 10 kΩ pull-up on
  OE_MCU (MCU side, to +3V3) holds the panel blanked at boot.
  The second 245 also carries the RGB LED data (pin 7 to pin 13). Its two
  unused inputs are tied to GND; their outputs are NC.
- Power: USB-C 5 V-only (5.1 kΩ CC Rd), panel power always-on (no
  FET; blanking via OE), firmware current cap, bundled supply 5 V/3 A.
- **Firmware caps the panel at 2.1 A** (decided Dec 23, 2026). The PTC holds
  about 2.55 A at 40 °C and also feeds the ESP32 (0.35 A Wi-Fi peak, assumed)
  and LEDs (about 0.04 A), so the total stays near 2.5 A. The board cannot
  measure panel current: firmware must estimate it from pixel data and
  brightness, calibrated on the prototype.
- Input protection: PTC fuse (hold ~3 A, 1812) + TVS + 680 µF polymer
  bulk cap starting value (final 470–1000 µF from measured droop).
  PTC derates to ~2.55 A at 40 °C vs ~2.5 A panel draw — nuisance-trip
  check on prototype.
- **680 µF bulk cap stays for rev A** (decided Dec 22, 2026) even though
  it exceeds the USB 10 µF attach limit: units use a dedicated 5 V/3 A
  brick, and the PTC is in series. Test attach/inrush on the prototype
  with both the bundled supply and a laptop port. If the supply hiccups or
  the port trips, the rev B fix is an eFuse with soft-start.
- LDO: **AP2114HA-3.3TRG1** (C460314, chosen Dec 23, 2026), 1 A, SOT-223, pinout
  1=IN / 2=GND(tab) / 3=OUT — **not** an AMS1117 drop-in, and **not** the plain
  AP2114H, whose pin order would put 5 V on ground. 10 µF in / 22 µF out.
- **No series diode after the 3.3 V LDO** (decided Dec 22, 2026): the
  drop would put the rail near the ESP32-S3 3.0 V minimum at Wi-Fi peaks
  and defeat regulation. Bench/programmer power goes in at the +5V test
  point (TP1) so the LDO runs normally. The +3V3 test point (TP2) and
  UART pogo 3V3 pad (TP11) are **sense/reference only, do not drive**:
  LDO reverse-current behavior is unspecified in the datasheet.
- USB-C: **HRO TYPE-C-31-M-12** 16-pin top-mount (LCSC C165948) +
  **USBLC6-2SC6** ESD (C7519) flow-through on D+/D−:
  D− on pins 1/6, D+ on pins 3/4 (swapped Dec 23, 2026 so the pair routes
  without crossing; the two channels are identical). USB 22 Ω series
  resistors omitted; SBU NC; shield to GND.
- USER button SW1: **Alps SKRTLAE010** side-push SMD (C110293,
  Extended) at the top-left board edge, pressed from the side of the case
  (decided Dec 22, 2026). Alps specifies reflow, not hand soldering.
- BOOT + RESET, both populated: **XKB TS-1187A-B-A-B** (C318884, Basic,
  5.1×5.1×1.5 mm; pins 1–2 and 3–4 are permanent pairs, press connects
  the pairs). They live on the rear inside the case, between the light
  sensor and J2 (decided Dec 22, 2026).
- RGB LED: addressable **XINGLIGHT XL-5050RGBC-2812B** 5050 (C2843785,
  Extended; JLC stock 128,805 on Dec 24, 2026), chosen Dec 24, 2026 over the WS2812B-V6, which JLCPCB
  leaves unticked in every order (issue #28). Powered from +5V with
  100 nF (C12). Data path: GPIO1, second 245, 330 Ω (R12), DIN. A 10 kΩ
  pull-down (R13) on the 245 input keeps the LED dark until firmware
  drives GPIO1. Replaced the discrete common-anode LED on Dec 22, 2026
  (issue #2). Firmware: RMT-based driver, GRB byte order, reset > 280 µs, 0 bit 0.3 µs high / 0.9 µs low, 1 bit 0.9 / 0.3 µs,
  cap the brightness. **Placement still open**
  pending prototype (fallback rear debug-only) — a deliberately split
  decision; do not force it closed. Do not substitute an SK6812 or
  another WS2812B-type part without checking its pin order.
- Diagnostic power LEDs (issue #3): **D3 on +5V** (after the PTC) and
  **D4 on +3V3**, each with a series resistor to GND. Always on, no GPIO
  or firmware; separate from the status LED D2. Both are red **NationStar
  NCD0805R1** (C84256, Basic; JLC stock 1,299,956 on Dec 22, 2026).
  Datasheet Vf at 20 mA is 1.5/2.0/2.6 V (min/typ/max). R14 = 1.5 kΩ
  (C4310, Basic, stock 852,589) gives 2.0 mA; R15 is the same part
  since Dec 23, 2026 and gives 0.9 mA, so D4 is dimmer. Power budget: 2.9 mA total
  typical, 3.5 mA at minimum Vf. Do not use green or blue on +3V3: Vf is too high.
- J2 panel power is the **side-entry** JST B4PS-VH(LF)(SN) (C157996), to
  keep the case shallow (decided Dec 22, 2026).
- Light sensor U6: **Everlight ALS-PT19-315C** phototransistor (C146233, Extended),
  chosen Dec 23, 2026 to replace the VEML7700. +3V3 to pin 1 (collector); pin 2 drives
  R16 = 10 kΩ to GND, filtered by C11 = 100 nF. **R16 sets the range** and is open until
  the prototype: typical reading 0.15 V at 100 lx, limit about 1,900 lx (white LED light).
  Uncalibrated: the clock needs relative brightness, not lux. Rear-facing is accepted
  (decided Dec 22, 2026); the case needs a rear window. Not behind the diffuser
  without a window/cutout.
- STEMMA QT connector **DNP** on production units.
- Bulk cap: Honor Elec HV0J687M0607PZ (C5246507), SMD polymer
  680 µF/6.3 V, D6.3×L7.7 mm — tallest part on the board; check case
  stack height.

### Board, fab, and parts standards

- **JLCPCB primary, PCBWay same-files fallback** (stockouts,
  double-sided, testing). Designing to the JLC/LCSC library does not
  lock out PCBWay.
- **All parts, test pads and the logo go on F.Cu, facing away from the
  panel; only J4 is on B.Cu** (decided Dec 22, 2026). J4 is a vertical
  female socket so the board sits parallel to the panel. Hand-soldering
  J4 is accepted, which keeps factory assembly one-sided (JLC
  Standard: see below).
  Everything except J4 is JLC-assembled for the production run
  (hand-soldering the other through-hole connectors saves too little —
  decided against Dec 22). A hand-assembly batch from bare boards plus an LCSC parts order
  stays a pure ordering decision; the size standards below keep that
  possible.
- **0805 minimum passives, 1206+ for power/big caps** (≥10 µF, PTC).
  SOIC over TSSOP/QFN, SOT-223 LDO, no QFN/BGA/0402, hand-solder
  footprints, pitch floor ~0.65 mm except USB-C, the light sensor, and module
  castellations. The board must stay assemblable by hand.
- **4-layer, 1.6 mm, HASL (with lead), black solder mask, white silkscreen.** HASL
  replaced ENIG on Dec 23, 2026 to save cost. KiCad's name for it is `HAL SnPb`.
- Layout to-do: silkscreen "3V3 SENSE ONLY" next to the +3V3 test
  point (TP2) and the UART pogo 3V3 pad (TP11).
- Parts LCSC-first, Basic preferred, Extended count tracked. The BOM
  source of truth is `BOM.md` (exact C-numbers, MPNs, class); update it in
  the same PR as any schematic part change.
  Headline: **13 budgeted Extended lines** (USER button, module, 245, light sensor,
  LDO, USB-C, ESD, PTC, TVS, bulk cap, RGB, HUB75 socket, VH
  connector). The Dec 24, 2026 model gives $20.44 per board at 20
  and $14.40 at 50, landed, assembled by JLCPCB. `docs/cost-review.md` ranks what could
  still be cut and which items the owner adopted on Dec 23, 2026; adopt no more without approval. No passive forces Extended (0805 Basic
  verified; 10/22 µF Basic in 1206 are C13585/C12891 — the common
  C15850/C45783 are 0805 and do not meet the size standard).
  330 Ω (C17630) is Basic (checked Dec 22, 2026).
- **JLC forces Standard assembly for this board** (confirmed by a real quote on
  Dec 23, 2026: Economic was greyed out). Its Economic table lists only green
  mask for 4 layers, and ours is black. JLC adds edge rails and fiducials itself (85.5 x 75.5 mm).
  Green mask would not help: JLC lists U3 (every WROOM-1 variant in stock) and D2 as
  "Standard Only" parts. Verify exact
  parts/stock/class in the JLC library before schematic freeze, and
  get a PCBWay quote from the same Gerber/BOM/CPL.

### Logo

- Rear-facing reserve ≥~25×18 mm, sharing the zone with test points.
- Palette is exactly three tones: **exposed HASL copper, silver**
  (mask opening; gold until ENIG was dropped), **black mask field**, **white silkscreen**.
  Single-color layers separated for copper/mask/silkscreen if
  possible (suggestion, not a hard requirement). Artwork needed
  before PCB layout freeze; no fixed date.

## Assumptions baked into schematic v1 — verify before layout

1. **VH-4P pin order** assumed 5V/5V/GND/GND (JST B4PS-VH, C157996) —
   verify against the actual panel pigtail gender and pin order.
2. **XL-5050RGBC-2812B pin order** (D2) checked against the XINGLIGHT datasheet
   (p. 11): 1=VDD 2=DOUT 3=VSS 4=DIN.
3. **HUB75 J4**: standard pinout, pin 8 = GND (E unused, 1/16 scan).
   Vertical 2×8 female socket on B.Cu, plugging onto the panel's male
   shrouded IDC. Mating height resolves against the actual panel.
4. No placeholder footprints remain.

## Open items (layout/mechanical — none block the electrical schematic)

- HUB75 socket mating height; VH pin order.
- Light sensor and RGB placement; board outline/mounting/antenna overhang.
- Case/ID (MakerWorld 1593477 is a starting reference only — its
  license bars distributing derivatives/printed versions, so the
  case needs permission or an own design), firmware,
  packaging/shipping, unit count, PSU included or not.
- Diffuser front size (~170×90 mm assumed ±10 mm), cutting/attachment/
  spacing; Adafruit PID 4594 12×12 sheet restock (no ETA).
- **No routing sign-off or fab order until the panel-fit and
  case-fit tables in `panel-verification.md` pass** on a real panel.
- Validation gates before PCB spin/layout freeze: driver config,
  current vs brightness (including through the diffuser), panel clock
  10 or 20 MHz (`hub75-timing.md`), light sensor range (R16),
  placement/self-glow, mounting holes, Wi-Fi behind panel/antenna,
  IDC pin 8/mating height, diffuser stack, boot blanking, rail droop,
  attach/inrush (bundled supply and laptop port),
  OE quiescent, case fit/RSSI/heat, PTC nuisance-trip check.
