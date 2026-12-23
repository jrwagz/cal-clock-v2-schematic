# Placement pass 1: outline, assumptions, open questions

Review file: `calclock-placement.pdf` (front, rear, 3D front, 3D rear).
Nothing is routed. Schematic nets are unchanged.

Coordinates are panel front-view millimetres: (0,0) is the panel's top-left
corner seen from the front. On the KiCad sheet that point is (40,40).

## Orientation

A vertical socket plugged onto the panel's rear header makes the component
side (F.Cu) face the panel, which is toward the viewer. The bare side (B.Cu)
faces the back of the case. This drives most of the choices below.

## Outline

86 x 79.5 mm overall, stepped, 4-layer 1.6 mm, inside the 100 x 100 mm
low-cost size. Vertices: (96,22) (151,22) (151,80) (165,80) (165,101.5)
(79,101.5) (79,66) (96,66).

| Zone | Extent | Why |
|---|---|---|
| Upper tab | x 96-151, y 22-66 | Sits over the recess in the panel frame. Holds J4 and the 245s. Left edge clears the panel's own 5 V connector. |
| Frame band | y 66-80 | Lies on the panel's plastic frame. No front-side parts. Two M3 holes match frame inserts. |
| Service strip | x 79-165, y 80-101.5 | Below the panel. Holds everything that is tall, touched, seen, or radiates. |

Assumed case envelope: **176 x 120 x 40 mm** outside. That is the 170 x 90
diffuser centred on the panel plus 3 mm walls, with about 27 mm of extra
height below the diffuser. Depth: 3 front + 8 diffuser spacing + 14.5 panel
+ 1.6 board + 5 rear clearance + 3 back = 35, rounded up to 40.
The strip can also be the top bar if firmware rotates the image 180 degrees.
That is better for the antenna and worse for the USB cable.

## Placement

- U3 at the lower-left corner, antenna pointing down and fully past the board
  edge. The WROOM-1U end line is on silkscreen. The part of the WROOM-1
  outline past the edge cannot be printed; it is on F.Fab.
- J1 USB-C on the right edge, then U1 (D+/D- in line), F1, D1, C2, J2, U2,
  all within about 40 mm of the USB connector.
- U4 and U5 between U3 and J4, B outputs facing J4 in connector order.
  U5 (CLK, LAT, OE) is the nearer one to the MCU.
- D2, SW1 and U6 (VEML7700) in the strip, facing forward, below the diffuser
  edge. SW1 sits between the LED and the sensor.
- Rear: 25 x 20 mm logo reserve, then TP1-TP11 with "3V3 SENSE ONLY" beside
  TP2 and TP11, and "BENCH 5V IN" by TP1.
- J5 (DNP) at the top of the tab.

## Conflicts needing a decision

1. **RGB LED pinout is reversed in the schematic.** The Xinglight datasheet
   (p. 9) gives 1=B cathode, 2=R cathode, 3=G cathode, 4=G anode, 5=R anode,
   6=B anode. The schematic puts +3V3 on 1-3 and the sinks on 4-6 in R/G/B
   order, so the LED would never light. Not changed. D2's pads follow the
   datasheet numbers. Fix the symbol before routing.
2. **BOOT/RESET cannot be both on the rear and on the one assembled side.**
   They are on the front in this pass, so they are usable only with the board
   off the panel. The rear area directly behind them is kept clear, so moving
   them to the rear is a flip in place, at the cost of two-sided assembly or
   hand soldering.
3. **J4 part and footprint disagree.** C239359 is a right-angle socket (LCSC).
   The footprint is vertical, which plug-on mounting needs. Choose a vertical
   part once the mating height is measured.

## Assumptions and open questions, by rework risk

1. **J4 height, position and gender.** Changes the outline and most of the
   board. Position (centre x 120.6, y 41.6) is scaled from Waveshare's rear
   photo, about +/-1 mm. The frame looks about 11.5 mm deep behind the panel
   PCB; a common 8.5 mm socket gives roughly 11 mm (estimate), so the board
   could hit the frame before the socket seats. Measure header position,
   shroud height and frame depth. Fallback: ribbon cable and box header,
   which also allows all parts on the rear. The box header's row numbering is
   mirrored relative to the socket, so that swap needs a new footprint.
2. **Panel brand.** All panel geometry comes from the Waveshare P2.5 64x32
   photo. Another brand can move the header, power connector, frame and
   inserts. Buy the panel before finalising the outline.
3. **Strip and case shape.** The strip adds about 27 mm of case height. If
   that is not acceptable, the antenna, USB, button and sensor all move.
4. **M3 holes.** H1 (143.4,73.3) and H2 (92.9,73.3) are from the same photo,
   +/-1 mm. H3 (160.2,84) needs a case standoff to take USB plug force.
5. **VH plug depth and pigtail.** A mated VH plug stands 16.5 mm off the
   board (JST), plus wire bend. The strip has about 22 mm in front of it.
   Tight. The pigtail runs around the board's left end to J2: allow about
   150 mm. Confirm its far end is a VH housing, not fork terminals. A
   side-entry VH header is the fallback. Waveshare shows 5V/5V/GND/GND at
   the panel end; the J2 end is unverified.
6. **Diffuser spacing and size.** 8 mm and 170 x 90 assumed. A taller diffuser
   would cover D2, SW1 or U6. The sensor needs its own window and sits about
   20 mm behind the front face, so it needs a wide opening or a light pipe.
7. **Antenna surroundings.** Espressif asks for 15 mm clear in all directions
   inside the housing. The antenna is about 21 mm from the panel edge, but
   only about 5 mm from the assumed case bottom, so the table is inside that
   zone. Keep the pigtail away from it. Test RSSI.
8. **Case depth.** C2 (7.7 mm) fits: it is in the strip, not behind the panel.
   Solder tails need about 3 mm behind the board.
9. **USB reach.** The connector face is at x 165.2 and the assumed case
   outside is at x 168. The wall needs a recess there.
10. **USER button.** The plunger is about 20 mm long from the front face.
11. **Assembly.** U3 overhangs one edge and J1 another. Confirm with JLC that
    Economic assembly accepts both, along with the module itself.
12. **VEML7700 footprint.** Pads are Vishay's top-view pattern. The body
    offset from the pads is estimated from the lead drawing. Check a sample.

Adafruit notes that its 2.5 mm 64x32 panel swaps green and blue. Firmware only.

## DRC

KiCad 10.0.9, with schematic parity: no clearance, courtyard, keepout or
edge-copper violations; 0 parity issues.

- 12 errors, `drill_out_of_range`: the stock WROOM-1 footprint has 0.2 mm
  thermal vias under U3; the project minimum is 0.3 mm. Enlarge the vias or
  lower the rule after checking JLC pricing. Not waived.
- 4 warnings, `silk_edge_clearance`: stock J1 and U3 silkscreen runs past the
  board edge where those parts overhang. The fab clips it.
- 146 unconnected items: expected, nothing is routed.

DRC does not check the J4 shroud, diffuser edge or panel connector zones,
which are drawn on Dwgs.User. Those were checked with a one-off script.

## Sources

- Panel rear view and size: <https://www.waveshare.com/rgb-matrix-p2.5-64x32.htm>
- Panel depth and colour swap: <https://www.adafruit.com/product/5036>
- Antenna: <https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/pcb-layout-design.html>
- VH height: <https://www.farnell.com/datasheets/2322788.pdf>
- VEML7700: <https://www.vishay.com/docs/84286/veml7700.pdf>
- LED: <https://www.lcsc.com/datasheet/C2843868.pdf>
- J4 candidate: <https://www.lcsc.com/product-detail/C239359.html>
