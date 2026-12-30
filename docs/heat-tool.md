# Heat tool

`uv run scripts/score/heat.py` calculates how warm each part gets. It writes a table, `heat.json` and a picture of each side, like the shot
of a thermal camera, to `build/heat`. It needs KiCad and takes under a minute. Report only: it changes no score and no check.
**Nothing is measured on our board yet. Use it to compare two boards at the same load, not to prove a limit.**

- `--board FILE` for another board, `--load` and `--vin` for the current and the voltage at J1, `--air` for the surroundings, `--grid` for the cell size.
- Air settings: `bench` is 25 °C. `closed` and `slots` are an assumed case of 176 x 96 x 43 mm in a room of 25 °C, without openings and with 10 cm² of slots
  at the top and at the bottom. Their air and wall temperatures are calculated for each load; `-low` and `-high` are the ends of their error band.

## How it works

Two sheets of 0.25 mm cells, one for each side, carry the real copper of every net. FR4 and the plating of each hole join them. A part is a heat
source with a resistance to its pads and one to its top. Each surface loses heat by natural convection and radiation, from its own temperature.
The heat of the supply current arises where the current flows. Every number stands in [heat.toml](../scripts/score/heat.toml) with its source.

**Assumed, not known:** the resistances of all parts except U2, the contacts of J1, the radio current of a download, 0.1 mm of air under the parts.
**Left out:** the cables, which cool the board; small passives as bodies; the way tall parts steer the air.

## Errors

Formulas (even plate, cooling fin, strip with current): within 0.1 %. Heat out equals heat in. A grid of 0.125 mm changes U2 and F1 by at most 0.4 °C.
Published thermal resistances of a SOT-223 against copper area, all with one set of numbers:

| Source | Copper and board | Mean error | Range |
|---|---|---|---|
| [Philips, SMD triac note](https://www.farnell.com/datasheets/1760777.pdf), SOT223 table | 1 oz, 100 x 100 mm, upright | −1 % | −16 to +12 % |
| [TI LM1117](https://www.ti.com/lit/ds/symlink/lm1117.pdf), table 9-2, layouts 1 to 6 | 1 oz, board of AN-1028 assumed | +2 % | −5 to +9 % |
| [TI AN-1028](https://www.ti.com/lit/pdf/snva036), fig. 3, copper on top | 2 oz, 114 x 127 mm | +32 % | +24 to +39 % |
| [onsemi NCP1117](https://www.onsemi.com/pdf/datasheet/ncp1117-d.pdf), fig. 21 | 2 oz, 76 x 114 mm assumed | −20 % | −30 to −8 % |
| [Richtek AN044](https://www.richtek.com/Design%20Support/Technical%20Document/AN044?sc_lang=en), fig. 9 | 2 oz, JEDEC 51-3 | −22 % | −27 to −16 % |

Plus means that the tool is too warm. The sources contradict each other: for 6 to 9 cm² of copper they give 39 to 69 °C/W, so no model fits all.
**One number was chosen after seeing these tests:** FR4 conducts 0.30 W/(m K) along the board. TI and Richtek state 0.29 and 0.3, others measured 0.6 to 0.8.

One board with a thermal picture took no part in that choice, TI's TLV71312PEVM-171 ([copper](https://www.ti.com/lit/pdf/slvu771), [picture](https://www.ti.com/lit/pdf/slpa015), fig. 3):
hottest spot of the back 31.7 °C calculated, 32.8 °C seen. Near the chip 48.7 °C calculated as the mean of 3 x 3 mm, 45.4 °C seen.

## Reading the result

- **Rise above the air:** expect an error of about 16 %, and up to 40 % in the worst case. In the case, the error of the air comes on top.
- **Two boards at the same load:** a difference under 0.5 °C is no difference.
- **Limit and room:** U2 is judged at its chip, all others at their pads. For U3, U4, U5 and D2 the makers limit the air, so the room shown is on the safe side.
  F1 carries less current when it is hot: see [design-decisions.md](design-decisions.md#circuit).
- **50.9 °C/W** in the AP2114 datasheet is not the way to the tab. It is close to TI's 42.5 to the top of the LM1117; to the tab, makers give 12 to 15. The tool uses 15.
- **First measurement to make:** 0.34 W in U2 alone on a bare board in air of 25 °C. The tool expects 36 °C at the tab.
