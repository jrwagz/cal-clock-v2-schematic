# Layout notes: why the board looks as it does

**Open this page before you move a part, a track or the outline, or when you ask why something is where it is.**

- **State:** routed, but provisional. No panel has been measured. [What to measure first](panel-verification.md#panel-fit): the rows "Before the order".
- **Three things decide the layout.** The panel's data header fixes J4, the panel's threads and 5 V connector fix the holes and the window, and the
  case fixes the left and the top edge. All other parts follow.
- **First risks:** the height of J4, and panel positions that come from photos ([list](#assumptions-and-open-questions-by-rework-risk)).
- **Moving J4, J2, a hole or the outline means routing that area again.** The [scripts](scripts/routing/README.md) measure this board but cannot re-route it.

**Limits and fixed places count in [placement-constraints.yaml](docs/placement-constraints.yaml)**, where names such as `body-gap` are entries. All other places count in the board file.
To look up a part: [positions](docs/enclosure-requirements.md#positions-on-the-board), [openings](docs/enclosure-requirements.md#openings), `renders/ibom.html` or `calclock-placement.pdf`.
For ground, noise and voltage drop: `uv run scripts/score/report.py`, then `build/score/score.json`.

Coordinates are panel rear-view millimetres: (0,0) is the panel's top-left corner seen from behind. On the KiCad sheet that point is (40,40).

## Orientation

F.Cu faces away from the panel and carries every part, all test pads and the logo. J4 alone is on B.Cu: a socket that plugs onto the panel's shrouded pin header,
so the board sits parallel to the panel. It is soldered by hand and not in the placement file. The rest is one-sided factory assembly.

## Outline

`board-corner`, `board-far-corner`, `connector-window` (owner, Dec 27, 2026).

- The board fits behind the panel. Its left edge reaches past the panel so that USB-C meets the side wall of the case.
- The panel's 5 V connector and plug stand in the window (`edge-off-5v-connector` is the hard limit, `edge-off-5v-margin` the wish). Its position is a photo value, so
  **measure the panel before ordering boards**. The fab's router leaves the inner corners slightly round.
- H1 to H4 match threads in the panel frame (`screw-holes`). Near H4 there is only ground copper. H5 goes around a plastic stud of the frame (`stud-hole`), 1.9 mm from J1.

The assumed case and its stack are in `inside-case` and `part-height`. The tallest part is the mated plug of J2, 10.5 mm. The panel is 160 x 80 x 14.5 mm (product page).

## Placement

**Panel lines**

- **The logo is below the window** (owner, Dec 28, 2026). That frees the area left of J4 for the buffers and the panel lines.
- U3 is at the top edge, near the middle, its antenna up and fully past the board edge (`u3-top-edge`). The end line of the WROOM-1U is on silkscreen, the
  outline of the WROOM-1 past the edge only on F.Fab.
- U4 (G1, G2, B, D, LAT, OE) is right of J4, U5 (R1, B1, R2, B2, A, C, CLK, LED data) left of it, both below U3. The pin map follows
  this, so no HUB75 line needs a via. Strips of ground with vias run between many of the lines.
- R17, the clock resistor, marked CLK, is between pin 12 of U5 and pin 13 of J4.
- C9 is 3.4 mm from the supply pin of U4, because of the 2 mm gap round tall parts. C10 is 6.3 mm from U5's. **Check the supply ripple of both buffers on the prototype.**

**Power**

- J1 is on the left edge, then U1, F1, R18 and J2 in a row, with D1 and C2 above F1. U2 is below the screw H1, between RESET and U5.
- J2's plug points down. Its pins are straight below the shroud of the panel's header (`tails-off-shroud`). The plug ends past the board edge,
  so the case gets about 5 mm more there (owner, Dec 25, 2026; `j2-plug-room`).
- **J2's pins are GND, GND, +5V, +5V.** The mated plug hides that label, so GND and +5V stand again between the leads. This is the board's own pinout:
  verify the crossed C49384153 and the panel against it ([rows](panel-verification.md#panel-fit)).
- F1 says "NO POWER? CHECK F1" and "4A FUSE": the first part to check on a dead board (`label-fuse`).
- R18, the shunt, joins the +5V pour to J2's own pour, +5V_PANEL, with solid pads. U7 pins 3 and 4 have their own tracks to it, and two areas
  (`U7_SENSE_P`, `U7_SENSE_N`) keep both pours away from these pins. Copper then adds 0.1 mV or less to 21 mV at 2.1 A (calculated; 0.3 to 0.5 mV when a pour
  touched pin 3). `scripts/pad_copper.py` fails if a pour touches either pin. Calibration on the prototype removes the fixed part.
- U7 and C14 (2.7 mm from its supply pin) are above R18, clear of J2's plug. The signal goes to R19, left of J4, then as PANEL_I past TP15 to GPIO9. C13 is on that line, 6.6 mm from the pin.
- C7 (100 nF) is 3.5 mm from U3's supply pin, C8 (10 uF) 12 mm. One +3V3 pour joins U2, C8, C7 and that pin.
  The prototype test "+3V3 at the radio module" in [panel-verification.md](panel-verification.md#prototype-tests) decides whether that is enough.

**Buttons, light and sensors**

- SW1 (USER) is pressed from the left side of the case, the same side as USB-C. Its tip is flush with the board edge, 1.7 mm above the board, about 1 mm from the
  assumed inner wall, and travels 0.2 mm: the case needs a plunger or flexure.
- BOOT (SW2) is above the window, RESET (SW3) in the top left corner. D5, the clamp of USER, is 5.6 mm right of SW1. D6, the clamp of BOOT, is between BOOT and J6. Each has a ground via at its pad.
- U8 (light sensor) is right of U3. The plug of J5 hides about 20 degrees of its view on the right and U3's can under 4 (calculated; the plug is assumed to be as wide as J5's body).
  Heights: U8 2.35, can 3.1, plug 6.3 mm (`sensor-shade`). C15 is about 4 mm along the copper from U8's supply pin. SCL passes other tracks there on B.Cu for 4.6 mm.
- **D2 (RGB LED) is closer to U8 than wished** (`leds-off-sensor`). **Firmware must switch D2 off while it reads U8, until test M11 has shown that this is not needed.** From the light spot, D2 is 61.0 mm away, D4 68 and D3 94.
- D3 (label "5V") is in the bottom left corner, D4 ("3V3") left of H3. U9 (motion sensor) is between U3 and U8, and `U9_NO_COPPER` keeps copper away on the front under it.
- BZ1 (buzzer) has its sound port towards the bottom edge, 8.75 mm from it, and Q1, D7, R22, R21 and C17 at its right. Four areas (`BZ1_TAB_TOP`, `BZ1_TAB_BOTTOM`, `BZ1_SPOT_LEFT`,
  `BZ1_SPOT_RIGHT`) keep copper away from its bare metal, because the drawings do not say what that is connected to. The track of the coil passes between them.
- BUZZER is the longest signal, 81 mm, with 3 short pieces on B.Cu. R22 is at its far end, beside Q1, so that a break of the track leaves the buzzer off.

**Connectors and pads**

- [J6](README.md#expansion-header-j6) is between U3 and the right edge. **Leave it empty until panel clearance is measured. Fit short tails from the component side only.** Its 3.3 V feed is 0.5 mm wide or more,
  and a 0.6 mm track joins pins 15 and 16. Voltage drops: [What J6 can deliver](README.md#what-j6-can-deliver).
- J5 (STEMMA QT) is above the window, right of BOOT, 4.25 mm high without its plug, pin 1 (GND) the highest. **The wires leave straight away from the board. Bend them right or down, and tape them down.
  Do not lead them up or left**: there are the light sensor (11.7 mm), the hole for BOOT (10.5 mm) and the antenna. About 5 mm are left for the bend (assumed case).
  SDA goes on 8 mm from J5 to R6, 2 mm of it on B.Cu.
- Test pads are where they route shortest. Which they are: `test-pads`; where: [test plan](docs/prototype-test-plan.md#where-the-test-pads-are). TP1 and TP3 take bench power,
  [never together with USB](panel-verification.md#never-two-5-v-supplies-never-a-live-plug).
- Three marks for the placement machine: `fiducials`. Gaps for hand soldering and hot air: `pad-gap`, `body-gap`, `body-gap-tall`. DRC checks them.

## Sample artwork in the logo reserve

The reserve (`logo-corner`, `logo-size`, `logo-clear`) shows which looks the process gives. All of it is one KiCad group, `LOGO_SAMPLE`, without a net: delete it when the real logo comes. YOUR is white with a silver outline, LOGO black over copper in a silver plate, HERE bare laminate with a white outline.

| Swatch | Copper | Mask | Silkscreen | Expected look |
|---|---|---|---|---|
| BLK (white frame) | no | yes | no | Black over laminate |
| BK+CU (white frame) | yes | yes | no | Black over copper: slightly different shade, raised |
| WHT | no | yes | yes | White |
| WH+CU | yes | yes | yes | White, raised |
| SILV | yes | open | no | Silver HASL |
| TAN | no | open | no | Bare laminate |
| W+SLV | yes | open | middle | White on silver. **The fab may remove the white** |
| W+TAN | no | open | middle | White on laminate. **The fab may remove the white** |

Our order files contain that white. No look is confirmed until boards arrive. The 3D renders draw bare laminate almost black, so HERE, TAN and W+TAN look wrong there.

## Version text and serial number area

- **Version:** two silkscreen lines at the left edge, as plain text, because a KiCad text variable prints wrongly in a tool that does not get its value. There is no copy in copper:
  the board is inside a case. The git commit is in the release notes: a file cannot contain its own commit hash.
- **Serial number area** (`serial-corner`, `serial-size`): on F.Cu between SW1 and J1, visible after assembly. `SERIAL_RESERVE` bans tracks, vias, pads and parts.
  The ground pours stay, because JLCPCB prefers large copper under the code. The white square (`serial-square`; owner, Dec 23, 2026) is JLCPCB's position marker for its QR code, with the
  number below it. Without that service it is a blank to write on.

Fab services, read on Dec 23, 2026:

- **[JLCPCB](https://jlcpcb.com/help/article/How-to-mark-on-PCB):** free. QR or Data Matrix of 5, 8 or 10 mm square, number only (2 x 10 mm), or both. It needs a solid silkscreen square of that size and "Specify Position"; otherwise it takes any empty
  area, which could be the logo. Keep tracks, holes and other silkscreen away (no figure given). Numbers can have gaps, and a code that does not scan is no claim. Its order number is not added since May 2026: **do not add "JLCJLCJLCJLC".**
- **PCBWay:** [number or QR](https://www.pcbway.com/helpcenter/ordering_parameter_instruction/Add_Serial_Numbers_on_PCBs.html); size and quiet zone are not published, ask for fee and position at the quote. Gap-free numbers need partly manual printing.
  Its [order number](https://pcbway.com/blog/help_center/Notes_of_Product_No_on_Your_PCB_78d5a03c.html) is added by default: free to position with "WayWayWay", $1.50 to remove (2023 page).

## Routing and PI/SI

Lengths are from the board file. Impedance and drops are calculated, the drops by a resistive solve of the filled copper (45 °C, 0.2 mm grid).

- **Stackup:** 2 layers, 1.6 mm: F.Cu (35 um), 1.51 mm FR-4, B.Cu (35 um). F.Cu carries the parts, the supplies and most tracks. B.Cu is the ground plane, and the rest of F.Cu is ground too.
- **Rules used:** track and space 0.2 mm or more, via 0.6/0.3, copper to edge 0.5, hole to hole 0.25. Near the screws: `screw-keepout`.
- **USB:** 0.30 mm wide, 0.20 mm gap, on F.Cu without vias. D+ 72.2 mm, D- 71.6 mm. Not 90 ohm: about 113 ohm over the back alone (a second solver gives 117), about 101 with the ground
  beside both lines. Fine for full speed (12 Mbit/s), all that the ESP32-S3 has. U1 carries D- on pins 1/6 and D+ on 3/4, so the pair does not cross.
- **+5V:** about 17 mV of copper from J1 to J2 and back at 2.5 A, of which 10.8 are from J1 to F1 at 2.55 A. F1 and R18 (25 mV) come on top.
- **+5V to U2:** the branch for the buffers, J6 and U2 goes up between J4 and the window, and behind signals in two 0.5 mm tracks on B.Cu, two vias at each end. It drops 28 mV at 0.5 A with the panel on.
  That is harmless: U2 has more than 1 V to spare.
- **HUB75:** 11 to 47 mm from U3 to J4, on F.Cu without a via. The clock has 21 mm to U5 and 26 mm on to J4. The colour lines are 15 to 36 mm shorter, about 0.2 ns at most.
- **Noise:** the score passes all 17 limits. PANEL_I is 44 mm from U7 to R19 and 33 mm on to GPIO9. No panel signal is within 1 mm of it, but the LED data line is
  for 10 mm before R19 and USB D+ for 18 mm after it. That noise is not calculated: **on the prototype, compare its readings with the clock, the LED and USB on and off.**
- **Antenna:** no track or via above y 3.0.

## Heat

Calculated, not measured: the board makes about **1.1 W** typically and **3.4 W** at worst ([watts of each part](docs/heat-tool.md#watts-of-each-part)).
**U2 is the one to watch:** at the worst load it is fine for a short Wi-Fi peak, too hot if it lasts. [Tests in the closed case](panel-verification.md#supply-tests).

## Consequence of the orientation

**The light sensor and the RGB LED face the back of the case.** The LED is not visible from the front. The sensor gets its light from the **top edge**, through a white shaft
(owner, Dec 30, 2026; before, a window in the back). An opaque wall must stand between the panel cavity and the sensor, or it reads the panel's own light. Sizes: `sensor-window`; shape and
paint: [ENC-LIGHT-4 and -5](docs/enclosure-requirements.md#6-light).

**Service holes.** The case back needs one hole over BOOT (SW2), centred at **(73.3, 12.2)**, and one over RESET (SW3), centred at **(5.6, 8.9)**. A test compares both with the board.

- Hole, blunt toothpick (**not a wire**: it leads a spark into the chip) and guide tube: ENC-OPEN-3 to -5 in [Openings](docs/enclosure-requirements.md#3-openings). Without the tube a tilted stick can miss, because the button's round top is only 2 mm wide.
- The button needs 0.25 mm of travel. A stop for the stick is not needed: the button rests on the board.
- Near BOOT: the light spot of U8 is 6.2 mm away, with the wall of the shaft between. J5 is 10.5 mm to the right, so a 4.6 mm tube fits. J6 starts 6.6 mm below, the panel's 5 V plug about 18.
  **Keep the STEMMA QT wires out of the way of the hole.** Near RESET everything within 9 mm is low, and the screw H1 is 11 mm away.
- Close to both buttons there are only 3.3 V, ground and signals. +5V is about 9 mm from BOOT and 16 mm from RESET. A tube keeps the stick off all of them.

## Assumptions and open questions, by rework risk

1. **J4 mating height.** The frame looks about 11.5 mm deep. The candidate socket (C30734, 8.5 mm) gives roughly 11 mm (estimate), so the board may touch the frame just before the socket seats.
   Measure shroud height and frame depth, then pick: a taller or long-tail socket covers the gap. J1's shell tabs end inside the board (`board-thickness`). Only their solder needs a small gap.
2. **Panel brand.** All panel positions are scaled from Waveshare's rear photo, about +/-1 mm. Another brand can move all of them. **Measure a real panel before finalising the outline.**
3. **Antenna surroundings.** Espressif asks for 15 mm clear in all directions. We have less in three directions (`antenna-clear`). Test RSSI; more height above the panel is the fix.
4. **Pigtail.** It leaves J2 downward and turns back up over the side with the parts. Check bend, length and pin order, and that the far end is a VH housing, not fork terminals.
5. **Diffuser size and spacing** are assumed (`inside-case`, `part-height`). They set the case size but no part position.
6. **USB reach.** The connector face is about 4 mm inside the assumed case outside. The wall needs a recess for the plug.
7. **Assembly.** U3 overhangs one edge and J1 another. Confirm that JLC Standard assembly accepts both. Economic does not take the module.
8. **U8 footprint.** Vishay's pads; the drawing does not say how the part sits on them. We let them reach 0.3 mm past its lead edge. Check the joints on the first boards.
9. **SW1 pads.** Four are slightly shorter than Alps' pattern, which is too close to the peg holes for the 0.25 mm rule. Check the joints on the first boards.

**Load the firmware first** ([Programming](panel-verification.md#programming)). **Solder J4 last**, with the board screwed to the panel and the socket plugged in: that sets its position and height from the real parts.
Adafruit notes that its 2.5 mm 64x32 panel swaps green and blue. Firmware only.

## D2 (XL-5050RGBC-2812B-S)

Datasheet p. 11: 1=VDD, 2=DOUT, 3=VSS, 4=DIN, in the same corners as KiCad's WS2812B footprint. Its 1.5 x 0.9 mm pads hold 0.9 mm of each 1.0 mm terminal and reach 0.5 mm past its end.
The datasheet suggests 1.3 x 1.3 mm pads, 0.25 mm closer to the middle. RGB_DATA runs 8.5 mm from U5 to R12, and 19 mm on to D2. The XL-5050RGBC-2812B, fitted until Dec 25, 2026, has the same drawing.

## DRC

KiCad 10.0.9: 0 unconnected items, 0 parity issues, no waived findings (they would be in `known-violations.txt`). `uv run scripts/check.py` runs all checks.

- U3 and J1 overhang the board edge. Their project footprints have no silkscreen off the board; the full outlines are on F.Fab.
- U3's footprint has 12 thermal vias of 0.3 mm, the project minimum, instead of 0.2, in 0.6 mm pads.
- `calclock.kicad_dru` holds the project rules, with the source of each value: pours, fab limits, hand-solder gaps, and spacing of USB, HUB_CLK and 5V.
- DRC does not see the panel's connector and frame. `scripts/panel_check.py` does, and also the gap from each part to the board edge: closer than JLCPCB's 2.5 mm needs a reason there. J1, SW1 and U3 cross the edge on purpose, so it checks how far.

## Sources

Panel [rear view and size](https://www.waveshare.com/rgb-matrix-p2.5-64x32.htm), [depth and colour swap](https://www.adafruit.com/product/5036);
[antenna](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/pcb-layout-design.html); [VH height](https://www.farnell.com/datasheets/2322788.pdf);
[light sensor](https://www.vishay.com/docs/84286/veml7700.pdf) (rev 1.8, p. 10); [LED](https://www.lcsc.com/datasheet/C22461793.pdf); [J4 candidate](https://www.lcsc.com/product-detail/C30734.html).
