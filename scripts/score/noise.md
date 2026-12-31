# Crosstalk noise

`uv run scripts/score/noise.py geometry.json` prints the crosstalk noise of every signal, in % of the noise that its input
is guaranteed to tolerate. Above 100 % a wrong level is possible. `geometry.json` comes from `geometry.py`.

**The numbers are calculated, not measured, and the edge time of the ESP32-S3 is assumed.** Use them to compare layouts. A
measurement on a prototype decides.

## What it calculates

1. It cuts every signal track every 1.5 mm and finds the real copper within 6 mm on both outer layers.
2. `field.py` solves each cross section for capacitance and inductance. All of them form one network of the whole board. Two tracks
   couple by the length that they really run side by side, so it does not matter into how many pieces a track is drawn.
   A piece of ground copper carries net return current only where a via at each end closes its loop; without them it still
   shields, but carries no net current.
3. Each of the 13 panel lines switches in turn, before the buffers (3.3 V, `in`) and after them (5 V, `out`).
4. The noise at each receiver is added up for lines that really switch together. The largest sum counts.

`noise_pct` uses typical edges and `noise_fast_pct` fast ones. Both cover every signal, so they can be larger than every value in
`noise_groups`; a comment in `noise.py` lists what is in no group. If any signal cannot be calculated, every value is null and
`noise_error` says why. Two nets that touch in copper are such a case.

## Error on known cases

| Known case | Error |
|---|--:|
| Coupled stripline, even and odd mode (Cohn 1955, exact), 4 values | -1.4 to -2.4 % |
| Coupled microstrip, mutual inductance (Zeeff et al. 1999, table 1, their field solver), 3 spacings | -0.1 to -2.2 % |
| Two wires over a plane (exact) | -1.2 and -2.2 % |
| Far-end noise of a matched pair in time (exact) | +1.6 % |
| One track drawn as three pieces, the middle one 0.05 mm: against one piece, beside it and far away | below 0.1 % |
| Cells of 1.5 mm against 0.75 mm, worst signal of four boards, typical / fast | -9 to +2 % / -5 to +3 % |
| Eight coupled lines of two 2-layer candidates, same linear drivers, in ngspice | -8 to +3 % |
| Four lines of the same two with TI's 74HCT245 model: typical / fast corner | +55 to +59 % (too high) / -8 to +6 % |
| Mutual inductance of the panel clock to its nearest neighbours, against the 3D solver kisi 0.3.5 (five stretches of four 2-layer boards) | median 14 %, largest -41 %; largest where a track cuts a slot in the ground plane under the lines |

The tests repeat the first five. Zeeff's own measurements lie 8 to 11 % below their solver. ngspice gets its inductances and
capacitances from this network and holds all other lines at 0 V, so it checks the step from the network to the noise, not the network.

If the inductances of a few cells still cannot belong to real copper, `possible()` corrects only those. None of the four boards needs it.

## Assumptions

| Input | Typical / fast | Source |
|---|---|---|
| ESP32-S3 edge, 10 to 90 % | 2 / 1 ns | **Assumed.** We found no datasheet value and no IBIS model |
| ESP32-S3 output | 15 / 11 ohm | Datasheet v2.2, table 5-4: 40 mA at 2.64 V, 28 mA at 0.495 V. 11 ohm: [one user](https://esp32.com/viewtopic.php?p=148593), on the older ESP32 |
| Drive setting | 3, the strongest | [Library source](https://github.com/mrcodetastic/ESP32-HUB75-MatrixPanel-DMA/blob/b0249c8/src/platforms/esp32s3/gdma_lcd_parallel16.cpp) |
| 74HCT245 output | 25 ohm, 2 ns, 5 V / 16 ohm, 1 ns, 5.5 V | TI's IBIS model of the SN74HCT245; the board has Nexperia's part |
| 74HCT245 input | 10 / 3.5 pF; 0.8 and 2.0 V | Nexperia 74HCT245, rev. 6, table 6: 10 pF typical for a data pin, no maximum given. TI SCLS020: the levels. 3.5 pF is assumed |
| ESP32-S3 input | 2 pF; 0.825 V from either rail | Datasheet v2.2, table 5-4 |
| Panel input | 15 / 5 pF; 1.5 and 3.5 V | Assumed, as in `scripts/crosscheck/hub75_ringing.py` |
| USB | 45 ohm; 0.2 V difference | USB 2.0 full speed |
| Lines that switch together | Row address, LAT down and data; LAT up and data; OE and data; CLK alone | Library source, commit `b0249c8`. Data has the worst pattern |
| Laminate | er 4.4; 1.51 mm between the layers of a 1.6 mm 2-layer board, 0.2104 mm to the inner plane of 4 layers | The board's stackup |

## What it leaves out

- Noise from many outputs of one chip that switch at once, supply ripple, the panel's wiring and connector pins.
- 3D effects at bends, and tracks that cross at more than 45 degrees (a few millivolts).
- Gaps in the inner planes of a 4-layer board. Slots in the plane under the lines (up to 0.65 nH per pair and slot are missing),
  and strips much longer than the part where the lines run together, which count as too good.
- Signals on inner layers: such a board gets null.
