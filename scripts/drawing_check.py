#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# ///
"""Report schematic wires drawn through symbol bodies.

Usage:
  uv run scripts/drawing_check.py

Reads the schematic sheets in the repository root and prints every wire that
passes through the body box of a placed symbol. Reports only: never fails.
Needs no KiCad or extra packages.
"""

import math
import sys
from pathlib import Path

from sexpr import kids, props, sexpr

ROOT = Path(__file__).resolve().parent.parent


def _xy(node):
    return float(node[1]), float(node[2])


def _transform(x, y, at, mirror):
    """A library point on the sheet, as placed at (X, Y, angle) and mirrored."""
    x, y = float(x), float(y)
    X, Y = float(at[1]), float(at[2])
    angle = float(at[3]) if len(at) > 3 else 0.0
    y = -y
    angle %= 360
    if angle == 0:
        ca, sa = 1.0, 0.0
    elif angle == 90:
        ca, sa = 0.0, 1.0
    elif angle == 180:
        ca, sa = -1.0, 0.0
    elif angle == 270:
        ca, sa = 0.0, -1.0
    else:
        rad = math.radians(angle)
        ca, sa = math.cos(rad), math.sin(rad)
    x, y = x * ca + y * sa, -x * sa + y * ca
    if mirror == "x":
        y = -y
    elif mirror == "y":
        x = -x
    return x + X, y + Y


def body_box(symbol, library):
    """(x0, y0, x1, y1) body box of a placed symbol on the sheet, or None."""
    lib_id_node = kids(symbol, "lib_id")
    if not lib_id_node:
        return None
    entry = library.get(lib_id_node[0][1])
    if entry is None:
        return None
    unit_node = kids(symbol, "unit")
    unit = int(unit_node[0][1]) if unit_node else 1
    style_node = kids(symbol, "body_style")
    style = int(style_node[0][1]) if style_node else 1
    at_node = kids(symbol, "at")
    if not at_node:
        return None
    at = at_node[0]
    mirror_node = kids(symbol, "mirror")
    mirror = mirror_node[0][1] if mirror_node else None

    points = []
    for sub in kids(entry, "symbol"):
        name = sub[1]
        try:
            _, sub_unit, sub_style = name.rsplit("_", 2)
            sub_unit, sub_style = int(sub_unit), int(sub_style)
        except (ValueError, IndexError):
            continue
        if sub_unit not in (0, unit) or sub_style not in (0, style):
            continue
        for g in sub:
            if not isinstance(g, list) or not g:
                continue
            tag = g[0]
            if tag == "rectangle":
                start = kids(g, "start")
                end = kids(g, "end")
                if not start or not end:
                    continue
                x0, y0 = _xy(start[0])
                x1, y1 = _xy(end[0])
                for x, y in ((x0, y0), (x0, y1), (x1, y0), (x1, y1)):
                    points.append(_transform(x, y, at, mirror))
            elif tag == "polyline":
                pts = kids(g, "pts")
                if not pts:
                    continue
                for xy in kids(pts[0], "xy"):
                    points.append(_transform(*_xy(xy), at, mirror))
            elif tag == "circle":
                center = kids(g, "center")
                radius = kids(g, "radius")
                if not center or not radius:
                    continue
                cx, cy = _xy(center[0])
                r = float(radius[0][1])
                sx, sy = _transform(cx, cy, at, mirror)
                points += [(sx - r, sy - r), (sx + r, sy + r)]
            elif tag == "arc":
                start = kids(g, "start")
                mid = kids(g, "mid")
                end = kids(g, "end")
                if not start or not mid or not end:
                    continue
                for node in (start[0], mid[0], end[0]):
                    points.append(_transform(*_xy(node), at, mirror))
    if not points:
        return None
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def _segment_hits(ax, ay, bx, by, x0, y0, x1, y1):
    """True if a positive part of segment AB lies strictly inside the box."""
    dx, dy = bx - ax, by - ay
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, ax - x0), (dx, x1 - ax), (-dy, ay - y0), (dy, y1 - ay)):
        if p == 0:
            if q < 0:
                return False
        else:
            r = q / p
            if p > 0:
                if r < t1:
                    t1 = r
            elif r > t0:
                t0 = r
    if t1 <= t0:
        return False
    t = (t0 + t1) / 2
    mx, my = ax + dx * t, ay + dy * t
    eps = 1e-9
    return x0 + eps < mx < x1 - eps and y0 + eps < my < y1 - eps


def crossings(sheet):
    """(reference, start, end) for each wire through a placed symbol body."""
    libs = kids(sheet, "lib_symbols")
    library = {e[1]: e for e in kids(libs[0], "symbol")} if libs else {}
    symbols = []
    for symbol in kids(sheet, "symbol"):
        ref = props(symbol).get("Reference", "")
        if not ref or ref.startswith("#"):
            continue
        box = body_box(symbol, library)
        if box is not None:
            symbols.append((ref, box))

    found = []
    for wire in kids(sheet, "wire"):
        pts = kids(wire, "pts")
        if not pts:
            continue
        xys = kids(pts[0], "xy")
        if len(xys) < 2:
            continue
        points = [_xy(xy) for xy in xys]
        for ref, (x0, y0, x1, y1) in symbols:
            bx0, by0, bx1, by1 = x0 + 0.01, y0 + 0.01, x1 - 0.01, y1 - 0.01
            if bx1 <= bx0 or by1 <= by0:
                continue
            if any(
                _segment_hits(ax, ay, bx, by, bx0, by0, bx1, by1)
                for (ax, ay), (bx, by) in zip(points, points[1:])
            ):
                found.append((ref, points[0], points[-1]))
    return found


def report(root):
    """(failed, text) in the same shape as the other checks in check.py."""
    lines = []
    for sheet_path in sorted(Path(root).glob("*.kicad_sch")):
        sheet = sexpr(sheet_path.read_text())
        for ref, (ax, ay), (bx, by) in crossings(sheet):
            lines.append(
                f"  {sheet_path.name}: wire ({ax:g}, {ay:g}) to ({bx:g}, {by:g}) through {ref}"
            )
    if not lines:
        return False, "DRAWING: 0 wires through a symbol"
    return False, "\n".join(
        [f"DRAWING: {len(lines)} wires through a symbol (report only)", *lines]
    )


def main():
    _, text = report(ROOT)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
