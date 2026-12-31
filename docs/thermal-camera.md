# Thermal camera at the bench

**Optional.** The [test plan](prototype-test-plan.md) works without a camera. It shows where a fault is; the meter says that there is one. **All temperatures are calculated for a room of 25 C, nothing has been measured.** [Why, and how exact](prototype-test-models.md#thermal-camera).

**Set the emissivity to 0.95.** Hold the camera 15 to 20 cm away, a little from the side: straight above, you see your own heat.
**Matte tape on the tab of U2, the can of U3, the shell of J1 and the can of C2,** power off, polyimide or black electrical tape. Without it these read far too cold.

![A good board, parts side, room 25 C, calculated. Bare metal without tape looks dark](thermal-camera.png)

**First power, step 1, through the 10 ohm resistor: the whole board has one colour.** Wait 1 minute. A place more than 3 C warmer than the rest is a fault. Wear glasses, and do not bend over C2.
**Meter first: over 200 mV across the resistor is a fault, also when the picture is dark.** Then switch off after this one minute.

| Hot place | Likely fault | What to do |
|---|---|---|
| **Nothing, but about 5 V across the resistor** | Dead short on +5V: the camera cannot see it | Power off. Resistance table; look at J1, U4, U5, the legs of U2 |
| Only U2, D4 dark | Dead short on +3V3 | Power off. `TP2` to ground; look at the legs of U2, then C4, C8, C17 |
| C1, C3, C8 or another small part | Cracked or shorted | Power off. New part |
| D1, U1, U4, U5 or D2 | Turned round, or shorted | Power off. Compare [its mark](../panel-verification.md#which-way-round-look-before-the-first-power). A chip that had power the wrong way: new one |
| C2 | Turned or damaged | Power off **at once**. New C2 |
| U4 or U5, after step 1, panel dark | Two outputs bridged | Power off. Beep test at J4 |
| BZ1, no tone | Q1 bridged, or its input is high | Power off. `Q1.3` to `Q1.2` |
| F1 or R18, over 50 C at 2.1 A with resistors | Bad joint | Millivolts at 2.1 A: `C1.1` to `TP1` 82 to 117, R18 about 21. More: solder again |
| U2, over 50 C with Wi-Fi | Its wide tab is not soldered, or a load on +3V3 | Compare with another board. Then solder the tab |

**Never look for a short with the supply plugged straight into J1:** the spot can pass 250 C in 5 seconds.
**A normal picture is no proof.** It does not show one bad joint at J1 or J2, open parts, or wrong signals.
