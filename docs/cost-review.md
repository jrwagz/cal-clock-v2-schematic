# Cost review: what could be cut, and what it costs us

From issue #24. **On Dec 23, 2026 the owner adopted items 1, 2, 4, 5 and 6. They are in v0.1.0-alpha.2.**
On Dec 25, 2026 the owner also adopted two layers (item 8, with HASL), with a new placement that keeps 95.8 % of the back as
one ground area, and removed J5, R6 and R7. They came back for the prototype on the same day (`docs/design-decisions.md`).

## Result

| Per board | v0.1.0-alpha.1 | v0.1.0-alpha.2 | Saved |
|---|--:|--:|--:|
| JLCPCB assembles, @20 | $24.81 | $20.48 | $4.32 |
| JLCPCB assembles, @50 | $17.75 | $14.41 | $3.34 |
| Self-assembled, @20 | $20.02 | $15.79 | $4.24 |
| Self-assembled, @50 | $14.84 | $11.53 | $3.31 |

- The saving is about $0.15 @20 and $0.08 @50 less than the five items added up. Items 4 and 5 both count the feeder of the
  old I2C pull-ups, and the board keeps R6 and R7 (as 5.1k) so that J5 still works.
- **Open for the prototype:** 10 or 20 MHz panel clock (`hub75-timing.md`), and 3.3 V
  ripple with the new LDO.
- **Adopted on Dec 25, 2026:** item 3, the N8R2 module.
- **Taken back on Dec 30, 2026 (owner):** item 5. The board uses the VEML7700 again, as U8, and U6, R16 and C11 are gone.

**The rest of this file is the analysis as it was made, against v0.1.0-alpha.1.** "Now" and "today" below mean that
version. To reproduce its numbers, run the script at commit `c24d4da`. The script on this branch prices what is left.

All figures are US dollars per board at JLCPCB, landed (feeders, solder joints, shipping and 35% duty
included), from `uv run scripts/cost_scenarios.py`, with prices read on Dec 23, 2026. "@20" and "@50" are
boards per order. Savings are for JLCPCB assembly unless a line says otherwise.

## Baseline

| | @20 | @50 |
|---|--:|--:|
| JLCPCB assembles | $24.81 | $17.75 |
| Self-assembled (labor, paste and spoiled boards not priced) | $20.02 | $14.84 |

This replaces the older estimate of about $14.30 at 10 boards, which assumed 5 Extended parts.

## Main findings

1. **Three part swaps save $2.14 @20 and $2.19 @50, on the same pads.** One of them also ends the
   74AHCT245 shortage (issue #28).
2. **Green mask does not unlock Economic assembly.** JLCPCB lists the ESP32 module (U3) and the RGB LED (D2)
   as "PCBA Type: Standard Only". The same goes for every WROOM-1, WROOM-1U and MINI-1 variant in stock. The
   $36.18 to $36.94 per order that we expected from green mask is really $8.00 before duty.
3. **Two layers save $2.19 @20 but only $0.53 @50,** and four automatic re-routes all left the ground
   copper split. Not worth it for this layout.
4. **Basic parts save no feeder fee here.** Standard assembly charges $1.55 for every part number, Basic or
   Extended. Only fewer part numbers help: $0.10 @20 and $0.04 @50 each.

## Ranked options

| # | Change | Saves @20 | Saves @50 | Effort | Risk or tradeoff | Recommendation |
|--:|---|--:|--:|---|---|---|
| 1 | U2: AP2114HA-3.3TRG1 (C460314) in place of AP7361C-33E | $0.94 | $0.89 | Part number | Low. Same pads and pin order | **Adopted** |
| 2 | U4, U5: Nexperia 74HCT245D (C5979) in place of 74AHCT245 | $0.69 | $0.66 | Part number | Slower: worst-case panel clock falls from about 29 to 11.6 MHz | **Adopted**; speed to be tested on the prototype |
| 3 | U3: N8R2 module (C2913204) in place of N8R8 | $0.51 | $0.64 | Part number | 2 MB PSRAM, not 8 MB | **Adopted** Dec 25, 2026 |
| 4 | Share resistor values: R6, R7 to 5.1k; R15 to 1.5k | $0.22 | $0.09 | Values only | D4 about half as bright | **Adopted** |
| 5 | U6: ALS-PT19 phototransistor (C146233) on a spare ADC pin | $1.30 | $1.13 | Schematic, layout, firmware | Uncalibrated; range and reading in the case unknown | **Adopted**; to be tested on the prototype |
| 6 | HASL in place of ENIG, 4 layers, black | $1.32 | $0.65 | None | Logo loses its gold; less flat USB-C pads | **Adopted** |
| 7 | Green mask, 4 layers, ENIG | $0.54 | $0.22 | None | Logo loses its black field | Reject: small, and no Economic |
| 8 | 2 layers, black, ENIG | $2.19 | $0.53 | Re-place and re-route | Ground, EMC and Wi-Fi risk before any prototype | Reject for rev A |
| 9 | Green, Economic, owner solders U3 and D2 | $3.01 | $1.36 | Hand work on every board | 41 pads per module, one hidden under it; edge parts not confirmed | Reject; full self-assembly saves more |
| 10 | C4: 10 uF like C3 and C8 | $0.11 | $0.05 | Value | Less margin in Wi-Fi peaks | Reject |

Items 1 to 3 add up to $2.14 @20 and $2.19 @50; with item 4, $2.36 and $2.27. That is 9% to 13% of the board
cost. If self-assembled, items 1 to 3 save $2.46 and $2.24.

## The three swaps

### U2: AP2114HA-3.3TRG1

| | AP7361C-33E (now) | AP2114HA-3.3 |
|---|---|---|
| Pins 1 / 2 and tab / 3 | IN / GND / OUT | IN / GND / OUT |
| Rated current | 1 A | 1 A |
| Dropout at 1 A | 360 mV typical | 450 mV typical, 750 mV maximum |
| Input, recommended maximum | 6.0 V | 6.0 V |
| Output capacitor | 2.2 uF ceramic or more | Characterised with 4.7 uF ceramic; we fit 22 uF |
| JLCPCB stock / price at 20 | 1,086 / $0.993 | 4,045 / $0.268 |

- The input is about 4.8 V at full panel load, so the dropout leaves at least 0.7 V to spare.
- **Order the "HA" part.** The plain "H" has the 1117 pin order and would put 5 V on ground.
- Not checked: whether Diodes marks it "not for new designs", and the datasheet copy is from 2013. Check 3.3 V
  ripple in Wi-Fi bursts on the prototype, as already planned.
- Rejected: LDL1117 (saves $0.64 @20) and AMS1117 (saves $1.07 @20) have another pin order, so U2 needs
  re-routing. 1117-type parts also usually need 1.1 to 1.3 V of headroom
  (not read from this part's datasheet), which would leave as little as 0.2 V.

### U4, U5: 74HCT245D

- Same pin order and 7.5 mm SO-20 body (SOT163-1, JEDEC MS-013) as the DW package. Inputs switch at 0.8 and 2.0 V, so
  3.3 V drive is fine.
- Stock is 7,198, against 37 for the part we use now. 20 boards need 40.
- **The cost is speed.** Delay at 4.5 V is 12 ns typical and 28 ns maximum to 85 C, against 5.3 and 9.5 ns. R/G/B go
  through U4 and CLK through U5, so their difference matters. With the budget in `hub75-timing.md`:

| | 74AHCT245 | 74HCT245 |
|---|--:|--:|
| Worst case (74HCT245: no minimum delay is published, so 0 is assumed; 74AHCT245: 1 ns) | 29 MHz | 11.6 MHz |
| Likely (same spread, scaled to the slower part) | 41 MHz | 27 MHz |

  Calculated again on Dec 30, 2026, with the slope of the edges, for a panel with CMOS inputs.

- Bring-up starts at 10 MHz, which is still safe (7 ns to spare at J4 in the worst case, without the buffers of the panel). The planned step to 20 MHz depends on the real parts, so the prototype decides.
- **There is no way back on this board:** SN74AHCT245DWR fits the same pads (+$0.69 @20, +$0.66 @50), but it can make [wrong clock edges](../hub75-timing.md#prototype-test-10-or-20-mhz).
- TI 74AHCT245 in TSSOP-20 (C10910, stock 2,507) is no way out either. It is the same fast chip, so expect the same fault (not calculated for this body). It saves $0.33 @20 and $0.34 @50, but
  also needs new footprints, re-routing, and an exception to "SOIC over TSSOP".

### U3: ESP32-S3-WROOM-1-N8R2

- [`design-decisions.md`](design-decisions.md#module-and-pins) already calls every WROOM-1 with 8 MB of flash or more drop-in. Stock is 18,098.
- It is rated to 85 C; the N8R8 is rated to 65 C. That helps in a closed case behind a warm panel.
- The display buffer belongs in internal RAM anyway (`hub75-timing.md`). PSRAM is for web pages, images and TLS.
- The N8, without PSRAM, saves $0.72 @20 but the same as N8R2 @50 ($0.65 against $0.64), so it is not worth losing PSRAM.
- Issue #28 says JLCPCB matched C2913201 to an N16R8. JLCPCB's part page and parts search both say N8R8, so `BOM.md` is right. The N16R8 is C2913202.

## Layers, mask and finish

| Board | Assembly | Saves @20 | Saves @50 |
|---|---|--:|--:|
| 4 layers, black, ENIG (now) | Standard | - | - |
| 4 layers, black, lead-free HASL | Standard | $0.94 | $0.47 |
| 4 layers, black, HASL | Standard | $1.32 | $0.65 |
| 4 layers, green, ENIG | Standard | $0.54 | $0.22 |
| 4 layers, green, HASL | Standard | $1.86 | $0.87 |
| 2 layers, black or green, ENIG | Standard | $2.19 | $0.53 |
| 2 layers, black or green, HASL | Standard | $3.51 | $1.18 |
| 4 layers, green, ENIG | Economic, owner solders U3, D2 | $3.01 | $1.36 |
| 4 layers, green, HASL | Economic, owner solders U3, D2 | $4.31 | $1.98 |
| 2 layers, green, ENIG | Economic, owner solders U3, D2 | $4.64 | $1.64 |
| 2 layers, black, HASL | Economic, owner solders U3, D2 | $5.93 | $2.26 |

The bare-board prices of the first four rows, and of 2 layers with black ENIG, match live JLCPCB quotes of Dec 23, 2026
in `cost/pricing.yaml` within 1%. The other rows are model only.

### Experiment: the same board on 2 layers

The router already uses only the outer layers, so the test was to delete the two inner ground planes, route again, and
rerun DRC, `si_report.py` and `pi_report.py`. A higher B.Cu cost keeps more of the bottom as ground.

| | 4 layers now | B.Cu cost 1 | 3 | 8 | 20 |
|---|--:|--:|--:|--:|--:|
| DRC, unconnected ground | 0 | 6 | 5 | 2 | 1 |
| DRC, other | 0 | 4 | 2 | 0 | 1 |
| Signal length with no ground on the facing layer (mm) | 0.1 | 730 | 561 | 476 | 452 |
| The same, USB D+ / D- (mm of about 72) | 0 / 0 | 42 / 42 | 36 / 36 | 27 / 57 | 25 / 55 |
| Total signal length (mm) | 1,423 | 1,429 | 1,524 | 1,580 | 1,650 |
| 5 V drop, F1 to J2 at 2.5 A (mV) | 6.1 | 6.1 | 6.1 | 6.1 | 6.1 |
| Ground drop, J2 to J1 at 2.55 A (mV) | 2.3 | 10.1 | 8.3 | 13.6 | 16.0 |

- **No variant passes DRC.** Where the report gives a place, the ground splits near U4 and at J4 pin 4. Hand layout might fix that; this test
  does not prove it impossible.
- **Power is not the problem.** 16 mV is small beside the 150 mV in the F1 of that day, a resettable fuse. The one-time fuse of Dec 27, 2026 drops about 125 mV.
- **USB impedance rises from 89 to about 113 ohm** at the present 0.30 mm width and 0.20 mm gap over 1.5 mm of FR-4
  (`impedance.py`, without ground beside the pair, which would lower it). At 12 Mbit/s over 72 mm that
  probably works. It is a loss of margin, not a blocker.
- **Return paths are the problem.** About 30% of the signal length has no ground facing it, beside a Wi-Fi antenna. Only a
  prototype can show what that does to range.
- The saving is about $44 for an order of 20, and $27 for an order of 50. One failed 5-board prototype round costs more.

The variant with cost 8 is on the branch `experiment/2-layer`, not for merging.

## Every BOM line

What each line costs per board, landed, and so the most that removing it could save.

| BOM line | Class | @20 | @50 | Notes |
|---|---|--:|--:|---|
| U3 module | Extended | $6.17 | $5.66 | N8R2, above. A bare ESP32-S3 is QFN, which our rules ban, and would need its own RF design and radio approval |
| U4, U5 74AHCT245 | Extended | $1.59 | $1.39 | 74HCT245, above. Both chips are needed: 14 signals |
| U6 VEML7700 | Extended | $1.46 | $1.24 | Phototransistor, above. Digital options: BH1750 $0.77 and LTR-303 $0.41 at 20, but both are small packages that are hard to solder by hand |
| U2 LDO | Extended | $1.45 | $1.24 | AP2114HA, above |
| J2 VH connector | Extended | $0.64 | $0.43 | $0.33 and $0.19 of this is JLCPCB soldering it; it is their only through-hole part |
| J1 USB-C | Extended | $0.40 | $0.29 | Keep |
| F1 PTC | Extended | $0.40 | $0.26 | Replaced on Dec 27, 2026 by a one-time 4 A fuse (C136349): about $0.21 and $0.14 |
| C2 bulk capacitor | Extended | $0.37 | $0.25 | Keep: locked, and a smaller one saves only cents |
| U1 USB ESD | Extended | $0.36 | $0.23 | Keep |
| SW1 USER button | Extended | $0.34 | $0.22 | Keep: locked |
| C3, C8 10 uF | Basic | $0.33 | $0.21 | Keep |
| C1, C5, C7, C9 to C12 | Basic | $0.27 | $0.16 | Keep |
| D2 RGB LED | Extended | $0.24 | $0.15 | $0.39 and $0.22 with R12, R13, C12. A discrete LED needs more pins and parts |
| C4 22 uF | Basic | $0.21 | $0.14 | Item 10 |
| J4 HUB75 socket | Extended | $0.21 | $0.17 | JLCPCB soldering it adds about $0.36, plus any second-side fee, which we did not price |
| SW2, SW3 | Basic | $0.19 | $0.12 | Keep: recovery without opening a serial console |
| D1 TVS | Extended | $0.16 | $0.09 | Keep |
| D3, D4 power LEDs | Basic | $0.16 | $0.09 | $0.39 and $0.20 with R14, R15. Keep for bring-up |
| R3, R4, R5, R8, R13 10k | Basic | $0.15 | $0.09 | |
| C6; R1, R2; R6, R7; R12; R14; R15 | Basic | $0.12 to $0.15 each | $0.05 to $0.08 each | Nearly all of it is the feeder fee: item 4 |

Price breaks: U2, U3, U4/U5 and U6 get cheaper from 30 pieces, and little more before 100.

## What the constraints cost

| Constraint | @20 | @50 |
|---|--:|--:|
| ENIG (gold logo) against HASL | $1.32 | $0.65 |
| Black mask against green | $0.54 | $0.22 |
| Four layers against two, with ENIG | $2.19 | $0.53 |
| SOIC against TSSOP for U4, U5 | $0.33 | $0.34 |
| 680 uF bulk capacitor, the whole part | $0.37 | $0.25 |
| 0805 and 1206 parts, hand-solder gaps | About 0 | About 0 |
| J5 pads (DNP), test pads, silkscreen, serial number and QR code | 0 | 0 |

The hand-solder gaps cost nothing because the panel's screw holes and connectors, not the parts, set the board size.

## Checked and rejected

- **Panels.** Setup, stencil and feeder fees are per order, so a panel does not share them. A 2 x 2 panel needs about 6,480 mm2
  per board, because the antenna and USB-C stick out over the neighbours. A single board with rails takes 6,455.
- **Smaller board.** 10 mm less width saves $0.15 at both quantities. The notch is free, because the price follows the outer rectangle.
- **Cheaper shipping.** On the quote page the "Global Standard Direct Line" costs $14.87 against $30.60 for UPS (0.51 kg),
  but takes at most 1.5 kg and $59 of goods. It suits a bare-board order, not assembled boards. DHL ($31.28) and FedEx ($40.62) cost more.
- **Duty.** At 35% it is the second-largest cost after parts. JLCPCB says it neither refunds nor adds a difference for rates of
  35% to 90%. We found nothing legitimate to change. It makes every saving before duty worth 1.35 times as much.

## Quantity, and who assembles

| Per board | 20 | 25 | 30 | 40 | 50 |
|---|--:|--:|--:|--:|--:|
| Today, JLCPCB assembles | $24.81 | $22.93 | $20.86 | $19.28 | $17.75 |
| Today, self-assembled | $20.02 | $18.86 | $17.18 | $15.98 | $14.84 |
| Three swaps, JLCPCB assembles | $22.66 | $20.78 | $18.73 | $17.14 | $15.57 |
| Three swaps, self-assembled | $17.56 | $16.63 | $14.98 | $13.78 | $12.60 |

Self-assembly wins only below this much work per board, today's design:

| Labor valued at | 20 boards | 50 boards |
|---|--:|--:|
| $10 per hour | 29 minutes | 17 minutes |
| $20 per hour | 14 minutes | 9 minutes |
| $40 per hour | 7 minutes | 4 minutes |

Paste, inspection, rework and testing come out of those minutes, for 41 parts per board. One spoiled board loses
the saving on about four good ones @20. We have not timed a board.
It also cannot be bought complete today, because LCSC lacks U6, D3, D4, C3 and C8.

## Not verified

- Duty and shipping of assembled boards show only in the cart. They are the largest unchecked part of every total.
- The swaps are from datasheets and JLCPCB's listings. None has been built or measured.
- Economic assembly with parts past the board edge (U3, J1).
- Panels, power supply, diffuser and case are not board cost and are not covered.

## Next

U3 went to N8R2 on Dec 25, 2026. A heap log on hardware can reverse it, with no new layout.

## Sources

Read on Dec 23, 2026.

- Part type and price: JLCPCB part pages, for example [C2913201](https://jlcpcb.com/partdetail/C2913201) and
  [C52917433](https://jlcpcb.com/partdetail/C52917433); all prices in `cost/parts.yaml` and `cost/alternatives.yaml`
- Fees, boards, duty: `cost/pricing.yaml`, [assembly fees](https://jlcpcb.com/help/article/pcb-assembly-price),
  [assembly limits](https://jlcpcb.com/capabilities/pcb-assembly-capabilities), [US duty](https://jlcpcb.com/help/article/us-tariff-policy-faq)
- [AP2114](https://www.diodes.com/assets/Datasheets/AP2114.pdf), pages 2 and 3 for pins; [AP7361C](https://www.diodes.com/assets/Datasheets/AP7361C.pdf);
  [LDL1117](https://www.st.com/resource/en/datasheet/ldl1117.pdf)
- [74HCT245D](https://www.lcsc.com/datasheet/C5979.pdf); [SN74AHCT245](https://www.ti.com/lit/ds/symlink/sn74ahct245.pdf)
- [ALS-PT19-315C](https://cdn-shop.adafruit.com/product-files/2748/2748+datasheet.pdf)
- [ESP32-S3-WROOM-1](https://www.espressif.com/sites/default/files/documentation/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf), table 1-1
