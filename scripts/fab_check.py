#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# dependencies = ["gerbonara==1.6.3", "shapely==2.1.2"]
# ///
"""Measure the order's Gerber zip against the board houses' limits, where DRC is blind. Exits 1 on a FAIL.

Usage: uv run scripts/fab_check.py build/fab/production/calclock.zip

DRC compares copper of different nets. This sees shapes, not nets, so it finds narrow gaps inside one net, thin
copper bridges, short slots and thin solder mask webs. It also finds a missing copper pour. Everything else in the
limits is DRC's: calclock.kicad_dru and Board Setup. Positions are KiCad sheet mm; panel coordinates are 40 less.
It also checks the order files: every file is present and not empty, each plated hole lies in copper, each solder
hole is open in the mask, no paste lies under the mask, and the silkscreen is wide enough and clear of the pads.

How a gap is told from a harmless corner: close the shape by the limit. Each patch that this fills is a place where a
disc of that size does not fit. Shape on two separate sides of the patch: a gap. All around it: a pinhole. On one side
only: a corner, for example where a track enters a round pad. A blind slit also has one side; it counts from DEEP.
"""

import math
import re
import sys
import warnings
import zipfile

from shapely import LineString, Point, Polygon, box, make_valid, maximum_inscribed_circle, unary_union

# Read on Dec 26, 2026, for 2 layers, 1 oz, black mask. The stricter house counts.
JLC, WAY = "jlcpcb.com/capabilities/pcb-capabilities", "pcbway.com/capabilities.html"
COPPER = 0.10  # space and track. JLC "Min. track width and spacing (1 oz)"; WAY "Min Spacing" 4 mil
SLOT_WIDTH = 0.50  # JLC "Min. Plated Slots Width", 2-layer; WAY "Plated slot"
SLOT_RATIO = 2.0  # JLC "The length of the slot should be at least 2 times of the width"; WAY "Length to width"
CUT_WIDTH = 1.0  # JLC "Min. Non-Plated Slots"; WAY 0.8
SILK_LINE = 0.15  # JLC "Legend", minimum line width
SILK_PAD = 0.15  # JLC "Legend", pad to silkscreen
MASK_WEB = 0.13  # JLC "Soldermask bridge", 1 oz, black; WAY 4.5 mil = 0.114
# Copper on each layer, in % of the board area without its cut-outs, to find a pour that was not plotted. Ours, not a
# fab's: from the board of Dec 28, 2026. F.Cu has 79.4, or 76.2 without its largest 5 V pour (5V), 76.9 without 5V_PANEL,
# 24.3 without its ground pour and 16.6 without any pour. B.Cu has 94.8. F.Cu's three small pours (0.5 to 0.8) are too
# small to see here: SAVED in check.py finds those. After a deliberate change of the pours, measure again and update this.
COPPER_SHARE = {"F": 78, "B": 90}
# No fab publishes these two. A shorter pinhole or slit changes nothing, etched or filled.
DEEP = 0.3  # length from which a blind slit or a pinhole fails
SMALL = 0.02  # width below which a pinhole never reaches the board
EPS = 1e-3  # arcs are drawn as polygons, so allow 1 um
SOLDER_HOLE = 0.5  # smaller component holes are heat holes
ORDER_FILES = ("F_Cu.gtl", "B_Cu.gbl", "F_Mask.gts", "B_Mask.gbs", "F_Paste.gtp", "B_Paste.gbp",
               "F_Silkscreen.gto", "B_Silkscreen.gbo", "Edge_Cuts.gm1", "PTH.drl", "NPTH.drl")

warnings.filterwarnings("ignore", ".*oriented_envelope", RuntimeWarning)  # shapely, on axis-aligned shapes


def polygons(g):
    return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and p.area > 0]


def shape(p):
    kind = type(p).__name__
    if kind == "Circle":
        return Point(p.x, p.y).buffer(p.r, quad_segs=64)
    if kind == "Line":
        return LineString([(p.x1, p.y1), (p.x2, p.y2)]).buffer(p.width / 2, quad_segs=32)
    if kind == "Arc":
        r, a, b = math.hypot(p.x1 - p.cx, p.y1 - p.cy), math.atan2(p.y1 - p.cy, p.x1 - p.cx), math.atan2(p.y2 - p.cy, p.x2 - p.cx)
        turn = (a - b if p.clockwise else b - a) % math.tau or math.tau  # the same start and end: a full circle
        steps = [a + (-turn if p.clockwise else turn) * i / 64 for i in range(65)]
        return LineString([(p.cx + r * math.cos(t), p.cy + r * math.sin(t)) for t in steps]).buffer(p.width / 2, quad_segs=32)
    if kind == "Rectangle":
        c, s = math.cos(p.rotation) / 2, math.sin(p.rotation) / 2
        return Polygon([(p.x + c * i * p.w - s * j * p.h, p.y + s * i * p.w + c * j * p.h) for i, j in ((1, 1), (-1, 1), (-1, -1), (1, -1))])
    if kind == "ArcPoly" and not any(p.arc_centers or []):
        return make_valid(Polygon(p.outline))
    raise SystemExit(f"fab_check.py cannot draw {p}")


def layer(text):
    """The merged layer, with clear (LPC) objects cut out in file order."""
    from gerbonara import GerberFile
    from gerbonara.utils import MM

    merged, run, dark = Polygon(), [], True
    for o in [*GerberFile.from_string(text).objects, None]:
        if o is None or o.polarity_dark != dark:
            merged = merged.union(unary_union(run)) if dark else merged.difference(unary_union(run))
            run, dark = [], o is None or o.polarity_dark
        if o is not None:
            run += [shape(p) for p in o.to_primitives(unit=MM)]
    return merged


def slots(text):
    """[(width, length, x, y)] of each slot in a KiCad Excellon file. Length is end to end."""
    tools, tool, at, out = {}, None, None, []
    for line in text.splitlines():
        if m := re.fullmatch(r"T(\d+)C([\d.]+)", line):
            tools[m[1]] = float(m[2])
        elif m := re.fullmatch(r"T(\d+)", line):
            tool = tools.get(m[1])
        elif m := re.fullmatch(r"(G0[01])?X([-\d.]+)Y([-\d.]+)", line):
            p = (float(m[2]), float(m[3]))
            if m[1] == "G01":
                out.append((tool, math.dist(at, p) + tool, *at))
            at = p
        elif not re.match(r";|M48$|M30$|M1[56]$|G05$|G90$|%$|FMAT|METRIC$", line):
            raise SystemExit(f"fab_check.py does not know this drill line: {line}")
    return out


def holes(text):
    """[(diameter, x, y, use)] of each round hole in a KiCad Excellon file, in file order."""
    tools, tool, pending, out = {}, None, "", []
    for line in text.splitlines():
        if m := re.fullmatch(r";\s*#@! TA\.AperFunction,(.+)", line):
            pending = m[1].split(",")[-1].strip()
        elif m := re.fullmatch(r"T(\d+)C([\d.]+)", line):
            tools[m[1]] = (float(m[2]), pending)
            pending = ""
        elif m := re.fullmatch(r"T(\d+)", line):
            tool = tools.get(m[1])
        elif m := re.fullmatch(r"(G0[01])?X([-\d.]+)Y([-\d.]+)", line):
            if m[1] is None:
                if tool is None:
                    raise SystemExit(f"fab_check.py: hole without a tool: {line}")
                out.append((tool[0], float(m[2]), float(m[3]), tool[1]))
        elif not re.match(r";|M48$|M30$|M1[56]$|G05$|G90$|%$|FMAT|METRIC$", line):
            raise SystemExit(f"fab_check.py does not know this drill line: {line}")
    return out


def strokes(text):
    """[(width, x, y)] of each drawn line and arc in a KiCad Gerber file, by its end point. Filled areas (G36 to G37) and
    clear objects (LPC) are not lines."""
    if "%FSLAX46Y46*%" not in text or "%MOMM*%" not in text:
        raise SystemExit("fab_check.py: this Gerber file is not in mm with 6 decimals")
    tools = {n: float(d) for n, d in re.findall(r"^%ADD(\d+)C,([\d.]+)\*%$", text, re.M)}
    tool, dark, area, out = None, True, False, []
    for line in text.splitlines():
        if m := re.fullmatch(r"D(\d\d+)\*", line):
            tool = m[1]
        elif line in ("%LPD*%", "%LPC*%"):
            dark = line == "%LPD*%"
        elif line in ("G36*", "G37*"):
            area = line == "G36*"
        elif line.endswith("D01*") and dark and not area:
            m = re.match(r"(?:G0[123])?X(-?\d+)Y(-?\d+)", line)
            if not m or tool not in tools:
                raise SystemExit(f"fab_check.py does not know this Gerber line: {line}")
            out.append((tools[tool], int(m[1]) / 1e6, int(m[2]) / 1e6))
    return out


def pads(text, mask):
    """The pads in a copper file: flashed, and open in the mask. Vias are covered, and the logo's copper is not flashed."""
    from gerbonara import GerberFile
    from gerbonara.utils import MM

    flashes = [o for o in GerberFile.from_string(text).objects if type(o).__name__ == "Flash"]
    merged = [unary_union([shape(p) for p in o.to_primitives(unit=MM)]) for o in flashes]
    return [p for p in merged if mask.covers(p.centroid)]


def missing(names):
    """The order files absent from names, sorted."""
    have = set(names)
    return sorted(n for n in ORDER_FILES if n not in have)


def narrow(solid, limit):
    """Places where the space around `solid` is narrower than limit: [(kind, width, length, x, y)]."""
    near = solid.buffer(2 * EPS)
    r = limit / 2 - EPS / 2
    out = []
    for patch in polygons(solid.buffer(r, quad_segs=32).buffer(-r - 1e-4, quad_segs=32).difference(solid)):
        if patch.area < 1e-5:
            continue
        mouths = patch.boundary.difference(near)
        sides = polygons(patch.boundary.intersection(near).buffer(3 * EPS))
        at = patch.representative_point()
        if len(sides) > 1:
            width = min(a.distance(b) for i, a in enumerate(sides) for b in sides[:i]) + 6 * EPS
            out.append(("gap", width, 0, at.x, at.y))
        elif mouths.length < EPS:
            corners = list(patch.minimum_rotated_rectangle.exterior.coords)
            length = max(math.dist(*corners[:2]), math.dist(*corners[1:3]))
            out.append(("pinhole", 2 * maximum_inscribed_circle(patch, tolerance=EPS).length, length, at.x, at.y))
        else:
            depth = max(Point(c).distance(mouths) for c in patch.exterior.coords)
            # A wedge between two tracks ends in a point: its deeper half has at most a quarter of the area. A slit's has half.
            deeper = patch.difference(mouths.buffer(depth / 2)).area / patch.area
            out.append(("slit" if deeper > 0.35 else "corner", 0, depth, at.x, at.y))
    return out


def bad(hits, any_pinhole=False):
    """The hits that fail. In a copper bridge every pinhole of the background is a loose speck, so it counts."""
    long = lambda kind, size: kind == "slit" and size >= DEEP or kind == "pinhole" and (size >= DEEP or any_pinhole)
    return [h for h in hits if h[0] == "gap" or long(h[0], h[2]) and (h[0] == "slit" or h[1] >= SMALL)]


def around(solid):
    """What is not solid, so that narrow() measures the solid itself."""
    return box(*solid.bounds).buffer(1).difference(solid)


def share(copper, edge):
    """Copper in % of the board area. edge: the drawn outline. The board is the largest hole in it, less the closed cut-outs in that."""
    lines = polygons(edge)
    holes = sorted((Polygon(h) for p in lines for h in p.interiors), key=lambda h: h.area)
    if not holes or not all(p.interiors for p in lines):  # an open outline beside a closed cut-out
        raise SystemExit("fab_check.py: the outline in Edge_Cuts.gm1 is missing or not closed")
    return 100 * copper.area / holes[-1].difference(unary_union(holes[:-1])).area


def has_content(text):
    """Whether a Gerber file has a line that draws an object."""
    return any("D01*" in line or "D03*" in line for line in text.splitlines())


def empty(files):
    """The order files among those that should draw something that have no line that does."""
    return sorted(n for n in ("F_Paste.gtp", "F_Silkscreen.gto", "B_Silkscreen.gbo") if not has_content(files[n]))


def read(files):
    """The files that check() judges, as shapes, slots and holes. files: {name after the last dash: text}."""
    layers = {n: layer(files[n]) for n in ("F_Cu.gtl", "F_Mask.gts", "B_Cu.gbl", "B_Mask.gbs", "F_Paste.gtp", "Edge_Cuts.gm1", "F_Silkscreen.gto", "B_Silkscreen.gbo")}
    return layers | {n: slots(files[n]) for n in ("PTH.drl", "NPTH.drl")} | {
        "holes": holes(files["PTH.drl"]),
        "empty": empty(files),
        "F lines": strokes(files["F_Silkscreen.gto"]), "B lines": strokes(files["B_Silkscreen.gbo"]),
        "F pads": pads(files["F_Cu.gtl"], layers["F_Mask.gts"]), "B pads": pads(files["B_Cu.gbl"], layers["B_Mask.gbs"]),
    }


def check(files):
    """[(rule, limit, source, [finding])]. files: what read() returns. This part does not need gerbonara."""
    place = lambda hits: [f"{k} {f'{w:.3f} wide' if w else f'{size:.2f} deep'} at ({x:.2f}, {-y:.2f})" for k, w, size, x, y in hits]
    out = []
    for name, copper, mask in (("F", "F_Cu.gtl", "F_Mask.gts"), ("B", "B_Cu.gbl", "B_Mask.gbs")):
        cu = files[copper]
        percent, least = share(cu, files["Edge_Cuts.gm1"]), COPPER_SHARE[name]
        out.append((f"{name}.Cu copper, % of the board", least, f"measured {percent:.1f}, see COPPER_SHARE", [f"{percent:.1f} %: less copper than expected, a pour may be missing"] if percent < least else []))
        out.append((f"{name}.Cu space inside one net", COPPER, JLC, place(bad(narrow(cu, COPPER)))))
        out.append((f"{name}.Cu copper bridge or speck", COPPER, JLC, place(bad(narrow(around(cu), COPPER), True))))
        webs = [h for h in narrow(files[mask], MASK_WEB) if h[0] == "gap"]
        out.append((f"{name}.Mask web between openings", MASK_WEB, JLC, place(webs)))
    for name, silk, mask in (("F", "F_Silkscreen.gto", "F_Mask.gts"), ("B", "B_Silkscreen.gbo", "B_Mask.gbs")):
        thin = [f"{w:g} wide, to ({x:.2f}, {-y:.2f})" for w, x, y in files[f"{name} lines"] if w < SILK_LINE - EPS]
        near = [(p.distance(files[silk]), p.centroid) for p in files[f"{name} pads"]] if files[silk] else []
        out.append((f"{name}.Silkscreen line width", SILK_LINE, JLC, thin))
        lost = ["no pads found, but the mask has openings"] if files[mask] and not files[f"{name} pads"] else []
        out.append((f"{name}.Silkscreen to pad", SILK_PAD, JLC, lost + [f"{d:.3f} from the pad at ({c.x:.2f}, {-c.y:.2f})" for d, c in near if d < SILK_PAD - EPS]))
    plated, cut = files["PTH.drl"], files["NPTH.drl"]
    where = lambda s: f"{s[0]:g} x {s[1]:g} at ({s[2]:.2f}, {-s[3]:.2f})"
    out += [
        ("plated slot width", SLOT_WIDTH, JLC, [where(s) for s in plated if s[0] < SLOT_WIDTH - EPS]),
        ("plated slot length / width", SLOT_RATIO, JLC, [where(s) for s in plated if s[1] / s[0] < SLOT_RATIO - EPS]),
        ("unplated slot width", CUT_WIDTH, JLC, [where(s) for s in cut if s[0] < CUT_WIDTH - EPS]),
    ]
    outside, hidden = [], []
    for name, copper, mask in (("F", "F_Cu.gtl", "F_Mask.gts"), ("B", "B_Cu.gbl", "B_Mask.gbs")):
        cu, opening = files[copper].buffer(EPS), files[mask].buffer(EPS)
        for diameter, x, y, use in files["holes"]:
            disc = Point(x, y).buffer(diameter / 2, quad_segs=64)
            if not cu.covers(disc):
                outside.append(f"{name}.Cu: {diameter:g} at ({x:.2f}, {-y:.2f})")
            if use == "ComponentDrill" and diameter > SOLDER_HOLE and not opening.covers(disc):
                hidden.append(f"{name}.Mask: {diameter:g} at ({x:.2f}, {-y:.2f})")
    out.append(("order file without content", 0, "ours", [f"{n} is empty" for n in files["empty"]]))
    out.append(("plated hole outside copper", 0, "ours", outside))
    out.append(("solder hole under mask", 0, "ours", hidden))
    front = files["F_Mask.gts"].buffer(EPS)
    paste = []
    for p in polygons(files["F_Paste.gtp"]):
        area = p.difference(front).area
        if area > 0.0001:
            at = p.representative_point()
            paste.append(f"{area:.3f} mm2 at ({at.x:.2f}, {-at.y:.2f})")
    out.append(("paste under mask", 0, "ours", paste))
    return out


def main():
    with zipfile.ZipFile(sys.argv[1]) as z:
        named = [n for n in z.namelist() if "drl_map" not in n]
        lost = missing(n.rsplit("-", 1)[1] for n in named)
        if lost:
            sys.exit("fab_check.py: the zip has no " + ", ".join(lost))
        rows = check(read({n.rsplit("-", 1)[1]: z.read(n).decode() for n in named}))
    for rule, limit, source, found in rows:
        print(f"{'FAIL' if found else 'ok':5}{rule:32} at least {limit:g}  ({source})")
        print("".join(f"       {f}\n" for f in found), end="")
    if any(found for *_, found in rows):
        sys.exit("FAB CHECK FAILED")
    print("FAB CHECK: the order files pass")


if __name__ == "__main__":
    main()
