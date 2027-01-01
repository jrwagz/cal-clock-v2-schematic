# Board test firmware

For testing a new clock board, not the clock itself. Ten modes, T0 to T9, for the measurements M1 to M14 of
[`docs/prototype-test-plan.md`](../../docs/prototype-test-plan.md). It has never run on a real board.
**It always starts dark, and only a command or the USER button lights the panel.**

## Load it

You need a computer with [uv](https://docs.astral.sh/uv/), and a USB cable (tried on macOS only). Do the first load with the board **off the panel**.

1. Hold BOOT, plug the board into the computer, release BOOT. (Later loads work without BOOT.)
2. In this folder: `./build.sh upload`. It refuses if more than one USB serial port is there, also an adapter: then `./build.sh upload PORT`. The first build needs the internet: 1 to 3 minutes if PlatformIO is already on the computer, otherwise about 5 minutes and 4 GB.
3. Press RESET.
4. 3.3 V serial adapter with 1 kohm in both data wires: RX to `TP8`, TX to `TP9`, ground to `TP10`. **Leave its supply wire off. Board power first, adapter last;
   adapter off first, then the power.**
5. `ls /dev/cu.*`, then `./build.sh monitor /dev/cu.usbserial-XXXX`. Press RESET: "Dark, mode T0" appears, then one line per second.
   The same text also comes over the USB cable of step 1 (`/dev/cu.usbmodem...`); only the text of a crash does not.
6. `board 1` (to 5), then calibrate GPIO9 (below).

A computer port may give only 0.5 A. **Use supply A for every lit mode**, and only one 5 V source at a time.

## Commands

| Type | It does |
|---|---|
| `t0` or `off` | Dark at once, lines still, radio off |
| `t1` | Black picture, panel running. Any light is a fault |
| `t2 1.0` | Climbs to white at 1.0 A (0.1 to 2.1; 0.5 without a number), then holds. `t2 0.5 red`, `green`, `blue` |
| `t3` | Black and white, 0.5 s each, at the level where the last white `t2` held |
| `t4`, `t4 full`, `t4 off` | Radio at full power: 1 ms every 11 ms, or without pauses (**fills Wi-Fi channel 1 for the neighbours, so it ends by itself after 30 s**). Type it during T1, T2, T3 or T5 and the picture stays |
| `t5 1.5` | As T2, with Wi-Fi traffic; the lines also come over Wi-Fi. On the computer: `nc -ul 4210` |
| `t6` | Checkerboard, 0.5 A at most |
| `t6 lines` | One still picture that shows an open, joined or swapped data or address line: see below |
| `t6 clock`, `t6 three` | A still clock face, 471 LEDs lit; or the same large digit, small letters and thin line three times, 18 LEDs (45 mm) apart, to compare three distances of the diffuser, 414 LEDs lit. White, 0.5 A at most. `t6 clock red`, `green`, `blue`, `amber`: only to level 7, because so little light is too little for the check of GPIO9 |
| `t7` | Six colour lines at 1 MHz, panel dark |
| `t8`, `t8 white`, `t8 led`, `t8 white led` | Light sensor U8, with black or 1.5 A white, D2 off or on |
| `t9 6`, `t9 6 white` | Wi-Fi signal once per second, only on this channel (1 to 11), with black (works without a panel) or 0.5 A white. First `wifi name` and `wifi pass`. `ap=6/3fa2` = channel and end of the address of the access point: it must stay the same |
| `allow`, `forbid` | White over 1.0 A. `allow` ends with a restart or when the protection acts |
| `watch 60` | **Dark if the computer sends no line for 60 s** (1 to 600; `watch 0` = off). Any line counts, so a program repeats `watch 60`. Off after each start, so a person at a terminal can be silent |
| `clock 10`, `16`, `20`; `clock 8`; `phase false`, `true`; `drive 0` to `3` | For T6 and all other pictures. Start values: 10, false, 1. 8 MHz is the last remedy for wrong pixels at 10: 62.5 ns instead of 50 before the clock edge |
| `refresh 60`, `200`, `500` | Pictures per second that the display library must reach at least. Start value 200, which gives 287 at 10 MHz, 240 at 16 and 300 at 20. At 8 MHz the three give 61, 230 and 651 (all calculated, not measured). **Keep it the same when you compare clocks.** `info` shows the value asked for |
| `chip fm6126a` | Panel chip: `shiftreg` (start value), `fm6124`, `fm6126a`, `icn2038s`, `mbi5124`, `dp3246` |
| `cal offset 3.5`, `cal scale 1.02`, `board 2` | Stored in the board |
| `wifi name NAME`, `wifi pass PASSWORD`, `wifi clear` | Stored in the board as plain text: clear it before you give a board away |
| `tone`, `tone 2700 1`, `tone off` | Buzzer BZ1: 2000 to 4000 Hz, up to 600 s; 2700 Hz for 1 s without numbers. The picture stays. A timer in the chip ends each piece of at most 5 s, without the program |
| `tap 9` | Threshold of the tap sensor U9, 1 to 31 in steps of 62.5 mg. A smaller number feels more |
| `info`, `pins` | Version, start reason, memory, U8 (`0xC481`, or `none`), U9 (`0x44`, or `none`), how OE came through the restart; CLK, R1, OE and the buzzer line as the chip measures them on its own pads |
| `joints` | Pull resistors R4, R6, R7, R8, R13 and bridges between the pins of U3, in about 10 ms. Only in T0, off the panel, J6 empty. No pin is ever driven high; OE, the buzzer, USB and the serial line are not touched. **Refused on a development board:** none of our resistors is there, and nobody knows what hangs on its pins |
| `test hang`, `test crash` | Try the protection: dark at once or after 0.5 s, then a restart into T0 |

- Every setting except `watch` makes the panel dark first. After it, T3 needs a new T2.
- USER steps from T0 to T8 and never asks for more than 0.5 A.

**Buzzer and motion sensor.** The status line ends with `g=0.02/-0.03/0.99 up=+Z taps=2+1`: acceleration on the three axes of U9, the axis that points up, taps
counted + taps ignored because the buzzer was sounding (and 0.3 s after it). Without U9 it shows `g=none`, and everything else works as before. The program
cannot feel whether BZ1 is there: `pins` only shows that its line works.

**`t6 lines` must look like this.** Every fault in one or two of these ten lines changes at least 192 of the 2048 LEDs (`prove.py`).

```text
             |  left half: 6 boxes, 6 wide    |  right half: white stripes, 7 wide each
 upper half  |  RED GREEN BLUE  -    -    -   |  A: every 2nd row | B: 2 rows | C: 4 rows | D: 8 rows
 lower half  |   -    -    -   RED GREEN BLUE |  the same; the first row is dark, the last one full
```

A box shows R1, G1, B1 (upper) and R2, G2, B2 (lower); a stripe shows the address line of its letter.

**Calibrate** (M2, mode T0, resistors on J2): I1, I2 = amperes on the meter; G1, G2 = `gpio9` in mV on the line.
`scale` = 500 x (I2 - I1) / (G2 - G1), `offset` = G1 - 500 x I1 / `scale`. Example: 0.5 and 1.9 A, 255 and 965 mV give 0.986 and 1.4.

## When it goes dark by itself

It says why, and what ran. Then type the mode again.

| Text | Meaning |
|---|---|
| panel current over the limit | Average of 0.1 s over 2.3 A, or over 1.15 A without `allow` |
| GPIO9 does not rise with the brightness | At level 8 it has not risen by 40 mA: J2 cable, U7, R18, R19. **Also a panel of another chip that stays dark** |
| GPIO9 stuck at full scale, or cannot be read | U7, R19 |
| the computer went silent (watch) | The program on the computer ended, the computer sleeps, or a wire came off. "allow" is off too |
| main loop hung | Fault in the firmware: note the line |
| Start after BROWN-OUT | The 3.3 V fell under about 2.84 V. See "Before the restart" for the mode and level; use a better supply (M3) |
| Start after power-on-or-RESET, but nobody pressed RESET | The supply switched off or collapsed |

## If it stays dark

1. No text at `TP8`: D4 lit? Adapter wires swapped? Load again with BOOT held.
2. Text, but `REFUSED`: read the reason. Over 1.0 A needs `allow`; T3 needs T2.
3. `level` climbs and `gpio9` does not: panel power (J2), then `chip fm6126a`, then the other chips. **Read the marking on the panel's chips first.**
4. `gpio9` rises, but no light: `TP4` must pulse while lit. If it does, look at `J4.15`.
5. Wrong or shifted picture: `phase true`, then the chip setting.

## The Adafruit Matrix Portal S3 (product 5778)

For tests of a real panel before our own board is there. **Never load the program for our board on it:** pin 14 is OE there and the latch here, pin 21 is OE here and may be
tied to ground there. Nothing below has run on a real Matrix Portal yet.

| Program | For | Load, with PORT from `ls /dev/cu.usbmodem*` |
|---|---|---|
| `matrixportal` | A real panel. **No current sensor: only the brightness limits the current, and only your meter sees it** | `./devboard.py --port PORT --program matrixportal --load` |
| `matrixportal_bench` | No panel. The rules of our own board, tried on a few small parts at the pin row | `./devboard.py --port PORT --program matrixportal_bench --load` |

- **Load with no panel on it and nothing at its screw terminals.** `devboard.py` asks that, looks at the chip, loads, then runs 15 (`matrixportal`) or 17 (`matrixportal_bench`) checks.
- **First load:** hold BOOT, press and release RESET, release BOOT. Only then look up PORT: with Adafruit's own program it has another name. "no new start seen" afterwards: press RESET, and run the line again without `--load`. This replaces Adafruit's own loader; [the way back](https://learn.adafruit.com/adafruit-matrixportal-s3/factory-reset).
- Serial line: the same USB, or a 3.3 V adapter at its pins TX, RX and GND. The button UP is our USER button, `t0` to `t8` at the level that is set.
- **Wrong board:** before they drive any panel line, all three programs look for the board's motion sensor (LIS3DH at 0x19, pins 16 and 17). If it does not fit, they print `WRONG BOARD` once a second and do nothing else.
  Not seen: a Matrix Portal with a dead sensor (our own program would run on it), and the time before the program starts, when the loader has already set OE.
  **Our own program on a Matrix Portal:** its loader holds pin 21 high for about 0.3 s at each start (estimated, not measured). If the jumper for E is closed and a panel is plugged in, a buffer output of the Matrix Portal
  works against the panel's ground for that time, which can damage it. In download mode no script can tell the boards apart.

**`matrixportal`, what is different**

| Type | It does |
|---|---|
| `level 5` | Brightness of every picture, 1 to 5; after `allow` up to 32. Start value 5. The picture that is on follows |
| `t2`, `t2 red`, `t5`, `t6`, `t8 white`, `t9 6 white` | As on our board, but always without amperes |
| `pins` | `oe_low` = lit share of the time, and **Peak = meter x** the number it prints. First take the current of `t1` off the meter |
| `tone`, `tap`, `joints`, `cal`, `test panel`, `test stuck`, `t8 led` | "not on this board" |

The limit is a sum, not a measurement. The plan (M2) expects a peak of 2.6 to 3.8 A, and the panel is lit for at most level / 64 of the time. 0.15 A for the dark panel is assumed.

- Level 5: 0.15 + 3.8 x 5 / 64 = **0.45 A**. Level 32: 0.15 + 3.8 x 32 / 64 = **2.05 A**.
- Meter over 0.5 A at level 5, or over 0.2 A with `t1`: the sum is wrong for this panel. Switch off.
- The protection against a hang, `watch`, and OE high from the loader on, in a crash and in a restart are those of our board.

**`matrixportal_bench`** keeps pin 14, the panel's OE, high in every moment, so a panel stays dark whatever the program does. Its own OE is A4, the reading A3, the buzzer line A2.
Its texts still say "GPIO9" and "GPIO2". It protects nothing real: each line starts with `PORTAL-BENCH, no panel`. Wire the circuit of (b) below with **A4 for GPIO21, A3 for GPIO9, A2 for GPIO2**.

**What of (a) and (b) below works on this board**

| Check | On the Matrix Portal S3 |
|---|---|
| (a) 14 of the 17: start, refusals, T2, T3, T4, `t4 full`, T5, `watch`, T6, T7, stack, storage, hang, crash | `matrixportal`, no panel. T2 holds level 5, storage is tried with the board number. One check more: `allow` and `forbid` |
| (a) simulated panel, tone, sensor stuck at 0; and all 17 again | `matrixportal_bench` |
| (b) 1 power-on | `matrixportal`, no panel, scope on contact 15 of the panel connector, its ground clip on the GND terminal, also in the rows below: only contact 4 of the connector is ground on this board, 8 and 16 end at the open E jumper. Buzzer line: our own board only |
| (b) 2 to 7: T2, T3, hang, crash, broken sensor, allow | `matrixportal_bench` with the circuit. Hang and crash also with `matrixportal` at contact 15 |
| (b) 8 clock phase | `matrixportal`, contacts 13 (CLK) and 1 (R1), then 6 (G2). Its buffers are in between, so 48 to 52 ns does not count, only which edge |
| (b) 9 drive | **Not here:** the buffers hide the edges. Our own board, or a DevKitC-1 |
| (b) 10 T7 | `matrixportal`, contacts 1 and 5. Contact 15 stays high |
| (b) 11 button, 12 Wi-Fi | `matrixportal`; the button is UP |
| (b) 13, 14 tone | `matrixportal_bench`, scope on A2 |

## Before the boards arrive: a development board

Any plain ESP32-S3 board without a panel, display or camera. (a) needs only the USB cable. (b) needs parts, wires and a scope.

### Does the board fit?

Plug it in and compare `ls /dev/cu.*` before and after: the new name is PORT. After one `./build.sh`, from this folder:

`../../build/pio/penv/bin/esptool --port PORT flash-id`

| Line | Runs | Does not run |
|---|---|---|
| Chip type | ESP32-S3 | Any other chip, also ESP32-S2, C3, C6 |
| Detected flash size | 4 MB, 8 MB, 16 MB or more | Under 4 MB |
| Flash type set in eFuse | quad | **octal** (WROOM-2; module names with N32R8V, N32R16V, N16R8V) |
| Features: Embedded PSRAM | none, 2 MB (quad), 8 or 16 MB (octal) | |

One program fits all of them: it is marked for 4 MB flash, and it never starts the PSRAM. So it does not test the PSRAM either.

**Load only if you know the name of the board, and its pin picture shows GPIO 1, 2, 4 to 18, 21, 41 and 42 going to nothing but header pins, a LED or a button.**
Never a board with a relay, motor, screen, camera, radio (LoRa) or battery: on Waveshare's ESP32-S3-Relay-6CH our pins switch four relays. The computer cannot see which board it is.

**Best: Espressif's DevKitC-1** (N8, N8R2, N8R8, N16R8), for (a) and (b). If GPIO21 is a LED or a supply there (Feather, QT Py, XIAO, Waveshare Zero): only (a).

**Pins:** we use 1, 2, 4 to 18, 21 and 41 to 44 (`joints` uses more, but only on a clock board). None belongs to USB (19, 20), to flash and octal PSRAM (26 to 37) or to the RGB LED of the DevKitC-1
(48, or 38 on v1.1). `prove.py` checks this.

### Which connector?

- **Two connectors (DevKitC-1): use "UART".** Its port is `/dev/cu.usbserial-...`, `wchusbserial...` or `SLAB_USBtoUART`. It loads and carries all text.
- **Only the native USB connector** (`/dev/cu.usbmodem...`): works the same, for loading, commands, `devboard.py` and the text of a crash. ESP-IDF's own warnings are missing, and the port
  can vanish for a second at a restart; the script waits for it. If the port stays away: hold BOOT, press RESET, release BOOT, load again.
- The name alone does not tell: copies with a CH343 chip can show `usbmodem...` at their UART connector. Look at the print beside it.
- If a crash text is cut off over USB: 3.3 V serial adapter, RX to GPIO43, TX to GPIO44, ground to GND, its supply wire off.

### (a) What an agent can do alone, over USB

Nothing wired to the pins. About 3 minutes, and 1 more to load; it fills Wi-Fi channel 1 for 30 s.

```sh
./devboard.py --port PORT --load     # asks if the pins are free, reads the variant, refuses a wrong one, loads, then checks
./devboard.py --port PORT            # checks again
```

For a development board load only like this: `./build.sh upload` asks nothing about the pins. A program that has looked at the pin picture adds `--pins-free`.

It prints PASS or FAIL for each of 17 checks and ends with 0 if all passed: dark start; wrong commands refused; T2, T3, T4 during T2; `t4 full` ends after
30 s; T5 with a line per second; `watch`; T6 at 8, 10, 16, 20 MHz with phase and drive; T7; free stack of the program; a tone that ends by itself; reading stuck at 0; storage through RESET; `test hang`; `test crash`.

- GPIO21, GPIO6, GPIO8 and GPIO2 are read back by the chip itself. After each restart it says how OE came through: `held` (we kept it high), `pin-reset` (the pin
  was released, the 10 k resistor holds it) or `LEFT-WITH-DISPLAY` (fault). **A short pulse, or the first moment after power-on, needs the scope: (b).**
- No panel, so `test panel` simulates the reading of GPIO9 until the next restart. `allow` is refused with it, and a clock board (U8 answers) refuses it.

- **If the board restarts when nobody asked for it, that is the one fault:** the script names the reason and stops. "BROWN-OUT": other cable, other port, no hub. "USB": repeat it at the UART connector.
- `W (...) I2S-DMA: lsbMsbTransitionBit of ...` at each start of a picture is normal (UART only).
- Only one program can have the port: end `devboard.py` before the monitor, and the monitor before `devboard.py`. The monitor needs a real terminal.

**No text from the board:** press RESET once; other connector; another cable (some only charge); then `--load` again.

### (b) What needs a person

A breadboard, and a board with its header pins soldered on. Parts: one 2N3904, 4 x 10 k, 2 x 22 k, 1 uF.

Wire this with the board unplugged. Five of them act as a panel of 2.7 A:

```text
 3V3 ----+----------------+
         |                |
       10 k (as R5)     10 k
         |                |
GPIO21 --+-- 10 k --B   C-+-- 22 k --+------+------ GPIO9
   |             NPN 2N3904          |      |
 scope 1            E              22 k   1 uF
                    |                |      |
 GND ---------------+----------------+------+------ GND

The five: 2N3904, 10 k at its base, 10 k at its collector, 2 x 22 k. Extra: 10 k as R5, and 1 uF (+ to GPIO9).
Buzzer line: GPIO2 -- 10 k -- GND (as R22).
USER button, if wanted: GPIO4 -- button -- GND.
```

2N3904 seen from its flat side, legs down: E, B, C. Then `./build.sh monitor PORT`. Do **not** type `test panel` before step 8.

1. **Power-on.** Scope 1 on GPIO21, trigger on a falling edge under 1.5 V. Plug in, press RESET five times, load again. *High, never a low pulse.* The rise at power-on is normal.
   Scope 2 on GPIO2, the same moments, and once with BOOT held at RESET: *under 0.1 V all the time.* Tell the owner about more than 0.5 V for longer than 1 ms.
2. **T2.** `t2 0.5`. *Low pulses that get wider step by step, then "holds" between level 9 and 20 with `cor` just under 0.5 A.* (Calculated: 17. The transistor switches off late and swallows about 0.4 us of each pulse.)
3. **T3.** `t3`. *0.5 s with pulses, 0.5 s flat high.*
4. **Hang.** `t2 1.0`, wait for "holds", `test hang`. *Pulses stop after 0.5 s, flat high, also through the restart at 3 s.*
5. **Crash.** `t2 0.5`, "holds", `test crash`. *Flat high at once, no low pulse in the restart.*
6. **Broken sensor.** `t2 0.5`, "holds", then a wire from GPIO9 to GND. *Flat high within 0.2 s; the text says "does not rise".* Now it is dark, so take the wire off, `t2 0.5`, "holds", then GPIO9 to 3V3: *"over the limit" or "full scale".*
7. **Allow.** `t2 1.1`: *refused*. `allow`, `t2 1.5`: *holds just under 1.5 A.*
8. **Clock phase.** First `test panel`: at 20 MHz the transistor is too slow (simulated), and the real GPIO9 would make it dark. `t6`, scope 1 on GPIO6, scope 2 on GPIO8. *10 MHz and 5 MHz; GPIO8 changes when GPIO6 falls, 48 to 52 ns before
   it rises* (assumed: at most 2 ns between two pins). **Repeat with GPIO11.** Tell the owner about less than 41 ns. `phase true`, `t6`: *when it rises.* Again with `clock 8`, `16` and `20`.
9. **Drive.** `t6` with `drive 0`, then `3`, short ground spring on the probe. *Edges on GPIO6 of about 5 ns, then 3 to 4 ns, on a 100 MHz scope.*
10. **T7.** `t7`, scope on GPIO8 and GPIO16. *Both 1 MHz, edges together, short pauses. GPIO21 flat high.* Then press RESET: it ends `test panel`.
11. **Button.** Press it. *One mode further for each press.* In T2 wait for "holds" first, or T3 refuses.
12. **Wi-Fi**, 2.4 GHz only. `wifi name NAME`, `wifi pass PASSWORD`, `t5`; on the computer `nc -ul 4210` (allow it to receive, if the computer asks). *A signal in dBm, and a line every second.* `t9 CHANNEL`: *`ap=` shows that channel; with a wrong channel there is no signal.* Then `wifi clear`.
13. **Tone.** Scope on GPIO2, 0.5 s per division, one trigger on the rising edge. `tone 2700 2`: *2.7 kHz, half of the time high, for 2.0 s, then flat low.*
14. **Tone while the program hangs.** Send `tone 2700 2` and at once `test hang` (paste both lines). *The tone still ends 2.0 s after its start; "Start after WATCHDOG" comes
    only 3 s after the hang.* Then `tone 2700 5` and `test hang`: *now the watchdog ends it, about 3 s after the hang.* Interrupts still run in this hang.

## Files

| File | Holds |
|---|---|
| `src/core.hpp`, `src/main.cpp` | All rules and commands; the hardware |
| `src/pins.h` | Made from the board file by `gen_pins.py`. A test in `scripts/tests/` compares them on every pull request |
| `src/board.h`, `src/pins_matrixportal.h`, `src/pins_matrixportal_bench.h` | Which board; the pins of the Matrix Portal S3, from Adafruit's schematic |
| `build.sh`, `devboard.py` | Build and load; the checks on a development board |
| `validate.py`, `steps.toml`, `prove_validate.py` | [The guided test](guided-test.md): leads a person through the test of one board, with this firmware |
| `prove.py`, `test/` | Every proof that needs no board, in about 3 minutes. Needs `./build.sh`, `./build.sh matrixportal` and `./build.sh matrixportal_bench` first. Run it after each change |

## Licences

This folder: CERN-OHL-P-2.0, as the rest of the repository. Nothing below is copied into the repository; `build.sh` and `uv` fetch it.

| Fetched | Licence |
|---|---|
| [ESP32-HUB75-MatrixPanel-DMA](https://github.com/mrcodetastic/ESP32-HUB75-MatrixPanel-DMA), part of the program | MIT |
| [ESP-IDF](https://github.com/espressif/esp-idf) 5.5.4, part of the program | Apache-2.0; its parts have their own (FreeRTOS: MIT; lwIP: BSD-3-Clause; the Wi-Fi libraries: Espressif's binaries, Apache-2.0) |
| [platform-espressif32](https://github.com/pioarduino/platform-espressif32) (pioarduino) 55.03.39, [PlatformIO](https://github.com/platformio/platformio-core) 6.1.19 | Apache-2.0 |
| GCC for Xtensa, [esptool](https://github.com/espressif/esptool), only tools | GPL; the run-time part of GCC has the GCC exception |
| [pyserial](https://github.com/pyserial/pyserial) 3.5, only for `devboard.py` and `validate.py` | BSD-3-Clause |
