# HUB75 speed, firmware settings and troubleshooting

**Start bring-up at 10 MHz. 20 MHz is a prototype test, not a promise.** With the
74HCT245D buffers the board is good for about 11.6 MHz by a worst-case estimate and
about 27 MHz in the likely case (calculated, Dec 30, 2026). Typical panel chips are rated 25 to 30 MHz. Nothing here has been measured yet; there is no prototype.

## Board limit

Data changes on one clock edge and the panel reads it on the other, so half a
clock period has to cover every timing error.

| Error source | Worst case | Likely |
|---|---|---|
| Traces: R/G/B are 15 to 36 mm shorter than CLK | 0.2 ns | 0.2 ns |
| U4 to U5 delay difference (G1 and G2 use U4; CLK, R1, B1, R2 and B2 use U5) | 28 ns | 9 ns |
| Slope of the edges at the buffer outputs, for panel inputs that switch at 0.7 x VCC | 7.7 ns | 2.6 ns |
| ESP32-S3 output skew (assumed) | 2 ns | 2 ns |
| Panel chip setup or hold time (assumed) | 5 ns | 5 ns |
| **Half period needed** | **about 43 ns** | **about 19 ns** |
| **Maximum clock** | **about 11.6 MHz** | **about 27 MHz** |

- The traces are not the limit. The two buffer chips are.
- 28 ns is Nexperia's 74HCT245D maximum delay (TI's CD74HCT245: 33 ns) at 4.5 V up to 85 C (12 ns typical). Its
  datasheet gives no minimum, so the worst case assumes 0. Two chips from one batch
  at the same temperature should match far better; 9 ns is an estimate.
- **The slope** (calculated, Dec 30, 2026): the delay is measured where the output passes 1.3 V (Nexperia data sheet Rev. 6, p. 8). An input that
  switches at 0.7 x VCC (CMOS), 3.15 V at 4.5 V, sees a rising edge later. The edge takes 15 ns at most from 10 to 90 %, 5 ns typical (p. 7).
  The row counts fully only for such an input. **For an input that switches at 1.3 V it is 0:** then 35 and 16 ns are needed, for about 14 and 31 MHz.
  Which kind the panel has is not known.
- What is left of the half period (calculated, Dec 30, 2026):

  | Clock | Half period | Worst case | Likely | Worst case, input at 1.3 V |
  |---|--:|--:|--:|--:|
  | 10 MHz | 50 ns | **7 ns** | 31 ns | 15 ns |
  | 16 MHz | 31 ns | **12 ns short** | 12 ns | 4 ns short |
  | 20 MHz | 25 ns | **18 ns short** | 6 ns | 10 ns short |

- All this needs at least 4.5 V at U4 and U5. Below that the data sheet promises no delay.

### Prototype test: 10 or 20 MHz

The owner chose the slower, cheaper and well-stocked 74HCT245D on Dec 23, 2026, and
left this question to the first prototypes.

1. Run the test images below at 10, 16 and a true 20 MHz (see `i2sspeed` below), on every prototype, cold and after
   an hour in the closed case.
2. At 20 MHz, measure data against clock at J4 (step 2 under "Where to measure").
   Pass: data steady for at least 5 ns on both sides of the clock edge.
3. Check whether 10 MHz is enough: refresh rate, flicker and colour depth. **By calculation it is**, with `min_refresh_rate` 200: 287 pictures per second with
   8 bits (calculated, Dec 30, 2026, from the data stream of the library; not measured). Still to be seen on the prototype: flicker and the smallest brightness, M8 in
   [`docs/prototype-test-plan.md`](docs/prototype-test-plan.md). Use the same `min_refresh_rate` at every clock.

| Result | Do |
|---|---|
| 20 MHz passes with margin | Keep the 74HCT245D |
| 20 MHz fails, no wrong pixel at 10 MHz | Keep the 74HCT245D and limit firmware to 10 MHz |
| Wrong pixels at 10 MHz too | In this order: drive strength 1 and `clkphase` false. Then 47 ohm in R17, by hand on one board, if the noise at J4 pin 13 is the cause (over 1.4 V after its falling edge, M7). Then a slower clock, if the time is the cause. **Not the SN74AHCT245**, see below |

**The SN74AHCT245 is no way out on this board** (calculated, Dec 30, 2026, nothing measured). Its fast edges make more noise: when many lines switch at once, U5's clock input sees 1.78 V even at drive 1, and it switches at typically 1.4 V.
So a wrong clock edge is possible. With 33 ohm at each output, which only a new board could have, 1.24 V would remain.

Its time alone would be enough, for about 29 MHz at worst and 41 likely (TI data sheet SCLS233S, p. 6 and 8): 1 to 9.5 ns delay, so 8.5 ns of difference at worst; 4 ns likely (9 ns scaled by
5.3 / 12). TI gives no edge time. The delay grows by 1.0 ns from 15 to 50 pF, which means about 1 ns more from 50 % (where TI measures) to 0.7 x VCC.
Half period needed: 17 and 12 ns.

- Trace lengths: `uv run scripts/routing/run.py --check`.

## Panel limit

**Read the marks on the panel's back, then look here.** Always start with `clock 10`, `phase false`, `drive 1`. All of this is read or calculated (Dec 30, 2026); nothing is measured.
"Try" = no data sheet, only the library's list or a forum. Commands: [test firmware](firmware/board-test/README.md#commands). Clock = the data sheet's limit.

| Mark on the chip | Setting | R17 | Clock | What to know |
|---|---|---|---|---|
| **Input buffer** `74HC245`, `SM74HC245`, `MW245`, `DP245D` | None | 0 ohm | | CMOS input |
| `MW245BC`, `MW245B`, `SM245TS`, any other `245` without HC or HCT, or no readable mark | None | 0 ohm, **after step 7e of the [test plan](docs/prototype-test-plan.md#with-the-panel)** | | Input level not published |
| `74HCT245`, or HCT, AHCT, ACT or LS in the name | None | **47 ohm** | | TTL input: almost no noise reserve on CLK |
| No buffer | By the LED driver | 0 ohm | | The LED drivers are CMOS |
| **LED driver** `ICN2037`, `ICN2037BP`, `SM16206`, `SM16208`, `DP5125` | `chip shiftreg` | | 30 MHz | Green and blue swapped? One owner of this panel says so (forum). Look with `t2 0.5 green` |
| `FM6124`, `FM6126A`, `ICN2038S` | `chip` with that name | | 30 MHz | FM6126A stays dark without it. The sheets of FM6126A and ICN2038S want LAT 3 clocks long, the library gives 1; it lists both as working |
| `MBI5124` | `chip mbi5124` | | 25 MHz | The library wants `phase true`, our firmware keeps `false`, which is right by the sheet (p. 12). Wrong picture: try `true` |
| `DP3246` | `chip dp3246` | | 25 MHz | Phase as MBI5124. Often comes with shift register rows, see below |
| `GS6238`, `RUL2038S` | Try `chip shiftreg` | | Not found | GS6238: green and blue swapped (forum) |
| `RUL6024` | Try `chip shiftreg` | | 25 MHz | The library says unsupported, one user says it works (forum). Its sheet asks for an OE pulse of 300 ns on p. 7, but 40 ns on p. 1: the darkest steps may fail |
| `ICN2053`, `ICND2153`, `ICND1065`, `FM6353`, `FM6363`, `FM6373`, `DP3264`, `DP3265`, `DP3364`, `DP3365`, `SM16169`, `SM16380`, `MBI515x` | **None** | | | Has its own picture memory (S-PWM). **Do not use this panel, tell us** |
| **Row chip** `74HC138`, `RUC7258`, `TC7258`, `TC7262`, `SM5166`, `DP32019B`, `ICN2012` | None | | | Parallel address: fits |
| `SM5266`, `SM5368`, `SM5388`, `DP32020` | **None in our firmware** | | | Shift register: rows wrong or dark. The library can do `SM5266`, `SM5368` and `DP32020` |
| **On the board** `32S` instead of `16S` | **None** | | | Needs line E, but our J4 pin 8 is ground. **Do not use this panel, tell us** |

- **Expected** (from photos of this panel, [the maker's](https://www.waveshare.com/rgb-matrix-p2.5-64x32.htm) and [an owner's](https://github.com/mrcodetastic/ESP32-HUB75-MatrixPanel-DMA/issues/706); other batches can differ):
  board `P2.5-16S-V1.0`, buffer MW245BC (blurred), rows RUC7258D, LED drivers ICN2037BP. So: `chip shiftreg`.
- **LED driver not readable:** try `shiftreg`, `fm6126a`, `icn2038s`, `mbi5124`, `dp3246`, each with `t2 0.5`.
- **Why the buffer matters:** at drive strength 1, the noise on CLK leaves a typical CMOS input 1.17 V of reserve (0.11 V if the noise is 1.8 times as high), but a TTL input only 0.07 V; 47 ohm in R17 raises that to 0.70 V.
  10 MHz and night dimming suit every chip here with a published sheet, except perhaps RUL6024. (Calculated, not measured.)

**The shortest light pulse** is one clock of OE. Most chips need 30 to 50 ns (data sheets; an old sheet of the ICN2037 says 60, RUL6024 300). One clock is 100 ns at 10 MHz, but 50 ns at 20 MHz:
at the limit, and the 74HCT245 can take up to 28 ns of it. So the darkest step may fail or look uneven at 20 MHz. A faster clock does not make the night darker either (calculated, Dec 30, 2026).

The panel's own input buffers and wiring can lower the clock limit. Record the marks of the real panel in `panel-verification.md`.

## Expected firmware settings

Names are from the
[ESP32-HUB75-MatrixPanel-DMA](https://github.com/mrcodetastic/ESP32-HUB75-MatrixPanel-DMA)
library, read from its source on Dec 23, 2026. No library has been chosen yet;
the values apply to any driver.

| Setting | Start with | Then |
|---|---|---|
| `i2sspeed` | `HZ_10M` (library default) | `HZ_20M` only if the prototype test above passes. Do not go above 20 MHz. **In library version 3.1.3 `HZ_20M` is really 160 / 7 = 22.9 MHz** (`gdma_lcd_parallel16.cpp` line 124). The build flag `S3_LCD_DIV_NUM=8` gives a true 20 MHz; it overrides every `i2sspeed`, also 10 MHz. |
| `driver` | `SHIFTREG` | Match the chip on the panel: [table above](#panel-limit). |
| `clkphase` | `false` | The library's default, `true`, inverts the clock: by its source the clock then rises while the data change. Check it on the scope: M6 in [`docs/prototype-test-plan.md`](docs/prototype-test-plan.md). The library forces the setting for some chips. |
| `latch_blanking` | Library default (4 at 10 MHz or less, 8 above) | Raise it if rows ghost |
| Drive strength of the panel lines | 1 on all of them; the library sets 3, so set it again after its start | Noise at U5's clock input is 83 % of the guaranteed limit at drive 1 and 172 % at drive 3 (calculated, Dec 30, 2026, times or divided by 1.8; nothing measured). M7 checks it |
| Colour depth | 8 bits | Lower it if refresh is too slow |
| `min_refresh_rate` | 200 (library default: 60) | At 10 MHz and 8 bits, 200 gives 287 pictures per second, for 6 % less light than 60, which gives only 76. 500 gives 514, for 16 % less light. Raise it if flicker is visible; a camera with a short exposure shows stripes at any clock. Calculated, not measured |
| Display buffer | Internal RAM | Keep it there and do not define `SPIRAM_DMA_BUFFER`. PSRAM is slower; about 13 MHz is a reported limit, not found in the library's current documentation. |
| Panel size | 64 x 32, 1/16 scan, one panel | |
| Pins | The pin map in [`docs/design-decisions.md`](docs/design-decisions.md#module-and-pins), E unused (-1) | |
| Green/blue order | Normal | Swap if colours are wrong; Adafruit notes its panel needs it |
| Brightness | Low, about 10% | Raise only up to the current cap |

### Current cap: 2.1 A

Production boards cannot measure panel current, so firmware estimates it. The prototype can: GPIO9 reads 0.5 V per A
([`docs/design-decisions.md`](docs/design-decisions.md#circuit)). On the prototype:

1. Calibrate GPIO9 with resistors on J2 (M2 in [`docs/prototype-test-plan.md`](docs/prototype-test-plan.md)). Then measure with the
   panel black (below about 60 mA, trust only the meter), and with full white at a few low brightness steps. Stay below 2.1 A.
2. Fit a line: current = idle + k x brightness x average pixel level.
3. In firmware, compute the estimate for each frame and lower brightness when
   it would pass 2.1 A.
4. Check red, green and blue alone too. They may draw different currents.

Until that is done, use a fixed low brightness.

**Use a watchdog that resets the chip** when the panel refresh stops. After a crash with OE low, one row pair stays lit at full current; a
reset releases OE, and R5 turns the panel off.

### Weak supply: the rule for the firmware

The board cannot read what the USB supply can give; a computer port may give only 0.5 A. Without a rule the clock restarts for ever on most supplies under about 2.4 A.
With this one, all 12 supplies tried and 400 random ones end in a clock that runs (calculated, Dec 30, 2026, not measured; [table](docs/prototype-test-plan.md#weak-supplies)).

1. **Four levels** of average panel current: the cap (2.1 A today), 1.0, 0.4 and 0.1 A. Keep the level and a counter **in flash**: most supplies cut the power, and RTC memory is lost.
2. **Down**, at the start, before the panel lights. After a brown-out reset: one level. After a power-on: counter + 1; at 3, one level and counter 0. After 24 h of running: counter 0.
3. **Up only by hand:** USER held for 5 s sets the highest level, also needed after a change to a better supply. A search upwards finds the limit only by falling over it. Show a small "weak supply" sign.
4. **Brown-out reset on, at 2.84 V** (default 2.44 V). With it off, the panel can stay lit while the chip is dead.
5. Prototype only: GPIO9 under 90 % of the expected current for 0.1 s: one level down.

The price: up to 9 restarts, once. Three pulls of the plug within a day also cost a level.

## Troubleshooting

**First, change one thing at a time and see what the fault follows:**

- Gone at 8 or 10 MHz: **timing**. Look at clock edge, clock quality, then skew.
- Gone at low brightness, same clock: **power**. Look at the 5 V rail and pigtail.
- The same at every speed and brightness: **settings or wiring**.

| Symptom | Likely cause | Try |
|---|---|---|
| Fully dark | OE held high, wrong `driver`, no panel power | D3 lit? 5 V at J2? OE toggling at TP4? Then the `FM6126A` setting |
| Image shifted by one pixel | Wrong clock edge | Flip `clkphase` |
| Random sparkle or wrong pixels | Timing margin or a ringing clock | Lower the speed, then scope CLK |
| Faint copy of a row above or below | Row switching while lit | Raise `latch_blanking` |
| Rows in the wrong place or repeated | A/B/C/D line or scan setting | Light one row at a time; check A to D at J4 |
| One colour missing in one half | One of R1 to B2 | Solid red, green, blue; check that line at J4 |
| Green and blue swapped | Panel colour order | Swap in firmware |
| Flicker | Refresh too low | Raise `min_refresh_rate` to 200 or 500, then lower the colour depth |
| Dimming, colour shift or resets on white | 5 V droop | Scope 5 V at TP1 and at the panel |
| Panel cuts out after minutes, returns after cooling | The supply's own current or heat limit. Not F1: a one-time fuse stays open | Measure total current; try another supply; lower the cap |
| Wi-Fi drops when the panel runs | Clock noise at the antenna | Compare RSSI at 8, 10, 16 and 20 MHz and with the panel off |

Useful test images: solid red, green, blue and white; one lit row stepping down;
one lit column stepping across; a one-pixel checkerboard, which is the hardest
on data timing.

### Where to measure

J4's pins can be probed from the side facing away from the panel. Use a short
ground spring, not a long clip lead, which adds ringing of its own. **Ground at J4 pin 4 for the data lines R1, G1, B1, R2 and
G2** (2.5 to 3.6 mm; pin 16 is 13 to 18 mm from R1, B1 and G2), and at pin 16 for CLK, LAT and OE. With two probes, give each its own ground.

| Signal | Before the buffer (3.3 V) | At the panel connector (5 V) |
|---|---|---|
| CLK | U5 pin 8, the third pin from the left end of the upper row; ground at pin 10, the end of that row, 2.5 mm away | J4 pin 13, or R17, marked CLK |
| OE | TP4 | J4 pin 15 |
| R1, for data timing | - | J4 pin 1 |
| LAT | - | J4 pin 14 |
| +5V | TP1 ([no bench supply together with USB](panel-verification.md#never-two-5-v-supplies-never-a-live-plug)) | J2 pins 3 and 4, ground on pins 1 and 2 |

1. **Clock shape at J4 pin 13:** clean edges between about 0 and 5 V. Ringing
   that swings back through the 1 to 3.5 V range can clock the panel twice.
2. **Data against clock:** trigger on CLK (pin 13) and view R1 (pin 1). Data
   should be steady for at least 5 ns on both sides of the edge the panel uses.
   Repeat with G2 (pin 6) and B1 (pin 3).
3. **Buffer or ESP32?** Compare U5 pin 8 with J4 pin 13 (or the left end of R17, the U5 side). The delay should be about 12
   ns, 28 ns at most.
4. **5 V rail:** watch TP1 while switching between black and white. Compare with
   the voltage at the panel end of the pigtail.

### If it is the hardware

- **Ringing clock:** not expected; a simulation shows clean edges without a
  resistor (`scripts/crosscheck/README.md`). R17, marked CLK, stays 0 ohm for the order.
  Only if the panel's buffer has a TTL input ([table above](#panel-limit)), or if J4 pin 13 shows more than 1.4 V after its falling edge (M7): 47 ohm, by hand on one board. It takes this noise from 1.33 to 0.70 V, for about 1 ns of delay (calculated, Dec 30, 2026).
- **Buffer skew or slow edges:** lower the clock. Do not fit the SN74AHCT245, [see above](#prototype-test-10-or-20-mhz). G1 and G2 are the colour lines in the other package, so they show it first.
- **5 V droop:** almost all of it is lost in the USB cable, the supply and F1. Use a shorter or thicker USB cable or a 5.1 V supply, shorten the
  pigtail, or lower the cap. A larger C2 does not help: by calculation 1000 uF gains 12 mV.

## Sources

- Buffer: [Nexperia 74HCT245D](https://www.lcsc.com/datasheet/C5979.pdf); faster, but too noisy for this board: [TI SN74AHCT245](https://www.ti.com/lit/ds/symlink/sn74ahct245.pdf)
- Panel chips: [ICN, FM, MBI5124, MW245, TC7258 and SM74HC138](https://github.com/ironsheep/P2-HUB75-LED-Matrix-Driver/tree/main/DOCs); [SM16208SJ, SM5266, SM5368](https://www.linkage.cn/xianshiping/620.html);
  [MW245BC](https://www.chinaasic.com/websiteManage/product/20260511152722345.pdf) (one page, no level); [RUC7258](http://www.chelec.com.cn/uploadfile/2019/0918/20190918052835171.pdf); [RUL6024](http://en.ruichips.com/Solutions/20.html);
  [DP3246B](https://www.lipuxin.com/_120241227/1505147262.pdf), [DP5125E](https://www.lipuxin.com/_120241227/1504598661.pdf), [DP245D](https://www.lipuxin.com/_120241227/1530254976.pdf), [DP32020A](https://www.lipuxin.com/_120250318/1616173923.pdf)
- MBI5124: [datasheet copy](https://static.chipdip.ru/lib/133/DOC013133408.pdf)
- FM6124: [datasheet copy](https://www.docdroid.net/Oy5GKYW/fm6124-pdf), [JLCPCB listing](https://jlcpcb.com/partdetail/Shenzhen_FumanElec-FM6124/C2887410)
- Settings: [ESP32-HUB75-MatrixPanel-DMA](https://github.com/mrcodetastic/ESP32-HUB75-MatrixPanel-DMA), [ESPHome HUB75](https://esphome.io/components/display/hub75/) (offers 8, 10, 16 and 20 MHz)
