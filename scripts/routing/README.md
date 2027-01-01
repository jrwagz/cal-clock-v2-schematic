# Routing and PI/SI scripts

Re-route the board after a part or the outline moves, and re-measure power and
signal integrity. Needs KiCad 10, Node.js and uv. A full run takes under a minute.

```sh
uv run scripts/routing/run.py --check     # measure calclock.kicad_pcb, change nothing
uv run scripts/routing/run.py             # route into build/routing/, then measure
uv run scripts/routing/run.py --install   # the same, then replace calclock.kicad_pcb
uv run scripts/routing/impedance.py 0.30 0.20 --height 1.51 --side 0.2   # pair impedance: width, gap
```

**Routing discards every track, via and pour on the board**, including any drawn
by hand in KiCad. After hand edits, use only `--check`, or move the edit into
`critical.py`.

`--install` refuses if the netlist comparison fails, or if DRC finds anything that
is not in `known-violations.txt`. The PI/SI report has
no pass limits, so read it.

The same input always gives the same output. The first routed board was made
before that was true, so a fresh run gives different but equivalent signal
routes. Its USB, power and ground copper at the pads is identical.

## This board: measure only

**Do not re-route the board with these scripts.** `critical.py`, `route.js` and `stitch.py` were made for the
four-layer board and its part places. The two-layer copper of Dec 28, 2026 did not come from them, and a run would discard it.
`run.py --check`, `impedance.py` and `snapshot.py` work on it. The steps below apply again only after
`critical.py` is redrawn for two layers.

To route a placement on two layers without drawn coordinates, use [`auto/`](auto/README.md). It is for comparing
placements and for a first draft.

## After moving a part

1. Move it in KiCad, save, and close the board.
2. Run `run.py`. It warns about each part that `critical.py` was drawn around
   and that has moved.
3. Fix the coordinates near that part in `critical.py`, then update its line in
   `DRAWN_FOR`. Coordinates are KiCad sheet mm; panel coordinates are 40 less.
4. Repeat until DRC is clean, look at `build/routing/calclock.kicad_pcb` in
   KiCad, then run with `--install`.
5. Regenerate the renders (`uv run scripts/render-3d.py`) and update the numbers
   in `layout-notes.md`.
6. Make the before/after pictures for the PR (`uv run scripts/routing/snapshot.py`);
   [`docs/board-changes.md`](../../docs/board-changes.md#pictures-in-the-pull-request) says how to embed them.

Moving only parts that are not in `DRAWN_FOR` (J4, U8, the switches, most
resistors) normally needs no edits. The board outline is read from the board.

## Where to change things

| To change | Edit |
|---|---|
| USB, CC, VBUS, +5V, +3V3 trunk, pours, LDO vias | `critical.py` |
| Number of GND vias at a part | `GND_VIAS` in `critical.py` |
| Track width and clearance | `track`, `classes` and `gaps` in `FOUR_LAYER` in `route.js`, and the net classes in `calclock.kicad_pro` |
| Fewer vias or shorter tracks | `VC` in `route.js` |
| Areas to avoid | `soft` in `FOUR_LAYER`, or a rule area on the board (hard limit) |
| Which nets route first | `first` in `FOUR_LAYER` |
| Screw-head keepout | `SCREW_KEEPOUT` in `common.py` |
| Stitching via spacing | constants at the top of `stitch.py` |
| Currents and paths in the voltage-drop report | `CASES` in `pi_report.py` |
| Copper weight and layer spacing | `TH` and `LZ` in `pi_report.py` |
| Nets in the length report | the lists in `si_report.py` |
| Solid pads, thermal spokes, DRC limits | `calclock.kicad_dru` |

## Order of the steps

`critical.py`, `grid_export.py`, `route.js`, `grid_import.py`, `stitch.py`, then
the checks: DRC, `netcheck.py`, `si_report.py`, `pi_report.py`. `common.py` holds
the shared helpers. `route.js` also takes an options file, which `run.py` does not use:
[`auto/README.md`](auto/README.md#options-of-routejs) lists the options.

## Try many floor plans

`floorplan.py` reads a JSON problem file (parts, limits, nets and free pins) and
scores a plan, or runs simulated annealing on all cores to try thousands of
placements and pin maps and write the best few plans, SVGs and `summary.md`.
It uses only the Python standard library and never touches a KiCad file; it is
a design aid, not a CI check.
It keeps test pads (TP...) away from 5 V as `probe-off-5v` in
[placement-constraints.yaml](../../docs/placement-constraints.yaml) asks. For that, a problem with test pads
gives these pads and the 5 V pads their size: `[number, net, x, y, width, height]`.

```sh
python3 scripts/routing/floorplan.py score PROBLEM PLAN
python3 scripts/routing/floorplan.py search PROBLEM --out DIR --seconds 30
python3 scripts/routing/floorplan.py search PROBLEM --out DIR --moves 20000 --seed 1
```

`--moves` is repeatable byte for byte; `--seconds` is the wall time for all
seeds together. With `--start PLAN`, half the seeds start from that plan.
Short wires and few crossings do not prove low noise or good ground: each plan
still needs routing and the layout score before it is used.

## Limits

- The router uses F.Cu and B.Cu only, on a 0.1 mm grid. It does not match
  lengths or route pairs. The USB pair is drawn in `critical.py`.
- If it prints `ROUTING INCOMPLETE`, the nets it names still overlap or have no
  path. Give them more room, or raise `rounds` in `route.js`.
- The voltage-drop report covers copper only, not F1 or connectors.
- Freerouting 2.1.0 was tried first and stalled with internal errors.
