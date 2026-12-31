# Prototype repairs

**Every board fault that we expect can be repaired.** Only a board that does not fit the panel is lost. Nothing here has been tried on a real board: likelihood is a judgement, and
"proof" means KiCad's own check on a copy of v0.1.0-alpha.13 (Dec 30, 2026).

- Switch off first, and obey the [five rules](prototype-test-plan.md#five-rules-that-protect-the-board). Steps and M numbers are those of the [test plan](prototype-test-plan.md).
- Places are x and y in mm from the panel's top left corner, board seen from the side with the parts, antenna up.
- **Iron** = fine soldering iron. **Air** = hot air too. **Hard** = may cost a board.
- Order the spares for these repairs together with the boards: [the list](prototype-test-plan.md#loose-parts-and-spares).

| Fault | Likely | First sign and test | Smallest repair | Needs |
|---|---|---|---|---|
| **J4 does not seat**, or the window is off | **High:** the frame looks 11.5 mm deep, J4 gives about 11 | Board rocks. Try J4 loose in the panel | Solder J4 last, in its place (step 7b), up to 1 mm higher on spacers. The +5V copper is 1.15 mm from the window’s upper left corner and 1.35 mm from the straight left edge. File the edge by at most 0.8 mm, leaving at least 0.55 mm even at the corner. Do not file the corner further or round it outward | Iron |
| **Cable or panel polarity** | Middle: seller photo | Diode test of the panel; minus sign at step 8 | Move the contacts in the cable's housing | By hand |
| Panel header has other pins | Low: standard | Wrong colours or rows at step 10b | Signals: pin map in the firmware; only OE must stay on `J4.15` (R5). Ground: pin header in J4's holes and 16 loose wires | Iron; bench only |
| **J1: bridge or dry joint** | Middle: the paste is as wide as the pads | `R1.1`, `R2.1` wrong; no USB device | Flux and iron. J1 lost: USB-C socket board to `TP16` (4.6, 70.1) and `C1.2` (10.4, 70.0), load through `TP8` to `TP10` | Iron. New J1: hard |
| Part turned | Low, if you compare with JLCPCB's preview | Over 200 mV at the 10 ohm resistor; hot part | A new part, not the old one | Air |
| D1, D5, D6 or U1 shorted | Low | `TP1`, `U3.4`, `TP13` or `TP16` near 0 ohm to `TP3` | Take it off. **Without U1, USB is cut:** wire `U1.1` to `U1.6` and `U1.3` to `U1.4`, see proof 1 | Iron |
| F1 open | Low | D3 dark; `C1.1` to `TP1` over 1 ohm | [Find the short](../panel-verification.md#the-board-is-dead), then a new F1 | Iron |
| U2 hot, dead or not stable | Hot: middle. Otherwise low | `U2.2` over 110 C (M4); `TP2`; M9 | Lower cap or slots. 47 uF electrolytic across C4. New U2, or a 3.3 V module: in (20.05, 17.6), ground (13.75, 15.3), out (20.05, 13.0) | Iron; U2 off: air |
| **Chip does not start** on some supplies | Middle | `TP12` against `TP2` (M10). `TP13` low: D6 or SW2 | Reset chip TLV803S in place of C6: ground (28.0, 9.1), reset (28.0, 11.2), supply by wire to `C8.1` (28.1, 6.0) | Iron |
| Panel not dark at start | Low. One flash of 0.4 ms is normal | `TP4` low: R5. Only `J4.15` low: U4 | 10 kohm on top of R5 (60.4, 26.05), or a new U4 | Iron; U4: air |
| Buffers too slow | Low at 10 MHz, middle above | G1 and G2 fail first (M8) | Stay at 10 MHz, or go lower. **Not the SN74AHCT245:** on this board its fast edges can make a wrong clock edge even at drive 1 (calculated, Dec 30, 2026) | - |
| **Noise gives false clocks** | Middle: rough model | Wrong pixels at 10 MHz too, fewer with one colour; M7 | Drive strength 1 (0 is no better) and `clkphase` false. 47 ohm in R17, if `J4.13` shows over 1.4 V after its falling edge (M7). 100 nF across pins 19 and 20 of U4 and U5. Last: 33 ohm in six lines, see proof 2 | Iron, microscope |
| Dead GPIO, or no Wi-Fi | Low | Wrong at the chip's own pin | Lift the buffer's input leg and wire it to a J6 hole. Or a new U3 | Iron. U3: hard, only without J4 |
| Current sensor wrong | Spread: sure. Fault: low | Meter on R18 against `TP15` (M2) | Calibrate. R18 open: a new R18. A 0 ohm part (C2988666) gives panel power but no reading, and the test firmware then goes dark | Iron |
| Motion sensor U9 silent | Middle | No answer at address 0x19, but U8 answers at 0x10 | Reflow U9 with flux and hot air: its pads are under the part. Without it: no tap, all else works | Hot air |
| Buzzer silent | Low | M13: no tone, current does not rise | Tone on: `BZ1.1` 3.3 V, `R21.1` half of 3.3 V on average, `Q1.1` pulses of 0.7 V. Then Q1, D7 turned, the joints of BZ1 | Iron |
| Buzzer hums, or gets hot in silence | Low | `Q1.1` over 0.5 V with the firmware silent | Reset first. Then lift R21: the buzzer is off for good | Iron |
| Light sensor U8 silent | Low | T0 does not find address 0x10. Nothing on J5 | Low level at `U8.4` and `U8.1` (M11). Reflow its four leads, or turn it. R6 and R7. A new U8. Without it: a fixed brightness | Iron |

**Cannot be saved:** a board more than about 2 mm off the panel, a panel fed backwards, a wrong place of the antenna, torn shell pads of J1.

## Two proofs

1. **U1 taken off, two wires instead:** no short and no open net, but a bare D+ wire touches VBUS, which passes between the pads, so **use insulated wire**.
2. **33 ohm in the six colour lines:** cut 0.5 mm out of each track and lay an 0603 across at R1 (36.7, 32.7), B1 (35.65, 35.25), R2 (35.65, 37.8), B2 (35.65, 40.3), G2 (43.25, 38.0) and G1 (42.1, 34.45, upright, 0.18 mm to the next pad);
   no short, no open net, and each line reaches J4 only through its resistor, but this does not prove that the noise goes away.
