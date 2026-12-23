#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml==6.0.3"]
# ///
"""Price the "what if" designs of docs/cost-review.md with the model of cost_report.py.

Usage:
  uv run scripts/cost_scenarios.py                 every table, at 20 and 50 boards
  uv run scripts/cost_scenarios.py --refresh-parts read the prices of the alternative parts again

Changes no design file. Savings are per board, landed: with feeders, joints, shipping
and duty. The alternative parts are in cost/alternatives.yaml, the rest in cost/.
"""

import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date

import yaml

import cost_report as cr

ALT = cr.ROOT / "cost" / "alternatives.yaml"
QTYS = (20, 50)
N8R2, N8, LDO, HCT, TSSOP, ALS, LDL, AMS = "C2913204", "C2913198", "C460314", "C5979", "C10910", "C146233", "C435835", "C6186"
R_5K1, R_1K5, R_10K, C_10U = "C27834", "C4310", "C17414", "C13585"


def fit(d, **parts):
    """The design with other LCSC numbers. None removes a part."""
    bom = {r: c for r, c in (d.bom | parts).items() if c}
    return replace(d, bom=bom)


def without(d, *refs):
    return fit(d, **dict.fromkeys(refs))


def als(d):
    """Phototransistor in place of U6, C11 and the I2C pull-ups. Its 10k load resistor takes the place of R6."""
    new = without(fit(d, U6=ALS, R6=R_10K), "C11", "R7")
    return replace(new, smt=new.smt | {"U6": 2})


swaps = lambda d: fit(d, U2=LDO, U3=N8R2, U4=HCT, U5=HCT)
values = lambda d: fit(d, R6=R_5K1, R7=R_5K1, R15=R_1K5)
board = lambda **kw: lambda d: replace(d, **kw)

# name: (change, refs that the owner solders instead of JLCPCB)
SCENARIOS = {
    "U2: AP2114HA-3.3 in place of AP7361C-33E": (lambda d: fit(d, U2=LDO), ()),
    "U3: N8R2 module in place of N8R8": (lambda d: fit(d, U3=N8R2), ()),
    "U3: N8 module (no PSRAM)": (lambda d: fit(d, U3=N8), ()),
    "U4, U5: 74HCT245D in place of 74AHCT245": (lambda d: fit(d, U4=HCT, U5=HCT), ()),
    "U4, U5: 74AHCT245 in TSSOP-20": (lambda d: fit(d, U4=TSSOP, U5=TSSOP), ()),
    "Share resistor values: R6, R7 5.1k, R15 1.5k": (values, ()),
    "C4: 10 uF like C3 and C8": (lambda d: fit(d, C4=C_10U), ()),
    "**The three part swaps together (U2, U3, U4/U5)**": (swaps, ()),
    "**The three swaps and shared resistor values**": (lambda d: values(swaps(d)), ()),
    "U2: LDL1117-3.3 (other pinout)": (lambda d: fit(d, U2=LDL), ()),
    "U2: AMS1117-3.3, Basic (other pinout)": (lambda d: fit(d, U2=AMS), ()),
    "U6: ALS-PT19 phototransistor on an ADC pin": (als, ()),
    "Remove U6 and C11 (keep the I2C connector)": (lambda d: without(d, "U6", "C11"), ()),
    "Remove D2, R12, R13, C12 (RGB LED)": (lambda d: without(d, "D2", "R12", "R13", "C12"), ()),
    "Remove D3, D4, R14, R15 (power LEDs)": (lambda d: without(d, "D3", "D4", "R14", "R15"), ()),
    "Remove SW2, SW3 (BOOT, RESET)": (lambda d: without(d, "SW2", "SW3"), ()),
    "4 layers, green, ENIG": (board(mask="Green"), ()),
    "4 layers, black, HASL": (board(finish="HASL"), ()),
    "4 layers, black, lead-free HASL": (board(finish="LeadFree HASL"), ()),
    "4 layers, green, HASL": (board(mask="Green", finish="HASL"), ()),
    "2 layers, black, ENIG": (board(layers=2), ()),
    "2 layers, green, ENIG": (board(layers=2, mask="Green"), ()),
    "2 layers, black, HASL": (board(layers=2, finish="HASL"), ()),
    "2 layers, green, HASL": (board(layers=2, mask="Green", finish="HASL"), ()),
    "4 layers, green, ENIG; owner solders U3, D2": (board(mask="Green"), ("U3", "D2")),
    "4 layers, green, HASL; owner solders U3, D2": (board(mask="Green", finish="HASL"), ("U3", "D2")),
    "2 layers, black, HASL; owner solders U3, D2": (board(layers=2, finish="HASL"), ("U3", "D2")),
    "2 layers, green, ENIG; owner solders U3, D2": (board(layers=2, mask="Green"), ("U3", "D2")),
    "JLCPCB solders J4 too (hand joints only)": (lambda d: d, ("-J4",)),
    "10 mm less board width": (lambda d: replace(d, width=d.width - 10), ()),
}


def per_unit(d, qty, pricing, parts, option="pcba"):
    return cr.subtotal(cr.estimate(d, qty, pricing, parts, option=option)) / qty


def main():
    pricing, parts = yaml.safe_load(cr.PRICING.read_text()), yaml.safe_load(cr.PARTS.read_text())
    if "--refresh-parts" in sys.argv:
        codes = [N8R2, N8, LDO, HCT, TSSOP, ALS, LDL, AMS]
        with ThreadPoolExecutor(2) as pool:  # few at a time: the site answers 429 to too many
            got = dict(zip(codes, pool.map(cr.fetch_part, codes)))
        head = "# Written by `uv run scripts/cost_scenarios.py --refresh-parts`. Keys as in parts.yaml. Not fitted: see docs/cost-review.md.\n"
        data = {"read": date.today(), "source": cr.PARTS_API, "parts": got}
        ALT.write_text(head + yaml.safe_dump(data, sort_keys=False, default_flow_style=None, width=200))
        return print(f"Read {len(got)} part prices")
    alt = yaml.safe_load(ALT.read_text())
    cr.self_check(pricing)
    parts["parts"] = alt["parts"] | parts["parts"]
    now, _ = cr.load()
    by_hand = set(cr.BY_HAND)
    base = {q: per_unit(now, q, pricing, parts) for q in QTYS}
    own = {q: per_unit(now, q, pricing, parts, "self") for q in QTYS}
    m = lambda x: cr.money(x, True)

    print(f"Prices read {pricing['sources']['quote']['read']} (boards), {parts['read']} and {alt['read']} (parts). USD per board, landed.\n")
    print("| Today | " + " | ".join(f"{q} boards" for q in QTYS) + " |\n|---|--:|--:|")
    print("| JLCPCB assembles | " + " | ".join(cr.money(base[q]) for q in QTYS) + " |")
    print("| Self-assembled | " + " | ".join(cr.money(own[q]) for q in QTYS) + " |")

    print("\n| Change | JLCPCB assembles, @20 | @50 | Self-assembled, @20 | @50 | Assembly |\n|---|--:|--:|--:|--:|---|")
    for name, (change, hand) in SCENARIOS.items():
        d = change(now)
        cells = []
        if hand == ("-J4",):  # the board side matters more than these joints: see the review
            cells = [m(now.tht["J4"] * pricing["pcba"]["joints"]["hand_joint"] * (1 + pricing["landed"]["duty"]["rate"]))] * 2
        else:
            cr.BY_HAND = by_hand | set(hand)  # estimate() reads this name
            cells = [m(per_unit(d, q, pricing, parts) - base[q]) for q in QTYS]
        level = cr.tier(d, QTYS[0], pricing, parts).title()
        cr.BY_HAND = by_hand
        cells += [m(per_unit(d, q, pricing, parts, "self") - own[q]) for q in QTYS]
        print(f"| {name} | {' | '.join(cells)} | {level} |")

    print("\n| BOM line today | Class | Cost per board @20 | @50 | of which feeder @20 | @50 |\n|---|---|--:|--:|--:|--:|")
    rows = []
    fee = pricing["pcba"]["standard"]["feeder"] * (1 + pricing["landed"]["duty"]["rate"])
    for code, refs in cr.by_part(now.bom).items():
        cost = [base[q] - per_unit(without(now, *refs), q, pricing, parts) for q in QTYS]
        fees = [fee / q if any(now.smt[r] for r in refs) and not set(refs) <= by_hand else 0 for q in QTYS]
        rows.append((cost, f"| {', '.join(refs)} ({code}) | {parts['parts'][code]['class']} | {' | '.join(map(cr.money, cost + fees))} |"))
    print("\n".join(text for _, text in sorted(rows, key=lambda r: -r[0][0])))

    sweep = (20, 25, 30, 40, 50)
    print("\n| Per board | " + " | ".join(f"{q}" for q in sweep) + " |\n|---|" + "--:|" * len(sweep))
    for name, d in (("Today", now), ("With the three swaps", swaps(now))):
        print(f"| {name}, JLCPCB assembles | " + " | ".join(cr.money(per_unit(d, q, pricing, parts)) for q in sweep) + " |")
        print(f"| {name}, self-assembled | " + " | ".join(cr.money(per_unit(d, q, pricing, parts, "self")) for q in sweep) + " |")
    print("\n| Self-assembly breaks even at this many minutes per board | 20 boards | 50 boards |\n|---|--:|--:|")
    for wage in (10, 20, 40):
        cells = [f"{(base[q] - own[q]) / wage * 60:.0f}" for q in QTYS]
        print(f"| Labor at ${wage} per hour | {' | '.join(cells)} |")


if __name__ == "__main__":
    main()
