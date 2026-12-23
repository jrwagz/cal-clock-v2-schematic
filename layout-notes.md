# Placement pass 2: outline, assumptions, open questions

Review file: `calclock-placement.pdf` (front and back plots, then
every 3D view in `renders/`).
Nothing is routed. Replaces pass 1, which had the parts facing the panel.

Coordinates are panel rear-view millimetres: (0,0) is the panel's top-left
corner seen from behind. On the KiCad sheet that point is (40,40).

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
- Three M3 holes match panel frame inserts: (16.6,6.7) (16.6,73.3) (67.1,73.3).

Assumed case envelope: **176 x 96 x 43 mm** outside: 170 x 90 diffuser plus
3 mm walls. Depth: 3 front + 8 diffuser spacing + 14.5 panel + 0.5 gap + 1.6
board + 10.5 mated VH plug + 1 clearance + 3 back = 42.1.

## Placement

- U3 at the top edge, antenna pointing up and fully past the board edge. The
  WROOM-1U end line is on silkscreen; the WROOM-1 outline past the edge is on
  F.Fab only.
- U4 and U5 below U3, to the right of J4, with their outputs facing J4.
- J1 on the left edge, then U1, F1, D1, C2 and J2 in a row; U2 just below.
- J2 is a side-entry VH header (B4PS-VH, C157996). Its plug points down, about
  5 mm clear of the panel's 5 V connector.
- Logo reserve 36.3 x 40.1 mm (portrait), x -3.4 to 32.9, y 10.5 to 50.6, with
  TP1-TP11 in one row directly below it. No F.Cu tracks or vias allowed inside.
- SW1 (USER) at the top-left corner, pressed from the left side of the case,
  the same side as USB-C. Alps SKRTLAE010 (C110293), a side-push SMD switch
  with frame solder pads and locating pegs. Its tip is flush with the board
  edge, 1.7 mm above the board, about 1 mm from the assumed inner wall. The
  case needs a plunger or flexure there; travel is 0.2 mm.
- Right column: U6 (VEML7700), BOOT, RESET. J5 (DNP) is on the right edge below
  the notch, facing right. U6 is
  right beside U3, whose metal can may shade or warm it; place the case window
  with that in mind.
- R8 (USER button pull-up) is between SW1 and H1, above the logo.
- D2, R12 and C12 in the bottom-left corner below J1. D2 is about 90 mm from
  U6 to keep LED light off the sensor.
- D3 (+5V) and D4 (+3V3) diagnostic LEDs, with R14 and R15, in a column
  between U2 and J2. Silkscreen "5V" and "3V3" to the right of each LED. They
  are at least 65 mm from U6 and outside the logo reserve. The test-point row has
  no room for them beside it.
- R13 (LED data pull-down) between U4 and U5, beside C9.
- Pads of different parts are at least 1.5 mm apart, for hand soldering. Test
  pads are not counted. Keep this when moving parts.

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
   A small gap is also wanted for the USB shell tabs, which sit over the
   frame. Measure shroud height and frame depth, then pick the socket. A
   taller or long-tail socket covers the gap.
2. **Panel brand.** Header, power connector, frame and insert positions are
   scaled from Waveshare's rear photo, about +/-1 mm. Another brand can move
   all of them. Measure a real panel before finalising the outline.
3. **Antenna surroundings.** The antenna tip is about 3.5 mm above the panel
   edge and roughly 13 mm behind the panel PCB. Espressif asks for 15 mm clear
   in all directions, and the case top wall is about 1.5 mm away. Closer to
   the panel than pass 1. Test RSSI; more height above the panel is the fix.
4. **VH pigtail.** The cable leaves J2 downward and loops back up to the panel
   connector. The mated plug ends at y 76.5, about 8.5 mm from the assumed
   case bottom wall, so check the cable bend and length. Confirm the
   cable's far end is a VH housing, not fork terminals, and check its pin
   order.
5. **Diffuser size and spacing.** 170 x 90 and 8 mm assumed. They set the case
   size but no longer affect any part position.
6. **USB reach.** The connector face is about 4 mm inside the assumed case
   outside. The wall needs a recess for the plug.
7. **Assembly.** U3 overhangs one edge and J1 another. Confirm that JLC
   Economic assembly accepts both, along with the module itself.
8. **VEML7700 footprint.** Pads are Vishay's top-view pattern. The body offset
   is estimated from the lead drawing. Check a sample.

9. **SW1 pads.** Four pads are slightly shorter than Alps' land pattern, which
   is too close to the peg holes for the 0.25 mm rule. Check solder joints on
   the first boards.

Solder J4 last, with the board screwed to the panel and the socket already
plugged in. That sets its position and height from the real parts.

Adafruit notes that its 2.5 mm 64x32 panel swaps green and blue. Firmware only.

## D2 (WS2812B-V6)

Datasheet p. 2: 1=VDD, 2=DOUT, 3=VSS, 4=DIN. The stock KiCad WS2812B footprint
is within 0.1 mm of the recommended pads. RGB_DATA crosses the board from U5 to
R12; route it over solid ground.

## DRC

KiCad 10.0.9, with schematic parity: no clearance, courtyard, keepout or
edge-copper violations; 0 parity issues.

- U3 and J1 overhang the board edge. Their project footprints have the
  off-board silkscreen removed; the full outlines are still on F.Fab.
- U3 uses a project copy of the stock footprint with its 12 thermal via
  drills enlarged from 0.2 to 0.3 mm, the project minimum. Pads are still
  0.6 mm.
- 152 unconnected items: expected, nothing is routed.

Before the D2 change, a rough scratch autoroute completed all 45 signal nets on
the two outer layers (0.2 mm track and spacing, no F.Cu under the logo). It did
not pair USB D+/D- or size the 5 V copper. USB and HUB_CLK_MCU came out near 60
mm; route USB as a pair over solid ground.

DRC does not check the panel connector and frame zones on Dwgs.User. Those
were checked with a one-off script.

## Sources

- Panel rear view and size: <https://www.waveshare.com/rgb-matrix-p2.5-64x32.htm>
- Panel depth and colour swap: <https://www.adafruit.com/product/5036>
- Antenna: <https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/pcb-layout-design.html>
- VH height: <https://www.farnell.com/datasheets/2322788.pdf>
- VEML7700: <https://www.vishay.com/docs/84286/veml7700.pdf>
- LED: <https://www.lcsc.com/datasheet/C52917433.pdf>
- J4 candidate: <https://www.lcsc.com/product-detail/C30734.html>
