#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["gerbonara==1.6.3", "shapely==2.1.2", "pyyaml==6.0.3"]
# ///
"""Read the finished order files as the factory does, and compare the board they describe with the schematic.

Usage:
  uv run scripts/order_check.py GERBERS.zip BOM.csv CPL.csv    exits 1 on a finding
  uv run scripts/order_check.py --add-drawings                 fetch JLCPCB's drawing of each part that has none yet

It never opens the board file, and never reads the net and part names in the comments of the Gerber files. Places are
KiCad sheet mm, as in fab_check.py. It compares the files with, all read at each run:
  netlist-check.txt                  the nets. check.py proves that it equals the schematic
  *.kicad_sch                        the parts: part number, footprint, fitted or not
  KiCad's library, CalClock.pretty   the pads. Needs KiCad's footprints: set KICAD_FOOTPRINTS if they are not found
  docs/placement-constraints.yaml    outline, window, screw holes, and the logo area, where loose copper is allowed
  cost/parts.yaml                    JLCPCB's name and package for each part number
Only scripts/jlc_pads.json is a stored copy: the pads of each part number as JLCPCB draws them.

Nets: copper that touches on one layer is one piece. A plated hole joins the pieces at its wall. An unplated hole and the
outline only take copper away. A piece gets its net name from the pins on it.
Each part is laid on the board twice. Our footprint, in the turn that fits best, proves the copper, mask and paste.
JLCPCB's drawing, exactly as the placement list says, proves the place and the rotation.
"""

import csv
import datetime
import io
import json
import math
import os
import re
import sys
import urllib.request
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from shapely import LineString, Point, Polygon, STRtree, affinity, box, polygonize, prepare, unary_union

from fab_check import polygons, shape
from fab_outputs import BY_HAND, OFF_CENTRE, ROOT, jlc_names, split
from sexpr import kids, props, sexpr

DRAWINGS = ROOT / "scripts" / "jlc_pads.json"
SOURCE = "https://easyeda.com/api/products/{}/components?version=6.4.19.5"  # JLCPCB's part library, public
LIBRARIES = (os.environ.get("KICAD_FOOTPRINTS"), "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints", "/usr/share/kicad/footprints")
LAYERS = {"gtl": "F.Cu", "gbl": "B.Cu", "gts": "F.Mask", "gbs": "B.Mask", "gtp": "F.Paste", "gbp": "B.Paste",
          "gto": "F.Silkscreen", "gbo": "B.Silkscreen", "gm1": "Edge.Cuts"}  # fmt: skip
SHEET = 40  # KiCad sheet position = panel position + 40 (placement-constraints.yaml)
# The owner's approved substitutes, only if the fitted part is sold out (BOM.md): {fitted: (substitute, JLCPCB's name)}.
# JLCPCB writes the same package for both (its part pages, Jan 1, 2027)
SUBSTITUTES = {"C160390": ("C51940129", "XY-BM04B-SRSS-TB"), "C2913204": ("C2913201", "ESP32-S3-WROOM-1-N8R8")}
# Pads that JLCPCB's drawing numbers in another way than our footprint: {part number: {its number: ours}}
RENUMBER = {
    "C460314": {"4": "2"},  # U2: the tab
    "C110293": {"2": "3", "3": "2", "5": "4"},  # SW1: 1, 2, 3 along the row; ours has the middle pad last
}
# The columns of the two lists: {name: None for text, or what reads its number}
BOM_COLUMNS = {"Comment": None, "Designator": None, "Footprint": None, "LCSC Part #": None, "Quantity": int}
CPL_COLUMNS = {"Designator": None, "Mid X": float, "Mid Y": float, "Rotation": float, "Layer": None}
AGAIN = "Take the list of the release again. Change it only in a text editor, never in Excel"
TOUCH = 0.002  # mm. Circles are drawn as polygons
SOLDER_HOLE = 0.5  # mm. Smaller holes in a pad are heat holes
SHOW = 12  # findings of one kind that are printed


def at(x, y):
    return f"({x:.2f}, {-y:.2f})"


# ---- the order files


def read_list(path, columns):
    """The rows of the parts list or the placement list. Stops with a clear message if the file is no such list."""
    stop = lambda where, what: sys.exit(f"ORDER CHECK FAILED: {path}{where}: {what}. {AGAIN}")
    try:
        rows = csv.DictReader(io.StringIO(Path(path).read_text(encoding="utf-8-sig")))
        if rows.fieldnames != list(columns):
            stop("", f"the first line must be {','.join(columns)}")
        out = []
        for row in rows:
            if list(row) != list(columns) or not all(row.values()):
                stop(f", line {rows.line_num}", f"needs {len(columns)} values, none of them empty")
            for name, number in columns.items():
                try:
                    number and number(row[name])
                except ValueError:
                    stop(f", line {rows.line_num}", f"{name} is {row[name]!r}, not a number")
            out.append(row)
    except (UnicodeDecodeError, csv.Error):
        stop("", "this is not a text file with a list")
    return out or stop("", "the list is empty")


def read_zip(path):
    """{file name: text}"""
    if not zipfile.is_zipfile(path):
        sys.exit(f"ORDER CHECK FAILED: {path} is not a zip file. Give the three files of the release in this order: GERBERS.zip BOM.csv CPL.csv")
    with zipfile.ZipFile(path) as z:
        return {n: z.read(n).decode() for n in z.namelist()}


def gerber(text):
    """(all copper or ink as one shape, [(aperture, x, y, shape)] of the flashes, [(x1, y1, x2, y2)] of the lines), in mm"""
    from gerbonara import GerberFile
    from gerbonara.utils import MM

    merged, group, dark, flashes, lines = Polygon(), [], True, [], []
    for o in [*GerberFile.from_string(text).objects, None]:
        if o is None or o.polarity_dark != dark:
            merged = merged.union(unary_union(group)) if dark else merged.difference(unary_union(group))
            group, dark = [], o is None or o.polarity_dark
        if o is None:
            continue
        drawn = [shape(p) for p in o.to_primitives(unit=MM)]
        group += drawn
        mm = lambda *names: tuple(o.unit.convert_to(MM, getattr(o, n)) for n in names)
        if type(o).__name__ == "Flash" and o.polarity_dark:
            flashes.append((type(o.aperture).__name__, *mm("x", "y"), unary_union(drawn)))
        elif type(o).__name__ == "Line":
            lines.append(mm("x1", "y1", "x2", "y2"))
    return merged, flashes, lines


def drill(text):
    """[(diameter, x1, y1, x2, y2)] in mm, in the unit that the header names. The two ends of a round hole are equal."""
    unit = {"INCH": 25.4, "METRIC": 1}[re.search(r"^(INCH|METRIC)", text, re.M)[1]]
    size, tool, last, down, out = {}, None, None, False, []
    for line in text.splitlines():
        if m := re.fullmatch(r"T(\d+)C([\d.]+)", line):
            size[m[1]] = float(m[2]) * unit
        elif m := re.fullmatch(r"T(\d+)", line):
            tool = size.get(m[1])
        elif line in ("M15", "M16"):
            down = line == "M15"
        elif m := re.fullmatch(r"(G0[01])?X(-?[\d.]+)Y(-?[\d.]+)", line):
            p = (float(m[2]) * unit, float(m[3]) * unit)
            if m[1] is None or m[1] == "G01" and down:
                out.append((tool, *(last if m[1] else p), *p))
            last = p
        elif not re.match(r";|M48$|M30$|G05$|G90$|%$|FMAT,2$|METRIC|INCH", line):
            raise SystemExit(f"order_check.py does not know this drill line: {line}")
    return out


def sort_files(names):
    """({layer, or PTH and NPTH: file name}, [finding])"""
    found = defaultdict(list)
    for n in names:
        ending = n.rsplit(".", 1)[-1].lower()
        if "drl_map" not in n:  # a drawing for people
            found[("NPTH" if "NPTH" in n else "PTH") if ending == "drl" else LAYERS.get(ending, n)].append(n)
    need = [*LAYERS.values(), "PTH", "NPTH"]
    bad = [f"{k}: {len(found[k])} files, needs 1" for k in need if len(found[k]) != 1]
    bad += [f"{k}: JLCPCB gives no meaning to this name" for k in found if k not in need]
    return {k: v[0] for k, v in found.items() if v}, bad


def body(hole):
    d, *ends = hole
    return LineString([ends[:2], ends[2:]]).buffer(d / 2, quad_segs=32) if ends[:2] != ends[2:] else Point(ends[:2]).buffer(d / 2, quad_segs=32)


# ---- what they are compared with


def schematic_parts(root=ROOT):
    """{ref: (part number, footprint, fitted)} from the schematic and its sheets."""
    out, todo = {}, ["calclock.kicad_sch"]
    while todo:
        tree = sexpr((root / todo.pop()).read_text())
        todo += [props(s)["Sheetfile"] for s in kids(tree, "sheet")]
        for s in kids(tree, "symbol"):
            p = props(s)
            if not p["Reference"].startswith("#") and p.get("Footprint"):
                lcsc = p.get("LCSC", "")
                out[p["Reference"]] = lcsc, p["Footprint"], lcsc.startswith("C") and kids(s, "dnp")[0][1] == "no"
    return out


def netlist(text):
    """{pin: net}. A pin that is not connected on purpose is a net of its own."""
    out = {}
    for name, pins in re.findall(r"^(\S+): (.*)$", text, re.M):
        out |= {p: f"unconnected {p}" if name == "NC" else name for p in pins.split(", ") if not p.startswith("#")}
    return out


def footprint(name):
    """The pads of a footprint in the library: [(number, kind, shape, x, y, turn, width, height, drill, pasted)], y up"""
    lib, name = name.split(":")
    folders = [ROOT] if lib == "CalClock" else [Path(p) for p in LIBRARIES if p]
    path = next((p for f in folders if (p := f / f"{lib}.pretty" / f"{name}.kicad_mod").exists()), None)
    if not path:
        raise SystemExit(f"order_check.py: no footprint {lib}:{name}. Install KiCad's footprints, or set KICAD_FOOTPRINTS.")
    out = []
    for p in kids(sexpr(path.read_text()), "pad"):
        x, y, turn = (*(float(v) for v in kids(p, "at")[0][1:]), 0)[:3]
        size = [float(v) for v in kids(p, "size")[0][1:3]]
        hole = [float(v) for d in kids(p, "drill") for v in d[1:] if isinstance(v, str) and v != "oval"]
        out.append((p[1], p[2], p[3], x, -y, turn, *size, hole, "F.Paste" in kids(p, "layers")[0]))
    return out


def constraints(text):
    """(board, window, logo area as [left, top, right, bottom], {hole: (x, y, diameter)}), on the sheet"""
    import yaml

    v = {}

    def walk(node):
        if isinstance(node, dict) and "id" in node:
            v[node["id"]] = node.get("values")
        for n in node.values() if isinstance(node, dict) else node if isinstance(node, list) else ():
            walk(n)

    walk(yaml.safe_load(text))
    near, far = v["board-corner"], v["board-far-corner"]
    boxes = [near["left_x"], near["top_y"], far["right_x"], far["bottom_y"]], v["connector-window"]["window_box"], v["logo-corner"]["box"]
    holes = {n: (p[0] + SHEET, p[1] + SHEET, h["hole_mm"]) for h in (v["screw-holes"], v["stud-hole"]) for n, p in h.items() if re.fullmatch(r"H\d", n)}
    return *([c + SHEET for c in b] for b in boxes), holes


def packages(jlc):
    """{part number: JLCPCB's package}, also of the approved substitutes. jlc: what jlc_names() returns"""
    return {c: n[1] for c, n in jlc.items()} | {other: jlc[c][1] for c, (other, _) in SUBSTITUTES.items() if c in jlc}


def reference():
    """Everything that check() compares the files with."""
    parts = schematic_parts()
    board, window, logo, holes = constraints((ROOT / "docs" / "placement-constraints.yaml").read_text())
    jlc = jlc_names((ROOT / "cost" / "parts.yaml").read_text())
    return {
        "parts": parts,
        "net": netlist((ROOT / "netlist-check.txt").read_text()),
        "pads": {f: footprint(f) for f in {p[1] for p in parts.values()}},
        "drawings": {c: d["pads"] for c, d in json.loads(DRAWINGS.read_text())["parts"].items()},
        "names": {c: n[0] for c, n in jlc.items()} | dict(SUBSTITUTES.values()),
        "packages": packages(jlc),
        "board": board, "window": window, "logo": logo, "holes": holes,
    }  # fmt: skip


def drawing(answer):
    """[[number, x, y]] of the pads, y up, from the centre of the box around them: that is the place in the placement list."""
    rows = [s.split("~") for s in answer["result"]["packageDetail"]["dataStr"]["shape"] if s.startswith("PAD~")]
    pads = [(f[8], *(float(v or 0) * k for v, k in zip((f[2], f[3], f[4], f[5], f[11]), (0.254, -0.254, 0.254, 0.254, 1)))) for f in rows]
    left, low, right, high = unary_union([affinity.rotate(box(x - w / 2, y - h / 2, x + w / 2, y + h / 2), a) for _, x, y, w, h, a in pads]).bounds
    return [[n, round(x - (left + right) / 2, 3), round(y - (low + high) / 2, 3)] for n, x, y, *_ in pads]


def add_drawings():
    stored = json.loads(DRAWINGS.read_text()) if DRAWINGS.exists() else {"parts": {}}
    have = stored["parts"]
    fitted = {c for r, (c, _, on) in schematic_parts().items() if on and r not in BY_HAND}
    need = fitted | {s for c, (s, _) in SUBSTITUTES.items() if c in fitted}
    for c in sorted(need - have.keys()):
        ask = urllib.request.Request(SOURCE.format(c), headers={"User-Agent": "calclock-order-check"})
        with urllib.request.urlopen(ask, timeout=30) as f:
            answer = json.load(f)
        if not answer.get("success") and answer.get("code") != 404:
            raise SystemExit(f"{c}: {answer}")
        have[c] = {"read": str(datetime.date.today()), "pads": drawing(answer) if answer["success"] else []}
        print(f"{c}: {len(have[c]['pads'])} pads" if have[c]["pads"] else f"{c}: JLCPCB has no drawing. Only its order preview can show the rotation.")
    lines = ",\n".join(f"  {json.dumps(c)}: {json.dumps(have[c])}" for c in sorted(need & have.keys()))
    DRAWINGS.write_text(f'{{"source": {json.dumps(SOURCE)},\n "pads": "number, x, y in mm from the centre of the box around the pads, y up, at rotation 0",\n "parts": {{\n{lines}\n}}}}\n')


# ---- the comparison


class Copper:
    """The pieces of copper of both layers, and which of them the plated holes join."""

    def __init__(self, layers, plated, unplated, board):
        cut = unary_union([body(h) for h in plated + unplated])
        found = [(p, side) for side in "FB" for p in polygons(layers[f"{side}.Cu"][0].intersection(board).difference(cut)) if p.area > 1e-5]
        self.poly, self.side = [p for p, _ in found], [s for _, s in found]
        prepare(self.poly)
        self.tree = STRtree(self.poly)
        self.up = list(range(len(self.poly)))
        self.wall = {h: [int(i) for i in self.tree.query(body(h).buffer(TOUCH)) if self.poly[i].dwithin(body(h), TOUCH)] for h in plated}
        for hit in self.wall.values():
            for i in hit[1:]:
                self.up[self.root(i)] = self.root(hit[0])

    def root(self, i):
        while self.up[i] != i:
            i = self.up[i]
        return i

    def under(self, area, side):
        """The pieces under an area of one side."""
        return {self.root(int(i)) for i in self.tree.query(area) if self.side[i] == side and self.poly[i].intersects(area) and self.poly[i].intersection(area).area > 1e-3}

    def at_hole(self, hole):
        return {self.root(i) for i in self.wall[hole]}


def lay(pads, x, y, turn, back=False):
    """A footprint on the board: [(pad, its area, (x, y))]"""
    out, c, s = [], math.cos(math.radians(turn)), math.sin(math.radians(turn))
    for pad in pads:
        _, _, form, px, py, angle, w, h, *_ = pad
        area = Point(0, 0).buffer(w / 2) if form == "circle" else box(-w / 2, -h / 2, w / 2, h / 2)
        area = affinity.translate(affinity.rotate(area, angle, origin=(0, 0)), px, py)
        if back:
            area, px = affinity.scale(area, -1, 1, origin=(0, 0)), -px
        area = affinity.translate(affinity.rotate(area, turn, origin=(0, 0)), x, y)
        out.append((pad, area, (x + px * c - py * s, y + px * s + py * c)))
    return out


def middle(laid):
    left, low, right, high = unary_union([a for pad, a, _ in laid]).bounds
    return (left + right) / 2, (low + high) / 2


def outline(lines, ref):
    """(board without its windows, [finding])"""
    rings = sorted(polygons(polygonize([LineString([l[:2], l[2:]]) for l in lines])), key=lambda p: -Polygon(p.exterior).area)
    if not rings:
        return box(-1e4, -1e4, 1e4, 1e4), ["the outline is missing or not closed"]
    windows = [Polygon(r) for r in rings[0].interiors]
    board = Polygon(rings[0].exterior).difference(unary_union(windows))
    sheet = lambda p: [p.bounds[0], -p.bounds[3], p.bounds[2], -p.bounds[1]]
    text = lambda b: "from ({:g}, {:g}) to ({:g}, {:g})".format(*b)
    bad = []
    for what, have, want in (("board", rings[0], ref["board"]), ("window", windows[0] if windows else None, ref["window"])):
        if have is None or max(abs(a - b) for a, b in zip(sheet(have), want)) > 0.01 or abs(Polygon(have.exterior).area - box(*want).area) > 0.1:
            bad.append(f"the {what} is {text(sheet(have)) if have else 'missing'}, needs {text(want)}")
    return board, bad + [f"a window too many, {text(sheet(w))}" for w in windows[1:]]


def check(layers, plated, unplated, bom, cpl, ref):
    """([(kind, finding)], [note]). layers: {name: what gerber() returns}. Needs no gerbonara."""
    out, notes = [], []
    say = lambda kind, text: out.append((kind, text))
    parts, net_of = ref["parts"], ref["net"]
    fitted = {r for r, (_, _, on) in parts.items() if on} - BY_HAND
    if odd := {p.split(".")[0] for p in net_of} ^ parts.keys():
        say("schematic", f"only in netlist-check.txt or only in the schematic: {', '.join(sorted(odd))}. Run scripts/check.py")

    board, wrong = outline(layers["Edge.Cuts"][2], ref)
    for text in wrong:
        say("outline", text)
    for side in "FB":
        for p in polygons(layers[f"{side}.Cu"][0].difference(board)):
            if p.area > 0.01:
                say("outline", f"{p.area:.2f} mm2 of {side}.Cu is outside the board at {at(*p.representative_point().coords[0])}")
    holes = plated + unplated
    is_plated = lambda i: i is not None and i < len(plated)
    for h in holes:
        if not board.covers(body(h)):
            say("holes", f"hole {h[0]:g} at {at(*h[1:3])} is not inside the board")
    hole_tree = STRtree([Point((h[1] + h[3]) / 2, (h[2] + h[4]) / 2) for h in holes])

    def hole_at(x, y, off=0.02):
        return next((int(i) for i in hole_tree.query(Point(x, y), predicate="dwithin", distance=off)), None)

    copper = Copper(layers, plated, unplated, board)
    for h, hit in copper.wall.items():
        if gone := {"F", "B"} - {copper.side[i] for i in hit}:
            say("holes", f"plated hole {h[0]:g} at {at(*h[1:3])} touches no copper on {' and '.join(sorted(gone))}.Cu")
    bare = {}
    for side in "FB":  # a small round land under the mask is a via
        for form, x, y, area in layers[f"{side}.Cu"][1]:
            if form == "CircleAperture" and area.area < 0.6 and not layers[f"{side}.Mask"][0].covers(Point(x, y)) and not is_plated(hole_at(x, y)):
                bare[at(x, y)] = side
    for place in bare:
        say("holes", f"the via land at {place} has no plated hole")
    openings = {side: polygons(layers[f"{side}.Mask"][0]) for side in "FB"}
    opening_tree = {side: STRtree(openings[side]) for side in "FB"}
    open_at = lambda side, spot: [int(i) for i in opening_tree[side].query(Point(spot), predicate="intersects")]

    def fits(laid, side):
        """The share of the pads that have an opening of their size, or their hole."""
        good = 0
        for (number, kind, *_, drilled, _), area, spot in laid:
            if drilled:
                i = hole_at(*spot)
                good += i is not None and abs(holes[i][0] - min(drilled)) < 0.011 and is_plated(i) == (kind == "thru_hole")
            else:  # a pad without a number is only paste
                good += number == "" or any(openings[side][i].intersection(area).area > 0.85 * area.area and (len(laid) > 2 or openings[side][i].area < 1.3 * area.area) for i in open_at(side, spot))
        return round(good / len(laid), 3)

    def pieces(pad, area, spot, side):
        if pad[1] == "thru_hole":
            i = hole_at(*spot)
            return copper.at_hole(holes[i]) if is_plated(i) else set()
        return copper.under(affinity.scale(area, 0.8, 0.8), side) if pad[1] == "smd" and pad[0] else set()

    name = {}  # {piece: net}, by most pins

    def match(part, laid, side):
        """Pads on their own net, less the pads on another net."""
        found = [(name.get(i), net_of.get(f"{part}.{pad[0]}")) for pad, area, spot in laid for i in pieces(pad, area, spot, side)]
        return sum((has == want) - (has not in (want, None)) for has, want in found if want)

    # Our footprints: first at the places of the placement list, in the best of the four turns.
    where, laid = {r["Designator"]: tuple(float(r[k]) for k in ("Mid X", "Mid Y", "Rotation")) for r in cpl}, {}
    tries = {}
    for part in sorted(where.keys() & parts.keys()):
        x, y, turn = where[part]
        pads, some = ref["pads"][parts[part][1]], []
        for by in (0, 90, 180, 270):
            here = lay(pads, x, y, turn - by)  # the place is the origin of our footprint, or the centre of its pads
            mx, my = middle(here)
            some += [here] if math.dist((mx, my), (x, y)) < 0.01 else [here, lay(pads, 2 * x - mx, 2 * y - my, turn - by)]
        share = [fits(t, "F") for t in some]
        tries[part] = [t for t, f in zip(some, share) if f == max(share)]
    for least in (3, 1):  # parts with many pads name the nets first; that tells the two ends of a small part apart
        laid = {part: max(some, key=lambda t: match(part, t, "F")) for part, some in tries.items()}
        votes = defaultdict(Counter)
        for part, pads in laid.items():
            for pad, area, spot in pads if len(pads) >= least else ():
                if net := net_of.get(f"{part}.{pad[0]}"):
                    for i in pieces(pad, area, spot, "F"):
                        votes[i][net] += 1
        name = {i: v.most_common(1)[0][0] for i, v in votes.items()}

    # Then the parts that are not in the list: look for their pads among the openings and holes that are left.
    used, sides = {"F": set(), "B": set()}, {p: "B" if p in BY_HAND else "F" for p in parts}

    def take(pads):
        for pad, _, spot in pads:
            used["F"].update(open_at("F", spot))
            used["B"].update(open_at("B", spot)) if pad[1] != "smd" else None

    for pads in laid.values():
        take(pads)
    for part in sorted(parts.keys() - laid.keys(), key=lambda p: (-len(ref["pads"][parts[p][1]]), p)):
        side, pads = sides[part], ref["pads"][parts[part][1]]
        size = pads[0][6] * pads[0][7]
        spots = [openings[side][i].centroid.coords[0] for i in range(len(openings[side])) if i not in used[side] and openings[side][i].area < 4 * size]
        best = None
        for x, y in spots:
            for turn in (0, 90, 180, 270) if len(pads) > 1 else (0,):
                dx, dy = lay(pads[:1], 0, 0, turn, side == "B")[0][2]
                here = lay(pads, x - dx, y - dy, turn, side == "B")
                if (f := fits(here, side)) >= 0.8:  # one lost hole or opening is a finding of that pad
                    best = max(best or ((-math.inf, 0), None), ((match(part, here, side), f), here), key=lambda b: b[0])
        if best:
            laid[part] = best[1]
            take(best[1])
        else:
            say("pads", f"{part}: no place on the board has its pads open and drilled")

    # Every pad: opening, copper, paste, and the net under it.
    pieces_of, pins_on, drilled_by_part, spot_of = defaultdict(set), defaultdict(set), set(), {}
    for part, pads in laid.items():
        side = sides[part]
        for pad, area, spot in pads:
            number, kind, *_, drilled, pasted = pad
            pin, core, i = f"{part}.{number}", affinity.scale(area, 0.75, 0.75), hole_at(*spot) if drilled else None
            text = f"{pin if number else part} at {at(*spot)}"
            if drilled:
                drilled_by_part.add(i)
                if i is None or is_plated(i) != (kind == "thru_hole"):
                    say("holes", f"{text}: its hole is {'missing' if i is None else 'in the wrong drill file'}")
                elif abs(holes[i][0] - min(drilled)) > 0.011 or abs(math.dist(holes[i][1:3], holes[i][3:]) + holes[i][0] - max(drilled)) > 0.02:
                    say("holes", f"{text}: its hole has the wrong size")
            if kind == "np_thru_hole" or not number:
                continue
            for s in "FB" if drilled and min(drilled) > SOLDER_HOLE else side:
                for layer, gone in ((f"{s}.Mask", "is covered by the solder mask"), (f"{s}.Cu", "has no copper")):
                    if (part_of := layers[layer][0].intersection(core).area / core.area) < 0.98:
                        say("pads", f"{text} {gone} on {s}, {1 - part_of:.0%} of it")
            if kind == "smd" and pasted and part in fitted and layers["F.Paste"][0].intersection(area).area < 0.5 * area.area:
                say("paste", f"{text} has no solder paste, or too little")
            if pin in net_of:
                spot_of.setdefault(pin, at(*spot))
                for i in pieces(pad, area, spot, side):
                    pieces_of[net_of[pin]].add(i)
                    pins_on[i, net_of[pin]].add(pin)
    for net, ids in sorted(pieces_of.items()):
        if len(ids) > 1:
            groups = sorted((sorted(pins_on[i, net]) for i in ids), key=len)
            say("nets", f"{net} is in {len(ids)} pieces. Cut off: " + "; ".join(f"{', '.join(g[:4])} at {spot_of[g[0]]}" for g in groups[:-1]))
    nets_on = defaultdict(list)
    for i, net in sorted(pins_on):
        nets_on[i].append(net)
    for i, nets in nets_on.items():
        if len(nets) > 1:
            say("nets", "joined: " + " and ".join(f"{n} ({(pin := min(pins_on[i, n]))} at {spot_of[pin]})" for n in nets))
    if lost := net_of.keys() - set().union(*pins_on.values()):
        say("nets", f"{len(lost)} pins on no copper: {', '.join(sorted(lost)[:8])}")
    logo = box(ref["logo"][0], -ref["logo"][3], ref["logo"][2], -ref["logo"][1])
    padded = {copper.root(i) for pads in laid.values() for pad, area, spot in pads for i in pieces(pad, area, spot, "F")}
    for i, p in enumerate(copper.poly):  # bare copper without a pad is a fiducial
        if copper.root(i) not in nets_on and copper.root(i) not in padded and not logo.covers(p) and layers[f"{copper.side[i]}.Mask"][0].intersection(p).area < 0.5 * p.area:
            say("nets", f"loose copper on {copper.side[i]}.Cu, {p.area:.2f} mm2 at {at(*p.representative_point().coords[0])}")

    # Holes that belong to no pad: vias, and the screw holes.
    for part, (x, y, size) in ref["holes"].items():
        i = hole_at(x, -y, 0.1)
        drilled_by_part.add(i)
        if i is None or is_plated(i) or abs(holes[i][0] - size) > 0.011:
            say("holes", f"{part} at {at(x, -y)}: no unplated hole of {size:g} mm")
    for i, h in enumerate(holes):
        if i not in drilled_by_part and (not is_plated(i) or h[0] > SOLDER_HOLE):
            say("holes", f"{'' if is_plated(i) else 'un'}plated hole {h[0]:g} at {at(*h[1:3])} belongs to no part")

    for side in "FB":
        pads = unary_union([area for part, p in laid.items() for pad, area, _ in p if pad[0] and (pad[1] == "thru_hole" or side == sides[part])])
        if (ink := layers[f"{side}.Silkscreen"][0].intersection(pads)).area > 0.5:
            say("silkscreen", f"{ink.area:.2f} mm2 on the pads of {side}, for example at {at(*ink.representative_point().coords[0])}: is the layer mirrored?")
    for part in sorted(BY_HAND & laid.keys()):  # the only parts on the back
        ink, pads = layers["B.Silkscreen"][0], unary_union([a for _, a, _ in laid[part]]).envelope
        if ink.is_empty or not box(*ink.bounds).buffer(0.01).covers(pads):
            say("silkscreen", f"the outline on the back is not around {part} at {at(*pads.centroid.coords[0])}: is the layer mirrored?")
    if layers["B.Paste"][0].area:
        say("paste", "there is paste on the back")

    # The two lists.
    number = {}
    for c, n in Counter(row["LCSC Part #"] for row in bom).items():
        if n > 1:
            say("parts list", f"{c} is in {n} rows: JLCPCB unticks them and leaves the parts off. {AGAIN}")
    for row in bom:
        c, refs = row["LCSC Part #"], split(row["Designator"])
        if int(row["Quantity"]) != len(refs):
            say("parts list", f"{c}: quantity {row['Quantity']}, but the row names {len(refs)} parts")
        if c in ref["names"] and row["Comment"] != ref["names"][c]:
            say("parts list", f"{c} is {ref['names'][c]} at JLCPCB, the row says {row['Comment']}")
        if row["Footprint"] != (want := ref["packages"].get(c, row["Footprint"])):  # an unknown number is a finding below
            say("parts list", f"{c}: the package is {want} at JLCPCB, the row says {row['Footprint']}: JLCPCB unticks it and leaves the part off. {AGAIN}: it turns 0805 into 805")
        for r in sorted(refs):
            if r in number:
                say("parts list", f"{r} is in two rows")
            number[r] = c
    for r in sorted(fitted | number.keys()):
        want = parts[r][0] if r in fitted else None
        if want is None:
            say("parts list", f"{r} is in the list, but must stay empty")
        elif r not in number:
            say("parts list", f"{r} ({want}) is missing")
        elif number[r] == SUBSTITUTES.get(want, [None])[0]:
            notes.append(f"{r} is the approved substitute {number[r]}, not {want}")
        elif number[r] != want:
            say("parts list", f"{r} is {number[r]}, needs {want}")
    count = Counter(r["Designator"] for r in cpl)
    for r in sorted(fitted | count.keys()):
        if count[r] != (r in fitted):
            say("placement list", f"{r} is missing" if not count[r] else f"{r} is there {count[r]} times" if r in fitted else f"{r} is placed, but must stay empty")
    for row in cpl:
        if row["Layer"] != "top":
            say("placement list", f"{row['Designator']} is on side {row['Layer']!r}, needs 'top'")

    # JLCPCB's drawings, at the place and rotation of the placement list.
    for part in sorted(fitted & where.keys()):
        x, y, turn = where[part]
        c = number.get(part, parts[part][0])
        if (off := math.dist((x, y), middle(laid[part]))) > OFF_CENTRE:
            say("position", f"{part} at {at(x, y)} is {off:.2f} mm from the centre of its pads")
        if c not in ref["drawings"]:
            say("rotation", f"{part}: no drawing of {c}. Run: uv run scripts/order_check.py --add-drawings")
            continue
        if not ref["drawings"][c]:
            text = f"{part}: JLCPCB has no drawing of {c}, so its rotation is NOT CHECKED. Compare pin 1 in the order preview"
            notes.append(text) if c in dict(SUBSTITUTES.values()) else say("rotation", text)
            continue
        cos, sin, good, off_net = math.cos(math.radians(turn)), math.sin(math.radians(turn)), 0, []
        for pad, px, py in ref["drawings"][c]:
            pad = RENUMBER.get(c, {}).get(pad, pad)
            spot = (x + px * cos - py * sin, y + px * sin + py * cos)
            for pin in [f"{part}.{p}" for p in ([pad] if f"{part}.{pad}" in net_of else re.findall(r"[AB]\d+", pad))]:  # A1B12 is two pins
                i = hole_at(*spot, 0.1)
                hit = copper.at_hole(holes[i]) if is_plated(i) and holes[i][0] > SOLDER_HOLE else copper.under(Point(spot).buffer(0.1), "F")
                if {name.get(k) for k in hit} == {net_of[pin]}:
                    good += 1
                else:
                    off_net.append(pin.split(".")[1])
        if off_net or not good:
            say("rotation", f"{part} at {at(x, y)} with rotation {turn:g}: {len(off_net)} of the {good + len(off_net)} pads of {c}, as JLCPCB draws it, miss their net: {', '.join(off_net[:6])}")
    return out, notes


def main():
    if sys.argv[1:] == ["--add-drawings"]:
        return add_drawings()
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    text, bom, cpl = read_zip(sys.argv[1]), read_list(sys.argv[2], BOM_COLUMNS), read_list(sys.argv[3], CPL_COLUMNS)
    files, bad = sort_files(text)
    out, notes = [("files", b) for b in bad], []
    ref = reference()
    if not bad:
        layers = {k: gerber(text[files[k]]) for k in LAYERS.values()}
        out, notes = check(layers, drill(text[files["PTH"]]), drill(text[files["NPTH"]]), bom, cpl, ref)
    for kind, n in Counter(k for k, _ in out).items():
        lines = [t for k, t in out if k == kind]
        print("\n".join(f"FAIL {kind}: {t}" for t in lines[:SHOW]) + (f"\nFAIL {kind}: and {n - SHOW} more" if n > SHOW else ""))
    print("".join(f"NOTE {n}\n" for n in notes), end="")
    if out:
        sys.exit(f"ORDER CHECK FAILED: {len(out)} findings")
    print(f"ORDER CHECK: the files make the board of the schematic, {len(set(ref['net'].values()) - {n for n in ref['net'].values() if n.startswith('unconnected')})} nets and {len(cpl)} placed parts")


if __name__ == "__main__":
    main()
