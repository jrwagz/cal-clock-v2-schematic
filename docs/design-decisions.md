# Design decisions

The owner's locked decisions, the assumptions behind them and the open items. A locked
decision changes only with the owner's explicit yes: if one conflicts with something you
find, stop and flag it. File paths are from the repo root.

Placement limits, and the owner's placement decisions of Dec 24 to 28, 2026, are in
[placement-constraints.yaml](placement-constraints.yaml). The board has two layers since Dec 25, 2026.

## Product

Desk/nightstand calendar clock: P2.5 64×32 HUB75 panel
(160×80 mm, 1/16 scan, dual HUB75 IDC, 5 V up to ~2.5 A) driven by a
custom plug-on PCB, behind a purchased Chemcast Black LED diffuser
front (self-cut; printed diffuser is experiment only).
Follow-on to github.com/jrwagz/marquee-scroller. Small production run.
Workstreams still open: case/ID, firmware, packaging/shipping.

## Locked decisions (since Dec 20, 2026)

### Module and pins

- **ESP32-S3-WROOM-1-N8R2** (C2913204; owner, Dec 25, 2026, in place of N8R8): rated to 85 C (N8R8: 65 C
  without PSRAM ECC) and cheaper. 2 MB quad PSRAM; the firmware is built for it. A heap log on
  hardware can reverse this with no new layout. Dual-antenna footprint: lay out
  for WROOM-1 (edge placement, antenna overhang/keepout, the end of the
  WROOM-1U on silkscreen) so WROOM-1U drops in with no respin. 1U is never
  powered without an antenna (≤2.33 dBi; antenna is a separate BOM
  line only on 1U builds).
- **If the N8R2 is sold out when the first five boards are ordered, the N8R8 (C2913201) goes on** (owner, Jan 1, 2027; before, the N16R2,
  C2913205, which was sold out that day). Nothing is bought ahead. Same pads, flash, moisture class (MSL 3), reel (650) and JLCPCB
  assembly type (Standard Only). What it costs these boards ([datasheet](https://documentation.espressif.com/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf) v1.8, table 1-1 and the pin table):
  - **GPIO35–37 belong to its PSRAM.** `J6.1`, `J6.2` and `J6.4` stay open, also as a pin for a repair.
  - **65 C around the module, not 85 C.** With PSRAM ECC 85 C, for 1/16 of the PSRAM.
  - **The build setting of the PSRAM differs:** octal, not quad. The board test firmware never starts the PSRAM and runs unchanged,
    but its guided test stops at the step `identity`, which expects 2 MB.
- **J6 expansion** (owner, Dec 28, 2026, supersedes the Dec 25 no-connect decision).
  Reserve GPIO35–40, 47 and 48 exclusively for [J6](../README.md#expansion-header-j6).
  GPIO3, 45 and 46 stay unconnected because they select startup settings. BOOT uses GPIO0 with a pull-up.
  In USB download mode the chip drives GPIO38 and 39 low and GPIO40 high, so nothing on J6 may drive them then. No GPIO tolerates 5 V.
  On R8 and R16V leave GPIO35–37 open. Octal PSRAM uses them internally and the effect of
  the short tracks on memory is untested. R16V runs GPIO47 and 48 at 1.8 V. The fitted N8R2
  has neither module restriction. The firmware build differs with the
  PSRAM type (none, quad or octal), and R8 and R16V modules are rated to 65 C without ECC. 4 MB-flash variants
  excluded.
- **Pin map** (owner, Dec 28, 2026, for the prototype and for production; **the firmware must use this one**). It came with the layout
  that has the logo below the window, and it lets every panel line run on the front without a via. "Before" is the map of
  v0.1.0-alpha.10. E is unused. GPIO1 and 2 became free when the analog light sensor went (owner, Dec 30, 2026); the motion sensor and the buzzer use them (owner, Dec 30, 2026).

  | Signal | GPIO | Before | Signal | GPIO | Before |
  |---|--:|--:|---|--:|--:|
  | HUB75 R1 | **8** | 16 | HUB75 LAT | **14** | 11 |
  | HUB75 G1 | **10** | 18 | HUB75 OE | **21** | 40 |
  | HUB75 B1 | **18** | 17 | HUB75 CLK | **6** | 10 |
  | HUB75 R2 | **17** | 15 | User button BTN_USER | **4** | 5 |
  | HUB75 G2 | **11** | 8 | Motion sensor MOTION_INT / BUZZER | 1 / 2 | |
  | HUB75 B2 | **16** | 7 | Light sensor U8 | on I2C | |
  | HUB75 A | **15** | 14 | Panel current PANEL_I (ADC1) | 9 | 9 |
  | HUB75 B | **12** | 21 | I2C SDA | **42** | 1 |
  | HUB75 C | **7** | 13 | I2C SCL | **41** | 2 |
  | HUB75 D | **13** | 12 | RGB LED data | **5** | 39 |

  Also unchanged: USB D- 19, USB D+ 20, BOOT 0, UART TX 43, UART RX 44. On J6, pin 8 is GPIO39 (before: 41) and pin 10 is GPIO40
  (before: 42). ADC1 works with Wi-Fi on: PANEL_I is its channel 8. `gpio-map` in
  [placement-constraints.yaml](placement-constraints.yaml) holds the map, and `scripts/constraints.py` checks it.
- **Pin map chosen for production** (owner, Dec 26, 2026): one firmware build runs on prototype and
  production boards. The map is chosen for the production board and stays fixed from the prototype order on;
  removed signals leave their GPIO unconnected. See `production-pin-map` in
  [placement-constraints.yaml](placement-constraints.yaml). How firmware knows what is fitted (calculated;
  test on the prototype): without U7 and R19, GPIO9 floats. With the internal pull-up on (45 kΩ typical), wait
  50 ms: about 3.3 V means no sensor; with the sensor the pin stays below 1.7 V, because R19 (10 kΩ) pulls it
  to U7's output of at most 1.25 V. Then switch the pull-up off. I2C is on both boards, with R6 and R7.
- **Power-up glitches** (ESP32-S3 datasheet v2.2, Table 2-2): GPIO1 to 17 go low for 60 µs, and GPIO18 low and high. GPIO21 and 38 to 42 have
  no glitch. All are harmless here:

  | Signals | Why it is harmless |
  |---|---|
  | R1, G1, B1, R2, G2, B2, A, B, C, D, LAT, CLK | OE keeps the panel dark: GPIO21 has no such glitch, and R5 holds it high |
  | BTN_USER | Pulls 0.33 mA through R8 |
  | RGB LED data | Low is the idle level of the LED |
  | PANEL_I | R19 limits the current to 0.33 mA |
  | MOTION_INT | U9 drives its interrupt low too: no current |
  | BUZZER | Low is off, and R22 holds it there |

  SDA (GPIO42) and SCL (GPIO41) have no such glitch.

  **USB download mode** (reference manual v1.8, table 33.4-2): the ROM drives GPIO40 high and GPIO38 and 39 low. Those three go only to J6.
  GPIO21 (OE), 41 (SCL) and 42 (SDA) are inputs then, so R5 holds OE high = panel dark. If OE were on GPIO38 or 39, the panel would be lit in
  download mode without the firmware's current cap. The LED data line on GPIO5 is not driven, and R13 holds it low = LED idle. After a reset
  GPIO5 has no pull-up (datasheet, Table 2-1), so R13 works alone.

  GPIO39 to 42 are the pins for JTAG through pins. I2C and J6 use them, so that is not available. JTAG over USB still works. None of the
  signals is on a strapping pin except BOOT. BTN_USER on GPIO4 can wake the chip from deep sleep (RTC_GPIO4), with the external pull-up R8.
- **I2C on a STEMMA QT connector** (owner, Dec 25, 2026; the owner had removed it on Dec 24): J5, the vertical JST BM04B-SRSS-TB (C160390;
  in the released v0.1.0-alpha.7 the side-entry SM04B-SRSS-TB), with 5.1 kΩ pull-ups R6 and R7. Pins: 1 GND, 2 +3V3, 3 SDA, 4 SCL.
  No I2C test pads. Fitted on prototypes; open for production. If C160390 is sold out when the first five boards are ordered, the XYECONN
  XY-BM04B-SRSS-TB (C51940129) goes on instead of leaving J5 empty (owner, Dec 30, 2026). It fits by its drawing; no cable was tried.
  The light sensor U8 is on the same bus at 0x10 and the motion sensor U9 at 0x19, so do not plug in another board that uses one of them. **Firmware: run the bus at 100 kHz.** R6 and R7 are 5.1 kΩ, and Vishay suggests 2.2 to 4.7 kΩ for U8.
  With 5.1 kΩ, the rise time at 400 kHz (300 ns) allows only about 69 pF on each line; at 100 kHz (1,000 ns) it allows about 231 pF.
  For the cable, see `layout-notes.md`, "Placement".
- Native USB on GPIO19/20. Test pads: +5V (TP1), +3V3 (TP2), GND (TP3), HUB_OE_MCU (TP4), and UART pogo
  pads TX (TP8), RX (TP9), GND (TP10). For a test fixture or a probe (owner, Dec 25, 2026): EN (TP12), IO0 (TP13)
  and IO9 (TP15), which is the ADC1 pin of the current sensor (channel 8). VBUS_RAW (TP16) and +5V_PANEL (TP17) show the drop across F1 and
  R18 (owner, Dec 28, 2026). The clock has no test pad: probe it at R17, marked CLK.

### Circuit

- 2× **Nexperia 74HCT245D,653** (C5979; the maker matters: 28 ns maximum delay against 33 ns for TI's
  CD74HCT245, which sets the highest panel clock.  wide 7.5 mm SOIC-20 body — narrow SOP-20 is
  not interchangeable; chosen Dec 23, 2026 over SN74AHCT245DWR for cost and stock.
  Slower: 10 or 20 MHz is decided on the prototype, `hub75-timing.md`. The
  SN74AHCT245DWR fits the same pads, but do not fit it on this board: it can make wrong clock edges (calculated, run 53)), DIR=+5 V (A→B), /OE=GND, 10 kΩ pull-up on
  OE_MCU (MCU side, to +3V3) holds the panel blanked at boot.
  U4 carries G1, G2, B, D, LAT and OE; its two unused inputs (pins 2 and 3) are tied to GND, and their outputs are NC.
  U5 carries R1, B1, R2, B2, A, C, CLK and the RGB LED data (pin 9 to pin 11).
- Power: USB-C 5 V-only (5.1 kΩ CC Rd), panel power always-on (no
  FET; blanking via OE), firmware current cap, bundled supply 5 V/3 A.
- **Firmware caps the panel at 2.1 A** (decided Dec 23, 2026). F1 also
  feeds the ESP32 (0.35 A Wi-Fi peak, assumed) and LEDs (about 0.04 A), so the total stays near 2.5 A, and 0.06 A more while the buzzer sounds:
  inside the 3 A supply, and below the 2.74 A that F1 may carry continuously at 55 °C. In a closed case the
  [heat rule](heat-tool.md) allows less. Production boards cannot
  measure panel current: firmware must estimate it from pixel data and
  brightness, calibrated on the prototype with its current sensor.
- **Panel current sensor, prototypes only** (owner, Dec 25, 2026): R18 = 10 mΩ in the branch to J2 alone (net +5V_PANEL), and
  U7 = TI INA180A2-Q1, 50 V/V, on +3V3. PANEL_I on GPIO9 reads **0.5 V per A**: 1.05 V at 2.1 A, 1.25 V at 2.5 A.
  - The clock's firmware uses the 0 to 1600 mV range of ADC1. It covers about 3.2 A.
    The test firmware uses the wide range (0 to 2900 mV, good to 50 mV, not 10): it must also see values above 1600 mV,
    such as a pin stuck at full scale. R19 and C13 (10 kΩ, 100 nF) filter at 160 Hz.
  - Error: typical about ±15 mA. At worst, all errors added, about ±103 mA (21 %) at 0.5 A and ±148 mA (7 %) at 2.1 A.
    So a reading of 2.1 A means at most 2.25 A, if the firmware uses the factory calibration of the ADC. In the test
    firmware it means at most 2.33 A, until M2 has compared the board with a meter.

    | mA, worst case | 0.5 A | 2.1 A |
    |---|--:|--:|
    | U7 offset, 500 µV | 50 | 50 |
    | U7 supply rejection and drift | 14 | 14 |
    | Drop on the ground line, 2.3 mV, and leakage at GPIO9 | 6 | 6 |
    | U7 gain, 1.0 % | 5 | 21 |
    | R18, 1.3 % with temperature | 7 | 27 |
    | Copper of R18's pads, 0.5 % (assumed) | 3 | 11 |
    | ADC, ±10 mV after the factory calibration (chip datasheet, Table 5-6: 25 °C, Wi-Fi off) | 20 | 20 |

    Compare with a bench meter at **two** currents, about 0.5 and 2.1 A, and correct offset and scale. Then mostly the ADC's ±20 mA is left. Average
    the readings: Wi-Fi adds noise. With a negative offset, up to about 60 mA can read as zero.
  - The pin stays inside its limit: U7 runs from the module's own 3.3 V, so its output cannot be higher. Its inputs take
    -0.3 to 28 V whatever its supply is, so 5 V before 3.3 V and a shorted panel are safe. R19 limits the current to
    0.33 mA if firmware drives GPIO9 by mistake.
  - The shunt costs the panel 25 mV at 2.5 A. The buffers, D2 and the LDO are before it and lose nothing.
  - C2 stays before the shunt. There it supports the buffers, D2 and the LDO directly, and its charging current does not
    go through R18. The panel's fast current peaks go through R18, and the filter averages them.
  - Production: a 0 Ω 1206 jumper for at least 3 A in place of R18 (C2988666), without U7, R19, C13 and C14.
- **Clock resistor R17** (owner, Dec 25, 2026): 0 Ω in series between U5 pin 12 and J4 pin 13. It can become 10 to 47 Ω after tests: `hub75-timing.md`.
- Input protection: one-time fuse F1 + TVS + 680 µF polymer
  bulk cap. A larger one does not help against 5 V droop: by calculation 1000 µF gains 12 mV. Change the cable,
  the supply or the current limit of the panel instead.
- **F1 is a one-time 4 A fast fuse, 1206** (owner, Dec 27, 2026, for prototypes and production): JDT JFC1206-1400FS (C136349).
  It replaced a resettable 3 A fuse (PTC). It is there for the worst case, such as a short behind the USB connector,
  and must never open in normal use. If it opens, find the short before you replace it.
  - **It hardly protects against a partial short, and on the 3 A supply not against a dead short either.** It is sure to open within
    5 s only from 10 A; the datasheet promises no time between 4 and 10 A, and at 4 A it holds for at least 4 hours. A 3 A supply never
    reaches 10 A, so the supply's own current limit is the protection there. F1 acts only on a source that can give much more than 4 A.
  - Keep C136349 with J6 (Dec 28, 2026). A 5 A fuse leaves no rating margin at
    [J1](https://www.lcsc.com/datasheet/C165948.pdf), rated 5 A. C163127 could save about
    93 mV at 2.69 A comparing 50 mΩ assumed warm with 15.5 mΩ cold. Comparing cold values
    (35 and 15.5 mΩ) gives only 52 mV. Lower resistance increases the plug-in pulse with unknown
    panel and add-on capacitance. On the 3 A supply a J6 short relies on supply current limiting.
    For a short to ground on 3.3 V, U2 folds back to 50 mA typical at zero output voltage
    ([AP2114 Rev. 2.2](https://www.diodes.com/datasheet/download/AP2114.pdf), 3.3 V characteristics).
  - The [JDT temperature curve](https://datasheet.lcsc.com/datasheet/pdf/73904579fd0e8ff82c89a7d3f737acbc.pdf)
    gives about 0.915 at 55 °C. Multiply 4 A by that fraction and the design factor
    (JDT specifies neither factor). This gives about 2.74 A at 0.75 or 2.56 A at 0.70.
    Interpolating the curve at current divided by 4 A and the factor gives approximate air ceilings at F1.

    | Load at the 2.1 A panel cap | F1 | 0.70 | 0.75 |
    |---|---:|---:|---:|
    | No add-on, Wi-Fi peak | 2.49 A | 64 °C | 88 °C |
    | J6 at 0.20 A, module average 0.20 A assumed | 2.54 A | 57 °C | 81 °C |
    | J6 at 0.20 A, module peak 0.35 A | 2.69 A | 40 °C | 61 °C |

    Allow 0.04 A for LEDs. The buzzer is not in the table: 0.06 A on average during a tone, so no long tones with J6 loaded. At 55 °C only about 0.05 A remains on the peak check (0.75)
    and 0.02 A on the average check (0.70). Sustained peaks would fail the stricter check.
    Limit J6 to 0.20 A combined or reduce the panel cap one for one above that amount.
  - Plug-in pulse of C2 alone (680 µF, 5 V, nominal): 0.24 A²s if F1's own 35 mΩ is the only resistance; cable and supply make it
    smaller. The fuse melts at 1.73 A²s (typical). **The panel's own capacitors charge through F1 too** and are not known yet:
    each 1000 µF adds up to 0.36 A²s.
- **680 µF bulk cap stays for rev A** (decided Dec 22, 2026) even though
  it exceeds the USB 10 µF attach limit: units use a dedicated 5 V/3 A
  brick, and its pulse is at most 14 % of what melts F1 (0.24 of 1.73 A²s, typical). Test attach/inrush on the prototype
  with both the bundled supply and a laptop port. If the supply hiccups or
  the port trips, the rev B fix is an eFuse with soft-start.
- LDO: **AP2114HA-3.3TRG1** (C460314, chosen Dec 23, 2026), 1 A, SOT-223, pinout
  1=IN / 2=GND(tab) / 3=OUT — **not** an AMS1117 drop-in, and **not** the plain
  AP2114H, whose pin order would put 5 V on ground. 10 µF in / 22 µF out.
- **No series diode after the 3.3 V LDO** (decided Dec 22, 2026): the
  drop would put the rail near the ESP32-S3 3.0 V minimum at Wi-Fi peaks
  and defeat regulation. Bench/programmer power goes in at the +5V test
  point (TP1) so the LDO runs normally, **never with USB plugged in**:
  [`panel-verification.md`](../panel-verification.md#never-two-5-v-supplies-never-a-live-plug). The +3V3 test point (TP2) is
  **sense/reference only, do not drive**: LDO reverse-current behavior is unspecified in the datasheet.
- USB-C: **HRO TYPE-C-31-M-12** 16-pin top-mount (LCSC C165948) +
  **USBLC6-2SC6** ESD (C7519) flow-through on D+/D−:
  D− on pins 1/6, D+ on pins 3/4 (swapped Dec 23, 2026 so the pair routes
  without crossing; the two channels are identical). USB 22 Ω series
  resistors omitted; SBU NC; shield to GND.
- USER button SW1: **Alps SKRTLAE010** side-push SMD (C110293,
  Extended) at the left board edge, pressed from the side of the case
  (decided Dec 22, 2026). It may slide along that edge (owner, Dec 25, 2026). Alps specifies reflow: in a
  hand-built batch, use solder paste with hot air or a hot plate.
- BOOT + RESET, both populated: **XKB TS-1187A-B-A-B** (C318884, Basic,
  5.1×5.1×1.5 mm; pins 1–2 and 3–4 are permanent pairs, press connects
  the pairs). They live on the rear inside the case (decided Dec 22, 2026). BOOT is
  above the window, between U3 and J5, and RESET is in the top left corner. A toothpick reaches both through the case back: `layout-notes.md`, "Service
  holes". The place between the light sensor and J2 is only a wish since Dec 25, 2026: `boot-reset-place` in
  [placement-constraints.yaml](placement-constraints.yaml).
- **Clamps on both button lines** (owner, Dec 28, 2026): D5 on BTN_USER and D6 on BOOT_IO0, both Nexperia PESD5V0S1BA (C19224), to
  GND. A finger or a paperclip can bring a static discharge there. Each is on the way from the button to U3 with its own ground via.
  Bidirectional, 5 V stand-off, 14 V at 12 A, 45 pF at most. The owner wants no places for noise filters at the USB input.
- RGB LED: addressable **XINGLIGHT XL-5050RGBC-2812B-S** 5050 (C22461793,
  Extended; JLC stock 882,115 on Dec 25, 2026), chosen Dec 25, 2026 because the XL-5050RGBC-2812B (C2843785) was out of
  stock. That one was chosen Dec 24, 2026 over the WS2812B-V6, which JLCPCB
  leaves unticked in every order (issue #28). The -S has the same pads, pins and firmware timing, but is about 17 to
  25 % dimmer at mid-range and idles at 0.6 mA, not 0.3 mA. Its datasheet advises 450 to 700 Ω in the data line (p. 8) but allows
  20 Ω to 2 kΩ (p. 17), so R12 stays 330 Ω. Powered from +5V with
  100 nF (C12). Data path: GPIO5, second 245, 330 Ω (R12), DIN. A 10 kΩ
  pull-down (R13) on the 245 input keeps the LED dark until firmware
  drives GPIO5. Replaced the discrete common-anode LED on Dec 22, 2026
  (issue #2). Firmware: RMT-based driver, GRB byte order, reset > 280 µs, 0 bit 0.3 µs high / 0.9 µs low, 1 bit 0.9 / 0.3 µs,
  cap the brightness. **Placement still open**
  pending prototype (fallback rear debug-only) — a deliberately split
  decision; do not force it closed. Do not substitute an SK6812 or
  another WS2812B-type part without checking its pin order.
- Diagnostic power LEDs (issue #3): **D3 on +5V** (after F1) and
  **D4 on +3V3**, each with a series resistor to GND. Always on, no GPIO
  or firmware; separate from the status LED D2. Both are red **NationStar
  NCD0805R1** (C84256, Basic; JLC stock 1,299,956 on Dec 22, 2026).
  Datasheet Vf at 20 mA is 1.5/2.0/2.6 V (min/typ/max). R14 = 1.5 kΩ
  (C4310, Basic, stock 852,589) gives 2.0 mA; R15 is the same part
  since Dec 23, 2026 and gives 0.9 mA, so D4 is dimmer. Power budget: 2.9 mA total
  typical, 3.5 mA at minimum Vf. Do not use green or blue on +3V3: Vf is too high.
- J2 panel power is the **side-entry** JST B4PS-VH(LF)(SN) (C157996), to
  keep the case shallow (decided Dec 22, 2026). J2 pins 1–2 are GND and 3–4 are +5V_PANEL
  (owner, Dec 27, 2026, #119). Use crossed C49384153 (1→4, 2→3, 3→2, 4→1).
  With the expected panel pinout a straight cable reverses polarity and can destroy the panel.
  Alternating wire colours do not indicate polarity. The maker rates the cable at 1.5 A
  (its drawing, note 4). We read this as per contact, so 3 A for two. F1 at 4 A does not protect the cable.
- **One light sensor, U8** (owner, Dec 30, 2026): the Vishay **VEML7700-TT** (C1850416, top view, Extended), on I2C at address 0x10,
  for prototypes and production; C15 = 100 nF at its supply, R6 and R7 are its pull-ups. The analog Everlight ALS-PT19-315C (U6), its
  resistors R16 and R20, its capacitor C11 and its test pad TP14 are gone. Why: U8 is the better sensor and its price is accepted,
  GPIO1 and 2 become free, and the board no longer has an ADC pin that can stop a start in medium light.
  U8 was in the first design, U6 replaced it on Dec 23, 2026 to save cost, and both were on the board from Dec 29, 2026.
  D2 is 61.0 mm from the light spot of U8, less than the 65 mm wished for a sensor (`leds-off-sensor`): firmware switches D2 off while it reads U8.
  The clock needs relative brightness, not lux. **U8 looks out of the top
  edge of the case**, through a white shaft (owner, Dec 30, 2026; was a window in the back, Dec 22, 2026), because the clock also hangs
  flat on a wall: ENC-LIGHT-5 in the [case requirements](enclosure-requirements.md#6-light). On the board it is at the top edge, right of U3 seen from
  behind, beside BOOT (owner, Dec 28, 2026). Not behind the diffuser
  without a window/cutout.
- **Motion sensor U9 and buzzer BZ1** (owner, Dec 30, 2026), on the prototype. Open: whether production keeps them. Nothing is measured.
  - **U9 = ST LIS2DW12** (C189624, Extended) at the top edge, right of U3, on I2C at address **0x19** (SA0 is open and pulled up inside), with
    C16 = 100 nF. It feels a tap and which way up the clock is. Its INT1 drives MOTION_INT, **GPIO1**, push-pull and active high.
    No copper on the front under it (ST TN0018 rev. 8, p. 9 and 14): the area `U9_NO_COPPER`.
  - **BZ1 = XHXDZ SMD8530-16** (C49246948, Extended), a magnetic buzzer without its own oscillator: 2.7 kHz, 16 ohm, 2.5 to 4.5 V, -40 to 85 °C, at
    least 85 dB at 10 cm at 3.6 V. On +3V3 with C17 = 10 µF. Q1 (SS8050) switches it, D7 (1N4148W) takes the coil current, R21 = 330 Ω feeds the base
    from BUZZER, **GPIO2**, and R22 = 10 kΩ keeps it silent until the firmware drives the pin, also if the long track breaks.
    The Jiangsu Huaneng MLT-8530 (C94599) is the substitute: same pads, coil and pitch, but only up to 70 °C.
  - No copper on the front under the bare metal below BZ1: the four areas `BZ1_TAB_` and `BZ1_SPOT_`.
  - **Firmware:** PWM of 50 % at about 2.7 kHz draws about 62 mA on average (calculated). A pin that stays high draws 0.2 A and heats the coil with 0.64 W, at worst
    0.84 W: end each tone low, with a time limit in hardware or a watchdog. Allow 1 s of steady current at most (assumed). Power-on, RESET and brown-out end it;
    a software restart, a crash or the task watchdog resets only the CPUs and may not ([which restarts](../hub75-timing.md#current-cap-21-a)): set the pin low first.
    Do not use MOTION_INT while the buzzer sounds.
- Bulk cap: Honor Elec HV0J687M0607PZ (C5246507), SMD polymer
  680 µF/6.3 V, D6.3×L7.7 mm. The tallest part is J2 with its plug, 10.5 mm; check case
  stack height.

### Board, fab, and parts standards

- **JLCPCB primary, PCBWay same-files fallback** (stockouts,
  double-sided, testing). Designing to the JLC/LCSC library does not
  lock out PCBWay.
- **All parts, test pads and the logo go on F.Cu, facing away from the
  panel; only J4 is on B.Cu** (decided Dec 22, 2026). J4 is a vertical
  female socket so the board sits parallel to the panel. Hand-soldering
  J4 is accepted, which keeps factory assembly one-sided (JLC
  Standard: see below).
  Everything except J4 is JLC-assembled for the production run
  (hand-soldering the other through-hole connectors saves too little —
  decided against Dec 22). A hand-assembly batch from bare boards plus an LCSC parts order
  stays a pure ordering decision; the size standards below keep that
  possible.
- **0805 minimum passives, 1206+ for power/big caps** (≥10 µF, F1).
  SOIC over TSSOP/QFN, SOT-223 LDO, no QFN/BGA/0402, hand-solder
  footprints, pitch floor ~0.65 mm except USB-C and U9 (both 0.5 mm). The board must stay assemblable by hand. Hot air and a hot
  plate count as hand soldering (decided Dec 24, 2026). **Exception: SW1**
  needs one of those two, not a soldering iron, because Alps specifies reflow.
  **Second exception: U9** (owner, Dec 30, 2026), an LGA-12 of 2 x 2 mm with 0.5 mm pitch and pads under the part. By hand only with paste and hot air or a hot
  plate, and nobody can see its joints. JLCPCB takes this pitch, asks for an X-ray of each U9, and HASL is a risk here because it is not flat.
- **100 x 75.5 mm, with a window, a fourth screw and a stud hole** (owner, Dec 27, 2026). Until v0.1.0-alpha.9 the board was
  75.5 mm wide with a notch. The numbers are in [placement-constraints.yaml](placement-constraints.yaml).
  - The panel's own 5 V connector stands in a closed window, with 1.5 mm of room on each side (`connector-window`).
  - H4 is a fourth M3 screw, at the top right (`screw-holes`). The four screw holes are 3.4 mm, H5 is 5.2 mm (owner, Dec 30, 2026; before 3.2 and 5.0).
  - H5 is an unplated 5.2 mm hole for a plastic stud on the panel's back (`stud-hole`). Without it, the board does not lie flat on
    panels that have the stud. The stud may stand up to 0.3 mm left of the hole's middle and up to 0.3 mm below it (owner, Dec 31, 2026).
- **Logo below the window** (owner, Dec 28, 2026), in the bottom right corner (`logo-corner`), 23.5 x 21.4 mm instead of 36.3 x 33.1. The serial
  number area is at the left edge, between SW1 and J1 (`serial-corner`). The places of the other parts follow from this:
  `layout-notes.md`, "Placement".
- **Three fiducial marks** FID1 to FID3 on the front (owner, Dec 28, 2026; `fiducials`). They are copper, not parts: in neither JLCPCB file.
- **2-layer, 1.6 mm, HASL (with lead), black solder mask, white silkscreen.** Two layers
  replaced four on Dec 25, 2026 (owner). HASL
  replaced ENIG on Dec 23, 2026 to save cost. KiCad's name for it is `HAL SnPb`.
- Silkscreen says "3V3 SENSE ONLY" next to the +3V3 test point (TP2).
- Parts LCSC-first, Basic preferred, Extended count tracked. The BOM
  source of truth is `BOM.md` (exact C-numbers, MPNs, class); update it in
  the same PR as any schematic part change.
  Headline: **14 budgeted Extended lines** (USER button, button clamps, module, 245, light sensor,
  LDO, USB-C, ESD, fuse, TVS, bulk cap, RGB, HUB75 socket, VH
  connector). The prototype has 5 more: shunt, amplifier, J5, motion sensor and buzzer. The Dec 30, 2026 report gives $24.81 per prototype board at 20
  and $18.81 at 50, landed, assembled by JLCPCB. Production without the prototype parts: about $1.20 and $0.90 less, or about $0.60 and $0.50 less with J5. `docs/cost-review.md` ranks what could
  still be cut and which items the owner adopted on Dec 23, 2026; adopt no more without approval. No passive forces Extended (0805 Basic
  verified; 10/22 µF Basic in 1206 are C13585/C12891 — the common
  C15850/C45783 are 0805 and do not meet the size standard).
  330 Ω (C17630) is Basic (checked Dec 22, 2026).
- **JLC forces Standard assembly for this board** (confirmed by a real quote on
  Dec 23, 2026: Economic was greyed out). JLC adds two 5 mm edge rails and fiducials itself, which make the shorter side longer:
  on this board they are on the **top and bottom edges**, 100 x 85.5 mm in all (order page, Dec 27, 2026). The board has
  three fiducial marks of its own on the front, because the placement machine corrects position,
  turn and stretch with them and they also work without rails and at another assembler. U3 passes the top edge, so the rail there needs room for it.
  Two layers or green mask do not help: JLC lists U3 (and every WROOM-1 in `BOM.md`), D2 and U9 as
  "Standard Only" parts. Verify exact
  parts/stock/class in the JLC library before schematic freeze, and
  get a PCBWay quote from the same Gerber/BOM/CPL.

### Logo

- Rear-facing reserve: `logo-size` and `logo-corner` in [placement-constraints.yaml](placement-constraints.yaml).
- Palette is exactly three tones: **exposed HASL copper, silver**
  (mask opening; gold until ENIG was dropped), **black mask field**, **white silkscreen**.
  Single-color layers separated for copper/mask/silkscreen if
  possible (suggestion, not a hard requirement). Artwork needed
  before PCB layout freeze; no fixed date.
- Until then the area holds sample artwork, "YOUR LOGO HERE" with finish swatches
  (requested Dec 24, 2026). Its extra shades are a test of the process: the three-tone
  palette for the real logo stays as decided. See `layout-notes.md`, "Sample artwork".

## Assumptions baked into schematic v1 — verify before layout

1. **Panel VH-4P pin order** assumed +5V, +5V, GND, GND from the seller photo.
   Measure panel polarity and cable continuity before connecting J2 (#119).
2. **XL-5050RGBC-2812B-S pin order** (D2) checked against the XINGLIGHT datasheet
   (p. 11): 1=VDD 2=DOUT 3=VSS 4=DIN.
3. **HUB75 J4**: standard pinout, pin 8 = GND (E unused, 1/16 scan).
   Vertical 2×8 female socket on B.Cu, plugging onto the panel's male
   shrouded IDC. Mating height resolves against the actual panel.
4. No placeholder footprints remain.

## Open items (layout/mechanical — none block the electrical schematic)

- HUB75 socket mating height; VH pin order.
- RGB placement. Outline, holes and window are decided, but their positions come from photos.
- Case/ID (MakerWorld 1593477 is a starting reference only — its
  license bars distributing derivatives/printed versions, so the
  case needs permission or an own design), firmware,
  packaging/shipping, unit count, PSU included or not.
- Diffuser front size (~170×90 mm assumed ±10 mm), cutting/attachment/
  spacing; Adafruit PID 4594 12×12 sheet restock (no ETA).
- **No routing sign-off or fab order until every row marked "Before the order"
  in `panel-verification.md` passes** on a real panel (owner, Dec 30, 2026). The other rows wait for the first board.
- Powered tests before production only: driver config,
  current vs brightness (including through the diffuser), panel clock
  10 or 20 MHz (`hub75-timing.md`), clock resistor (R17), J5 in production,
  placement/self-glow, mounting holes, Wi-Fi behind panel/antenna,
  IDC pin 8/mating height, diffuser stack, boot blanking, rail droop,
  attach/inrush (bundled supply and laptop port),
  OE quiescent, case fit/RSSI/heat, F1 temperature and drop in the closed case.
