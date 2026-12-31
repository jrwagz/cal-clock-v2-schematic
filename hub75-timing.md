# HUB75 speed, firmware settings and troubleshooting

**Start bring-up at 10 MHz. 20 MHz is a prototype test, not a promise.** With the
74HCT245D buffers the board is good for about 11.6 MHz at J4 by a worst-case estimate and
about 27 MHz in the likely case (calculated, Dec 30, 2026). Typical panel chips are rated 25 to 30 MHz. Nothing on this page is measured yet.

## Board limit

Data changes on one clock edge and the panel reads it on the other, so half a clock period has to cover every error.

| Error source | Worst case | Likely |
|---|---|---|
| Traces: R/G/B are 15 to 36 mm shorter than CLK | 0.2 ns | 0.2 ns |
| U4 to U5 delay difference (G1 and G2 use U4; CLK, R1, B1, R2 and B2 use U5) | 28 ns | 9 ns |
| Slope of the edges at the buffer outputs, for panel inputs that switch at 0.7 x VCC | 7.7 ns | 2.6 ns |
| ESP32-S3 output skew (assumed) | 2 ns | 2 ns |
| Panel chip setup or hold time (assumed) | 5 ns | 5 ns |
| **Half period needed** | **about 43 ns** | **about 19 ns** |
| **Maximum clock at J4** | **about 11.6 MHz** | **about 27 MHz** |

- **The panel's own buffers are not in this table.** If CLK and a colour pass through two 74HC245 there, the same method adds 23 ns at worst, 7 likely: 66 and 26 ns, for 7.6 and 20 MHz
  (calculated). The size is unsure: which lines share a chip is not known, and the only sheet with a minimum (DP245D) has about 1 ns of spread.
- The two buffer chips are the limit, not the traces.
- 28 ns is Nexperia's 74HCT245D maximum delay (TI's CD74HCT245: 33 ns) at 4.5 V up to 85 C (12 ns typical). No
  minimum is published, so the worst case assumes 0. Two chips from one batch should match far better; 9 ns is an estimate.
- **The slope:** the delay counts to 1.3 V (Nexperia Rev. 6, p. 8), but a CMOS input switches at 0.7 x VCC, 3.15 V at 4.5 V.
  The edge takes 15 ns at most, 5 ns typical (p. 7). **For an input that switches at 1.3 V the row is 0:** 35 and 16 ns, about 14 and 31 MHz. Which kind the panel has is not known.
- What is left of the half period at J4:

  | Clock | Half period | Worst case | Likely | Worst case, input at 1.3 V |
  |---|--:|--:|--:|--:|
  | 10 MHz | 50 ns | **7 ns** | 31 ns | 15 ns |
  | 16 MHz | 31 ns | **12 ns short** | 12 ns | 4 ns short |
  | 20 MHz | 25 ns | **18 ns short** | 6 ns | 10 ns short |

- All this needs at least 4.5 V at U4 and U5. Below that the data sheet promises no delay.

### Prototype test: 10 or 20 MHz

The owner chose the slower, cheaper 74HCT245D on Dec 23, 2026, and left this question to the prototypes.

1. Run the test images below at 10, 16 and a true 20 MHz (see `i2sspeed` below), on every prototype, cold and after
   an hour in the closed case.
2. At 20 MHz, measure data against clock at J4 (step 2 under "Where to measure"). Pass: steady for at least 5 ns on both sides of the edge.
3. Check whether 10 MHz is enough: refresh rate, flicker and colour depth. **By calculation it is**, with `min_refresh_rate` 200: 287 pictures per second with
   8 bits. The prototype must show flicker and the smallest brightness, M8 in
   [`docs/prototype-test-plan.md`](docs/prototype-test-plan.md). Use the same `min_refresh_rate` at every clock.

| Result | Do |
|---|---|
| 20 MHz passes with margin | Keep the 74HCT245D |
| 20 MHz fails, no wrong pixel at 10 MHz | Keep the 74HCT245D and limit firmware to 10 MHz |
| Wrong pixels at 10 MHz too | In this order: drive strength 1 and `clkphase` false. Then 47 ohm in R17, by hand on one board, if the noise at J4 pin 13 is the cause (over 1.4 V after its falling edge, M7). Then [8 MHz](#expected-firmware-settings), if the time is the cause. **Not the SN74AHCT245**, see below |

**The SN74AHCT245 is no way out on this board** (calculated). When many lines switch at once, U5's clock input sees 1.78 V even at drive 1, and it switches at typically 1.4 V:
a wrong clock edge is possible. 33 ohm at each output, only on a new board, would leave 1.24 V. Its time alone would be enough: 17 and 12 ns, about 29 MHz at worst and 41 likely
(TI SCLS233S, p. 6: 1 to 9.5 ns delay).

- Trace lengths: `uv run scripts/routing/run.py --check`.

## Panel limit

**Read the marks on the panel's back, then look here.** Always start with `clock 10`, `phase false`, `drive 1`. All of this is read or calculated.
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
| `RUL6024` | Try `chip shiftreg` | | 25 MHz | The library contradicts itself: unsupported in its lists, but its panel table has a 64x32 panel with it that works, with `latch_blanking` 1. Its sheet asks for an OE pulse of 300 ns on p. 7, but 40 ns on p. 1: the darkest steps may fail |
| `ICN2053`, `ICND2153`, `ICND1065`, `FM6353`, `FM6363`, `FM6373`, `DP3264`, `DP3265`, `DP3364`, `DP3365`, `SM16169`, `SM16380`, `MBI515x`; by the library's lists also `LS9930`, `LS9931`, `LS9936`, `MBI5051`, `MBI5052`, `MBI5053`, `MBI6024`, `ICND2046AP`, `ICND2055CP`, `DP3356`, `HX6158SP`, `SUM2033` | **None** | | | Has its own picture memory (S-PWM). **Do not use this panel, tell us** |
| **Row chip** `74HC138`, `RUC7258`, `TC7258`, `TC7262`, `SM5166`, `DP32019B`, `ICN2012` | None | | | Parallel address: fits |
| `SM5266`, `SM5368`, `SM5388`, `DP32020` | **None in our firmware** | | | Shift register: rows wrong or dark. The library can do `SM5266`, `SM5368` and `DP32020` |
| **On the board** `32S` instead of `16S` | **None** | | | Needs line E, but our J4 pin 8 is ground. **Do not use this panel, tell us** |

- **Expected** (from photos of this panel, [the maker's](https://www.waveshare.com/rgb-matrix-p2.5-64x32.htm) and [an owner's](https://github.com/mrcodetastic/ESP32-HUB75-MatrixPanel-DMA/issues/706); other batches can differ):
  board `P2.5-16S-V1.0`, buffer MW245BC (blurred), rows RUC7258D, LED drivers ICN2037BP. So: `chip shiftreg`.
- **LED driver not readable:** try `shiftreg`, `fm6126a`, `icn2038s`, `mbi5124`, `dp3246`, each with `t2 0.5`.
- **Why the buffer matters:** at drive strength 1, the noise on CLK leaves a typical CMOS input 1.17 V of reserve (0.11 V if it is 1.8 times as high), a TTL input only 0.07 V, or 0.70 V with 47 ohm in R17.
  10 MHz and night dimming suit every chip here with a published sheet, except perhaps RUL6024.

**The shortest light pulse** is one clock of OE. Most chips need 30 to 50 ns (data sheets; an old sheet of the ICN2037 says 60, RUL6024 300). One clock is 100 ns at 10 MHz, but 50 ns at 20 MHz,
and the 74HCT245 can take up to 28 ns of it. So the darkest step may fail or look uneven at 20 MHz: a faster clock does not make the night darker.

Record the marks of the real panel in `panel-verification.md`.

## Expected firmware settings

Names are from
[ESP32-HUB75-MatrixPanel-DMA](https://github.com/mrcodetastic/ESP32-HUB75-MatrixPanel-DMA)
3.1.3, read from its source.

| Setting | Start with | Then |
|---|---|---|
| `i2sspeed` | `HZ_10M` (library default) | `HZ_20M` only if the prototype test above passes. Do not go above 20 MHz. **`HZ_20M` is really 160 / 7 = 22.9 MHz** (`gdma_lcd_parallel16.cpp` line 124). The build flag `S3_LCD_DIV_NUM=8` gives a true 20 MHz, whatever `i2sspeed` says. **`HZ_8M` alone gives 10 MHz.** A true 8 MHz needs `S3_LCD_DIV_NUM=20` with it: 230 pictures per second at a `min_refresh_rate` of 200 (calculated). In our test firmware: `clock 8`. |
| `driver` | `SHIFTREG` | Match the chip on the panel: [table above](#panel-limit). |
| `clkphase` | `false` | The library's default, `true`, inverts the clock: by its source the clock then rises while the data change. Check it on the scope: M6 in [`docs/prototype-test-plan.md`](docs/prototype-test-plan.md). The library forces the setting for some chips. |
| `latch_blanking` | Library default (4 at 10 MHz or less, 8 above) | Raise it if rows ghost, to 8 at most. Above 10 MHz it is 8 already: go back to 10 MHz and set 8 there, 0.8 instead of 0.4 or 0.5 us. Our test firmware has no command for it |
| Drive strength of the panel lines | 1 on all of them; the library sets 3, so set it again after its start | Noise at U5's clock input is 83 % of the guaranteed limit at drive 1 and 172 % at drive 3 (calculated, times or divided by 1.8). M7 checks it |
| Colour depth | 8 bits | Lower it if refresh is too slow |
| `min_refresh_rate` | 200 (library default: 60) | At 10 MHz and 8 bits, 60 gives only 76 pictures per second. 200 gives 287 for 6 % less light, 500 gives 514 for 16 % less. **They also cost dark colours** at the lowest brightness: with 60, 200 and 500, values up to 4, 30 and 50 of 255 are black at level 1 (OE one clock wide), up to 4, 13 and 30 at levels 2 and 3. From level 4 (200) or 8 (500) no more is lost than with 60. Raise it if flicker is visible |
| Display buffer | Internal RAM | Do not define `SPIRAM_DMA_BUFFER`: the library allows it only with octal PSRAM (at 13.3 MHz), and our N8R2 has quad. |
| Panel size | 64 x 32, 1/16 scan, one panel | |
| Pins | The pin map in [`docs/design-decisions.md`](docs/design-decisions.md#module-and-pins), E unused (-1) | |
| Green/blue order | Normal | Swap if colours are wrong |
| Brightness | Low, about 10% | Raise only up to the current cap |

### Current cap: 2.1 A

**This is the limit of the board. In the clock's PETG case the firmware allows less: the lower of 0.5 A and the [heat rule](docs/heat-tool.md#a-rule-for-the-firmware)** ([what fits into 0.5 A](docs/enclosure-models.md#petg)).

Firmware estimates the panel current. Only the prototype can measure it: GPIO9 reads 0.5 V per A
([`docs/design-decisions.md`](docs/design-decisions.md#circuit)). On the prototype:

1. Calibrate GPIO9 with resistors on J2 (M2 in [`docs/prototype-test-plan.md`](docs/prototype-test-plan.md)). Then measure with the
   panel black (below about 60 mA, trust only the meter), and with full white at a few low brightness steps. Stay below 2.1 A.
2. Fit a line: current = idle + k x brightness x average pixel level.
3. In firmware, estimate each frame and lower brightness when it would pass the cap.
4. Check red, green and blue alone too. They may differ.

Until then, use a fixed low brightness.

**Use a watchdog that restarts the chip** when the panel refresh stops: after a crash with OE low, one row pair stays lit at full current. **Not every restart releases OE** (reference manual v1.8, 7.1; ESP-IDF 5.5, `esp_restart_noos()`):

- Released, so R5 turns the panel off: power-on, RESET, brown-out, and a watchdog stage that resets the core or the system.
- **Not released:** `esp_restart()`, a crash and the task watchdog reset only the CPUs. OE and the buzzer pin stay with the units that drive them, at an unknown level.

**So the clock's firmware must** set OE high and the buzzer low before each software restart and in the crash and watchdog handlers, as the test firmware does. Or it uses a watchdog that resets the whole digital part.

### Weak supply: the rule for the firmware

The board cannot read what the supply can give; a computer port may give only 0.5 A. Without a rule the clock restarts for ever on most supplies under about 2.4 A.
With it, all 12 supplies tried and 400 random ones end in a running clock (calculated; [table](docs/prototype-test-models.md#weak-supplies)).

1. **Four levels** of average panel current: the cap (2.1 A was calculated), 1.0, 0.4 and 0.1 A. With the cap of 0.5 A for PETG the level of 1.0 A falls away. Keep the level and a counter **in flash**: most supplies cut the power, and RTC memory is lost.
2. **Down**, at the start, before the panel lights. After a brown-out reset: one level. After a power-on: counter + 1; at 3, one level and counter 0. After 24 h of running: counter 0.
3. **Up only by hand:** USER held for 5 s sets the highest level, also needed after a change to a better supply. Show a small "weak supply" sign.
4. **Brown-out reset on, at 2.84 V** (default 2.44 V). Without it, the panel can stay lit with a dead chip.
5. Prototype only: GPIO9 under 90 % of the expected current for 0.1 s: one level down.

The price: up to 9 restarts, once. Three unplugs within a day also cost a level.

### Pictures that spare C2, and saving settings

For the clock's firmware. Calculated with 470 uF assumed on the panel, picture at about 0.5 A; nothing is measured.

- **Do not put bright bars on the same scan rows of both halves.** Row y and row y + 16 light up together, and C2 then carries the current at low frequency: 158 mA with a time and a date bar, limit 175 mA (120 to 999 Hz).
  Move one bar by 8 rows: 105 mA, a third less, at the same light.
- **A higher refresh rate makes such a picture worse:** 176 mA at 514 Hz instead of 287 Hz, over the limit.
- **Save settings only when they have changed, and at most every 15 minutes:** the flash is good for 100,000 erases (module data sheet, p. 4). The level and counter of the [weak-supply rule](#weak-supply-the-rule-for-the-firmware) are saved at once; they change rarely.

## Troubleshooting

**Change one thing at a time and see what the fault follows:**

- Gone at 10 MHz, or only at 8, the slowest setting: **timing**. Look at clock edge, clock quality, then skew.
- Gone at low brightness, same clock: **power**. Look at the 5 V rail and pigtail.
- The same at every speed and brightness: **settings or wiring**.

| Symptom | Likely cause | Try |
|---|---|---|
| Fully dark | OE held high, wrong `driver`, no panel power | D3 lit? 5 V at J2? OE toggling at TP4? Then the `FM6126A` setting |
| Image shifted by one pixel | Wrong clock edge | Flip `clkphase` |
| Random sparkle or wrong pixels | Timing margin or a ringing clock | 10 MHz, then scope CLK |
| Faint copy of a row above or below | Row switching while lit | `latch_blanking` 8 at 10 MHz |
| Rows in the wrong place or repeated | A/B/C/D line or scan setting | Light one row at a time; check A to D at J4 |
| One colour missing in one half | One of R1 to B2 | Solid red, green, blue; check that line at J4 |
| Green and blue swapped | Panel colour order | Swap in firmware |
| Flicker | Refresh too low | Raise `min_refresh_rate` to 200 or 500, then lower the colour depth |
| Dimming, colour shift or resets on white | 5 V droop | Scope 5 V at TP1 and at the panel |
| Panel cuts out after minutes, returns after cooling | The supply's own current or heat limit. Not F1: a one-time fuse stays open | Measure total current; try another supply; lower the cap |
| Wi-Fi drops when the panel runs | Clock noise at the antenna | Compare RSSI at 10, 16 and 20 MHz and with the panel off |

Test images: solid red, green, blue and white; one lit row or column stepping;
a one-pixel checkerboard, the hardest on data timing.

### Where to measure

Probe J4's pins from the side facing away from the panel, with a short
ground spring: a long clip lead rings. **Ground at J4 pin 4 for the data lines R1, G1, B1, R2 and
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
2. **Data against clock:** trigger on CLK (pin 13) and view R1 (pin 1). Data must be steady for 5 ns on both sides of the edge the panel uses.
   Also G2 (pin 6) and B1 (pin 3).
3. **Buffer or ESP32?** Compare U5 pin 8 with J4 pin 13 (or the left end of R17). The delay should be about 12 ns, 28 at most.
4. **5 V rail:** watch TP1 while switching between black and white. Compare with the panel end of the pigtail.

### If it is the hardware

- **Ringing clock:** not expected (simulation, `scripts/crosscheck/README.md`). R17, marked CLK, stays 0 ohm for the order.
  Only if the panel's buffer has a TTL input ([table above](#panel-limit)), or if J4 pin 13 shows more than 1.4 V after its falling edge (M7): 47 ohm, by hand on one board. It takes this noise from 1.33 to 0.70 V, for about 1 ns of delay (calculated).
- **Buffer skew or slow edges:** 10 MHz or [8](#expected-firmware-settings), [no SN74AHCT245](#prototype-test-10-or-20-mhz). G1 and G2, in the other package, show it first.
- **5 V droop:** almost all in the USB cable, the supply and F1. Use a shorter or thicker USB cable, a 5.1 V supply, a shorter
  pigtail, or a lower cap. A larger C2 does not help: by calculation 1000 uF gains 12 mV.

## Sources

- Buffer: [Nexperia 74HCT245D](https://www.lcsc.com/datasheet/C5979.pdf); faster, but too noisy for this board: [TI SN74AHCT245](https://www.ti.com/lit/ds/symlink/sn74ahct245.pdf)
- Panel chips: [ICN, FM, MBI5124, MW245, TC7258 and SM74HC138](https://github.com/ironsheep/P2-HUB75-LED-Matrix-Driver/tree/main/DOCs); [SM16208SJ, SM5266, SM5368](https://www.linkage.cn/xianshiping/620.html);
  [MW245BC](https://www.chinaasic.com/websiteManage/product/20260511152722345.pdf) (one page, no level); [RUC7258](http://www.chelec.com.cn/uploadfile/2019/0918/20190918052835171.pdf); [RUL6024](http://en.ruichips.com/Solutions/20.html);
  [DP3246B](https://www.lipuxin.com/_120241227/1505147262.pdf), [DP5125E](https://www.lipuxin.com/_120241227/1504598661.pdf), [DP245D](https://www.lipuxin.com/_120241227/1530254976.pdf), [DP32020A](https://www.lipuxin.com/_120250318/1616173923.pdf)
- MBI5124: [datasheet copy](https://static.chipdip.ru/lib/133/DOC013133408.pdf)
- FM6124: [datasheet copy](https://www.docdroid.net/Oy5GKYW/fm6124-pdf), [JLCPCB listing](https://jlcpcb.com/partdetail/Shenzhen_FumanElec-FM6124/C2887410)
- Settings: [ESP32-HUB75-MatrixPanel-DMA](https://github.com/mrcodetastic/ESP32-HUB75-MatrixPanel-DMA), [ESPHome HUB75](https://esphome.io/components/display/hub75/)
