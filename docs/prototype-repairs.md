# Prototype repairs

Dimensions and KiCad checks are for the board at `708ca34` (Dec 31, 2026). Nothing has been tried on a real board. Likelihood is an estimate. Before power, check for a short between `TP1` and `TP2`. If shorted, leave power off.
**After hot work at U2, U4 or U5** also repeat the [beep test](prototype-test-plan.md#1-before-power) "5 V beside a pin of U3" (`--redo near_5V` in the guided test): `TP1` to `TP2` does not show such a bridge. After U4 also leg `U4.16` against `U4.17` (`--redo pairs`).

- Switch off first, and obey the [six rules](prototype-test-plan.md#six-rules-that-protect-the-board). Steps and M numbers are those of the [test plan](prototype-test-plan.md).
- Places are x and y in mm from the panel's top left corner, board seen from the side with the parts, antenna up.
- **Iron** = fine soldering iron. **The tab of U2 and the shell of J1 need 65 W and a wide tip,** U2 also the board preheated to 80 C from below, off the panel (calculated). **Air** = hot air too. **Hard** = may cost a board.
- Order the spares for these repairs together with the boards: [the list](prototype-test-plan.md#loose-parts-and-spares).

| Fault | Likely | First sign and test | Smallest repair | Needs |
|---|---|---|---|---|
| **J4 does not seat** | High | Board rocks. Try J4 loose | Solder J4 last on spacers (7b). At the window's left edge, ground starts 0.50 mm in on both faces. File less than that. Stop at copper. Remove filings, inspect both faces for burrs, insulate exposed copper and check for shorts. Never round out the corner. +5V lies 1.15 mm from the upper left corner and 1.35 mm from the straight edge | Iron |
| **Polarity wrong** | Middle | Panel diode test or minus sign at step 8 | Reject a reversed panel. Move contacts only in a wrong cable. Repeat the cable and polarity tests before connecting it | By hand |
| Panel header has other pins | Low: standard | Wrong colours or rows at step 10b | Signals: pin map in the firmware; only OE must stay on `J4.15` (R5). Ground: pin header in J4's holes and 16 loose wires | Iron; bench only |
| **J1: bridge or dry joint** | Low to middle: contacts at 0.5 mm pitch. JLCPCB sets the paste openings itself | `R1.1`, `R2.1` wrong; no USB device | Flux and iron. J1 lost: USB-C socket board to `TP16` (4.6, 70.1) and `C1.2` (10.4, 70.0), load through `TP8` to `TP10` | Iron. New J1: hard |
| Part turned | Low | Hot part or over 200 mV across 10 ohm | Correct it before power. Replace if powered backwards | Air |
| D1, D5, D6 or U1 shorted | Low | `TP1`, `U3.4`, `TP13` or `TP16` near 0 ohm to `TP3` | Take it off. **Without U1, USB is cut:** use insulated wires from `U1.1` to `U1.6` and `U1.3` to `U1.4`, see proof 1 | Iron |
| F1 open | Low | D3 dark; `C1.1` to `TP1` over 1 ohm | [Find the short](../panel-verification.md#the-board-is-dead), then a new F1 | Iron |
| D4 dark | Low | `TP2` reads 3.3 V | Check R15 and D4 before replacing U2 | Iron |
| U2 hot, dead or not stable | Hot: middle. Otherwise low | `U2.2` over 110 C (M4); `TP2`; M9 | Slots open? Less current. 47 uF electrolytic across C4. New U2. Or take U2 off and wire a 3.3 V module to its pads: in (20.05, 17.6), ground (13.75, 15.3), out (20.05, 13.0) | Iron; U2 off: air |
| **Chip does not start** on some supplies | Middle | `TP12` against `TP2` (M10). `TP13` low: D6 or SW2 | Reset chip TLV803SDBZR in place of C6: leg 1, ground (28.0, 9.1); leg 2, reset (28.0, 11.2); leg 3, supply, bent up and by wire to `C8.1` (28.1, 6.0) | Iron |
| Panel not dark at start | Low. One weak 0.4 ms flash is normal | `TP4` low: check R5. Only `J4.15` low: check U4 | Repair R5 (10 kohm at 60.4, 26.05). Before replacing U4, power off and check continuity from `TP4` to the **leg** of `U4.4`. Resolder if open | Iron. U4 needs air |
| Buffers too slow | Low at 10 MHz, middle above | G1 and G2 fail first (M8) | Stay at 10 MHz. Not enough: 8 MHz, `clock 8` in the test firmware, 62.5 ns instead of 50 before the clock edge. [The clock's own firmware](../hub75-timing.md#expected-firmware-settings) needs a build flag. **Not the SN74AHCT245:** on this board its fast edges can make a wrong clock edge even at drive 1 (calculated, Dec 30, 2026) | - |
| **Noise gives false clocks** | Middle: rough model | Wrong pixels at 10 MHz too, fewer with one colour; M7 | Drive strength 1 (0 is no better) and `clkphase` false. 47 ohm in R17, if `J4.13` shows over 1.4 V after its falling edge (M7). 100 nF across pins 19 and 20 of U4 and U5. Last: 33 ohm in six lines, see proof 2 | Iron, microscope |
| Dead GPIO or no Wi-Fi | Low | Wrong at U3 itself | For one buffer input see below. **Never lift OE**. Otherwise replace U3 with J4 removed | Iron. U3 hard |
| Current sensor wrong | Spread: sure. Fault: low | Meter on R18 against `TP15` (M2) | Calibrate. R18 open: a new R18. A 0 ohm part (C2988666) gives panel power but no reading, and the test firmware then goes dark | Iron |
| U7: leg loose, or dead | Low | `TP15` near 0 V with a load, meter on R18 (M2). Board dark by itself | Flux, fine tip: only 0.35 mm between the lands. Beep `U7.1` to `R19.1`, `U7.2` to `TP3`, `U7.5` to `TP2`, `U7.3` to `TP1`, `U7.4` to `TP17`. All good: new U7 | Iron |
| Motion sensor U9 silent | Middle | No answer at address 0x19, but U8 answers at 0x10 | Reflow U9 with flux and hot air: its pads are under the part. Never refit a removed U9, take a new one (ST TN0018, p. 18). Without it: no tap, all else works | Hot air |
| Buzzer silent | Low | M13. No rise in current | Power off. Check R21 end to end (330 ohm) before Q1. Check BZ1's joints. D7's band goes left. During a tone expect 3.3 V at `BZ1.1` and 0.7 V pulses at `Q1.1` | Iron |
| Buzzer hums or heats in silence | Low | With power off, measure `TP2` to ground | If low, check `Q1.3` to `Q1.2` for a short. A short puts the 16 ohm coil across the supply. Lifting R21 cannot help. Clear the bridge or replace Q1. Otherwise check R22 and GPIO2 if `Q1.1` stays high | Iron |
| Light sensor U8 silent | Low | Identity fails at 0x10 | Power off. Unplug J5. Power up and check 3.3 V across `U8.2` (+) and `U8.3` (ground). Check SDA (`U8.4`) and SCL (`U8.1`) shared with U9, then R6 and R7 before blaming U3. Resolder loose U8 leads | Iron |

## One colour or line is missing

Mostly one loose joint (step 10b). Power off, `TP1` under 1 V, board off the panel. Meter on beep, from metal to metal, not pad to pad, without pressing. First `J4.4` against `TP3`: it beeps.
Then both halves of the line. **No beep: solder that end again.** Both beep: look for a bridge, then replace the buffer.

| Line | U3 to buffer | Buffer to J4 | Line | U3 to buffer | Buffer to J4 |
|---|---|---|---|---|---|
| R1 | `U3.12`, `U5.2` | `U5.18`, `J4.1` | A | `U3.8`, `U5.6` | `U5.14`, `J4.9` |
| G1 | `U3.18`, `U4.9` | `U4.11`, `J4.2` | B | `U3.20`, `U4.7` | `U4.13`, `J4.10` |
| B1 | `U3.11`, `U5.3` | `U5.17`, `J4.3` | C | `U3.7`, `U5.7` | `U5.13`, `J4.11` |
| R2 | `U3.10`, `U5.4` | `U5.16`, `J4.5` | D | `U3.21`, `U4.6` | `U4.14`, `J4.12` |
| G2 | `U3.19`, `U4.8` | `U4.12`, `J4.6` | CLK | `U3.6`, `U5.8` | `U5.12`, `J4.13`, through R17: its two joints too. With 47 ohm in R17 measure in ohm: 47 may not beep |
| B2 | `U3.9`, `U5.5` | `U5.15`, `J4.7` | LAT | `U3.22`, `U4.5` | `U4.15`, `J4.14` |

**One dead output, bench only.** On the fitted N8R2 with J6 empty, GPIO36 (`J6.2`) is free for any **one** of these inputs. Never use it on octal PSRAM modules. Leave `U4.4` (OE) on GPIO21 with R5.

- U4 legs 5–9 in order: LAT, D, B, G2, G1.
- U5 legs 2–9 in order: R1, B1, R2, B2, A, C, CLK, LED. For LED the leg `U5.9` needs its pull-down R13 too, but R13 cannot reach it: 3.85 mm away, the resistor is 2.0 mm long. Lift the signal end of R13 (`R13.1`), and join it to the lifted leg with a thin insulated wire.

Lift only that input and wire it to `J6.2`. Set the matching `PIN_*` to 36 in a repair build. For a colour, omit or rewrite the T7 code first. Its single register write only reaches GPIO0–31. Build and flash before fitting the panel.

Stop if alignment is off by over 2 mm, panel power was reversed, the antenna is misplaced or J1 shell pads are torn.

## Two proofs

1. **Insulate both U1 wires.** D+ crosses VBUS and D− crosses ground copper. With insulation, no shorts or opens.
2. **33 ohm in the six colour lines:** scrape only the 0.20 mm track. Ground copper lies under the ends of all six parts. Cut 0.5 mm out of each track and lay an 0603 across at R1 (36.7, 32.7), B1 (35.65, 35.25), R2 (35.65, 37.8), B2 (35.65, 40.3), G2 (43.25, 38.0) and G1 (42.1, 34.45, upright, 0.18 mm to the next pad).
   Inspect the surrounding mask under magnification. Before power, check **both ends of each resistor** to ground. Stop on any short. Do the [resistance and bridge checks](prototype-test-models.md#trial-33-ohm-in-the-six-colour-lines).
   With intact mask each line reaches J4 only through its resistor. Noise reduction is unproved.
