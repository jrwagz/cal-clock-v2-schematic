# Cost estimate

`uv run scripts/cost_report.py` estimates what 5, 20 and 50 boards cost at JLCPCB, and how
a change moves that. JLCPCB makes at least 5 boards per order, but can assemble as few as 2
of them; the details of the 5-board table show that saving. CI posts the same report on every PR. It is an estimate for comparing
designs, not a quote.

| File | Holds | Updated by |
|---|---|---|
| `pricing.yaml` | Fees, shipping, duty, assembly rules; each source has a URL and a date | Hand |
| `parts.yaml` | Price steps, class and stock of every part in `BOM.md` | `--add-parts`, `--refresh-parts` |

## The two options

1. **JLCPCB assembles:** boards, assembly and parts from JLCPCB.
2. **PCB + parts, self-assembled:** the same boards, a stencil, and the parts from LCSC in one box
   (choose "combine with JLCPCB order" at the LCSC checkout).

"2 against 1" is negative when self-assembly is cheaper. Your time, solder paste and spoiled boards
are not priced, so compare that saving per board with the work on one board.

## Read a delta

- **PCB** moves with board size, layers, finish and mask colour. **PCBA** moves with parts
  and solder joints, and is split into assembly labor and fees (setup, stencil, feeders, soldering,
  packing) and parts (including J4, which is bought but soldered by hand). **Shipping and duty** follow both, because duty is 35% of everything.
- Both sides use the price files of the current branch. A price refresh alone shows no change.
- One new part costs its price, a feeder fee, its joints, and duty on all of that.
- A change of mask, finish or layers can also move PCBA, by switching the order between Economic
  and Standard assembly. The report then says which one it used.
- Fixed fees make small orders dearer per unit. Use 20 and 50 for decisions; 5 is the price of
  a first prototype order.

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
2. Set 1.6 mm, black mask, ENIG, tented vias and 1 oz copper. Leave the rest alone. Leave PCB
   Assembly off, and choose the build time that costs $0.
3. Read "Charge Details" for 75.5 x 75.5 mm and for 100 x 100 mm, at 5, 20 and 50 boards. The
   lines are Engineering fee, Surface Finish, Board, and a colour fee.
4. Work out the numbers:
   - `board_per_m2` = Board / area, where area = width x length x quantity in m2.
   - `finish`: `per_m2` = change in Surface Finish / change in area between two quotes;
     `base` = Surface Finish - `per_m2` x area.
   - `engineering` and `mask` are copied as they are.
   - `special` is the flat price that 5 boards up to 100 x 100 mm get. Quote 110 x 100 mm too,
     to see that it stops.
5. Put the new totals in `quotes`. The script stops if its formulas miss one by over 1%.
6. Repeat with 2 and 6 layers, HASL, or green mask if a design may use them. A full refresh
   covers every row in `quotes`; delete a row that you did not read again.

### 3. Assembly, shipping and duty (by hand, about 5 minutes)

| Values | Where |
|---|---|
| `pcba` | The `pcba` URL: the fee table |
| `economic_boards` | The `economic` URL: "PCB Specs for Economic PCB Assembly" |
| `confirm_production_file` | The quote page: set "Confirm Production file" to Yes |
| `self_assembly` | The quote page, "SMT Stencil": price and weight of the smallest size without a frame |
| `serial_qr` | The `mark` URL |
| `shipping` | The quote page, "Shipping Estimate". It shows one weight at a time, so raise the PCB quantity to reach the next one |
| `duty` | The `duty` URL, section 2.1. The rates are in a picture: use the SMT row, and Stencil for `stencil_rate` |

### 4. Finish

Set `read` for each source that you read, run the report, and commit both files. Say in the
PR which prices moved.

## Check against real quotes

Bare boards: 34 live quotes of Dec 23, 2026 are in `pricing.yaml`. The formulas reproduce all of
them within 1%.

Assembly fees: JLCPCB's [example Economic quote](https://jlcpcb.com/blog/reduce-pcb-assembly-cost-prototype)
of Oct 13, 2026, for another board:

| Line | Fee table | Example quote | Error |
|---|--:|--:|--:|
| Setup | $8.18 | $8.24 | -0.7% |
| Stencil | $1.53 | $1.55 | -1.3% |
| Feeders, 43 parts | $132.01 | $132.33 | -0.2% |

**Our own board: not done.** The owner uploads the files from the latest release (Gerber, BOM, CPL) to
the quote page, stops before payment, and fills this in for 20 boards. Correct `pricing.yaml`
where the error is over 5%.

| Line | Model | Quote | Error |
|---|--:|--:|--:|
| PCB | $67.33 | | |
| Assembly type | Standard | | |
| Setup and stencil | $33.77 | | |
| Feeders | $36.72 | | |
| SMT and through-hole soldering | $15.80 | | |
| Parts, without J4 | $184.44 | | |
| Fixtures | not in the model | | |
| Shipping weight | 1.5 kg | | |
| Shipping | $41.70 | | |
| Duty | $119.75 | | |

## Limits

- 5 boards, or 20 to 50; 1.6 mm, one-sided. Other values stop the script instead of giving a guess.
- No PCBWay price: it has no price list that can be kept up to date by hand.
- Labour for J4, sales tax and coupons are left out.
