# Route a placement without drawn coordinates

`route.py` takes a board with placed parts and makes a routed two-layer board. It needs no coordinates drawn by
hand, so it also works after parts have moved. Use it to compare placements and as a first draft of the copper.
It never changes the board in the repository.

```sh
export KRT=/path/to/KiCadRoutingTools KRT_PYTHON=/path/to/venv/bin/python
export KRT_WRAP="..."          # optional: the command that starts a program in your sandbox
uv run scripts/routing/auto/route.py PLACED.kicad_pcb OUT_DIR
```

It needs KiCad 10, Node.js, uv and KiCadRoutingTools (below). It takes about 16 minutes on a busy Mac, twice that if it needs a second round. The result is
`OUT_DIR/calclock.kicad_pcb`. `OUT_DIR/N/judge.txt` lists all findings for each set of prices. It exits 1 if a check fails
on the best board. All old tracks, vias and pours are left out; rule areas and drawings stay.

## Steps

| Step | Who routes | What |
|---|---|---|
| 1 | KiCadRoutingTools | The USB pair, first, because it has the least freedom |
| 2 | `copper.py` | Ground vias at the pads and along the board edge |
| 3 | KiCadRoutingTools | Nets that must stay on the front, then the wide supplies |
| 4 | `copper.py` | Pair supply vias, with 0.15 mm from each new hole to any pad that gets paste, widen narrow exits and lead short tracks out of fine-pitch supply pads |
| 5 | `../route.js` | Try +3V3 together with the signals at three prices. Repair each result |
| 6 | `copper.py`, `../stitch.py` | The second ground via at each pad of `VIA_PADS` (below), supply pours, but 1 mm away from ground pads that carry heat (`SOLID` in `pad_copper.py`), ground on both sides, stitching vias, also beside the bus and between its lines, one via in each piece of the front ground that KiCad would leave out, and no gap below 0.1 mm between a pour and copper of its own net. The pours keep the names of the board |
| 7 | The checks of this repository, also `fab_check.py` on the order files | Judge each board and keep the best |

In steps 1 and 3, thin areas without tracks ("fences") lie on the short ways that later nets need. If a net
finds no way, the step runs again with fences on shorter ways only. During supply routing a temporary rule area also protects the return under the USB pair.
The zero-length fallback removes both protections. The result has no fences.

Before signal routing, back tracks on each supply get at least the smallest width for that net in
`copper_paths.PATHS`. At `by_track` pads the router can narrow a ground stub to 0.4 mm to make room.
The front pours carry the higher currents. Check the finished paths because individual branches can need more width.

The check of the layout wants two ground vias that copper joins to each pad of `VIA_PADS` (`scripts/score/parts.py`): the
large capacitor, the clamp, the two drivers and the supply capacitor C9 of one of them. Step 2 gives each pad one. The second one comes after the signals and before the
pours, so no signal has to move for it. If the signals have taken its room, the tries fail this check. If even the best board
does, a second round of tries starts at step 1 with both vias in step 2. Its boards get the numbers after those of the first
round, and the best of all is kept. A second round doubles the time.

In all three tries +3V3 and the signals can move around each other. A step of +3V3 on the back costs 6, 7 or 8 times
a step on the front. No price is best on every placement, so the checks choose.

`noise` has two rules against slots in the ground: no track on the back under the USB pair or the space between its lines,
and a price for a panel line above a supply track on the back, so that it crosses the track and does not follow it.
The price is for each step, not for the longest gap: that would need a search that remembers its way.

The router first chooses the fewest failed checks, then the fewest findings. Next it takes the most
ranking points, then the most goals actually met, then the smallest share of the limits. The [layout score](../../score/) still shows
which goals each board actually met. All limits stay in force.

A small miss used to cost a whole goal. Now each goal earns one ranking point if the board meets it
or misses by less than the amount below. At exactly that amount it earns no point. These estimates
allow for small differences in how we measure the copper and calculate noise.

| Goal | Smallest miss that costs a point |
|---|---|
| Signal length without ground opposite | 0.2 percentage points |
| Longest cut in ground | 1 mm |
| Longest run close to another wire | 0.5 mm |
| Board edge without a ground via | 1 mm |
| Worst noise with fast edges | 6 percentage points (10% of the 60% goal) |

For example, 1.54% without ground still misses the 1.50% goal. Both earn a point.
At 1.70% the point is lost. Each try shows both counts. A test gives two boards five points each.
The board meeting five goals beats one meeting three even when it uses one percentage point more of the limits.

For boards without both U7 and C14, the router alone ignores the two missing sensor pins.
The full design check still reports them.

## The board file

`calclock.json` describes the clock. For another board, copy it and pass `--config FILE`. The checks still use the
rules, net classes and limits of this repository.

| Key | Meaning |
|---|---|
| `pair` | The two nets, their width and gap in mm |
| `ground` | `skip`: parts or pads without automatic ground vias. `vias`: number at a part, if not 1. Pads of `VIA_PADS` get a second one in any case, if they are not in `skip`. `edge`: spacing along the edge in mm. `beside`: nets with ground vias along both sides of their tracks |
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
| `noise` | Price `cost` for net `a` closer than `gap` to net `b`, on both layers or on one `layer` (0 front, 1 back). `across`: near a track of net `b` on the other layer instead. `pads`: plated pads of net `b` count too. `grow`: `cost` is the price at a gap of 0, and it falls with the square to 0 at `gap`; neighbours add up, so a track between two goes to the middle | none |
| `over` | Price for running over a track on the other layer | 0 |
| `slide` | Price for a step beside an own pad with a gap below 0.1 mm, which no fab can etch. If set, `noise` does not count inside own pads | 0 |
| `own_via` | Smallest distance between two vias of one net, in mm | 0.58 |
| `longest` | How far a track may go on the back from where it left the front, in mm, with its branches. A net that then has no way is reported as open. It keeps the slots in the ground of the back short | 0: no limit |
| `apart` | Smallest distance between two dives of one net to the back, in mm from middle to middle. For a `twin` net 0.7 mm more. The score counts two slots in the ground as one if less than 1.0 mm of ground lies between them, and a slot reaches 0.5 mm from the middle of a via (copper 0.3, clearance of the pour 0.2): so 2.0 | 0: no limit |
| `rounds` | Rounds until it gives up | 60 |
| `repair` | Turns of the repair pass: each net on the back may push others aside, and that stays only if all together get cheaper | 0 |
| `near` | `pairs` of a part and a pad, as `["C4", "U2.3"]`. After the repair, where the copper between them is longer than `times` the straight way, a track on the front joins them and the other nets move out of its way. The rest of this net stays. All that stays only if every net still has a way and this one got at least a tenth shorter. `route.py` fills in the pairs from `CAP_PINS` in `scripts/score/parts.py` | off |
| `through` | Rules of a button, the pad of its clamp against static sparks and the pin of the processor, as `["SW2", "D6.1", "U3.27"]`. Where the clamp stands on a side branch of more than 0.5 mm, a spark has passed it before it works. After `near`, such a net finds a new way: first from the button to the clamp's pad, and only from there to the processor. Other nets move out of its way, but not those with a pair in `near`. The router tries this four times, from pushing nobody to taking no heed of others, and keeps the result with the lowest price for all nets together. If no try leaves every net a way, the old way stays. `route.py` fills in the rules from `BUTTONS` in `scripts/score/parts.py` if the board file says `true` | none |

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

**With these settings**, on version 0.1.0-alpha.13 (calculated, nothing measured). The production board is the same
placement without the prototype parts. On E and B, two other placements of the production board, the buzzer group, D2 and
C12 stand elsewhere. Each row has the three tries, at a +3V3 price on the back of 6, 7 and 8. The selected one is bold.

| Placement | `apart` | Goals of 5 | No facing ground, % (goal 1.5) | Ground cut, mm (7) | Noise, % (60) |
|---|---|---|---|---|---|
| alpha.13 | 0 | 2, **4**, 4 | 1.78, **1.49**, 1.21 | 7.51, **7.51**, 7.31 | 62, **16**, 19 |
| alpha.13 | 2.0 | 2, 3, **5** | 1.78, 1.68, **1.36** | 7.51, 7.51, **6.77** | 62, 17, **19** |
| Production | 0 | 3, **4**, 3 | 1.67, **1.21**, 1.90 | 7.51, **7.56**, 6.21 | 29, **28**, 23 |
| Production | 2.0 | 2, 3, **5** | 1.52, 1.64, **1.24** | 7.51, 7.51, **6.21** | 41, 28, **28** |
| E | 0 | 4, **4**, 4 | 1.08, **1.13**, 1.27 | 7.81, **7.81**, 7.56 | 40, **29**, 43 |
| E | 2.0 | 5, **5**, 4 | 1.18, **1.22**, 1.67 | 6.21, **6.21**, 6.53 | 40, **31**, 42 |
| B | 0 | **3**, 3, 3 | **1.79**, 1.57, 2.23 | **7.56**, 7.81, 7.56 | **56**, 51, 52 |
| B | 2.0 | 3, **4**, 3 | 1.91, **2.21**, 2.32 | 8.66, **6.73**, 8.72 | 47, **31**, 42 |

All selected boards pass the checks of `route.py`, but for the LED distance wish on alpha.13. On E and B, +3V3 dived twice
beside U9, 0.8 or 1.4 mm apart, in all tries without `apart`. On the other two placements it did not, so there the better
result can be chance: of their six tries, two gained a goal or more and three lost one.

**The second ground vias**, with `apart` at 2.0, on the same four placements. The number is the fewest joined ground vias at a
pad of `VIA_PADS` (limit 2), then the goals of the selected board. Bold is what the chain selects now.

| Placement | Without | After the signals | Second round: before the signals |
|---|---|---|---|
| alpha.13 | 1, 5 | **2, 5** | 2, 3 |
| Production | 1, 5 | 1, 5 | **2, 5** |
| E | 1, 5 | 1, 5 | **2, 5** |
| B | 1, 4 | **2, 4** | 2, 2 |

On production and E the signals had taken the room at U5.19 in all tries. On alpha.13 and B the early vias brought the front
copper of the boards with more goals to 77.9 %, just below the limit of 78 %. So neither order is enough alone.

**The clamps at the buttons**, on the same four placements. The branch is how far the clamp D6 of BOOT stands beside the way from
the button to the processor (limit 1 mm), on the selected board.

| Placement | Branch without `through`, mm | With it | Goals without and with |
|---|---|---|---|
| alpha.13 | 0 | not moved | 5, 5 |
| Production | 3.69 | 0 | 5, 5 |
| E | 6.46 | 0 | 5, 5 |
| B | 6.56 | 0 | 4, 4 |

The same rule from the start of the routing gave every net another way, and production, E and B met one or two goals less. So
it is a last step. Of its starting prices, pushing nobody alone cost E and production a goal.

**With the settings before these:**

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
Get owner approval for changed rules in `design-rules.txt` and update the test locations in `break_board.py`.
