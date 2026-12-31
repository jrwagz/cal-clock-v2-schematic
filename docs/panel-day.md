# Panel day: measure the LED panel before we order the board

**Tools:** caliper, thin steel ruler, multimeter, two M3 screws, printer, kitchen scale. **Nothing gets power today.**

**Hold it like this:** back toward you, white arrows up. Of the two black data headers use the **left** one; the arrow beside it points right, away from it. All numbers in mm.
**H1** = brass thread top left. **H4** = top middle. **H2** = bottom left. **H3** = bottom middle.
**Between threads:** measure over both screw shafts, not heads. Subtract one shaft diameter. From H1 use its screw centre. Right and down run parallel to panel edges.

**Every panel at hand gets its own sheet,** rows 1 to 10 at least. Seller: ____________ Ordered on: ____________
**Work down the sheet.** Finish all [“Before the order” rows](../panel-verification.md#panel-fit) before ordering.
**Measure 6 and 7 twice, each span of 5 four times,** as small errors add up at H3 and H4. Within 0.2, record all and use the mean. Otherwise repeat.
*Fits* as is. *Fine* does not delay the order. Write it down, go on. *Over* does not fit yet.
**Out of range?** Record, photograph and continue. Tagged rows hold the order until [fixed](#out-of-range-what-happens) or the owner decides. See row 9 for depth.
**Photos:** whole back from straight above with the ruler beside it; left header; power connector; both cable plugs, latch up.
**Stop** (3, 4, 12) means do not use this panel or cable as is.

| # | Measure | Good | Yours |
|---|---|---|---|
| 1 | Print page 1 of `calclock-placement.pdf` at 100 %. Board width on paper | 100. Cut out the edge, the big window and the five round holes | |
| 2 | Lay the paper on the panel. Threads in the holes, stud in the big hole, power connector in the window? | All free. If not: rows 5 to 8 tell how much | |
| 3 | Meter on beep. GND of the power connector to the metal legs outside the left header | Right side: 2nd, 4th and 8th from the top beep. Left side: none. Gap in the plastic wall on the left. **Else stop**, and write down which legs beep, on both sides | |
| 6 | Left header, from H1 to the middle of its black plastic box, not of the white line: mean of both sides, mean of both ends. **Again:** from H4 and from H2 | 22.8 to the right, 34.9 down. *Fits:* each +/-0.12. *Fine:* up to 1.0 to the right or left, 0.8 up, 0.3 down. Again: 53.0 left of H4, 31.7 above H2 | |
| | Bottom end of the same box, its lowest plastic, from H1. **Again:** from H2. Width of the box | 51.1 down. *Fits:* at most 51.2. *Fine:* at most 51.4. Up to 53.1 we move J2. Again: 15.5 above H2. 9 to 13 wide | |
| 5 | H1 to H4 / H1 to H2 / H2 to H3. **Again:** between the insides of both screws, add one screw | 75.8 / 66.6 / 50.5. *Fits:* each +/-0.07. *Fine:* +1.4 or -1.3 / +/-0.8 / +0.5 or -0.2 | |
| | Across: H1 to H3 / H2 to H4. Round means to 0.01 | 83.58 / 100.90. *Fits:* each +/-0.1 and all centres checked. If outside, remeasure. Still outside? Row 5 *over* | |
| 7 | Small plastic pin on the left bar, just below the big round recess at half height, from H1 to its middle. **Again:** from H2. Its thickness, its height | 9.9 to the left, 48.8 down. *Fits:* each +/-0.07. *Fine:* up to 0.3 to the left or down (the hole stays), 0.7 to the right, 0.8 up. Again: 9.9 left of H2, 17.8 above it. At most 3.4 thick. No other stud under the paper | |
| 8 | Power connector **with its plug**, from H1: left, right, top, bottom. Measure again if within 0.1 of a limit | 49.8 or more, 73.4 or less, 22.3 or more, 46.3 or less | |
| 4 | Both plugs free, latches toward you, openings up. Count from the left. Meter on beep. Touch each J2 contact in turn and find its mate on the panel plug | Only 1→4, 2→3, 3→2, 4→1. **Else stop** | |
| | Plug the cable into the panel. Hold the J2 plug as above. Test each contact against the second leg from the top on the right in row 3. Then the right two together: note | Only the left two beep. **Else stop** | |
| | Diode test on the panel's power connector, red on GND, black on +5V | 0.3 to 0.8 V. Wait until it is steady. **OL, or only the other way round: stop** | |
| 10 | Bars from panel edges: top / bottom / left. **Again:** H1 down to lower lip of opening | At most 17.9 / 16.8 / 25. Again: at least 56.45 | |
| 9 | **Before ordering**, lay a ruler across the frame. Lower the caliper depth rod from the **top of the ruler** to the **plastic floor between the pins and the wall** of the left header. Subtract the ruler’s thickness | **8.0 to 9.0.** Below 8.2 use thicker spacers. Over 9.0 change J4. Neither delays the board order | |
| | the same to: panel PCB / shroud rim / pin tips / tallest round can under the paper | about 11.5 / record both / 2.3 or more | |
| 11 | Thread depth H1–H4. Flush? | Level. Screw length = depth + 1, head 5.7 wide or less, not the magnetic screws of the panel | |
| 12 | Chip, board and label markings | Write down, photo. **`32S` on the board, or the mark of a picture-memory driver (S-PWM) from [this table](../hub75-timing.md#panel-limit): stop, do not use this panel** | |
| | Big capacitors on the panel's back: value and voltage printed on each | Write down, photo. No limit | |
| 13 | Panel width / height / thickness, front to frame | 160 / 80, +/-0.5 / 15.4 or less | |
| 14 | H1 to the left and to the top edge | 16.6 / 6.7, +/-0.5 | |
| 15 | The brass threads top right and bottom right, from the right edge and from the top | Write down | |
| 16 | Second stud on the right side: place, height | Write down | |
| 17 | Power plug: how far it stands above the frame | About 5 | |
| 18 | Cable length, wire thickness, smallest free bend. Panel plug width × height | 200 / 1.7 / record. Plug passes through 24.6 × 25 window or plugs in with board fitted | |
| 19 | Front: edge to the middle of the first LEDs | 1.25 | |
| 20 | Does the frame touch the panel's board all round, or is there a gap? | Closed | |
| 21 | Weight, with cable | About 176 g | |

## Out of range: what happens

"We move it" = holes or parts follow your numbers: about an hour, then checks and the owner's yes.

| Row | What happens |
|---|---|
| 5, 6, 7 *fine* | We move it. Row 7 left or down fits as it is, only our check says no: **the owner decides** on a wider limit |
| 5, 6 *over*, 8 | We move it, but it can take longer. Row 6: trial layouts passed all checks on the computer with the box up to 1.2 to the left or right, 0.8 up and 2.2 down (Dec 30, 2026) |
| 7 *over*, too thick, second stud | We check if the hole can stay or move. **The owner decides** whether to cut the stud flush |
| 6, bottom 51.4 to 53.4 | We move J2 down. **The owner decides** on J2 nearer to the board edge; over 53.1 also on a gap of only 0.8 to the header. The case needs a deeper cable pocket, and the bottom bar (row 10) may be only 15.4 |
| 6, bottom over 53.4 | **Order one week later.** Chinese New Year is February 6, 2027: count on 2 to 3 weeks |
| 3 | Only the left side beeps, legs 1, 5, 7 or legs 2, 4, 8 from the top: we have a board for it, **the owner decides**. Anything else: another panel |
| 4 | Another cable, or its plug wired again |
| 10 | Bottom up to 17.9 and lip at least 55.4 below H1: smaller pads at J2 and less room to the frame, **the owner decides**. Wider, lip higher or left over 25: order the board unchanged. **The owner decides** on cutting J2's pins, with spacers of 1.0; row 9 must then read 7.5 to 8.5. Not if the frame is metal. Top: only J6, which stays empty |
| 11, 13 to 21 | Other screws, spacers or case; 13 and 14 perhaps the board's outline |

**Two panels differ?** Rows 5 to 8 decide: the board must fit both within the limits above. A middle place can pass: threads and stud at most 0.14 apart, header 0.24, across and down each. Row 8 and the header's bottom end must fit on each. If no board fits both, it follows the panel of which the clocks will be built; write down the difference for the series.

Limits: [`panel-verification.md`](../panel-verification.md), the rows "Before the order". *Fits*: before ordering we run `scripts/panel_check.py` with the centres from row 5, per panel. *Fine*: [real clearance](../panel-verification.md#real-clearance-at-the-stud-the-screws-and-j4), or how far the holes and J4 can move; smallest and largest values were tried together. Row 14 +/-0.5 is our choice. Row 9 is calculated: socket 8.5 high (up to 8.7), spacers 0.5, J4 raised by 1 at most, pins of J2 1.8 below the board.
