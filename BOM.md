# HUB75 CalClock — Bill of Materials

This file is the BOM source of truth for this repository. It is generated
from the schematic symbol fields (`Value`, `MPN`, `LCSC`, `Footprint`) and
must be updated in the same PR as any schematic part change.

Standards: JLCPCB primary / PCBWay same-files fallback; LCSC-first, Basic
preferred, Extended count tracked; one-sided factory assembly (J4 is
hand-soldered on the panel side); 0805 minimum passives, 1206+ power/big
caps; SOIC over TSSOP; no QFN/BGA/0402. Board: 2-layer, 1.6 mm, HASL
(with lead), black solder mask, white silkscreen.

## Parts (grouped by LCSC part)

| Qty | Refs | Value / part | MPN | LCSC | Footprint | JLC class |
|---|---|---|---|---|---|---|
| 1 | U3 | ESP32-S3 module 8 MB flash / 2 MB quad PSRAM, rated to 85 C | ESP32-S3-WROOM-1-N8R2 | C2913204 | CalClock:ESP32-S3-WROOM-1_Via0.3mm | Extended (budgeted) |
| 2 | U4, U5 | Nexperia 74HCT245 level shifter, wide SOIC-20 | 74HCT245D,653 | C5979 | Package_SO:SOIC-20W_7.5x12.8mm_P1.27mm | Extended (budgeted) |
| 1 | U8 | Ambient light sensor, I2C, address 0x10, top view | VEML7700-TT | C1850416 | CalClock:Vishay_VEML7700-TT_TopView | Extended |
| 1 | U9 | Motion sensor, I2C, address 0x19, LGA-12 with 0.5 mm pitch | LIS2DW12TR | C189624 | CalClock:LGA-12_2x2mm_P0.5mm_Narrow | Extended |
| 1 | BZ1 | Magnetic buzzer 2.7 kHz, 16 ohm, sound port at the side (substitute: MLT-8530, C94599) | SMD8530-16 | C49246948 | CalClock:Buzzer_SMD8530-16 | Extended |
| 1 | Q1 | NPN switch of the buzzer, SOT-23 | SS8050(RANGE:200-350) | C2150 | Package_TO_SOT_SMD:SOT-23_Handsoldering | Basic |
| 1 | D7 | Diode across the buzzer coil, SOD-123 | 1N4148W | C81598 | Diode_SMD:D_SOD-123 | Basic |
| 1 | U2 | LDO 3.3 V / 1 A, SOT-223 (1 IN / 2 GND tab / 3 OUT) | AP2114HA-3.3TRG1 | C460314 | Package_TO_SOT_SMD:SOT-223-3_TabPin2 | Extended |
| 1 | J1 | USB-C receptacle 16P USB2 top-mount | TYPE-C-31-M-12 | C165948 | CalClock:USB_C_Receptacle_HRO_TYPE-C-31-M-12_EdgeSilk | Extended |
| 1 | U1 | USB ESD array D+/D- | USBLC6-2SC6 | C7519 | Package_TO_SOT_SMD:SOT-23-6 | Extended |
| 1 | F1 | One-time fuse, 4 A fast, 32 V, 1206 | JFC1206-1400FS | C136349 | Fuse:Fuse_1206_3216Metric_Pad1.42x1.75mm_HandSolder | Extended |
| 1 | D1 | TVS 5.0 V standoff / 9.2 V clamp | SMF5.0A | C193402 | Diode_SMD:D_SMF | Extended |
| 1 | C2 | Polymer bulk cap 680 uF / 6.3 V, SMD can D6.3xL7.7 mm | HV0J687M0607PZ | C5246507 | Capacitor_SMD:CP_Elec_6.3x7.7 | Extended (budgeted) |
| 1 | J4 | HUB75 2x8 female socket, vertical (candidate; hand-soldered, in neither JLCPCB file) | 2.54-2*8P (candidate) | C30734 | Connector_PinSocket_2.54mm:PinSocket_2x08_P2.54mm_Vertical | Extended (budgeted) |
| 1 | J2 | Panel power VH 4P 3.96 mm, side-entry | B4PS-VH(LF)(SN) | C157996 | Connector_JST:JST_VH_B4PS-VH_1x04_P3.96mm_Horizontal | Extended (budgeted) |
| 1 | SW1 | USER button, side-push SMD (reflow; not hand-solder rated) | SKRTLAE010 | C110293 | CalClock:SW_Alps_SKRTLAE010_4Pad | Extended |
| 2 | SW2, SW3 | BOOT / RESET tactile button 5.1x5.1x1.5 mm | TS-1187A-B-A-B | C318884 | CalClock:SW_XKB_TS-1187A_4Pad | Basic |
| 2 | D5, D6 | Static clamps, bidirectional, 5.0 V standoff: USER button (D5) and BOOT button (D6) | PESD5V0S1BA | C19224 | Diode_SMD:D_SOD-323_HandSoldering | Extended |
| 1 | D2 | Addressable RGB LED (NeoPixel), +5V, data via spare U5 channel | XL-5050RGBC-2812B-S | C22461793 | LED_SMD:LED_WS2812B_PLCC4_5.0x5.0mm_P3.2mm | Extended (budgeted) |
| 2 | D3, D4 | Diagnostic rail LEDs, red 0805 (D3 +5V after F1, D4 +3V3) | NCD0805R1 | C84256 | LED_SMD:LED_0805_2012Metric_Pad1.15x1.40mm_HandSolder | Basic |
| 4 | R1, R2, R6, R7 | 5.1 kohm USB-C CC Rd (R1, R2), I2C pull-ups (R6, R7), 0805 | 0805W8F5101T5E | C27834 | Resistor_SMD:R_0805_2012Metric_Pad1.20x1.40mm_HandSolder | Basic |
| 7 | R3, R4, R5, R8, R13, R19, R22 | 10 kohm pull-ups (EN, BOOT, HUB_OE, USER), LED data and buzzer hold-low, current sensor filter (R19), 0805 | 0805W8F1002T5E | C17414 | Resistor_SMD:R_0805_2012Metric_Pad1.20x1.40mm_HandSolder | Basic |
| 2 | R12, R21 | 330 ohm NeoPixel DIN series, base of Q1, 0805 | 0805W8F3300T5E | C17630 | Resistor_SMD:R_0805_2012Metric_Pad1.20x1.40mm_HandSolder | Basic |
| 1 | R17 | 0 ohm in the panel clock line, 0805 (10 to 47 ohm if the clock rings) | 0805W8F0000T5E | C17477 | Resistor_SMD:R_0805_2012Metric_Pad1.20x1.40mm_HandSolder | Basic |
| 1 | R18 | 10 mohm 1 % 1 W shunt in the panel branch, 1206 | RLM12FTCMR010 | C188070 | Resistor_SMD:R_1206_3216Metric_Pad1.30x1.75mm_HandSolder | Extended |
| 1 | U7 | Current-sense amplifier, 50 V/V, SOT-23-5, pinout A | INA180A2QDBVRQ1 | C2059691 | Package_TO_SOT_SMD:SOT-23-5 | Extended |
| 1 | J5 | STEMMA QT / Qwiic connector, JST SH 4P, vertical, for debugging | BM04B-SRSS-TB(LF)(SN) | C160390 | Connector_JST:JST_SH_BM04B-SRSS-TB_1x04-1MP_P1.00mm_Vertical | Extended |
| 0 (DNP) | J6 | GPIO expansion, 2 × 8, 2.54 mm | - | - | Connector_PinHeader_2.54mm:PinHeader_2x08_P2.54mm_Vertical | not fitted |
| 2 | R14, R15 | 1.5 kohm LED series: D3 2.0 mA, D4 0.9 mA typ, 0805 | 0805W8F1501T5E | C4310 | Resistor_SMD:R_0805_2012Metric_Pad1.20x1.40mm_HandSolder | Basic |
| 10 | C1, C5, C7, C9, C10, C12, C13, C14, C15, C16 | 100 nF decoupling (C13: PANEL_I filter), 0805 | CC0805KRX7R9BB104 | C49678 | Capacitor_SMD:C_0805_2012Metric_Pad1.18x1.45mm_HandSolder | Basic |
| 1 | C6 | 1 uF EN RC, 0805 | CL21B105KBFNNNE | C28323 | Capacitor_SMD:C_0805_2012Metric_Pad1.18x1.45mm_HandSolder | Basic |
| 3 | C3, C8, C17 | 10 uF, 1206 | CL31A106KBHNNNE | C13585 | Capacitor_SMD:C_1206_3216Metric_Pad1.33x1.80mm_HandSolder | Basic |
| 1 | C4 | 22 uF, 1206 | CL31A226KAHNNNE | C12891 | Capacitor_SMD:C_1206_3216Metric_Pad1.33x1.80mm_HandSolder | Basic |

Test points TP1-TP4, TP12, TP13 and TP15-TP17, and UART pogo pads TP8-TP10, are bare pads, no parts.
TP2 (+3V3) is sense/reference only; bench power enters via TP1 (+5V).

Buffer maker: fit Nexperia's `74HCT245D,653` (C5979). Its maximum delay at 4.5 V up to 85 C is 28 ns, against
33 ns for TI's CD74HCT245, and that difference sets the highest panel clock (`hub75-timing.md`). Another maker
sells a part also called `74HCT245D` (C55073441).

## Prototype only

The next order is the prototype, so the order files contain all of these. Take them out of this table and the order
files in the change that makes the production release.

| Refs | What | Production |
|---|---|---|
| D3, D4, R14, R15 | Power LEDs | Left off. Saves about $0.28 per board at 20 ($0.15 at 50) |
| R18 | Panel current shunt | **Fit a 0 ohm 1206 jumper instead**, or the panel has no power: Milliohm HoLLR1206-1W-0R-1%, C2988666, rated 70 A |
| U7, R19, C13, C14 | Current sensor | Left off |
| J5 | STEMMA QT connector | Open: the owner decides |
| J6 | Footprint only | Production undecided |

Not in this table, because the owner has not decided: whether production keeps the motion sensor (U9, C16) and the buzzer (BZ1, Q1, D7, R21, R22, C17).

An ordinary 0 ohm 1206 resistor is not enough for R18: many are rated 2 A, and the panel can draw 2.5 A.

## Extended-line count

19 Extended lines on the prototype. 14 are budgeted: U3 module, U4/U5 245 (one line),
U8 light sensor, U2 LDO, J1 USB-C, U1 ESD, F1 fuse, D1 TVS, C2 bulk cap,
J4 HUB75 socket, J2 VH, SW1 USER button, D2 NeoPixel, D5/D6 clamps (one line). D3/D4/R14/R15 are
Basic and do not change the count. R18, U7, J5, U9 and BZ1 add five; production drops R18 and U7,
but its 0 ohm jumper is Extended too. J4 is hand-soldered, so it is in neither
JLCPCB file and pays no feeder fee: order it separately from LCSC.

## Substitutes for the Extended parts

For use if a part runs out. Not fitted: a swap needs the owner's approval and a PR. The owner has already approved two
for the first five boards, only if the fitted part is sold out at the order: C51940129 for J5 (Dec 30, 2026) and C2913201 for U3 (Jan 1, 2027). Nothing is bought ahead.
**These two need no PR on the day.** In a copy of the order's own `bom.csv`, the coordinator changes the number and the name (`XY-BM04B-SRSS-TB` or
`ESP32-S3-WROOM-1-N8R8`), in a text editor, never in Excel. The package stays as it is. Then `uv run scripts/order_check.py GERBERS.zip BOM.csv CPL.csv` must pass with that copy, and only then is it uploaded.

**Any other part is sold out on the order day, or a spare too: do not pay, and tell the coordinator the same day.**

- **U8, U9 or BZ1:** the order waits for the part. No board is ordered without one of them (owner, Jan 1, 2027).
- **U7 and every other part:** the owner decides on the day. The table below has the candidates, for U7 the C192764; for the parts that are not in it, `cost/requirements.yaml`. None is approved yet.

JLCPCB stock on Dec 23, 2026; 50 boards need 50 of each, or 100 for U4 and U5. "Datasheet" means that pins, package and main ratings were read there.
"Listing" means that only JLCPCB's catalogue data was: read the datasheet first.

| Refs | Fitted, stock | Substitute | Stock | Checked | Difference |
|---|---|---|--:|---|---|
| U3 | C2913204, 6,231 (Jan 1, 2027) | ESP32-S3-WROOM-1-N8R8, C2913201 | 14,262 (Jan 1, 2027) | Datasheet; fitted until Dec 25, 2026 | **Goes on the first five boards if C2913204 is sold out** (owner, Jan 1, 2027). Leave GPIO35–37 (`J6.1`, `J6.2`, `J6.4`) open and verify memory operation. 8 MB octal PSRAM, so other firmware build settings; rated to 65 C, not 85 C (85 C with PSRAM ECC). [What it costs these boards](docs/design-decisions.md#module-and-pins) |
| U3 | | ESP32-S3-WROOM-1-N16R2, C2913205 | 0 (Jan 1, 2027) | Datasheet | 16 MB flash, 2 MB quad PSRAM as fitted; same pins, same 85 C. Was the choice for the first five boards until Jan 1, 2027 |
| U3 | | ESP32-S3-WROOM-1-N16R8, C2913202 | 14,355 | Listing | 16 MB flash, 8 MB octal PSRAM; other firmware build settings. Leave J6 GPIO35–37 open and verify memory operation |
| U4, U5 | C5979, 7,168 | onsemi MC74HCT245ADWR2G, C7582 | 3,412 | Datasheet | Same 28 ns maximum to 85 C; about $0.22 dearer each |
| U4, U5 | | TI CD74HCT245M96, C2676067 | 2,413 | Datasheet | Slower: 33 ns maximum to 85 C |
| U8 | C1850416, 2,401 (Dec 29, 2026) | None with these pads | | | **Sold out at the order of the first five boards: the order waits** (owner, Jan 1, 2027). Without it the firmware cannot follow the light in the room. The side-view VEML7700-TR (C504893) has other pads |
| U9 | C189624, 19,447 (Dec 30, 2026) | ST LIS2DH12TR, C110926 | 179 (Dec 30, 2026) | Datasheet | Same main pins, other registers, so other firmware |
| BZ1 | C49246948, 21,547 (Dec 30, 2026) | Jiangsu Huaneng MLT-8530, C94599 | 74,654 (Dec 30, 2026) | Datasheet | Same size, coil, pitch, polarity and rotation, and our pads fit its pattern. Only up to 70 C, not 85 C |
| U2 | C460314, 3,893 | Diodes AP7361C-33E-13, C500795 | 1,086 | Fitted until Dec 23, 2026 | $0.73 dearer |
| J1 | C165948, 186,711 | HRO TYPE-C-31-M-12A, C5337088 | 1,566 | Pin names only | Compare its pad drawing with our footprint |
| U1 | C7519, 43,542 (Dec 30, 2026) | ST USBLC6-2SC6Y, C2969755 | 6,085 (Dec 30, 2026) | Datasheet | Automotive version, same maker. Same pins, and 1–6 and 3–4 joined inside as in the fitted part; about $0.17 dearer each at 50 |
| F1 | C136349, 37,595 (Dec 27, 2026) | TA-I CFS12V3T4R0, C163127 | 21,727 (Dec 27, 2026) | Datasheet | Same size, 4 A, 32 V. 15.5 milliohm, not 35; melting I2t 1.54 A2s, not 1.73; cheaper |
| F1 | | Littelfuse 0466004.NRHF, C187596 | 7,292 (Dec 27, 2026) | Datasheet | Same size, 4 A, 32 V. 14 milliohm; sure to open within 5 s from 8 A, not 10 A; loses more rating when hot: 2.49 A up to about 65 C, not 88 C |
| D1 | C193402, 346,872 | Littelfuse SMF5.0A, C151296 | 77,272 | Ratings only | None found |
| D5, D6 | C19224, 264,331 (Dec 28, 2026) | UMW PESD5V0S1BA, C5158048 | 333,565 (Dec 28, 2026) | Listing | Same stand-off, clamping voltage and capacitance in the listing; cheaper |
| C2 | C5246507, **792** | Honor RYHV6.3V680UF6*7, C48970632 | 970 | Datasheet | Same size and maker. Both stocks are low |
| J4 | C30734, 70,151 | SHOU HAN PM2.54-2x8PZZ-H8.5, C54876744 | 1,829 | Listing | Also 8.5 mm high; see `panel-verification.md` |
| J2 | C157996, 6,769 | None found | | | |
| SW1 | C110293, 46,079 | Alps SKRTLAE030, C19818839 | 25,697 | Datasheet | Same land pattern |
| D2 | C22461793, 649,978 (Dec 30, 2026) | XINGLIGHT XL-5050RGBC-2812B, C2843785 | **1** (Dec 30, 2026) | Datasheet; fitted until Dec 25, 2026 | Sold out today, so no real backup. Same maker, drawing, pins and supply; brighter |
| U7 | C2059691, 10,115 (Dec 25, 2026) | TI INA180A2IDBVR, C192764 | 472 (Dec 25, 2026) | Datasheet | Same chip without the automotive grade; cheaper. Pinout A only: the INA180B2 has other pins |
| R18 | C188070, 288,439 (Dec 25, 2026) | PSA FMF06FTHR010-LH, C105362 | 138,703 (Dec 25, 2026) | Listing | Same 10 mohm, 1 %, 1 W |
| J5 | C160390, 441 (Dec 30, 2026) | XYECONN XY-BM04B-SRSS-TB, C51940129 | 8,782 (Dec 30, 2026) | Datasheet | **Goes on the first five boards if C160390 is sold out**, instead of leaving J5 empty (owner, Dec 30, 2026). It fits our pads by its drawing. No cable was tried. Its rotation in JLCPCB's preview is not confirmed: check pin 1. The side-entry SM04B-SRSS-TB (C160404) has other pads |

## Notes / open items

- JLCPCB's quote showed a difficult-processing warning for the WS2812B-V6, which is why D2 was changed on Dec 24, 2026, and for R14, D3 and
  D4 at 50 boards. JLCPCB does not publish what clears it, so the footprints stay as they are.

- JLC assembles U3 (every WROOM-1 variant in stock), D2 and U9 in Standard assembly only.
- U4, U5: the wide 7.5 mm SOIC body only; narrow SOP-20 is not a substitute. SN74AHCT245DWR (C94773)
  fits the same pads, but **not on this board**: it can make wrong clock edges (calculated, run 53).
- U1: TPD4E001DBVR (C465736) and NUP4114HMR6T1G (C260431) are not substitutes: their four channels are separate, so both USB data lines would be open.
- U2: order the "HA" suffix. Plain AP2114H has the 1117 pin order and would put 5 V on ground.
- U9: JLCPCB takes it in Standard assembly only and asks for an X-ray of each piece: $1.64 up to 10 pieces, $0.82 up to 50.
- BZ1: do not wash the board after it is fitted (data sheet of the MLT-8530, p. 5; assumed for the SMD8530-16 too). Its minus pin goes to Q1, its plus pin to +3V3.
- U8: order the **-TT** suffix (top view). Pin 1 (SCL) is at the printed dot, the four leads point down. Moisture level 4: bake or use within 72 h of opening.
- D2: XL-5050RGBC-2812B-S replaced the XL-5050RGBC-2812B (C2843785) on Dec 25, 2026, because that was out of stock at JLCPCB and LCSC.
- D2: the WS2812B-V6 (C52917433) is not a substitute: its supply limit is 5.3 V (data sheet V6, p. 3), our need is 5.5 V.
- D2 pin order 1=VDD 2=DOUT 3=VSS 4=DIN; check before substituting SK6812. Moisture level 5.
- F1 is a one-time fuse since Dec 27, 2026 (owner). It replaced a resettable one. If it opens, find the short before you
  replace it. It may carry 2.74 A continuously at 55 C; the board plans for 2.49 A, with the panel capped at 2.1 A
  (decided Dec 23, 2026). Test in the closed case: `panel-verification.md`.
- Bulk cap 680 uF exceeds the USB 10 uF attach spec; accepted for rev A
  (dedicated 5 V/3 A supply, F1 in series). Attach/inrush test on
  prototype; eFuse soft-start is the rev B fix if needed. Keep 680 uF:
  a larger one does not help against 5 V droop (by calculation 1000 uF gains 12 mV).
- J4 socket height/mating depth, VH pigtail pin order, and all panel
  mechanical positions: see `panel-verification.md`. No tapeout until
  measured on a real panel.
- Diagnostic LEDs D3/D4: total always-on draw 2.9 mA typ, 3.5 mA at
  minimum Vf. Brightness/night glow to verify on prototype.
