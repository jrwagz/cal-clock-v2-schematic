# Layout score

`uv run scripts/score/report.py` measures `calclock.kicad_pcb` and writes
`build/score/comment.md` and `score.json`. Use `--base REF` to compare with
another commit (both measured by the working tree's scripts), `--board FILE`
for another board and `--out DIR` for another folder. Needs KiCad 10.0.9 or
later. The design check enforces the limits in `gate.BLOCKING`.
It also checks [the paths to the protection diodes](../../docs/design-rule-checks.md#static-discharge).
The report alone exits 0 even when a limit is missed.

The limits come from the two-layer layout study of December 2026. The goals are
targets for a new layout. Crosstalk is calculated, not measured: [noise.md](noise.md)
explains how it is calculated. Its values are in % of the noise that the input is
guaranteed to tolerate; above 100 % a wrong level is possible. Changes below 1 point
in the crosstalk checks count as the same.

## What the score covers

The report now follows each USB wire from the socket through the protection chip to the processor.
It adds the gaps in the ground under both sections and shows the worse wire. The board still reads
0.00 mm. A test with gaps of 1.5 and 1 mm on one wire reads 2.5 mm and fails the 2 mm limit.

Some boards leave out the current sensor U7 and its capacitor C14. The router and ground check used
to ask for the missing sensor pins. The score skips a pair only when both parts are absent.
Leaving out just one still fails. The tests try both mistakes. The full design check still requires the sensor pins.

The old score started at the fuse. It missed a narrow stretch of copper between the USB socket J1
and the fuse F1. At 2.5 A the board loses about 10.6 mV there. We allow about 10% more, rounded
to the nearest half millivolt, for a limit of 11.5 mV. This is a budget for comparing layouts.
Narrowing 1.05 mm of width to 0.55 mm on a copy passed the design checks but raised the loss
to 11.91 mV. This calculation excludes the cable, socket contacts and fuse.

## Ranking two layouts

`score.json` has a `rank` object for `now` and `base` (the latter is `null` without
`--base`). Two layouts compare in this order:

1. A layout that misses any limit is not valid and does not count.
2. Among valid layouts, the one that meets more goals is better.
3. With the same number of goals, the one with the lower `limits_used_pct` is better.
4. Only if that is equal too, price and board size decide. The price is not part of
   this script.

The [automatic router](../routing/auto/README.md) gives small misses the same weight as a hit when choosing a route. Actual goals met break a tie in points.

Each rank has these keys:

- `valid`: true if every check with a limit meets it. A missing value does not count
  as meeting its limit.
- `goals_met`: how many checks meet their goal.
- `limits_used_pct`: the average used share of the 16 limits that have a continuous
  measure, as a whole number in %. For an "at most" limit above zero it is
  `100 * value / limit`; for an "at least" limit in % it is
  `100 * (100 - value) / (100 - limit)`. Pass-or-fail limits (exactly one ground
  piece, at most zero USB vias, at least two joined ground vias, and the topmost copper
  distance) are not in the
  average. A lower `limits_used_pct` is better, and it is `null` if one of the 16
  values is missing.
- `board_cm2`: the board area in cm², rounded to 0.1, or `null` if the board size is
  missing.

| Check | What it means and why it matters |
|---|---|
| Signals without facing ground | Signal length with no ground on the facing layer; the return current has to go elsewhere. |
| Longest cut in the ground | Longest opening in the ground plane; return current must go around it. |
| Longest run with a gap below 0.25 mm | Longest parallel run with a tight neighbour; the pair couples along it. |
| Largest piece of the ground plane | Share of the front plane in its largest ground piece; more copper means lower impedance. |
| Separate pieces of ground | Number of ground pieces with a pad or via; islands can float or connect poorly. |
| Ground under the radio module | Ground share under the module; the radio needs a solid reference. |
| Longest board edge without a ground via | Longest stretch of the outline without a ground via or plated ground hole within 5 mm. Counted only where both outer layers have ground within 2 mm. The ends of the two grounds can radiate there. The goal of 20 mm is a proposal. |
| Farthest ground via from a supply capacitor or its chip | From the edge of a ground pad to the middle of the nearest ground via, in a straight line. Only a via counts that a pour, a track or the pad itself joins to the pad on the same side of the board; one beside the pad on its own scrap of copper does not. Worst of all pads in `CAP_PINS`. A long way adds inductance to the supply loop. The limit of 1.0 mm is a proposal: Espressif says "close" and gives no number. |
| Fewest joined ground vias at C2, C9, D1, U4 and U5 | How many ground vias copper on the same side joins to the pad, at any distance. The fewest of all pads in `VIA_PADS`. With one via, a single crack takes the ground away: the bulk capacitor C2 or the clamp D1 then does nothing, the buffer U4 loses its supply capacitor C9, or a buffer loses its ground (pin 10) or its enable pin (pin 19). Nothing else shows that before the board misbehaves. The limit of 2 means that the ground survives one crack. A part that is not on the board is skipped. It does not say how near the second via is. |
| Longest way from a supply capacitor to its pin | The shortest way along the copper, as a multiple of the straight way, both from pad edge to pad edge. Worst of all pairs in `CAP_PINS`; a pair without any way fails too. A detour makes the capacitor useless at high frequency, and DRC does not see it. The limit of 2.5 is a choice: our worst is 2.1. |
| USB without facing ground | USB pair length with no facing ground; the pair needs a close return path. |
| USB vias | Vias on the USB pair; each one is an impedance step and a stub. |
| Panel clock without facing ground | HUB75 clock length with no facing ground; the clock needs a close return path. |
| Panel clock vias | Vias on the panel clock; each one adds inductance and a stub. |
| Ground drop, J2 to J1 | Ground voltage drop under panel current; bounce shifts logic levels. |
| Input drop, J1 to F1 at 2.5 A | Voltage lost in the copper from the socket to the fuse. |
| +5V drop, F1 to J2 | Supply drop to the panel connector; too much browns out the panel. |
| +3V3 drop, U2 to U3 | Supply drop to the radio module; it needs 3.3 V within tolerance. |
| Topmost copper, y (antenna) | Closest copper to the top edge; copper near the antenna detunes the radio. |
| Worst crosstalk, typical edges | Calculated crosstalk noise of the worst signal with a typical 2 ns edge; above 100 % a wrong level is possible. |
| Worst crosstalk, fast edges | Calculated crosstalk noise of the worst signal with a fast 1 ns edge; the goal is 60 %. |
| Panel clock crosstalk, fast edges | Calculated crosstalk on the panel clock with a fast 1 ns edge; a false edge corrupts the picture. |
| Latch crosstalk, fast edges | Calculated crosstalk on the latch with a fast 1 ns edge; a false edge corrupts the picture. |

## Information without a limit

The report also shows these as information only. They have no limit or goal
and do not change the ranking.

- **Copper from each supply capacitor to its pin**: the shortest way through the
  pin's net copper from the capacitor pad to the pin, in mm. A via counts with the
  board's thickness. A long path adds inductance and resistance, so a supply
  capacitor works less well than its placement suggests. The pairs stand in
  `CAP_PINS` in `scripts/score/parts.py`. The other capacitors are in `NOT_SUPPLY`
  with the reason. A unit test fails if a capacitor on the board is in neither.
- **Supply capacitors with their own pad in the way**: whether a supply
  capacitor's own other pad sits within 0.2 mm of the straight line from its
  supply pad to the pin it serves, so its track must go around. This is no
  fault: turning the part by 180 degrees is the usual answer on a later board.
- **Farthest part name** and **part names off the board**: the printed reference
  name that is farthest from its pads, and which printed names do not fit
  completely on the outline. A name far from its part, or off the board, does not
  help when the board is soldered.

The **distances from design checklists** are measured against our own guides, not
limits: they are information only, nothing fails, and a miss only says to look.

## Heat

`uv run scripts/score/heat.py` calculates the temperature of each part and draws both sides like the shot of a thermal
camera, in `build/heat`. It is not part of the score. `--air` picks the bench or the closed case, `--load` and `--vin` the
current and the supply. Losses, limits, resistances and air stand in [heat.toml](heat.toml) with their sources. The rise
above the air is known to about 16 % against the two best documented published tests, and up to 40 % against others.
Use it to compare two boards at the same load, not to prove a limit: [docs/heat-tool.md](../../docs/heat-tool.md).
