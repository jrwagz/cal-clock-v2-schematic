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

100 x 75.5 mm, x -4 to 96 and y 2.5 to 78, with one closed window, x 65.9 to 90.5 and y 28.5 to 53.5 (owner, Dec 27, 2026:
`board-corner`, `board-far-corner`, `connector-window`).

- The board fits behind the panel. Its left edge reaches past the panel so USB-C can meet the case side wall.
- The panel's own 5 V connector and plug stand in the window, with 1.5 mm on all four sides. That meets the hard limit of 0.5
  and the wish of 1.5 (`edge-off-5v-connector`, `edge-off-5v-margin`). The connector's position is only known to +/-1 mm, so
  **measure the panel before ordering boards**. The fab's router leaves the window's inner corners slightly round.
- Four M3 holes, H1 to H4, match panel frame inserts (`screw-holes`). H4 (top right) is new and has only ground copper near it.
- H5, 5.0 mm and not plated, goes around a plastic stud of the panel frame at (6.7, 55.5) (`stud-hole`). J1 is the nearest part, 2.0 mm
  from the hole. The position comes from photos too.

Assumed case envelope and depth: `inside-case` and `part-height`. Today's stack uses 42.1 mm of the
43 mm depth, with the mated VH plug as the tallest part.

## Placement

- **The logo is below the window** (owner, Dec 28, 2026). That frees the area left of J4 for the buffers and the panel lines.
- U3 at the top edge, near the middle, antenna pointing up and fully past the board edge. The
  WROOM-1U end line is on silkscreen; the WROOM-1 outline past the edge is on
  F.Fab only.
- U4 (G1, G2, B, D, LAT, OE) is below U3, right of J4. U5 (R1, B1, R2, B2, A, C, CLK and LED data) is below U3, left of J4. The pin map follows
  this placement, so no HUB75 line needs a via. R17, the clock resistor, marked CLK, is below U5, between its pin 12 and J4
  pin 13. Strips of ground with vias run between many of the panel lines.
- R18 (current shunt) joins the +5V pour to J2's own pour, +5V_PANEL, between F1 and J2. Its pads are solid in both pours, set on the pads.
  U7 pins 3 and 4 measure at R18: each has its own track to it, and two areas (`U7_SENSE_P`, `U7_SENSE_N`) keep the +5V and +5V_PANEL
  pours away from the pins. What copper still adds to the reading is 0.1 mV or less of 21 mV at 2.1 A (calculated; 0.3 to 0.5 mV when the +5V pour
  touched pin 3). `scripts/pad_copper.py` fails if a pour touches either pin. Calibration on the prototype removes the fixed part.
  U7 and C14 are above it, clear of J2's plug. The amplifier's output runs up to R19, left of J4, and PANEL_I from there past the
  test pad TP15 (IO9) to GPIO9. C13 is on that line below U3, 6.6 mm from the pin.
- [J6](README.md#expansion-header-j6) sits between U3 and the right edge, below BOOT, pin 1 at (62.13, 22.7), pin 15 at (79.91, 22.7).
  Leave it empty until panel clearance is measured. Fit short tails from the component side only.
  Pins 3, 9, 13 and 14 are ground. The 13/14 column separates the two supplies.
  The 3.3 V feed runs directly through pin 11 to pin 12 at 0.5 mm or wider.
  A 0.6 mm track joins pins 15 and 16. With each pin loaded alone at 0.2 A, the copper
  model gives 13.79 and 13.51 mV from U2 to pins 11 and 12 respectively, and
  12.55 and 12.90 mV from F1 to pins 15 and 16 respectively.
- J5 (STEMMA QT) is above the window, right of BOOT, turned 90 degrees. R7 is below it, and R6 is right of it, past the wide +3V3 track: SDA goes on 8 mm
  from J5 to reach it, with 2 mm on B.Cu. It is vertical: 4.25 mm high, 6.3 mm with
  its plug. Pin 1 (GND) is the highest one. **The wires leave straight away from the board. Bend them right or down, and tape them down.
  Do not lead them up or left**: the light sensor U6 is 6.7 mm to the left and U8 beyond it, the paperclip hole for BOOT 10.5 mm, and the antenna of U3 is farther left.
  Between the plug and the assumed case back there are about 5 mm for the bend.
- J1 on the left edge, then U1, F1, R18 and J2 in a row, with D1 and C2 above F1. U2 (LDO) is below the screw H1, between RESET and U5.
- J2 is a side-entry VH header (B4PS-VH, C157996). Its plug points down.
- J2's pins are straight below the shroud of the panel's HUB75 header, 1.25 mm from it (`tails-off-shroud`). Its mated plug ends 2.9 mm past the board edge
  and 4.1 mm above the assumed case bottom. The case gets about 5 mm more there (owner, Dec 25, 2026; `j2-plug-room`).
- Logo reserve 23.5 x 21.4 mm, x 71.1 to 94.6, y 55.2 to 76.6. Rules: `logo-size`, `logo-corner`, `logo-clear`.
- SW1 (USER) at the left edge, centred at y 19.0, pressed from the left side of the case,
  the same side as USB-C. Alps SKRTLAE010 (C110293), a side-push SMD switch
  with frame solder pads and locating pegs. Its tip is flush with the board
  edge, 1.7 mm above the board, about 1 mm from the assumed inner wall. The
  case needs a plunger or flexure there; travel is 0.2 mm.
- D5, the clamp of the USER line, is 5.6 mm right of SW1, on the way to U3. D6, the clamp of the BOOT line, is between BOOT and J6. Each has a
  ground via at its pad.
- U6 (ALS-PT19 light sensor) is at the top edge, right of U3, at (76.9, 4.9). It is 19 mm from the metal can of U3, which is too low to shade it. The
  tallest neighbour is the plug of J5, 5.7 mm to the right of U6's centre, on prototypes only. C11 and R20 (switched range, not fitted) are between U3 and
  U8; C11 is 8.6 mm from the ADC pin, GPIO2. R16 is right of U6.
- U8 (VEML7700-TT, I2C, first five boards) is left of U6, its light spot at **(71.95, 6.1)**, 5.1 mm from U6, so that one case window serves both and
  both see the same light. It is 2.35 mm high, and its body ends 1.2 mm from U6's: by geometry it stands before the sky for U6 below about
  48 degrees on the left, but its body is clear, so the real shading is not known. The plug of J5 hides about 45 degrees on the right. For U8, that plug
  hides about 20 degrees and U3's can under 4. The outline of the plug is assumed: as wide as J5's body, 6.3 mm high.
- **U8 is 61.0 mm from D2, less than the 65 mm wished for U6** (`leds-off-sensor` is for U6 only). By distance alone, D2 is about 14 % brighter there. There is
  no place within 15 mm of U6 that keeps 65 mm. Firmware must switch D2 off while it reads U8. D4 is 68 mm away and D3 94 mm.
- C15 is below left of U8, about 4 mm along the copper from its supply pin. The +3V3 feed, right of U8, and SCL, left of it, pass other tracks on B.Cu, 1.9 and 4.6 mm long.
- BOOT (SW2) is above the window, between U3 and J5. RESET (SW3) is in the top left corner, above SW1.
- Test pads are where they route shortest: TP1 and TP3 (bench 5 V, [never together with USB](panel-verification.md#never-two-5-v-supplies-never-a-live-plug)) above D1, TP2 (3.3 V sense) at the bottom edge, left of D4, TP4 (OE)
  between U3 and U4, TP8 to TP10 (UART) right of U3, TP12 (EN) below RESET, TP13 (IO0) right of BOOT, TP14 (ALS) below
  U6, TP15 (IO9) below the left end of U5, TP16 (VBUS) beside C1, TP17 (+5V PANEL) right of J2.
- FID1 to FID3, the marks for the placement machine, are at (0.4, 12.75), (91.6, 11.9) and (0.4, 73.6). Each is at least 4.4 mm from the board edge.
- J2 pins are labelled GND, GND, +5V, +5V on silkscreen, below the connector.
  The mated plug hides that row, so GND and +5V are repeated between the leads. This is the board's own
  pinout; verify the crossed C49384153 and the panel against it (`panel-verification.md`).
- F1 has "NO POWER? CHECK F1" above it and "4A FUSE" beside its name on silkscreen: the first part to check on a dead board (`label-fuse`).
- D2 (RGB LED) is above J2, left of J4's lower end, with C12 right of it. R12 is above C2. D2 is 65.3 mm from
  U6, the nearest LED. D4 is 70 mm away and D3 99 mm, to keep LED light off the sensor (`leds-off-sensor`).
- D3 (+5V) with R14 is in the bottom left corner, and D4 (+3V3) with R15 is at the bottom edge, left of H3. Silkscreen says "5V" and "3V3".
- R13 (LED data pull-down) is above U5, at its input side.
- C9 (U4 decoupling) is right of U4, 3.4 mm from its VCC pin, because of the 2 mm body gap. C10 is 6.3 mm from U5's.
  C14 is 2.7 mm from U7's supply pin.
  Check the supply ripple of both buffers on the prototype.
- C7 (100 nF) is 3.5 mm from U3's supply pin, and C8 (10 uF) is 12 mm away, between the regulator and U3. One +3V3 pour joins U2, C8, C7 and that
  pin. The prototype test "+3V3 at the radio module" in `panel-verification.md` decides whether that is enough.
- Body gap around tall and hot-air parts: `body-gap-tall`. DRC checks it.
- Pad gap for hand soldering: `pad-gap`.

## Sample artwork in the logo reserve

The reserve holds "YOUR LOGO HERE" and finish swatches, to show on the first boards which looks
the process gives. Everything is in one KiCad group, `LOGO_SAMPLE`: delete the group
when the real logo comes. The copper has no net.

Lettering: YOUR is white with a silver outline, LOGO is black over copper in a silver plate, and
HERE is bare laminate with a white outline.

| Swatch label | Copper | Mask | Silkscreen | Expected look |
|---|---|---|---|---|
| BLK (white frame) | no | yes | no | Black over laminate |
| BK+CU (white frame) | yes | yes | no | Black over copper: slightly different shade, raised |
| WHT | no | yes | yes | White |
| WH+CU | yes | yes | yes | White, raised |
| SILV | yes | open | no | Silver HASL |
| TAN | no | open | no | Bare laminate |
| W+SLV | yes | open | yes, in the middle | White on silver. **The fab may remove the white** |
| W+TAN | no | open | yes, in the middle | White on laminate. **The fab may remove the white** |

Our order files contain the white of the last two swatches; the fab may still remove it in its own
preparation step.

Expected looks are not confirmed until boards arrive.
The 3D renders draw bare laminate almost black, so HERE, TAN and W+TAN look wrong there.

## Version text and serial number area

- **Version:** two silkscreen lines, "CalClock V2" and the version, at the left edge,
  above the serial number area. The version is plain text, not a KiCad text variable: a
  variable prints wrongly in any tool that does not get its value. There is no copy
  in copper, because the board is inside a case and the silkscreen does not wear. The
  git commit is in the release notes; a file cannot contain its own commit hash.
- **Serial number area:** x -3.3 to 8.7, y 36 to 49, at the left edge between SW1 and J1 (`serial-corner`), on F.Cu so
  it stays visible after assembly. `SERIAL_RESERVE` bans tracks, vias, pads and
  parts there. The pours stay, because JLCPCB prefers large copper under the
  code: GND on both layers. The 10 x 10 mm white square is JLCPCB's position marker for its QR code, and
  the serial number goes below it. Without that service it is a blank to write on.
  The owner chose the 10 mm code on Dec 23, 2026.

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
measured means re-routing that area. The scripts in `scripts/routing/` measure this board, but cannot re-route it: see their
`README.md`. The DC drop is from a resistive solve of the filled copper (45 C copper, 0.2 mm grid).

**Stackup.** 2 layers, 1.6 mm: F.Cu (35 um), 1.51 mm FR-4, B.Cu (35 um). F.Cu carries the parts, +5V, VBUS, +3V3
and most tracks. B.Cu is the ground plane: 95.1 % of its ground is one piece, 28.8 mm of tracks cross
it, and the longest cut in it is 6.0 mm, the hole H5. The rest of F.Cu is ground too, and 681 vias are on the board.

**Rules used.** Track and space 0.2 mm minimum, via 0.6/0.3 mm, copper to edge
0.5 mm, hole to hole 0.25 mm. Copper near the screws: `screw-keepout`.

**USB.** 0.30 mm wide, 0.20 mm gap on F.Cu. The ground is now 1.51 mm away, so the pair is not 90 ohm: about 113 ohm
differential over the back alone (a second solver gives 117), and about 101 with the ground pour 0.2 mm beside both lines. D+
71.3 mm, D- 71.6 mm, no vias. U1 carries D- on pins 1/6 and D+ on 3/4, so the pair reaches
U3 uncrossed. Fine for the ESP32-S3, which is full speed (12 Mbit/s) only.

**+5V.** The model gives 10.8 mV J1 to F1 at 2.55 A, 3.76 mV F1 to J2 at 2.5 A and 2.29 mV ground return at 2.55 A.
About 17 mV of copper in total. The fuse F1, and the shunt R18 (25 mV), come on top. The branch to the buffers, J6 and U2 (LDO) goes up between J4 and the window.
On its way to U2 it passes behind signals in two tracks on B.Cu, 0.5 mm wide, with two vias at each end. From F1 to the LDO input the copper drops 28 mV at 0.5 A with the panel on, which is harmless:
the LDO has more than 1 V to spare. **+3V3.** 3.9 mV from U2 to U3 at 0.5 A.

**HUB75.** U3 to J4 totals 11 to 47 mm, all on F.Cu without a via. HUB_CLK is 21 mm to U5 and 26 mm from there to J4, including R17. The R, G and B lines are 15 to 36 mm shorter than the clock, about 0.2 ns at most.

**Noise.** `scripts/score/report.py` passes all 17 limits. The worst simulated noise is 13 % of its limit, with fast edges, on HUB_A between U3 and U5.
ALS_OUT is 25.8 mm long, all on F.Cu, and no track of another signal runs within 1 mm of it (nearest: 1.07 mm). Only pads are nearer: the two pins of U3 beside its own, and TP8, each 0.7 mm away. Its noise is not measured: average the readings.
The panel current signal is 44 mm long from U7 to R19 and 33 mm from there to GPIO9. No panel signal runs within 1 mm of it, but the LED data line does
for 10 mm before R19, and USB D+ for 18 mm after it. Its noise is not calculated either: on the prototype, compare
its readings with the clock, the LED and USB on and off.

**Antenna.** No track or via above y 3.0; the antenna is fully off the board.

## Heat

Calculated, not measured. Listed: every part that can make more than about 20 mW.

- **Typical:** 5.0 V at J1, panel 0.5 A and module 0.20 A (both assumed), HUB75 clock 10 MHz. Total at J1: 0.74 A, with
  0.04 A for the LEDs. The buffers add 0.01 A, 0.04 A at worst: left out.
- **Worst:** 5.5 V at J1, no drop on the way, panel at the firmware cap of 2.1 A, module at its Wi-Fi peak of 0.35 A (assumed), 0.15 A from J6 at 3.3 V
  and 0.05 A at 5 V, D2 full white, 20 MHz. Total 2.69 A. Wi-Fi peaks are short, so the average of U2 and U3 is lower.

| Part | Formula | Typical | Worst | Source of the numbers |
|---|---|---|---|---|
| U3, radio module | 3.3 V x I | 0.20 A: **0.66 W** | 0.35 A: **1.16 W**, of which about 0.1 W leaves as radio waves | Module datasheet, table 12: 355 mA peak at 20.5 dBm |
| U2, regulator | (Vin - 3.3 V) x I | 1.65 V x 0.20 A: **0.33 W** | 2.2 V x 0.50 A: **1.10 W**. J6 empty: 0.77 W | AP2114 Rev. 2.2 |
| F1, fuse | I² x R | 0.74 A, 35 mohm cold: **19 mW** | 2.69 A, 50 mohm warm (assumed): **0.36 W** | JDT datasheet; [F1 table](docs/design-decisions.md#circuit) |
| D2, RGB LED | 5 V x (3 x 12 mA x brightness + 0.6 mA) | 10 % white (assumed): **21 mW** | 36.6 mA at 5.5 V: **0.20 W**, part of it light | XINGLIGHT datasheet, p. 5 |
| U5, buffer | V² x f x (30 pF + 50 pF) per output, plus the extra supply current of 3.3 V inputs | Clock 10 MHz, 4 colour lines 2.5 MHz average: **42 mW** | Clock 20 MHz, 4 lines 10 MHz: **0.15 W** | Nexperia datasheet, CPD and delta ICC; load of 50 pF assumed |
| U4, buffer | As U5 | 2 colour lines: **11 mW** | **55 mW** | As U5 |
| J1, USB-C | I² x R, 4 + 4 contacts in parallel | **11 mW** | **0.14 W**, shared with the plug | 40 mohm per contact assumed; HRO's drawing gives no value |
| J2, panel power | I² x R, 2 + 2 contacts | 10 mohm: **3 mW** | 20 mohm, aged: **88 mW** | JST VH: 10 mohm new, 20 after tests |
| R18, shunt (prototypes) | I² x 10 mohm | **3 mW** | 2.1 A: **44 mW** | Rated 1 W |
| Copper of the supply paths | I x drop | **7 mW** | **60 mW**, spread over the board | "Routing and PI/SI" above |
| **Sum** | | **1.1 W** | **3.4 W** | |

Below 20 mW even at worst: D3 with R14 (15 mW), D4 with R15, D1 (leakage 2 mW), U1, U6, U7, U8, R12 and the pull resistors.

**U2 is the one to watch.** With the datasheet's 128 °C/W without a heatsink it gets 42 °C warmer than the air at the typical load, and 56 °C
with 5.5 V at J1. At the worst load it would be 141 °C warmer, and still 99 °C with J6 empty: fine for a short Wi-Fi peak, too hot if it lasts.
The limits of J6 ([README](README.md#what-j6-can-deliver)) assume about 1.53 V across U2. A supply near 5.5 V leaves less room than that.
The board's copper helps by an unmeasured amount. The tests of U2 and F1 in the closed case are in [`panel-verification.md`](panel-verification.md#supply-tests).

## Consequence of the orientation

**The light sensors and RGB LED face the back of the case**
(rear-facing sensor accepted Dec 22, 2026). The sensors share one rear
window. The LED is not visible from the front.

**Light sensor reading.** R16 is 47 kohm: about 0.71 V at 100 lx, saturating at about 400 lx. The case needs an
opaque wall between the panel cavity and the sensor window, or the sensors read the panel's own light.

**Sensor window.** One window for U6 at (76.9, 4.9) and U8 at (71.95, 6.1): about 10 x 4.5 mm, centred at **(74.4, 5.5)**. That leaves 2.4 mm to the guide
tube for BOOT. The same window for both keeps the comparison fair. A board with only one sensor can have a smaller window at that sensor.

**Paperclip holes.** The case back needs one hole over BOOT (SW2), centred at **(73.3, 12.2)**, and one over RESET (SW3), centred at
**(5.6, 8.9)**, in the panel rear-view coordinates above. The window for the light sensors is centred at **(74.4, 5.5)**; U6 is 8.1 mm and U8 6.2 mm from the BOOT hole:
leave a wall between them, and keep the guide tube out of the sensor's view. The USER button is pressed from the left side at y **19.0**.

- Hole 2.0 mm, for a wire of 0.8 to 1.0 mm. Print a guide tube behind each hole, 2.0 mm inside and about 4 mm outside, that ends
  about 1.5 mm above the button. Without it, a tilted wire can miss: the button's round top is only 2 mm wide.
- With the assumed 43 mm case, the button top is 10.9 mm behind the inner face of the back, and 13.9 mm behind its outer face. The
  button needs 0.25 mm of travel. A stop for the wire is not needed: the button rests on the board.
- Near BOOT, the tall part is J5, centred 10.5 mm to the right of the centre: 4.25 mm high, 6.3 mm with its plug, so a 4 mm tube fits. A header in J6 starts 6.6 mm below the centre. **Keep the
  STEMMA QT wires out of the way of the hole.** The panel's own 5 V plug starts about 18 mm below the centre. Near RESET, everything within 9 mm is low.
  The screw H1 is 11 mm away, centre to centre.
- Close to both buttons there are only 3.3 V, ground and signals. +5V is farther away: about 9 mm from BOOT and 16 mm from RESET. A
  tube keeps the wire off all of them.

## Assumptions and open questions, by rework risk

Measurements and limits: `panel-verification.md`. Its rows
marked "Before the order" must pass before routing sign-off or a fab order.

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
4. **VH pigtail.** The cable leaves J2 downward and turns back up over the side with the parts to the panel
   connector, which stands in the window. The mated plug ends at y 80.9, about 4.1 mm from the assumed
   case bottom wall. The case gets about 5 mm more there. Still check the cable bend and length. Confirm the
   cable's far end is a VH housing, not fork terminals, and check its pin
   order.
5. **Diffuser size and spacing.** 170 x 90 and 8 mm assumed. They set the case
   size but no longer affect any part position.
6. **USB reach.** The connector face is about 4 mm inside the assumed case
   outside. The wall needs a recess for the plug.
7. **Assembly.** U3 overhangs one edge and J1 another. Confirm that JLC
   Standard assembly accepts both. Economic does not take the module.
8. **U8 footprint.** Pads are Vishay's. The drawing does not say how the part sits on them; we let the pads reach 0.3 mm past its lead edge.
   Check the joints on the first boards.
   **U6 footprint.** Everlight's pads, each 0.3 mm longer on the outside for hand
   soldering. Check one joint and the collector mark on a sample.

9. **SW1 pads.** Four pads are slightly shorter than Alps' land pattern, which
   is too close to the peg holes for the 0.25 mm rule. Check solder joints on
   the first boards.

Load the firmware first (`panel-verification.md`, "Programming"). Solder J4 last, with the board screwed to the panel and the socket already
plugged in. That sets its position and height from the real parts.

Adafruit notes that its 2.5 mm 64x32 panel swaps green and blue. Firmware only.

## D2 (XL-5050RGBC-2812B-S)

Datasheet p. 11: 1=VDD, 2=DOUT, 3=VSS, 4=DIN, in the same corners as the stock KiCad
WS2812B footprint. Its 1.5 x 0.9 mm pads hold 0.9 mm of each 1.0 mm terminal and reach
0.5 mm past its end. The datasheet suggests 1.3 x 1.3 mm pads, 0.25 mm closer to the middle. RGB_DATA runs 8.5 mm from U5 to
R12, and 19 mm from there to D2. The XL-5050RGBC-2812B, fitted until Dec 25, 2026, has the same drawing.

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
`scripts/panel_check.py` does, and also the gap from each part to the board edge. Parts closer than JLCPCB's 2.5 mm are listed there with a reason.
J1, SW1 and U3 cross the edge on purpose, so it checks how far they do.

## Sources

- Panel rear view and size: <https://www.waveshare.com/rgb-matrix-p2.5-64x32.htm>
- Panel depth and colour swap: <https://www.adafruit.com/product/5036>
- Antenna: <https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/pcb-layout-design.html>
- VH height: <https://www.farnell.com/datasheets/2322788.pdf>
- Light sensor U8: <https://www.vishay.com/docs/84286/veml7700.pdf> (rev 1.8, p. 10)
- Light sensor U6: <https://cdn-shop.adafruit.com/product-files/2748/2748+datasheet.pdf>
- LED: <https://www.lcsc.com/datasheet/C22461793.pdf>
- J4 candidate: <https://www.lcsc.com/product-detail/C30734.html>
