# Layout notes: placement, routing, PI/SI, open questions

Review file: `calclock-placement.pdf` (front and back plots, then
every 3D view in `renders/`).
Routed, but **provisional**: no physical panel has been measured yet. See
"Routing and PI/SI" below.

Coordinates are panel rear-view millimetres: (0,0) is the panel's top-left
corner seen from behind. On the KiCad sheet that point is (40,40).

This file describes today's layout and its reasons. The limits that a layout must keep, and
what is free, are in `docs/placement-constraints.yaml`. Names below such as `body-gap` are entries in that file.

## Orientation

F.Cu faces away from the panel and carries every part, all test pads and the
logo. J4 alone is on B.Cu: a vertical female socket that plugs onto the
panel's shrouded pin header, so the board sits parallel to the panel. J4 is
soldered by hand and excluded from the placement file. Everything else is
still one-sided factory assembly.

## Outline

75.5 x 75.5 mm overall with one notch. Vertices: (-4,2.5) (64,2.5) (64,58)
(71.5,58) (71.5,78) (-4,78).

- The board now fits behind the panel. Pass 1 needed a strip below the panel
  only because its parts faced the panel; that strip is gone.
- Left edge reaches past the panel so USB-C can meet the case side wall.
- The notch clears the panel's own 5 V connector and plug.
- Three M3 holes match panel frame inserts (`screw-holes`).

Assumed case envelope and depth: `inside-case` and `part-height`. Today's stack uses 42.1 mm of the
43 mm depth, with the mated VH plug as the tallest part.

## Placement

- U3 at the top edge, antenna pointing up and fully past the board edge. The
  WROOM-1U end line is on silkscreen; the WROOM-1 outline past the edge is on
  F.Fab only.
- U4 and U5 below U3, to the right of J4, with their outputs facing J4.
- J1 on the left edge, then U1, F1, D1, C2 and J2 in a row; U2 just below.
- J2 is a side-entry VH header (B4PS-VH, C157996). Its plug points down, about
  5 mm clear of the panel's 5 V connector.
- Logo reserve 36.3 x 33.1 mm, x -3.4 to 32.9, y 17.5 to 50.6, with
  TP1-TP11 in one row directly below it. Rules: `logo-size`, `logo-clear`.
- SW1 (USER) at the top-left corner, pressed from the left side of the case,
  the same side as USB-C. Alps SKRTLAE010 (C110293), a side-push SMD switch
  with frame solder pads and locating pegs. Its tip is flush with the board
  edge, 1.7 mm above the board, about 1 mm from the assumed inner wall. The
  case needs a plunger or flexure there; travel is 0.2 mm.
- Right column: U6 (ALS-PT19 light sensor) with R16 and C11, BOOT, RESET. J5 (DNP) is on the right edge below
  the notch, facing right. U6 is
  about 4 mm from U3, whose 3.1 mm high metal can may shade the 0.6 mm high sensor; place the case window
  with that in mind.
- R8 (USER button pull-up) is between SW1 and H1, above the logo.
- J2 pins are labelled +5V, +5V, GND, GND on silkscreen, below the connector.
  The mated plug hides that row, so +5V and GND are repeated between the leads. This is the board's own
  pinout; check the pigtail against it (`panel-verification.md`).
- D2, R12 and C12 in the bottom-left corner below J1. C12 is directly above
  D2's VDD pin. D2 is about 90 mm from
  U6 to keep LED light off the sensor.
- D3 (+5V) and D4 (+3V3) diagnostic LEDs, with R14 and R15, in a column
  between U2 and J2. Silkscreen "5V" and "3V3" to the right of each LED. They
  are at least 65 mm from U6 and outside the logo reserve. The test-point row has
  no room for them beside it.
- R13 (LED data pull-down) between BOOT and RESET, near U5's input side.
- C9 (U4 decoupling) above J4. There is no room for it beside U4's VCC pin with a
  2 mm body gap, so a 1 mm wide B.Cu track about 10 mm long joins them, with two
  vias at each end. Check U4's supply ripple on the prototype.
- Body gap around tall and hot-air parts: `body-gap-tall`. The
  column U3, U4, U5, J2 and the screw H3 has no spare room: moving one of them
  breaks this rule. DRC checks it.
- Pad gap for hand soldering: `pad-gap`.

## Sample artwork in the logo reserve

The reserve holds "YOUR LOGO HERE" and finish swatches, to show on the first boards which looks
the process gives. Everything is in one KiCad group, `LOGO_SAMPLE`: delete the group
when the real logo comes. The copper has no net.

Lettering: YOUR is white with a silver outline, LOGO is black over copper in a silver plate, and
HERE is bare laminate with a white outline.

| Swatch label | Copper | Mask | Silkscreen | Expected look |
|---|---|---|---|---|
| BLACK (white frame) | no | yes | no | Black over laminate |
| BLACK +CU (white frame) | yes | yes | no | Black over copper: slightly different shade, raised |
| WHITE | no | yes | yes | White |
| WHITE +CU | yes | yes | yes | White, raised |
| SILVER | yes | open | no | Silver HASL |
| TAN | no | open | no | Bare laminate |
| WHITE +SILV | yes | open | yes, in the middle | White on silver. **The fab may remove the white** |
| WHITE +TAN | no | open | yes, in the middle | White on laminate. **The fab may remove the white** |

Our order files contain the white of the last two swatches; the fab may still remove it in its own
preparation step.

Bottom row, blended shades from stripes: W25, W50 and W75 are 25, 50 and 75 % white on black.
S25, S50 and S75 are the same in silver, on black over copper. S+W is silver and white side by side,
25 % each. The smallest stripe and gap are 0.25 mm. Expected looks are not confirmed until boards arrive.
The 3D renders draw bare laminate almost black, so HERE, TAN and WHITE +TAN look wrong there.

## Version text and serial number area

- **Version:** two silkscreen lines, "CalClock V2" and the version, above the
  logo and left of the serial number area. The version is plain text, not a KiCad text variable: a
  variable prints wrongly in any tool that does not get its value. There is no copy
  in copper, because the board is inside a case and the silkscreen does not wear. The
  git commit is in the release notes; a file cannot contain its own commit hash.
- **Serial number area:** x 20.5 to 32.5, y 4 to 17, between H1 and C7, on F.Cu so
  it stays visible after assembly. `SERIAL_RESERVE` bans tracks, vias, pads and
  parts there. The GND pour stays, because JLCPCB prefers large copper under the
  code. The 10 x 10 mm white square is JLCPCB's position marker for its QR code, and
  the serial number goes below it. Without that service it is a blank to write on.
  The owner chose the 10 mm code on Dec 23, 2026, and a smaller logo reserve to fit
  it: the top edge moved down 7 mm. BTN_USER runs on B.Cu below this area.

Fab services, read on Dec 23, 2026:

| | JLCPCB | PCBWay |
|---|---|---|
| Number on each board | Yes: QR or Data Matrix, number, or both | Yes: number or QR |
| Fee | Free | Not published; ask at the quote |
| Size | 5, 8 or 10 mm square; number only, 2 x 10 mm | Not published |
| Position | A solid silkscreen square of that size, and "Specify Position". Otherwise any empty area, which could be the logo | Ask at the quote |
| Quiet zone | No figure: keep away from tracks, holes and other silkscreen | Not published |
| Limits | Numbers can have gaps. No claims if a code does not scan | Gap-free numbers need partly manual printing |
| Fab's own order number | Not added since May 2026. Do not add "JLCJLCJLCJLC" | Added by default. Free to position with "WayWayWay"; $1.50 to remove (2023 page) |

Sources: [JLCPCB](https://jlcpcb.com/help/article/How-to-mark-on-PCB),
[PCBWay serial numbers](https://www.pcbway.com/helpcenter/ordering_parameter_instruction/Add_Serial_Numbers_on_PCBs.html),
[PCBWay product number](https://pcbway.com/blog/help_center/Notes_of_Product_No_on_Your_PCB_78d5a03c.html).

## Routing and PI/SI

Provisional. Moving J4, J2, a mounting hole or the outline after the panel is
measured means re-routing that area: see `scripts/routing/README.md`. Method: USB, power and ground by explicit
geometry; other nets by a grid router; DC drop from a resistive solve of the
filled copper (45 C copper, 0.2 mm grid).

**Stackup.** JLC 7628 4-layer, 1.6 mm: L1 signal and +5V (35 um), 0.2104 mm
prepreg, L2 GND (15 um), about 1.06 mm core, L3 GND (15 um), 0.2104 mm prepreg,
L4 signal, VBUS and +3V3 (35 um). There is no power plane. Both inner layers
are one unbroken GND area, so every outer trace has solid ground under it.

**Rules used.** Track and space 0.2 mm minimum, via 0.6/0.3 mm, copper to edge
0.5 mm, hole to hole 0.25 mm. Copper near the screws: `screw-keepout`.

**USB.** 0.30 mm wide, 0.20 mm gap on L1: 89 ohm differential by a 2D field
solve (86 to 92 over the expected dielectric spread; a second solver gives 92). D+ 72.0 mm, D-
71.2 mm, no vias. U1 carries D- on pins 1/6 and D+ on 3/4, so the pair reaches
U3 uncrossed. The 0.20 mm gap runs up to
the U3 pads. A V-shaped bump in D- beside U1 matches the lengths. Fine for the
ESP32-S3, which is full speed (12 Mbit/s) only.

**+5V.** At 2.5 A: 4.5 mV J1 to F1, 6.1 mV F1 to J2, 2.4 mV ground return.
About 13 mV of copper in total, before the PTC.

**HUB75.** U3 to J4 totals 38 to 56 mm, OE 89 mm. HUB_CLK stays on L1 with no
vias: 37 mm to U5 and 14 mm to J4.

**Antenna.** No track or via above y 3.0; the antenna is fully off the board.

**Placement changes made for PI/SI:**

- C8 (10 uF) moved next to C7 and the module's 3V3 pin; C6, R3 and R5 moved
  down. The USB pair passes between C6 and R3.
- C12 moved from beside R12 to D2's VDD pin.
- TP5 (CLK) moved out of the test-point row to beside U5, so the clock stub is
  4.9 mm.
- F1 moved 1 mm right to make a lane for the USB pair.

## Consequence of the orientation

**The light sensor and RGB LED face the back of the case**
(rear-facing sensor accepted Dec 22, 2026). The sensor needs a rear
window. The LED is not visible from the front.

## Assumptions and open questions, by rework risk

Measurements and limits: `panel-verification.md`. Its panel-fit and
case-fit tables must pass before routing sign-off or a fab order.

1. **J4 mating height.** The panel frame looks about 11.5 mm deep behind the
   panel PCB. The candidate socket (C30734, 8.5 mm) gives roughly 11 mm
   (estimate), so the board may touch the frame just before the socket seats.
   The USB shell tabs sit over the frame but do not reach it: HRO's drawing gives
   1.01 +/-0.10 mm below the board surface, so they end about 0.5 mm inside the
   1.6 mm board. Only their solder needs a small gap. Measure shroud height and frame depth, then pick the socket. A
   taller or long-tail socket covers the gap.
2. **Panel brand.** Header, power connector, frame and insert positions are
   scaled from Waveshare's rear photo, about +/-1 mm. Another brand can move
   all of them. Measure a real panel before finalising the outline.
3. **Antenna surroundings.** The antenna tip is about 3.5 mm above the panel
   edge and roughly 13 mm behind the panel PCB. Espressif asks for 15 mm clear
   in all directions, and the case top wall is about 1.5 mm away. Closer to
   the panel than pass 1. Test RSSI; more height above the panel is the fix.
4. **VH pigtail.** The cable leaves J2 downward and loops back up to the panel
   connector. The mated plug ends at y 76.2, about 8.8 mm from the assumed
   case bottom wall, so check the cable bend and length. Confirm the
   cable's far end is a VH housing, not fork terminals, and check its pin
   order.
5. **Diffuser size and spacing.** 170 x 90 and 8 mm assumed. They set the case
   size but no longer affect any part position.
6. **USB reach.** The connector face is about 4 mm inside the assumed case
   outside. The wall needs a recess for the plug.
7. **Assembly.** U3 overhangs one edge and J1 another. Confirm that JLC
   Standard assembly accepts both. Economic does not take the module.
8. **U6 footprint.** Everlight's pads, each 0.3 mm longer on the outside for hand
   soldering. Check one joint and the collector mark on a sample.

9. **SW1 pads.** Four pads are slightly shorter than Alps' land pattern, which
   is too close to the peg holes for the 0.25 mm rule. Check solder joints on
   the first boards.

Solder J4 last, with the board screwed to the panel and the socket already
plugged in. That sets its position and height from the real parts.

Adafruit notes that its 2.5 mm 64x32 panel swaps green and blue. Firmware only.

## D2 (XL-5050RGBC-2812B-S)

Datasheet p. 11: 1=VDD, 2=DOUT, 3=VSS, 4=DIN, in the same corners as the stock KiCad
WS2812B footprint. Its 1.5 x 0.9 mm pads hold 0.9 mm of each 1.0 mm terminal and reach
0.5 mm past its end. The datasheet suggests 1.3 x 1.3 mm pads, 0.25 mm closer to the middle. RGB_DATA crosses the board from U5 to
R12; route it over solid ground. The XL-5050RGBC-2812B, fitted until Dec 25, 2026, has the same drawing.

## DRC

KiCad 10.0.9, with schematic parity: 0 unconnected items and 0 parity issues.
No findings are waived; any would be in `known-violations.txt`. Run
`uv run scripts/check.py` for all checks.

- U3 and J1 overhang the board edge. Their project footprints have the
  off-board silkscreen removed; the full outlines are still on F.Fab.
- U3 uses a project copy of the stock footprint with its 12 thermal via
  drills enlarged from 0.2 to 0.3 mm, the project minimum. Pads are still
  0.6 mm.
- `calclock.kicad_dru` holds the project rules: pour connections, fab limits,
  hand-solder gaps, and USB, HUB_CLK and 5V spacing. Its comments give the source
  of each value.

DRC does not check the panel connector and frame zones on Dwgs.User.
`scripts/panel_check.py` does, and also the gap from each part to the board edge.
J1, SW1 and U3 cross the edge on purpose, so it checks how far they do.

## Sources

- Panel rear view and size: <https://www.waveshare.com/rgb-matrix-p2.5-64x32.htm>
- Panel depth and colour swap: <https://www.adafruit.com/product/5036>
- Antenna: <https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/pcb-layout-design.html>
- VH height: <https://www.farnell.com/datasheets/2322788.pdf>
- Light sensor: <https://cdn-shop.adafruit.com/product-files/2748/2748+datasheet.pdf>
- LED: <https://www.lcsc.com/datasheet/C22461793.pdf>
- J4 candidate: <https://www.lcsc.com/product-detail/C30734.html>
