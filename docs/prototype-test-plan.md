# Test plan for the first five boards

What to measure on the first boards at home, in which order, and what each result decides. The basic checks of every net are in
[`panel-verification.md`](../panel-verification.md#bring-up); this plan starts from there and says so where it needs them. Before the board is ordered, measure the panel: [panel day](panel-day.md).

Nothing about this board has been measured yet. All expected numbers are **calculated**, unless they say "assumed", "data sheet" or "our choice": supplies and noise
with a circuit simulator and the chip makers' data, heat with a model of the copper and of the air in an assumed case. A result outside the range is not a failed test: it
shows which model is wrong. Then tell the owner, and correct the model before the next board.

**The three results that matter most:** which supply and cable we ship (M1 to M3), how much current the firmware may allow (M2 to M4), and whether
the case needs slots (M4, M5).

**How to read a probe point:** `U5.8` is pin 8 of part U5. `TP1` is a test pad. Red lead or probe tip on the first point, black lead or ground clip on "ground".
All points are on the side with the parts, and the board can stay on the panel. J4's pins stick out on that side too.

### Where the test pads are

**The board prints names, not TP numbers.** Places are in mm from the left and from the top edge of the board (not of the antenna), parts toward you, antenna up. The guided test counts in the same way.
`panel-verification.md` counts from the corner of the panel: its x is 4.0 less, its y 2.5 more. [`renders/ibom.html`](../renders/ibom.html) shows every pad.

| Point | Printed | From left, top | Point | Printed | From left, top |
|---|---|---|---|---|---|
| `TP1` | +5V (beside "BENCH 5V IN") | 22, 56 | `TP15` | IO9 | 24, 26 |
| `TP2` | 3V3 SENSE ONLY | 58, 74 | `TP16` | VBUS | 9, 68 |
| `TP3` | GND (beside TP1) | 18, 56 | `TP17` | +5V PANEL | 48, 64 |
| `TP4` | OE | 60, 22 | `C1.1` | - (left pad, VBUS) | 12, 68 |
| `TP8` | TX | 64, 5 | `C1.2` | - (right pad, **ground**) | 14, 68 |
| `TP9` | RX | 65, 7 | `C2.1` | - (left pad, +5V) | 24, 51 |
| `TP10` | GND (beside RX) | 68, 7 | `C2.2` | - (right pad, **ground**) | 29, 51 |
| `TP12` | EN | 13, 11 |  | |  |
| `TP13` | IO0 | 85, 14 |  | |  |

**Never put 5 V on `TP2`** ("3V3 SENSE ONLY"): it destroys the module, also through the 10 ohm resistor.

**A program leads you through all of this for each board**, asks for one reading at a time and writes the report: [the guided test](../firmware/board-test/guided-test.md).

## Tools

- **Two multimeters.** One with a 10 A range: it stays in the + lead in M2. The other with a 200 mV range, a capacitance range (to 10 mF if possible) and a K-type thermocouple.
- Small clips, or thin wire to solder on: many steps need more than two hands. M3 and M10 need probes that hold by themselves.
- Oscilloscope, 100 MHz (assumed), two x10 probes with **ground springs**. Two or three more thermocouples. A thermal camera helps, but is not needed.
- USB-C **socket** on a small board, with 5.1 kohm from CC1 and from CC2 to ground. Without these two resistors, a USB-C supply gives nothing.
- Resistors: five of 10 ohm / 10 W, and two of 15 ohm / 10 W. They get too hot to touch: put them on a tile. For step 7e: two of 1 kohm, one of 1.5 kohm, and jumper wires that fit the panel's pins.
- **Two** crossed J2 cables (C49384153): one to use, one to cut. Four M3 screws and four spacers of 0.5 mm, not metal (step 7b). A 3.3 V serial adapter (its supply wire stays off) with **1 kohm in its TX and in its RX wire**.
- For M10: a relay for 3 A or more, or a P-channel MOSFET with a resistor from gate to source, switched by a development board.
- A USB adapter without data wires, for supply C.
- The parts below: J4, spacers, cables and spares.

| Supply | What it claims | Cable |
|---|---|---|
| A | 5.1 V, 3 A | Fixed, 1.5 m, 18 AWG |
| B | 5.0 V, 3 A | Fixed, about 1 m, gauge not stated (20 to 24 AWG assumed) |
| C | 5 V, 2 A, USB-A with a fast-charge mode of 9 V | USB-A to C, 1.2 m, gauge not stated (22 to 26 AWG assumed) |

### Loose parts and spares

**The one list of what JLCPCB does not deliver on the boards.** Order it together with the boards, not before. Part numbers are those of [`BOM.md`](../BOM.md).
How many spares is not decided: one of each is enough for one repair (our proposal). LCSC sells small parts only in larger packs.

| What | LCSC number | How many | For |
|---|---|---|---|
| J4, socket 2 x 8 | C30734 | 5, one per board | You solder it (step 7b). **Another socket if the frame is deeper than 9.0**: [panel fit](../panel-verification.md#panel-fit) |
| J2 cable, crossed | C49384153 | 2, less those you have from panel day | One to use, one to cut (M2) |
| M3 screws, and spacers of 0.5 mm, not metal | - | 4 of each per board on a panel | Step 7b. Screw length: [panel fit](../panel-verification.md#panel-fit) |
| STEMMA QT cable | - | 1 | J5 |
| Red LEDs, and resistors of 1 kohm, all with legs | - | 2 and 3 | Lamp cable and planted faults: [trial of a fast test](#trial-of-a-fast-test-for-a-later-batch) |
| Resistors 0805 of 10, 22, 33 and 47 ohm | - | 1 of each | R17 (M7) |
| F1, D1, D5 or D6, U1 | C136349, C193402, C19224, C7519 | Spares | Blown fuse, shorted clamp |
| J1, U2, U3 | C165948, C460314, C2913204 | Spares | Socket, regulator, module |
| U4 or U5 | C5979 | Spare | Also for a test on the bench, with a SOIC-20 wide breakout board |
| U8, U9 | C1850416, C189624 | Spares | Silent sensor |
| BZ1, Q1, D7 | C49246948, C2150, C81598 | Spares | Silent buzzer |
| C2, D2 to D4, U7 | C5246507, C22461793, C84256, C2059691 | Spares | Part that was turned |
| 10 uF, 1206 | C13585 | 2 | Across C7 (M9) and C16 (M14) |
| Thin insulated wire, 30 AWG, rated at least 5 V | - | 1 m | U1 jumpers and signal repairs |
| Straight male pin header, 2 x 8, 2.54 mm pitch, rated at least 5 V and 1 A per pin | - | 1 | Bench wiring in the J4 holes |
| Optional 0 ohm jumper, 1206, 70 A | C2988666 | 1 only for the bypass | R18 bypass disables current measurement |
| R18 | C188070 | Spare | Open current shunt |
| 10 kohm and 100 nF, 0805 | C17414, C49678 | 1 and 2 | On top of R5; across pins 19 and 20 of U4 and U5 |
| 33 ohm, 0603 | - | 6 | Noise, the last way out: [trial on board 5](#trial-33-ohm-in-the-six-colour-lines) |
| 5.1 kohm 1 %, 0805 | C27834 | 1 | [Trial of +5V on GPIO9](#trial-5v-on-gpio9), board 3. The 10 kohm is R19 itself |
| 220 uF, 6.3 V or more, polymer | - | 1 | [Trial of a smaller C2](#trial-smaller-c2), board 4 |
| Reset chip TLV803S, electrolytic 47 uF, 3.3 V module | - | 1 of each | Chip does not start; U2 not stable or dead |

What each spare repairs: [prototype repairs](prototype-repairs.md).

## Five rules that protect the board

1. **Only one 5 V source at a time.** Never feed `TP1` with a USB cable in J1. Never feed `TP2`.
2. **Power off before you plug or unplug J2 or J4.** Then wait until `TP1` is under 1 V: C2 holds its charge for some seconds. Never power the board with J4 on the panel and J2 unplugged.
3. **The scope's ground clip goes only on ground.** The clips of both probes are joined inside the scope, and to the mains earth.
4. **Supply C: only through the adapter without data wires.** With them, it could switch to 9 V, and the board does not survive that.
5. **Serial adapter: board power first, adapter last. Remove the adapter first, then the power.** An adapter on a board without power feeds +3V3 through a pin of U3, and
   from there +5V backwards through U2. With 1 kohm in both data wires that is 3.6 mA at most (calculated, Dec 30, 2026).

## 1. Before power

Do this on every board, with nothing plugged in. Wear a wrist strap. Number the five boards and photograph both sides.
**Measure the resistance table on all five boards before one of them gets power.** One board differs: that board has a fault. All differ in the same way: the design or this table is wrong, so stop.

1. Look at the direction of the 22 parts in the table ["Which way round"](../panel-verification.md#which-way-round-look-before-the-first-power). One turned part: do not switch on.
2. Look with a magnifier, in this order:
   - **C1 first, on each new board:** its two pads have very unequal copper (5.8 and 1.5 mm), so it is the likeliest part to stand up or sit crooked.
   - **The pins of J1:** bridges, dry joints, a part that sits askew. Outer pairs first (ground beside VBUS, gap 0.22 mm), then the thin contacts. Look also for solder in the slots of the four shell legs: JLCPCB does not say how it solders them. Only tacked: fill them with an iron.
   - **The vias near U3 and C6, on both sides:** part of the copper ring missing, because the hole is off its centre. Solder mask covers the vias, so you see only the worst cases.
   - **R18:** both ends soldered flat. A lifted end means no panel power or a wrong current reading. Then U7 beside it: bridges.
   - Solder bridges at U3, U4, U5 and U8.
   - **U9:** flat and straight. Its joints are under it, so only M14 shows if they are good.
   - **Small parts that no later step misses:** both ends of C2 to C10, C12 to C17, D1, D5, D6 and D7, the wide tab of U2, legs 2 and 5 of U1 (the middle ones), and the four feet of J1.
     Without one of them the board passes everything here, and is weaker against noise, heat, static discharge or a pull at the cable.
3. Measure these resistances. Subtract what the leads show when they touch. **First a known point:** `TP10` against `TP3`, both ground, under 0.5 ohm. A lead that touches nothing reads "open", and that looks like a good board.

| From | To | Expect | Stop if |
|---|---|---|---|
| `TP16` (VBUS_RAW) | `C1.2` | Climbs while C2 charges, then more than 1 kohm (our choice) | It stays below 100 ohm |
| `TP1` (+5V) | `TP3` | Same as `TP16`: F1 joins them | It stays below 100 ohm |
| `TP17` (+5V_PANEL) | `J2.2` | Same as `TP1` | It stays below 100 ohm |
| `TP2` (+3V3) | `D4.1` | Climbs. The end value is not known: compare the five boards | Below 50 ohm, or one board under half of the others. About 16 ohm: Q1 may be shorted, seen through the coil of BZ1 |
| `TP1` (+5V), red lead | `TP2` (+3V3), black lead | Climbs, then over 1 kohm (our choice; no board measured yet) | Below 100 ohm: U2 shorted through, or a bridge. No power: U3 would get nearly 5 V and stands 3.6 V. |
| `C1.1` | `TP1` | Under 0.2 ohm (F1: 35 mohm) | Over 1 ohm: F1 open, or its solder |
| `TP1` | `TP17` | Under 0.2 ohm (R18: 10 mohm) | Over 1 ohm |
| `R1.1` (CC1) | `R1.2` | 4.9 to 5.3 kohm | Outside 4.9 to 5.3 kohm |
| `R2.1` (CC2) | `R2.2` | 4.9 to 5.3 kohm | Outside 4.9 to 5.3 kohm |
| `TP4` (HUB_OE_MCU) | `TP2` | 10 kohm at most, not under 5 (R5; the chips can lower it) | Open: R5 is missing, and the panel would flash at start |
| `R17.1` | `R17.2` | Under 0.5 ohm | Open: no panel clock |
| `J4.1`, `J4.2`, `J4.3`, `J4.5`, `J4.6`, `J4.7`, `J4.9`, `J4.10`, `J4.11`, `J4.12`, `J4.13`, `J4.14`, `J4.15` | `J4.4` | Over 1 kohm each (our choice) | Under 100 ohm: a bridge |
| `U4.1` and `U5.1` (+5V), `U4.10` and `U5.10` (ground) | `U4.20`, `U5.20`, `U4.19`, `U5.19` | Under 0.5 ohm from leg to leg | Over 10 ohm: one of the two legs is loose |
| `U3.13` (USB D-) | `TP3` | Over 10 kohm (our choice) | 5.1 kohm is no stop: a bridge to CC1 in J1, only USB data suffers |
| `R21.1` (BUZZER) | `TP3` | 5 to 11 kohm (R22; the chips can lower it) | More is no stop: R22 is open, and the buzzer can hum at a start |
| `R21.1` | `R21.2` | 310 to 350 ohm (R21, 330 ohm) | More is no stop: R21 is open, and the buzzer stays silent |

   **From leg to leg:** touch the legs high up at the black body, not the pads, and do not press them down. A buffer with a loose supply, ground, direction or enable leg
   lives on stray current: it passes every test with power, and fails later, or drives 5 V into U3.

   **Then the meter on beep, two groups of neighbours that must not beep.** With power, each of these bridges does damage before another step finds it (calculated). First `J4.4` against `TP3`, both ground: it beeps.
   - **5 V beside a pin of U3:** `TP1` against `U5.2`, `U3.13` and `U3.14`. A bridge would lift +3V3 to 4.3 V, and the module stands 3.6 V.
   - **Two outputs of U4 or U5:** at the empty holes of J4 1-3, 3-5, 5-7, 7-9, 9-11, 11-13, then 2-6, 6-10, 10-12, 12-14, 14-15; `R12.1` against `R17.1`. They would push 85 mA against each other, more than twice what
     they stand. And `TP8` against `R22.1`: 0.2 A would flow in BZ1 all the time.

   **Capacitance, a trial on board 1:** nobody knows if a meter is steady here, because the chips load the rails. A reading outside is no fault of the board alone: compare the boards, and look at the parts with the magnifier.
   - `TP1` against `TP3`: 540 to 850 uF (C2). Under 100 uF: C2 is loose. `TP2` against `D4.1`: 44 to 66 uF (C4, C8, C17, and about 12 uF inside U3). One board 5 uF or more under the others: one of the three is loose.

4. The panel alone, unplugged: diode test at its 5 V connector, red lead on its -, black lead on its +. Expect 0.3 to 0.8 V (assumed). Near 0 V: a short.
   **Stop if only the other direction gives this:** the polarity is not what the print says. This comes first because it also shows that the leads touch.
5. The panel alone, unplugged: resistance between + and - of its 5 V connector. Stop if it stays below 10 ohm. Then measure its **capacitance** there, and write it down:
   M10 needs it. Other chips on the panel disturb this reading, so take it as a rough value.
6. The crossed cable, both ends free. **Hold each plug with its latch toward you, openings up, and count from the left:** contact 1 goes to 4, 2 to 3, 3 to 2, and 4 to 1, and no other pair.
   With the two plugs held in different ways, a good cable looks wrong and a wrong one looks good.

## 2. First power

Do M1 first, so that you know the supplies.
**Only board 1 goes onto a panel with power until it has passed step 11.** Board 5 gets no power until then: it stays as a good one to compare with.

### Without the panel

| Step | Do | Expect | If not, switch off and |
|---|---|---|---|
| 1 | Supply A into the USB-C socket board. From its + through **one 10 ohm resistor** to `TP1`, and its - to `TP3`. J1 stays empty. Solder short wires to `TP1` and `TP3`, and join `TP12` (EN) to ground with a third: it holds RESET, and your hands are free. Look for a warm part now, while the resistor lets at most 0.5 A into a short | 40 to 100 mV across the resistor (4 to 10 mA). D3 and D4 lit | **Over 200 mV (20 mA):** look for a short or a turned part. Do not wait for it to get better. **D4 dark:** go to step 2 first. With 3.25 to 3.35 V there it is R15 or D4, not U2 |
| 2 | RESET still held: `TP2` against `D4.1` | 3.25 to 3.35 V | **Over 3.4 V:** U2 is the wrong part or turned. Under 3.2 V: short on +3V3 |
| 2b | RESET still held, J1 still empty, all against `TP3`. First `TP1`: 4.75 to 5.35 V. Then `R1.1` and `R2.1`; `U3.14` and `U3.13`; `TP12`; `TP4` and `TP13` | Under 0.1 V; under 3.6 V; 0 V; 3.3 V | **More at `R1.1`, `R2.1`, `U3.14` or `U3.13`:** a bridge to 5 V. **Do not plug in a computer.** Never measure the data wires at U1: its 5 V pin is 0.35 mm beside them |
| 3 | Unplug all, and take the wires off. Supply A into J1. `TP16` against `C1.2` | 4.75 to 5.35 V | **Over 5.5 V, or a part gets too hot to touch.** 0 V: CC1 or CC2, see step 4 |
| 4 | `R1.1` against `R1.2`, `R2.1` against `R2.2` | One of the two: 1.3 to 2.0 V (says "3 A"). The other near 0 V | Both 0 V: solder of J1 |
| 4b | Unplug supply A, turn the plug over, plug it in again | D3 and D4 light again | Dark: R1, R2, or pin A5 or B5 of J1. The clock would run with the plug one way round only |
| 5 | First `C1.1` against `TP3`: as step 3. Then `C1.1` against `TP1` | Under 10 mV | **Over 30 mV:** more than 0.6 A flows without a panel |
| 5b | `TP1` against `TP3` and `TP17` against `J2.2`; `TP12`; `TP13` with BOOT held | As step 3; 3.3 V; 0 V | F1 or R18; the pull-ups or the buttons |
| 6 | Unplug the supply. Hold BOOT, plug in the computer, release BOOT, load the test firmware, press RESET. Mode T0 | Serial text on `TP8`, 115,200 baud | No USB device: see ["Programming"](../panel-verification.md#programming) |
| 6b | Turn the plug at J1 over, plug the computer in again | The computer finds the USB port again | A6, A7, B6 or B7 of J1. Only loading suffers |
| 6c | J6 and J4 empty, mode T0: command `joints`. The chip feels its own lines with its weak pull resistors, in about 10 ms | "Joints good" | It names the pin: a loose pull resistor (R4, R6, R7, R8, R13), or a bridge between two pins of U3. **It does not judge** USB, GPIO9, R22, or a loose pin of a panel line (step 10b does). **R4, R8 and R13 together:** the chip, not three loose resistors. Its own ones are 45 kohm (typical, no limits given), and under 30 kohm a good board reads bad |
| 7 | `TP4` against `U4.10`, then `J4.15` against `J4.16` | 3.3 V, then about 5 V | **Do not fit the panel:** it would light up without a current limit |
| 7b | Power off. **Solder J4 in its place:** plug the loose socket onto the panel (no power, no cable), screw the board on with four M3 screws and its four 0.5 mm spacers, solder from the side with the parts. **No metal washer, not the panel's own magnetic screws, no screw longer than the thread is deep plus 1 mm:** a washer reaches +5V copper, a long screw presses into the LED board. Take the board off, look for bridges. First `J4.4` against `TP3`, both ground: under 0.5 ohm. Then repeat the J4 row of section 1. Then the same 13 pins against `TP1` | Over 1 kohm each (our choice) | A bridge: clean it before any power |
| 7b2 | Still no power. Meter on beep: first `J4.4` against `TP3`, it beeps. Then neighbours at J4: 1-3, 3-5, 5-7, 7-9, 9-11, 11-13, 13-15, then 10-12, 12-14, then 1-2, 5-6, 9-10, 11-12, 13-14 | No beep | A bridge: clean it before any power, or two outputs push against each other |
| 7c | Power on, board still off the panel: `J4.15` against `J4.16` again, now at the soldered pin | About 5 V, as in step 7 | As step 7: the joint of pin 15 |

Now do the first half of M2, with resistors instead of the panel.

### With the panel

| Step | Do | Expect | If not, switch off and |
|---|---|---|---|
| 7d | The panel alone, its data header free. Supply A through **one 10 ohm resistor** to its 5 V connector, + to the +5V print, for 1 minute | Light is allowed. No hot part | **A hot part:** do not use this panel |
| 7e | **Only if the panel's input buffer is an `MW245BC`, unknown, or has no readable mark** ([table](../hub75-timing.md#panel-limit)): does its CLK input switch at a TTL level? See below | First about 5 V, then under 1 V: CMOS, R17 stays 0 ohm | **Second reading over 4 V: TTL.** 47 ohm in R17, by hand, before the board goes on the panel |
| 8 | Board still **off** the panel. **Without power, push the cable into the panel, mark the outer wire on the side of the +5V print, pull it out.** Then the cable on J2 only, power on. At the free end: red lead on the marked wire, black at the other end of the plug | About 5 V, plus on the marked wire. Do not hold the plug beside the print: that is its mirror image | **Minus sign: stop.** The cable is the wrong kind, and it would destroy the panel. Power off again |
| 8b | Power off, `TP1` under 1 V, the cable stays in J2. Meter on beep at the free end: the two contacts of the marked half against each other, then the two of the other half | Both beep: each half is one net on the board | No beep: a joint of J2 is loose. The other contact would carry 2.1 A alone, and it is made for 1.5 A |
| 9 | Power off. Board onto the panel, then the cable, over the side with the parts. Supply A, mode T0 | Panel dark. **One weak flash in the moment of plugging in is normal** (see below). GPIO9 reads under 0.3 A (our choice) | **Light that stays, a second flash, a flash when you press RESET, or more than 0.5 A:** check R5 and `TP4` |
| 10 | Mode T1, black | Dark, under 0.5 A (our choice; the idle current is not known) | **Lit rows:** wrong driver setting or pin map |
| 10b | T2 at 0.2 A in red, in green and in blue. Then `t6 lines` (0.5 A at most) | Each colour fills the panel. All boxes and stripes are where [the picture](../firmware/board-test/README.md#commands) has them | **A colour or a stripe missing or at a wrong place:** that line is open, joined or swapped at J4, U4 or U5 |
| 11 | Mode T2, white, 0.5 A for 5 minutes. Feel J2, F1 and U2 for a short moment | Even white. `TP1` against `TP3` over 4.8 V with supply A | **Smell, a part too hot to touch, or `TP1` under 4.5 V** |
| 12 | T2 at 1.0 A, then type "allow" and 1.5 A, 5 minutes each. Type "allow" again after each restart. Go to 2.1 A only after M2 | `TP1` over 4.75 V, then over 4.65 V, with supply A | **`TP1` under 4.5 V, or a restart:** go back one step, then do M3 |

**Step 7e, the panel's CLK input.** Calculated, never tried. The clock board is not connected. The panel stays alone on supply A, now without the 10 ohm resistor: step 7d showed no hot part. Change wires only without power.

- **Places:** back toward you, white arrows up. **Left** header, counted from the top: in its left row the 7th pin is CLK and the 8th is OE; in its right row the 2nd, 4th and 8th are ground. The right header has the same order.
  First check these grounds with the beeper on **both** headers. Found elsewhere: that header is turned, count from its other end.
- **Known point first:** left header, OE through 1 kohm to +5V (keeps the panel dark), CLK through 1 kohm to +5V and through 1.5 kohm to ground: 3.0 V. Power on. CLK of the **right** header against ground: about 5 V with both kinds of input.
  About 3 V: the panel does not buffer CLK. Go by its LED driver and leave out the rest. About 0 V: a wire is off.
- **Then swap the two resistors at CLK:** 2.0 V. The same place: under 1 V is CMOS, over 4 V is TTL. Between: not decided, tell the owner.
- It assumes that the panel sends CLK on to its right header through a buffer of the same type. That is usual, but not checked.

**The flash at step 9** (calculated, Dec 30, 2026): OE follows +3V3 through R5, and U2 charges +3V3 a little later than +5V rises (its current limit is a typical curve, AP2114 data
sheet, p. 20). Until +3V3 passes 2.0 V, a random row can light: 0.4 ms at most if +5V rises in 0.2 ms, 0.2 ms at 0.9 ms, nothing from 3.8 ms on. RESET does not switch +3V3 off, so there
the panel must stay fully dark. If you are not sure, measure `J4.15` in M10.

**Something is broken?** Test and smallest repair for each fault: [prototype repairs](prototype-repairs.md).

## 3. The measurements that decide something

Order: what they decide, most important first. **M5 and M1 need no board**, so they can be done before the boards arrive.
Do M7 before M8, because its result sets the drive strength.

| | Question | Decides | Boards |
|---|---|---|---|
| M1 | Does the supply alone hold its voltage? | Which supplies may be used | none |
| M2 | What does the panel really draw, and does GPIO9 tell the truth? | Current cap | first half all, rest one |
| M3 | How deep does +5V fall when the panel turns white? | Supply, cable and cap | one |
| M4 | How hot do U2, U3, F1, J1 and the air get? | Slots in the case, cap, J5 in production | one, then a second |
| M5 | Does the box cool as calculated? | Slots in the case | none |
| M6 | Does the clock rise while the data stand still? | Firmware `clkphase` | one |
| M7 | How much noise do six switching lines make? | Drive strength, output resistors on the next board | two |
| M8 | 10, 16 or 20 MHz? | Clock speed, type of buffer | all |
| M9 | Does +3V3 stay up while the radio sends? | Capacitors at U2 and U3 | one |
| M10 | Does plugging in overload anything, and does the chip always start? | Soft start and a reset chip on the next board; which supply | one |
| M11 | Does the light sensor read right, and does our own light disturb it? | Firmware: brightness, D2 off while reading | all |
| M12 | What do panel and case cost the Wi-Fi? | Metal, paint and cables near the antenna | one |
| M13 | Is the buzzer loud enough, and does it stay cool? | Opening in the case, tone, longest steady current; buzzer in production | all |
| M14 | Does the motion sensor feel a tap on the case, and only that? | Threshold for a tap, solder on HASL; sensor in production | all |

The [trial of a fast test](#trial-of-a-fast-test-for-a-later-batch) needs all five boards as ordered. Three [trials change a board](#trials-that-change-a-board), and two questions wait for
[the clock's own firmware](#questions-for-the-clocks-own-firmware). All of them come last, in this order.

### M1. The supply alone under load

- **Probe:** on the socket board, at + and -, meter on 20 V DC. Load: 10 ohm resistors side by side, 0.5 A each. No board, no firmware.
- **Do:** no load, then 1 to 5 resistors (supply C: 4 at most). Then 1 hour with 4 resistors.

| Volts at | 0.5 A | 1.0 A | 1.5 A | 2.0 A | 2.5 A |
|---|---|---|---|---|---|
| A | 5.04 | 4.99 | 4.93 | 4.87 | 4.82 |
| B, thick to thin cable | 4.94 to 4.89 | 4.88 to 4.78 | 4.83 to 4.67 | 4.77 to 4.56 | 4.71 to 4.45 |
| C, thick to thin cable | 4.91 to 4.81 | 4.82 to 4.63 | 4.73 to 4.44 | 4.65 to 4.26 | not allowed |

- **Range:** the table counts the cable. The supply's own tolerance adds up to 5 % (0.25 V) either way.
- **Outside:** over 5.5 V at any time: never connect it to a board, and leave out its part of M3 and M10. Under 4.7 V at 2.5 A: too weak for the cap of 2.1 A; M3 shows what it is good for.
  More than 0.1 V drift in the hour, or a case too hot to hold: reject it (our choice).
- **Fast charging of C:** test it last, with the data wires connected, on an ESP32-S3 development board that you can afford to lose. Plug it in 10 times with a meter on its 5 V pin.
  Once over 5.5 V: supply C and all like it are out.

### M2. Panel current: average, peak and GPIO9

- **First half, board off the panel:** supply A in J1, never a computer. Cut the spare J2 cable, join its two + wires and its two - wires: one contact carries only 1.5 A. 10 ohm resistors from + to -, with the first meter (10 A range) in the + lead. 1, then 4 resistors: about 0.5 and 1.9 A.
  **The first meter stays in the + lead.** Take the second one for the voltages: without the first the current stops. Only one meter: power off, join the two ends where it was, power on, then measure.
  Mode T0. Read GPIO9 on the serial line, and `TP15` against `C3.2` (200 mV or 2 V DC). **Expect 0.5 V per ampere** (calculated, Dec 31, 2026):
  - `TP15` 0.19 to 0.31 V and 0.81 to 1.09 V. That is 0.44 to 0.56 A and 1.7 to 2.1 A, with the errors of U7 and R18 (root of the sum of squares).
  - GPIO9 0.16 to 0.34 V and 0.78 to 1.12 V: the test firmware uses the wide range of the ADC, which is good to 50 mV only (ESP32-S3 v2.2, p. 66). The correction below takes most of it away.

  Check: meter on `R18.1` and `R18.2`, 10 mV per ampere +/-1.2 %. Store offset and scale of each board in the firmware.
- **Hot, with radio:** repeat the 1.9 A reading with Wi-Fi sending (T4), and once more right after M4. Its data sheet promises the ADC's 10 mV only at 25 C with Wi-Fi off (ESP32-S3 v2.2, p. 66).
  Expect less than 0.04 A of change (calculated, Dec 30, 2026). **Outside:** average more readings; if it stays, set the cap lower by that amount.
- **Second half, panel on, mode T2:** the panel is dimmed by its OE line: in each short slot (6.4 us at 10 MHz) the LEDs are lit for a part of the time. So the **peak stays the same at every
  brightness**, and only the average changes. Tip 2 on `J4.15` (HUB_OE), ground on `J4.16`: the share of time that it is **low**, over a whole picture (5 ms per division), is the lit share.
  Peak = average / lit share.
- **See the peak itself:** tip 1 on `R19.1` (U7's output before its filter), ground clip on `TP3`. 0.5 V and 2 us per division, 20 MHz limit on. 0.5 V per ampere here too. This replaces a current probe.
  U7 needs about 3 us to follow (its bandwidth is 105 to 350 kHz, depending on the version, data sheet), so this works only when the lit share is over half. Below that, calculate the peak.

| White at | Average, `TP15` | Lit share | Peak |
|---|---|---|---|
| 1.0 A | 0.50 V | 26 to 38 % | 2.6 to 3.8 A, by calculation only |
| 2.1 A | 1.05 V | 55 to 81 % | 2.6 to 3.8 A, 1.3 to 1.9 V at `R19.1` |

- The peak is **assumed** (a panel of 2.3 to 3.3 A at full brightness). It is one of the least known numbers of all.
- The heat in the J2 cable follows the square root of average x peak: 2.3 to 2.8 A at the cap. Over 3.0 A, the rating of the cable: lower the cap.
- **Outside:** GPIO9 wrong by more than 0.13 A at 2 A after the correction: check R18, U7 and the ADC calibration, and use the meter on R18 until it is found.
  Peak over 4 A: the panel draws more than we assumed. Do M3 before you go on.

### M3. +5V while the panel turns white, with supplies A, B and C

- **Probes that hold by themselves:** clips, or short wires soldered on. A clip that slips off `C2.1` onto ground is a short.
- **Probe:** tip 1 on `C2.1`, ground on `C2.2` (5 mm away). Tip 2 on `TP16`, ground on `C1.2`. 1 V per division from 0 V or 0.2 V with offset; 1 ms per division; one shot, falling edge. 20 MHz limit on.
- **Firmware:** T2, then T3, white set to 1.0, 1.5 and 2.1 A (supply C: 1.0 and 1.2 A). Wi-Fi sending (T4), because it adds up to 0.35 A.

| Lowest +5V at `C2.1` | 1.0 A | 1.2 A | 1.5 A | 2.1 A |
|---|---|---|---|---|
| A | 4.83 to 4.87 | - | 4.73 to 4.78 | **4.61 to 4.68** |
| B, thin to thick cable | 4.57 to 4.76 | - | 4.41 to 4.68 | **4.22 to 4.57** |
| C, thin to thick cable | 4.35 to 4.68 | 4.25 to 4.63 | - | not allowed |

- `TP16` reads 0.07 to 0.09 V more than `C2.1` at 1.0 A, and 0.13 to 0.16 V more at 2.1 A. That is F1, with 50 mohm warm (assumed).
- **Range:** +0.05 V with a cold F1; 0.25 V either way for the supply itself. The low end of each range assumes light in long pulses of 0.5 ms; in the short slots of 6.4 us, C2 smooths the peaks, so expect the high end.
- **Limit: 4.5 V**, the data sheet minimum of U4 and U5 (they see up to 10 mV less than `C2.1`). Less is never a pass, also where the table expects it (B and C): it is a fault of the supply, not of the board. **Switch off below 4.0 V** (our choice).
- **Outside:** `TP16` is low too: the supply or its cable; use A, or a shorter and thicker cable. Only `C2.1` is low: F1 or its solder.
  Still low with A: lower the cap. **A larger C2 does not help:** 1000 uF gains 12 mV.
- **Ship** the cheapest safe supply that stays over 4.6 V at the final cap (0.1 V of reserve is our choice).

### Weak supplies

**This needs the clock's own firmware** with the [rule for weak supplies](../hub75-timing.md#weak-supply-the-rule-for-the-firmware). The test firmware has no such rule: after a restart it stays dark.
White at the cap for 10 minutes on each supply, after M3. Write down the restarts, the last level and `TP1`. All numbers are calculated (Dec 30, 2026) from assumed limits of the supplies.

| Supply | Without the rule | With the rule: restarts, then current and +5V | Fail |
|---|---|---|---|
| A and B | Runs. B: U4 and U5 under their 4.5 V | 0; 2.1 A; A 4.65 V, B 4.29 V | Any restart |
| USB-C 1.5 A, or a laptop's USB-C | Restarts for ever, 3.4 V or less | 1 to 3; 1.0 A; 4.60 V | Over 3 |
| Laptop USB-A, 0.5 or 0.9 A | Restarts for ever, 3.0 V or less | 1 to 3; 0.1 to 1.0 A; 3.4 to 4.9 V | Over 6 |
| C, without data wires | Restarts for ever, 3.7 V or less | 1 to 3; 1.0 A; 4.39 V | Over 3 |
| Old charger, 1 A | Restarts for ever, 3.1 V or less | 2 to 6; 0.4 A; 4.70 V | Over 6 |
| 2.4 A through 2 m of thin cable (28 AWG) | 3.4 V and a poor picture, or restarts for ever | 0 or 1; 2.1 A at 3.35 V, or 1.0 A at 3.71 V | Over 3, or a cable over 50 C (our choice) |
| A port that switches off until you unplug it | Dark after each start | 1 to 3 times unplugging; 1.0 A; 4.51 V | Over 3 |
| A charger that gets too hot (run 1 hour) | Restarts every 11 minutes | 3; 1.0 A; 4.60 V | Over 3 |

### M4. Temperatures at three loads

- **Probe:** thermocouples with polyimide tape at the wide tab of U2 (`U2.2`), on the metal can of U3, on the shell of J1, and on `F1.2`. **`F1.2` carries +5V: put tape under the thermocouple.**
  Two more hang free in the air: 10 mm behind the board, and beside F1. One on the panel's back.
  Thermal camera: only with the case open, and with matte tape on U2, U3 and F1, because bare metal reads far too cold. Take the picture within 10 s of opening.
- **Firmware:** T5, always from low to high load. Settled means: nothing moves by more than 1 C in 10 minutes. The stop table below counts in every run.
- **Open on the table:** 0.5, 1.5 and 2.1 A, each until it settles.
- **Closed box:** the panel's back should reach its stop at 70 C at about 1.2 A (0.8 to 1.6). So:
  1. 0.5 A, then 1.0 A, each until it settles. If a limit comes already here, stop: write down current, time and all temperatures, and tell the owner.
  2. 1.5 A **only until the first limit**, then dark at once. Write down the same. **Do not run 2.1 A in the closed box.**
  3. Calculate the rest for each point: the rise above the room at 0.5 and at 1.0 A, and a straight line through both, gives 1.5 and 2.1 A.
     In our model this line is at most 5 C wrong at 2.1 A (panel's back 5 too high, F1 3 too low).
- **Box with open slots:** the same order. Here the panel's back should reach 70 C at about 1.4 A (1.0 to 1.9).

| Closed box, room 25 C | 0.5 A | 1.0 A | 1.5 A, not reached | 2.1 A, not run |
|---|---|---|---|---|
| Air behind the board | **42** (39 to 48) | **51** (45 to 60) | **60** (52 to 71) | **71** (60 to 85) |
| Panel's back | 49 (44 to 56) | **65** (56 to 77) | 80 (68 to 95) | 96 (81 to 115) |
| U2, tab | 52 (47 to 58) | 64 (57 to 74) | 76 (67 to 89) | 91 (79 to 107) |
| U3, can | 51 (47 to 57) | 63 (56 to 72) | 75 (66 to 87) | 89 (78 to 105) |
| F1 | 46 (42 to 52) | 59 (52 to 69) | 74 (64 to 86) | 92 (80 to 108) |
| J1 | 46 (41 to 52) | 58 (51 to 67) | 71 (62 to 83) | **87** (75 to 102) |

| Middle values | 0.5 A | 1.0 A | 1.5 A | 2.1 A |
|---|---|---|---|---|
| Slots of 10 cm2 at bottom and top: air / panel's back / U2 / U3 / F1 / J1 | 33 / 45 / 46 / 45 / 40 / 40 | 36 / 59 / 54 / 53 / 49 / 48 | 38 / 72 / 62 / 60 / 59 / 56 | 41 / 85 / 72 / 70 / 73 / 67 |
| Open on the table, without the warmth of the panel: U2 / U3 / F1 / J1 | 34 / 34 / 28 / 28 | - | 38 / 38 / 35 / 32 | 41 / 42 / 43 / 37 |

- The ranges come from the unknown case. The heat model itself, compared with published measurements of other boards, was up to 30 % too low and 39 % too high in the rise above the air.
  The module is assumed to draw 0.10, 0.15 and 0.20 A on average. The air was calculated for slightly more heat on the board, so it is somewhat too warm.
- **The hot case is the problem, not U2.** The panel heats the board, not the other way round.
- **Stop at the first of these:**

| Where | Stop at | Why |
|---|---|---|
| Panel's back | 70 C | Our choice; look up the panel's own limit |
| J1, metal shell | 80 C | Highest working temperature of its maker |
| Air beside U3 | 80 C | Module: 85 C of air. The light sensor and D2 have the same limit |
| Air beside F1 | 64 C | F1 carries less current when it is hot: [F1 table](design-decisions.md#circuit) |
| U2, tab | 110 C | The chip is then at most 127 C (1.10 W, about 15 C per W from tab to chip, from makers of the same package). Limit 150 C |
| A box of PLA | 50 C | It goes soft near 60 C |

- **A stop is a result, not a fault.** No limit is raised to finish a table.
- **Outside:** hotter than the range at 0.5 A: do not go on; repeat M5. Within or above it at 1.5 A, reached or calculated: slots at bottom and top, or a lower cap for long full-white pictures.
  Cooler than the range: the case may stay closed; repeat on a second board first.
- Check F1 by its voltage too: `C1.1` against `TP1`, 200 mV range, 22 to 37 mV at 0.5 A, 82 to 117 mV at 2.1 A.
- **Chip sensor, corrected once per board,** before its first heat test: the board off the panel and without power for at least 1 hour, in a room of 20 to 28 C, a thermometer beside it.
  Switch on, mode T0, and take the mean of `chip=` in the first 10 lines. Correction = room + 1 - mean. The 1 C is what the chip warms itself at once (calculated). Write it down and add it to every later reading.
- **Panel's back minus corrected chip reading,** at every settled point, for the proposed [rule for the firmware](heat-tool.md#a-rule-for-the-firmware). `chip=` stands in each line of the test firmware: take the mean of 60.
  Expect with T5 (calculated): box with open slots -1 C at 0.5 A, +6 (4 to 8) at 1.0 A, +13 (9 to 16) at 1.5 A. Closed box -3 at 0.5 A, +3 (1 to 5) at 1.0 A. Open on the table -3 at 0.5 A, +8 (5 to 11) at 1.5 A, +13 (9 to 18) at 2.1 A.
  Repeat one point with T2, without Wi-Fi: about 3 C more, because the chip is cooler.
  **It must stay under 14 x A:** 7 C at 0.5 A, 14 C at 1.0 A, 21 C at 1.5 A, 29 C at 2.1 A. Larger: the rule would let the panel's back over 70 C.
  Then set its 14 higher, so that the line lies at least 4 C above every point. If white gets too dark that way: a temperature sensor on the panel's back, plugged into J5. One on our board does not help, because the panel is the hot part.
- **Decides J5 in production:** white bright enough with a line that lies above every point: J5 is not fitted. Too dark: J5 stays, for that sensor.

### M5. The empty box with two heaters

- **Build:** the printed box with 10 cm2 of slots in the bottom and in the top, closed with tape. Two matte plates, one the size of the panel (160 x 80) and one of the board (100 x 75), at their places, 11 mm apart.
  **On the back of the panel plate a ring of plastic like the panel's frame:** 160 x 80 outside, 141 x 52 opening, about 10.5 high, so that it ends 0.5 mm before the board plate. It stops the air between the plates at the top and bottom.
  Panel plate: 10, 10 and 15 ohm side by side, 6.7 W at 5.0 V. Board plate: 15 ohm, 1.7 W. Spread them over the plate. Measure the voltage: watts = volts x volts / ohms.
- **Probe:** a thermocouple in the middle of each plate, on the side of the gap between them. Wait until the drift is under 0.2 C in 10 minutes. No firmware.
- **Expect at 25 C:** slots closed: panel plate 80 C (73 to 89), board plate 74 C (68 to 82). Slots open: 72 C (67 to 82) and 60 C (57 to 70). Without the ring it would be 65 and 54 C.
- **Outside:** correct the model of the case before you print the final one. Slots gain less than 5 C on the board plate: something blocks the air; change their place, not their size.
- Do not use PLA for this, and do not leave it alone.

### M6. The clock edge against the data

- **Probe:** tip 1 on `J4.13` (HUB_CLK), ground on `J4.16`. Tip 2 on `J4.1` (HUB_R1), ground on `J4.4`. Ground springs, 1 V per division, 10 ns per division, trigger on the rising edge of tip 1.
  First both tips on `J4.13`: note the difference between the probes and subtract it.
- **Firmware:** T6 at 10 MHz, `clkphase` = false, then true. Every pixel changes, so R1 changes in each clock cycle.
- **Expect:** false: R1 changes 50 ns +/-5 before and after the clock rises. True (the library's default): R1 changes within 5 ns of the rising edge.
  This was read in the source of the [display library](../hub75-timing.md#expected-firmware-settings); the panel is assumed to take data on the rising edge.
- **Decides:** the setting that puts the rising edge in the middle of steady data. **Outside:** neither does it: the library forces the setting for this panel chip; look at its `driver` setting.

### M7. Noise from six colour lines, drive strength 3, 2, 1 and 0

- **Probe:** tip 1 on `U5.11` (LED data, held low), ground spring on `U5.10`, 9 mm away across the chip. The ground vias nearer to it are covered with paint.
  Then tip 1 on `U5.8` (clock input, held low), ground on `U5.10`, 2.5 mm away: lines fall, **two spikes**. The first comes when U3 switches, the second about 10 ns later, when U5 switches. Note them apart. Tip 2 on `J4.1`, ground on `J4.4`, is the trigger. 100 mV and 5 ns per division, **full** bandwidth.
- **Zero test first:** tip and ground both on `U5.10`, all lines switching. What you see now is the probe's own error. If it is over 0.1 V, shorten the ground.
- **Firmware:** T7. OE stays high, so the panel stays dark. Repeat for drive strength 3, 2, 1 and 0.

| Lowest and highest, on a 100 MHz scope (calculated, nothing measured) | Typical chip | Fast chip | In range |
|---|---|---|---|
| `U5.11`, lines fall, **any** drive strength | -0.44 / +0.31 V | -0.62 / +0.44 V | -0.80 to -0.24 / 0.17 to 0.56 V |
| `U5.11`, lines rise | -0.19 / +0.21 V | -0.55 / +0.42 V | -0.55 to -0.11 / 0.12 to 0.42 V |
| `U5.8`, first spike, drive 3 | 0.18 V | 0.23 V | 0.10 to 0.32 V |
| `U5.8`, first spike, drive 2 | 0.10 V | - | 0.06 to 0.18 V |
| `U5.8`, first spike, drive 1 | 0.05 V | 0.10 V | 0.03 to 0.10 V |
| `U5.8`, first spike, drive 0 | 0.03 V | - | 0.02 to 0.05 V |
| `U5.8`, second spike, drive 3 | 0.20 V | 0.19 V | 0.11 to 0.36 V |
| `U5.8`, second spike, drive 1 | 0.16 V | 0.11 V | 0.09 to 0.29 V |

- `U5.8`: the height, up or down, whichever is larger. **Only the first spike shrinks with the drive strength.** Read as one number, the noise barely falls (0.20 to 0.16 V).
- **Range:** the typical value divided or multiplied by 1.8, or up to the fast chip. By that much the model can be wrong, compared with published measurements of similar chips (calculated, Dec 30, 2026). Ohms per drive setting are assumed.
- **The real spikes are higher** (typical -0.74 / +0.53 V at `U5.11`): they last 1 ns, too short for 100 MHz. Compare with this table.
- **The worst case is not in T7:** it leaves out the row, LAT and the clock. So also T6 at drive 1, `clkphase` false: tip 1 on `J4.13`, ground on `J4.16`, 0.5 V per division, trigger on its falling edge. After that edge expect up to 1.3 V in truth, less on this scope (calculated).
  **Over 1.4 V:** 47 ohm in R17, by hand on this one board. Otherwise R17 stays 0 ohm, unless step 7e found a TTL input.
- **Decides:** the lowest drive strength that still passes M8. Expect 1.
- **Outside:** under 0.24 V at `U5.11`, after the zero test: the noise model is too pessimistic, and no measure is needed. Over 0.8 V: it is too optimistic; plan 33 ohm at each buffer output on the next board.
  The **first** spike at `U5.8` does not get smaller from 3 to 1: the noise does not come from U3's outputs; keep the strength that gives the best M8.

### M8. Clock speed and type of buffer

- **Probe:** as M6, then tip 2 on `J4.6` (HUB_G2), ground `J4.4`. R1 and the clock go through U5, but G2 goes through U4: this shows the difference between the two chips.
- **Firmware:** T6 at 10, 16 and a **true** 20 MHz, with the settings from M6 and M7. With the plain library, "20 MHz" is 22.9 MHz, and good boards would fail:
  measure the clock at `J4.13` first. Then look at the picture for 10 minutes: count wrong pixels. Cold, and again warm after M4.

| Steady data before and after the rising edge | 10 MHz | 16 MHz | 20 MHz |
|---|---|---|---|
| R1, same chip as the clock (skew under 5 ns assumed) | 42 to 55 ns | 24 to 36 ns | 17 to 30 ns |
| G2, other chip, likely (9 ns skew) | 38 to 59 ns | 20 to 40 ns | 13 to 34 ns |
| G2, worst case (28 ns skew, slow edges) | 14 ns | **-4 ns: wrong pixels** | **-11 ns: wrong pixels** |

- Calculated, Dec 30, 2026, from the Nexperia data sheet (Rev. 6, p. 7 and 8), with the slope of the edges for a panel that switches at 0.7 x VCC: 2.6 ns likely, 7.7 ns worst.
  So read the time from where the data line has passed 0.7 x VCC (rising) or 0.3 x VCC (falling), to where the clock passes the same level.
- **Edge time:** 10 to 90 % at `J4.13` and `J4.6`, ground as above. Expect about 5 ns, 15 ns at most (p. 7); a 100 MHz scope shows about 6 for 5.
  Over 15 ns: look for a wrong part or a short on that line, and stay at 10 MHz.
- **The panel's inputs:** read the marks on its input and driver chips. [This table](../hub75-timing.md#panel-limit) says what to do for each. Setup and hold are 5 ns in most of their sheets, as assumed below; another chip: look it up and correct the 5 ns.

- Delay of the buffer: tip 1 on `U5.8`, ground `U5.10`; tip 2 on `J4.13`, ground `J4.16`. About 12 ns, 28 ns at most (data sheet). Repeat with `U4.8` (G2 input, ground `U4.10`) and `J4.6`: the difference between the two chips is what counts, about 9 ns or less is likely. Cold, and warm after M4.
- **The same refresh rate at every clock:** ask for 200 pictures per second (the start value) in all of M8. The library then gives 287, 240 and 300 at 10, 16 and 20 MHz.
  With its own 60 it would give 76, 61 and 77: flicker would then say nothing about the clock.
- **Flicker, 200 against 500:** 10 MHz, white at 1.0 A, bright room, 1 m away, look past the clock. Switch between 200 and 500 (287 and 514 real) 10 times in a random order; the person says which one it is.
  9 of 10 right, or flicker at 200: 287 is not enough at 10 MHz. Tell the owner.
- **Whine, 1 minute:** 10 MHz, quiet room, ear 30 cm from the panel, the supply as far away as its cable allows. Black, evening (white at 0.5 A) and white at 1.0 A, each at 200 and 500 pictures per second.
  Row and picture rates (4.6 kHz and 287 Hz at 200) can be heard if a part of the panel or the board vibrates with them (calculated; not known if any does).
  **Decides** the refresh rate: take one that is silent, if it also passes the flicker test. A whine at both: listen at the panel, the board and the supply, try another supply, and tell the owner which one it is.
- **Smallest brightness in the dark:** 10 MHz, through the diffuser, dark room. T2 at the reading of T1 plus 0.1 A gives level 1 or 2; look after 10 minutes. Too bright, or pixels unequal at level 2: tell the owner.
  Below level 1 there are only darker colours, and at 200 pictures per second their lowest part is black there: values up to 30 of 255 (calculated; [other rates](../hub75-timing.md#expected-firmware-settings)). This firmware cannot show them. Expect about 5 cd/m2 for white at level 1 (1.6 to 9.6), if the panel has 900 cd/m2 and the diffuser passes 30 %. Both are assumed.
- These rates are calculated, Dec 30, 2026, from the data stream of the library (3.1.3), not measured.
- A clean picture at 16 MHz means about 19 ns more reserve at 10 MHz (half periods of 31 and 50 ns).
- **Pass:** at least 5 ns on both sides, and no wrong pixel. All five boards pass 20 MHz: keep the buffers. Only 10 MHz passes: limit the firmware to it.
  **A clean measurement at J4 does not prove the picture:** the panel's own buffers come after it ([how much](../hub75-timing.md#board-limit)). The count of wrong pixels decides.
  Wrong pixels at 10 MHz: first drive 1 and `clkphase` false. Then 47 ohm in R17, by hand on one board, if the noise at `J4.13` is the cause (M7: over 1.4 V). Then a clock below 10 MHz, if the time is the cause: [another build](../hub75-timing.md#expected-firmware-settings), this firmware has no command for it.
  **Not the SN74AHCT245:** on this board its fast edges can make a wrong clock edge even at drive 1 (calculated, Dec 30, 2026). Against flicker, raise the refresh rate, not the clock.
- Clock turns back between 1.5 and 3.5 V on its edge: 47 ohm in R17, by hand on one board.

### M9. +3V3 while the radio sends

- **Probe:** tip on `C7.1`, ground spring on `C7.2` (2 mm). DC with offset, or AC and the meter for the DC value; 50 mV and 20 us per division, trigger on the falling edge, 20 MHz limit on.
- **Firmware:** T4 with T2 at 1.5 A.
- **Expect:** 3.25 to 3.35 V at rest. A dip of about 30 mV, up to 130 mV in the worst case tried. Then at most a few swings at 20 to 75 kHz.
- **Outside:** ever below 3.0 V (module's minimum): 10 uF on top of C7, and measure again. Dip over 150 mV: the same. **Swings that do not die out:** U2 is not stable with C4 and C8.
  Solder a 47 to 100 uF electrolytic (not ceramic) across C4 as a trial, and tell the designer. Our model cannot prove that U2 is stable.

### M10. Plugging in

- **Probes that hold by themselves**, as in M3: you need both hands for the plug.
- **Probe:** tip 1 on `C1.1`, ground on `C1.2`. Tip 2 on `C2.1`, ground on `C2.2`. 1 V and 1 ms per division, one shot at 1 V rising. Panel fitted, mode T0. Do not touch the ground clips while you plug in.
- **Do:** supply A 5 times at J1, then a computer 5 times.
- **Expect:** both rise once, without a gap. +5V reaches 90 % after about 0.9 ms if the panel holds almost nothing, 2.4 ms if the panel holds 1000 uF, 3.8 ms with 2000 uF. Highest value 5.3 V, never over 5.5 V.
  A USB-C supply switches on by itself, more slowly than this: then all times are longer.
- The current cannot be seen without a current probe. **Next best:** the voltage between the two tips is the drop across F1, 35 mV per ampere. At the calculated peak of 21 A that is 0.75 V for about 0.1 ms.
- **Outside:** the supply restarts, or the computer reports an overload: soft start (eFuse) on the next board. Over 5.5 V: other supply.

**Does the chip always start?** Scope, no new firmware. Calculated, Dec 30, 2026, from the ESP32-S3 data sheet v2.2 (p. 30 and 65) and the values of R3 and C6.

- **Rise, for each supply:** tip 1 on `TP2` (+3V3), tip 2 on `TP12` (EN), ground on `TP3`. 1 V and 2 ms per division, one shot on tip 1. Plug in 5 times each at J1.
  Expect +3V3 from 0 to 3.3 V in under 3 ms, and EN passing 0.8 V 1 to 3.5 ms after +3V3 passes 2.8 V.
  **Outside:** the data sheet asks for 0.05 ms at least, and a rise of over 5 ms may miss that. Do not ship that supply without 20 good starts, and tell the owner: Espressif then advises a reset chip
  for 3.0 V on the next board ([hardware guide](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/schematic-checklist.html)).
- **Light at plug-in:** tip 1 on `TP17` (+5V_PANEL), tip 2 on `J4.15` (HUB_OE), ground on `TP3`. 1 V and 0.5 ms per division. Expect HUB_OE to follow +5V, at most 0.4 ms late.
  **Outside:** later than 1 ms (our choice), or low again afterwards: check R5, C4 and C8.
- **Short power gaps:** J1 empty, supply A through the socket board and the switch to `TP1` and `TP3`, mode T0. Switch off for 5, 10, 20, 50 and 200 ms and for 2 s, 10 times each. Probes as for the rise.
  Expect a normal start or no interruption every time. When +3V3 is gone, EN needs 10 to 18 ms to fall under its reset level, so short gaps may not reset the chip; C2 also bridges the first milliseconds.
  Write down the gap at `TP2`, not the one of the switch. **Outside, the chip hangs:** the test firmware has its brown-out reset at 2.84 V. Set the next level, 2.98 V, and repeat. If it still hangs, tell the owner: reset chip on the next board.

<a id="m11-the-two-light-sensors-side-by-side"></a>

### M11. The light sensor

- **Probe:** U8 has no test point: read lux from the firmware. A phone is not a lux meter; borrow one, or compare the boards with each other.
- **Firmware:** T8. D2 off. Nothing in J5. U8 under its shaft, or free. The same lamp at the same place for all boards.
- **No lux meter: skip these steps** (all but the covered sensor). Light that was set by U8 itself proves nothing.
- **Read U8** at about 0, 1, 10, 50, 100, 400 and 1,000 lx. Expect the lux of the meter, 30 % down to 40 % up (our choice). Covered: 0.5 lx at most (our choice).
- **I2C level at U8:** tip on `U8.4` (SDA), then `U8.1` (SCL), ground on `U8.3`, 0.1 V per division. Expect the low level under 0.05 V. U8 needs 0.4 V or less (Vishay data sheet rev. 1.8, p. 2);
  U3 promises only 0.34 V, so 0.06 V is left in the worst case (calculated, Dec 30, 2026). **Outside, over 0.2 V** (our choice): look for a bad ground at U8, or unplug the board at J5.
- **Then:** dark room, panel from black to 1.5 A, D2 off and on. U8 should not change by more than 1 lx (our choice). Repeat after M4, when the board is hot.
- **Decides:** how the firmware turns lux into brightness, and whether it must switch D2 off while it reads: D2 is 61 mm from the light spot, not the 65 mm that we wished for.
- **Outside:** no lux at all: U8 is turned, or R6 or R7.

### M12. Wi-Fi signal, bare board against closed clock

- **Set up:** an access point on channel 6 or 7 with a known 20 dBm (EIRP), 1 m away, same height, free line of sight, nothing metallic within 1 m. Mark 8 directions of 45 degrees on the table; 0 = the front (for the bare board: the side without parts) looks at the access point.
- **Do:** firmware T9. 50 readings in each direction. First the bare board, off the panel, on supply A. Then the closed clock at the same place, with all cables, panel white at 0.5 A.
- **Only the difference counts.** The absolute values depend on the access point: about -21 dBm (+/-6) at 1 m for both, and -35 dBm (+/-8) at 5 m.

| Closed clock minus bare board | Expected | Look for a cause |
|---|---|---|
| Mean of all 8 directions | -0.5 dB (+/-2) | More than 4 dB lower |
| Mean of the 3 front directions | -3 dB (+/-3) | More than 8 dB lower |
| Mean of the 3 back directions | +2 dB (+/-3) | - |

- Calculated, Dec 30, 2026. **Causes to look for:** metal, paint or a cable near the antenna, see the [rules for the case](enclosure-requirements.md#7-radio).
- **The same clock flat on a wall** (once the case has its keyholes): 50 readings with the front to the access point, then the back. Calculated, Dec 30, 2026, against the bare board, mean of all / front / back:
  plasterboard -0.8 / -2.3 / +0.3 dB, brick -2.5 / -3.7 / -1.4 dB (+/-1.5). More than 4 dB lower in the mean: look for steel in the wall behind the antenna.
- **Light on the wall, first case with its shaft** (firmware T8, D2 off, panel black; [why](enclosure-requirements.md#light-at-the-sensors-enc-q-4-and-enc-q-6)): hang the clock flat on a white wall, then on a dark one (a sheet of dark card, 1 x 1 m, will do), in the light of the room, about 100 lx or more.
  Hold a lux meter flat against the front, facing the room, and read U8 at the same time. **U8 shows at least 5 % of the meter on both walls** (our choice). Calculated, room and paint assumed: 18 to 24 % on white, 7 to 11 % on dark.
  **Outside:** matte white paint missing or thin in the shaft, the opening covered, or the shade not over U8.

### M13. The buzzer

- **Firmware:** a tone on GPIO2, 50 % of the time high, which ends by itself: command `tone`. It works in every mode, so it is not in the table of section 4. Never let GPIO2 stay high for more than 1 s (assumed): the coil then takes 0.2 A.
- **Probe:** `R22.1` (BUZZER), `Q1.3` (coil), ground on `R22.2`. A meter in the + lead of the supply for the current.
- **Silence:** after RESET and in download mode nothing is heard, and `R22.1` stays under 0.1 V (our choice).
- **First tone, board 1 only:** 1 s, with a x10 probe on `Q1.3`, one shot. After a pulse it jumps to about 4.1 V. **Over 6 V: D7 is open or turned, no more tones**, Q1 suffers.
  Boards 2 to 5 have no such step. There only the magnifier finds a loose D7, and the band shows its direction: the coil lies across D7, so no meter can test it on the board.
- **Tone of 2.7 kHz, 50 %:** the supply current rises by about 62 mA (50 to 82; calculated, the coil's inductance is derived from its data sheet). `Q1.3` falls under 0.3 V in each pulse (our choice).
- **Loudness:** 10 cm in front of the sound port, at least 85 dB at 3.6 V by the data sheet, so a little less here. A phone is good enough to compare. Then the closed case, from 1 m: it must wake somebody (our choice).
  **At 1 m the closed clock is at most 6 dB (assumed) quieter than the open board, on a shelf and on a wall:** same phone, same room, same distance.
  Try 2 to 4 kHz: the case can move the loudest pitch.
- **Long tone:** 10 minutes at 2.7 kHz, panel at 0.5 A, closed box: thermocouple on BZ1. Expect 7 C more than in silence. Stop at 80 C; its limit is 85 C.
- **Decides:** opening in the case, pitch, longest tone, and whether production gets the buzzer.
- **Outside:** no tone at all: Q1 or D7 turned, or a joint of BZ1, Q1 or R21. More than 100 mA: D7 turned, or the tone is too low.

### M14. The motion sensor

- **Firmware:** read U9 on I2C, count the pulses on GPIO1 (MOTION_INT): `g=`, `up=` and `taps=` in the line of each second, threshold with `tap`. It works in every mode, so it is not in the table of section 4.
- **Answer:** address 0x19, register 0x0F reads 0x44. On all five boards: this is the test of its hidden solder joints, together with the next line.
- **Position:** board flat, then standing, then on its side. Each time one axis shows 1 g (0.9 to 1.1; our choice) and the two others less than 0.1 g.
- **Tap:** 20 taps with a finger on the top, the sides and the back of the closed case. At least 18 are felt (our choice).
- **False taps:** 1 hour in silence, with the panel changing from black to white, music beside it, a door closed, a hand on the table. None (our choice).
- **Noisy readings at rest, or taps counted while Wi-Fi is sending:** solder 10 uF across C16 by hand and measure again. ST asks for 10 uF beside the 100 nF at VDD (LIS2DW12 data sheet, p. 25), but on our board the nearest one, C8, is about 36 mm away.
- **X-ray pictures:** ask JLCPCB for those of all five U9, with the order. Look for bridges, and for pads with little solder. Five good boards alone prove little: with 45 % bad joints, five good ones in a row still happen in 5 of 100 orders (calculated).
- **With the buzzer:** 10 tones. MOTION_INT may fire then: write down how often. The firmware ignores it while the buzzer sounds.
- **Decides:** threshold of the tap, and whether production gets the sensor. No answer on one board: solder at U9. No answer on all five: SA0, CS or the finish of the board.
  A bad joint of U9, on a board or in an X-ray picture: ask the owner about ENIG in place of HASL for production.

### Trial of a fast test for a later batch

The tests above take hours per board, too long for 20 boards or more. **Only after all five boards have passed them**, and before the trials that change a board. About 1.5 h of a person's time (estimated), plus 8 hours of waiting.

**The fast test,** about 130 s per board (assumed), J4 soldered, no serial adapter. The computer's USB-C port must give 1.5 A or more. Power off, and `TP1` under 1 V, before J2 or J4 is plugged.

1. **No power, magnifier, 20 s, 21 places.** 17 joints: the tab of U2; pins 1, 10, 19 and 20 of U4 and of U5; both ends of C2, C4, C6 and D7. 4 gaps without solder: `U1.4` to `U1.5`, `U1.5` to `U1.6`, `U5.1` to `U5.2`, `U4.1` to `TP4`.
2. **Off the panel, lamp cable in J2** (below): both LEDs light. Load; `info` shows U8 and U9; `joints`; D2 lights with `t8 led`; `tone`; USER steps the mode; RESET restarts.
3. **On the panel with its normal cable, USB plug turned over:** `t2 0.2`, then `t2 0.5` is clearly brighter; `t6 lines` as in [the picture](../firmware/board-test/README.md#commands).

**Lamp cable:** the plug half of the cable cut in M2, its wires apart again. One red LED with 1 kohm from contact 4 (+) to 1, one from 3 (+) to 2. A loose contact of J2 leaves one dark. On the panel it could hide: J4 carries ground too.

| Part | Do | Works if |
|---|---|---|
| Time | The fast test on all five boards, with a stopwatch | All five pass, no false alarm, the middle time is 150 s or less |
| Planted faults | A second person plants them unseen, one at a time, once nothing at all; the tester does step 2 without loading, and judges the drawings. Conditions below | All are found, and "nothing" is called good |
| Loading | One board, off the panel. Note what `info` shows, erase the chip (`esptool erase-flash`), plug in **without** BOOT, load, then set `board`, `cal` and `chip` again | The port appears, and loading takes 15 s or less (7 s calculated). If not: hold BOOT as before |
| Long run | After M4, one board open on the table, supply A, USER to T2 (0.5 A), 8 hours, somebody at home | Still lit: after any restart the board stays dark |

**Planted faults. Power off before each one goes in or out. None on the panel, no loading and no BOOT while one is in:** in download mode the chip drives some pins itself.

- **Joined pins:** the legs of a 1 kohm resistor in the holes `J6.6` and `J6.8`. In T0 both pins are inputs, and `joints` only pulls them or drives one low. It must name GPIO38 and GPIO39.
- **I2C held low:** 1 kohm from SDA (`J5.3`) to ground (`J5.1`), with the STEMMA QT cable. SDA is open drain, and the resistor allows 3.3 mA at most, also on a wrong wire. `info` must show no U8 and no U9; `joints` is then refused.
- **Loose contact:** pull one contact out of the plug of the lamp cable and put tape over it. The 1 kohm lets only some mA flow. One LED must stay dark.
- **Wrong picture, on paper:** six drawings of `t6 lines`, 5 s each, some with a box or stripe missing, doubled or exchanged. No tape on a pin of the panel's header: it can tear and stay in J4.

**Calculated:** in a model of the circuit this test finds 315 of 445 single loose joints and bridges, and none of the 283 serious ones is out of its reach. Of the rest, 52 cost only margin (one small capacitor, one clamp). **Assumed:** the seconds, and how well an eye finds a bad joint.

- **Decides:** all four work: the fast test is the one for a later batch, and no jig with needles is built. Time or planted faults fail: propose a plug that reads the panel lines back, in place of the eye. Either way, from 20 boards on: ask JLCPCB for a quote for its flying probe test. It measures small parts that this test cannot see.

### Trials that change a board

**Only after all five boards have finished everything above.** The times are a person's, and estimated. The guided test does not lead through these trials: do not run it on a changed board.

| Trial | When | Board | Time | Decides |
|---|---|---|---|---|
| +5V on GPIO9 | Always | 3 | 1.5 h, with putting it back | Two resistors that let the production board see a weak supply |
| Smaller C2 | Only if M10 found a restart or an overload | 4 | 2 h | 220 uF, or a soft start |
| 33 ohm in six lines | Only if M7 or M8 fail as written below | 5 | 3 h | Output resistors on the next board |

### Trial: +5V on GPIO9

Production has no current sensor, so GPIO9 is free there and could read +5V. **This board then has no current sensor, and the guard of the test firmware is gone:** GPIO9 stands at 1.69 V, and the firmware takes that for 3.4 A.

- **Allowed: T0, and T4 typed in T0, without a panel.** Load: only the 10 ohm resistors at J2. Supplies A and B, and C without data wires. The status line then shows wrong amperes; only `gpio9=` in mV counts.
- **Never a panel, and never `allow`.** Without `allow`, every mode that lights the panel goes dark within 1 ms. With `allow`, the current limit is blind below 3.4 V at +5V: white stays on until another check stops it at brightness step 8.
  Both come from running the firmware's rules on a computer, not on a board. Write "NO PANEL" on the board, and put tape over J4.

1. No power. Take off R19 and keep it. Solder 5.1 kohm from `TP15` to `TP3`, then the 10 kohm of R19 from `TP1` to `TP15`, with insulated wire. C13 stays.
2. `TP15` against `TP3`: 3.4 to 5.2 kohm (calculated). Higher: the 5.1 kohm is loose, and GPIO9 would get 5 V through 10 kohm. No power then.
3. Supply A in J1, then the serial adapter. T0. Meter at `TP15` against `TP3`: 0.338 x `TP1`, so 1.69 V at 5.0 V and 1.52 V at 4.5 V, 1.3 % either way with resistors of 1 % (calculated). Over 1.9 V: switch off.
4. Write down `TP1` on the meter and the mean of 10 `gpio9=`, divided by 338, in volts: supply A with 0 and 4 resistors, B with 0 and 4, C with 0 and 3. Once more with T4.
   Expect up to 0.2 V between the two: 0.07 V from the resistors, and 0.15 V from the ADC, which is good to 50 mV in the wide range of this firmware (ESP32-S3 v2.2, p. 66). In its range up to 1.6 V it is good to 10 mV.
5. No power. Take both resistors and the wires off, and put R19 back. **Before this board gets a panel again:** the first half of M2, 0.24 and 0.95 V at `TP15`. Only then take "NO PANEL" off.

- **Decides:** take the difference at supply A without load as the error of this board. All other points are then right to 0.05 V (our choice): propose the two resistors to the owner. Worse: GPIO9 stays open in production, as decided today.
- **It does not show that fewer restarts happen.** That needs a panel, and a clock firmware that reads +5V and limits the current without GPIO9. Then repeat the table of [weak supplies](#weak-supplies) with and without the divider.

### Trial: smaller C2

**Only if** in M10 a supply restarted or the computer reported an overload. It may save the soft start: no new part, only another value.

1. Board 4 as ordered: M10 with that supply or computer, 5 times. It must fail here too. If not, stop: board 1 is the odd one, look there.
2. No power, `TP1` under 1 V. Take C2 off with hot air. Solder 220 uF in its place, **plus on `C2.1`**: a polymer capacitor for 6.3 V or more. `TP1` against `TP3` as in the table of section 1.
3. The same 5 times. Then M3 with supply A at 2.1 A, and the short power gaps of M10, because C2 bridges them.

- **Decides:** no failure, `C2.1` never under 4.5 V, no bad start: propose 220 uF. It still fails: soft start (eFuse) on the next board.
  Its switch costs about 60 mV at 2.5 A (assumed), so `C2.1` in M3 needs that much more than 4.5 V. It passes at the plug but not in M3 or in the gaps: also soft start.
- Put the old value back with a new C2 (spare), or keep the board for tests only.

### Trial: 33 ohm in the six colour lines

**Only if** `U5.11` passed 0.8 V in M7, or pixels stayed wrong at 10 MHz after everything that M8 tries first. It can cost the board: tracks are cut, and one resistor stands 0.18 mm from the next pad.

1. Board 5 as ordered: `U5.11` in M7 at the chosen drive strength, and wrong pixels in T6 at 10 MHz for 10 minutes. The fault must show here too. If not, stop.
2. Fit the six resistors as in [proof 2 of the repairs](prototype-repairs.md#two-proofs), under a microscope. Before power, 32 to 35 ohm each: `J4.1` to `U5.18`, `J4.2` to `U4.11`, `J4.3` to `U5.17`, `J4.5` to `U5.16`, `J4.6` to `U4.12`, `J4.7` to `U5.15`. Then the beep test of step 7b2.
3. Repeat step 1 with the same probe, ground and settings, and M8 at 10 MHz: 5 ns before and after the edge must be left.

- **Decides:** `U5.11` under 0.8 V, or no wrong pixels any more: plan 33 ohm at the outputs of the next board. No clear change (less than a quarter, our choice): do not plan them, the noise comes another way.

### Questions for the clock's own firmware

They need no soldering, but a firmware that does not exist yet.

- **Memory, board 2, 10 minutes and a week of waiting.** The firmware logs once an hour the lowest free internal memory and the lowest free PSRAM since the start, with everything on: web page, pictures, encrypted connections.
  **Decides the module:** at least 50 kB and 512 kB left (our choice): the N8R2 stays. Less: save memory first. Then a module with more PSRAM fits the same pads, but those of 8 MB are rated only to 65 C (compare the air in M4).
- **D2, all boards, 10 minutes each.** After two weeks of use (our choice), ask each person: did the LED D2 tell you anything that the panel did not? D2 cannot be seen from the front.
  **Decides D2 in production:** no from everybody: propose to leave it off.

### What a home workshop cannot measure

| Wish | Needs | Next best |
|---|---|---|
| True height of the 1 ns spikes in M7 | 500 MHz scope, probe of 1 pF | The table for 100 MHz in M7, and the count of wrong pixels in M8 |
| Edge time of U3 (assumed 2 ns) | 500 MHz scope | On 100 MHz an edge at `U5.8` looks like 3 to 4 ns at drive 3 and like 5 ns at drive 0. Faster than 3 ns cannot be told apart |
| Current inside a row, and at plug-in | Current probe | `R19.1` in M2, the drop across F1 in M10 |
| Radio noise of the USB cable: about 3.6 uA near 100 MHz on a 1 m cable reaches the limit for homes (calculated) | Spectrum analyzer, 30 to 300 MHz, and the clip-on core of [`panel-verification.md`](../panel-verification.md#prototype-tests) | FM radio on a weak station, 3 m away, clock on and off at 10 and 20 MHz. If you hear it: a clip-on ferrite on the cable. This is a hint, not a pass |
| Static discharge | Discharge gun (IEC 61000-4-2) | None. **Do not use a gas lighter:** it can damage the board and proves nothing. Keep J6 empty and J5 covered |

## 4. Test firmware

The firmware is in [`firmware/board-test/`](../firmware/board-test/README.md). This is what it must do.

**Rules for all modes**

- Start dark. OE (`TP4`) is high before anything else starts, and also after a crash or a restart. The display library drives OE itself while it starts: tell it "no OE", and connect OE last.
- Refuse white over 1.0 A until the serial command "allow". Go dark if GPIO9, averaged over 0.1 s, passes 1.15 A without "allow" or 2.3 A with it, or if the main loop hangs (watchdog).
  Use the larger of the raw and the corrected current, so that a wrong calibration cannot raise the limit.
- Commands and readings on the serial line (`TP8`, `TP9`, ground `TP10`, 115,200 baud), because USB is in use by the supply. The USER button steps through the modes.
- One log line per second: time, mode, brightness step, GPIO9 in mV and A (raw and corrected), lux of U8, chip temperature, Wi-Fi signal, reason of the last reset.
- Start values: 10 MHz, `clkphase` false, drive strength 1, 200 pictures per second asked of the library (60, 200 or 500 by command). Keep the same rate when clocks are compared.

| Mode | What it does | For |
|---|---|---|
| T0 Dark | OE high, all panel lines still, Wi-Fi off, D2 off | First power, M2, M10 |
| T1 Black | Normal refresh, all pixels black | First power |
| T2 White at a set current | Raises the brightness step by step until GPIO9 shows the set average: 0.5, 1.0, 1.2, 1.5 or 2.1 A. Then holds it. Also red, green and blue alone. There are only 56 steps (48 above 10 MHz) of about 40 to 60 mA (assumed panel), so it **stops up to one step below the set current: use the measured value**. White is lit for at most 82 % of the time at 10 MHz and 74 % at 16 and 20 MHz (at 200 pictures per second; at 500: 73, 63 and 70 %), so 2.1 A may be out of reach there. Then it says so | First power, M2, M3, M9 |
| T3 Black to white | Black for 0.5 s, white for 0.5 s, at the brightness that T2 found. It switches OE, not the picture, so the change takes under 1 us | M3 |
| T4 Radio at full power | Raw frames of about 1 ms with pauses of 10 ms, or without pauses. No network needed. The radio waits for a free channel, so the bursts jitter, and "without pauses" has short gaps. Can run together with T1, T2, T3 and T5 | M3, M9 |
| T5 Long run | As T2, plus normal Wi-Fi traffic, for hours. Log also over Wi-Fi | M4 |
| T6 Checkerboard | One-pixel checkerboard, 0.5 A at most: R1 changes at every clock. Clock 10, 16 or a true 20 MHz, `clkphase` false or true, drive strength 0 to 3. The library sets the strength to 3 and, for some panel chips, forces `clkphase`: set both again after its start. By command, or one still picture in which each of the ten data and address lines has its own place, so that an open, joined or swapped line shows | M6, M8, first picture |
| T7 Six lines | R1, G1, B1, R2, G2, B2 (GPIO8, 10, 18, 17, 11, 16) as plain outputs, 1 MHz, all six by **one** register write for each edge. **OE high** (dark). CLK, LAT, A to D and LED data low. Drive strength 0 to 3 on all panel lines | M7 |
| T8 Light sensor | U8 with its automatic range. Panel black or white at 1.5 A, D2 off or white, by command | M11 |
| T9 Signal | Normal Wi-Fi on one access point and a fixed channel. Panel black or white at 0.5 A, by command; it also runs without a panel. Logs the signal strength once per second | M12 |

## 5. Results

Date, room temperature and scope: ______________________ Panel's capacitance: ________ Supply used: ________

| | Expected | Board 1 | Board 2 | Board 3 | Board 4 | Board 5 |
|---|---|---|---|---|---|---|
| Board number and MAC | | | | | | |
| `TP1` to `TP3`, no power | over 1 kohm | | | | | |
| `TP2` to `D4.1`, no power | same on all | | | | | |
| `C1.1` to `TP1`, no power | under 0.2 ohm | | | | | |
| Current with RESET held | 4 to 10 mA | | | | | |
| +3V3 at `TP2` | 3.25 to 3.35 V | | | | | |
| CC pin with voltage, supply A | 1.3 to 2.0 V | | | | | |
| M2 GPIO9 at 0.5 A / 1.9 A | 0.24 / 0.95 V | | | | | |
| M2 lit share / peak, white 2.1 A | 55 to 81 % / 2.6 to 3.8 A | | - | - | - | - |
| M3 lowest +5V, A, 2.1 A | 4.61 to 4.68 V | | - | - | - | - |
| M3 lowest +5V, B, 2.1 A | 4.22 to 4.57 V | | - | - | - | - |
| M3 lowest +5V, C, 1.2 A | 4.25 to 4.63 V | | - | - | - | - |
| M4 closed, 0.5 A: air / U2 / U3 / F1 / J1 | 42 / 52 / 51 / 46 / 46 C | | | - | - | - |
| M4 closed, 1.0 A: air / U2 / U3 / F1 / J1 | 51 / 64 / 63 / 59 / 58 C | | | - | - | - |
| M4 closed, panel's back at 0.5 / 1.0 A | 49 / 65 C | | | - | - | - |
| M4 closed, 1.5 A: first limit, after how many minutes | Panel's back, 70 C; time not known | | | - | - | - |
| M4 closed, 1.5 A by the line: air / panel's back / U2 / U3 / F1 / J1 | 60 / 80 / 76 / 75 / 74 / 71 C | | | - | - | - |
| M4 closed, 2.1 A by the line: the same | 71 / 96 / 91 / 89 / 92 / 87 C | | | - | - | - |
| M4 correction of the chip sensor | not known | | | - | - | - |
| M4 panel's back minus corrected chip: closed 0.5 / 1.0 A; open 2.1 A | -3 / +3; +13 C, under 14 x A | | | - | - | - |
| M6 R1 to clock edge, false / true | 50 / 0 ns | | - | - | - | - |
| M7 `U5.11`, lines fall | -0.44 / +0.31 V | | | - | - | - |
| M7 `U5.8`, drive 3 / 1: first spike, second spike | 0.18 / 0.05 V, 0.20 / 0.16 V | | | - | - | - |
| M7 `J4.13` after its falling edge, T6 | up to 1.3 V | | | - | - | - |
| M8 least steady time at 20 MHz, R1 / G2 | 17 / 13 ns | | | | | |
| M8 wrong pixels at 10 / 16 / 20 MHz | 0 / 0 / 0 | | | | | |
| M8 200 or 500 pictures per second, right answers of 10 | 8 at most | | - | - | - | - |
| M8 smallest brightness: level / good in the dark? | 1 or 2 / yes | | - | - | - | - |
| M9 dip of +3V3 | 30 to 130 mV | | - | - | - | - |
| M10 rise time of +5V, highest | 0.9 to 3.8 ms, 5.3 V | | - | - | - | - |
| M10 rise of +3V3, supply A / B / C | under 3 ms | | - | - | - | - |
| M10 EN at 0.8 V after +3V3 at 2.8 V, A / B / C | 1 to 3.5 ms | | - | - | - | - |
| M10 HUB_OE late at plug-in | 0 to 0.4 ms | | - | - | - | - |
| M10 bad starts after gaps, of 60 | 0 | | - | - | - | - |
| M11 U8 at 10 / 100 lx | 10 / 100 lx | | | | | |
| M12 clock minus bare board: all / front / back | -0.5 / -3 / +2 dB | | - | - | - | - |
| M13 more current with the tone | 62 mA (50 to 82) | | | | | |
| M13 loudness at 10 cm / closed case at 1 m | about 85 dB / at most 6 dB under the open board | | - | - | - | - |
| M14 answer at 0x19 / taps felt of 20 | yes / 18 or more | | | | | |
| Fast test: seconds / false alarms | 150 at most / 0 | | | | | |
| Trial +5V on GPIO9: largest error after the correction | 0.05 V | - | - | | - | - |
| Trial 220 uF at C2: failures of 5 / lowest +5V, A, 2.1 A | 0 / over 4.5 V | - | - | - | | - |
| Trial 33 ohm: `U5.11` before / after, wrong pixels | under 0.8 V, 0 | - | - | - | - | |

| Supply (M1), volts | None | 0.5 A | 1.0 A | 1.5 A | 2.0 A | 2.5 A | After 1 h at 2 A |
|---|---|---|---|---|---|---|---|
| A | | | | | | | |
| B | | | | | | | |
| C | | | | | | - | |

| Box with heaters (M5) | Panel plate | Board plate |
|---|---|---|
| Slots closed, expect 80 / 74 C | | |
| Slots open, with the ring, expect 72 / 60 C | | |

**Decided:** supply ______ cap ______ A, slots yes / no, `clkphase` ______ drive ______ clock ______ MHz. Production: J5 yes / no, D2 yes / no, +5V on GPIO9 yes / no, C2 ______ uF, soft start yes / no, 33 ohm yes / no, fast test for a batch yes / no, HASL / ENIG
