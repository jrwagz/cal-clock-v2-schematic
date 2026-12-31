#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml==6.0.3"]
# ///
"""Estimate what the boards cost at JLCPCB, and what a change does to that cost.

Usage:
  uv run scripts/cost_report.py                    all order sizes up to 100 boards, against the merge base with origin/main
  uv run scripts/cost_report.py --qty 5 20 50 --base HEAD^1
  uv run scripts/cost_report.py --add-parts        read prices for new parts only, into cost/parts.yaml
  uv run scripts/cost_report.py --refresh-parts    read every part price again

Writes build/cost/comment.md (the short PR comment), cost.html (the breakdown page, from
cost/page.html), cost.json, cost.csv and release.md (what an order costs at every quantity,
with the best coupon, for the release notes). Reads the board, the schematics, BOM.md,
cost/pricing.yaml, cost/parts.yaml, cost/coupons.yaml and cost/quote.yaml. Both sides of a
delta use today's price files, so it shows the design change; a change of the price files
is a separate line. Report only: findings do not change the exit code. Exits 1 if it cannot
make a number, for example for a part without a price. Needs no KiCad.
See cost/README.md for how to refresh prices and read the result.
"""

import argparse
import csv
import datetime
import json
import re
import subprocess
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace

import yaml

from check import ROOT
from fab_outputs import BY_HAND, bom_md
from sexpr import kids, props, sexpr

PRICING = ROOT / "cost" / "pricing.yaml"
PARTS = ROOT / "cost" / "parts.yaml"
COUPONS = ROOT / "cost" / "coupons.yaml"
QUOTE = ROOT / "cost" / "quote.yaml"
PAGE = ROOT / "cost" / "page.html"
OUT = ROOT / "build" / "cost"
LCSC_API = "https://wmsc.lcsc.com/ftps/wm/product/detail?productCode="
# KiCad's name for a finish: the name in cost/pricing.yaml
FINISH = {"HAL SnPb": "HASL", "HAL lead-free": "LeadFree HASL"}
PARTS_API = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList/v2"
CLASSES = {"base": "Basic", "expand": "Extended"}
BUCKETS = ("pcb", "pcba", "landed")
# What the page shows: the PCBA bucket is split in two.
GROUPS = {"pcb": "Bare boards", "pcba_assembly": "Assembly labor and fees", "pcba_parts": "Parts", "landed": "Shipping and duty"}
OPTIONS = {"pcba": "JLCPCB assembles", "self": "Self-assembled"}
HEADLINE_QTY = 20


@dataclass(frozen=True)
class Design:
    layers: int
    width: float
    height: float
    thickness: float
    finish: str
    mask: str
    silk: str
    bom: dict  # {ref: LCSC number} for fitted parts, from BOM.md
    smt: dict  # {ref: SMT joints}
    tht: dict  # {ref: through-hole joints}

    def assembled(self):
        return {r: c for r, c in self.bom.items() if r not in BY_HAND}


@dataclass(frozen=True)
class Item:
    bucket: str
    key: str  # the same on both sides of a delta
    name: str
    cost: float
    note: str
    source: str
    date: str


# --- Reading the design ---------------------------------------------------


def reader(ref):
    """(read(path), schematic file names) for a git ref, or for the files on disk if ref is None."""
    if ref is None:
        return (lambda p: (ROOT / p).read_text()), sorted(p.name for p in ROOT.glob("*.kicad_sch"))
    git = lambda *a: subprocess.run(["git", "-C", ROOT, *a], check=True, capture_output=True, text=True).stdout
    names = git("ls-tree", "--name-only", ref).splitlines()
    return (lambda p: git("show", f"{ref}:{p}")), [n for n in names if n.endswith(".kicad_sch")]


def outline(board):
    """Width and height of the board edge. JLCPCB charges for this rectangle."""
    xs, ys = [], []
    for g in board:
        if not (isinstance(g, list) and g[0].startswith("gr_") and kids(g, "layer") and kids(g, "layer")[0][1] == "Edge.Cuts"):
            continue
        if g[0] not in ("gr_line", "gr_rect", "gr_arc"):  # an arc that bulges past its three points is a little short
            raise SystemExit(f"Board outline: {g[0]} is not supported, add it to outline()")
        for name in ("start", "mid", "end"):
            for p in kids(g, name):
                xs.append(float(p[1]))
                ys.append(float(p[2]))
    if not xs:
        raise SystemExit("Board outline: nothing on Edge.Cuts")
    return round(max(xs) - min(xs), 2), round(max(ys) - min(ys), 2)


def joints(footprint):
    """(SMT joints, hand-soldered joints). JLCPCB's quote counted the shell legs of an SMT part (J1) as
    SMT joints. Vias inside an SMT pad are not joints."""
    pads = [p for p in kids(footprint, "pad") if p[1]]
    smd = [p[1] for p in pads if p[2] == "smd"]
    legs = sum(p[2] == "thru_hole" and p[1] not in smd for p in pads)
    return (len(smd) + legs, 0) if smd else (0, legs)


def load(ref=None):
    """(Design, findings where BOM.md and the schematic disagree)."""
    read, sheets = reader(ref)
    board = sexpr(read("calclock.kicad_pcb"))
    stack = kids(kids(board, "setup")[0], "stackup")[0]
    colour = lambda name: next(kids(l, "color")[0][1] for l in kids(stack, "layer") if l[1] == name)
    finish = kids(stack, "copper_finish")[0][1]
    finish = FINISH.get(finish, finish)
    bom = bom_md(read("BOM.md"))
    pads = {props(f)["Reference"]: joints(f) for f in kids(board, "footprint")}
    if missing := sorted(set(bom) - set(pads)):
        raise SystemExit(f"In BOM.md but not on the board: {missing}")
    width, height = outline(board)
    design = Design(
        layers=sum(l[1].endswith(".Cu") for l in kids(stack, "layer")),
        width=width, height=height,
        thickness=float(kids(kids(board, "general")[0], "thickness")[0][1]),
        finish=finish, mask=colour("F.Mask"), silk=colour("F.SilkS"),
        bom=bom, smt={r: pads[r][0] for r in bom}, tht={r: pads[r][1] for r in bom},
    )  # fmt: skip
    drawn = {}
    for name in sheets:
        for s in kids(sexpr(read(name)), "symbol"):
            p = props(s)
            if kids(s, "dnp")[0][1] == "no" and re.fullmatch(r"C\d+", p.get("LCSC", "")):
                drawn[p["Reference"]] = p["LCSC"]
    return design, [
        f"BOM.md and the schematic disagree on {r}: {bom.get(r, 'not fitted')} against {drawn.get(r, 'not fitted')}. The cost uses BOM.md."
        for r in sorted(bom.keys() | drawn.keys())
        if bom.get(r) != drawn.get(r)
    ]


def bom_classes(text):
    """{LCSC number: Basic or Extended} as BOM.md states it."""
    rows = [[c.strip() for c in l.split("|")] for l in text.splitlines() if re.match(r"\| \d+ \|", l)]
    return {r[5]: r[7].split()[0] for r in rows}


# --- Prices ---------------------------------------------------------------


def _unreadable(lcsc, e):
    return SystemExit(f"JLCPCB or LCSC gave no price for {lcsc}: {e!r}. cost/parts.yaml is unchanged. "
                      "For error 429 wait an hour; otherwise see cost/README.md.")  # fmt: skip


def fetch_raw(lcsc):
    """The raw JLCPCB component and LCSC product replies for one LCSC number."""
    body = json.dumps({"keyword": lcsc, "currentPage": 1, "pageSize": 10}).encode()
    headers = {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}
    try:
        with urllib.request.urlopen(urllib.request.Request(PARTS_API, body, headers), timeout=30) as r:
            found = json.load(r)["data"]["componentPageInfo"]["list"] or []
        with urllib.request.urlopen(urllib.request.Request(LCSC_API + lcsc, headers=headers), timeout=30) as r:
            shop = json.load(r)["result"]
    except (OSError, ValueError, KeyError, TypeError) as e:  # offline, blocked, or the site changed
        raise _unreadable(lcsc, e)  # fmt: skip
    part = next((p for p in found if p["componentCode"] == lcsc), None)
    if not part or not part["componentPrices"]:
        raise SystemExit(f"JLCPCB lists no price for {lcsc}")
    return part, shop


def shape(part, shop):
    """What cost_report.py stores for a part, from raw JLCPCB and LCSC replies."""
    kind = "Preferred Extended" if part["preferredComponentFlag"] else CLASSES[part["componentLibraryType"]]
    return {
        "mpn": part["componentModelEn"],
        "package": part["componentSpecificationEn"],
        "class": kind,
        "stock": part["stockCount"],
        "min": part["leastPatchNumber"] or 0,
        "loss": part["lossNumber"] or 0,
        # 2 is "PCBA Type: Standard Only" on the part's page, 0 is "Economic and Standard" (read Dec 23, 2026).
        **({"standard_only": True} if part["componentProductType"] == 2 else {}),
        "prices": {p["startNumber"]: p["productPrice"] for p in sorted(part["componentPrices"], key=lambda p: p["startNumber"])},
        "lcsc": {
            "min": shop["minBuyNumber"], "step": shop["split"], "stock": shop["stockNumber"], "grams": shop["weight"],
            "prices": {p["ladder"]: p["usdPrice"] for p in shop["productPriceList"]},
        },  # fmt: skip
    }


def fetch_part(lcsc):
    """JLCPCB's assembly price and LCSC's retail price of one part."""
    part, shop = fetch_raw(lcsc)
    try:
        return shape(part, shop)
    except (KeyError, ValueError, TypeError) as e:  # the site changed
        raise _unreadable(lcsc, e)  # fmt: skip


def refresh_parts(only_new):
    """Write cost/parts.yaml. New parts keep the older date of the rest, so the age warning errs early."""
    old = yaml.safe_load(PARTS.read_text()) if only_new else {"read": datetime.date.today(), "parts": {}}
    numbers = sorted(set(bom_md().values()), key=lambda c: int(c[1:]))
    todo = [c for c in numbers if "lcsc" not in old["parts"].get(c, {})]
    with ThreadPoolExecutor(2) as pool:  # few at a time: the site answers 429 to too many
        got = old["parts"] | dict(zip(todo, pool.map(fetch_part, todo)))
    parts = {c: got[c] for c in numbers}
    head = (
        "# Written by `uv run scripts/cost_report.py --refresh-parts` or `--add-parts`.\n"
        "# prices: {from this quantity: US dollars each}. min: fewest that JLCPCB charges for.\n"
        "# loss: extra pieces it charges for placement losses.\n"
        "# standard_only: JLCPCB does not place this part in Economic assembly.\n"
        "# mpn, package: JLCPCB's own names. fab_outputs.py puts them in bom.csv.\n"
        "# lcsc: the same part bought at lcsc.com. step: sold in multiples of this.\n"
    )
    data = {"read": old["read"], "source": PARTS_API, "parts": parts}
    PARTS.write_text(head + yaml.safe_dump(data, sort_keys=False, default_flow_style=None, width=200))
    print(f"Read {len(todo)} part prices, {len(parts)} in {PARTS.relative_to(ROOT)}")


def look_up(table, key, what):
    if key not in table:
        raise SystemExit(f"cost/pricing.yaml has no price for {what} {key!r}. It has {sorted(table, key=str)}. See cost/README.md.")
    return table[key]


def bare(fees, layers, width, height, qty, finish, mask):
    """[(key, name, cost, note)] for the bare boards, without the fixed extras."""
    rate = look_up(fees["layers"], layers, "layer count")
    # 2-layer batch pricing starts at 50 boards; the price holds at 75 and 100.
    rate = {**rate, **(rate.get("batch", {}) if qty >= 50 else {})}
    coat = look_up(fees["finish"], finish, "finish")
    tint = look_up(look_up(fees["mask"], mask, "mask colour"), layers, f"{mask} mask with layer count")
    area = width * height * qty / 1e6
    engineering, boards, note = rate["engineering"], rate["board_per_m2"] * area, f"{layers} layers"
    deal = fees["special"]
    special_qtys = {q for by_qty in deal["layers"].values() for q in by_qty}
    if qty in special_qtys and max(width, height) <= deal["max_mm"]:
        engineering = look_up(deal["layers"].get(layers, {}), qty, f"special price for {qty} boards with {layers} layers")
        boards, note = 0, f"{layers} layers, special price for {qty} boards, which are included"
    film = rate.get("film_per_board_m2", 0) * width * height / 1e6
    return [
        ("engineering", "Engineering fee", engineering, note),
        ("board", "Boards", boards, f"{width:g} x {height:g} mm, {area:.3f} m2 in total, {layers} layers"),
        ("finish", "Surface finish", coat["base"] + coat["per_m2"] * area, finish),
        ("mask", "Solder mask colour", tint, mask),
        ("test", "Electrical test", rate.get("test", 0) + rate.get("test_per_m2", 0) * area, "included" if not rate.get("test") else ""),
        ("film", "Film", film, "included" if not rate.get("film_per_board_m2") else ""),
    ]  # fmt: skip


def can_price(d, qty, pricing):
    """True if cost/pricing.yaml can price this design at qty boards."""
    limits = pricing["quantity"]
    if qty not in limits["order_sizes"]:
        return False
    pcb = pricing["pcb"]
    if d.layers not in pcb["layers"]:
        return True  # estimate() stops with its present message for an unknown layer count
    if qty > pcb["layers"][d.layers]["max_qty"]:
        return False
    special = pcb["special"]
    special_qtys = {q for by_qty in special["layers"].values() for q in by_qty}
    if qty in special_qtys and max(d.width, d.height) <= special["max_mm"] and qty not in special["layers"].get(d.layers, {}):
        # The board without edge rails: self-assembled boards have none, and one missing price
        # is enough to leave the quantity out.
        return False
    return True


def standard_only(d, parts):
    """Fitted parts that keep the order out of Economic assembly, whatever the board is."""
    return sorted(r for r, c in d.assembled().items() if parts["parts"][c].get("standard_only"))


def tier(d, qty, pricing, parts):
    if standard_only(d, parts):
        return "standard"
    for row in pricing["economic_boards"]:
        if (d.layers, d.thickness) == (row["layers"], row["thickness"]) and d.mask in row["masks"] and d.finish in row["finishes"]:
            return "economic" if qty <= row["max_qty"] else "standard"
    return "standard"


def buy(part, need):
    """(pieces charged, price each)"""
    n = max(need + part["loss"], part["min"])
    return n, step_price(part["prices"], n)


def buy_retail(shop, need):
    """(pieces to order at LCSC, price each)"""
    n = max(-(-need // shop["step"]) * shop["step"], shop["min"])
    return n, step_price(shop["prices"], n)


def step_price(prices, n):
    steps = [s for s in prices if s <= n]
    return prices[max(steps) if steps else min(prices)]


def in_order(refs):
    return sorted(refs, key=lambda x: (re.sub(r"\d", "", x), int(re.sub(r"\D", "", x))))


def by_part(bom):
    out = {}
    for ref, lcsc in bom.items():
        out.setdefault(lcsc, []).append(ref)
    return {c: in_order(r) for c, r in out.items()}


def estimate(d, qty, pricing, parts, force_tier=None, build=None, option="pcba"):
    """All cost lines for qty boards, of which build (default: all) get assembled, by JLCPCB or by the owner."""
    limits = pricing["quantity"]
    if qty not in limits["order_sizes"]:
        raise SystemExit(f"Quantity {qty}: cost/pricing.yaml covers {', '.join(map(str, limits['order_sizes']))} boards")
    build = build or qty
    if d.thickness != pricing["pcb"]["thickness_mm"]:
        raise SystemExit(f"cost/pricing.yaml has no price for a {d.thickness} mm board")
    items = []

    def add(bucket, key, name, cost, note="", source=None):
        where = pricing["sources"][source] if source else {"url": PARTS_API, "read": parts["read"]}
        items.append(Item(bucket, key, name, round(cost, 2), note, where["url"], str(where["read"])))

    level = force_tier or tier(d, qty, pricing, parts)
    # JLCPCB adds the rails for its own assembly line. Boards for self-assembly have none.
    rails = pricing["pcba"][level].get("rails_mm", 0) if option == "pcba" else 0
    # They go along the two longer edges, so the shorter dimension grows.
    width, height = (d.width, d.height + rails) if d.width > d.height else (d.width + rails, d.height)
    pcb, src = pricing["pcb"], pricing["pcb"]["source"]
    for key, name, cost, note in bare(pcb, d.layers, width, height, qty, d.finish, d.mask):
        add("pcb", key, name, cost, note, src)
    add("pcb", "silk", "Silkscreen colour", look_up(pcb["silkscreen"], d.silk, "silkscreen colour"), d.silk, src)
    if d.layers > 2:
        add("pcb", "stackup", "Controlled stackup", pcb["impedance_stackup"], "7628 prepreg", src)
    note = f"single boards; {rails} mm of edge rails with fiducials, in the size above" if rails else "single boards, no rails"
    add("pcb", "panel", "Panel, routing and tooling", 0, note, src)
    add("pcb", "serial", "Serial number and QR code", pcb["serial_qr"]["price"], "issue #14", pcb["serial_qr"]["source"])
    confirm = pcb["confirm_production_file"]
    add("pcb", "confirm-file", "Confirm production file", confirm["price"], "", confirm["source"])

    land = pricing["landed"]
    w = land["weight"]
    grams = w["bare_fixed"] + w["bare_per_m2"] * width * height * qty / 1e6
    if option == "self":
        kit = pricing["self_assembly"]
        add("pcba", "stencil", "Solder paste stencil", kit["stencil"]["price"], "one, no frame", kit["source"])
        grams += kit["stencil"]["grams"]
        for lcsc, refs in by_part(d.bom).items():
            part = parts["parts"][lcsc]
            n, each = buy_retail(part["lcsc"], len(refs) * build)
            grams += n * part["lcsc"]["grams"]
            note = f"{lcsc} {part['mpn']}, {n} x ${each:.4f}" + (f", {len(refs) * build} needed" if n > len(refs) * build else "")
            add("pcba", f"part {lcsc}", f"Part: {', '.join(refs)}", n * each, note)
            items[-1] = replace(items[-1], source=LCSC_API + lcsc)
        return items + landed(items, grams, "boards, stencil and parts", pricing)

    fees = pricing["pcba"]
    rate, fitted, joint = fees[level], by_part(d.assembled()), fees["joints"]
    src = rate.get("source", fees["source"])
    add("pcba", "setup", "Setup", rate["setup"], f"{level.title()}, one side", src)
    add("pcba", "stencil", "Stencil", rate["stencil"], level.title(), src)
    smt, tht = (sum(j[r] for r in d.assembled()) for j in (d.smt, d.tht))
    smt_order = rate.get("smt_order", 0)
    smt_source = rate.get("smt_order_source", joint["source"]) if smt_order else joint["source"]
    add("pcba", "smt", "SMT placement", smt_order + smt * build * joint["smt_joint"],
        f"{smt} joints per board" + (f", plus ${smt_order} per order" if smt_order else ""), smt_source)
    if tht:
        cost = joint["hand_solder_order"] + tht * build * joint["hand_joint"]
        add("pcba", "tht", "Through-hole soldering", cost, f"{tht} joints per board, plus ${joint['hand_solder_order']} per order", joint["source"])
    if baking := fees.get("baking"):
        needs = in_order(r for r, c in d.assembled().items() if c in baking["parts"])
        if needs:
            add("pcba", "baking", "Baking", baking["price"], ", ".join(needs), baking["source"])
    if (xray := fees.get("xray")) and (needs := in_order(r for r, c in d.assembled().items() if c in xray["parts"])):
        n = len(needs) * build
        each = xray["prices"][max(q for q in xray["prices"] if q <= n)]
        add("pcba", "xray", "X-ray inspection", n * each, f"{', '.join(needs)}, {n} x ${each:.2f}", xray["source"])
    add("pcba", "confirm-placement", "Confirm parts placement", fees["confirm_placement"], "", fees["source"])
    if "packing" in rate:
        cost = rate["packing"] + rate["packing_per_cm2"] * width * height / 100 * build
        add("pcba", "packing", "Packing", cost, "", src)
    for lcsc, refs in fitted.items():
        part, name = parts["parts"][lcsc], ", ".join(refs)
        pays = any(d.smt[r] for r in refs) and (level == "standard" or part["class"] == "Extended")
        if pays:
            add("pcba", f"feeder {lcsc}", f"Feeder: {name}", rate["feeder"], f"{lcsc}, {part['class']}", src)
    for lcsc, refs in by_part(d.bom).items():
        part, by_hand = parts["parts"][lcsc], set(refs) <= BY_HAND
        n, each = buy(part, len(refs) * build)
        note = f"{lcsc} {part['mpn']}, {part['class']}, {n} x ${each:.4f}"
        kind = "Hand-solder part, not assembled" if by_hand else "Part"
        add("pcba", f"part {lcsc}", f"{kind}: {', '.join(refs)}", n * each, note)

    grams += (w["assembled_each"] + w["assembled_per_m2"] * width * height / 1e6) * build
    if (small := w.get("assembled_small")) and build < small["below"]:
        grams += small["grams"]
    return items + landed(items, grams, "boards, assembly and parts", pricing)


def landed(items, grams, what, pricing):
    """The shipping and duty lines for these goods in one box."""
    land = pricing["landed"]
    rate = lambda i: land["duty"]["stencil_rate" if i.name == "Solder paste stencil" else "rate"]
    duty = sum(i.cost * rate(i) for i in items)
    steps = [s for s in land["shipping"]["up_to_g"] if s >= grams]
    if not steps:
        raise SystemExit(f"cost/pricing.yaml has no shipping price for {grams:.0f} g")
    ship = land["shipping"]["up_to_g"][min(steps)]
    src, tax = (pricing["sources"][land[k]["source"]] for k in ("shipping", "duty"))
    note = f"{land['duty']['rate']:.0%} of {what}" + (f", {land['duty']['stencil_rate']:.0%} of the stencil" if "stencil" in what else "")
    return [
        Item("landed", "shipping", "Shipping", ship, f"one box, about {grams / 1000:.1f} kg, UPS Express Saver DDP", src["url"], str(src["read"])),
        Item("landed", "duty", "US import duty", round(duty, 2), note, tax["url"], str(tax["read"])),
    ]


def group(i):
    return i.bucket if i.bucket != "pcba" else "pcba_parts" if i.key.startswith("part ") else "pcba_assembly"


def subtotal(items, bucket=None):
    """Total of a bucket, of a group, or of everything."""
    return sum(i.cost for i in items if bucket in (None, i.bucket, group(i)))


def references(d, qty, pricing, parts):
    """[(what, change to the order total before shipping and duty)]"""
    now = tier(d, qty, pricing, parts)
    goods = lambda design, level=now, n=qty: subtotal([i for i in estimate(design, qty, pricing, parts, level, n) if i.bucket != "landed"])
    here, out, least = goods(d), [], pricing["quantity"]
    if qty == least["smallest"]:
        out.append((f"Assemble only {least['assembled_at_least']} of the {qty} boards, the smallest order", goods(d, n=least["assembled_at_least"]) - here))
    if d.finish != "HASL":
        out.append((f"HASL (with lead) in place of {d.finish}", goods(replace(d, finish="HASL")) - here))
    if d.mask != "Green":
        level = tier(green := replace(d, mask="Green"), qty, pricing, parts)
        out.append((f"Green mask in place of {d.mask}" + (f", with {level.title()} assembly" if level != now else ""), goods(green, level) - here))
    fees = pricing["pcba"]
    for ref in sorted(BY_HAND & set(d.bom)):
        out.append((f"JLCPCB solders {ref} (on the back)", (d.smt[ref] + d.tht[ref]) * qty * fees["joints"]["hand_joint"]))
    return out


# --- Findings and the report ----------------------------------------------


def findings(d, qtys, pricing, parts, classes):
    out, today = [], datetime.date.today()
    old = [f"{n} ({s['read']})" for n, s in pricing["sources"].items() if (today - s["read"]).days > pricing["stale_days"]]
    if (today - parts["read"]).days > pricing["stale_days"]:
        old.append(f"part prices ({parts['read']})")
    if old:
        out.append(f"Prices older than {pricing['stale_days']} days: {', '.join(old)}. Refresh them: see `cost/README.md`.")
    standard = [str(q) for q in qtys if tier(d, q, pricing, parts) == "standard"]
    if only := standard_only(d, parts):
        out.append(f"JLCPCB assembly is priced as Standard: JLCPCB places {', '.join(only)} in Standard assembly only, with any mask, finish or layer count.")
    elif standard:
        out.append(
            f"JLCPCB assembly is priced as Standard at {', '.join(standard)} boards: JLCPCB's Economic table does not list "
            f"{d.layers}-layer, {d.mask.lower()} mask, {d.finish}. The price includes the edge rails and fiducials that JLCPCB adds."
        )
    for lcsc, refs in by_part(d.bom).items():
        part = parts["parts"][lcsc]
        if classes[lcsc] not in part["class"]:
            out.append(f"{', '.join(refs)} ({lcsc}): BOM.md says {classes[lcsc]}, JLCPCB says {part['class']}.")
        short = [(q, n) for q in qtys if (n := buy(part, len(refs) * q)[0]) > part["stock"]]
        if short:
            q, n = min(short)
            out.append(f"JLCPCB assembles: {', '.join(refs)} ({lcsc}): JLCPCB had {part['stock']} in stock on {parts['read']}, but {q} boards need {n}.")
        shop = part["lcsc"]
        short = [(q, n) for q in qtys if (n := buy_retail(shop, len(refs) * q)[0]) > shop["stock"]]
        if short:
            q, n = min(short)
            out.append(f"Self-assembled: {', '.join(refs)} ({lcsc}): LCSC had {shop['stock']} in stock on {parts['read']}, but {q} boards need {n}.")
    return out


def facts(d, parts):
    fitted = by_part(d.bom)
    return {
        "Extended part numbers": sum("Extended" in parts["parts"][c]["class"] for c in fitted),
        "Part numbers": len(fitted),
        "Layers": d.layers,
        "Board (mm)": f"{d.width:g} x {d.height:g}",
        "Finish": d.finish,
        "Mask": d.mask,
        "SMT joints per board": sum(d.smt[r] for r in d.assembled()),
        "Through-hole joints per board": sum(d.tht[r] for r in d.assembled()),
    }


def delta(new, old):
    """[(Item, change)] for every line; a line only in old comes back with cost 0."""
    was = {i.key: i for i in old}
    rows = [(i, round(i.cost - (was[i.key].cost if i.key in was else 0), 2)) for i in new]
    now = {i.key for i in new}
    return rows + [(replace(i, cost=0, note="removed"), -i.cost) for i in old if i.key not in now]


def money(x, sign=False):
    x = 0 if abs(x) < 0.005 else x
    return f"{'-' if x < 0 else '+' if sign and x else ''}${abs(x):,.2f}"


def drivers(d, base, rows, levels, duty):
    """[(cause, change to the whole order)], largest first. A part swap is one cause: both parts, their
    feeders and the duty on them. rows is from delta(); levels is the assembly type of (d, base)."""
    changed = {r for r in d.bom | base.bom if d.bom.get(r) != base.bom.get(r)}
    swaps = []  # sets of changed refs that share a part number, before or after
    for code in {*d.bom.values(), *base.bom.values()}:
        if refs := {r for r in changed if code in (d.bom.get(r), base.bom.get(r))}:
            swaps = [g for g in swaps if not g & refs] + [refs.union(*(g for g in swaps if g & refs))]

    def cause(i):
        if i.key.startswith(("part ", "feeder ")):
            code = i.key.split()[1]
            for g in swaps:
                if any(code in (d.bom.get(r), base.bom.get(r)) for r in g):
                    names = ", ".join(in_order(g))
                    return f"new {names}" if not g & base.bom.keys() else f"{names} removed" if not g & d.bom.keys() else f"{names} swap"
        if i.key == "shipping":
            return "shipping"
        if i.bucket == "pcba":
            return "assembly fees" if levels[0] == levels[1] else f"{levels[1].title()} to {levels[0].title()} assembly"
        if i.key in ("finish", "mask") and getattr(d, i.key) != getattr(base, i.key):
            return f"{i.key} {getattr(base, i.key)} to {getattr(d, i.key)}"
        if d.layers != base.layers:
            return f"{base.layers} to {d.layers} layers"
        return "board size" if (d.width, d.height) != (base.width, base.height) else "board fees"

    out = {}
    for i, x in rows:
        if x and i.key != "duty":
            out[cause(i)] = out.get(cause(i), 0) + x * (1 if i.key == "shipping" else 1 + duty)
    return sorted(((k, round(x, 2)) for k, x in out.items() if abs(x) >= 0.005), key=lambda c: -abs(c[1]))


def compare(new, old, qtys, pricing, parts, then=None):
    """Both designs at today's prices, for each quantity and option. then: the base branch's (pricing, parts);
    with it, "prices" is what today's price files add to the unchanged old design."""
    runs = {}
    for q in qtys:
        runs[q] = {}
        levels = [tier(d, q, pricing, parts) for d in (new, old)]
        for o in OPTIONS:
            items, was = (estimate(d, q, pricing, parts, option=o) for d in (new, old))
            runs[q][o] = {
                "items": items, "old": was,
                "why": drivers(new, old, delta(items, was), levels, pricing["landed"]["duty"]["rate"]),
                "prices": round(subtotal(was) - subtotal(estimate(old, q, *then, option=o)), 2) if then else 0,
            }  # fmt: skip
    return runs


def markdown(same, runs, notes):
    """The PR comment: what a board costs, what this change does to it, and why. The rest is on the page."""
    q = HEADLINE_QTY if HEADLINE_QTY in runs else max(runs)
    each = lambda n, o, side="items": subtotal(runs[n][o][side]) / n
    change = lambda n, o: money(each(n, o) - each(n, o, "old"), True)
    title = "no design change" if same else f"{change(q, 'pcba')} per board at {q}"
    lines = [f"### Fabrication cost: {title}", "", "| Boards | " + " | ".join(OPTIONS.values()) + " |", "|--:|" + "--:|" * len(OPTIONS)]
    for n in runs:
        cells = [money(each(n, o)) + ("" if same else f" ({change(n, o)})") for o in OPTIONS]
        cells = [f"**{c}**" if (n, o) == (q, "pcba") else c for o, c in zip(OPTIONS, cells)]
        lines.append(f"| {n} | " + " | ".join(cells) + " |")
    lines.append("")
    why = [(k, x / q) for k, x in runs[q]["pcba"]["why"] if abs(x / q) >= 0.005]
    if why:
        rest = why[3:]
        text = [f"{k} {money(x, True)}" for k, x in why[:3]]
        if rest:
            text.append(f"{len(rest)} smaller change{'s' * (len(rest) > 1)} {money(sum(x for _, x in rest), True)}")
        lines += [f"**Why:** {', '.join(text)}", ""]
    if any(abs(r[o]["prices"] / n) >= 0.005 for n, r in runs.items() for o in OPTIONS):
        one, two = (money(runs[q][o]["prices"] / q, True) for o in OPTIONS)
        lines += [f"**Price updates:** {one} per board at {q} (self-assembled {two}), not counted as a change above.", ""]
    if notes:
        lines += ["**Check these**", "", *(f"- {n}" for n in notes), ""]
    return "\n".join(lines)


# --- Release summary ------------------------------------------------------


def best_coupon(coupons, pcb, pcba, day):
    """(coupon, saving): the confirmed coupon with the largest saving, or (None, 0).
    On equal savings, one that needs no app wins, then the first in the file."""
    best, saving = None, 0
    for c in coupons.get("coupons", []):
        if not c.get("confirmed"):
            continue
        until = c.get("until")
        if until is not None and until < day:
            continue
        covered = pcb if c["covers"] == "pcb" else pcba
        if covered < c["minimum"]:
            continue
        save = min(c["saves"], covered)
        if best is None or save > saving or (save == saving and best["app"] and not c["app"]):
            best, saving = c, save
    return best, saving


def _date_text(day):
    return day.isoformat() if isinstance(day, datetime.date) else str(day)


def _dollars(x):
    x = round(x, 2)
    return f"${x:,.0f}" if x == int(x) else f"${x:,.2f}"


def _coupon_text(c):
    app = ", only in the JLCONE app" if c["app"] else ""
    return f"{c['name']} ({_dollars(c['saves'])} from {_dollars(c['minimum'])}{app})"


def release_summary(runs, quote, coupons, version, day):
    """The Markdown for the release notes: what an order costs at each quantity, with the best coupon."""
    table, quoted_q, estimated_q, used = [], [], [], []
    boards_quote = (quote.get("boards") or {}) if quote.get("version") == version else {}
    baking = quote.get("baking") or 0
    for q in sorted(runs):
        items = runs[q]["pcba"]["items"]
        if q in boards_quote:
            pcb, pcba = boards_quote[q]["pcb"], boards_quote[q]["pcba"]
            quoted_q.append(q)
            estimate = False
        else:
            pcb = subtotal(items, "pcb")
            pcba = sum(i.cost for i in items if i.bucket == "pcba" and not i.name.startswith("Hand-solder part") and i.name != "Baking")
            estimated_q.append(q)
            estimate = True
        goods = pcb + pcba + baking
        coupon, saving = best_coupon(coupons, pcb, pcba, day)
        if coupon and all(c["name"] != coupon["name"] for c in used):
            used.append(coupon)
        landed = subtotal(items, "landed")
        total = goods - saving + landed
        table.append(
            f"| {q} | {money(goods)}{' (estimate)' if estimate else ''} | "
            f"{money(-saving) if coupon else 'none'} | {money(landed)} | {money(total)} | {money(total / q)} |"
        )
    notes = []
    if estimated_q:
        qtys = ", ".join(str(q) for q in estimated_q)
        notes.append(f"- **No test order at JLCPCB with the files of this version for {qtys} boards:** the price is our estimate.")
    if quoted_q:
        notes.append(f"- Boards and assembly: JLCPCB's order page on {_date_text(quote['read'])}, with the files of this version.")
    if baking:
        notes.append(f"- The price includes {_dollars(baking)} for baking D2, which JLCPCB adds when the order is saved to the cart.")
    read = coupons["read"]
    stale = (day - read).days > coupons["stale_days"]
    older = f" **Older than {coupons['stale_days']} days: read them again.**" if stale else ""
    if used:
        listed = "; ".join(_coupon_text(c) for c in used)
        notes.append(f"- Coupon: {listed}. One coupon per order; claim it just before the order. Coupons read on {_date_text(read)}.{older}")
    else:
        notes.append(f"- Coupon: none that fits. Coupons read on {_date_text(read)}.{older}")
    app = coupons.get("app_discount")
    if app and (app.get("until") is None or app["until"] >= day):
        until = f", until {_date_text(app['until'])}" if app.get("until") is not None else ""
        notes.append(
            f"- An order in the JLCONE app takes off another {_dollars(app['least'])} to {_dollars(app['most'])}, "
            f"by chance{until}. Not counted above."
        )
    notes.append("- Not included: J4 (hand-soldered, bought apart), sales tax and card fees. Duty is on the price before the coupon.")
    lines = [
        "## What an order costs",
        "",
        "| Boards | Boards and assembly | Best coupon | Shipping and duty, estimate | Total | Per board |",
        "|--:|--:|--:|--:|--:|--:|",
        *table,
        "",
        *notes,
    ]
    return "\n".join(lines) + "\n"


def assumptions(pricing, parts):
    fees = min(s["read"] for s in pricing["sources"].values())
    return [
        f"Prices come from the files in cost/, not from a live quote: fees read on {fees}, parts on {parts['read']}. Both sides of a change use the same prices.",
        "One version of the script prices both sides, so a change to its formulas does not show as a change.",
        "Boards, assembly fees and weight were checked against JLCPCB's order page on Dec 28, 2026, at all nine "
        "quantities from 5 to 100 boards with our own files: see cost/README.md. Duty was never seen on a real order.",
        "5 and 10 boards get JLCPCB's special board price up to 100 x 100 mm, where the layer count has one. "
        "In its assembly option the edge rails count too: they add 10 mm to the shorter side of the board.",
        "Reordering the same design saves only the stencil, and only if the stencil storage was bought with the first order.",
        "Extended is JLCPCB's class today. Economic charges a feeder fee for Extended SMT parts only, Standard for every SMT part number.",
        "One-sided assembly. DNP parts are left out. J4 is bought but soldered by hand in both options; that labor is not priced.",
        "One shipment, with the weight that JLCPCB quoted. The quote page asks for a country only, so shipping is the US price for every state.",
        "Self-assembled leaves out your time, solder paste and spoiled boards. It buys the parts at LCSC in its minimum quantities, without other spares, "
        "and ships them in one box with the boards. LCSC does not collect duty itself, so its parts carry JLCPCB's rate here.",
        "No sales tax, card fees or PCBWay price. Coupons count only in release.md.",
    ]


def self_check(pricing):
    for q in pricing["pcb"]["quotes"]:
        got = sum(row[2] for row in bare(pricing["pcb"], q["layers"], q["w"], q["h"], q["qty"], q["finish"], q["mask"]))
        if abs(got / q["total"] - 1) > 0.01:
            raise SystemExit(f"cost/pricing.yaml: the formulas give ${got:.2f} for the quote {q}")
    part = lambda kind: {"mpn": "X", "class": kind, "stock": 9999, "min": 0, "loss": 5, "prices": {1: 2.0, 50: 1.0},
                         "lcsc": {"min": 20, "step": 20, "stock": 9999, "grams": 1, "prices": {20: 2.0, 40: 1.0}}}  # fmt: skip
    parts = {"read": datetime.date(2026, 1, 1), "parts": {"C1": part("Basic"), "C2": part("Extended")}}
    a = Design(4, 75.5, 75.5, 1.6, "ENIG", "Black", "White", {"R1": "C1"}, {"R1": 2, "U1": 8}, {"R1": 0, "U1": 0})
    move = lambda b, bucket: subtotal(estimate(b, 20, pricing, parts), bucket) - subtotal(estimate(a, 20, pricing, parts), bucket)
    assert buy(part("Basic"), 45) == (50, 1.0) and buy(part("Basic"), 44) == (49, 2.0)
    assert [buy_retail(part("Basic")["lcsc"], n) for n in (5, 20, 21)] == [(20, 2.0), (20, 2.0), (40, 1.0)]
    own = estimate(a, 20, pricing, parts, option="self")
    railed = estimate(replace(a, width=85.5), 20, pricing, parts, option="self")
    assert subtotal(estimate(a, 20, pricing, parts), "pcb") == subtotal(railed, "pcb") > subtotal(own, "pcb"), "only option 1 has rails"
    first = lambda w, h: estimate(replace(a, width=w, height=h), 5, pricing, parts)[0].cost
    special = pricing["pcb"]["special"]["layers"][4][5]
    assert first(100, 75.5) == first(75.5, 100) == special < first(100, 95), "the rails add to the shorter side, and the special price stops at 100 mm"
    assert abs(subtotal(own, "pcba_parts") - 40) < 0.001 and subtotal(own, "pcba_assembly") == pricing["self_assembly"]["stencil"]["price"]
    six, more = replace(a, layers=6), replace(a, bom={"R1": "C1", "U1": "C2"})
    assert move(six, "pcb") > 0 and abs(move(six, "pcba")) < 0.001, "a layer change must move only the PCB"
    assert abs(move(more, "pcba_parts") - 25 * 2.0) < 0.001 and move(more, "pcba_assembly") > 0, "parts and labor must split"
    assert move(more, "pcba") > 25 * 2.0 and abs(move(more, "pcb")) < 0.001, "a new part must move only the PCBA"
    green = replace(a, mask="Green")
    assert tier(a, 20, pricing, parts) == "standard" and tier(green, 20, pricing, parts) == "economic"
    swap = replace(a, bom={"R1": "C2"})
    run = compare(swap, a, [20], pricing, parts, (pricing, parts))
    total = subtotal(run[20]["pcba"]["items"]) - subtotal(run[20]["pcba"]["old"])
    assert total == 0 and not run[20]["pcba"]["prices"], "C1 and C2 cost the same in Standard assembly"
    dear = {**parts, "parts": {**parts["parts"], "C2": {**part("Extended"), "prices": {1: 9.0}}}}
    run = compare(swap, a, [20], pricing, dear, (pricing, parts))[20]["pcba"]
    total = subtotal(run["items"]) - subtotal(run["old"])
    assert [k for k, _ in run["why"]] == ["R1 swap"] and abs(run["why"][0][1] - total) < 0.02 < total, "a swap is one cause, with its duty"
    assert run["prices"] == 0, "a price of a part that the base does not use is no price update"
    run = compare(swap, swap, [20], pricing, dear, (pricing, parts))
    text = markdown(True, run, [])
    assert run[20]["pcba"]["prices"] > 0 and not run[20]["pcba"]["why"], "a price update must not count as a design change"
    assert "no design change" in text and "Price updates:** +$" in text and " ($" not in text and " (+" not in text
    parts["parts"]["C1"]["standard_only"] = True
    assert tier(green, 20, pricing, parts) == "standard", "one Standard-only part must keep the order in Standard"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--qty", type=int, nargs="+", default=None)
    ap.add_argument("--base", help="git ref to compare with (default: merge base with origin/main)")
    ap.add_argument("--refresh-parts", action="store_true", help="read all part prices from JLCPCB again, then stop")
    ap.add_argument("--add-parts", action="store_true", help="read the prices that cost/parts.yaml does not have, then stop")
    args = ap.parse_args()
    if args.refresh_parts or args.add_parts:
        return refresh_parts(only_new=not args.refresh_parts)
    pricing, parts = yaml.safe_load(PRICING.read_text()), yaml.safe_load(PARTS.read_text())
    if args.qty is None:
        args.qty = pricing["quantity"]["order_sizes"]
    coupons, quote = yaml.safe_load(COUPONS.read_text()), yaml.safe_load(QUOTE.read_text())
    version = (ROOT / "VERSION").read_text().strip()
    self_check(pricing)
    ref = args.base or subprocess.run(
        ["git", "-C", ROOT, "merge-base", "origin/main", "HEAD"], check=True, capture_output=True, text=True
    ).stdout.strip()
    (new, notes), (old, known) = load(), load(ref)
    read = reader(ref)[0]
    then = None
    try:
        then = yaml.safe_load(read("cost/pricing.yaml")), yaml.safe_load(read("cost/parts.yaml"))
        # today's prices win; the base has the price of a part that this change removes
        parts["parts"] = then[1]["parts"] | parts["parts"]
    except (subprocess.CalledProcessError, yaml.YAMLError, KeyError, TypeError):
        then = None
    if missing := sorted((set(new.bom.values()) | set(old.bom.values())) - set(parts["parts"])):
        raise SystemExit(f"No price for {', '.join(missing)}. Run: uv run scripts/cost_report.py --add-parts")
    kept, dropped = [], {}
    for qty in args.qty:
        ok = True
        for design in (new, old):
            if not can_price(design, qty, pricing):
                ok = False
                qs = dropped.setdefault(design.layers, [])
                if qty not in qs:
                    qs.append(qty)
        if ok:
            kept.append(qty)
    for layers, qtys in dropped.items():
        notes.append(f"No price for {', '.join(map(str, qtys))} boards with {layers} layers.")
    if not kept:
        raise SystemExit("cost/pricing.yaml has no price for any of the requested quantities")
    args.qty = kept
    notes += findings(new, args.qty, pricing, parts, bom_classes((ROOT / "BOM.md").read_text()))
    try:
        known += findings(old, args.qty, *(then or (pricing, parts)), bom_classes(read("BOM.md")))
        runs = compare(new, old, args.qty, pricing, parts, then)
    except (KeyError, TypeError, AttributeError, SystemExit):  # the base's price files do not fit this script
        then = None
        runs = compare(new, old, args.qty, pricing, parts)
    if not then:
        notes.append("The base branch's price files cannot be read, so a price update does not show here.")
    # The comment has only what this change adds. Old prices make every number doubtful, so they always show.
    about = lambda n: re.sub(r" had \d+ in stock.*", "", n)
    fresh = [n for n in notes if n.startswith("Prices older") or about(n) not in map(about, known)]

    OUT.mkdir(parents=True, exist_ok=True)
    text = markdown(new == old, runs, fresh)
    (OUT / "comment.md").write_text(text)
    rows = [
        {"qty": q, "option": o, "group": group(i), "key": i.key, "line": i.name, "cost": i.cost, "delta": x, "note": i.note, "source": i.source, "date": i.date}
        for q, r in runs.items()
        for o in OPTIONS
        for i, x in delta(r[o]["items"], r[o]["old"])
    ]
    with (OUT / "cost.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader()
        w.writerows(rows)
    sums = lambda q, r: {
        b or "total": {"cost": round(c := subtotal(r["items"], b), 2), "per_unit": round(c / q, 2),
                       "delta": round(x := c - subtotal(r["old"], b), 2), "delta_per_unit": round(x / q, 2)}
        for b in [*BUCKETS, "pcba_assembly", "pcba_parts", None]
    }  # fmt: skip
    data = {
        "currency": "USD", "price_mode": "config", "base": ref, "same": new == old, "findings": notes,
        "options": OPTIONS, "groups": GROUPS, "assumptions": assumptions(pricing, parts),
        "facts": {"base": facts(old, parts), "now": facts(new, parts)},
        "quantities": {q: {"assembly": tier(new, q, pricing, parts), "totals": {o: sums(q, r[o]) for o in OPTIONS},
                           "why": {o: r[o]["why"] for o in OPTIONS}, "price_update": {o: r[o]["prices"] for o in OPTIONS},
                           "reference": references(new, q, pricing, parts)} for q, r in runs.items()},
        "lines": rows,
    }  # fmt: skip
    (OUT / "cost.json").write_text(json.dumps(data, indent=1) + "\n")
    # No "<" in the data, so no text from the design can end the script element.
    (OUT / "cost.html").write_text(PAGE.read_text().replace("/*DATA*/null", json.dumps(data).replace("<", "\\u003c")))
    (OUT / "release.md").write_text(release_summary(runs, quote, coupons, version, datetime.date.today()))
    print(text)
    where = OUT.relative_to(ROOT) if OUT.is_relative_to(ROOT) else OUT
    print(f"Wrote comment.md, cost.html, cost.json, cost.csv and release.md in {where}/", file=sys.stderr)


if __name__ == "__main__":
    main()
