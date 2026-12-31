# Thermal camera at the bench

**Optional.** The [test plan](prototype-test-plan.md) works without a camera. It shows where a fault is; the meter says that there is one. **All temperatures are calculated for a room of 25 C, nothing has been measured.** [Why, and how exact](prototype-test-models.md#thermal-camera).

## Set-up, before power

- **Emissivity 0.95.** Hold the camera 15 to 20 cm away, a little from the side: straight above, you see your own heat.
- **Matte tape on the tab of U2, the can of U3, the shell of J1 and the can of C2,** polyimide or black electrical tape. Without it these read far too cold.
- **Check the camera once:** a mug of hot water, a thermocouple on its outside under the same tape. More than 3 C apart: correct the setting.
- **Glasses on. Hands, leads and tools clear of the board,** above all of C2.

## A good board

![A good board, parts side, room 25 C, calculated. Bare metal without tape looks dark](thermal-camera.png)

## First power, step 1, through the 10 ohm resistor

**Read the meter first. Over 200 mV across the resistor: off at once.**
**40 to 100 mV:** watch for 1 minute. The whole board has one colour. A place more than 3 C warmer than the rest is a fault: off.

**The search after a bad reading is a second step:**

1. Power off. Measure the [resistance table](prototype-test-plan.md#1-before-power) again. Look at the direction of C2, D1, U4 and U5. One of them turned, or C2 damaged: do not switch on again.
2. Nothing found: once more through the 10 ohm resistor, for 1 minute at most. **C2 gets warm: off at once.**

## Hot places

Each row counts only in its own state. Room 25 C: add (room - 25 C) to every temperature. "Search" is the second step above.

| State | Hot place | Likely fault | What to do |
|---|---|---|---|
| Search | **Nothing, but about 5 V across the resistor** | Dead short on +5V: the camera cannot see it | Power off. Resistance table; look at J1, U4, U5, the legs of U2 |
| Search | Only U2, D4 dark | Dead short on +3V3 | Power off. `TP2` to ground; look at the legs of U2, then C4, C8, C17 |
| Search | C1, C3, C8 or another small part | Cracked or shorted | Power off. New part |
| Search | D1, U1, U4, U5 or D2 | Turned round, or shorted | Power off. Compare [its mark](../panel-verification.md#which-way-round-look-before-the-first-power). A chip that had power the wrong way: new one |
| Search | C2 | Turned or damaged | Power off **at once**. New C2 |
| Firmware runs, mode T0, no panel | U4 or U5 | Two outputs bridged | Power off. Beep test at J4, **and `R12.1` against `R17.1`:** those are `U5.11` and `U5.12`, which J4 does not show |
| No tone | BZ1 | Q1 bridged, or its input is high | Power off. `Q1.3` to `Q1.2` |
| 2.1 A through resistors at J2, board off the panel, 10 minutes | F1 or R18 over 50 C. (With the panel at 2.1 A, open on the table, a good F1 has 53, 43 to 75: no fault) | Bad joint | Millivolts at 2.1 A: `C1.1` to `TP1` 82 to 117, R18 about 21. More: solder again |
| Wi-Fi sends (T4), nothing at J2 and J6, board off the panel | U2 over 50 C. (Good: 34, 30 to 49) | Its wide tab is not soldered, or a load on +3V3 | Compare with another board. Then solder the tab |

**Never look for a short with the supply plugged straight into J1:** the spot can pass 250 C in 5 seconds.
**A normal picture is no proof.** It does not show one bad joint at J1 or J2, open parts, or wrong signals.
**It replaces no thermocouple of [M4](prototype-test-plan.md#m4-temperatures-at-three-loads):** a plug or a joint can go bad after the box is closed, and then only a probe sees it.
