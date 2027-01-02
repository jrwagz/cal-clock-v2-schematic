# Panel day: measure the LED panel before we order the board

**Tools:** caliper, thin steel ruler, multimeter, two equal M3 screws about 10 long, tape, printer, kitchen scale. **Nothing gets power today.**
**Hold it like this:** back toward you, white arrows up. Of the two black data headers use the **left** one; the arrow beside it points right, away from it. All numbers in mm.
**H1** = brass thread top left. **H4** = top middle. **H2** = bottom left. **H3** = bottom middle.
**Screws:** by hand, 3 to 4 turns, never to the end: it would press into the LED board.
**Between threads:** over both screw shafts, close to the panel, both jaws at the same height: at 6 high, a screw leaning 1 degree adds 0.1. Subtract one shaft.

**From a thread to the right, left, down or up: never by eye along the panel edge.** A tilt of 1 degree is 0.6. Lay the steel ruler flat against two shafts:

1. **Down from H1:** against H1 and H4. **Up from H2:** H2 and H3. Measure the shortest way from the edge that touches the shafts to both ends of the box or pin. The mean is its middle.
2. Ruler to the other side of the same shafts, and repeat. **The mean of both is your number.** They differ by one shaft, about 3.
3. **Right or left:** H1 and H2, ruler only on their **right** side: on the left it would lie on the plastic pin. To the header or power connector **add** half a shaft. To the pin **take off** half.

**Something in the way?** One side only: shafts between ruler and target, take off half; otherwise add. One side of the box hidden? Measure to the other, use half its width.
**Again** = lay the ruler anew. Down + up from H2 = your H1 to H2, within 0.2.

**Number each panel with tape,** also its sheet and photos. Panel: ____ Seller: ____________ Ordered on: ____________
**Panel 1 gets the first clock: all rows, about 3 hours** (estimate). **Each other panel: 2, 3, 5 to 8, 10, 12 to 14, first line of 9, diode test of 4; about 1.5 hours.** Each other cable: the rest of 4.
**Done** when no row is empty. **Same evening:** send sheets and photos. Name each row that is not *fits*, each stop, the chip marks.
**Measure 6 and 7 twice, each span of 5 four times:** twice, then swap the two screws, twice more. Within 0.2, record all, use the mean. Otherwise repeat.
*Fits* as is. *Fine* does not delay the order. *Over* does not fit yet.
**Out of range?** Record, photograph and continue. Rows 3 to 8, 10 to 13 and 18 hold the order until [fixed](#out-of-range-what-happens).
**Photos:** whole back from straight above, front and all four sides, each with the ruler; left header; power connector; both cable plugs, latch up.
**Stop** (3, 4, 12) means do not use this panel or cable as is.

| # | Measure | Good | Yours |
|---|---|---|---|
| 1 | Print page 1 of `calclock-placement.pdf` at 100 %. Board width and height on paper | 100 / 75.5. Cut out the edge, big window, five round holes, and one slot just round J4's 16 pads | |
| 2 | Lay the paper on the panel. From straight above: threads in the holes, stud in the big hole, power connector in the window, the left header's 16 pins in the slot? | All free, pins mid-slot. If not: see rows 5 to 8. Pins not mid-box: write how far, which way | |
| 3 | Meter on beep. GND of the power connector to the metal legs outside the left header | Right side: 2nd, 4th, 8th from the top beep. Left: none. Gap in the plastic wall on the left. **Else stop**, note which legs beep | |
| 5 | H1 to H4 / H1 to H2 / H2 to H3. **Again,** screws swapped: between their insides, add one | 75.8 / 66.6 / 50.5. *Fits:* each +/-0.07. *Fine:* +1.4 or -1.3 / +/-0.8 / +0.5 or -0.2 | |
| | H1 to H3 / H2 to H4 / **H3 to H4.** Round means to 0.01 | 83.58 / 100.90 / about 71.24. *Fits:* first two +/-0.1, all centres checked. Twice outside: *over*. We check the third against the other five: 0.25 | |
| 6 | Left header, from H1 to the middle of its black plastic box, not of the white line. **Again:** right once more, and up from H2 | 22.8 to the right, 34.9 down. *Fits:* each +/-0.12. *Fine:* up to 1.0 to the right or left, 0.8 up, 0.3 down. Again: 53.0 left of H4 (your H1 to H4, less the 2nd number to the right), 31.7 above H2 | |
| | Box turned? Right from H1 and H2 to its left side, at the top / bottom end | At most 0.25 apart. Else write both, photo | |
| | Bottom end of the same box, its lowest plastic, from H1. **Again:** from H2. Width of the box | 51.1 down. *Fits:* at most 51.2. *Fine:* at most 51.4. To 53.1 we move J2. Again: 15.5 above H2. Width 9 to 13 | |
| 7 | Small plastic pin on the left bar, just below the big round recess at half height, from H1 to its middle. **Again:** from H2. Its thickness, its height | 9.9 to the left, 48.8 down. *Fits:* each +/-0.07. *Fine:* up to 0.3 to the left or down (the hole stays), 0.7 to the right, 0.8 up. Again: 9.9 left of H2, 17.8 above it. At most 3.4 thick. No other stud under the paper | |
| 8 | Power connector **with its plug**, from H1: left, right, top, bottom. Within 0.1 of a limit: again | 49.8 or more, 73.4 or less, 22.3 or more, 46.3 or less | |
| 4 | Both plugs free, latches toward you, openings up. Count from the left. Meter on beep: which panel plug contact answers each J2 contact? | Only 1→4, 2→3, 3→2, 4→1. **Else stop** | |
| | Cable in the panel, J2 plug held as above. Each contact to the 2nd right leg (row 3). Then the right two together: note | Only the left two beep. **Else stop** | |
| | Diode test, panel's power connector: red GND, black +5V | 0.3 to 0.8 V. Wait until it is steady. **OL, or only the other way round: stop** | |
| 10 | Bars from panel edges, at the widest place: top / bottom (9 to 26 right of H2, where J2's pins are) / left / right. **Again:** H1 down to the opening's lower lip | At most 17.9 / 16.8 / 25 / no limit, write down. Again: at least 56.45 | |
| 9 | **Before ordering:** ruler across the frame, caliper depth rod from the **top of the ruler** to the **plastic floor between the pins and the wall** of the left header, best at a short end. Subtract the ruler’s thickness | **8.0 to 9.0.** Below 8.2 use thicker spacers. Over 9.0 change J4. Neither delays the board order | |
| | Same to: panel PCB / shroud rim / pin tips / tallest can under paper | about 11.5 / record both / 2.3 or more | |
| 11 | Thread depth H1–H4, top right, bottom right. Flush? | Level. Screw length = depth + 1, head 5.7 wide or less, not the magnetic screws of the panel | |
| 12 | Chip, board, label markings | Write down, photo. **`32S` on the board, or a picture-memory driver (S-PWM) of [this table](../hub75-timing.md#panel-limit): stop, do not use this panel** | |
| | Big capacitors on the back: printed value and voltage | Write down, photo. No limit | |
| 13 | Panel width (ruler) / height / front to frame | 160 / 80, +/-0.5 / 15.4 or less | |
| 14 | H1 to the left and to the top edge | 16.6 / 6.7, +/-0.5 | |
| 15 | Threads top and bottom right: from right edge, top | Write down | |
| 16 | Second stud, right side: its middle from the panel's right edge and top edge, its height | Write down. Measure it early: the back of the case may need a post moved | |
| 17 | Power plug: height above the frame | About 5 | |
| 18 | Cable length, wire thickness, smallest bend (inside radius, for example the wire laid round a drill shaft). Panel plug width × height | 200 / 1.7 / record. Plug passes through 24.6 × 25 window or plugs in with board fitted | |
| 19 | Front: edge to the middle of the first LEDs | 1.25 | |
| 20 | Frame touches the panel's board? | All round, no gap | |
| 21 | Weight, with cable | About 176 g | |

## Out of range: what happens

| Row | What happens |
|---|---|
| 5, 6, 7 *fine* | We move it: holes or parts follow your numbers, about an hour, then checks and the owner's yes. Row 7 up to 0.3 left or down: the hole stays |
| 5, 6 *over*, 8 | We move it, but it can take longer. Row 6: trial layouts passed with the box 1.2 left or right, 0.8 up, 2.2 down. Turned: we calculate if J4's pins fit; if not, **the owner decides** |
| 7 *over*, thick, 2nd stud | We check if the hole can stay or move. **The owner decides** whether to cut the stud flush |
| 6, bottom 51.4 to 53.4 | We move J2 down. **The owner decides** on J2 nearer to the board edge; over 53.1 also on a gap of only 0.8 to the header. Deeper cable pocket; bottom bar (row 10) at most 15.4 |
| 6, bottom over 53.4 | **Order one week later.** Chinese New Year (February 6): count on 2 to 3 weeks |
| 3 | **White arrows up?** Upside down, a good panel beeps at left 1, 5, 7: turn it, repeat. Only left 1, 5, 7 or left 2, 4, 8 beep: we have a board for it, **the owner decides**. Anything else: another panel |
| 4 | Another cable, or its plug wired again |
| 10 | Bottom up to 17.9, lip at least 55.4 below H1: smaller pads at J2, less room to the frame, **the owner decides**. Wider, lip higher or left over 25: order the board unchanged. **The owner decides** on cutting J2's pins, with spacers of 1.0; row 9 must then read 7.5 to 8.5. Not if the frame is metal. Top: only J6, which stays empty |
| 11, 13 to 21 | Other screws, spacers or case; 13 and 14 perhaps the board's outline |

**Two panels differ?** First measure both again. Rows 5 to 8 decide: the board must fit both within the limits above. A middle place passes with threads and stud at most 0.14 apart, header 0.24, each across and down. Row 8 and the header's bottom end must fit on both. No board fits both? It follows panel 1; write down the difference.

Limits: [`panel-verification.md`](../panel-verification.md), the rows "Before the order". *Fits*: we run `scripts/panel_check.py` with the centres from row 5, per panel, before ordering. *Fine*, turned box: [real clearance](../panel-verification.md#real-clearance-at-the-stud-the-screws-and-j4). Row 9: socket 8.5 to 8.7 high, spacers 0.5, J4 raised by 1 at most, J2's pins 1.8 below the board.
