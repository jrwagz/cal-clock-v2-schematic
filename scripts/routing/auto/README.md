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
| 4 | `copper.py` | A second via beside each supply via |
| 5 | `../route.js` | All signals, with the supplies marked `with_signals`, once for each set of prices in `tries`. Then the repair pass |
| 6 | `copper.py`, `../stitch.py` | Supply pours, ground on both sides, stitching vias, also beside the bus |
| 7 | The checks of this repository | Judge each board and keep the best |

In steps 1 and 3, thin areas without tracks ("fences") lie on the short ways that later nets need. If a net
finds no way, the step runs again with fences on shorter ways only. The result has no fences.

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
| `supplies` | In routing order. `with_signals`: `route.js` routes it together with the signals, so that it goes round them instead of cutting them off. Use it for a supply with many pads and little current. `width` of the track; `pour`: total width of the pour; `spoke`: width of its spokes at pads with a thermal relief, 0.5 if not given; `back_width`: widest track on the back; `twin`: second vias; `by_track`: pads that no pour may touch, and the width of their track |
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

Measured on Dec 28, 2026 with this version and the checks of this repository. "Older" placements were made before today's
no-fill areas at the current sensor, test pads and fiducials, so some findings are not about the copper.

| Placement | Failed checks | Goals met | Share of the limits | Time |
|---|---|---|---|---|
| Today's board (v0.1.0-alpha.11) | **none**, with all three sets of prices | **5 of 5** | 33 % | 214 s |
| Older, almost the same places | COPPER 2, CONSTRAINTS 2: all from the older placement | **5 of 5** | 33 % | 241 s |
| Older, other places and pin map | PATHS 1: +5V from F1 to U2 is only 0.2 mm wide at one place, and needs 0.5. COPPER 2, CONSTRAINTS 6: from the older placement | 3 of 5 | 46 % | 503 s |

Times are for three boards at once on a laptop. The first two placements are nearly the same, so they are not independent proof.

**Not tried again with this version:** a tight older placement. Before, VBUS_RAW and PANEL_I_AMP stayed open there, with 2 of 5 goals.

## What it cannot do

- **It does not replace a review.** Look at the copper in KiCad before you use it.
- **It does not always finish.** If nets stay open, move parts.
- On the placement with another pin map it still misses the longest cut in the ground and signals without facing ground: the bus lanes must cross there.
- The prices were tuned on a few placements of this clock. On another placement another set of prices can be best.
- It judges a board without its schematic. Before a result becomes the board of the repository, run all of `scripts/check.py`
  on it. Two of its checks know the names of today's pours: DESIGN RULES lists the new ones, which needs the owner's yes, and
  RULES (`break_board.py`) stops until its breaks fit the new copper.
- Two layers only. It does not match lengths.
