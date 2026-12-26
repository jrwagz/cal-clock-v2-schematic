# Panel verification checklist

**Gate: no routing sign-off and no fab order until every item in the first two
tables is confirmed in range, or the layout is updated to match.** One exact
panel model must be measured; another brand or revision restarts the check.

Coordinates are panel rear-view millimetres: (0,0) is the panel's top-left
corner seen from behind, x right, y down. "Photo" means scaled from the
Waveshare rear photo, about +/-1 mm. Acceptable ranges are derived from the
current layout, not from a panel drawing. Use calipers, and measure positions
from one screw insert as well as from the panel edge.

When a value is measured, update `docs/placement-constraints.yaml` (the limits, with `basis: measured`) and
`scripts/panel_check.py`, then run `uv run scripts/check.py` and the unit tests, which compare the two. The
tables below repeat the assumed values only for use at the bench.

If a part or the outline moves, that area needs new routing. The scripts cannot do it for this board: see
`scripts/routing/README.md`.

Panel brand / model / revision: ____________  Measured on: ____________

Driver chip markings on the panel's back (for `hub75-timing.md`; does not gate
the order): ____________

## Panel fit

| Done | Measure | Assumed value (source) | Acceptable | If out of range |
|---|---|---|---|---|
| [ ] | HUB75 header pin 1 position, relative to the inserts | (38.1, 32.7) (photo) | +/-0.2 mm | Move J4, then recheck the logo edge, U4, J5, R17 and R12 |
| [ ] | HUB75 orientation and pinout: key side, R1 at top left seen from behind, pin 8 to GND by continuity | As stated (standard pinout) | Exact match | Stop. Rotate J4 or correct the schematic |
| [ ] | Header shroud outline | x 32.9-45.9, y 25.4-57.8 (photo) | Right edge at x 46.4 or less, or bottom edge at y 58.7 or less, so it stays clear of the J2 pin tails | Move J2 right or down |
| [ ] | Shroud height and pin height above the panel PCB | Not known | Selected socket seats fully | Choose another J4 socket |
| [ ] | Frame depth behind the panel PCB | 11.5 (estimate) | At least 0.5 mm less than the seated board height, about 11 with C30734 (estimate). **Current numbers fail this** | Taller or long-tail J4 socket |
| [ ] | Board-to-frame gap with J4 seated, at all pin tails and at the solder under the USB shell tabs (the tabs end inside the board) | 0.5 (assumed) | Nothing touches the frame | Taller socket, or spacers at the screws |
| [ ] | Frame opening, left / top / right / bottom | x 9.4-150.6, y 14-66 (photo) | J2 and J4 tails at least 1.4 mm inside: bottom 62.85 or more | Move J2 or J4 so no tail is over the frame |
| [ ] | Three screw insert centres | (16.6, 6.7) (16.6, 73.3) (67.1, 73.3) (photo) | +/-0.1 mm for the 3.2 mm holes | Move or enlarge the holes and check nearby parts |
| [ ] | Insert thread, usable depth, and height relative to the frame | M3; depth and height not known | M3, flush with the frame | Change the hole size, screw length or spacers |
| [ ] | Panel 5 V connector outline, with its plug fitted | x 67.4-89, y 30-52 (photo) | Inside x 66.4 or more, y 29.0 to 53.0: at least 0.5 to the notch (x 65.9, y 28.5 to 53.5). The gap is 1.5 on all three sides if the photo is right, so **an error of 1 mm still fits, more does not** | Move the notch or board edge |
| [ ] | J2 plug outline when mated | x 45.9-61.7, y 67.3-80.6 (drawing estimate) | Clear of the bottom-right screw head, with room to pull the plug down | Move J2 up or left |
| [ ] | Panel 5 V connector orientation and polarity | Not known | Pigtail reaches J2 without a sharp bend | Reroute or replace the pigtail |
| [ ] | Pigtail length and J2-end housing | Length not known; VH housing (assumed) | VH 4-pin housing; reaches from the panel connector down and around to J2; spare length can be tucked away | Order or crimp a VH pigtail |
| [ ] | Pigtail pin order, by continuity | J2 pins 1-4 = 5V, 5V, GND, GND (assumed) | Exact match. **Reversed polarity can destroy the panel** | Re-pin the housing or correct the schematic |
| [ ] | Panel size and PCB edges | 160 x 80 (product page) | +/-0.5 mm; antenna still fully above the board's top edge (y 2.5), not the panel's | Update the outline, notch and case |
| [ ] | Panel depth | 14.5 (product page) | Total stack fits 43 mm case depth; 42.1 used now | Deepen the case |

## Case fit

| Done | Measure | Assumed value (source) | Acceptable | If out of range |
|---|---|---|---|---|
| [ ] | Diffuser size | 170 x 90 (assumed) | Covers the 160 x 80 panel | Resize the case |
| [ ] | Diffuser spacing | 8 (assumed) | Chosen by eye on a lit panel; case depth still closes | Change the case depth |
| [ ] | Tallest parts above the board | Mated VH plug 10.5, C2 7.7 (datasheets) | At least 1 mm to the case back | Deepen the case |
| [ ] | Antenna tip above the panel edge and behind the panel PCB | 3.5 above, 13 behind (estimate) | Espressif asks for 15 clear all round, so record the distance; the RSSI test below decides | Raise the antenna, or use the WROOM-1U |
| [ ] | Antenna to the case top wall | 1.5 (assumed case) | No metal nearby; the RSSI test below decides | Raise the case top |
| [ ] | Light sensor window, centred on U6 | (4.5, 4.9) (layout), beside the USER button | Clear view through the case back, not shaded by a cable or by a hand on the button | Move or widen the window |
| [ ] | Paperclip hole for BOOT, centred on SW2 | (67.9, 57.85) (layout); hole 2.0, with a guide tube behind it | A 0.8 to 1.0 wire, pushed in straight, meets the button. It clicks after 0.25. The panel's 5 V pigtail does not cross the hole | Move the hole, lengthen the tube, or tie the pigtail back |
| [ ] | Paperclip hole for RESET, centred on SW3 | (35.4, 6.85) (layout); as for BOOT | As for BOOT | As for BOOT |
| [ ] | Wall to button top, for both holes | 10.9 from the inner face of the case back, 13.9 from the outer face (assumed case) | Tube ends about 1.5 above the button and touches no part | Change the tube length |
| [ ] | STEMMA QT cable at J5 (prototypes) | J5 at (47.4, 36.0), vertical; mated plug 6.3 above the board (datasheet), so about 5 is left for the bend (assumed case) | Wires bend left without strain and run over J4 and the logo to the left wall. They stay away from the antenna (top right), the light sensor window and both paperclip holes | Tape the cable down |
| [ ] | J2 plug end to the case bottom wall | 4.4 (assumed case; 8.8 on the four-layer board). The plug ends 2.6 past the board edge. **Decided Dec 25, 2026 (owner): J2 stays, and the case gets about 5 more at the bottom**, so about 9.4 | Cable bends without straining the crimps | Add more depth at the bottom of the case |
| [ ] | USB-C face to the case outside | 4 (assumed case) | The bundled cable's plug seats fully | Recess the wall further |
| [ ] | USER button tip to the inner wall | 1.0; tip 1.7 above the board, travel 0.2 (datasheet, assumed case) | Plunger has free play at rest and a hard stop | Adjust the plunger |

## Fab quote

- [x] Assembly type: JLC Standard. JLC lists U3 and D2 as "Standard Only" parts (Dec 23, 2026).
- [ ] JLC Standard accepts parts past the board edge: U3 and J1.
- [ ] J4 is excluded from assembly and the order stays one-sided.
- [ ] If any answer is no: compare PCBWay before changing the
      layout.

## Prototype tests

These need a built board, so they gate the production run, not the first order.

- [ ] Wi-Fi RSSI in the closed case with the panel lit, compared with a bare
      module in the same place.
- [ ] Light sensor against a reference at the front of the clock: at several
      wall distances, after warm-up, and with D2 on and off (65 mm apart).
- [ ] Panel current: GPIO1 (TP15) against a meter in the panel lead at 0.5, 1 and 2.1 A. Expect 0.5 V per A.
- [ ] Clock at J4 pin 13 with R17 = 0 ohm: `hub75-timing.md`.
- [ ] +3V3 at the radio module during a Wi-Fi burst. Scope across C7, beside U3's supply pin, with a short ground spring, DC coupled, triggered on
      the falling edge, while the firmware sends at full power. Pass: it never goes below 3.0 V, the module's minimum; the dip should stay below about 0.15 V. The 10 uF capacitor C8 is
      25 mm from the module, so if the dip is larger, solder 10 uF across C7 and measure again.
- [ ] SW1 solder joints: four pads are shorter than Alps' pattern.

## Prototype batch record

One order, two buffers: some boards get SN74AHCT245DWR (C94773) in place of the 74HCT245, for an A/B test
(`hub75-timing.md`). An assembly order has one parts list, so ask the fab how to split it, or solder the
second buffer type by hand; neither is checked. On Dec 25, 2026 JLCPCB had 37 of C94773 in stock at $0.68 each ($0.52 at 50).

| Board number | Buffer | R16 value | Fitted options (R17 value, R20, J5) |
|---|---|---|---|
| | | | |
| | | | |
| | | | |
| | | | |
| | | | |

Loose parts to order together with the boards, not before: Nexperia 74HCT245D,653 (C5979) and SOIC-20 wide
breakout boards; spare ALS-PT19 (C146233); R16 and R20 spares in 10 kohm (C17414), 47 kohm (C17713) and 100 kohm (C149504);
R17 values: 0805 in 10, 22, 33 and 47 ohm; a STEMMA QT cable.

## Hand-assembly note

SW1 is specified for reflow only. On a hand-assembled board, reflow it with hot
air or a plate, or leave it off and wire a button to BTN_USER and GND.
