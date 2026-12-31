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

## Watts of each part

**Calculated, not measured**, for the design of the board: two loads of their own, not those of [heat.toml](../scripts/score/heat.toml). Listed: every part that can make more than about 20 mW.

- **Typical:** 5.0 V at J1, panel 0.5 A and module 0.20 A (both assumed), HUB75 clock 10 MHz. Total at J1: 0.74 A, with
  0.04 A for the LEDs. The buffers add 0.01 A, 0.04 A at worst: left out.
- **Worst:** 5.5 V at J1, no drop on the way, panel at the firmware cap of 2.1 A, module at its Wi-Fi peak of 0.35 A (assumed), 0.15 A from J6 at 3.3 V
  and 0.05 A at 5 V, D2 full white, 20 MHz. Total 2.69 A. Wi-Fi peaks are short, so the average of U2 and U3 is lower.

| Part | Formula | Typical | Worst | Source of the numbers |
|---|---|---|---|---|
| U3, radio module | 3.3 V x I | 0.20 A: **0.66 W** | 0.35 A: **1.16 W**, of which about 0.1 W leaves as radio waves | Module datasheet, table 12: 355 mA peak at 20.5 dBm |
| U2, regulator | (Vin - 3.3 V) x I | 1.65 V x 0.20 A: **0.33 W** | 2.2 V x 0.50 A: **1.10 W**. J6 empty: 0.77 W | AP2114 Rev. 2.2 |
| F1, fuse | I² x R | 0.74 A, 35 mohm cold: **19 mW** | 2.69 A, 50 mohm warm (assumed): **0.36 W** | JDT datasheet; [F1 table](design-decisions.md#circuit) |
| D2, RGB LED | 5 V x (3 x 12 mA x brightness + 0.6 mA) | 10 % white (assumed): **21 mW** | 36.6 mA at 5.5 V: **0.20 W**, part of it light | XINGLIGHT datasheet, p. 5 |
| U5, buffer | V² x f x (30 pF + 50 pF) per output, plus the extra supply current of 3.3 V inputs | Clock 10 MHz, 4 colour lines 2.5 MHz average: **42 mW** | Clock 20 MHz, 4 lines 10 MHz: **0.15 W** | Nexperia datasheet, CPD and delta ICC; load of 50 pF assumed |
| U4, buffer | As U5 | 2 colour lines: **11 mW** | **55 mW** | As U5 |
| J1, USB-C | I² x R, 4 + 4 contacts in parallel | **11 mW** | **0.14 W**, shared with the plug | 40 mohm per contact assumed; HRO's drawing gives no value |
| J2, panel power | I² x R, 2 + 2 contacts | 10 mohm: **3 mW** | 20 mohm, aged: **88 mW** | JST VH: 10 mohm new, 20 after tests |
| R18, shunt (prototypes) | I² x 10 mohm | **3 mW** | 2.1 A: **44 mW** | Rated 1 W |
| Copper of the supply paths | I x drop | **7 mW** | **60 mW**, spread over the board | [Routing and PI/SI](../layout-notes.md#routing-and-pisi) |
| **Sum** | | **1.1 W** | **3.4 W** | |

Below 20 mW even at worst: D3 with R14 (15 mW), D4 with R15, D1 (leakage 2 mW), U1, U7, U8, U9, R12 and the pull resistors. BZ1 makes nothing while silent, about 0.15 W while it sounds, and 0.64 to 0.84 W if its pin stays high.

**U2 is the one to watch.** With the datasheet's 128 °C/W and no heatsink it gets 42 °C warmer than the air at the typical load, and 56 °C warmer with 5.5 V at J1.
At the worst load it would be 141 °C warmer than the air, and still 99 °C warmer with J6 empty: fine for a short Wi-Fi peak, too hot if it lasts. The board's copper helps by an unmeasured amount.
The [limits of J6](../README.md#what-j6-can-deliver) assume about 1.53 V across U2, and a supply near 5.5 V leaves less room.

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

## A rule for the firmware

**A must for the product firmware in a case of PETG** ([ENC-HEAT-7](enclosure-requirements.md#5-heat-and-material)). **Calculated, not measured** (this tool with the model of a slotted case). Its numbers are set again after [M4](prototype-test-plan.md#m4-temperatures-at-three-loads).
The panel's back reaches its limit first. It is hotter than the chip of U3 by an amount that grows with the current, and the chip feels the room and blocked slots.

1. Read U3's own temperature sensor, average over 1 minute, add the correction of this board (M4).
2. Once a minute: **highest panel current = (70 - chip temperature) / 14 A**, between 0 and the cap: **0.5 A in a case of [PETG](enclosure-models.md#petg)**, 2.1 A is the limit of the board. At 63 °C that is 0.5 A, at 70 °C the panel is dark. Dim only a picture that needs more.
3. **Sensor fails** (no reading, outside 0 to 110 °C, or the same raw value for 30 minutes although Wi-Fi was sending): then at most **0.25 A**. At 0.5 A the panel's back would reach 66 °C on a wall with blocked slots; the rule's own worst case is 0.24 A (calculated).

| °C at 2.1 A without the rule → with it, usual Wi-Fi | Current with it | Chip | Panel's back, limit 70 | J1, limit 80 | Outside, limit 60, wall side 77 |
|---|--:|--:|--:|--:|--:|
| Case with slots, room 25 °C | 1.12 A | 65 → 54 | **85** → 62 | 66 → 50 | 47 → 39 |
| Case with slots, 35 °C | 0.76 A | 74 → 59 | **92** → 62 | 75 → 53 | 56 → 45 |
| Closed case, 35 °C | 0.55 A | 89 → 62 | **101** → 59 | **90** → 56 | 59 → 44 |
| Flat on a wall, slots, 35 °C | 0.61 A | 82 → 61 | **98** → 61 | **82** → 55 | 70 → 51 |
| Flat on a wall, slots blocked, 35 °C | 0.24 A | 120 → 67 | **120** → 57 | **120** → 59 | **101** → 55 |

- **70 °C at the panel and 60 °C outside are our own choice.** An evening picture (0.5 A) is dimmed only flat on a wall with all slots blocked, or by heavy Wi-Fi for hours in a hot room. White with slots at 25 °C gets about half its light.
- **The table is without the cap of PETG.** With it, the first four lines run at 0.5 A, the last one stays at 0.24 A.
- **A fixed cap** knows neither room nor slots: 1.0 A is up to 19 °C over a limit; only about 0.5 A holds. **A plain threshold** sees too little: with the chip held at 60 °C, the panel's back reaches 82 °C.
- **Reserve:** 4 °C in the middle and at the cool end of the case model, 1 °C at its hot end off the wall. A sensor that reads 5 °C too low uses it up.
- **Not covered:** flat on a wall, all slots blocked, hot end of the model, 35 °C, heavy Wi-Fi: U3 gets 5 °C over its limit even with a dark panel.

## A rule for the firmware after a spark

**A proposal for the product firmware. Calculated, not measured.** Static discharge at the case can restart the chip, or upset a part that keeps its power through a restart.

1. **Watchdogs on**, with a restart. After every start: panel dark, buzzer pin low, all parts set up from the beginning.
2. **I2C held low:** before the driver starts and after two failed reads, send nine clocks and a stop. Every transfer has a time limit.
3. **Once a minute** read the ID and a control register of U9 and the configuration of U8. Wrong: set the sensor up again.
4. **Panel drivers** that need a start sequence (FM6126A) get it again every hour.
5. **Buzzer:** every tone ends by a time limit in hardware.
6. **Settings:** write a new copy, then switch over, so that a restart while writing loses nothing.
