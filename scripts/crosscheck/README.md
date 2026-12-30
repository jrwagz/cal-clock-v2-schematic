# Cross-checks and tool trials

Second opinions on the PI/SI numbers, from issue #12. FYPA was rerun on Dec 30, 2026 for the copper of
v0.1.0-alpha.13. The figures of atlc and ngspice are from Dec 29, 2026, on v0.1.0-alpha.12. They stay valid: alpha.13 changed copper only
on I2C_SDA, I2C_SCL, ALS_OUT, +3V3 and GND, near the light sensors and J5. The USB pair, the stackup and every HUB75 track are the same. **None of
these is a pass/fail gate**, and none runs in CI. Prototype measurements decide.

```sh
uv run scripts/crosscheck/pdn_fypa.py        # DC drop, against pi_report.py
uv run scripts/crosscheck/usb_impedance.py   # USB pair, against impedance.py
uv run scripts/crosscheck/hub75_ringing.py   # HUB75 ringing (brew install ngspice)
uv run scripts/fab_outputs.py                # assembly guide, JLC files, BOM diff
```

Each takes under a minute after its first run, which downloads the tool to
`build/tools/` (git-ignored). Saved outputs are in `results/`. Inputs are the
constants at the top of each script. Run them again after a stackup, USB or 5 V
copper change.

## Results

| Trial | Answer | Keep? |
|---|---|---|
| FYPA, DC drop | 15.2 mV against 16.6 mV from `pi_report.py` (-8%) | Keep |
| atlc, USB pair | 116.6 ohm against 112.6 (limit 5 apart) | Keep |
| ngspice, HUB75 | Rev A needs no series resistors; R17 stays 0 ohm | Keep |
| kicad-happy | No blocker; three points ERC and DRC do not cover | Keep. Installed locally, not in CI; run it again before the fab order |
| InteractiveHtmlBom | `renders/ibom.html` | Keep |
| Fabrication Toolkit | Parts, numbers and quantities match `BOM.md` | Keep |
| padne | Not run | Drop, FYPA covers it |

## DC drop: FYPA

At 2.5 A from J1 to J2, copper only, without F1 and R18, FYPA gives 13.1 mV on the 5 V side and
2.1 mV on ground; `pi_report.py` gives 14.3 and 2.3. FYPA's copper is scaled to
the same 45 C resistivity.

The one larger gap has a known cause. FYPA by default lets ground current return
through the USB shield tabs too, which lowers the ground drop by 14%.
`pi_report.py` uses only the four ground pins. The "match" row does the same.

With F1 included, at 5.000 V on J1:

| | Panel 2.1 A (cap) | Panel 2.5 A |
|---|---|---|
| Current in F1 | 2.49 A | 2.89 A |
| Drop in F1 | 125 mV | 145 mV |
| Drop in R18 (10 mohm, panel only) | 21 mV | 25 mV |
| J2 | 4.842 V | 4.816 V |
| U2 input | 4.849 V | 4.828 V |
| U3 | 3.297 V | 3.297 V |

- **F1 causes about 80% of the drop to J2**, so copper changes would gain nothing.
  It is modelled at 0.050 ohm (one-time fuse, Dec 27, 2026). The datasheet gives only typical values: 0.035 cold, and
  a drop of 173 mV, which is 0.043 if it is at the rated 4 A. The other 15% is for spread, an assumption.
- The buffers, D2 and U2 are before the shunt. Their voltage is the same as without it.
- C2 sits on the +5V pour between F1 and J2 and draws no DC, so it has no row.
- +3V3 reaches U3 on F.Cu, without vias. The busiest VBUS or +5V via carries 0.22 A: it is one of the two on the way to U2.
- Peak current density is 154 A/mm2, on VBUS. Corner values
  depend on the mesh; use them only to find the spot.
- FYPA's AC impedance and capacitor checks need its window, and were not tried.

Friction: MKL has no Apple Silicon build, so the script leaves it out and FYPA
uses SciPy. Needs 1.6 GB of disk. A solve takes about 10 seconds. FYPA is AGPL; it is
run, not copied. padne, which FYPA is built on, ships only for Linux, and Docker
was not running.

## USB impedance: atlc and formulas

| Zdiff, ohm | er 4.1 | er 4.4 | er 4.7 |
|---|---|---|---|
| `impedance.py` | 115.6 | 112.6 | 109.9 |
| atlc | 119.6 | 116.6 | 113.8 |

- They agree within 4.0 ohm. Both count only the ground on the back. With the ground pour 0.2 mm beside both lines,
  `impedance.py --side 0.2` gives **101 ohm, the best estimate**. That is above the 90 ohm of USB, which matters
  little at full speed (12 Mbit/s).
- Both are finite-difference solvers, though separate programs that place the
  copper edges differently. They are not fully independent.
- **KiCad's calculator reads about 9 ohm high for this pair.** Its formulas ignore
  solder mask and undercount the facing sides of 35 um copper across a 0.2 mm
  gap. For thin copper they agree with the solver within 3 ohm.
- planex2d was not tried; its install was blocked in this session.

`run.py --check` now also prints, for USB and HUB_CLK, the distance to the board
edge, to the nearest via or pin of another net, and to the nearest copper.
The board has no switching regulator.

Friction: atlc is old C code. It builds in about 15 seconds with extra compiler
flags. Its 4.6.1 archive is damaged on SourceForge, so 4.6.0 is used.

## HUB75 ringing: ngspice

**Does rev A need series termination? No, with the 74HCT245 too.** In all 300 cases for each buffer, no edge
turned back or crossed a threshold again. That includes the clock. The 74AHCT245 is the faster part for the
same pads, so both are run.

| At the panel, no resistor | Buffer | Below ground | Margin left to 1.5 V | to 3.5 V |
|---|---|---|---|---|
| HUB_CLK, 25.9 mm, typical | 74HCT245 | 0.24 V | 1.38 V | 1.38 V |
| | 74AHCT245 | 0.90 V | 1.06 V | 1.44 V |
| HUB_CLK, 25.9 mm, strongest driver | 74HCT245 | 0.72 V | 1.15 V | 1.58 V |
| | 74AHCT245 | 1.67 V | 0.93 V | 1.62 V |
| 87 mm, strongest driver | 74HCT245 | 1.11 V | 0.97 V | 1.50 V |
| | 74AHCT245 | 1.83 V | 0.86 V | 1.60 V |

- **The 74HCT245 model is TI's, not Nexperia's.** We fit Nexperia's 74HCT245D. Search results list a SPICE model of
  the family on Nexperia's site, but the site refuses scripted downloads. TI's SN74HCT245 comes close to Nexperia's typical
  datasheet values: 4.8 against 5 ns rise into 50 pF, and 0.12 and 0.14 V drop at 6 mA against 0.15 and 0.18 V.
- **The driver fit has some judgement in it.** TI measured this part into 1000 ohm, which says little about
  strength near the rails, so the script adds two physical limits (see its comments). Without them, 44 cases
  failed on the four-layer board, because the fit switched the pull-up off in the middle of an edge. As a check there, a driver twice as fast
  and 30% stronger still left 0.73 V in every case and 0.92 V on HUB_CLK. That check was not repeated for two layers.
- **This does not answer 10 or 20 MHz.** That depends on delay differences between the chips, which these
  models do not give. See the prototype test in `hub75-timing.md`.
- **What R17 does**, HUB_CLK with the strongest driver, volts below ground at 0, 10, 22, 33 and 47 ohm: 74HCT245 0.72, 0.58, 0.38,
  0.22 and 0.07; 74AHCT245 1.67, 1.37, 1.14, 0.97 and 0.76. That is tidier, not needed. All five values pass at 20 MHz.
- Only the buffer-to-J4 part (6 to 29 mm) is a trace on this board that the
  buffer drives. The trace is about 130 ohm, because the ground is 1.51 mm away and the pour beside it is not counted.
  The 38 to 87 mm rows stand for more trace inside the panel.
- The ngspice drivers match their own rising waveforms within 0.12 ns. "Strongest" is TI's fast corner,
  -40 C and 5.5 V. The weak corner, 4.5 V and hot, is in the saved results.
- **The panel side is assumed**: 5 to 40 pF, clamp diodes and 74HC245 thresholds.
  Not modelled: noise from many outputs switching at once, coupling between
  traces, connector pins, and the ESP32-to-buffer side (no ESP32 model exists).

## Design review: kicad-happy

**Run on Dec 23, 2026 on the four-layer board, and not repeated.** Places, vias and planes below are of that board.
Ran v3.0.3 from a copy, with outputs outside the repository, in 3 seconds.
Everything above "info" is in `results/kicad-happy.txt`.

| Finding | Verdict |
|---|---|
| No fiducials on the board | True then. The board has three since Dec 28, 2026 |
| D1 (TVS) 18 mm from J1 | **True, new.** D1 is behind F1 on purpose, and U1 also clamps VBUS at the connector. No change |
| Signal vias with no GND via within 1 mm | **True, new, low risk.** Median 1.3 mm, worst 5.0 mm (HUB_B_MCU). HUB_CLK and USB have no vias |
| U4 to C9 far apart | True, known: see `layout-notes.md` |
| U6 to C11, U1 to C1 far apart | True, harmless: C11 now filters the light sensor voltage, and U1 is a clamp rather than a load |
| C4, D2, SW2, SW3, U6 near the board edge | True, harmless: `panel_check.py` already holds these gaps |
| SW1 over the board edge | Intended: side-push switch |
| VBUS capacitance only 0.1 uF | False: C2 and C3 are behind F1 |
| 38% ground fill on the top layer | False: L2 and L3 are the ground planes |
| HUB_CLK 8.5 mm from J2 | False: J2 carries only power, over solid ground |
| 9% test-point coverage | Not useful: the test points were chosen by hand |
| No datasheets folder | About the tool, not the board |

No high-severity finding needs a fix. Its SPICE checks confirm only R3/C6. It
estimates U2 at 66 C at 40 C ambient. The EMC score is a rough risk guide.

## Assembly files

`fab_outputs.py` found 53 fitted parts, 30 part numbers and 52 placed parts. J4 is
the one difference, and it is hand-soldered.

`renders/ibom.html` lists one row per part number, in assembly order:

1. **Hotplate:** paste through the stencil, place every surface-mount part from
   lowest to tallest, then heat once. The back is flat at this point, because J2
   and J4 are not fitted.
2. **Hand:** J1's four shell legs, J2, then J4 with the board screwed to the panel.

- `fab_outputs.py` leaves the 13 bare test pads out of `bom.csv`.
- The toolkit applies its own rotation fixes. Check every part's rotation in
  JLCPCB's preview, above all U1 to U8, J5, D1, D2 and C2.
- Fabrication Toolkit was chosen because it has a command line.
- Before ordering: upload the zip to [JLCDFM](https://jlcdfm.com) for a second
  opinion.

## Measure on the prototype

| Check | Confirms |
|---|---|
| 5 V at J1, after F1 and at J2, at 2.1 A | FYPA, `pi_report.py`, F1 resistance |
| F1 temperature and drop after 30 minutes, thermal image of the board | The 0.050 ohm assumption |
| CLK at J4 pin 13, with the panel fitted, for the fitted R17 | `hub75_ringing.py` and its panel assumptions |
| GPIO9 against a meter in the panel lead, at 0.5, 1 and 2.1 A | The scale and error of the current sensor |
| 3.3 V at C7, beside U3, during Wi-Fi bursts | LDO, and the distance of C8: `panel-verification.md` |
| USB connects reliably on a long cable | USB pair |
| Wi-Fi signal with the panel on and off | Via and clock noise |

## Not tried

KiBSim, KiPI, Z0 Suite, KiBot, kigit, openEMS and a second KiCad MCP server. No
result here calls for them.
