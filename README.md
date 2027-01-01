# HUB75 CalClock — KiCad schematic

[![Isometric render of the CalClock board](renders/iso.png)](renders/iso.png)

Click the render for full size. More: [front](renders/front.png),
[back](renders/back.png), [edge](renders/edge.png),
[with the panel](renders/iso-panel.png), [STEP model](renders/calclock.step),
[placement PDF](calclock-placement.pdf).

Rev A electrical schematic, in KiCad 10 format with embedded symbols.
`uv run scripts/check.py` runs ERC, DRC and the project checks, as CI does.
ERC, DRC and panel checks: 0 findings, and none waived in
`known-violations.txt`. See the NETLIST section of `uv run scripts/check.py` for the
net and pin counts and the comparison with `netlist-check.txt`.

A static spark can reach the processor before a protection diode can help.
The [layout check](docs/design-rule-checks.md#static-discharge) flags long branches to the diodes and long paths back to ground.

## Claude Code setup

Rules for every coding agent are in [`AGENTS.md`](AGENTS.md); design decisions are in
[`docs/design-decisions.md`](docs/design-decisions.md).

New Mac, or new to KiCad with agents: start with [`docs/kicad-agent-setup.md`](docs/kicad-agent-setup.md).

Start `claude` in the repo root, trust the folder, and accept the prompts. This gives you the
read-only KiCad MCP server (`.mcp.json`) and the kicad-happy plugin
(`.claude/settings.json`). You need KiCad 10 and [uv](https://docs.astral.sh/uv/).
Personal settings go in `.claude/settings.local.json` and `CLAUDE.local.md`, which git ignores.

## Versions and releases

The board version is in [`VERSION`](VERSION), the only place to edit it. The
silkscreen shows it, and `scripts/check.py` fails if the two differ. Order files
are in the [releases](https://github.com/jrwagz/cal-clock-v2-schematic/releases).

| Part | Goes up when | Examples from this repo |
|---|---|---|
| MAJOR | A board no longer fits the case, panel or firmware of the last one: outline, holes, connectors, pin map | Moving USB-C to another edge |
| MINOR | The circuit, placement or routing changes, and the case and firmware still fit | Diagnostic LEDs; hand-solder placement pass; first routing |
| PATCH | Electrically identical: silkscreen, part number with the same footprint and value, fab files | Silkscreen text size fix |

The NeoPixel swap would be MAJOR, because firmware drives it differently. Until a
prototype passes bring-up, MAJOR stays 0 and such changes raise MINOR instead.
Versions also carry `-alpha.N` until then (`-beta.N` and `-rc.N` are for later
boards that work but are not signed off). Before the final `0.1.0`, any board
change raises only N. Docs and scripts alone need no new version.

**Before an order the version is raised, and only the release that the coordinator names is ordered.** The newest
release can be an older board than the one in this repository.

To release:

1. In the PR that changes the board, edit `VERSION`, run
   `uv run scripts/release.py --stamp`, then regenerate the renders.
2. Merge. A push to `main` that changes `VERSION` runs
   `.github/workflows/release.yml`. It repeats every check, rebuilds every file
   and publishes a release. Other merges publish nothing.
3. Open `RELEASE-NOTES.md` in the release. It has the JLCPCB settings, the open
   gates and the ordering checklist.

`uv run scripts/release.py` builds the same package in `build/release/`.

## Open / review

- Open `calclock.kicad_pro` in KiCad 10+; root sheet links the 4 sheets.
- No KiCad handy: `calclock-{power,mcu,hub75,peripherals}.svg` are
  KiCad exports of the four sheets.
- Parts are wired within each block; global labels connect blocks and
  sheets. Keep net names stable — firmware/BOM notes refer to them.

## Sheets

1. **Power** (`power.kicad_sch`) — USB-C TYPE-C-31-M-12, CC 5.1k Rd
   (5 V sink only), USBLC6-2SC6 ESD flow-through on D+/D−, one-time 4 A fuse F1
   (VBUS_RAW → +5V), TVS D1 + 680 µF polymer bulk C2 across +5V,
   AP2114HA-3.3 LDO → +3V3, VH-4P panel power out (always-on) through the
   current shunt R18 with amplifier U7 (prototypes only),
   red diagnostic LEDs D3 (+5V) and D4 (+3V3), about 2 and 1 mA.
2. **MCU** (`mcu.kicad_sch`) — ESP32-S3-WROOM-1-N8R2, EN RC +
   RESET/BOOT populated switches, decoupling, UART pogo TP8–TP10,
   test points TP1–TP4 (+5V/+3V3/GND/OE) and TP12, TP13, TP15–TP17 (EN/IO0/IO9/VBUS/+5V PANEL).
3. **HUB75** (`hub75.kicad_sch`) — 2× 74HCT245D (wide SOIC-20),
   DIR=+5V (A→B), /OE=GND, 10k pull-up R5 on OE_MCU holds panel
   blanked at boot, 0 Ω R17 in the clock, 2×8 IDC J4.
4. **Peripherals** (`peripherals.kicad_sch`) — VEML7700 light sensor U8
   (I2C, address 0x10), LIS2DW12 motion sensor U9 (I2C, address 0x19, interrupt on GPIO1), buzzer BZ1 (GPIO2, through Q1), user button SW1 (GPIO4), vertical STEMMA QT connector J5 (I2C), addressable RGB LED D2 (XL-5050RGBC-2812B-S, +5V) fed from
   GPIO5 through U5. Static clamps D5 (user button) and D6 (BOOT, on the MCU sheet).

## Locked decisions embodied

- Pins: R1=GPIO8 G1=10 B1=18 R2=17 G2=11 B2=16 A=15 B=12 C=7 D=13
  LAT=14 OE=21 CLK=6; button=4; RGB LED data=5; SDA=42 SCL=41;
  light sensor U8 on the I2C lines, run at 100 kHz; motion sensor U9 on the same lines, MOTION_INT=1; BUZZER=2; panel current PANEL_I=9 (ADC1).
- [J6](#expansion-header-j6) reserves GPIO35–40, 47 and 48. GPIO3, 45 and 46 stay
  unconnected because they select startup settings. BOOT uses GPIO0 with a pull-up.
- Dual-antenna intent: lay out WROOM-1 edge/keepout so WROOM-1U
  drops in (layout task, noted on MCU sheet).
- Standards: 0805 min passives, 1206 power/big caps, SOIC over
  TSSOP, hand-solder footprints, one-sided assembly intent,
  2-layer 1.6 mm HASL black mask.
- Every symbol carries `LCSC` and `MPN` fields (BOM:
  `BOM.md`, updated in the same PR as any part change); `Note` field carries
  per-part flags. Test points/pogo have LCSC `-`.

## Expansion header J6

**Solder wires in, do not use a plug.** One column off towards 5 V, a plug puts 5 V on the 3.3 V rail and can destroy
U3, U8 and U9. Turned by 180 degrees, it can put 5 V on the module's pins. A keyed box header does not fit (usual
size assumed): it hits U3, R4, R5 and D6.

The 2 × 8 footprint ships empty. Pin 1 has a square pad. First [measure clearance to the panel](panel-verification.md).
Put the wires in from the component side, solder on the back with the board off the panel, and keep the tails short. Lead
them to the right, away from the antenna (no metal within 15 mm), at most 11.4 mm above the board (assumed case depth).

| J6 pin | Net | J6 pin | Net |
|---:|---|---:|---|
| 1 | GPIO35 | 2 | GPIO36 |
| 3 | GND | 4 | GPIO37 |
| 5 | GPIO48 | 6 | GPIO38 |
| 7 | GPIO47 | 8 | GPIO39 |
| 9 | GND | 10 | GPIO40 |
| 11 | +3V3 | 12 | +3V3 |
| 13 | GND | 14 | GND |
| 15 | +5V | 16 | +5V |

**The GPIOs do not tolerate 5 V** and have no clamps: add them on the expansion for anything that a hand can touch.
In USB download mode the chip drives GPIO38 and 39 low and GPIO40 high. Connect no push-pull output to these three and
no switch to ground on GPIO40. Open drain is safe on 38 and 39. After a reset the pins float (GPIO39: weak pull-up), so
hold chip selects and enables off with a resistor. J6 has no analog input, touch or wake-up from deep sleep. For I2C, make
any two pins a second bus, with 4.7 kΩ to 3.3 V. Use GPIO36 or 37 for the fastest clock, and cables under 0.2 m (estimate).

The fitted N8R2 has eight usable header GPIOs. On octal PSRAM modules (R8 and R16V), leave GPIO35–37 open: the memory uses
them internally, and the effect of the short tracks on it is untested. On R16V, GPIO47 and GPIO48 run at 1.8 V.

### What J6 can deliver

**Both rails are outputs. Never feed the board through J6 while USB is plugged in.** Feed the expansion only from J6:
with its own supply it would drive U3 while the clock is off. Each second pin makes wiring easier without raising the
current limit. Pins 13 and 14 separate the supply columns. Pins 3 and 9 also provide ground.

These limits are calculated, pending [closed-case tests](panel-verification.md). Assume 55 °C air,
a 2.1 A panel cap, 0.35 A module peaks during Wi-Fi and 0.04 A for LEDs.

| Load or measurement | Limit or estimate |
|---|---|
| Both outputs together | **0.20 A total** at the panel cap. Add the two currents because U2 draws from 5 V. Both bypass the panel current sensor and share F1. |
| 5 V, pins 15 and 16 together | **1.0 A maximum**. First lower the firmware panel cap by every ampere of combined load above 0.20 A. For example, 1 A on 5 V alone needs a cap of 1.30 A or less. |
| 3.3 V, pins 11 and 12 together | **0.15 A maximum** within the combined budget. U2 shares its 1 A rating with the module. Heat limits continuous use. |
| 5 V with 0.20 A on 5 V alone and board loads at peak | About **4.83 V** for 5.00 V at J1 or **4.58 V** for 4.75 V at J1. Allow for cable loss upstream of J1. The model drops 11 mV to F1, 135 mV in F1 (assumed 50 mΩ), 17 mV to J6 and 2 mV on ground. |
| 3.3 V with 0.15 A on 3.3 V and 0.35 A at U3 | **3.29 V nominal**, 13 mV below U2 on the positive trace. Allow for regulation, tolerance and ground return. |
| Copper only, header load alone, paired pins | F1 to 5 V measures 63 mΩ in the model (13 mV at 0.20 A or 63 mV at 1 A). U2 to 3.3 V measures 68 mΩ (14 mV at 0.20 A for comparison only, above the operating limit). |

At about 1.53 V across U2, each ampere dissipates about 1.53 W. With the
[AP2114 Rev. 2.2](https://www.diodes.com/datasheet/download/AP2114.pdf) no-heatsink estimate
of 128 °C/W, 0.20 A assumed module average plus 0.15 A gives about 124 °C junction.
Continuous 0.50 A would give 153 °C, above the 150 °C absolute maximum. The board copper
and vias should help, but the improvement is unmeasured. Check the actual average and input voltage.
Add-on capacitors charge through F1 at plug-in along with the panel capacitors.

## Assumptions made (review these first)

1. **J2 (side-entry B4PS-VH)** pins 1–4 are GND, GND, +5V, +5V for crossed C49384153.
   [Measure panel polarity and cable continuity](panel-verification.md) before connecting (#119).
2. **XL-5050RGBC-2812B-S pin order** (D2) checked against the datasheet: 1=VDD 2=DOUT
   3=VSS 4=DIN. R13 (10k) holds the U5 input low at boot so the LED
   stays dark. Check the pin order before substituting an SK6812.
3. **HUB75 J4**: standard pinout, pin 8 = GND (E unused, 1/16 scan).
   Vertical female socket on the panel side of the board, soldered by
   hand. Mating height still open vs the actual panel.
4. **OE pull-up** R5 is on the MCU side of the 245 (to +3V3), so
   panel OE is held high through the always-enabled buffer.
   DIR tied to +5V.
5. **AP2114HA** SOT-223 pinout 1=IN 2=GND(tab) 3=OUT — not the
   plain AP2114H or an AMS1117. LDO caps 10 µF in / 22 µF out (1206 Basic).
6. **Fuse F1** is a one-time 4 A part: 2.74 A continuous at 55 °C
   against 2.49 A bare or 2.69 A with J6 at a Wi-Fi peak, with the panel capped at 2.1 A in
   firmware. Check it in the closed case on the prototype.
7. No `_PLACEHOLDER` footprints remain. J4 is still provisional until
   checked against the actual panel.
8. USB series 22 Ω resistors omitted (native USB, ESD inline);
   SBU pins NC; shield tied to GND.

The board is 100 x 75.5 mm with a window for the panel's 5 V connector. It is placed and provisionally routed, pending measurement of a real
panel: see `layout-notes.md` and `calclock-placement.pdf`. To re-route it or
re-measure power and signal integrity, see `scripts/routing/README.md`.

Second opinions on those numbers, and which tools were tried:
`scripts/crosscheck/README.md`. For hand assembly, open `renders/ibom.html` in a
browser; click a part to find it on the board.

Panel clock limits, expected firmware settings and display troubleshooting:
`hub75-timing.md`.

What to measure on the panel before the board is ordered, one page for the bench:
[`docs/panel-day.md`](docs/panel-day.md).

What to measure on the first boards, in which order, with the expected numbers:
[`docs/prototype-test-plan.md`](docs/prototype-test-plan.md). What to buy for it, trials and reasons:
[`docs/prototype-test-models.md`](docs/prototype-test-models.md). Faults and repairs:
[`docs/prototype-repairs.md`](docs/prototype-repairs.md).

## Open layout items (do not block schematic)

HUB75 socket mating height; VH pin order;
Light sensor placement (not behind diffuser without window) and RGB
placement; antenna overhang; logo artwork (box 23.5 x 21.4 mm, silver HASL /
black mask / white silk). Outline, holes and window are decided, but their
positions come from photos;
bulk cap C2 stays 680 µF: a larger one does not help
against 5 V droop (by calculation 1000 µF gains 12 mV).

## Review SVGs

Export with `kicad-cli sch export svg -o <tmpdir> calclock.kicad_sch`,
then copy the four sheet files over the lowercase `calclock-*.svg`
names.

## 3D renders

`renders/` holds a STEP model for case design and fixed-angle PNGs: front,
back, isometric, edge-on, and isometric with the panel. Regenerate them and
`calclock-placement.pdf` with `uv run scripts/render-3d.py` (needs KiCad 10
with its 3D models, and [uv](https://docs.astral.sh/uv/)). The STEP origin is
the panel's top-left corner seen from behind, at the board's underside. See `3dmodels/README.md` for simplified parts.
The STEP board body is 1.51 mm thick because KiCad leaves out the outer copper
and mask; the real board is 1.6 mm. Output files differ slightly on every run
even if the board has not changed, so commit them only with a board change.

## License

This design is licensed under the CERN Open Hardware Licence Version 2 - Permissive (CERN-OHL-P). See [LICENSE.txt](LICENSE.txt).

SPDX-License-Identifier: CERN-OHL-P-2.0

**Exceptions:** `CalClock.pretty/SW_XKB_TS-1187A_4Pad.kicad_mod` is
adapted from `SW_Push_1P1T_XKB_TS-1187A` in the
[KiCad footprint library](https://gitlab.com/kicad/libraries/kicad-footprints),
by the KiCad library contributors. Changes: renamed, pads renumbered
1–4, 3D model path changed, description updated.
`CalClock.pretty/ESP32-S3-WROOM-1_Via0.3mm.kicad_mod` is adapted from
`ESP32-S3-WROOM-1` in the same library. Changes: renamed, thermal via
drills enlarged from 0.2 to 0.3 mm, off-board silkscreen removed,
description updated.
`CalClock.pretty/USB_C_Receptacle_HRO_TYPE-C-31-M-12_EdgeSilk.kicad_mod`
is adapted from `USB_C_Receptacle_HRO_TYPE-C-31-M-12` in the same
library. Changes: renamed, silkscreen trimmed at the board edge, signal
pads 0.02 mm narrower for the solder mask, shell pads 0.1 mm larger, 3D model path changed, description updated. `CalClock.pretty/SW_Alps_SKRTLAE010_4Pad.kicad_mod` is adapted from
`SW_Push_1P1T-MP_NO_Horizontal_Alps_SKRTLAE010` in the same library.
Changes: renamed, pads renumbered 1–4, four pads trimmed for hole
clearance, silkscreen trimmed near pads, no-track area added, 3D model path changed, description updated. `CalClock.pretty/TestPoint_Pad_D1.0mm_WideRing.kicad_mod` is adapted from
`TestPoint_Pad_D1.0mm` in the same library. Changes: renamed, silkscreen ring
enlarged, description updated. `CalClock.pretty/MountingHole_3.4mm_M3.kicad_mod` is adapted from
`MountingHole_3.2mm_M3` in the same library. Changes: renamed, hole enlarged from 3.2 to 3.4 mm, description updated. All six are licensed under
[CC-BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/legalcode)
with the [KiCad libraries exception](https://www.kicad.org/libraries/license/),
not CERN-OHL-P, and are provided without warranty.
