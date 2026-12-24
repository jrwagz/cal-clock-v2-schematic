#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml==6.0.3"]
# ///
"""Estimate what the boards cost at JLCPCB, and what a change does to that cost.

Usage:
  uv run scripts/cost_report.py                    5, 20 and 50 boards, against the merge base with origin/main
  uv run scripts/cost_report.py --qty 5 20 50 --base HEAD^1
  uv run scripts/cost_report.py --add-parts        read prices for new parts only, into cost/parts.yaml
  uv run scripts/cost_report.py --refresh-parts    read every part price again

Writes build/cost/comment.md (the PR comment), cost.json and cost.csv. Reads the
board, the schematics, BOM.md, cost/pricing.yaml and cost/parts.yaml. Both sides of
a delta use today's price files, so it shows the design change and never a price
change. Report only: findings do not change the exit code. Exits 1 if it cannot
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

PRICING = ROOT / "cost" / "pricing.yaml"
PARTS = ROOT / "cost" / "parts.yaml"
OUT = ROOT / "build" / "cost"
LCSC_API = "https://wmsc.lcsc.com/ftps/wm/product/detail?productCode="
# KiCad's name for a finish: the name in cost/pricing.yaml
FINISH = {"HAL SnPb": "HASL", "HAL lead-free": "LeadFree HASL"}
PARTS_API = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList/v2"
CLASSES = {"base": "Basic", "expand": "Extended"}
BUCKETS = {"pcb": "PCB (bare boards)", "pcba": "PCBA (assembly and parts)", "landed": "Shipping and duty"}
# The two halves of the PCBA bucket: summary rows and JSON totals.
PCBA_SPLIT = {"pcba_assembly": "Assembly labor and fees", "pcba_parts": "Parts"}
OPTIONS = {"pcba": "1. JLCPCB assembles", "self": "2. PCB + parts, self-assembled"}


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


def sexpr(text):
    stack = [[]]
    for m in re.finditer(r'"((?:[^"\\]|\\.)*)"|([()])|([^\s()"]+)', text):
        if m[2] == "(":
            stack.append([])
        elif m[2] == ")":
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append(m[3] if m[1] is None else m[1])
    return stack[0][0]


def kids(node, name):
    return [n for n in node if isinstance(n, list) and n and n[0] == name]


def props(node):
    return {p[1]: p[2] for p in kids(node, "property")}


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


def fetch_part(lcsc):
    """JLCPCB's assembly price and LCSC's retail price of one part."""
    body = json.dumps({"keyword": lcsc, "currentPage": 1, "pageSize": 10}).encode()
    headers = {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}
    try:
        with urllib.request.urlopen(urllib.request.Request(PARTS_API, body, headers), timeout=30) as r:
            found = json.load(r)["data"]["componentPageInfo"]["list"] or []
        with urllib.request.urlopen(urllib.request.Request(LCSC_API + lcsc, headers=headers), timeout=30) as r:
            shop = json.load(r)["result"]
            retail = {
                "min": shop["minBuyNumber"], "step": shop["split"], "stock": shop["stockNumber"], "grams": shop["weight"],
                "prices": {p["ladder"]: p["usdPrice"] for p in shop["productPriceList"]},
            }  # fmt: skip
    except (OSError, ValueError, KeyError, TypeError) as e:  # offline, blocked, or the site changed
        raise SystemExit(f"JLCPCB or LCSC gave no price for {lcsc}: {e!r}. cost/parts.yaml is unchanged. "
                         "For error 429 wait an hour; otherwise see cost/README.md.")  # fmt: skip
    part = next((p for p in found if p["componentCode"] == lcsc), None)
    if not part or not part["componentPrices"]:
        raise SystemExit(f"JLCPCB lists no price for {lcsc}")
    kind = "Preferred Extended" if part["preferredComponentFlag"] else CLASSES[part["componentLibraryType"]]
    return {
        "mpn": part["componentModelEn"],
        "class": kind,
        "stock": part["stockCount"],
        "min": part["leastPatchNumber"] or 0,
        "loss": part["lossNumber"] or 0,
        # 2 is "PCBA Type: Standard Only" on the part's page, 0 is "Economic and Standard" (read Dec 23, 2026).
        **({"standard_only": True} if part["componentProductType"] == 2 else {}),
        "prices": {p["startNumber"]: p["productPrice"] for p in sorted(part["componentPrices"], key=lambda p: p["startNumber"])},
        "lcsc": retail,
    }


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
    # ponytail: 2-layer batch pricing starts somewhere from 31 to 50; only 20 and 50 were quoted.
    rate = {**rate, **(rate.get("batch", {}) if qty >= 50 else {})}
    coat = look_up(fees["finish"], finish, "finish")
    tint = look_up(look_up(fees["mask"], mask, "mask colour"), layers, f"{mask} mask with layer count")
    area = width * height * qty / 1e6
    engineering, boards, note = rate["engineering"], rate["board_per_m2"] * area, f"{layers} layers"
    deal = fees["special"]
    if qty == deal["qty"] and max(width, height) <= deal["max_mm"]:
        engineering, boards, note = deal["layers"][layers], 0, f"{layers} layers, special price for {qty} boards, which are included"
    return [
        ("engineering", "Engineering fee", engineering, note),
        ("board", "Boards", boards, f"{width:g} x {height:g} mm, {area:.3f} m2 in total, {layers} layers"),
        ("finish", "Surface finish", coat["base"] + coat["per_m2"] * area, finish),
        ("mask", "Solder mask colour", tint, mask),
        ("test", "Electrical test", rate.get("test", 0) + rate.get("test_per_m2", 0) * area, "included" if not rate.get("test") else ""),
        ("film", "Film", rate.get("film", 0) + rate.get("film_per_m2", 0) * area, "included" if not rate.get("film") else ""),
    ]  # fmt: skip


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


def by_part(bom):
    out = {}
    for ref, lcsc in bom.items():
        out.setdefault(lcsc, []).append(ref)
    return {c: sorted(r, key=lambda x: (re.sub(r"\d", "", x), int(re.sub(r"\D", "", x)))) for c, r in out.items()}


def estimate(d, qty, pricing, parts, force_tier=None, build=None, option="pcba"):
    """All cost lines for qty boards, of which build (default: all) get assembled, by JLCPCB or by the owner."""
    limits = pricing["quantity"]
    if qty != limits["smallest"] and not limits["min"] <= qty <= limits["max"]:
        raise SystemExit(f"Quantity {qty}: cost/pricing.yaml covers {limits['smallest']}, and {limits['min']} to {limits['max']} boards")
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
    width = d.width + rails
    pcb, src = pricing["pcb"], pricing["pcb"]["source"]
    for key, name, cost, note in bare(pcb, d.layers, width, d.height, qty, d.finish, d.mask):
        add("pcb", key, name, cost, note, src)
    add("pcb", "silk", "Silkscreen colour", look_up(pcb["silkscreen"], d.silk, "silkscreen colour"), d.silk, src)
    add("pcb", "stackup", "Controlled stackup", pcb["impedance_stackup"], "7628 prepreg", src)
    note = f"single boards; {rails} mm of edge rails with fiducials, in the size above" if rails else "single boards, no rails"
    add("pcb", "panel", "Panel, routing and tooling", 0, note, src)
    add("pcb", "serial", "Serial number and QR code", pcb["serial_qr"]["price"], "issue #14", pcb["serial_qr"]["source"])
    confirm = pcb["confirm_production_file"]
    add("pcb", "confirm-file", "Confirm production file", confirm["price"], "", confirm["source"])

    land = pricing["landed"]
    w = land["weight"]
    grams = w["bare_fixed"] + w["bare_per_m2"] * width * d.height * qty / 1e6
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
    add("pcba", "smt", "SMT placement", smt * build * joint["smt_joint"], f"{smt} joints per board", joint["source"])
    if tht:
        cost = joint["hand_solder_order"] + tht * build * joint["hand_joint"]
        add("pcba", "tht", "Through-hole soldering", cost, f"{tht} joints per board, plus ${joint['hand_solder_order']} per order", joint["source"])
    add("pcba", "confirm-placement", "Confirm parts placement", fees["confirm_placement"], "", fees["source"])
    if "packing" in rate:
        cost = rate["packing"] + rate["packing_per_cm2"] * width * d.height / 100 * build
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

    return items + landed(items, grams + w["assembled_each"] * build, "boards, assembly and parts", pricing)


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


def subtotal(items, bucket=None):
    """Total of a bucket, of half of the PCBA bucket, or of everything."""
    half = lambda i: i.bucket == "pcba" and ("pcba_parts" if i.key.startswith("part ") else "pcba_assembly")
    return sum(i.cost for i in items if bucket in (None, i.bucket, half(i)))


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
        out.append(f"Option 1 is priced as **Standard** assembly: JLCPCB places {', '.join(only)} in Standard assembly only, with any mask, finish or layer count.")
    elif standard:
        out.append(
            f"Option 1 is priced as **Standard** assembly at {', '.join(standard)} boards: JLCPCB's Economic table does not list "
            f"{d.layers}-layer, {d.mask.lower()} mask, {d.finish}. The price includes the edge rails and fiducials that JLCPCB adds."
        )
    for lcsc, refs in by_part(d.bom).items():
        part = parts["parts"][lcsc]
        if classes[lcsc] not in part["class"]:
            out.append(f"{', '.join(refs)} ({lcsc}): BOM.md says {classes[lcsc]}, JLCPCB says {part['class']}.")
        short = [f"{q} boards need {n}" for q in qtys if (n := buy(part, len(refs) * q)[0]) > part["stock"]]
        if short:
            out.append(f"Option 1: {', '.join(refs)} ({lcsc}): JLCPCB had {part['stock']} in stock on {parts['read']}, but {', '.join(short)}.")
        shop = part["lcsc"]
        short = [f"{q} boards need {n}" for q in qtys if (n := buy_retail(shop, len(refs) * q)[0]) > shop["stock"]]
        if short:
            out.append(f"Option 2: {', '.join(refs)} ({lcsc}): LCSC had {shop['stock']} in stock on {parts['read']}, but {', '.join(short)}.")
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


def markdown(d, base, runs, notes, pricing, parts):
    total = lambda r, o, side="items", bucket=None: subtotal(r[o][side], bucket)
    row = lambda name, cells, strong=False: f"| {name} | " + " | ".join(f"**{c}**" if strong else c for c in cells) + " |"
    smallest = pricing["quantity"]["smallest"]
    lines = ["### Fabrication cost, JLCPCB estimate", "", "| Per unit | " + " | ".join(f"{q} boards" for q in runs) + " |", "|---|" + "--:|" * len(runs)]
    for o, name in OPTIONS.items():
        lines.append(row(name, [money(total(r, o) / q) for q, r in runs.items()], True))
    saved = {q: total(r, "self") - total(r, "pcba") for q, r in runs.items()}
    lines.append(row("Option 2 against option 1, per unit", [money(x / q, True) for q, x in saved.items()], True))
    lines.append(row("Option 2 against option 1, whole order", [money(x, True) for x in saved.values()]))
    for o in OPTIONS:
        lines.append(row(f"Option {OPTIONS[o][0]}: change from the base branch, per unit", [money((total(r, o) - total(r, o, "old")) / q, True) for q, r in runs.items()]))
    lines += ["", "Option 2 leaves out your time, solder paste and spoiled boards: the difference is what they may cost. J4 is soldered by hand in both.", ""]
    for q, r in runs.items():
        lines += [f"**{q} boards" + (" (JLCPCB's smallest order)" if q == smallest else "") + "**", ""]
        lines += ["| Whole order | 1. JLCPCB assembles | Change | 2. Self-assembled | Change | 2 against 1 |", "|---|--:|--:|--:|--:|--:|"]
        split = [("pcba_assembly", "&nbsp;&nbsp;&nbsp;of which: assembly labor and fees (option 2: stencil)"), ("pcba_parts", "&nbsp;&nbsp;&nbsp;of which: parts")]
        for bucket, name in [("pcb", BUCKETS["pcb"]), ("pcba", BUCKETS["pcba"]), *split, ("landed", BUCKETS["landed"]), (None, "**TOTAL**"), ("each", "**Per unit**")]:
            per, key = (q, None) if bucket == "each" else (1, bucket)
            one, two = ((total(r, o, "items", key) / per, total(r, o, "old", key) / per) for o in OPTIONS)
            cells = [money(one[0]), money(one[0] - one[1], True), money(two[0]), money(two[0] - two[1], True), money((total(r, "self", "items", key) - total(r, "pcba", "items", key)) / per, True)]
            lines.append(row(name, cells, key is None))
        lines.append("")
    before, after = facts(base, parts), facts(d, parts)
    moved = [f"- {k}: {before[k]} to {after[k]}" for k in after if before[k] != after[k]]
    old, new = by_part(base.bom), by_part(d.bom)
    for word, a, b in (("New", new, old), ("Removed", old, new)):
        moved += [f"- {word} {parts['parts'][c]['class']} part: {', '.join(a[c])} ({c} {parts['parts'][c]['mpn']})" for c in a if c not in b]
    for q, r in runs.items():
        for i, x in delta(r["pcba"]["items"], r["pcba"]["old"]):
            if x and i.bucket != "landed":
                moved.append(f"- {q} boards, option 1, {i.bucket.upper()}: {i.name} {money(x, True)}")
    lines += ["**What moved**", "", *(moved or ["Nothing: this change does not affect the cost."]), ""]
    if notes:
        lines += ["**Check these**", "", *(f"- {n}" for n in notes), ""]
    for q, r in runs.items():
        lines += [f"<details><summary>All lines, {q} boards</summary>", ""]
        for o, option in OPTIONS.items():
            items, old = r[o]["items"], r[o]["old"]
            lines += [f"**{option}**", "", "| Line | Cost | Change | Note |", "|---|--:|--:|---|"]
            rows = delta(items, old)
            for bucket, name in BUCKETS.items():
                sum_ = subtotal(items, bucket)
                lines.append(f"| **{name}** | **{money(sum_)}** | **{money(sum_ - subtotal(old, bucket), True)}** | {money(sum_ / q)} per unit |")
                lines += [f"| {i.name} | {money(i.cost)} | {money(x, True)} | {i.note} |" for i, x in rows if i.bucket == bucket]
            top = sorted((i for i in items if i.key.startswith("part ")), key=lambda i: -i.cost)[:5]
            lines += ["", "Five largest parts: " + ", ".join(f"{i.name.split(': ')[1]} {money(i.cost)}" for i in top) + ".", ""]
        lines += ["For reference, option 1, not in the total, before duty:", "", *(f"- {n}: {money(x, True)}" for n, x in r["refs"]), "", "</details>", ""]
    fees = min(s["read"] for s in pricing["sources"].values())
    lines += [
        "<details><summary>Assumptions</summary>",
        "",
        f"- Prices come from the files in `cost/`, not from a live quote: fees read on {fees}, parts on {parts['read']}. Both sides use the same prices.",
        "- Checked against a JLCPCB quote for our own files on Dec 23, 2026, at 20 and 50 boards: see `cost/README.md`. "
        "That quote did not cover shipping and duty of assembled boards, or assembly of 5 boards.",
        "- 5 boards keep JLCPCB's special board price with the edge rails. If JLCPCB does not allow that, option 1 costs about $21 more before duty.",
        "- Extended is JLCPCB's class today. Economic charges a feeder fee for Extended SMT parts only, Standard for every SMT part number.",
        "- One-sided assembly. DNP parts are left out. J4 is bought but soldered by hand; that labour is not priced.",
        "- One shipment, with the weight that JLCPCB quoted. The quote page asks for a country only, so shipping is the US price for every state.",
        "- Option 2 buys the parts at LCSC in its minimum quantities, without other spares, and ships them in one box with the boards. "
        "LCSC does not collect duty itself, so its parts carry JLCPCB's rate here.",
        "- No sales tax, coupons, card fees or PCBWay price.",
        "",
        "</details>",
        "",
        "Report only: this never blocks a merge.",
    ]
    return "\n".join(lines) + "\n"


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
    assert abs(subtotal(own, "pcba_parts") - 40) < 0.001 and subtotal(own, "pcba_assembly") == pricing["self_assembly"]["stencil"]["price"]
    six, more = replace(a, layers=6), replace(a, bom={"R1": "C1", "U1": "C2"})
    assert move(six, "pcb") > 0 and abs(move(six, "pcba")) < 0.001, "a layer change must move only the PCB"
    assert abs(move(more, "pcba_parts") - 25 * 2.0) < 0.001 and move(more, "pcba_assembly") > 0, "parts and labor must split"
    assert move(more, "pcba") > 25 * 2.0 and abs(move(more, "pcb")) < 0.001, "a new part must move only the PCBA"
    green = replace(a, mask="Green")
    assert tier(a, 20, pricing, parts) == "standard" and tier(green, 20, pricing, parts) == "economic"
    parts["parts"]["C1"]["standard_only"] = True
    assert tier(green, 20, pricing, parts) == "standard", "one Standard-only part must keep the order in Standard"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--qty", type=int, nargs="+", default=[5, 20, 50])
    ap.add_argument("--base", help="git ref to compare with (default: merge base with origin/main)")
    ap.add_argument("--refresh-parts", action="store_true", help="read all part prices from JLCPCB again, then stop")
    ap.add_argument("--add-parts", action="store_true", help="read the prices that cost/parts.yaml does not have, then stop")
    args = ap.parse_args()
    if args.refresh_parts or args.add_parts:
        return refresh_parts(only_new=not args.refresh_parts)
    pricing, parts = yaml.safe_load(PRICING.read_text()), yaml.safe_load(PARTS.read_text())
    self_check(pricing)
    ref = args.base or subprocess.run(
        ["git", "-C", ROOT, "merge-base", "origin/main", "HEAD"], check=True, capture_output=True, text=True
    ).stdout.strip()
    (new, notes), (old, _) = load(), load(ref)
    known = subprocess.run(["git", "-C", ROOT, "show", f"{ref}:cost/parts.yaml"], capture_output=True, text=True)
    if known.returncode == 0:  # the price of a part that this change removes
        parts["parts"] = yaml.safe_load(known.stdout)["parts"] | parts["parts"]
    if missing := sorted((set(new.bom.values()) | set(old.bom.values())) - set(parts["parts"])):
        raise SystemExit(f"No price for {', '.join(missing)}. Run: uv run scripts/cost_report.py --add-parts")
    notes += findings(new, args.qty, pricing, parts, bom_classes((ROOT / "BOM.md").read_text()))
    runs = {}
    for q in args.qty:
        runs[q] = {o: {"items": estimate(new, q, pricing, parts, option=o), "old": estimate(old, q, pricing, parts, option=o)} for o in OPTIONS}
        runs[q]["refs"] = references(new, q, pricing, parts)

    OUT.mkdir(parents=True, exist_ok=True)
    text = markdown(new, old, runs, notes, pricing, parts)
    (OUT / "comment.md").write_text(text)
    rows = [
        {"qty": q, "option": o, "bucket": i.bucket, "key": i.key, "line": i.name, "cost": i.cost, "delta": x, "note": i.note, "source": i.source, "date": i.date}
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
        for b in [*BUCKETS, *PCBA_SPLIT, None]
    }  # fmt: skip
    data = {
        "currency": "USD", "price_mode": "config", "base": ref, "findings": notes,
        "facts": {"base": facts(old, parts), "now": facts(new, parts)},
        "quantities": {q: {"assembly": tier(new, q, pricing, parts), "totals": {o: sums(q, r[o]) for o in OPTIONS}, "reference": dict(r["refs"])} for q, r in runs.items()},
        "lines": rows,
    }  # fmt: skip
    (OUT / "cost.json").write_text(json.dumps(data, indent=1) + "\n")
    print(text)
    print(f"Wrote {OUT.relative_to(ROOT)}/comment.md, cost.json and cost.csv", file=sys.stderr)


if __name__ == "__main__":
    main()
