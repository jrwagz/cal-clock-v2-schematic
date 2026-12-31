# Route a placement without drawn coordinates

`route.py` takes a board with placed parts and makes a routed two-layer board. It needs no coordinates drawn by
hand, so it also works after parts have moved. Use it to compare placements and as a first draft of the copper.
It never changes the board in the repository.

```sh
export KRT=/path/to/KiCadRoutingTools KRT_PYTHON=/path/to/venv/bin/python
export KRT_WRAP="..."          # optional: the command that starts a program in your sandbox
uv run scripts/routing/auto/route.py PLACED.kicad_pcb OUT_DIR
```

It needs KiCad 10, Node.js, uv and KiCadRoutingTools (below). It takes three to ten minutes. The result is
`OUT_DIR/calclock.kicad_pcb`. `OUT_DIR/N/judge.txt` lists all findings for each set of prices. It exits 1 if a check fails
on the best board. All old tracks, vias and pours are left out; rule areas and drawings stay.

## Steps

| Step | Who routes | What |
|---|---|---|
| 1 | KiCadRoutingTools | The USB pair, first, because it has the least freedom |
| 2 | `copper.py` | Ground vias at the pads and along the board edge |
| 3 | KiCadRoutingTools | Nets that must stay on the front, then the wide supplies |
| 4 | `copper.py` | Pair supply vias, widen narrow exits and lead short tracks out of fine-pitch supply pads |
| 5 | `../route.js` | Try +3V3 first and then try +3V3 together with the signals. Repair each result |
| 6 | `copper.py`, `../stitch.py` | Supply pours, but 1 mm away from ground pads that carry heat (`SOLID` in `pad_copper.py`), ground on both sides, stitching vias, also beside the bus and between its lines, and one via in each piece of the front ground that KiCad would leave out |
| 7 | The checks of this repository | Judge each board and keep the best |

In steps 1 and 3, thin areas without tracks ("fences") lie on the short ways that later nets need. If a net
finds no way, the step runs again with fences on shorter ways only. During supply routing a temporary rule area also protects the return under the USB pair.
The zero-length fallback removes both protections. The result has no fences.

Before signal routing, back tracks on each supply get at least the smallest width for that net in
`copper_paths.PATHS`. At `by_track` pads the router can narrow a ground stub to 0.4 mm to make room.
The front pours carry the higher currents. Check the finished paths because individual branches can need more width.

The first try fixes +3V3 before the signals and prices a back step at twice a front step.
The second clears `first`, so +3V3 and the signals can move around each other, and prices a back step at four times a front step.
Both prices apply to +3V3 only.

The best board has the fewest failed checks, then the fewest findings, then the most goals of the
[layout score](../../score/), then the smallest share of the limits.

## The board file

`calclock.json` describes the clock. For another board, copy it and pass `--config FILE`. The checks still use the
rules, net classes and limits of this repository.

| Key | Meaning |
|---|---|
| `pair` | The two nets, their width and gap in mm |
| `ground` | `skip`: parts or pads without automatic ground vias. `vias`: number at a part, if not 1. `edge`: spacing along the edge in mm. `beside`: nets with ground vias along both sides of their tracks |
| `front` | Nets for the front only |
| `supplies` | In routing order. `with_signals`: `route.js` routes it. Add it to `first` to fix it before negotiation. `width` of the track; `pour`: total width of the pour; `spoke`: width of its spokes at pads with a thermal relief, 0.5 if not given; `back_width`: widest track on the back; `twin`: second vias; `by_track`: pads that no pour may touch, and the width of their track |
| `escape` inside a supply | Per footprint reference, `width` and `groups` of pin numbers. Each group joins adjacent supply pads in order and extends from the first pad away from the footprint centre. An absent part is skipped. Check these short tracks after changing footprints. |
| `back_cost`, `via_cost` | Prices for the supplies in KiCadRoutingTools |
| `fence` | Longest fenced way in mm, tried in this order. 0 means no fences |
| `signals` | Options of `route.js` for all tries |
| `tries` | Options for each try. Its `noise` rules are added to those of `signals`; other keys replace them |

### Options of `route.js`

`node route.js items.json tracks.json options.json`. Nets are regular expressions. The first rule that fits a net counts.
An unknown option is an error. Without a file, `route.js` uses the values of the old four-layer board.

| Option | Meaning | Default |
|---|---|---|
| `track` | Width `w` and clearance `c` in mm | 0.2, 0.2 |
| `classes` | The same for some `nets`. `twin`: two vias side by side at each layer change | none |
| `gaps` | Larger `gap` to the tracks of some `nets` | none |
| `via_factor` | Price `factor` for the vias of some `nets` | 1 |
| `back_factor` | `back_cost` times `factor` for some `nets` | 1 |
| `first` | Nets that route first | none |
| `soft` | Areas to avoid: `layer`, `box`, `cost` | none |
| `back_cost` | Price of a step on the back | 1 |
| `noise` | Price `cost` for net `a` closer than `gap` to net `b`, on both layers or on one `layer` (0 front, 1 back). `across`: near a track of net `b` on the other layer instead. `pads`: plated pads of net `b` count too | none |
| `over` | Price for running over a track on the other layer | 0 |
| `slide` | Price for a step beside an own pad with a gap below 0.1 mm, which no fab can etch. If set, `noise` does not count inside own pads | 0 |
| `own_via` | Smallest distance between two vias of one net, in mm | 0.58 |
| `rounds` | Rounds until it gives up | 60 |
| `repair` | Turns of the repair pass: each net on the back may push others aside, and that stays only if all together get cheaper | 0 |

If nets still have no way after the last round, it writes what it has, names them in `ROUTING INCOMPLETE: ...` and exits 1.

## KiCadRoutingTools

[KiCadRoutingTools](https://github.com/drandyhaas/KiCadRoutingTools) (MIT license) is **not in this repository**. The tests do
not need it. Tested with version **0.25.3** only:

| File | SHA-256 |
|---|---|
| Source archive of the release (zip) | `66efe07b90677725be680f4ddb928cc8fce54834f17542787a854d292ee65b0e` |
| Compiled router for macOS arm64 | `79763cb9caa0e9dcbd96902ce01b1ef8bacee76cdcefeed5cf7ab60545664d43` |

1. Download both from the release page, compare the hashes, and unpack the archive.
2. Put the compiled router at `rust_router/grid_router.so`.
3. Make a Python environment with numpy, scipy and shapely. `KRT_PYTHON` is its Python.

**It has a compiled part that nobody here has read. Run it in a sandbox** without network and without access to your home folder.
`KRT_WRAP` is put in front of each call. The sandbox needs to read `KRT` and `KRT_PYTHON`, and to read and write the
work folder. `--work DIR` sets that folder.

We take only tracks and vias from its files, because it also changes drawings: it moved the copper of the logo to the silkscreen.

## What it reached

The table shows goals met out of five and the calculated share of the limits where available. Lower is better for the same number
of goals. The same configuration ran on every placement. The hand-written copper scripts reached **22%** on alpha.13.

| Placement | Before | +3V3 first | Together | Selected |
|---|---|---|---|---|
| alpha.13 | 5/5, 33% | 5/5, 24% | 5/5, 24% | First on a tie |
| alpha.11 | 5/5, 33% | 4/5 | 5/5, 24% | Together |
| Run 24 | 5/5, 33% | 4/5 | 5/5, 24% | Together |
| Buzzer and motion sensor (PR 206, `9219a8a`) | 4/5, 36%, open +3V3 | 3/5, 28% | 4/5, 25% | Together |

“Before” uses the previous router. For alpha.11 and Run 24 the percentages use the alpha.11 score.
The current score expects U8 and C15 and gives those boards no percentage. Both had an 8.72 mm ground cut
when +3V3 went first. Run 24 also lacks the sensor pour keepouts, extra test pads and fiducials.

On PR 206 the old router missed the U9 supply pads and the clearance at FID2. Both new routes pass DRC and
the supply path check. The selected route misses the 7 mm goal with an 8 mm ground cut at +3V3 and MOTION_INT.
The judge still counts the existing LED distance wish at D2 (59.9 mm against 65 mm). The board before PR 206
(`b23ebf1`) reaches 5/5 at 24% with the same wish. These trials cover only a few placements. The router
does not match lengths.

## Before adopting the copper

Review the layout and run `uv run scripts/check.py` with the routed board in place, then check the fabrication archive.
Get owner approval for changed rules in `design-rules.txt` and update the pour names and test locations in `break_board.py`.
