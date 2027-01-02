# Behind the test plan: shopping list, trials, reasons and models

The second page of the [test plan](prototype-test-plan.md). Read the plan at the bench; come here to buy, for a trial, or to ask why. Sections, steps and M numbers are those of the plan.

- [Shopping list](#shopping-list): before the boards arrive.
- [Trials, step by step](#trials-step-by-step): after all five boards have finished the plan.
- [Reasons and models](#reasons-and-models): where each expected number comes from. **The limits stand in the plan;** here you find only those of the trials and of the finished case.
- [What a home workshop cannot measure](#what-a-home-workshop-cannot-measure), and the [paper form](#paper-form).

## Shopping list

### Tools

- **Two multimeters.** One with a 10 A range: it stays in the + lead in M2. The other with a 200 mV range, a capacitance range (to 10 mF if possible) and a K-type thermocouple.
- Oscilloscope, 100 MHz (assumed), two x10 probes with **ground springs**. **Nine thermocouples of type K, ten for board 1** (M4 needs them all at the same time), and a meter with several inputs, or plugs that you change in a fixed order every 10 minutes. Small clips, or thin wire to solder on.
- USB-C **socket** on a small board, with 5.1 kohm from CC1 and from CC2 to ground. Without these two resistors, a USB-C supply gives nothing.
- Resistors: five of 10 ohm / 10 W ([C334306](https://www.lcsc.com/product-detail/C334306.html)), and two of 15 ohm / 10 W ([C3395196](https://www.lcsc.com/product-detail/C3395196.html), sold out on Jan 1, 2027). They get too hot to touch: put them on a **ceramic tile**. For step 7e: jumper wires that fit the panel's pins.
- A 3.3 V serial adapter (its supply wire stays off) with **1 kohm in its TX and in its RX wire**. A USB adapter without data wires, for supply C.
- **An ESP32-S3 development board that may be lost:** supply C could put 9 V on it (M1). Not the one that switches the gaps in M10.
- For M13 and M14: a USB cable for 3 A with a USB-C plug, cut through: [how the meter goes in](prototype-test-plan.md#m13-the-buzzer). Two wires for 3 A with clips, for M2.
- **Optional, for M9:** an adjustable supply, 5 V and 3 A, on the same cut cable. Without it stays open if +3V3 holds with only 4.75 V at J1 and full current.
- For M10: [the switch for the gaps](#the-switch-for-the-gaps-of-m10), and a bench supply with a current limit (or a fast 3 A fuse for supply A).
- A stopwatch (a phone will do), for M14 and the trials.
- **Safety glasses,** from the first power on.
- For repairs from evening 1 on: fine soldering iron, flux, hot air, and **a 65 W iron with a wide tip (2.4 mm) for J4, the tab of U2 and the shell of J1.** Leaded solder. For evening 2: a USB cable with data wires from the computer to USB-C. For M8 and M11: a piece of the diffuser.
- For M5: the printed box (not PLA), two matte plates and a plastic ring. For M11: a lux meter. For M13: a calibrated sound level meter (dBA). For M12: an access point with a known 20 dBm. For M11 one lamp, always the same. Also a magnifier, a wrist strap, polyimide tape, black tape and a thermometer for the room.
- **If you do not have it:** a USB hub with its own supply, an FM radio (M12), tweezers, a wire stripper, a clamp for the USB cable, desoldering wick, a piece of perfboard to practise J4 on. Only for hard repairs: a microscope, a scalpel, a fine file, a plate that preheats the board to 80 C.

### Loose parts and spares

**The one list of what JLCPCB does not deliver on the boards.** Order it together with the boards, not before. The links were opened on Jan 1, 2027; parts of the board have the numbers of [`BOM.md`](../BOM.md).
One spare is enough for one repair (our proposal). LCSC sells small parts only in larger packs.

| What | LCSC number | How many | For |
|---|---|---|---|
| J4, socket 2 x 8 | [C30734](https://www.lcsc.com/product-detail/C30734.html) | 6: one per board, one to practise on | You solder it (step 7b). **Another socket if the frame is deeper than 9.0**: [panel fit](../panel-verification.md#panel-fit) |
| J2 cable, crossed | [C49384153](https://www.lcsc.com/product-detail/C49384153.html) | 1 for each panel in use, and 1 to cut, less those from panel day | M2; the cut one is the lamp cable later |
| M3 screws (pan, button or socket head, 5.7 wide or less), and insulating spacers, 0.5 mm, for M3 | - | 4 of each if all boards use one panel in turn; 20 if each board stays on its own | Step 7b. Length of the screws: [panel fit](../panel-verification.md#panel-fit) |
| STEMMA QT (Qwiic) cable, JST SH with 4 contacts to 4 loose pins | - | 1 | J5, fast test |
| Resistors with legs, 0.25 W: 1 kohm | [C119324](https://www.lcsc.com/product-detail/C119324.html) | 8 | Serial adapter 2, step 7e 2, switch of M10 1, lamp cable 2, planted faults 1 |
| The same: 1.5 kohm, 100 ohm, 10 kohm | [C119328](https://www.lcsc.com/product-detail/C119328.html), [C119304](https://www.lcsc.com/product-detail/C119304.html), [C119347](https://www.lcsc.com/product-detail/C119347.html) | 1, 1, 2 | Step 7e; switch of M10 |
| P-channel MOSFET DMP3010LK3 | [C154730](https://www.lcsc.com/product-detail/C154730.html) | 1 | [Switch of M10](#the-switch-for-the-gaps-of-m10) |
| 3 A fuse, blade type, with a holder | [C151092](https://www.lcsc.com/product-detail/C151092.html) | 1, only without a bench supply that limits | M10 |
| Red LED with legs, 5 mm | [C6926004](https://www.lcsc.com/product-detail/C6926004.html) | 2 | Lamp cable: [trial of a fast test](#trial-of-a-fast-test-for-a-later-batch) |
| 47 ohm, 0805 | [C17714](https://www.lcsc.com/product-detail/C17714.html) | 5: one per board if the panel's input is TTL ([panel day](panel-day.md), step 7e). Otherwise 1 | R17 (M7, step 9) |
| 0 ohm, 0805 | [C17477](https://www.lcsc.com/product-detail/C17477.html) | 1 | Back into R17 after a trial |
| Clip-on ferrite for about 100 MHz, hole as thick as the USB cable | - | 1 | Only if the FM radio hears the clock (M12) |
| Jumper wire, female to female, 200 mm | [C368916](https://www.lcsc.com/product-detail/C368916.html) | 16 | Panel header with other pins |
| F1, D1, D5 or D6, U1 | [C136349](https://www.lcsc.com/product-detail/C136349.html), [C193402](https://www.lcsc.com/product-detail/C193402.html), [C19224](https://www.lcsc.com/product-detail/C19224.html), [C7519](https://www.lcsc.com/product-detail/C7519.html) | 1 of each | Blown fuse, shorted clamp |
| J1, U2, U3 | [C165948](https://www.lcsc.com/product-detail/C165948.html), [C460314](https://www.lcsc.com/product-detail/C460314.html), [C2913204](https://www.lcsc.com/product-detail/C2913204.html) | 1 of each | Socket, regulator, module |
| U4 or U5 | [C5979](https://www.lcsc.com/product-detail/C5979.html) | 1 | Dead buffer |
| U8, U9 | [C1850416](https://www.lcsc.com/product-detail/C1850416.html), [C189624](https://www.lcsc.com/product-detail/C189624.html) | 1 of each | Silent sensor. U8 was sold out on Jan 1, 2027 |
| BZ1, Q1, D7 | [C49246948](https://www.lcsc.com/product-detail/C49246948.html), [C2150](https://www.lcsc.com/product-detail/C2150.html), [C81598](https://www.lcsc.com/product-detail/C81598.html) | 1, 2, 1 | Silent buzzer. The second Q1 is for the switch of M10 |
| C2 | [C5246507](https://www.lcsc.com/product-detail/C5246507.html) | 2 | One turned or damaged, one back into board 4 after the [trial](#trial-smaller-c2) |
| D2, D3 or D4, U7 | [C22461793](https://www.lcsc.com/product-detail/C22461793.html), [C84256](https://www.lcsc.com/product-detail/C84256.html), [C2059691](https://www.lcsc.com/product-detail/C2059691.html) | 1 of each | Part that was turned |
| 10 uF, 25 V, **0805** | [C15850](https://www.lcsc.com/product-detail/C15850.html) | 6 | On top of C7 (M9, one board) and of C16 (M14, up to five). Same size as the part below |
| Thin insulated wire, 30 AWG | - | 1 m | U1 jumpers and signal repairs |
| Male pin header, 2 x 8, 2.54 mm | [C779499](https://www.lcsc.com/product-detail/C779499.html) | 1 | Bench wiring in the J4 holes |
| R18 | [C188070](https://www.lcsc.com/product-detail/C188070.html) | 1 | Open current shunt |
| 0 ohm, 1206, 70 A | [C2988666](https://www.lcsc.com/product-detail/C2988666.html) | 1, only without a spare R18 | Bypass of R18: no current reading any more |
| 10 kohm and 100 nF, 0805 | [C17414](https://www.lcsc.com/product-detail/C17414.html), [C49678](https://www.lcsc.com/product-detail/C49678.html) | 1 and 2 | In place of R5; across pins 19 and 20 of U4 and U5 |
| 33 ohm, 0603 | [C23140](https://www.lcsc.com/product-detail/C23140.html) | 6 | Noise, the last way out: [trial on board 5](#trial-33-ohm-in-the-six-colour-lines) |
| 5.1 kohm 1 %, 0805 | [C27834](https://www.lcsc.com/product-detail/C27834.html) | 1 | [Trial of +5V on GPIO9](#trial-5v-on-gpio9), board 3. The 10 kohm is R19 itself |
| 220 uF, 6.3 V, polymer, 6.3 x 6 mm: Panasonic 6SVPC220MV | [C128504](https://www.lcsc.com/product-detail/C128504.html) | 1 | [Trial of a smaller C2](#trial-smaller-c2), board 4. Same diameter as C2; 15 mohm, 3.16 A at 100 kHz |
| Reset chip TLV803SDBZR, 2.93 V, SOT-23 | [C132016](https://www.lcsc.com/product-detail/C132016.html) | 1 | Chip does not start |
| 47 uF, 50 V, electrolytic with legs | [C242141](https://www.lcsc.com/product-detail/C242141.html) | 1 | Across C4, if U2 is not stable |
| 3.3 V module, 1 A: [Pololu 2830](https://www.pololu.com/product/2830) | - | 1, only without a spare U2 | In place of a dead U2 |

Also: a round wooden toothpick (BOOT in the closed case), dark card 1 x 1 m (M12), a printer for the six drawings of the fast test.
What each spare repairs: [prototype repairs](prototype-repairs.md).

### The switch for the gaps of M10

A P-channel MOSFET in the + wire, with an NPN transistor in front of its gate. **A 3.3 V pin straight at the gate does not work:** it cannot switch off 5 V, and the gate resistor would pull the pin up to 5 V.

| Part | Connect |
|---|---|
| P-channel MOSFET DMP3010LK3 (10 mohm **at 4.5 V** at its gate). Seen from above, tab up: gate left, source right | Source to + of the supply, drain (the tab, insulate it) to `TP1` |
| 10 kohm | Gate to source |
| NPN transistor, as Q1: 1 = base, 2 = emitter, 3 = collector | Collector through 100 ohm to the gate, emitter to ground |
| 1 kohm | Pin of a development board to the base |
| 10 kohm | Base to ground |
| Ground | Supply -, emitter, ground of the development board and `TP3` all joined |

**Pin high = power on, pin low or not driven = off.** The program: pin high, then low for 5, 10, 20, 50, 200 or 2,000 ms, high again for 10 s, 10 times.

**Before the clock board gets it:** 10 ohm / 10 W from drain to ground, scope across it. Pin low: 0 V. Pin high: 5 V, less 0.1 V at most. Each gap is as long as asked, 10 % either way (our choice).
A relay is no replacement: many need longer than 5 ms, and their contacts bounce.
**Limit of the bench supply: 3 A.** Less fills C2 and the panel slowly, and then you test a slow supply, not a gap.

## Trials, step by step

**Only after all five boards have finished the plan,** first the fast test, then the trials that change a board. When, on which board and what each decides: [the table in the plan](prototype-test-plan.md#trials-that-change-a-board).
The times are a person's, and estimated. The guided test does not lead through these trials: do not run it on a changed board.

### Trial of a fast test for a later batch

The tests of the plan take hours per board, too long for 20 boards or more. **Only after all five boards have passed them**, and before the trials that change a board. About 1.5 h of a person's time (estimated), plus 8 hours of waiting.

**The fast test,** about 130 s per board (assumed), J4 soldered, no serial adapter. The computer's USB-C port must give 1.5 A or more. Power off, and `TP1` under 1 V, before J2 or J4 is plugged.

1. **No power, magnifier, 20 s, 20 places.** 17 joints: the tab of U2; pins 1, 10, 19 and 20 of U4 and of U5; both ends of C2, C4, C6 and D7. 3 gaps without solder: `U1.4` to `U1.5`, `U1.5` to `U1.6`, `U5.1` to `U5.2`.
2. **Off the panel, lamp cable in J2** (below): both LEDs light. Load; `info` shows U8 and U9; `joints`; D2 lights with `t8 led`; `tone`; USER steps the mode; RESET restarts.
3. **On the panel with its normal cable, USB plug turned over:** `t2 0.2`, then `t2 0.5` is clearly brighter; `t6 lines` as in [the picture](../firmware/board-test/README.md#commands).

**The one exception to "supply A for every lit mode"** of the [firmware's README](../firmware/board-test/README.md#load-it): in step 3 a computer port of 1.5 A or more may light the panel, with 0.5 A at most (`t2 0.2`, `t2 0.5`, `t6 lines`) and the radio off. Nothing brighter, and never `allow`.
Calculated from the plan's numbers: 0.5 A for the panel and 0.10 A for the module (assumed, M4) are about 0.6 A. Even a radio peak of 0.35 A (M3) in place of the 0.10 A would give 0.85 A.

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

1. Board 4 as ordered: M10 with that supply or computer, 20 times. It must fail here too. If not, stop: board 1 is the odd one, look there.
   20 and not 5, for the same reason as in M10: a fault in 1 of 10 stays unseen in 59 of 100 tests with 5, in 12 with 20.
2. No power, `TP1` under 1 V. Take C2 off with hot air. Solder 220 uF in its place, **plus on `C2.1`**: a polymer capacitor for 6.3 V or more. `TP1` against `TP3` as in the table of section 1.
3. The same 20 times. Then M3 with supply A at 2.1 A, and the short power gaps of M10, because C2 bridges them.

- **Decides:** no failure, `C2.1` never under 4.5 V, no bad start: propose 220 uF. It still fails: soft start (eFuse) on the next board.
  Its switch costs about 60 mV at 2.5 A (assumed), so `C2.1` in M3 needs that much more than 4.5 V. It passes at the plug but not in M3 or in the gaps: also soft start.
- Put the old value back with a new C2 (spare), or keep the board for tests only.

### Trial: 33 ohm in the six colour lines

**Only if** `U5.11` passed 0.8 V in M7, or pixels stayed wrong at 10 MHz after everything that M8 tries first. It can cost the board: tracks are cut, and one resistor stands 0.18 mm from the next pad.

1. Board 5 as ordered: `U5.11` in M7 at the chosen drive strength, and wrong pixels in T6 at 10 MHz for 10 minutes. The fault must show here too. If not, stop.
2. Fit the six resistors as in [proof 2 of the repairs](prototype-repairs.md#two-proofs), under a microscope. Before power, 32 to 35 ohm each: `J4.1` to `U5.18`, `J4.2` to `U4.11`, `J4.3` to `U5.17`, `J4.5` to `U5.16`, `J4.6` to `U4.12`, `J4.7` to `U5.15`. Then the beep test of step 7b2.
3. Repeat step 1 with the same probe, ground and settings, and M8 at 10 MHz: 5 ns before and after the edge must be left.

- **Decides:** `U5.11` under 0.8 V, or no wrong pixels any more: plan 33 ohm at the outputs of the next board. No clear change (less than a quarter, our choice): do not plan them, the noise comes another way.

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

### Questions for the clock's own firmware

They need no soldering, but a firmware that does not exist yet.

- **Memory, board 2, 10 minutes and a week of waiting.** The firmware logs once an hour the lowest free internal memory and the lowest free PSRAM since the start, with everything on: web page, pictures, encrypted connections.
  **Decides the module:** at least 50 kB and 512 kB left (our choice): the N8R2 stays. Less: save memory first. Then a module with more PSRAM fits the same pads, but those of 8 MB are rated only to 65 C (compare the air in M4).
- **D2, all boards, 10 minutes each.** After two weeks of use (our choice), ask each person: did the LED D2 tell you anything that the panel did not? D2 cannot be seen from the front.
  **Decides D2 in production:** no from everybody: propose to leave it off.

## Reasons and models

Supplies and noise were calculated with a circuit simulator and the chip makers' data, heat with a model of the copper and of the air in an assumed case. Nothing has been measured.

### Rules

**Serial adapter (rule 5):** an adapter on a board without power feeds +3V3 through a pin of U3, and from there +5V backwards through U2. With 1 kohm in both data wires that is 3.6 mA at most (calculated, Dec 30, 2026).

### Before power

- **C1:** its two pads have very unequal copper (5.8 and 1.5 mm).
- **J1:** the outer pairs are ground beside VBUS, gap 0.22 mm, then come the thin contacts. JLCPCB does not say how it solders the shell legs.
- **Vias near U3 and C6:** a part of the ring is missing when the hole is off its centre. Solder mask covers the vias, so you see only the worst cases.
- **R18:** a lifted end means no panel power or a wrong current reading.
- **Small parts:** without one of them the board passes everything there, and is weaker against noise, heat, static discharge or a pull at the cable.
- **From leg to leg:** a buffer with a loose supply, ground, direction or enable leg lives on stray current. It passes every test with power, and fails later, or drives 5 V into U3.
- **Beep test** (calculated): 5 V bridged to a pin of U3 would lift +3V3 to 4.3 V, and the module stands 3.6 V. A bridge is under 1 ohm and beeps. A good board does not: between `TP1` and these points are only 10 kohm or more, or a diode of about 0.6 V inside a chip.
  The same holds for an open via at `U1.2`: only diodes are left. Two joined outputs of U4 or U5 would push 85 mA against each other, more than twice what they stand.
  `TP8` joined to `R22.1`: 0.2 A would flow in BZ1 all the time.
- **Capacitance:** nobody knows if a meter is steady here, because the chips load the rails.
- **Panel, diode test:** it comes first because it also shows that the leads touch. Capacitance: other chips on the panel disturb the reading.

### First power

- **Step 4b:** if only one direction works, the clock would run with the plug one way round only.
- **Step 6c, `joints`:** the chip feels its own lines with its weak pull resistors, in about 10 ms. **It does not judge** USB, GPIO9, R22, or a loose pin of a panel line (step 10b does).
  R4, R8 and R13 together: its own resistors are 45 kohm (typical, no limits given), and under 30 kohm a good board reads bad.
- **Step 7b2:** a bridge there lets two outputs push against each other.
- **Step 7e** assumes that the panel sends CLK on to its right header through a buffer of the same type. That is usual, but not checked.
- **Steps 8 and 8b:** the other contact would carry 2.1 A alone, and it is made for 1.5 A. Step 8 assumes that the panel joins its two + pins. Silent without the cable too: no proof.
- **The flash at step 9** (calculated, Dec 30, 2026): OE follows +3V3 through R5, and U2 charges +3V3 a little later than +5V rises (its current limit is a typical curve, AP2114 data sheet, p. 20).
  Until +3V3 passes 2.0 V, a random row can light: 0.4 ms at most if +5V rises in 0.2 ms, 0.2 ms at 0.9 ms, nothing from 3.8 ms on. RESET does not switch +3V3 off, so there the panel must stay fully dark. If you are not sure, measure `J4.15` in M10.
- **J4, soldering:** its [drawing](https://datasheet.lcsc.com/datasheet/pdf/1dcec682b6865cf1444e863c6c139e0f.pdf) allows 220 C for 10 s, and says nothing about more. So practise on a spare socket: 65 W iron, 300 C, tinned 2.4 mm tip, flux, a thermocouple at the joint and at the socket.
  Pins 1 and 16 first, then look if it sits flat. Alternate the ends, with the ground pins 4 and 8 between signals. Heat pin and ring together, feed the solder opposite the tip. Dry after 2 s: stop, let it cool, new flux. Never preheat the panel.
  A cold joint can hide under a good pad: that is why step 7b measures from the contact of the socket.

### Thermal camera

For [the page at the bench](thermal-camera.md). Calculated on Dec 31, 2026 with the [heat tool](heat-tool.md) and assumed heat paths of the small parts. A published SOT-223 on its test board
([ZXMN6A11G](https://www.diodes.com/assets/Datasheets/ZXMN6A11G.pdf), p. 2 and 3) came out 15 % too cool after 5 s, 6 % after 60 s, and 12 % too warm in the end.

- **Emissivity:** solder mask, chip plastic and laminate about 0.9: set to 0.95, the camera reads 2 C low at 60 C. No measured difference between black and green mask was found.
  Bare metal has 0.05 to 0.3 and mirrors the room ([table](https://optris.com/us/technology/emissivity-table/)): a can at 63 C reads 30 to 39. So tape; [tape has about 0.95](https://flir.com/discover/rd-science/use-low-cost-materials-to-increase-target-emissivity).
- **Check of the camera** ([set-up](thermal-camera.md#set-up-before-power)): 3 C is our choice. The mug needs no board with power.
- **Smallest spot:** [3 x 3 pixels](https://my.fluke.com/en-us/article/KA-01044), that is 2 to 4 mm at 15 to 20 cm for common cameras. F1, R18 and U2 are just large enough; an 0603 part or a pin of 0.65 mm is not.
- **Good board, C, room 25 C.** Low and high are the ends of the tool's error and of the module's current. With the panel all is warmer: F1 53 (43 to 75) at 2.1 A.

| Resistors at J2, mode T0 | U2 | F1 | J1 | R18 |
|---|---|---|---|---|
| None | 30 (27 to 37) | 26 (25 to 27) | 26 (25 to 28) | 26 (25 to 27) |
| None, radio sending (T4) | 34 (30 to 49) | 27 (26 to 29) | 27 (26 to 30) | 27 (26 to 29) |
| 0.5 A | 30 (28 to 37) | 27 (26 to 29) | 27 (26 to 29) | 27 (26 to 28) |
| 1.0 A | 31 (28 to 38) | 30 (28 to 32) | 28 (27 to 30) | 29 (27 to 31) |
| 2.1 A | 31 (28 to 39) | 40 (35 to 48) | 34 (31 to 39) | 36 (33 to 42) |

- **Four resistors** may give only 1.7 A: then F1 can be at 32 and R18 at 30.
- **Faults through the 10 ohm resistor,** after 1 minute: a turned chip or a short of 1 to 100 ohm is 7 to 40 C warmer than on a good board. Small parts show it after 5 s, U4, U5 and C2 need the minute.
  A dead short on +5V makes only 3 mW. A dead short on +3V3 warms U2 by 6 C, because U2 then gives only 50 mA.
- **Joints:** 0.1 ohm more at F1 or R18 gives 18 to 20 C at 2.1 A and 1 C at 0.5 A. One bad contact at J1 or J2 gives under 0.5 C: the good ones take the current over.
- **After opening the hot box,** power on, the picture is 1 to 3 C too low after 10 s, 2 to 6 after 30 s, 3 to 8 after 60 s.

### M1 to M3. Supply and current

- **M1:** the table counts the cable.
- **M2, `TP15` and GPIO9** (calculated, Dec 31, 2026): the ranges hold the errors of U7 and R18 (root of the sum of squares). The test firmware uses the wide range of the ADC, which is good to 50 mV only (ESP32-S3 v2.2, p. 66). The correction takes most of it away.
- **M2, hot, with radio** (calculated, Dec 30, 2026): the data sheet promises also these 50 mV only at 25 C with Wi-Fi off (same page).
- **M2, R18 in mohm** (calculated, Jan 1, 2027): an [ordinary meter](https://toolboom.com/en/digital-multimeter-uni-t-ut139c/) is good to 0.7 % and 3 digits of 0.1 mV, that is 2.5 % at 17 mV, and to 2 % at 1.7 A in its 10 A range. With the 1.2 % of R18 up to 6 %. Two better meters: 9.7 to 10.3 mohm.
- **M2, lit share:** the panel is dimmed by its OE line. In each short slot (6.4 us at 10 MHz) the LEDs are lit for a part of the time. So the **peak stays the same at every brightness**, and only the average changes.
  The peak is one of the least known numbers of all.
- **M2, `R19.1`** is U7's output before its filter, and replaces a current probe. U7 needs about 3 us to follow (its bandwidth is 105 to 350 kHz, depending on the version, data sheet), so it works only when the lit share is over half.
- **M3:** Wi-Fi adds up to 0.35 A. The drop across F1 counts 50 mohm warm (assumed). The low end of each range assumes light in long pulses of 0.5 ms; in the short slots of 6.4 us, C2 smooths the peaks. U4 and U5 see up to 10 mV less than `C2.1`.
  A C2 of 1000 uF gains 12 mV.

### M4. Temperatures

- The ranges come from the unknown case. The heat model itself, compared with published measurements of other boards, was up to 30 % too low and 39 % too high in the rise above the air.
  The module is assumed to draw 0.10, 0.15 and 0.20 A on average. The air was calculated for slightly more heat on the board, so it is somewhat too warm.
- **The straight line** through 0.5 and 1.0 A is, in our model, at most 5 C wrong at 2.1 A (panel's back 5 too high, F1 3 too low).
  Readings add to that: 0.5 A 1 C too low and 1.0 A 1 C too high (or the reverse) move it by 3 C at 1.5 A and by 5.4 C at 2.1 A.
- **How fast the limit comes at 1.5 A:** settled values of the [heat tool](heat-tool.md)'s case; the panel takes 6 to 16 minutes for two thirds of its way, the box 30 to 90 (both assumed). From 65 C at the panel's back: 70 C after about 10 minutes (5 to 14).
  A box that settles just under 70 C at 1.0 A is over it at once, and at 75 to 78 C after 10 minutes. At 1.0 A the question comes at most 3 C late, so there it is enough. The long tone of M13 (7 C, asked after 5 and 10 minutes) stays far under its stop.
- **Thermal camera:** only with the case open, and with [matte tape](#thermal-camera) on U2, U3 and J1, because bare metal reads far too cold. Take the picture within 10 s of opening; it is then still 1 to 3 C too low (calculated).
  **An extra picture only: it replaces no thermocouple.** A plug or a joint that goes bad after the box is closed again heats J1 or U2 while the panel's back stays cool.
- **Chip sensor:** the 1 C in the correction is what the chip warms itself at once (calculated).
- **A sensor on our board does not help** in place of one at J5, because the panel is the hot part.
- **The 14 on a wall:** panel's back minus chip at 2.1 A, room 35 C, from the [table of the rule](heat-tool.md#a-rule-for-the-firmware): shelf with slots 18 C, wall with slots 16, closed on a shelf 12, wall with blocked slots 0. The line is at 29.
  With the rule the wall with slots settles at 0.61 A: chip and panel's back both 61 C. So a 14 that holds with slots on a shelf also holds on a wall. Measured in M4 are only the open board (13 C at 2.1 A) and the closed box: with slots, 25 C, it is 20 C by calculation.
- **Settled too early:** with 1 C in 10 minutes, a box that needs an hour for two thirds of its warming (assumed) can still be 6 C low. Begun hot, straight after 2.1 A, it reads too warm at 0.5 A, and the line comes out too flat.
- **Box with open slots:** the panel's back should reach 70 C at about 1.4 A (1.0 to 1.9). Panel's back minus corrected chip reading with T5: -1 C at 0.5 A, +6 (4 to 8) at 1.0 A, +13 (9 to 16) at 1.5 A.

| Middle values | 0.5 A | 1.0 A | 1.5 A | 2.1 A |
|---|---|---|---|---|
| Slots of 10 cm2 at bottom and top: air / panel's back / U2 / U3 / F1 / J1 | 33 / 45 / 46 / 45 / 40 / 40 | 36 / 59 / 54 / 53 / 49 / 48 | 38 / 72 / 62 / 60 / 59 / 56 | 41 / 85 / 72 / 70 / 73 / 67 |

Why the stops stand where they are:

| Where | Why |
|---|---|
| Panel's back | Our choice; look up the panel's own limit |
| J1, metal shell | Highest working temperature of its maker |
| Air beside U3 | Module: 85 C of air. The light sensor and D2 have the same limit |
| Air beside F1 | F1 carries less current when it is hot: [F1 table](design-decisions.md#circuit) |
| U2, tab | The chip is then at most 127 C (1.10 W, about 15 C per W from tab to chip, from makers of the same package). Limit 150 C |
| A box of PLA | It goes soft near 60 C |

### M5. The empty box

The ring stops the air between the plates at the top and bottom. Without it the plates would be at 65 and 54 C with open slots.

### M6. The clock edge

Every pixel of T6 changes, so R1 changes in each clock cycle. The expected edges were read in the source of the [display library](../hub75-timing.md#expected-firmware-settings); the panel is assumed to take data on the rising edge.

### M7. Noise

- The ground vias nearer to `U5.11` are covered with paint; `U5.8` is 2.5 mm from `U5.10`. The first spike comes when U3 switches, the second about 10 ns later, when U5 switches. Read as one number, the noise barely falls with the drive strength (0.20 to 0.16 V).
- **The range** is the typical value divided or multiplied by 1.8, or up to the fast chip. By that much the model can be wrong, compared with published measurements of similar chips (calculated, Dec 30, 2026). Ohms per drive setting are assumed.
- **The real spikes are higher** (typical -0.74 / +0.53 V at `U5.11`): they last 1 ns, too short for 100 MHz. Compare with the table.
- T7 leaves out the row, LAT and the clock, so the worst case is in T6.

| Lowest and highest, on a 100 MHz scope (calculated, nothing measured) | Fast chip |
|---|---|
| `U5.11`, lines fall, **any** drive strength | -0.62 / +0.44 V |
| `U5.11`, lines rise | -0.55 / +0.42 V |
| `U5.8`, first spike, drive 3 | 0.23 V |
| `U5.8`, first spike, drive 2 | - |
| `U5.8`, first spike, drive 1 | 0.10 V |
| `U5.8`, first spike, drive 0 | - |
| `U5.8`, second spike, drive 3 | 0.19 V |
| `U5.8`, second spike, drive 1 | 0.11 V |

### M8. Clock speed

- R1 and the clock go through U5, but G2 goes through U4: this shows the difference between the two chips.
- **Steady times** are calculated, Dec 30, 2026, from the Nexperia data sheet (Rev. 6, p. 7 and 8), with the slope of the edges for a panel that switches at 0.7 x VCC: 2.6 ns likely, 7.7 ns worst.
- **20 MHz:** with the plain library it is 22.9 MHz, and good boards would fail. So measure the clock first.
- **Edge time:** 15 ns at most is from the data sheet (p. 7). A 100 MHz scope shows about 6 ns for 5.
- **Setup and hold** are 5 ns in most data sheets of panel chips. The panel's own buffers come after J4: [how much](../hub75-timing.md#board-limit).
- A clean picture at 16 MHz means about 19 ns more reserve at 10 MHz (half periods of 31 and 50 ns).
- **Refresh rates** are calculated, Dec 30, 2026, from the data stream of the library (3.1.3), not measured. With its own 60 it would give 76, 61 and 77 at 10, 16 and 20 MHz: flicker would then say nothing about the clock.
- **Whine:** row and picture rates (4.6 kHz and 287 Hz at 200) can be heard if a part of the panel or the board vibrates with them (calculated; not known if any does).
- **Smallest brightness:** below level 1 there are only darker colours, and at 200 pictures per second their lowest part is black there: values up to 30 of 255 (calculated; [other rates](../hub75-timing.md#expected-firmware-settings)). The test firmware cannot show them.
  Expect about 5 cd/m2 for white at level 1 (1.6 to 9.6), if the panel has 900 cd/m2 and the diffuser passes 30 %. Both are assumed.
- **8 MHz** (`clock 8`) is only a remedy and a search tool, not a step for good boards: 62.5 ns for half a period. **SN74AHCT245:** the wrong clock edge is calculated, Dec 30, 2026.

### M9 and M10. Radio dip, plugging in

- **M9:** U2 is not proved stable. Its data sheet promises it from 4.7 uF, also ceramic (p. 1), without largest value or ESR; we have about 28 uF.
  Models fitted to its load step (p. 24) keep 25 to 39 degrees of margin (calculated), but the loop inside is not known.
  If the electrolytic helps: C7190 (47 uF tantalum, polarised) as C4: proposal, needs the owner's yes.
- **M10, does the chip always start:** calculated, Dec 30, 2026, from the ESP32-S3 data sheet v2.2 (p. 30 and 65) and the values of R3 and C6. The data sheet asks for 0.05 ms at least between +3V3 and EN, and a rise of over 5 ms may miss that.
  Espressif then advises a reset chip for 3.0 V ([hardware guide](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/schematic-checklist.html)).
- **M10, short gaps:** when +3V3 is gone, EN needs 10 to 18 ms to fall under its reset level, so short gaps may not reset the chip; C2 also bridges the first milliseconds.
- The current at plug-in cannot be seen without a current probe. A USB-C supply switches on by itself, more slowly than calculated: then all times are longer.

### M11. The light sensor

- U8 has no test point. A phone is not a lux meter; borrow one, or compare the boards with each other.
- **I2C level:** U8 needs 0.4 V or less (Vishay data sheet rev. 1.8, p. 2); U3 promises 0.34 V, but only without load. So the 0.06 V between them are no guarantee: M11 measures it.
- D2 is 61 mm from the light spot, not the 65 mm that we wished for.

### M12. Wi-Fi signal

- The absolute values depend on the access point. At 5 m expect about -35 dBm (+/-8). All values are calculated, Dec 30, 2026.
- **The same clock flat on a wall** (once the case has its keyholes): 50 readings with the front to the access point, then the back. Calculated, Dec 30, 2026, against the bare board, mean of all / front / back:
  plasterboard -0.8 / -2.3 / +0.3 dB, brick -2.5 / -3.7 / -1.4 dB (+/-1.5). More than 4 dB lower in the mean: look for steel in the wall behind the antenna.
- **Light on the wall, first case with its shaft** (firmware T8, D2 off, panel black; [why](enclosure-requirements.md#light-at-the-sensors-enc-q-4-and-enc-q-6)): hang the clock flat on a white wall, then on a dark one (a sheet of dark card, 1 x 1 m, will do), in the light of the room, about 100 lx or more.
  First the dark readings: cover the meter, and the opening of the shaft with black tape, and read both. Then hold the lux meter flat against the front, facing the room, and read U8 at the same time. Subtract each dark reading from its own value. **U8 shows at least 5 % of the meter on both walls** (our choice). Calculated, room and paint assumed: 18 to 24 % on white, 7 to 11 % on dark.
  **Outside:** matte white paint missing or thin in the shaft, the opening covered, or the shade not over U8.

### M13 and M14. Buzzer and motion sensor

- **M13, current with the tone:** calculated, the coil's inductance is derived from its data sheet. The coil lies across D7, so no meter can test D7 on the board. The band of D7 shows its direction.
- **M13, loudness:** calculated from the data sheet's 85 dB at 10 cm: open 64 dB at 1 m, closed about 62 on a shelf and 61 flat on a wall, with assumed losses and reflections. At 2 m 6 dB less.
  In [a study with hearing loss](https://pubmed.ncbi.nlm.nih.gov/19125029/), a high alarm of 75 dBA woke only 56 % of the sleepers, and a 520 Hz square wave 92 %. Another signal, other people: a warning, not a prediction.
- **M14, taps:** a light tap reaches U9 with 0.47 g at the top, 0.36 at a side and 0.24 at the front, a slammed door with 0.1 to 0.4 g (assumed coupling). `tap 4` (0.25 g) is the calculated start if a face is too weak; then the false taps again.
- **M14, 10 uF:** ST asks for 10 uF beside the 100 nF at VDD (LIS2DW12 data sheet, p. 25), but on our board the nearest one, C8, is about 36 mm away.
- **M14, X-ray pictures:** five good boards alone prove little: with 45 % bad joints, five good ones in a row still happen in 5 of 100 orders (calculated).

### Test firmware

What the plan's section 4 asks for, mode by mode. The display library drives OE itself while it starts: tell it "no OE", and connect OE last.
The larger of the raw and the corrected current counts for the limit, so that a wrong calibration cannot raise it. The serial line is used because USB is in use by the supply.
The log line holds: time, mode, brightness step, GPIO9 in mV and A (raw and corrected), lux of U8, chip temperature, Wi-Fi signal, reason of the last reset.

| Mode | What it does | For |
|---|---|---|
| T0 Dark | OE high, all panel lines still, Wi-Fi off, D2 off | First power, M2, M10 |
| T1 Black | Normal refresh, all pixels black | First power |
| T2 White at a set current | Raises the brightness step by step until GPIO9 shows the set average: 0.5, 1.0, 1.2, 1.5 or 2.1 A. Then holds it. Also red, green and blue alone. There are only 56 steps (48 above 10 MHz) of about 40 to 60 mA (assumed panel), so it **stops up to one step below the set current: use the measured value**. White is lit for at most 82 % of the time at 10 MHz and 74 % at 16 and 20 MHz (at 200 pictures per second; at 500: 73, 63 and 70 %), so 2.1 A may be out of reach there. Then it says so | First power, M2, M3, M9 |
| T3 Black to white | Black for 0.5 s, white for 0.5 s, at the brightness that T2 found. It switches OE, not the picture, so the change takes under 1 us | M3 |
| T4 Radio at full power | Raw frames of about 1 ms with pauses of 10 ms, or without pauses. No network needed. The radio waits for a free channel, so the bursts jitter, and "without pauses" has short gaps. Can run together with T1, T2, T3 and T5 | M3, M9 |
| T5 Long run | As T2, plus normal Wi-Fi traffic, for hours. Log also over Wi-Fi | M4 |
| T6 Checkerboard | One-pixel checkerboard, 0.5 A at most: R1 changes at every clock. Clock 8, 10, 16 or a true 20 MHz, `clkphase` false or true, drive strength 0 to 3. The library sets the strength to 3 and, for some panel chips, forces `clkphase`: set both again after its start. By command, or one still picture in which each of the ten data and address lines has its own place, so that an open, joined or swapped line shows | M6, M8, first picture |
| T7 Six lines | R1, G1, B1, R2, G2, B2 (GPIO8, 10, 18, 17, 11, 16) as plain outputs, 1 MHz, all six by **one** register write for each edge. **OE high** (dark). CLK, LAT, A to D and LED data low. Drive strength 0 to 3 on all panel lines | M7 |
| T8 Light sensor | U8 with its automatic range. Panel black or white at 1.5 A, D2 off or white, by command | M11 |
| T9 Signal | Normal Wi-Fi on one access point and a fixed channel. Panel black or white at 0.5 A, by command; it also runs without a panel. Logs the signal strength once per second | M12 |

## What a home workshop cannot measure

| Wish | Needs | Next best |
|---|---|---|
| True height of the 1 ns spikes in M7 | 500 MHz scope, probe of 1 pF | The table for 100 MHz in M7, and the count of wrong pixels in M8 |
| Edge time of U3 (assumed 2 ns) | 500 MHz scope | On 100 MHz an edge at `U5.8` looks like 3 to 4 ns at drive 3 and like 5 ns at drive 0. Faster than 3 ns cannot be told apart |
| Current inside a row, and at plug-in | Current probe | `R19.1` in M2, the drop across F1 in M10 |
| Radio noise of the USB cable: about 3.6 uA near 100 MHz on a 1 m cable reaches the limit for homes (calculated) | Spectrum analyzer, 30 to 300 MHz, and a [clip-on core](#for-a-laboratory) | FM radio on a weak station, 3 m away, clock on and off at 10 and 20 MHz. If you hear it: a clip-on ferrite on the cable. This is a hint, not a pass |
| Static discharge | Discharge gun (IEC 61000-4-2) | None. **Do not use a gas lighter:** it can damage the board and proves nothing. Keep J6 empty and J5 covered |

### For a laboratory

**Before a production order,** on the clock in its case.

- **Static discharge,** contact and air, at the levels that IEC 61000-4-2 asks for in the target market. In this order: joint of the light shaft on the side of the antenna, the top slots next to it (x 27 to 30 and x 82), case screws;
  then USB shell, USER, both service holes, cover of the light shaft, the slot at the buzzer, the other slots. Wi-Fi signal (RSSI) at the same place before the test and after each of the first three.
  **Fail:** damage, a signal more than 3 dB weaker afterwards (our choice), or a fault that does not clear by itself or by a restart.
- **Radio noise on the cables:** wind 5 turns of thin wire on a clip-on ferrite core, close it around the USB cable 10 cm from J1, and connect the wire to a spectrum analyzer (30 to 300 MHz, 30 kHz bandwidth).
  Closed case, all cables fitted, one-pixel checkerboard at the final clock speed.
  1. First sweep with the clock unplugged: those lines are radio stations. Then with the clock on. Look closer at every new line above -82 dBm between 30 and 110 MHz.
  2. If there are any: try 10 MHz, then a clip-on ferrite on the USB cable. If the ferrite takes off 6 dB or more, ship one with each clock. Repeat on the J2 and J5 cables.
  - -76 dBm is about 3.6 uA. By calculation, a 1 m cable with that current reaches 150 uV/m at 3 m near 100 MHz, the limit in [47 CFR 15.109](https://www.ecfr.gov/current/title-47/section-15.109).
    The probe is not calibrated: this is a warning, not a pass. The 6 dB margin is our choice.

## Paper form

Only if you measure without the guided test. The expected values stand in the plan.

Date, room temperature and scope: ______________________ Panel's capacitance: ________ Supply used: ________

| Every board | Board 1 | Board 2 | Board 3 | Board 4 | Board 5 |
|---|---|---|---|---|---|
| Board number and MAC | | | | | |
| `TP1` to `TP3`, no power | | | | | |
| `TP2` to `D4.1`, no power | | | | | |
| `C1.1` to `TP1`, no power | | | | | |
| Current with RESET held | | | | | |
| +3V3 at `TP2` | | | | | |
| CC pin with voltage, supply A | | | | | |
| M2 GPIO9 at 0.5 A / 1.9 A | | | | | |
| M8 least steady time at 20 MHz, R1 / G2 | | | | | |
| M8 wrong pixels at 10 / 16 / 20 MHz | | | | | |
| M11 U8 at 10 / 100 lx | | | | | |
| M13 more current with the tone | | | | | |
| M2 black picture, cold: supply / GPIO9 | | | | | |
| M2 black picture, warm: supply / GPIO9 / seconds to settle | | | | | |
| M14 answer at 0x19 / taps felt of 20 | | | | | |
| Fast test: seconds / false alarms | | | | | |

| Boards 1 and 2 | Board 1 | Board 2 |
|---|---|---|
| M4 closed, 0.5 A: air / U2 / U3 / F1 / J1 | | |
| M4 closed, 1.0 A: air / U2 / U3 / F1 / J1 | | |
| M4 closed, panel's back at 0.5 / 1.0 A | | |
| M4 closed, 1.5 A: first limit, after how many minutes | | |
| M4 closed, 1.5 A by the line: air / panel's back / U2 / U3 / F1 / J1 | | |
| M4 closed, 2.1 A by the line: the same | | |
| M4 correction of the chip sensor | | |
| M4 panel's back minus corrected chip: closed 0.5 / 1.0 A; open 2.1 A | | |
| M7 `U5.11`, lines fall | | |
| M7 `U5.8`, drive 3 / 1: first spike, second spike | | |
| M7 `J4.13` after its falling edge, T6 | | |

| One board only (M: board 1; trials: 3, 4 and 5) | Result |
|---|---|
| M2 lit share / peak, white 2.1 A | |
| M3 lowest +5V, A, 2.1 A | |
| M3 lowest +5V, B, 2.1 A | |
| M3 lowest +5V, C, 1.2 A | |
| M6 R1 to clock edge, false / true | |
| M8 200 or 500 pictures per second, right answers of 10 | |
| M8 smallest brightness: level / good in the dark? | |
| M9 dip of +3V3 | |
| M10 rise time of +5V, highest | |
| M10 rise of +3V3, supply A / B / C | |
| M10 EN at 0.8 V after +3V3 at 2.8 V, A / B / C | |
| M10 HUB_OE late at plug-in | |
| M10 bad starts after gaps, of 60 | |
| M12 clock minus bare board: all / front / back | |
| M13 loudness at 10 cm / closed case at 1 m | |
| Trial +5V on GPIO9: largest error after the correction | |
| Trial 220 uF at C2: failures of 20, before / after; lowest +5V, A, 2.1 A | |
| Trial 33 ohm: `U5.11` before / after, wrong pixels | |

| Supply (M1), volts | None | 0.5 A | 1.0 A | 1.5 A | 2.0 A | 2.5 A | After 1 h at 2 A |
|---|---|---|---|---|---|---|---|
| A | | | | | | | |
| B | | | | | | | |
| C | | | | | | - | |

| Box with heaters (M5) | Panel plate | Board plate |
|---|---|---|
| Slots closed | | |
| Slots open, with the ring | | |
