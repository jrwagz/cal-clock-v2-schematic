# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Stage 4: add GND return vias at layer changes and stitching vias, then fill.

Usage (normally via run.py): stitch.py in.kicad_pcb out.kicad_pcb [--avoid-names] [--beside NETS] [--cut-necks]
--avoid-names puts no via under a printed name
--beside puts vias along both sides of the tracks of these nets (a regular expression): only a ground strip with vias
carries return current, and so lowers the noise between its neighbours
--cut-necks cuts gaps that no fab can etch out of the ground pours
"""

import math
import re
import sys

import pcbnew
from common import Board, F, is_via, xy

RETURN_MAX = 2.4  # furthest a return via may be from the signal via it serves
EDGE_PITCH = 5.0  # minimum spacing to other GND vias along the board edge
FIELD_PITCH = 4.5  # same, for the interior
NARROW = 0.1  # the narrowest gap that a fab makes (fab_check.py)
BESIDE_PITCH = 1.5  # same, along the nets of --beside

B = Board(sys.argv[1])
if "--avoid-names" in sys.argv:
    B.avoid_names()
holes = [(p[8], p[9]) for p in B.pads if p[4] == "GND" and p[7]]


def gnd():
    return [(x, y) for x, y, n in B.vias if n == "GND"] + holes


def nearest(p):
    return min(math.dist(p, g) for g in gnd())


def fits(x, y):
    return B.gnd_via_fits(x, y, clear=0.21, track_extra=0.1, own_pad=0.2)


ring = sorted((math.hypot(i, j) * 0.2, i * 0.2, j * 0.2) for i in range(-12, 13) for j in range(-12, 13))
counts, missing = [len(gnd())], []
# Sorted, because KiCad orders items by random UUID.
served = sorted((*xy(t.GetPosition()), t.GetNetname()) for t in B.b.GetTracks() if is_via(t))
for x, y, net in served:
    if net in ("GND", "+5V", "+5V_PANEL", "VBUS_RAW"):
        continue
    if nearest((x, y)) < 1.6:
        continue
    for r, dx, dy in ring:
        if 0.8 <= r <= RETURN_MAX and fits(x + dx, y + dy):
            B.via("GND", x + dx, y + dy)
            break
    else:
        missing.append(f"{net} ({x:.1f}, {y:.1f})")
counts.append(len(gnd()))
if "--beside" in sys.argv:
    nets = re.compile(sys.argv[sys.argv.index("--beside") + 1])
    for x0, y0, x1, y1, half, net, _ in sorted(t for t in B.tracks if nets.search(t[5])):
        length = math.dist((x0, y0), (x1, y1))
        for i in range(int(length / 0.5) + 1 if length else 0):
            for side in (-1, 1):
                for off in (0.35, 0.5, 0.7):  # from the edge of the track to the edge of the via
                    d = side * (half + off + 0.3) / length
                    x, y = x0 + (x1 - x0) * i * 0.5 / length - (y1 - y0) * d, y0 + (y1 - y0) * i * 0.5 / length + (x1 - x0) * d
                    if nearest((x, y)) > BESIDE_PITCH and fits(x, y):
                        B.via("GND", x, y)
                        break
counts.append(len(gnd()))
for line in B.rings:
    for (x0, y0), (x1, y1) in zip(line, line[1:] + line[:1]):
        length = math.dist((x0, y0), (x1, y1))
        k = int(length / 2)
        for i in range(k + 1):
            # 1 mm in from the edge; the outline runs clockwise on screen
            x = x0 + (x1 - x0) * i / k - (y1 - y0) / length
            y = y0 + (y1 - y0) * i / k + (x1 - x0) / length
            if fits(x, y) and nearest((x, y)) > EDGE_PITCH:
                B.via("GND", x, y)
counts.append(len(gnd()))
left, top = min(p[0] for p in B.ol), min(p[1] for p in B.ol)
right, bottom = max(p[0] for p in B.ol), max(p[1] for p in B.ol)
for i in range(int((right - left) / 6.3) + 1):
    for j in range(int((bottom - top) / 6.3) + 1):
        x, y = left + 3 + 6.3 * i, top + 3 + 6.3 * j
        for _, dx, dy in ring:
            if fits(x + dx, y + dy):
                if nearest((x + dx, y + dy)) > FIELD_PITCH:
                    B.via("GND", x + dx, y + dy)
                break
counts.append(len(gnd()))
print(
    f"GND vias: {counts[0]} at pads and in plated holes, then {counts[1] - counts[0]} return, "
    f"{counts[2] - counts[1]} beside, {counts[3] - counts[2]} edge, {counts[4] - counts[3]} interior"
)
print(f"No new return via fits within {RETURN_MAX} mm of:", ", ".join(missing) or "none")


def necks(zone):
    """Places where two tongues of a filled pour end closer than NARROW: no fab etches that gap. DRC does not see it, fab_check.py does."""
    fill = pcbnew.SHAPE_POLY_SET(zone.GetFilledPolysList(zone.GetLayer()))
    fill.Simplify()
    gaps = pcbnew.SHAPE_POLY_SET(fill)
    for grow in (NARROW / 2, -NARROW / 2):
        gaps.Inflate(F(grow), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, F(0.002))
    gaps.BooleanSubtract(fill)
    out = []
    for i in range(gaps.OutlineCount()):
        gap = gaps.COutline(i)
        if gap.Area() < F(0.01) * F(0.1):
            continue
        sides = pcbnew.SHAPE_POLY_SET()  # ground on two separate sides of it: a gap. On one side only: a corner
        sides.AddOutline(gap)
        sides.Inflate(F(0.005), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, F(0.002))
        sides.BooleanIntersection(fill)
        if sides.OutlineCount() > 1:
            out.append(gap.BBox().Centre())
    return out


cut = []
for _ in range(3 if "--cut-necks" in sys.argv else 0):
    pcbnew.ZONE_FILLER(B.b).Fill(B.b.Zones())
    found = [(z, p) for z in B.b.Zones() if z.GetNetname() == "GND" and not z.GetIsRuleArea() for p in necks(z)]
    for z, p in found:
        hole = pcbnew.SHAPE_POLY_SET()
        pcbnew.SHAPE_CIRCLE(p, F(0.25)).TransformToPolygon(hole, F(0.005), pcbnew.ERROR_OUTSIDE)
        z.Outline().BooleanSubtract(hole)
        z.Outline().Fracture()  # a zone outline has no holes
        cut.append(f"({xy(p)[0]:.1f}, {xy(p)[1]:.1f})")
    if not found:
        break
print("Necks cut out of the ground pours:", ", ".join(cut) or "none")
B.save(sys.argv[2], fill=True)
