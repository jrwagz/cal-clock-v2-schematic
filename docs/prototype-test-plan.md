# Test plan for the first five boards

What to measure on the first five boards at home, in which order, and what each result decides. **Nothing about this board has been measured yet:** all expected numbers are
calculated, unless they say "assumed", "data sheet" or "our choice". Reasons, models, trials and the paper form are on [a second page](prototype-test-models.md).

**Work with [the guided test](../firmware/board-test/guided-test.md).** The program asks for one reading at a time, judges it and writes the report. This page is the overview, and for looking things up.

## What to do on which evening

The program has the same order, with two exceptions in M8: **it never asks for the whine, do that by hand on evening 3,** and it asks for the smallest brightness, and for the second person of the flicker test, in M11. `quit` stops it; the same command goes on there. Times are its own estimates: about 20 h of your time in all.

| When | Do | Board | Your time + waiting | Decides |
|---|---|---|---|---|
| With the order | Buy [tools](#tools) and [loose parts](#loose-parts-and-spares). Ask JLCPCB for X-ray pictures of all five U9 ([M14](#m14-the-motion-sensor)). Measure the panel: [panel day](panel-day.md) | - | - | Spacers, J4 |
| Before the boards arrive | [M1](#m1-the-supply-alone-under-load) supplies, [M5](#m5-the-empty-box-with-two-heaters) box with heaters, `./build.sh` once in `firmware/board-test/` (up to 4 GB from the internet) | - | 45 min + 7 h, stay at home | Which supplies may be used; if the slots cool enough |
| Evening 1 | [Look and resistance](#1-before-power) | 1 to 5 | 30 min each, 2 h 30 min in all | Which boards may get power |
| Evening 2 | [First power](#2-first-power), firmware, solder J4, first half of M2, first light, second half of M2 (2.1 A) | 1 | 1 h 20 min + 15 min | If the other boards may go onto a panel |
| Evening 3 | M6, M7, M8, M3, M9 | 1 | 1 h 30 min + 40 min | `clkphase`, drive strength, clock; **supply and cable** |
| Evening 4 | M10, M11, M13, M14. **The case must be ready:** taps and loudness are measured in it. Too long for one evening: stop after M11, that is 1 h 45 min | 1 | 2 h 45 min + 1 h 35 min | Soft start, reset chip, buzzer, sensor |
| 2 days at home | [M4](#m4-temperatures-at-three-loads), then F1 and U2 at full current | 1 | 2 h 15 min + 12 h | **The rule for the firmware, and so the current cap** |
| Evening 5 | M12, then in the closed case: Wi-Fi, reach of the service holes, FM radio | 1 | 1 h | Metal, paint and cables near the antenna |
| Evening 6 | Section 2, M2, M7, M8, M11, M13, M14 | 2 | 1 h 50 min + 50 min | If board 1 was typical |
| 2 days at home | M4 again | 2 | 1 h 40 min + 10 h | The same |
| Evenings 7 to 9 | As evening 6, without M7 | 3, 4, 5 | 1 h 35 min each + 50 min | Clock speed, buffers, U9 in production |
| After all that | [Trials](#trials-that-change-a-board): a fast test, then changed boards | 1 to 5 | 3 h or more | Parts of the next board |

**The three results that matter most:** which supply and cable we ship (M1 to M3), how much current the firmware may allow (M2 to M4), and whether the case with its slots cools as calculated (M4, M5).
Board 1 alone answers them, up to M4.

- **Who decides:** you write the numbers down and set `clkphase` and drive strength. Everything else in the column "Decides" is a proposal to the owner.
- **Stop:** wrong value in sections 1 and 2, smell, a part too hot to touch, light that nobody asked for. Serial adapter off, power off, then [prototype repairs](prototype-repairs.md). Go on only when the reading is right.
- **Somebody at home:** a board with power, open or in a case, never runs alone. M4 wants eight readings every 10 minutes. Leave the house only between two loads (`quit`, power off): an interrupted load starts again. A partial short of a few ohm makes up to about 9 W in one spot, and neither the supply nor F1 ends it (calculated).
- **A measurement M1 to M14 outside its range is not a failed test:** it shows which model is wrong. Do what stands at "Outside", write it down, tell the owner, and correct the model before the next board.
- **Results:** the program keeps them in `firmware/board-test/boards/`. By hand: [paper form](prototype-test-models.md#paper-form). Then fill in ["Decided"](#5-results).

## Six rules that protect the board

1. **Only one 5 V source at a time.** Never feed `TP1` with a USB cable in J1. **Never feed `TP2`** ("3V3 SENSE ONLY"): 5 V there destroys the module, also through the 10 ohm resistor.
2. **Power off before you plug or unplug J2 or J4.** Then wait until `TP1` is under 1 V: C2 holds its charge for some seconds. Never power the board with J4 on the panel and J2 unplugged.
3. **The scope's ground clip goes only on ground.** The clips of both probes are joined inside the scope, and to the mains earth.
4. **Supply C: only through the adapter without data wires.** With them, it could switch to 9 V, and the board does not survive that.
5. **Serial adapter: board power first, adapter last. Remove the adapter first, then the power.** Always with 1 kohm in both data wires: it feeds a board without power through a pin of U3.
6. **Never bend the board:** a cracked capacitor can become a short, and C1 sits before the fuse (calculated, not measured).
   - J4, on or off the panel: support the board right behind J4. J2: hold its housing against the push of the plug.
   - Fix the USB cable to the bench. A pull of 10 N out of the board's plane bends the board beside C1 to about twice our limit.
   - Before you tighten the screws: the panel's stud is free in H5, and the four spacers match within 0.1 mm.
   - A board that fell or was forced gets no power until you have looked at it with the magnifier, C1 and C4 first.

### Where the test pads are

**The board prints names, not TP numbers.** Places are in mm from the left and from the top edge of the board (not of the antenna), parts toward you, antenna up. The guided test counts in the same way.
`panel-verification.md` counts from the corner of the panel: its x is 4.0 less, its y 2.5 more. [`renders/ibom.html`](../renders/ibom.html) shows every pad.

| Point | Printed | From left, top | Point | Printed | From left, top |
|---|---|---|---|---|---|
| `TP1` | +5V (beside "BENCH 5V IN") | 22, 56 | `TP15` | IO9 | 24, 26 |
| `TP2` | 3V3 SENSE ONLY | 58, 74 | `TP16` | VBUS | 9, 68 |
| `TP3` | GND (beside TP1) | 18, 56 | `TP17` | +5V PANEL | 48, 64 |
| `TP4` | OE | 56, 22 | `C1.1` | - (left pad, VBUS) | 12, 68 |
| `TP8` | TX | 64, 5 | `C1.2` | - (right pad, **ground**) | 14, 68 |
| `TP9` | RX | 65, 7 | `C2.1` | - (left pad, +5V) | 24, 51 |
| `TP10` | GND (beside RX) | 68, 7 | `C2.2` | - (right pad, **ground**) | 29, 51 |
| `TP12` | EN | 13, 11 | `TP13` | IO0 | 85, 14 |

`U5.8` is pin 8 of part U5. Red lead or probe tip on the first point, black lead or ground clip on "ground". All points, also J4's pins, are on the side with the parts; the board can stay on the panel.

## 1. Before power

Every board, with nothing plugged in. Wear a wrist strap. Number the five boards and photograph both sides.
**Measure the resistance table on all five boards before one of them gets power.** One board differs: it has a fault. All differ in the same way: stop, the design or this table is wrong. A board that you cannot repair now: leave it out, three boards are enough to compare (our choice).
**Board 1 stays bad:** the next good board does its work. In `firmware/board-test/boards/board-N.json` of that board change the word after `"role":` to `"first"`, then start it with `--first`. Its evening 1 counts.

1. Look at the direction of the 22 parts in the table ["Which way round"](../panel-verification.md#which-way-round-look-before-the-first-power). One turned part: do not switch on.
2. Look with a magnifier, in this order:
   - **C1 first, on each new board:** it is the likeliest part to stand up or sit crooked.
   - **The pins of J1:** bridges, dry joints, a part that sits askew. Outer pairs first (ground beside VBUS). Look also for solder in the slots of the four shell legs. Only tacked: fill them from the back with the 65 W iron.
   - **The vias near U3 and C6, on both sides:** part of the copper ring missing.
   - **R18:** both ends soldered flat. Then U7 beside it: bridges.
   - Solder bridges at U3, U4, U5 and U8.
   - **U9:** flat and straight. Its joints are under it: only M14 tests them.
   - **Small parts that no later step misses:** both ends of C2 to C10, C12 to C17, D1, D5, D6 and D7, the wide tab of U2, legs 2 and 5 of U1 (the middle ones), and the four feet of J1.
     Then the meter on beep: `U1.2` (middle leg of U1 toward J1) against `TP3`. **It must beep:** it reaches ground through one via only. In ohm: under 1 ohm with the leads, an open via over 100 ohm (calculated). Silent: solder a thin wire from it to the nearest ground, and measure again.
3. Measure these resistances. Subtract what the leads show when they touch. **First a known point:** `TP10` against `TP3`, both ground, under 0.5 ohm. A lead that touches nothing looks like a good board.

| From | To | Expect | Stop if |
|---|---|---|---|
| `TP16` (VBUS_RAW) | `C1.2` | Climbs while C2 charges, then more than 1 kohm (our choice) | It stays below 100 ohm |
| `TP1` (+5V) | `TP3` | Same as `TP16`: F1 joins them | It stays below 100 ohm |
| `TP17` (+5V_PANEL) | `J2.2` | Same as `TP1` | It stays below 100 ohm |
| `TP2` (+3V3) | `D4.1` | Climbs. The end value is not known: compare the five boards | Below 50 ohm, or one board under half of the others. About 16 ohm: Q1 may be shorted, seen through the coil of BZ1 |
| `TP1` (+5V), red lead | `TP2` (+3V3), black lead | Climbs, then over 1 kohm (our choice; no board measured yet) | Below 100 ohm: U2 shorted through, or a bridge. No power: U3 would get nearly 5 V and stands 3.6 V. |
| `C1.1` | `TP1` | Under 0.5 ohm (F1: 35 mohm) | Over 1 ohm: F1 open, or its solder |
| `TP1` | `TP17` | Under 0.5 ohm (R18: 10 mohm) | Over 1 ohm |
| `R1.1` (CC1) | `R1.2` | 4.9 to 5.3 kohm | Outside 4.9 to 5.3 kohm |
| `R2.1` (CC2) | `R2.2` | 4.9 to 5.3 kohm | Outside 4.9 to 5.3 kohm |
| `TP4` (HUB_OE_MCU) | `TP2` | 10.2 kohm at most, not under 5 (R5, and the error of the meter; the chips can lower it) | Open: R5 is missing, and the panel would flash at start |
| `R17.1` | `R17.2` | Under 0.5 ohm | Open: no panel clock |
| `J4.1`, `J4.2`, `J4.3`, `J4.5`, `J4.6`, `J4.7`, `J4.9`, `J4.10`, `J4.11`, `J4.12`, `J4.13`, `J4.14`, `J4.15` | `J4.4` | Over 1 kohm each (our choice) | Under 100 ohm: a bridge |
| `U4.1` and `U5.1` (+5V), `U4.10` and `U5.10` (ground) | `U4.20`, `U5.20`, `U4.19`, `U5.19` | Under 0.5 ohm from leg to leg | Over 10 ohm: one of the two legs is loose |
| `U3.13` (USB D-) | `TP3` | Over 10 kohm (our choice) | 5.1 kohm is no stop: a bridge to CC1 in J1, only USB data suffers |
| `R21.1` (BUZZER) | `TP3` | 5 to 11 kohm (R22; the chips can lower it) | More is no stop: R22 is open, and the buzzer can hum at a start |
| `R21.1` | `R21.2` | 310 to 350 ohm (R21, 330 ohm) | More is no stop: R21 is open, and the buzzer stays silent |

   **From leg to leg:** touch the legs high up at the black body, not the pads, and do not press them down.

   **Then the meter on beep: these neighbours must not beep.** With power, each such bridge does damage. First `J4.4` against `TP3`, both ground: it beeps.
   - **5 V beside a pin of U3:** `TP1` against `U5.2`, `U3.13`, `U3.14`, `U3.16`, `R8.2` and `TP15`.
     `U3.16` is the second pin from the left in U3's bottom row, `R8.2` the lower end of R8. **Again after hot work at U2, U4 or U5,** before power: after U5 also `U5.3` to `U5.9`.
   - **Two outputs of U4 or U5:** at the empty holes of J4 1-3, 3-5, 5-7, 7-9, 9-11, 11-13, then 2-6, 6-10, 10-12, 12-14, 14-15; `R12.1` against `R17.1`. And `TP8` against `R22.1`.
     Then from leg to leg `U4.16` against `U4.17`, the 5th and the 4th from the right in the lower row: leg 17 has no line, but it drives low, against OE. **Again after hot work at U4,** before power.

   **Capacitance, on all five boards:** a trial of the method. A reading outside is no fault of the board alone: compare the five.
   - `TP1` against `TP3`: 540 to 850 uF (C2). Under 100 uF: C2 is loose. `TP2` against `D4.1`: 44 to 66 uF (C4, C8, C17, and about 12 uF inside U3). One board 5 uF or more under the others: one of the three is loose.

   **Steps 4 to 6 once for each panel and cable.** The next board gets the same two: type the same answers again.
4. The panel alone, unplugged: diode test at its 5 V connector, red lead on its -, black lead on its +. Expect 0.3 to 0.8 V (assumed). Near 0 V: a short.
   **Stop if only the other direction gives this:** the polarity is not what the print says.
5. The panel alone, unplugged: resistance between + and - of its 5 V connector. Stop if it stays below 10 ohm. Then its **capacitance** there: write it down, M10 needs it. A rough value.
6. The crossed cable, both ends free. **Hold each plug with its latch toward you, openings up, and count from the left:** contact 1 goes to 4, 2 to 3, 3 to 2, and 4 to 1, and no other pair.
   Held in different ways, a good cable looks wrong and a wrong one looks good.

## 2. First power

Do M1 first: no board gets power from an unknown supply.
**Only board 1 goes onto a panel with power until it has passed step 11.** Board 5 gets no power until then: it stays as a good one to compare with.

### Without the panel

| Step | Do | Expect | If not, switch off and |
|---|---|---|---|
| 1 | **Glasses on, until step 3 is done.** Supply A into the USB-C socket board. From its + through **one 10 ohm resistor** to `TP1`, and its - to `TP3`. J1 stays empty. Solder short wires to `TP1` and `TP3`, and join `TP12` (EN) to ground with a third: it holds RESET. Look for a warm part now, while the resistor lets at most 0.5 A into a short | 40 to 100 mV across the resistor (4 to 10 mA). D3 and D4 lit | **Over 200 mV (20 mA):** look for a short or a turned part. Do not wait. **D4 dark:** step 2 first. With 3.25 to 3.35 V there it is R15 or D4, not U2 |
| 2 | RESET still held: `TP2` against `D4.1` | 3.25 to 3.35 V | **Over 3.4 V:** U2 is the wrong part or turned, or a bridge joins 5 V to a pin of U3: power off, and the beep test of section 1 again before you replace U2. Under 3.2 V: short on +3V3 |
| 2b | RESET still held, J1 still empty, all against `TP3`. First `TP1`: 4.75 to 5.35 V. Then `R1.1` and `R2.1`; `U3.14` and `U3.13`; `TP12`; `TP4` and `TP13` | Under 0.1 V; under 3.6 V; 0 V; 3.3 V | **More at `R1.1`, `R2.1`, `U3.14` or `U3.13`:** a bridge to 5 V. **Do not plug in a computer.** Never measure the data wires at U1: its 5 V pin is 0.35 mm beside them |
| 3 | Unplug all, and take the wires off. Supply A into J1. `TP16` against `C1.2` | 4.75 to 5.35 V | **Over 5.5 V, or a part gets too hot to touch.** 0 V: CC1 or CC2, see step 4 |
| 4 | `R1.1` against `R1.2`, `R2.1` against `R2.2` | One of the two: 1.31 to 2.04 V (says "3 A"). The other near 0 V | Both 0 V: solder of J1 |
| 4b | Unplug supply A, turn the plug over, plug it in again | D3 and D4 light again | Dark: R1, R2, or pin A5 or B5 of J1 |
| 5 | First `C1.1` against `TP3`: as step 3. Then `C1.1` against `TP1` | Under 10 mV | **Over 30 mV:** more than 0.6 A flows without a panel |
| 5b | `TP1` against `TP3` and `TP17` against `J2.2`; `TP12`; `TP13` with BOOT held | As step 3; 3.3 V; 0 V | F1 or R18; the pull-ups or the buttons |
| 6 | Unplug the supply. Hold BOOT, plug in the computer, release BOOT, load the test firmware, press RESET. Mode T0. Better through a USB hub with its own supply, if you have one: F1 (4 A) does not protect a port of 0.5 A | Serial text on `TP8`, 115,200 baud | No USB device: see ["Programming"](../panel-verification.md#programming) |
| 6b | Turn the plug at J1 over, plug the computer in again | The computer finds the USB port again | A6, A7, B6 or B7 of J1. Only loading suffers |
| 6c | J6 and J4 empty, mode T0: command `joints` | "Joints good" | It names the pin: a loose pull resistor (R4, R6, R7, R8, R13), or a bridge between two pins of U3. **R4, R8 and R13 together:** the chip, not three loose resistors. [What it does not judge](prototype-test-models.md#first-power). **Then `info`: `u9=none` = the joints of U9. Reflow it now, before J4 is soldered.** The same if `joints` names GPIO1 alone: a U9 that does not answer can hold that line low. The guided test finds it only in M14 |
| 7 | `TP4` against `U4.10`, then `J4.15` against `J4.16` | 3.3 V, then about 5 V | **Do not fit the panel:** it would light up without a current limit |
| 7b | Power off. **Solder J4 in its place:** plug the loose socket onto the panel (no power, no cable), screw the board on with four M3 screws and its four 0.5 mm spacers, solder from the side with the parts: **leaded solder, iron at 300 C, touches of 2 s at most, [first on a spare socket](prototype-test-models.md#first-power).** **No metal washer, not the panel's own magnetic screws, no screw longer than the thread is deep plus 1 mm:** a washer reaches +5V copper, a long screw presses into the LED board. Take the board off, look for bridges. First its three ground pins 4, 8 and 16 against `TP3`, **red lead in the contact of the socket, not on the pad:** each under 0.5 ohm. In the same way contact 15 (OE) against the leg `U4.16`, under 0.5 ohm: step 7c touches the pin and misses a cold joint there, and an open OE can light the panel. Then repeat the J4 row of section 1. Then the same 13 pins against `TP1` | Over 1 kohm each (our choice) | A bridge: clean it before any power |
| 7b2 | Still no power. Meter on beep: first `J4.4` against `TP3`, it beeps. Then neighbours at J4: 1-3, 3-5, 5-7, 7-9, 9-11, 11-13, 13-15, then 10-12, 12-14, then 1-2, 5-6, 9-10, 11-12, 13-14 | No beep | A bridge: clean it before any power |
| 7c | Power on, board still off the panel: `J4.15` against `J4.16` again, now at the soldered pin | About 5 V, as in step 7 | As step 7: the joint of pin 15 |

**Step 1 with a bench supply, if you have one with a current limit:** 5.0 V, limit 50 mA, in place of supply A, still through the 10 ohm resistor. The board needs 4 to 10 mA, and C2 is full after about 0.1 s (calculated). Not up after 1 s: off, as over 200 mV.

**Step 1 with a [thermal camera](thermal-camera.md), optional.** Set it up before you switch on. Only with a good reading, 40 to 100 mV: watch for 1 minute. A good board is nowhere more than about 1 C over the room (calculated).
**Over 200 mV: off at once, also with a camera.** The search is a second step. Power off: the resistance table again, and the direction of C2, D1, U4 and U5. One of them turned, or C2 damaged: do not switch on again.
Nothing found: once more through the 10 ohm resistor, for 1 minute at most, hands and leads clear of C2. **C2 gets warm: off at once.**

Now do the first half of M2, with resistors instead of the panel.

### With the panel

| Step | Do | Expect | If not, switch off and |
|---|---|---|---|
| 7d | The panel alone, its data header free. Supply A through **one 10 ohm resistor** to its 5 V connector, + to the +5V print, for 1 minute | Light is allowed. No hot part | **A hot part:** do not use this panel. **Before this step:** `32S` on its board, or a driver with its own picture memory (S-PWM, [table](../hub75-timing.md#panel-limit)): stop, never power it with our board |
| 7e | **Only if the panel's input buffer is an `MW245BC`, `MW245B` or `SM245TS`, has no readable mark, or is a `245` that the table does not name** ([table](../hub75-timing.md#panel-limit)): does its CLK input switch at a TTL level? See below. **HCT, AHCT, ACT or LS in the name: no measurement, 47 ohm in R17** | First about 5 V, then under 1 V: CMOS, R17 stays 0 ohm | **Second reading over 4 V: TTL.** 47 ohm in R17, by hand, before the board goes on the panel. **1 to 4 V:** not decided. Do not fit the board, tell the owner |
| 8 | Board still **off** the panel. **Without power, push the cable into the panel, mark the outer wire on the side of the +5V print, beep the free plug as in 8b, pull it out.** Then the cable on J2 only, power on. At the free end: red lead on the marked wire, black at the other end of the plug | About 5 V, plus on the marked wire. Do not hold the plug beside the print: mirror image | **Minus sign: stop.** This cable would destroy the panel. Power off again |
| 8b | Power off, `TP1` under 1 V, the cable stays in J2. Meter on beep at the free end: the two contacts of each half against each other | Both beep: each half is one net on the board | No beep: a joint of J2 (step 8, each cable and panel: [the panel's plug](prototype-test-models.md#first-power)) is loose, and the other contact would be overloaded |
| 9 | Power off. Board onto the panel, then the cable, over the side with the parts. Supply A, mode T0 | Panel dark. **One weak flash in the moment of plugging in is normal** ([why](prototype-test-models.md#first-power)). GPIO9 reads under 0.3 A (our choice) | **Light that stays, a second flash, a flash when you press RESET, or more than 0.5 A:** check R5, and OE at `TP4` |
| 10 | Mode T1, black | Dark, under 0.5 A (our choice; the idle current is not known) | **Lit rows:** wrong driver setting or pin map |
| 10b | T2 at 0.2 A in red, in green and in blue. Then `t6 lines` (0.5 A at most) | Each colour fills the panel. All boxes and stripes are where [the picture](../firmware/board-test/README.md#commands) has them | **One missing or at a wrong place:** that line is open, joined or swapped at J4, U4, U5 or U3. [Find the joint](prototype-repairs.md#one-colour-or-line-is-missing) before you go on |
| 11 | Mode T2, white, 0.5 A for 5 minutes. Feel J2, F1 and U2 for a short moment | Even white. `TP1` against `TP3` over 4.8 V with supply A | **Smell, a part too hot to touch, or `TP1` under 4.5 V.** With a [thermal camera](thermal-camera.md): look first, then feel |
| 12 | T2 at 1.0 A, then type "allow" and 1.5 A, 5 minutes each. Type "allow" again after each restart. 2.1 A comes first in the second half of M2, after its first half (resistors, GPIO9 true) has passed | `TP1` over 4.75 V, then over 4.65 V, with supply A | **`TP1` under 4.5 V, or a restart:** go back one step, then do M3 |

**C2 on board 1, about 10 minutes, mostly inside steps 10 and 11.** Does C2 get warm from the light pulses? Calculated, never measured.

- **Cold:** black for 2 minutes (step 10). One thermocouple that shows 0.1 C: first on the can of C2, then on the board right beside it. Write both down.
- **Warm:** after the 5 minutes at 0.5 A (step 11) the same again. The can has gained less than 1 C against the board.
  **1 C or more:** hold 0.5 A for an hour, by hand: `watch 0` (otherwise the panel goes dark after 60 s), `t2 0.5`. Then measure again, tell the owner.
- **Ripple, at the start of M9:** white at 0.5 A, tip on `C2.1`, ground spring on `C2.2`, AC, FFT of the scope. The line at 156 kHz is about 2 mV RMS if the panel has 470 uF of its own, 23 mV if it has none. Limit 10 mV (our choice).
  **Over 10 mV:** the panel has little capacitance of its own, and C2 works harder. Tell the owner.
- A cool can proves nothing for [pictures with bright bars](../hub75-timing.md#pictures-that-spare-c2-and-saving-settings).

**Step 7e, the panel's CLK input.** Calculated, never tried. The clock board is not connected. The panel stays alone on supply A, now without the 10 ohm resistor: step 7d showed no hot part. Change wires only without power.

- **Places:** back toward you, white arrows up. **Left** header, counted from the top: in its left row the 7th pin is CLK and the 8th is OE; in its right row the 2nd, 4th and 8th are ground. The right header has the same order.
  First check these grounds with the beeper on **both** headers. Found elsewhere: that header is turned, count from its other end.
- **Known point first:** left header, OE through 1 kohm to +5V (keeps the panel dark), CLK through 1 kohm to +5V and through 1.5 kohm to ground: 3.0 V. Power on. CLK of the **right** header against ground: about 5 V with both kinds of input.
  About 3 V: the panel does not buffer CLK. Go by its LED driver and leave out the rest. About 0 V: a wire is off.
- **Then swap the two resistors at CLK:** 2.0 V. The same place: under 1 V is CMOS, over 4 V is TTL. Between: not decided, do not fit the board, tell the owner.

## 3. The measurements that decide something

Each test has the same form: the question, **Probe** (tip or red lead first, then ground), **Firmware** ([modes](#4-test-firmware)), what to do and what to expect, **Outside**, **Decides**.

### M1. The supply alone under load

**Does the supply alone hold its voltage?** No board, no firmware. [Supplies A, B and C](#tools).

- **Probe:** on the socket board, at + and -, meter on 20 V DC. Load: 10 ohm resistors side by side, 0.5 A each.
- **Do:** no load, then 1 to 5 resistors (supply C: 4 at most). Then 1 hour with 4 resistors.

| Volts at | 0.5 A | 1.0 A | 1.5 A | 2.0 A | 2.5 A |
|---|---|---|---|---|---|
| A | 5.04 | 4.99 | 4.93 | 4.87 | 4.82 |
| B, thick to thin cable | 4.94 to 4.89 | 4.88 to 4.78 | 4.83 to 4.67 | 4.77 to 4.56 | 4.71 to 4.45 |
| C, thick to thin cable | 4.91 to 4.81 | 4.82 to 4.63 | 4.73 to 4.44 | 4.65 to 4.26 | not allowed |

- **Range:** the table counts the cable. The supply's own tolerance adds up to 5 % (0.25 V) either way.
- **Outside:** over 5.5 V at any time: never connect it to a board, and leave out its part of M3 and M10. Under 4.7 V at 2.5 A: too weak for the cap of 2.1 A; M3 shows what it is good for.
  More than 0.1 V drift in the hour, or a case too hot to hold: reject it, it never feeds a board (our choice).
- **Fast charging of C:** test it last, with the data wires connected, on an ESP32-S3 development board that you can afford to lose. Plug it in 10 times with a meter on its 5 V pin.
  Once over 5.5 V: supply C and all like it are out.

### M2. Panel current: average, peak and GPIO9

**What does the panel really draw, and does GPIO9 tell the truth?**

- **First half, board off the panel:** supply A in J1, never a computer. Mode T0. Cut the spare J2 cable. **First without power,** its plug in J2 and the cut wires apart: two wires against `TP17`, the two others against `TP3`, each under 0.5 ohm. More: a loose joint of J2, and the contact beside it would carry 1.9 A.
  Then join the two + wires and the two - wires, because one contact carries only 1.5 A. 10 ohm resistors from + to -, with the first meter (10 A range) in the + lead. 1, then 4 resistors: about 0.5 and 1.9 A (0.44 to 0.56 A and 1.7 to 2.1 A).
  **The first meter stays in the + lead.** Take the second one for the voltages: without the first the current stops. Only one meter: power off, join the two ends where it was, power on, then measure.
  Read GPIO9 on the serial line, and `TP15` against `C3.2` (200 mV or 2 V DC). **Expect 0.5 V per ampere:**
  - `TP15` 0.19 to 0.31 V and 0.81 to 1.09 V.
  - GPIO9 0.16 to 0.34 V and 0.78 to 1.12 V.

  With a [thermal camera](thermal-camera.md), after 10 minutes with four resistors: F1 40 C (32 to 48) and R18 36 C (30 to 42), nothing else over 40 C. Calculated for the board off the panel and a room of 25 C. Hotter: a bad joint there.
  Check: meter on `R18.1` and `R18.2`, 10 mV per ampere +/-1.2 %. Divide the mV by the amperes of the same moment: 9.4 to 10.6 mohm ([why so wide](prototype-test-models.md#m1-to-m3-supply-and-current)). Store offset and scale of each board in the firmware.
  **The correction fits these two points, so its own check always reads 0.** The real check is a third point: 2 resistors, about 0.95 A, GPIO9 within 0.05 A of the meter (our choice).
- **Hot, with radio:** repeat the 1.9 A reading with Wi-Fi sending (T4), and once more right after M4. Expect less than 0.04 A of change.
  **Outside:** average more readings; if it stays, set the cap lower by that amount.
- **Second half, panel on, mode T2:** only after the first half has passed. White at 2.1 A comes here for the first time. Tip 2 on `J4.15` (HUB_OE), ground on `J4.16`, 5 ms per division. The share of time that it is **low** is the lit share. Peak = average / lit share. That counts the idle current as light and reads too high, the safe side; nearer is idle + (average - idle) / lit share.
- **See the peak itself:** tip 1 on `R19.1`, ground clip on `TP3`. 0.5 V and 2 us per division, 20 MHz limit on. 0.5 V per ampere here too. Only when the lit share is over half; below that, calculate the peak.

| White at | Average, `TP15` | Lit share | Peak |
|---|---|---|---|
| 1.0 A | 0.50 V | 26 to 38 % | 2.6 to 3.8 A, by calculation only |
| 2.1 A | 1.05 V | 55 to 81 % | 2.6 to 3.8 A, 1.3 to 1.9 V at `R19.1` |

- The peak is **assumed** (a panel of 2.3 to 3.3 A at full brightness).
- The heat in the J2 cable follows the square root of average x peak: 2.3 to 2.8 A at the cap. Over 3.0 A, the rating of the cable: lower the cap.
- **Outside:** GPIO9 wrong by more than 0.13 A at 2 A after the correction: check R18, U7 and the ADC calibration, and use the meter on R18 until it is found.
  Peak over 4 A: the panel draws more than we assumed. Do M3 before you go on.
- **Black picture, cold and warm, on all five boards:** the current of the whole clock at the supply, and the panel current from GPIO9. Radio, tone and D2 off. Only if healthy boards are close together can the firmware of a later board notice a partial short.
  The guided test asks this in M14: the board goes back onto the panel there, and the meter of M13 is still in the + lead of the supply. Range 10 A.
  Cold: the panel had no power since M13. Warm: after 5 minutes of white at 1.0 A. Then write down how many seconds the meter needs to stay within 0.01 A after the picture goes dark.
  Expect under 0.5 A from GPIO9 and under 0.8 A at the supply (our choice). `--compare` shows the boards side by side, also the first black picture of step 10.
- **Decides:** the current cap.

### M3. +5V while the panel turns white, with supplies A, B and C

**How deep does +5V fall when the panel turns white?**

- **Probes that hold by themselves:** clips, or short wires soldered on. A clip that slips off `C2.1` onto ground is a short.
- **Probe:** tip 1 on `C2.1`, ground on `C2.2`. Tip 2 on `TP16`, ground on `C1.2`. 0.2 V per division with offset (the screen shows about 4 to 5.5 V); 1 ms per division; one shot, falling edge. 20 MHz limit on.
- **Firmware:** T2, then T3, white set to 1.0, 1.5 and 2.1 A (supply C: 1.0 and 1.2 A). Wi-Fi sending (T4).

| Lowest +5V at `C2.1` | 1.0 A | 1.2 A | 1.5 A | 2.1 A |
|---|---|---|---|---|
| A | 4.83 to 4.87 | - | 4.73 to 4.78 | **4.61 to 4.68** |
| B, thin to thick cable | 4.57 to 4.76 | - | 4.41 to 4.68 | **4.22 to 4.57** |
| C, thin to thick cable | 4.35 to 4.68 | 4.25 to 4.63 | - | not allowed |

- `TP16` reads 0.07 to 0.09 V more than `C2.1` at 1.0 A, and 0.13 to 0.16 V more at 2.1 A. That is F1.
- **Range:** +0.05 V with a cold F1; 0.25 V either way for the supply itself. Expect the high end.
- **Limit: 4.5 V**, the data sheet minimum of U4 and U5. Less is never a pass, also where the table expects it (B and C): it is a fault of the supply, not of the board. **Switch off below 4.0 V** (our choice).
- **Outside:** `TP16` is low too: the supply or its cable; use A, or a shorter and thicker cable. Only `C2.1` is low: F1 or its solder. Still low with A: lower the cap. **A larger C2 does not help.**
- **Ship** the cheapest safe supply that stays over 4.6 V at the final cap (0.1 V of reserve is our choice).
  **For this number:** 0.2 V per division, because at 1 V a scope may be 0.25 V wrong, and only after 10 minutes of white, because a cold F1 reads better. Then steady white, meter and scope on `C2.1`: add the difference to the scope's value.
  **4.55 to 4.65 V is too close to call:** it counts as not passed. Thicker cable, or a lower cap. One supply does not speak for its type: M1 with 4 resistors on each one that we ship, at most 0.05 V under the tested one (our choice).

### M4. Temperatures at three loads

**How hot do U2, U3, F1, J1 and the air get?** The panel heats the board, not the other way round.

- **Probe:** thermocouples with polyimide tape at the wide tab of U2 (`U2.2`), on the metal can of U3, on the shell of J1, and on `F1.2`. **`F1.2` carries +5V: put tape under the thermocouple.**
  Two more hang free in the air: 10 mm behind the board, and beside F1. One on the panel's back.
  In the closed box two more, only to read, without a limit: flush in the seat of the panel where it carries most, near U3, and at the left keyhole. Write them down at the end of the runs at 0.5 and 1.0 A. The program keeps them in the file `boards/board-N.json`, not on the page.
- **Firmware:** T5, always from low to high load. Settled means: nothing moves by more than 1 C in 10 minutes.
  In a slow box a reading may still be up to 6 C low (calculated): a point that close to its limit gets one more round, `--redo` at once, 20 minutes.
- **Store the Wi-Fi name first, on each board:** without it T5 sends nothing, and the board stays too cool. `wifi=` must show a number before the first run at 0.5 A, and at the end of the closed run at 1.0 A.
- **Chip sensor, corrected once per board,** before its first heat test: the board off the panel and without power for at least 1 hour, in a room of 20 to 28 C, a thermometer beside it.
  Switch on, mode T0, and take the mean of `chip=` in the first 10 lines. Correction = room + 1 - mean. Add it to every later reading.
- **Stop at the first of these,** in every run. **A stop is a result, not a fault.** No limit is raised to finish a table.

| Where | Stop at |
|---|---|
| Panel's back | 70 C |
| J1, metal shell | 80 C |
| Air beside U3 | 80 C |
| Air beside F1 | 64 C |
| U2, tab | 110 C |
| A box of PLA | 50 C |

- **Open on the table:** 0.5, 1.5 and 2.1 A, each until it settles.
- **Closed box, on the next morning, begun cold:** the bad case, as if all slots were blocked. The panel's back should reach its stop at 70 C at about 1.2 A (0.8 to 1.6). So:
  1. 0.5 A, then 1.0 A, each until it settles. If a limit comes already here, stop: write down current, time and all temperatures, and tell the owner.
  2. 1.5 A **only until the first limit**, then dark at once. Write down the same. **Do not run 2.1 A in the closed box.**
     **Read the panel's back without a pause, and press Ctrl+C at the limit:** the program asks only every 10 minutes. From 65 C to 70 C takes about 10 minutes (5 to 14), in a hot box no time at all; the first question can come 8 C too late ([calculated](prototype-test-models.md#m4-temperatures)).
  3. Calculate the rest for each point: the rise above the room at 0.5 and at 1.0 A, and a straight line through both, gives 1.5 and 2.1 A. Compare them with the table: in the closed box 1.5 A is not reached, and 2.1 A is not run.

| Closed box, room 25 C, in C | 0.5 A | 1.0 A | 1.5 A | 2.1 A |
|---|---|---|---|---|
| Air behind the board | **42** (39 to 48) | **51** (45 to 60) | **60** (52 to 71) | **71** (60 to 85) |
| Panel's back | 49 (44 to 56) | **65** (56 to 77) | 80 (68 to 95) | 96 (81 to 115) |
| U2, tab | 52 (47 to 58) | 64 (57 to 74) | 76 (67 to 89) | 91 (79 to 107) |
| U3, can | 51 (47 to 57) | 63 (56 to 72) | 75 (66 to 87) | 89 (78 to 105) |
| F1 | 46 (42 to 52) | 59 (52 to 69) | 74 (64 to 86) | 92 (80 to 108) |
| J1 | 46 (41 to 52) | 58 (51 to 67) | 71 (62 to 83) | **87** (75 to 102) |
| Open on the table, without the warmth of the panel: U2 / U3 / F1 / J1 | 34 / 34 / 28 / 28 | - | 38 / 38 / 35 / 32 | 41 / 42 / 43 / 37 |

- Check F1 by its voltage too: `C1.1` against `TP1`, 200 mV range, 22 to 37 mV at 0.5 A, 82 to 117 mV at 2.1 A.
- **Panel's back minus corrected chip reading,** at every settled point (mean of 60 `chip=`). Expect with T5:
  Closed box -3 at 0.5 A, +3 (1 to 5) at 1.0 A. Open on the table -3 at 0.5 A, +8 (5 to 11) at 1.5 A, +13 (9 to 18) at 2.1 A.
  Repeat one point with T2, without Wi-Fi: about 3 C more, because the chip is cooler.
  **It must stay under 14 x A:** 7 C at 0.5 A, 14 C at 1.0 A, 21 C at 1.5 A, 29 C at 2.1 A. Larger: the [rule for the firmware](heat-tool.md#a-rule-for-the-firmware) would let the panel's back over 70 C.
  Then set its 14 higher, so that the line lies at least 4 C above every point.
  **Flat on a wall the 14 holds too, by calculation:** 16 C at 2.1 A, less than the 18 C of the same case on a shelf ([numbers](prototype-test-models.md#m4-temperatures)).
  Above the range at 1.5 or 2.1 A: measure with open slots too, on a shelf and flat on a wall, before you trust the 14.
- **Decides the cap:** 2.1 A, or less if the supply that we ship holds less in M3, **but only with that rule in the clock's firmware. Without it: 0.5 A,** also flat on a wall, as long as the slots are open.
  `heat_cap`, the first limit of the closed box, is no cap: it shows the reserve with blocked slots.
- **Slots at bottom and top are a must** ([ENC-HEAT-1](enclosure-requirements.md#5-heat-and-material)). Leaving them out is the owner's decision, and needs a cap without slots, from two boards.
- **Outside, at 0.5 or 1.0 A in the closed box,** look in this order:
  1. The room: the table is for 25 C. Add (room - 25 C) to every range. All fit now: the owner accepts the step (`--accept`), and the program goes on.
  2. One point alone: press its thermocouple on again, then `--redo`. The panel's back must be hotter than the air behind the board. Still outside: the solder joint of that part.
  3. All points hotter: do not go on. Tell the owner, and repeat M5.
- **Outside, the lines:** hotter at 1.5 A, reached or calculated: less reserve with blocked slots than expected, tell the owner. Cooler: a loose thermocouple first.
- **Decides J5 in production:** white bright enough with a line that lies above every point: J5 is not fitted. Too dark: J5 stays, for a temperature sensor on the panel's back.

### M5. The empty box with two heaters

**Does the box cool as calculated?** No board, no firmware. **Do not use PLA for this, and do not leave it alone.**

- **Build:** the printed box with 10 cm2 of slots in the bottom and in the top, closed with tape. Two matte plates, one the size of the panel (160 x 80) and one of the board (100 x 75), at their places, 11 mm apart.
  **On the back of the panel plate a ring of plastic like the panel's frame:** 160 x 80 outside, 141 x 52 opening, about 10.5 high, so that it ends 0.5 mm before the board plate.
  Panel plate: 10, 10 and 15 ohm side by side, 6.7 W at 5.0 V. Board plate: 15 ohm, 1.7 W. Spread them over the plate. Measure the voltage: watts = volts x volts / ohms.
- **Probe:** a thermocouple in the middle of each plate, on the side of the gap between them. Wait until the drift is under 0.2 C in 10 minutes.
- **Expect at 25 C:** slots closed: panel plate 80 C (73 to 89), board plate 74 C (68 to 82). Slots open: 72 C (67 to 82) and 60 C (57 to 70).
- **Outside:** correct the model of the case before you print the final one. Slots gain less than 5 C on the board plate (above the room, at equal watts): something blocks the air; change their place, not their size.

### M6. The clock edge against the data

**Does the clock rise while the data stand still?**

- **Probe:** tip 1 on `J4.13` (HUB_CLK), ground on `J4.16`. Tip 2 on `J4.1` (HUB_R1), ground on `J4.4`. Ground springs, 1 V per division, 10 ns per division, trigger on the rising edge of tip 1.
  First both tips on `J4.13`: note the difference between the probes and subtract it.
- **Firmware:** T6 at 10 MHz, `clkphase` = false, then true.
- **Expect:** false: R1 changes 50 ns +/-5 before and after the clock rises. True (the library's default): R1 changes within 5 ns of the rising edge.
- **Decides:** the setting that puts the rising edge in the middle of steady data. **Outside:** neither does it: the library forces the setting for this panel chip; look at its `driver` setting.

### M7. Noise from six colour lines, drive strength 3, 2, 1 and 0

**How much noise do six switching lines make?** Before M8, because it sets the drive strength.

- **Probe:** tip 1 on `U5.11` (LED data, held low), ground spring on `U5.10`, 9 mm away across the chip. Then tip 1 on `U5.8` (clock input, held low), ground on `U5.10`: lines fall, **two spikes** about 10 ns apart. Note them apart.
  Tip 2 on `J4.1`, ground on `J4.4`, is the trigger. 100 mV and 5 ns per division, **full** bandwidth.
- **Zero test first:** tip and ground both on `U5.10`, all lines switching: the probe's own error. If it is over 0.1 V, shorten the ground. **A spike of less than twice this value is the probe, not a result** (our choice).
- **Firmware:** T7 (panel dark). Repeat for drive strength 3, 2, 1 and 0.

| Lowest and highest, on a 100 MHz scope | Typical chip | In range |
|---|---|---|
| `U5.11`, lines fall, **any** drive strength | -0.44 / +0.31 V | -0.80 to -0.24 / 0.17 to 0.56 V |
| `U5.11`, lines rise | -0.19 / +0.21 V | -0.55 to -0.11 / 0.12 to 0.42 V |
| `U5.8`, first spike, drive 3 | 0.18 V | 0.10 to 0.32 V |
| `U5.8`, first spike, drive 2 | 0.10 V | 0.06 to 0.18 V |
| `U5.8`, first spike, drive 1 | 0.05 V | 0.03 to 0.10 V |
| `U5.8`, first spike, drive 0 | 0.03 V | 0.02 to 0.05 V |
| `U5.8`, second spike, drive 3 | 0.20 V | 0.11 to 0.36 V |
| `U5.8`, second spike, drive 1 | 0.16 V | 0.09 to 0.29 V |

- `U5.8`: the height, up or down, whichever is larger. **Only the first spike shrinks with the drive strength.**
- **The worst case is not in T7:** also T6 at drive 1, `clkphase` false: tip 1 on `J4.13`, ground on `J4.16`, 0.5 V per division, trigger on its falling edge. After that edge expect up to 1.3 V in truth, less on this scope.
  **0.8 to 1.4 V is too close to call:** a spike of 1 ns shows only about 0.6 of its height on this scope. Then the wrong pixels of M8 decide.
  **Over 1.4 V:** 47 ohm in R17, by hand on this one board. Otherwise R17 stays 0 ohm, unless step 7e or the name of the buffer says TTL.
- **Decides:** drive strength 1 if it passes M8. 0 is no better, because the second spike stays. Higher only if 1 fails M8 for slow edges.
- **Outside:** under 0.24 V at `U5.11`, after the zero test: the noise model is too pessimistic, and no measure is needed. Over 0.8 V: it is too optimistic; plan 33 ohm at each buffer output on the next board.
  The **first** spike at `U5.8` does not get smaller from 3 to 1: the noise does not come from U3's outputs; keep the strength that gives the best M8.

### M8. Clock speed and type of buffer

**10, 16 or 20 MHz?**

- **Probe:** as M6, with the difference between the probes subtracted, then tip 2 on `J4.6` (HUB_G2), ground `J4.4`: the line through the other buffer.
- **Firmware:** T6 at 10, 16 and a **true** 20 MHz, with the settings from M6 and M7: measure the clock at `J4.13` first. Then look at the picture for 10 minutes: count wrong pixels. Cold, and again warm after M4, at 20 MHz only. A pass there covers 10 and 16 MHz. A fail: 16 MHz, then 10, still warm.
  **The same refresh rate at every clock:** ask for 200 pictures per second (the start value) in all of M8. The library then gives 287, 240 and 300 at 10, 16 and 20 MHz.

| Steady data before and after the rising edge | 10 MHz | 16 MHz | 20 MHz |
|---|---|---|---|
| R1, same chip as the clock (skew under 5 ns assumed) | 42 to 55 ns | 24 to 36 ns | 17 to 30 ns |
| G2, other chip, likely (9 ns skew) | 38 to 59 ns | 20 to 40 ns | 13 to 34 ns |
| G2, worst case (28 ns skew, slow edges) | 14 ns | **-4 ns: wrong pixels** | **-11 ns: wrong pixels** |

- Read the time from where the data line has passed 0.7 x VCC (rising) or 0.3 x VCC (falling), to where the clock passes the same level.
- **Pass:** at least 5 ns on both sides, and no wrong pixel. The count of wrong pixels decides: a clean measurement at J4 does not prove the picture.
- **Edge time:** 10 to 90 % at `J4.13` and `J4.6`. Expect about 5 ns, 15 ns at most. Over: a wrong part or a short on that line; stay at 10 MHz.
- Clock turns back between 1.5 and 3.5 V on its edge: 47 ohm in R17, by hand on one board.
- Delay of the buffer: tip 1 on `U5.8`, ground `U5.10`; tip 2 on `J4.13`, ground `J4.16`. About 12 ns, 28 ns at most (data sheet). Repeat with `U4.8` (G2 input, ground `U4.10`) and `J4.6`: the difference between the two counts, about 9 ns or less is likely. Cold, and warm after M4.
- **The panel's inputs:** read the marks on its input and driver chips. [This table](../hub75-timing.md#panel-limit) says what to do for each. Setup and hold are assumed as 5 ns; another chip: look it up.
- **Flicker, 200 against 500:** 10 MHz, white at 1.0 A, bright room, 1 m away, look past the clock. Switch between 200 and 500 (287 and 514 real) 10 times in a random order; the person says which one it is.
  9 of 10 right, or flicker at 200: 287 is not enough at 10 MHz. Tell the owner.
  **Two or three wrong answers are too close to call:** a second person does the same, and 15 of 20 together count as seen. Judge the flicker, not the brightness: the two can differ by one step.
- **Whine, 1 minute:** 10 MHz, quiet room, ear 30 cm from the panel, the supply as far away as its cable allows. Black, evening (white at 0.5 A) and white at 1.0 A, each at 200 and 500 pictures per second.
  How: `quit`, `build.sh monitor PORT`, `watch 0` (otherwise the panel goes dark after 60 s), `clock 10`, `refresh 200`, then `t1`, `t2 0.5` and `t2 1.0`, each time until "holds" appears. The same three after `refresh 500`.
  **Decides** the refresh rate: 200, if it is silent and passes the flicker test. Only 500 does: ask the owner, because [C2 then gets over its limit](../hub75-timing.md#pictures-that-spare-c2-and-saving-settings) with bright bars. A whine at both: listen at the panel, the board and the supply, try another supply, and tell the owner which one it is.
- **Smallest brightness in the dark:** 10 MHz, through the diffuser, dark room. T2 at the reading of T1 plus 0.1 A gives level 1 or 2; look after 10 minutes. Too bright, or pixels unequal at level 2: tell the owner.
- **Decides the clock, after all five boards:** 10 MHz, if all five pass it: it is enough by calculation. The buffers stay.
  16 or 20 MHz only if 10 is not good enough (flicker, dark colours) and all five pass it, cold and warm. One board fails 10 MHz: its solder joints first.
- **Outside, wrong pixels at 10 MHz:** first drive 1 and `clkphase` false. Then 47 ohm in R17, if M7 showed over 1.4 V. Then 8 MHz, if the time is the cause: `clock 8`, [a build flag](../hub75-timing.md#expected-firmware-settings) in the clock's own firmware.
  **Not the SN74AHCT245:** on this board its fast edges can make a wrong clock edge even at drive 1. Against flicker, raise the refresh rate, not the clock; 500 only with the owner's yes.

### M9. +3V3 while the radio sends

**Does +3V3 stay up while the radio sends?**

- **Probe:** tip on `C7.1`, ground spring on `C7.2` (2 mm). DC with offset, or AC and the meter for the DC value; 50 mV and 20 us per division, trigger on the falling edge, 20 MHz limit on.
- **Firmware:** first T0, then T2 at 0.5 A: AC, 10 mV per division, at 20 us **and** at 200 us per division. Then T4 with T2 at 1.5 A. T0 again right after the closed box of M4: warm, the margin is smallest.
- **Expect without radio:** no regular wave over 10 mV peak to peak (our choice), at 3 to 75 kHz.
- **Expect:** 3.25 to 3.35 V at rest. A dip of about 30 mV, up to 130 mV in the worst case tried. Then at most a few swings at 20 to 75 kHz, dying out.
- **Outside:** ever below 3.0 V (module's minimum): 10 uF on top of C7, and measure again. Dip over 150 mV: the same. **A wave in T2 only,** which `refresh 500` changes: the panel's rhythm, no fault. **Swings that do not die out** start at 20 to 75 kHz and grow to 20 mV or far more at 3 to 6 kHz (calculated): first look at both ends of C4, C8 and C17 with the magnifier, and compare `TP2` against `D4.1` in uF with the other boards: one loose joint does this too. All good: U2 is not stable with C4 and C8.
  Solder a 47 to 100 uF electrolytic (not ceramic) across C4 as a trial, and tell the designer.
- **Decides:** the capacitors at U2 and U3.

### M10. Plugging in

**Does plugging in overload anything, and does the chip always start?** Probes that hold by themselves, as in M3. Do not touch the ground clips while you plug in. Mode T0, serial adapter off.

- **Plugging in,** panel fitted: tip 1 on `C1.1`, ground on `C1.2`. Tip 2 on `C2.1`, ground on `C2.2`. 1 V and 1 ms per division, one shot at 1 V rising. Supply A 5 times at J1, then a computer 20 times, then the supply that we ship 20 times, `TP1` under 1 V before each.
  **Expect:** both rise once, without a gap. +5V reaches 90 % after about 0.9 ms if the panel holds almost nothing, 2.4 ms if the panel holds 1000 uF, 3.8 ms with 2000 uF. Highest value 5.3 V, never over 5.5 V. A USB-C supply can be slower.
  The voltage between the two tips is the drop across F1, 35 mV per ampere. At the calculated peak of 21 A that is 0.75 V for about 0.1 ms.
  **Outside:** the supply restarts, or the computer reports an overload: soft start (eFuse) on the next board. Over 5.5 V: other supply.
  **5 good ones prove little:** a fault in 1 of 10 stays unseen in 59 of 100 tests. That is why it is 20 times.
- **Rise, for each supply:** tip 1 on `TP2` (+3V3), tip 2 on `TP12` (EN), ground on `TP3`. 1 V and 2 ms per division, one shot on tip 1. Plug in 5 times each at J1.
  Expect +3V3 from 0 to 3.3 V in under 3 ms, and EN passing 0.8 V 1 to 3.5 ms after +3V3 passes 2.8 V.
  **Outside:** under 0.05 ms, or a rise of over 5 ms: do not ship that supply without 20 good starts, and tell the owner: reset chip on the next board.
- **Light at plug-in:** tip 1 on `TP17` (+5V_PANEL), tip 2 on `J4.15` (HUB_OE), ground on `TP3`. 1 V and 0.5 ms per division. Expect HUB_OE to follow +5V, 0 to 0.4 ms late.
  **Outside:** later than 1 ms (our choice), or low again afterwards: check R5, C4 and C8.
- **Short power gaps:** J1 empty, adapter off, [the switch](prototype-test-models.md#the-switch-for-the-gaps-of-m10) to `TP1` and `TP3`. **This way passes F1 by:** feed it from a bench supply (5.0 V, limit 3 A), or from supply A through the socket board and a 3 A fuse.
  First the switch alone on 10 ohm: each gap as long as asked. Then switch off for 5, 10, 20, 50 and 200 ms and for 2 s, 10 times each. Tip 1 on `TP2`, tip 2 on `TP8` (TX), ground on `TP3`.
  Expect a normal start or no interruption every time: 0 bad starts of 60. The panel is dark anyway, so look at `TP8`, 0.5 s per division: **good = one burst of text each second**, after a reset with the start text before it. Silent for 5 s: the chip hangs.
  Write down the gap at `TP2`, not the one of the switch.
  Then 20 more at the shortest gap that resets the chip, and 20 just under it: a hang is likeliest there. Only then "reset chip no".
  **Outside, the chip hangs:** the test firmware has its brown-out reset at 2.84 V. Set the next level, 2.98 V, and repeat: in `firmware/board-test/sdkconfig.defaults` change `CONFIG_ESP_BROWNOUT_DET_LVL_SEL_4` to `CONFIG_ESP_BROWNOUT_DET_LVL_SEL_3`, then `build.sh upload`.
  **Before each upload: supply off, the switch's wires off `TP1` and `TP3`, only then the USB cable. USB out before the wires go back on.** Two 5 V sources would feed each other.
  Afterwards change it back and load again: **`git diff` must be empty.** If it still hangs, tell the owner: reset chip on the next board.

<a id="m11-the-two-light-sensors-side-by-side"></a>

### M11. The light sensor

**Does the light sensor read right, and does our own light disturb it?**

- **Probe:** none for the light: read lux from the firmware, with a lux meter beside U8.
- **Firmware:** first RESET without BOOT, because the chip can still be in download mode. T8. D2 off. Nothing in J5. U8 under its shaft, or free. The same lamp at the same place for all boards.
- **No lux meter: skip these steps** (all but the covered sensor). Light that was set by U8 itself proves nothing.
- **Read U8** at about 0, 1, 10, 50, 100, 400 and 1,000 lx. Expect the lux of the meter, 30 % down to 40 % up (our choice). Covered: 0.5 lx at most (our choice).
  Write down each board's factor at 100 lx (meter / U8): the firmware can correct it.
- **I2C level at U8:** tip on `U8.4` (SDA), then `U8.1` (SCL), ground on `U8.3`, 0.1 V per division. Expect the low level under 0.05 V.
  **Outside, over 0.2 V** (our choice): look for a bad ground at U8.
- **Then:** dark room, panel from black to 1.5 A, D2 off and on. U8 should not change by more than 1 lx (our choice). Repeat after M4, when the board is hot.
- **Decides:** how the firmware turns lux into brightness, and whether it must switch D2 off while it reads.
- **Outside:** no lux at all: U8 is turned, or R6 or R7.

### M12. Wi-Fi signal, bare board against closed clock

**What do panel and case cost the Wi-Fi?** Only the difference counts.

- **Set up:** an access point on channel 6 or 7 with a known 20 dBm (EIRP), 1 m away, same height, free line of sight, nothing metallic within 1 m. Mark 8 directions of 45 degrees on the table; 0 = the front (for the bare board: the side without parts) looks at the access point.
- **Do:** firmware T9. 50 readings in each direction. First the bare board, off the panel, on supply A. Then the closed clock at the same place, with all cables, panel white at 0.5 A. Expect about -21 dBm (+/-6) at 1 m for both.

| Closed clock minus bare board | Expected | Look for a cause |
|---|---|---|
| Mean of all 8 directions | -0.5 dB (+/-2) | More than 4 dB lower |
| Mean of the 3 front directions | -3 dB (+/-3) | More than 8 dB lower |
| Mean of the 3 back directions | +2 dB (+/-3) | - |

- **Do, by hand: does the lit panel disturb the receiver?** The signal strength does not show it. Closed clock, `watch 0` (otherwise the panel goes dark after 60 s), `t9 6 white` (the channel of the access point), access point moved away until `wifi=` is about -70 dBm. From a computer in the same network `ping -c 300 ADDRESS`, the address from the router's list. Expect 1 % lost or less (our choice).
  More: `clock 8`, then `t9 6 white` again, and 300 pings. Then `clock 10`, `drive 0`, `t9 6 white`, and again: each setting makes the panel dark, so it comes before `t9`. One helps: the panel's lines disturb the radio (calculated: probably under 1 dB, far more at worst). Tell the owner. Afterwards RESET.
- **Outside:** metal, paint or a cable near the antenna, see the [rules for the case](enclosure-requirements.md#7-radio).
- Later, with the first case: [the clock on a wall, and light on the wall](prototype-test-models.md#m12-wi-fi-signal).
- **FM radio on a weak station, 3 m away,** clock on and off at 10 and 20 MHz. If you hear it: a clip-on ferrite on the USB cable. This is a hint, not a pass.

### M13. The buzzer

**Is the buzzer loud enough, and does it stay cool?**

- **Firmware:** command `tone`, in every mode; it ends by itself. Never let GPIO2 stay high for more than 1 s (assumed): the coil then takes 0.2 A.
- **Probe:** `R22.1` (BUZZER), `Q1.3` (coil), ground on `R22.2`. A meter in the + lead of the supply for the current.
  **The meter in the + lead:** supply A into the socket board. From its + through the meter to the + wire of a cut USB cable, its - to the - wire, the plug into J1. First find the two wires without power: cut cable into the socket board, and beep from its + and -. Tape over the other wires.
- **Silence:** after RESET and in download mode nothing is heard, and `R22.1` stays under 0.1 V (our choice).
- **First tone, board 1 only:** 1 s, with a x10 probe on `Q1.3`, one shot. After a pulse it jumps to about 4.1 V. **Over 6 V: D7 is open or turned, no more tones**, Q1 suffers.
  Boards 2 to 5 have no such step: the same machine places all D7, so a turned one shows on board 1. A loose one only the magnifier finds.
- **Tone of 2.7 kHz, 50 %:** the supply current rises by about 62 mA (50 to 82). `Q1.3` falls under 0.3 V in each pulse (our choice).
- **Loudness:** 10 cm in front of the sound port, at least 85 dB at 3.6 V by the data sheet, so a little less here. A phone is good enough to compare. Then the closed case, from 1 m: it must wake somebody (our choice).
  **Then in dBA with a calibrated meter, by hand:** closed, on a shelf and flat on a wall, 1 m in front and at the pillow. Microphone at three places 10 cm apart; the lowest counts. Expect about 62 at 1 m (58 to 64). **That this wakes a sleeper is not proved:** [why](prototype-test-models.md#m13-and-m14-buzzer-and-motion-sensor).
  **At 1 m the closed clock is at most 6 dB (assumed) quieter than the open board, on a shelf and on a wall:** same phone, same room, same distance.
  **4 to 8 dB is too close to call:** one pure tone changes by some dB from place to place. Take the mean of six places, 10 cm apart, open and closed.
  Try 2 to 4 kHz: the case can move the loudest pitch.
- **Long tone:** 10 minutes at 2.7 kHz, panel at 0.5 A, closed box: thermocouple on BZ1. Expect 7 C more than in silence. Stop at 80 C; its limit is 85 C. A tone that was cut off there is never a pass.
- **Decides:** opening in the case, pitch, longest tone, and whether production gets the buzzer.
- **Outside:** no tone at all: Q1 or D7 turned, or a joint of BZ1, Q1 or R21. More than 100 mA: D7 turned, or the tone is too low.

### M14. The motion sensor

**Does the motion sensor feel a tap on the case, and only that?**

- **Firmware:** `g=`, `up=` and `taps=` in the line of each second, in every mode; threshold with `tap`.
- **Answer:** address 0x19, register 0x0F reads 0x44. On all five boards: this is the test of its hidden solder joints, together with the next line.
- **Position:** board flat, then standing, then on its side. Each time one axis shows 1 g (0.9 to 1.1; our choice) and the two others less than 0.1 g.
- **Tap:** 20 taps with a finger on the top, the sides and the back of the closed case. At least 18 are felt (our choice).
  **Then 20 on each face alone, by hand:** top, left, right, back and front, on a shelf and flat on a wall. `quit`, `build.sh monitor PORT`, `taps=` before and after. Weakest by calculation: the front.
- **False taps:** 1 hour in silence, with the panel changing from black to white, music beside it, a door closed, a hand on the table. None (our choice).
  **Then 5 minutes on a shelf and 5 flat on a wall:** firm steps on the floor, and 5 slammed doors. None (our choice). A fast slam can look like a tap (calculated): then write down which one, and tell the owner.
  **One silent hour does not prove it:** 17 false taps a day pass it in half of the cases. Note `taps=` also before and after the closed runs of M4, hands off.
  **Choose `tap` from both:** the start value 9 is 0.56 g, more than a light tap gives by calculation. Do the taps on each face and the slams at `tap` 4, 6 and 9. No value passes both: too close to call, ask the owner about a double tap, or the sensor only for the position.
- **Noisy readings at rest, or taps counted while Wi-Fi is sending:** solder 10 uF on top of C16 by hand and measure again.
- **X-ray pictures:** ask JLCPCB for those of all five U9, **with the order**. Look for bridges, and for pads with little solder.
- **With the buzzer:** 10 tones. MOTION_INT may fire then: write down how often. The firmware ignores it while the buzzer sounds.
- **Decides:** threshold of the tap, and whether production gets the sensor.
- **Outside:** no answer on one board: solder at U9. No answer on all five: SA0, CS or the finish of the board.
  A bad joint of U9, on a board or in an X-ray picture: ask the owner about ENIG in place of HASL for production.
  **Five good boards do not decide for HASL:** up to 45 % bad joints are still possible. Then ask for X-ray pictures of the production boards too.

### Trials that change a board

**Only after all five boards have finished everything above,** and by hand: do not run the guided test on a changed board. In this order; set-up and steps are on the second page.

| Trial | When | Board | Your time | Works if | Decides |
|---|---|---|---|---|---|
| [Fast test for a later batch](prototype-test-models.md#trial-of-a-fast-test-for-a-later-batch) (changes no board) | First | 1 to 5 | 1.5 h + 8 h | All five pass, no false alarm, 150 s or less, every planted fault found | How later batches are tested |
| [+5V on GPIO9](prototype-test-models.md#trial-5v-on-gpio9) | Always | 3 | 1.5 h, with putting it back | Right to 0.05 V after one correction. **Never a panel, and never `allow`:** the current limit is blind | Two resistors that let the production board see a weak supply |
| [Smaller C2](prototype-test-models.md#trial-smaller-c2) | Only if M10 found a restart or an overload | 4 | 2 h 20 min | No failure of 20, `C2.1` never under 4.5 V, no bad start | 220 uF, or a soft start |
| [33 ohm in six lines](prototype-test-models.md#trial-33-ohm-in-the-six-colour-lines) | Only if `U5.11` passed 0.8 V in M7, or pixels stay wrong at 10 MHz after all of M8 | 5 | 3 h | `U5.11` under 0.8 V, or no wrong pixels any more. **It can cost the board** | Output resistors on the next board |

[Weak supplies](prototype-test-models.md#weak-supplies), [memory and D2](prototype-test-models.md#questions-for-the-clocks-own-firmware) wait for the clock's own firmware.
Some things [a home workshop cannot measure](prototype-test-models.md#what-a-home-workshop-cannot-measure), static discharge for one. **Do not use a gas lighter:** it can damage the board and proves nothing.

## 4. Test firmware

Commands, messages and "it stays dark": [`firmware/board-test/`](../firmware/board-test/README.md). What it must do:

- Start dark. OE (`TP4`) is high before anything else starts, and also after a crash or a restart.
- Refuse white over 1.0 A until the serial command "allow". Go dark if GPIO9, averaged over 0.1 s, passes 1.15 A without "allow" or 2.3 A with it, or if the main loop hangs (watchdog).
- Commands and readings on the serial line (`TP8`, `TP9`, ground `TP10`, 115,200 baud). The USER button steps through the modes. One log line per second.
- Start values: 10 MHz, `clkphase` false, drive strength 1, 200 pictures per second (60, 200 or 500 by command).

T0 dark. T1 black picture. T2 white at a set current (use the measured value: it stops up to one step below). T3 black and white, 0.5 s each, at the brightness of T2. T4 radio at full power. T5 as T2, with Wi-Fi traffic. T6 checkerboard, 0.5 A at most.
T7 six lines at 1 MHz, panel dark. T8 light sensor, black or white at 1.5 A. T9 Wi-Fi signal, black or white at 0.5 A. [All details](prototype-test-models.md#test-firmware).

## 5. Results

`validate.py --compare` shows all boards side by side. Then fill in, and give it to the owner. **Near a limit write "too close", not yes or no:** M3, M7, M8, M13 and M14 say where that begins.
No reading decides J5 (bright enough), the buzzer (wakes somebody) and D2: they are the owner's judgement.

**Decided after M4 on two boards:** cap ______ A (0.5 A without the rule for the firmware), the 14 of that rule ______, supply and cable ______ (over 4.6 V at this cap; price ______), J5 yes / no. Slots: yes (must)

**Decided after evening 9:** `clkphase` ______ drive ______ clock ______ MHz, refresh 200 / 500, soft start yes / no, reset chip yes / no, buzzer yes / no, pitch ______ Hz, longest tone ______ s, motion sensor yes / no, `tap` ______, HASL / ENIG

**Decided after the trials** (a trial that was not needed: no change): +5V on GPIO9 yes / no, C2 ______ uF, 33 ohm yes / no, fast test for a batch yes / no

**Open until the clock's own firmware has run for two weeks:** D2 yes / no, module N8R2 yes / no

## 6. Shopping list

### Tools

[Tools](prototype-test-models.md#tools), have them before the boards arrive: two multimeters, a scope with two probes, load resistors, a USB-C socket board, a serial adapter with 1 kohm in both data wires, thermocouples.

| Supply | What it claims | Cable |
|---|---|---|
| A | 5.1 V, 3 A | Fixed, 1.5 m, 18 AWG |
| B | 5.0 V, 3 A | Fixed, about 1 m, gauge not stated (20 to 24 AWG assumed) |
| C | 5 V, 2 A, USB-A with a fast-charge mode of 9 V | USB-A to C, 1.2 m, gauge not stated (22 to 26 AWG assumed) |

### Loose parts and spares

[Loose parts and spares](prototype-test-models.md#loose-parts-and-spares), order them **on the same day as the boards**: J4, screws, spacers and cables are not on the boards that JLCPCB delivers.
