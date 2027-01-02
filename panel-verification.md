# Panel verification checklist

**Open this page to tick what has been measured:** panel and cable before we order, then the first board and the case, then what production needs.

- **Gate: no routing sign-off and no fab order until every row marked "Before the order" in the first two tables is confirmed in range, or the layout is updated to match.**
  Those are 17 rows, all under "Panel fit". The other 16 need a built board or the case: do them with the first board.
- **Measure with [panel day](docs/panel-day.md):** all 17, counted from the screw thread H1, and what happens when a number is out of range.
- **One exact panel model must be measured.** Another brand or revision restarts the check.

**Do not connect J2 until both polarity checks pass (#119).** Use a crossed C49384153: with the expected panel pinout, a straight cable reverses polarity and can destroy the panel.
**Latch toward you, openings up, count from the left** at both plugs: otherwise a good cable looks wrong and a wrong one good (JST's VH catalogue p. 3, side entry). The alternating wire colours do not show polarity.
The cable's drawing says 1.5 A, not whether per contact. We read it as per contact, so 3 A for two. Keep the 2.1 A firmware cap: the 4 A fuse F1 does not protect this cable.

**Places, limits and distances count in [placement-constraints.yaml](docs/placement-constraints.yaml).** Names such as `j4-pin-1` are its entries, each with its origin. `scripts/panel_check.py` has the panel zones again, and a test compares the two.
After measuring, change both (`basis: measured`), then run `uv run scripts/check.py` and the unit tests. If a part or the outline moves, that area needs [new routing](scripts/routing/README.md), which the scripts cannot do for this board.

Coordinates are panel rear-view millimetres: (0,0) is the panel's top-left corner seen from behind, x right, y down. "Photo" means scaled from the Waveshare rear photo, about +/-1 mm.
**Hold the panel with its back toward you and the white arrows up. Use the left data header**; the panel may print "J2" beside it, which is not our J2.

**Who ticks a row, and when:** the coordinator, with the owner's numbers, before the pull request that raises `VERSION` is merged. A later tick leaves "DO NOT ORDER YET" in the release notes.

Panel brand / model / revision: ____________  Measured on: ____________

Chip markings on the panel's back (some mean that this panel cannot be used: [table](hub75-timing.md#panel-limit)): ____________

## Panel fit

"Day 6" is row 6 of panel day.

| Done | Measure | Assumed (source) | Must hold | If out of range | When |
|---|---|---|---|---|---|
| [ ] | HUB75 header pin 1 position, relative to the inserts | `j4-pin-1` (photo) | Within its tolerance; day 6 | Move J4, then recheck the logo edge, U4, U5, R17, R12 and J2 | Before the order |
| [ ] | HUB75 orientation and pinout: key side, R1 at top left seen from behind, pin 8 to GND by continuity | `j4-direction` (standard pinout) | Exact match; day 3 | Stop. Rotate J4 or correct the schematic | Before the order |
| [ ] | J6 clearance to the panel PCB, frame and components with J4 seated | Unmeasured | Smallest gap, before fitting: short tails and solder joints clear the panel | Leave J6 empty | With the first board |
| [ ] | Header shroud outline | `tails-off-shroud` (photo; two later photos show only about 9 x 28, same middle) | Its **bottom edge** stays clear of the pads of J2, straight below it; day 6 | We move J2 down, or order one week later: [details](docs/panel-day.md#out-of-range-what-happens) | Before the order |
| [ ] | Shroud height and pin height above the panel PCB | Not known | Both fit the socket drawing; day 9. Confirm full seating on the first board | Choose another J4 socket | Before the order |
| [ ] | Frame depth behind the panel PCB | 11.5 to the panel's board (estimate) | **Before ordering:** frame to the floor of the shroud, day 9. J4 is soldered in place and takes up 1 | Thicker spacers, because the socket may be 8.7 high, or another J4 socket. **This does not hold up the order of the board.** Tick as soon as the depth is measured and the socket or spacers are chosen | Before the order |
| [ ] | Board-to-frame gap with J4 seated, at all pin tails and at the solder under the USB shell tabs (the tabs end inside the board) | 0.5 (`part-height`, assumed) | Nothing touches the frame | Taller socket, or spacers at the screws | With the first board |
| [ ] | Frame opening, left / top / right / bottom | `tails-in-opening` (photo) | Tails of J2 and J4 inside by its gap; day 10 | Move J2 or J4 so no tail is over the frame | Before the order |
| [ ] | Four screw insert centres, H1 to H4 | `screw-holes` (photo) | Within its tolerance; day 5. Even inside, reconstruct all centres from five spans and check them with the sixth, H3 to H4, before accepting | Remeasure. Then move or enlarge the holes and check nearby parts | Before the order |
| [ ] | Insert thread, usable depth, and height relative to the frame | M3; depth and height not known | M3, flush with the frame; day 11 | Screw length = usable depth + 1 (board 1.6 and spacer 0.5, less about 1 of reserve). **A longer one presses into the LED board.** Otherwise other holes or spacers | Before the order |
| [ ] | Studs or pins that stand above the frame, under the board: position, diameter and height | `stud-hole`: one, about 3 high and 2.5 to 3.4 thick. **Seen only in photos.** The side photo shows one like it on the opposite side | Within its tolerance, at most 3.4 thick; day 7. No other one higher than the board-to-frame gap | It may still fit ([real clearance](#real-clearance-at-the-stud-the-screws-and-j4)), or H5 can move: the owner decides, last on cutting the stud flush. With a stud under it the board does not lie flat, and J4 does not seat | Before the order |
| [ ] | Tallest panel part under the board. Look at the capacitor cans near (51, 26), (28, 42), (69, 55) and (89.4, 28.1) | Heights not known; positions from the photo. At the last one there is only ground copper within 7 | At least 1 mm below the lowest pin tail or solder on the board's back (our choice); day 9 | Taller socket and spacers | Before the order |
| [ ] | Screws for the four holes: type and head size | M3 pan, button or socket head; not chosen | Head 5.7 wide or less. **No metal washer, no flanged or hex head, not the panel's own magnetic screws.** At H2 (bottom left) a 7 mm washer reaches over +5V copper; only solder mask is between them | Other screws, or a nylon washer | Before the order |
| [ ] | Panel 5 V connector outline, with its plug fitted | `edge-off-5v-connector` (photo) | Its gap to `connector-window`; day 8. **With the 1.5 of `edge-off-5v-margin` an error of 1 mm still fits, more does not** | Move or enlarge the window | Before the order |
| [ ] | J2 plug outline when mated | x 26.4-42.2, y 67.6-80.9 (`j2-plug-room`, drawing) | Clear of the screw heads at H2 and H3 (9.8 and 24.9 from their centres) and of R18 (3.1 away), with room to pull the plug down. The plug of our cable is 16.44 wide by its drawing: x 26.07 to 42.51, so 0.3 less room on each side | Move J2 up or left | With the first board |
| [ ] | Panel 5 V connector orientation and polarity | Pins 1–2 +5 V, 3–4 GND (seller photo) | Confirm with a meter. Pigtail reaches J2 without a sharp bend | Stop and review polarity and cable fit | Before the order |
| [ ] | Pigtail length and J2-end housing | C49384153, 200 mm, VH (drawing) | VH 4-pin housing. The panel plug **fits through the window**, or goes in with the board fitted; day 18. The cable reaches J2 over the side with the parts, with room for spare length | Order or crimp a VH pigtail | Before the order |
| [ ] | Pigtail pin order, by continuity | **J2 pins 1–4 = GND, GND, +5V, +5V** (`label-j2`) | Unplug both ends. Use the meter on beep, one contact at a time. Latch toward you, openings up, count from the left at both plugs. Confirm J2 to panel continuity 1→4, 2→3, 3→2, 4→1 | Re-pin the housing or correct the schematic | Before the order |
| [ ] | Panel size and PCB edges | 160 x 80 (product page) | Day 13; antenna still fully above the board's top edge, not the panel's | Update the outline, window and case | Before the order |
| [ ] | Panel depth | `part-height` (product page) | The stack fits the case depth; day 13 | Deepen the case | Before the order |

### Real clearance at the stud, the screws and J4

The limits are what our check accepts. This is what really fits (mm, calculated Dec 30, 2026, with [JLCPCB's](https://jlcpcb.com/capabilities/pcb-capabilities) +0.13/-0.08 for the hole size
and +/-0.075 for its place; it has no own value for round holes without plating).

- **Stud:** (5.2 - 3.4) / 2 = 0.9 all round. Less 0.33 play at the screws (hole 3.53, M3 screw 2.87), 0.04 for a small hole, 0.08 for its place: **0.45 is left.** 0.3 left and 0.3 down together are 0.42, so they fit, and the check accepts them (owner, Dec 31, 2026). To the right and upwards it accepts 0.1; beyond that the hole can move.
- **Screws:** (3.4 - 3.0) / 2 = 0.2 at each hole, so a distance between two may be 0.4 off. With the worst hole (3.32, 0.075 off) and the thickest screw (2.98) 0.1 is left: just what the check accepts. If more is off, we move the holes.
- **J4:** its pins are 0.64 x 0.40 ([drawing](https://www.lcsc.com/datasheet/C30734.pdf)), 0.75 across the corners, in 1.0 holes: 0.12 all round, or 0.08 in a small hole (0.92). With 0.2 at the screws about 0.3; the check accepts 0.2. The 0.08 left at the end pins, 9.0 from the middle, allow a turn of 0.5 degrees: 0.25 over a box 28 long. How far the contacts of the panel's header give way is not known.

## Case fit

The case is not built, so its walls are assumed. Rules for it: [enclosure-requirements.md](docs/enclosure-requirements.md).

| Done | Measure | Assumed (source) | Must hold | If out of range | When |
|---|---|---|---|---|---|
| [ ] | Diffuser size | 170 x 90 (`inside-case`, assumed) | Covers the 160 x 80 panel | Resize the case | With the first board |
| [ ] | Diffuser spacing | 8 (`part-height`, assumed) | Chosen by eye on a lit panel; case depth still closes | Change the case depth | With the first board |
| [ ] | Tallest parts above the board | J2 with its plug 10.5, C2 7.7 (`part-height`, datasheets) | At least 1 mm to the case back | Deepen the case | With the first board |
| [ ] | Antenna tip above the panel edge and behind the panel PCB | 3.5 above, 13 behind (`antenna-clear`, estimate) | Espressif asks for 15 clear all round, so record the distance; the RSSI test below decides | Raise the antenna, or use the WROOM-1U | With the first board |
| [ ] | Antenna to the case top wall | 1.5 (`antenna-clear`, assumed) | No metal nearby; the RSSI test below decides | Raise the case top | With the first board |
| [ ] | Light shaft for U8 | Inside x 65.0 to 79.0, y -8 to 8.9, z 3.2 to 13.9 (`sensor-window`, calculated); [ENC-LIGHT-4 and -5](docs/enclosure-requirements.md#6-light) | The shade stands on the board all round U8 and touches no part. The shaft clears plug and wires of J5 and the tube for BOOT. Its opening is free | Move the shaft, or make it narrower | With the first board |
| [ ] | Service hole for BOOT, centred on SW2 | (73.3, 12.2) (layout); hole 2.6 with a guide tube, [ENC-OPEN-3 and -5](docs/enclosure-requirements.md#3-openings) | A blunt round toothpick (2.0 to 2.2), pushed in straight, clicks the button after 0.25. No cable crosses the hole (5 V pigtail, STEMMA QT) | Move the hole, lengthen the tube, or tie the cable back | With the first board |
| [ ] | Service hole for RESET, centred on SW3 | (5.6, 8.9) (layout) | As for BOOT | As for BOOT | With the first board |
| [ ] | Wall to button top, for both holes | 10.9 from the inner face of the case back, 13.9 from the outer (assumed) | Tube ends 1.0 above the button and touches no part | Change the tube length | With the first board |
| [ ] | STEMMA QT cable at J5 (prototypes) | Plug 6.3 above the board (datasheet), so about 5 is left for the bend (assumed) | Wires bend right or down without strain, away from the antenna, the light shaft (its inside ends 4.6 to the left) and the hole for BOOT (10.5 to the left) | Tape the cable down | With the first board |
| [ ] | J2 plug end to the case bottom wall | 4.1 (`j2-plug-room`, assumed), about 9.1 with the deeper case. **Decided Dec 25, 2026 (owner): J2 stays, and the case gets about 5 more at the bottom** | Cable bends without straining the crimps | Add more depth at the bottom of the case | With the first board |
| [ ] | USB-C face to the case outside | 4 (assumed) | The bundled cable's plug seats fully | Recess the wall further | With the first board |
| [ ] | USER button tip to the inner wall, at y **19.0** on the left side | 1.0; tip 1.7 above the board, travel 0.2 (datasheet, assumed case) | Plunger has free play at rest, a soft tip and no hard stop ([ENC-OPEN-2](docs/enclosure-requirements.md#3-openings)) | Adjust the plunger | With the first board |

## Fab quote

- [x] Assembly type: JLC Standard. JLC lists U3 and D2 as "Standard Only" parts (Dec 23, 2026).
- [ ] JLC Standard accepts parts past the board edge: U3 and J1.
- [ ] J4 is excluded from assembly and the order stays one-sided.
- [ ] If any answer is no: compare PCBWay before changing the layout.

## Bring-up

Do this on every new board, in this order. Tick the rows for the first board, and record the others in the batch table. It does not gate the first order.
Pads are written part.pin and are all on the side with the parts, so they can be reached on the panel with the case open. **If a reading is wrong, switch off and find the cause before the next step.**

What to measure after that on the first boards: the [test plan](docs/prototype-test-plan.md). M1 to M14 below are its measurements.

### Never two 5 V supplies, never a live plug

- **Never have a bench supply on TP1 and a USB cable in J1 at the same time.** F1 joins them and there is no diode, so the bench supply feeds back through the fuse into the computer.
- To use a computer without USB power, connect a 3.3 V serial adapter to TP8 to TP10, without its supply wire and with 1 kohm in both data wires. **Board power first, adapter last; remove the adapter first.** It would feed a board without power through U3.
- Never feed TP2 (+3V3).
- **Remove USB and bench power before you plug or unplug J2 or J4, and never power the board with J4 on the panel and J2 unplugged.** The buffers would feed the panel through its signal inputs.

### Which way round: look before the first power

Every new board, before step 1 below. Hold the board with the parts toward you and the antenna up. **If one part is turned, do not switch on.** These are the 22 parts that
`scripts/fab_outputs.py` counts as polarised. `renders/ibom.html` shows where they are. Directions: the board file. Marks: the makers' drawings at LCSC.

| Part | Mark on the part | Points to | Drawing |
|---|---|---|---|
| C2, bulk capacitor | Coloured segment on top = **minus**. The base has two cut corners on the plus side | Segment **right**, cut corners left, at the printed "+" | C5246507 p. 7 |
| D1, surge clamp | Band = cathode (+5V) | **Right** | C193402 p. 1 |
| D2, RGB LED | One cut corner = pin 3 (GND) | **Upper left**, as the cut corner of the printed outline. The printed "1" is at the opposite corner | C22461793 p. 11 |
| D3, 5 V light | Two green marks at one end = cathode (GND) | **Left** | C84256 p. 2 |
| D4, 3.3 V light | As D3 | **Right**: the other way than D3 | C84256 p. 2 |
| U1, USB clamp | Dot = pin 1 | **Upper left**, at the printed triangle | C7519 p. 12 |
| U2, 3.3 V regulator | Wide tab = GND. Marking **GH14F**; GH12E is the version with another pin order | Tab **left**, three legs right | C460314 p. 5 |
| U3, radio module | Antenna end, without the metal can | **Up**, past the board edge | C2913204 p. 29 |
| U4, buffer | Notch in one short end, or a dot = pin 1 | Notch **right**, pin 1 upper right, at the printed triangle | C5979 pp. 3, 10 |
| U5, buffer | As U4 | As U4 | C5979 |
| U8, light sensor | Four leads on one long side; clear body, light spot on top | Leads **down**, pin 1 (SCL) left, at the printed dot | C1850416 (Vishay 84286 rev 1.8 pp. 1, 10) |
| U9, motion sensor | Dot on top = pin 1 (SCL). The pads are under the part | Dot **lower left**, at the printed dot | C189624 (ST LIS2DW12 p. 4) |
| BZ1, buzzer | Sound port in one side. The two leads are on the side opposite to it | Port **down**, to the bottom edge. The plus lead is upper right, at the printed "+" | C49246948 p. 2 |
| Q1, switch of the buzzer | One leg on one side, two on the other | Single leg **left** | C2150 p. 1 |
| D7, diode of the buzzer | Band = cathode (+3V3) | **Left** | C81598 p. 1 |
| U7, current amplifier (prototypes) | Three legs on one side, two on the other | Three legs **left**, two right | C2059691 p. 38 |
| J1, USB-C | Opening | **Left**, at the board edge | C165948 |
| J2, panel power | Opening for the plug | **Down**. Pin 1 (GND) is the square pad, left | C157996 p. 1 |
| J5, STEMMA QT (prototypes) | Row of four contacts on one side, two wide pads on the other. The opening faces you | Contacts **left**, pin 1 (GND) at the top | C160390 p. 2 |
| SW1, USER | Button | **Left**, at the board edge | C110293 p. 2 |
| SW2, BOOT | None. The legs leave left and right | Half a turn changes nothing: each pair of legs is joined inside. A quarter turn does not fit the pads | C318884 |
| SW3, RESET | As SW2 | As SW2 | C318884 |

The other parts work either way round, also D5 and D6: they clamp both polarities, whatever band they show.

### Power-up order

1. No power, no panel. Measure resistance to ground on VBUS_RAW, +5V, +5V_PANEL and +3V3. No short; the reading climbs while the capacitors charge.
2. Before each connection, measure voltage and polarity at the ends of the leads, and set the supply's overvoltage protection to 5.5 V if it has one. Bench supply on TP1 (+) and TP3 (-): 5.0 V, limit 50 mA, through one 10 ohm resistor.
   **No bench supply:** a USB supply and one 10 ohm resistor, [first power, step 1](docs/prototype-test-plan.md#2-first-power). Hold RESET: about 4 to 10 mA (calculated). Above 20 mA, look for a short or a turned part. +3V3 always comes up together with +5V.
3. Bench supply off and **disconnected**. Then USB: first the bundled supply, then a computer. Load the firmware: see "Programming".
4. Power off. Solder J4 in its place, screwed to the panel: [first power, step 7b](docs/prototype-test-plan.md#without-the-panel). **First do steps 7c to 8 of the test plan**, then fit the board on the panel and plug in J2. Power on, and repeat the supply rows.

| Done | Net | Probe | Ground | Expect | If it is wrong |
|---|---|---|---|---|---|
| [ ] | VBUS_RAW | TP16 | C1.2 | About 5 V; 4.7 V or more with the panel at 2.1 A. By calculation an ordinary 5.0 V supply with 1 m of 22 AWG gives only 4.55 V there, and a 5.1 V supply with 1.5 m of 18 AWG 4.76 V | Other cable or supply. Near 0 V, or the supply restarts: a short before F1 (C1, U1, J1), or behind it, which F1 does not clear on a 3 A supply. Switch off and measure both nets to ground |
| [ ] | CC1, CC2 | R1.1, R2.1 | R1.2, R2.2 | One of them 1.31 to 2.04 V with a USB-C supply of 3 A, the other near 0 V. 0.70 to 1.16 V means 1.5 A, 0.25 to 0.61 V less. **With a USB-A supply the cable makes this voltage, about 0.42 V, whatever the supply can give**: measure the supply itself (M1) | Both near 0 V: J1 solder. Too low with a USB-C supply: it is [too weak for the panel](hub75-timing.md#weak-supply-the-rule-for-the-firmware) |
| [ ] | +5V | TP1 | TP3 | D3 lit. As VBUS_RAW without the panel, about 0.1 V lower at 2.1 A, up to 0.14 V at a Wi-Fi peak. Never below 4.5 V, the minimum of U4 and U5 | VBUS_RAW is there but +5V is not: F1 is open, or its solder. Power off, C1.1 to TP1 must read under 1 ohm. **Find the short before you replace the fuse**. Otherwise D1 or C2 turned |
| [ ] | +5V_PANEL | TP17 | J2.2 | As +5V; from TP1 to TP17, about 24 mV at 2.1 A, of which R18 is 21 | R18 solder |
| [ ] | +3V3 | TP2 | D4.1 | D4 lit. 3.25 to 3.35 V with RESET held | U2, or a short on +3V3: U2 then gives only about 50 mA |
| [ ] | EN | TP12 | SW3.3 | 3.3 V; 0 V with RESET pressed; 2.5 V about 14 ms after release | R3, C6, SW3 |
| [ ] | BOOT_IO0 | TP13 | SW2.4 | 3.3 V; 0 V with BOOT pressed | R4, SW2 |
| [ ] | HUB_OE_MCU | TP4 | U4.10 | 3.3 V from power-up until the firmware starts, also in download mode | R5; a short beside U4.4 |
| [ ] | HUB_OE | J4.15 | J4.16 | About 5 V while TP4 is high | U4 solder and supply |
| [ ] | UART_TX | TP8 | TP10 | 3.3 V idle; boot text after RESET, at 115200 baud | U3 solder |
| [ ] | UART_RX | TP9 | TP10 | 3.3 V, from the chip's own pull-up | U3 solder |
| [ ] | USB_DP | U3.14 | TP3 | The computer finds a "USB JTAG/serial" device. Only if it does not: about 3 V here. **Not at U1**: its 5 V pin is 0.35 mm beside the data pins | Hold BOOT while plugging in. Then U1, J1, the cable |
| [ ] | HUB_CLK | J4.13 | J4.16 | With firmware running, a clean 0 to 5 V square wave; no fixed level before | `hub75-timing.md` |
| [ ] | RGB_DIN | R12.2 | J4.16 | 0 V until the firmware drives the LED, then 5 V pulses of 0.3 or 0.9 us | R13, U5 |
| [ ] | I2C_SDA, I2C_SCL | J5.3, J5.4 | J5.1 | 3.3 V idle. **With firmware, U8 answers at address 0x10**, and its register 7 reads 0xC481. Nothing else at 0x10 may be on J5 | R6, R7; U8 turned, or a solder joint |
| [ ] | MOTION_INT | U3.39 | U3.40 | Under 0.4 V at rest once the firmware has set up U9, 3.3 V at a tap. U9 answers at address 0x19: M14 | U9's joints, which are under it |
| [ ] | BUZZER | R22.1 | R22.2 | 0 V, also in download mode. Pulses of 3.3 V only during a tone: M13. **Never steady 3.3 V**: the coil gets hot | R22; the firmware |
| [ ] | PANEL_I | TP15 | J2.1 | 0 to 35 mV without the panel, and up to 85 mV as GPIO9 shows it; 1.05 V, +/-0.07, at 2.1 A | U7, R18, R19 |

`scripts/tests/test_bringup.py` compares pads and grounds with `netlist-check.txt`, but not the expected values: recalculate them when a part value changes.

### The board is dead

**Switch off.** Remove the serial adapter first, then USB and bench power. **Wait until TP1 is below 1 V before handling J2 or J4.** Never feed TP1 to bypass F1. Never power the board with J4 on the panel and J2 unplugged.

1. Measure resistance from TP1 to TP3. Wait while C2 charges from the meter. A short stays at a few ohms or less.
2. Disconnect **both J2 and J4** and repeat, even if F1 is intact. If the short clears, leave both disconnected and [retest the panel and cable](docs/prototype-test-plan.md#1-before-power).
   Reject a panel with reversed polarity; move contacts only in a miswired cable. Keep the panel off the board until both pass again, including the step 8 polarity check.
3. If the short stays, check D1 and C2 on +5V. Check C1.1 to C1.2 for a short before F1 (C1, U1, J1). Measure C1.1 to TP1: under 1 ohm means F1 conducts, open means a bad joint or a blown fuse.
   **Find and clear any short first.** Then repair the joint or fit the fuse in [BOM.md](BOM.md).
4. Once the board passes the unpowered checks, try USB alone with the panel removed. D3 dark? Check VBUS_RAW, F1, D3 and R14. D3 lit? Check +3V3. If TP2 reads 3.3 V but D4 stays dark, check R15 and D4.
5. Reconnect only after the board, cable and panel pass: switch off, wait for TP1 below 1 V, and fit both J4 and J2 before power.

Other faults of a prototype: [`docs/prototype-repairs.md`](docs/prototype-repairs.md).

### Supply tests

One board is enough. Expected values are calculated.

- [ ] Attach, with the panel fitted: scope on C1.1 and TP1 (M10), with the bundled supply and with a laptop. Write down the values of the panel's capacitors: they charge through F1. Each rises once, and the supply or port does not restart. If it does: eFuse with soft-start in rev B.
- [ ] 5 V droop: scope on TP1 while the panel switches from black to white at the 2.1 A cap. Never below 4.5 V. If it is lower: a shorter or thicker cable, a 5.1 V supply, or a lower cap. A larger C2 does not help: 1000 uF gains 12 mV. Expected values: M3.
- **Set-up for the next three tests (F1, J6, U2). Never 2.1 A in the closed case:** the panel's back reaches its stop first ([M4](docs/prototype-test-plan.md#m4-temperatures-at-three-loads)).
      Board open on the table, **panel off**. On the cut J2 cable of M2: three 10 ohm and two 15 ohm resistors side by side, together 2.0 to 2.1 A, on a tile away from the board.
      Supply A, radio at full power (T4, after "allow"). Three runs of 30 minutes: no load on J6, 0.20 A on pins 15/16, 0.15 A on pins 11/12. The warm case is then calculated, with the 2.1 A line of M4.
  - **2.1 A is not safe in a closed case without slots:** the air beside F1 gets 71 °C (60 to 85) in a room at 25 °C, over the 64 °C of F1 and the 57 °C with a load on J6.
    So the slots are a must, and the firmware needs its [rule](docs/heat-tool.md#a-rule-for-the-firmware), or a cap of 0.5 A. First limits without slots in M4. Expected: panel's back at 1.2 A, 57 °C at 1.3 A, 64 °C at 1.7 A, and less in a warmer room.
    With the slots of M5 the air stays at 41 °C (38 to 56), and only the panel's back is over its limit.
- [ ] Fuse F1. In the three runs, measure the C1.1 to TP1 drop. Expect roughly 0.10 V without an add-on, up to 0.14 V at Wi-Fi peaks, or about 0.15 V with 0.20 A on J6. It must be stable; repeat attach with the actual add-on capacitance.
      Then compare the air beside F1 from M4 with its limits: below 64 °C without J6 load; with 0.20 A extra below 57 °C, and at 55 °C average ≤2.56 A and peak ≤2.74 A ([F1 table](docs/design-decisions.md#circuit)). If hotter, overloaded or still rising, stop and request a lower panel cap.
- [ ] J6 voltage. In the two runs with a load, monitor pins 15/16 and pins 11/12 against pins 13/14 throughout, including Wi-Fi peaks. Require ≥4.5 V and ≥3.2 V in the warm case. It takes about 0.05 V and 0.01 V more there, so require **≥4.55 V and ≥3.21 V on the table**.
- [ ] U2 temperature. Monitor the SOT-223 case at the grounded tab during all three runs, and note how much the load on pins 11/12 adds (about 8 °C). Add this to the tab in the closed case at 2.1 A from M4 (91 °C, 79 to 107). Require a stable reading and a sum
      below 110 °C. Write down the voltage across U2. Stop on excess temperature or voltage failure.
      The chip is then at most 119 °C with 1.2 V, 121 °C with 1.53 V and 127 °C with 2.2 V across U2 (5.5 V at J1) at 0.50 A; its limit is 150 °C. That is [an estimate](docs/heat-tool.md#reading-the-result), not a guaranteed bound.
- [ ] Dark start: with the panel fitted, 20 power-ups and 20 resets. The panel stays dark until the firmware starts, except for one weak flash of under 1 ms at power-up (0.4 ms at most by calculation, Dec 30, 2026). At a reset it stays fully dark. Any other light: check R5, and TP4 with a scope (M10).

## Programming

Load the firmware **before J4 is soldered and before the board goes on a panel**. In USB download mode the chip drives some pins itself. GPIO21, panel OE, is only an input then, and R5 holds it high, so the panel should stay dark
(ESP32-S3 reference manual v1.8, table 33.4-2). Not tested yet: see below.

1. Hold BOOT, plug in USB, release BOOT. The first load needs this. Later loads need it only if the computer does not find the board.
2. Load the firmware with esptool. Then press RESET, or unplug USB and plug it in again: after a start with BOOT, esptool's normal reset does not leave download mode.
3. Read the module's MAC with `esptool read-mac` (`read_mac` before version 5).
4. Write the board number, the MAC, the firmware version and the result in the batch table.

- **Recovery** from any bad firmware: steps 1 and 2. In the closed case, touch the metal of the USB socket first, hold BOOT with a blunt round toothpick (no wire: static), and unplug and plug USB instead of RESET.
- USB broken: 3.3 V serial adapter on TP8 (TX), TP9 (RX) and TP10 (GND), then hold BOOT and press RESET. Heed [the warning about supplies and adapters](#never-two-5-v-supplies-never-a-live-plug).
- **Never burn the eFuse `DIS_DOWNLOAD_MODE`.** It removes every way to recover.

Tests, on one prototype:

- [ ] Recovery in the closed case: load a firmware that switches USB off, then recover with one toothpick. If it fails: check the BOOT hole and tube.
- [ ] Panel in download mode: it stays dark, and TP4 reads 3.3 V. Note the 5 V current. Then RESET without BOOT. If it lights, keep to "load first", and do not leave it in this mode.

## Prototype tests

These need a built board, so they gate the production run, not the first order.

- [ ] Wi-Fi RSSI in the closed case with the panel lit, compared with a bare module in the same place: M12.
- [ ] The light sensor U8 against a reference at the front of the clock: at several wall distances, after warm-up, and with D2 on and off: M11.
- [ ] Panel current: M2. Calibrate GPIO9 (TP15) with resistors on J2 at about 0.5 and 1.9 A: a meter in the panel lead lowers the panel's voltage and changes the current. Expect 0.5 V per A. Then the peak current.
- [ ] Clock at J4 pin 13 with R17 = 0 ohm: `hub75-timing.md`. Then `clkphase` (M6), noise and drive strength (M7), speed (M8).
- [ ] +3V3 at the radio module during a Wi-Fi burst, at full power: M9, with the scope across C7. Pass: it never goes below 3.0 V, the module's minimum; the dip should stay below about 0.15 V; about 0.03 V is expected (calculated). Repeat it with 4.75 V at J1 and the panel lit at the 2.1 A cap.
- [ ] Static discharge on the clock in its case, contact and air (IEC 61000-4-2): [order and limits](docs/prototype-test-models.md#for-a-laboratory).
- [ ] Fast +5V ripple at the buffers while the panel shows a changing picture. Scope at pin 20 of U4 and of U5, ground spring on pin 19 beside it. Write down the ripple; never below 4.5 V, and no extra clock edges at J4 pin 13. If it is worse: solder 100 nF across pins 19 and 20.
- [ ] Radio noise on the cables, before a production order. **Needs a spectrum analyzer:** [steps and limits](docs/prototype-test-models.md#for-a-laboratory).
- [ ] The buzzer: current, loudness and heat, open and in the closed case: M13.
- [ ] The motion sensor: answer, position, taps and false taps, on all boards, because its joints cannot be seen: M14.
- [ ] SW1 solder joints: four pads are shorter than Alps' pattern.

## Prototype batch record

**All five boards get the 74HCT245 (C5979).** None gets the SN74AHCT245DWR (C94773): **by calculation (Dec 30, 2026) it can make a wrong clock edge on this board even at drive 1** (`hub75-timing.md`).
Compare it only on the bench, and only if the owner asks. The board number is the one the fab prints: numbers can have gaps, so copy it.

| Board number | Module MAC | Firmware version | Bring-up result | Buffer | Fitted options (R17 value, J5) |
|---|---|---|---|---|---|
| | | | | | |
| | | | | | |
| | | | | | |
| | | | | | |
| | | | | | |

Loose parts and spares are ordered together with the boards, not before: [the list](docs/prototype-test-models.md#loose-parts-and-spares).

## Before production

Check these in the firmware and its written procedures before a production run.

**A "no" fails the row**, and so does a method that is not written down.

| Done | Question |
|---|---|
| [ ] | Watchdog: is it on in the release build, and does a forced hang of the main loop with the panel lit reset the board (`CONFIG_ESP_TASK_WDT_PANIC`)? A warning, or a panel that stays lit, is not enough |
| [ ] | Watchdog feed: is it fed only from the main loop, after the display refresh and the other critical work have advanced, and never by an interrupt or a timer callback? |
| [ ] | Buzzer: does each tone end by itself, also if the main loop hangs, so that GPIO2 is never high for more than 1 s? |
| [ ] | Brownout detector: is it on in the release build (`CONFIG_ESP_BROWNOUT_DET`), at 2.84 V or higher (our choice)? |
| [ ] | ADC calibration: does the firmware read ADC1 through ESP-IDF's calibration functions, and does TP15 agree with a meter at two voltages? Raw counts fail |
| [ ] | ADC range: does the firmware treat clipped readings (PANEL_I near 0 V) as "below" the range, never as a measurement? |
| [ ] | Updates over the air: does the partition table have two app slots, each with room for today's image to grow? |
| [ ] | Secure Boot v2: is it on, are images signed, and is it written down who holds the private key? |
| [ ] | Flash encryption: is it on, in release mode? |
| [ ] | NVS encryption: is it on, because it holds the Wi-Fi password? |
| [ ] | eFuse practice: is the whole procedure written down, was it run on test units first, and does it leave `DIS_DOWNLOAD_MODE` alone? |
| [ ] | Factory programming: is it written down how the factory loads the firmware (USB, or a fixture on TP8, TP9, TP10, TP12, TP13 and power), and was it tried on a real board? |
| [ ] | FCC filing: do the module's FCC ID, its antenna types and its highest gains cover the fitted antenna? |
| [ ] | Emissions: is a test of the unintentional emissions of the finished product budgeted? (An RF exposure review is needed only if the product becomes handheld or worn.) |

## Hand-assembly note

SW1 is specified for reflow only. On a hand-assembled board, reflow it with hot air or a plate, or leave it off and wire a button to BTN_USER and GND.
