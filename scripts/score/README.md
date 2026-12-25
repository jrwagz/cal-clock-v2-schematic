# Layout score

`uv run scripts/score/report.py` measures `calclock.kicad_pcb` and writes
`build/score/comment.md` and `score.json`. Use `--base REF` to compare with
another commit (both measured by the working tree's scripts), `--board FILE`
for another board and `--out DIR` for another folder. Needs KiCad 10.0.9 or
later. Report only: it exits 0 even when a limit is missed.

The limits come from the two-layer layout study of December 2026. The goals are
targets for a new layout. Crosstalk is calculated, not measured: [noise.md](noise.md)
explains how it is calculated. Its values are in % of the noise that the input is
guaranteed to tolerate; above 100 % a wrong level is possible. Changes below 1 point
in the crosstalk checks count as the same.

| Check | What it means and why it matters |
|---|---|
| Signals without facing ground | Signal length with no ground on the facing layer; the return current has to go elsewhere. |
| Longest cut in the ground | Longest opening in the ground plane; return current must go around it. |
| Longest run with a gap below 0.25 mm | Longest parallel run with a tight neighbour; the pair couples along it. |
| Largest piece of the ground plane | Share of the front plane in its largest ground piece; more copper means lower impedance. |
| Separate pieces of ground | Number of ground pieces with a pad or via; islands can float or connect poorly. |
| Ground under the radio module | Ground share under the module; the radio needs a solid reference. |
| USB without facing ground | USB pair length with no facing ground; the pair needs a close return path. |
| USB vias | Vias on the USB pair; each one is an impedance step and a stub. |
| Panel clock without facing ground | HUB75 clock length with no facing ground; the clock needs a close return path. |
| Panel clock vias | Vias on the panel clock; each one adds inductance and a stub. |
| Ground drop, J2 to J1 | Ground voltage drop under panel current; bounce shifts logic levels. |
| +5V drop, F1 to J2 | Supply drop to the panel connector; too much browns out the panel. |
| +3V3 drop, U2 to U3 | Supply drop to the radio module; it needs 3.3 V within tolerance. |
| Topmost copper, y (antenna) | Closest copper to the top edge; copper near the antenna detunes the radio. |
| Worst crosstalk, typical edges | Calculated crosstalk noise of the worst signal with a typical 2 ns edge; above 100 % a wrong level is possible. |
| Worst crosstalk, fast edges | Calculated crosstalk noise of the worst signal with a fast 1 ns edge; the goal is 60 %. |
| Panel clock crosstalk, fast edges | Calculated crosstalk on the panel clock with a fast 1 ns edge; a false edge corrupts the picture. |
| Latch crosstalk, fast edges | Calculated crosstalk on the latch with a fast 1 ns edge; a false edge corrupts the picture. |
