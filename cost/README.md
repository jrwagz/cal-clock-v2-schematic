# Cost estimate

`uv run scripts/cost_report.py` estimates what 5, 10, 15, 20, 25, 30, 50, 75 and 100 boards
cost at JLCPCB (every order size it sells up to 100), and how a change moves that. JLCPCB makes
at least 5 boards per order, but can assemble as few as 2 of them; "What if" on the breakdown
page shows that saving. It is an estimate for comparing designs, not a quote.

The script writes to `build/cost/`, and CI does the same on every PR:

- `comment.md`: the PR comment. One row per quantity and one column per option (`JLCPCB assembles`,
  `Self-assembled`), with cost per board and the change in brackets; JLCPCB at 20 boards is bold. Then
  the change's three largest causes, and only the notes that the PR adds. Keep it this short: details go on the page.
- `cost.html`: the breakdown page, linked from the comment. It has every line with its source, all notes and the
  assumptions. GitHub keeps it for 90 days. The template is `cost/page.html`.
- `cost.json` and `cost.csv`: the same data, in the `cost` artifact of the run.
- `release.md`: what an order costs at every quantity in `pricing.yaml` (5 to 100 boards), with the best coupon. `scripts/release.py` puts it into the release notes.

| File | Holds | Updated by |
|---|---|---|
| `pricing.yaml` | Fees, shipping, duty, assembly rules; each source has a URL and a date | Hand |
| `parts.yaml` | Price steps, class and stock of every part in `BOM.md` | `--add-parts`, `--refresh-parts` |
| `coupons.yaml` | JLCPCB coupons that the owner can redeem, with dates and sources, and the JLCONE app discount | Hand |
| `quote.yaml` | Boards and assembly prices that JLCPCB's order page showed for a version's files, without J4 | Hand |
| `alternatives.yaml` | The same for parts that are only proposed, in `docs/cost-review.md` | `cost_scenarios.py --refresh-parts` |
| `requirements.yaml` | What each `BOM.md` line must do, its substitutes, and why each chip stays separate; no stock or prices | Hand |

`uv run scripts/bom_watch.py --history FILE` reads today's stock and price of every fitted part and substitute, and adds one JSON row per part and day to `FILE`.
A part that LCSC does not list keeps its JLCPCB stock, and its LCSC stock is empty.
`--report DIR` writes `report.md` and `report.json` after reading the stock: risk per line, what changed since the
last earlier day with a reading, and savings from good substitutes (part price with duty, without the work of the change).
The report lists every swap option for each high-risk line that has a substitute under "Swap options".
A substitute approved by the owner in `requirements.yaml` counts as a backup in the risk even if it changes something.
`--no-fetch` reports from `FILE` alone; `--requirements FILE`, `--since YYYY-MM-DD` and `--today YYYY-MM-DD` (with `--no-fetch`) adjust the run.

## Show the rating of a substitute

A new or changed substitute in `requirements.yaml` shows in its `note`, for every hard need that has a number:

- its own value, with the conditions that matter (temperature, supply, load);
- the maker's datasheet for exactly that part number, and the page.

If the value misses the need, do not list the part. If the datasheet does not give the value, say so in the note and the pull request.
A second reviewer reads the same page independently, and the pull request says who read what.
This rule is for reviewers: no script checks it, and it does not block a merge.

Example: U1 must not conduct at 5.5 V on pin 5. For C2969755 write "VBUS (pin 5) breaks down at 6 V or more, at 1 mA and 25 C. ST Doc ID 023201 Rev 2, p.2."
The UMW USBLC6-2SC6 gives 5 V, so it is not listed.

## The two options

1. **JLCPCB assembles:** boards, assembly and parts from JLCPCB.
2. **PCB + parts, self-assembled:** the same boards, a stencil, and the parts from LCSC in one box
   (choose "combine with JLCPCB order" at the LCSC checkout).

Your time, solder paste and spoiled boards
are not priced, so compare the saving per board with the work on one board.

## Read a delta

- **PCB** moves with board size, layers, finish and mask colour. **PCBA** moves with parts
  and solder joints, and is split into assembly labor and fees (setup, stencil, SMT order fee, feeders,
  soldering, packing, baking) and parts (including J4, which is soldered by hand; order it from LCSC,
  because it is not in the JLCPCB files). **Shipping and duty** follow both, because duty is 35% of everything.
- Both sides use the price files of the current branch, so the change in brackets is the design change only.
- **Price updates** is a separate line. It is the base branch's design at the new prices, less the same design at
  the base branch's own prices. It shows only when the price files moved a cost.
- **Why** counts a part swap once: both parts, their feeder fees, and the duty on them.
- A change to the formulas in the script does not show, because one script prices both sides.
- One new part costs its price, a feeder fee, its joints, and duty on all of that.
- A change of mask, finish or layers can also move PCBA, by switching the order between Economic
  and Standard assembly. The report then says which one it used. A part with `standard_only` keeps the
  order in Standard whatever the board is: today U3, D2 and U9.
- The table has one row for each quantity that `pricing.yaml` prices: 5, 10, 15, 20, 25, 30, 50, 75
  and 100 boards. Read a new row as the whole order at that quantity, per board; compare its bracketed
  change with the same row only, because fixed fees move the price per board between quantities.
  Quantities it cannot price, such as 4 or 6 layers above 50 boards, are left out and named in the notes.
- Fixed fees make small orders dearer per unit. Use 20 and 50 for decisions; 5 is the price of
  a first prototype order, and 10 has its own special board price.

## Refresh the prices

Do this when the report says that prices are over 30 days old, and before an order. A new
part needs only `--add-parts`.

### 1. Parts (automatic)

    uv run scripts/cost_report.py --add-parts       new parts only
    uv run scripts/cost_report.py --refresh-parts   all parts

Do not repeat a full refresh soon after another: JLCPCB answers with error 429. This reads the public search behind <https://jlcpcb.com/parts>, without a login. It is not a
documented API, so it can stop working. It then writes nothing, and the old file still works.
By hand: search for the C-number on that page and copy the price steps, class and stock.
The same run reads each part's retail price from LCSC (`lcsc:`); by hand, open
`https://www.lcsc.com/search?q=<C-number>`. `min` and `loss` are `leastPatchNumber` and `lossNumber` in the search reply. If you cannot
see them, use 20 and 10 for 0805 passives and 5 and 3 for the rest.

### 2. Bare boards (by hand, about 10 minutes)

JLCPCB publishes no price list. The formulas in `pricing.yaml` are fitted to the quote page.

1. Open the `quote` URL in `pricing.yaml`. No login or Gerber file is needed. Check that the
   flag at the top is the US and the currency is USD.
2. Set 1.6 mm, black mask, the board's finish (HASL with lead), tented vias and 1 oz copper. Leave the rest alone. Leave PCB
   Assembly off, and choose the build time that costs $0.
3. Read "Charge Details" for 75.5 x 75.5 mm and 100 x 100 mm, and for 2 layers at 75.5 x 100 and
   85.5 x 100 mm, at every quantity in `quantity.order_sizes`. The lines are Engineering fee,
   Surface Finish, Board, Electrical test, Film, and a colour fee.
4. Work out the numbers:
   - `board_per_m2` = Board / area, where area = width x length x quantity in m2.
   - `finish`: `per_m2` = change in Surface Finish / change in area between two quotes;
     `base` = Surface Finish - `per_m2` x area.
   - `engineering` and `mask` are copied as they are.
   - `special` is the flat price that 5 and 10 boards up to 100 x 100 mm get, by layer count. Quote
     110 x 100 mm too, to see that it stops. 6 layers have no 10-board price, so `can_price` leaves
     that row out.
   - `max_qty` is the highest quantity priced for each layer count: 100 for 2 layers, 50 for 4 and 6.
   - From 50 boards, the 2-layer `batch` replaces engineering, board and test, and adds `film_per_board_m2`
     (280): film costs 280 x the area of one board in m2, whatever the quantity.
5. Put the new totals in `quotes`. The script stops if its formulas miss one by over 1%. Read
   shipping again and put it under source `quote_100`.
6. Repeat with 4 and 6 layers up to 50 boards, HASL, or green mask if a design may use them. A full refresh
   covers every row in `quotes`; delete a row that you did not read again.

### 3. Assembly, shipping and duty (by hand, about 5 minutes)

| Values | Where |
|---|---|
| `pcba` | The `pcba` URL: the fee table |
| `joints`, `standard`, `baking`, `assembled_each`, `assembled_small` | A quote or the order page for our own files, logged in. These replace the fee table where the two differ |
| `economic_boards` | The `economic` URL: "PCB Specs for Economic PCB Assembly" |
| `confirm_production_file` | The quote page: set "Confirm Production file" to Yes |
| `self_assembly` | The quote page, "SMT Stencil": price and weight of the smallest size without a frame |
| `serial_qr` | The `mark` URL |
| `shipping` | The quote page, "Shipping Estimate", source `quote_100`. It shows one weight at a time, so raise the PCB quantity to reach the next one, up to 14.5 kg |
| `duty` | The `duty` URL, section 2.1. The rates are in a picture: use the SMT row, and Stencil for `stencil_rate` |

To read the newer values again:

- `baking`: the order page after saving the order to the cart adds a "Baking" line once per order for
  parts at moisture level 5 or higher. Today that is D2 (`C22461793`), $7.94 per order, the same at 5,
  20, 50 and 100 boards.
- `smt_order`: a fitted number, not a line on the page. Take the "SMT Assembly" line at every quantity,
  subtract `smt_joint` x joints per board x boards, and use the value that keeps every quantity within
  $0.70. On Dec 28, 2026 the remainders went from $0.69 to $1.30, and 0.62 (the fixed part of a straight
  line through the nine values) is what we use. Economic has none.
- `assembled_small`: the order page weight below 20 assembled boards is 160 g more than the formula,
  which puts 5, 10 and 15 boards in the right shipping step. From 20 boards on, the formula fits
  within 33 g.

### 4. Finish

Set `read` for each source that you read, run the report, and commit both files. Say in the
PR which prices moved.

### 5. Coupons and the test order (by hand, about 5 minutes)

`release.md` uses `coupons.yaml` and `quote.yaml`. Before an order, or when the report says coupons are
older than 7 days, read the coupon page and update the confirmed coupons, `app_discount` and `read` in
`coupons.yaml`. After uploading the files of a version to JLCPCB's order page, put the `pcb`, `pcba` and `baking`
prices for all nine quantities (5, 10, 15, 20, 25, 30, 50, 75 and 100 boards) without J4 in
`quote.yaml`, set `version` to that `VERSION`, and set `read`.

## Check against real quotes

Bare boards: 57 live quotes of Dec 23 and 28, 2026 are in `pricing.yaml`. The formulas reproduce all of
them within 1%.

**Our own files on JLCPCB's order page:** Jan 1, 2027, v0.1.0-alpha.14, 100 x 85.5 mm with edge rails,
2 layers, Standard assembly, one side, not ordered. The totals below are PCB + assembly, without J4 and
without the $7.94 for baking, which JLCPCB adds in the cart, before shipping and duty. Our estimate uses the
part prices of Dec 28, 2026, and newer ones for the parts added since: Dec 29, 2026 for U8, Dec 30, 2026 for U9, BZ1, D7 and Q1.

| Boards | Order page | Our estimate |
|--:|--:|--:|
| 5 | $155.76 | $156.22 |
| 10 | $210.15 | $211.18 |
| 15 | $266.17 | $267.61 |
| 20 | $323.16 | $324.02 |
| 25 | $376.95 | $378.01 |
| 30 | $412.30 | $413.67 |
| 50 | $618.80 | $623.42 |
| 75 | $840.86 | $845.85 |
| 100 | $1,009.81 | $1,016.39 |

All nine are within 0.8%, and ours is the higher one. On the page for alpha.11 (Dec 28, 2026), the largest difference in one line was SMT placement, up to $0.70 low, and
it showed $0 for the placement confirmation at 75 and 100 boards, where we charge $0.45.

Assembly fees: JLCPCB's [example Economic quote](https://jlcpcb.com/blog/reduce-pcb-assembly-cost-prototype)
of Oct 13, 2026, for another board:

| Line | Fee table | Example quote | Error |
|---|--:|--:|--:|
| Setup | $8.18 | $8.24 | -0.7% |
| Stencil | $1.53 | $1.55 | -1.3% |
| Feeders, 43 parts | $132.01 | $132.33 | -0.2% |

**Our own board:** a [JLCPCB quote](https://github.com/jrwagz/cal-clock-v2-schematic/pull/25#issuecomment-8012773409)
of Dec 23, 2026 for the v0.1.0-alpha.1 files, logged in, stopped before the cart. `pricing.yaml` was
then corrected from it, so "Before" is the model as it was and "Now" is after the correction.

JLCPCB left out U4 and U5 (out of stock) and J4 (soldered by hand). Lines marked * leave them out of
"Now" too, to compare the same thing.

| Line, 20 boards | Before | Quote | Now | Error now |
|---|--:|--:|--:|--:|
| Assembly type | Standard | Standard (Economic greyed out) | Standard | |
| PCB, bare | $66.28 | $66.30 | $66.28 | 0.0% |
| PCB with edge rails, 85.5 x 75.5 mm | not in the model | $68.60 | $68.49 | -0.2% |
| Setup | $25.56 | $25.75 | $25.75 | 0.0% |
| Stencil | $8.21 | $8.27 | $8.27 | 0.0% |
| Feeders * | $36.72 with U4, U5 | $34.10 (22 x $1.55) | $34.10 | 0.0% |
| SMT placement * | | $5.64 ($0.0017 per joint) | $5.03 | -10.8% |
| Hand-solder fee | $3.58 | $3.61 | $3.61 | 0.0% |
| Manual joints * | | $1.32 ($0.0165 per joint) | $1.32 | 0.0% |
| Parts, without J4 | $184.44 | $184.45 ($163.81 + $20.64 for U4, U5) | $184.44 | 0.0% |
| PCBA total * | | $243.04 | $242.87 | -0.1% |
| Shipping weight | 1.5 kg | 2.21 kg | 2.2 kg | |
| Shipping | $41.70 | not checked | $38.40 | |
| Duty | $119.75 | not checked | $118.67 | |

| Line, 50 boards | Quote | Now | Error now |
|---|--:|--:|--:|
| PCB, bare | $91.40 | $91.38 | 0.0% |
| PCB with edge rails | $97.00 | $96.92 | -0.1% |
| Parts, without J4 | $408.08 ($361.69 + $46.39 for U4, U5) | $408.08 | 0.0% |
| PCBA total * | $450.70 | $450.36 | -0.1% |
| Shipping weight | 5.31 kg | 5.3 kg | |

5 bare boards: quote $33.30, model $33.20.

A [second quote](https://github.com/jrwagz/cal-clock-v2-schematic/pull/35) of Dec 24, 2026, for 20 boards with HASL and without
D2 and J4, agrees too: PCB $49.00 (model $48.94), parts $141.20 ($141.15), assembly $77.31 ($77.20). It was reported with
setup at $29.51 and stencil at $29.80, but those leave only $18.00 for 20 feeders ($31.00) and all soldering, so they
probably include other lines. The prices stay as they are.

- The PCB lines leave out the "Confirm production file" option ($1.05), which the quote did not have.
  The report includes it.
- SMT placement: the rate is the Dec 23 quote's. With the $0.62 per-order fee from the Dec 28 page, all
  nine quantities are within $0.70; the small gap and the joint count on the earlier alpha.1 quote are not
  explained.
- Heavier but cheaper shipping is not a mistake: JLCPCB's price for 2.5 kg is below its price for 2 kg.
- Shipping of 100 assembled boards in the cart was $135.25, the same as the table.
- **Still to check:** duty on a real order (it was never seen on a real order; it shows only at checkout),
  and the free placement confirmation from about $600.

## Limits

- The priced quantities are 5, 10, 15, 20, 25, 30, 50, 75 and 100 boards; 1.6 mm, one-sided. Other
  values stop the script instead of giving a guess. `--qty` leaves out quantities without a price and
  names them in a note; it stops only when none is left. 4 and 6 layers are priced only to 50 boards,
  and 6-layer boards at 10 boards up to 100 x 100 mm have no special price.
- Reordering the same design saves only the stencil, and only if the stencil storage was bought with
  the first order.
- No PCBWay price: it has no price list that can be kept up to date by hand.
- The fee table's fixture fee and $0.48 minimum per board did not appear on our files up to 100 boards,
  so the model leaves them out. Check them if an order shows them.
- The free placement confirmation from about $600 is not modelled: the report charges $0.45 at every
  quantity, though the page showed $0 at 75 and 100 boards.
- Panels of several boards are not priced.
- Baking applies only to assembled parts at moisture level 5 or higher (`C22461793`, D2), once per order.
- Duty was never seen on a real order; it is JLCPCB's published rate.
- Labour for J4, sales tax and card fees are left out; coupons are only in `release.md`.
