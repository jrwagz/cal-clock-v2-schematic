# Panel day: measure the LED panel before we order the board

**Tools:** caliper, thin steel ruler, multimeter, two M3 screws, printer, kitchen scale. **Nothing gets power today.**

**Hold it like this:** back toward you, white arrows up. Of the two black data headers use the **left** one; the arrow beside it points right, away from it. All numbers in mm.
**H1** = brass thread top left. **H4** = top middle. **H2** = bottom left. **H3** = bottom middle.
**Between threads:** turn a screw into each, measure over the outside of both, subtract one screw thickness. "From H1" always means from the middle of its screw.

**Go down the sheet.** The row numbers are names, not the order.
**Only one hour? Rows 1 to 10:** they can change the board. The rest is for screws and case.
**Rows 6, 5 and 7 twice**, the second time another way, as the row says. More than 0.05 apart: measure again.
**Stop, or not good** = write the number down, take a photo, do not order, tell us, go on with the next row. [What happens then](#not-good-what-happens). Row 9 is the exception: it never stops the order.

| # | Measure | Good | Yours |
|---|---|---|---|
| 1 | Print page 1 of `calclock-placement.pdf` at 100 %. Board width on paper | 100. Cut out the edge, the big window and the five round holes | |
| 2 | Lay the paper on the panel. Threads in the holes, stud in the big hole, power connector in the window? | All free. If not: rows 5 to 8 tell how much | |
| 3 | Meter on beep. GND of the power connector to the metal legs outside the left header | Right side: 2nd, 4th and 8th from the top beep. Left side: none. Gap in the plastic wall on the left. **Else stop** | |
| 6 | Left header, from H1 to the middle of its black plastic box, not of the white line: mean of left and right side, mean of top and bottom end. **Again:** from H4 and from H2 | 22.8 to the right, 34.9 down, each +/-0.12. Again: 53.0 left of H4, 31.7 above H2 | |
| | Bottom end of the same box, its lowest plastic, from H1. **Again:** from H2 | **At most 51.2 down** (51.1 expected). Again: at least 15.4 above H2 | |
| 5 | H1 to H4 / H1 to H2 / H2 to H3. **Again:** between the insides of both screws, add one screw | 75.8 / 66.6 / 50.5, each +/-0.07 | |
| | Across: H1 to H3 / H2 to H4 | About 83.6 / 100.9. Write down | |
| 7 | Small plastic pin on the left bar, just below the big round recess at half height, from H1 to its middle. **Again:** from H2. Its thickness, its height | 9.9 to the left, 48.8 down, each +/-0.07. Again: 9.9 left of H2, 17.8 above it. At most 3.4 thick. No other stud under the paper | |
| 8 | Power connector **with its plug**, from H1: left, right, top, bottom side | 49.8 or more, 73.4 or less, 22.3 or more, 46.3 or less | |
| 4 | Push the power cable into the panel. Other plug: latch toward you, openings up. Which contacts beep with the 2nd right leg of row 3? | Only the **left two**. **Else stop** | |
| | Diode test on the panel's power connector, red on GND, black on +5V | 0.3 to 0.8 V. Wait until it is steady. **OL, or only the other way round: stop** | |
| 10 | Width of the frame's bars: top / bottom / left | at most 17.9 / 16.8 / 25 | |
| 9 | Ruler across the frame, caliper rod down from its top side, **subtract the ruler's thickness**: to the plastic floor between pins and wall of the left header | **8.0 to 9.0.** Below 8.2: thicker spacers at the screws. Over 9.0: another socket J4. Neither holds up the order: J4 is soldered by hand later | |
| | the same to: panel's board / pin tips / tallest round can under the paper | about 11.5 / write down / 2.3 or more | |
| 11 | Depth of the thread at H1 to H4. Is it level with the frame? | Level. Screw length = depth + 1, head 5.7 wide or less, not the magnetic screws of the panel | |
| 12 | Marks on the chips beside the left header and on the rest of the back, text on the board, name on the label | Write down, photo. **`32S` on the board, or the mark of a picture-memory driver (S-PWM) from [this table](../hub75-timing.md#panel-limit): do not use this panel, tell us** | |
| 13 | Panel width / height / thickness, front to frame | 160 / 80, +/-0.5 / 15.4 or less | |
| 14 | H1 to the left and to the top edge | 16.6 / 6.7, +/-0.5 | |
| 15 | The brass threads top right and bottom right, from the right edge and from the top | Write down | |
| 16 | Second stud on the right side: place, height | Write down | |
| 17 | Power plug: how far it stands above the frame | About 5 | |
| 18 | Cable: length, thickness of one wire, smallest bend without force | 200 / 1.7 / write down | |
| 19 | Front: edge to the middle of the first LEDs | 1.25 | |
| 20 | Does the frame touch the panel's board all round, or is there a gap? | Closed | |
| 21 | Weight, with cable | About 176 g | |

## Not good: what happens

"Numbers change" = we enter your numbers and move the holes or parts. The order files follow within about an hour (tried for three cases). Then come the owner's yes, the checks and a review.

| Row | What happens |
|---|---|
| 5, 8 | Numbers change |
| 6, right or up; down with a good bottom end | Numbers change |
| 6, left | Numbers change, but it takes longer than an hour: our trial was not finished |
| 6, bottom end 51.3 to 51.5 | **The owner decides:** a gap of 0.8 instead of 1.1 between header and J2. If yes, numbers change. If no, as in the next line |
| 3, or 6 with a bottom end over 51.5 | **January 15 is at risk:** J4 or J2 needs a new place. Way out: order the board unchanged and solder 16 short wires to a socket on the panel in place of J4. Not checked: room for the wires under the board. Over 52.3 the pins of J2 stand on the header, and this does not help |
| 7, right or up | Numbers change |
| 7, left or down, too thick, or a second stud | **The owner decides:** cut the stud flush. The board then stays as it is |
| 4 | Another cable, or its plug wired again. The board stays as it is |
| 10 | Bottom or left: **January 15 is at risk**, J2 has to move and has no room below; no way out yet. Top: only J6 is in the way, which stays empty |
| 11, 13 to 21 | Other screws, spacers or case. 13 and 14 can also change the board's outline |

**Not possible today:** seating of J4, gap between board and frame, J2 with its plug, all of "Case fit".
Photos: whole back from straight above with the ruler beside it; left header; power connector; both cable plugs, latch up.

Limits: [`panel-verification.md`](../panel-verification.md), the rows "Before the order", and the board file. Rows 5, 6 and 7: what `scripts/panel_check.py` accepts for the board as it is, also when two numbers are off at once. Row 14 +/-0.5 is our choice. Row 9 is calculated: socket 8.5 high (up to 8.7), spacers 0.5, J4 raised by 1 at most, pins of J2 1.8 below the board. Latch side and contact 1 of J2: JST's drawing, VH catalogue p. 3, side entry.
