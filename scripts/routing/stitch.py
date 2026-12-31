# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Stage 4: add GND return vias at layer changes and stitching vias, then fill.

Usage (normally via run.py): stitch.py in.kicad_pcb out.kicad_pcb [--avoid-names] [--beside NETS] [--cut-necks] [--islands]
--avoid-names puts no via under a printed name
--beside puts vias along both sides of the tracks of these nets (a regular expression): only a ground strip with vias
carries return current, and so lowers the noise between its neighbours
--islands joins pieces of the front ground that KiCad would leave out: a via in each, down to the ground on the back
--cut-necks cuts gaps that no fab can etch out of the pours
"""

import math
import re
import sys

import pcbnew
from common import Board, F, F_Cu, V, is_via, xy

RETURN_MAX = 2.4  # furthest a return via may be from the signal via it serves
EDGE_PITCH = 5.0  # minimum spacing to other GND vias along the board edge
FIELD_PITCH = 4.5  # same, for the interior
NARROW = 0.1  # the narrowest gap that a fab makes (fab_check.py)
ISLAND = 1.0  # mm2. A smaller piece of ground is not worth a via
BESIDE_PITCH = 1.5  # same, along the nets of --beside

B = Board(sys.argv[1])
if "--avoid-names" in sys.argv:
    B.avoid_names()
holes = [(p[8], p[9]) for p in B.pads if p[4] == "GND" and p[7]]


def gnd():
    return [(x, y) for x, y, n in B.vias if n == "GND"] + holes


def nearest(p):
    return min(math.dist(p, g) for g in gnd())


def fits(x, y, track_extra=0.1):
    return B.gnd_via_fits(x, y, clear=0.21, track_extra=track_extra, own_pad=0.2)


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
                # From the edge of the track to the edge of the via. The last fits between lines 1.27 mm apart, the pitch of the chips' pins
                for off in (0.35, 0.5, 0.7, 0.22):
                    d = side * (half + off + 0.3) / length
                    x, y = x0 + (x1 - x0) * i * 0.5 / length - (y1 - y0) * d, y0 + (y1 - y0) * i * 0.5 / length + (x1 - x0) * d
                    if nearest((x, y)) > BESIDE_PITCH and fits(x, y, track_extra=0):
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


def lost(zone):
    """The pieces of a ground pour that KiCad leaves out because nothing joins them."""
    kept = pcbnew.SHAPE_POLY_SET(zone.GetFilledPolysList(zone.GetLayer()))
    zone.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_NEVER)
    pcbnew.ZONE_FILLER(B.b).Fill(B.b.Zones())
    pieces = pcbnew.SHAPE_POLY_SET(zone.GetFilledPolysList(zone.GetLayer()))
    zone.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    pieces.BooleanSubtract(kept)
    return [p for i in range(pieces.OutlineCount()) if (p := pcbnew.SHAPE_POLY_SET(pieces.UnitSet(i))).Area() >= F(1) * F(ISLAND)]


def join(piece):
    """A ground via in the piece, near its middle. False if none fits."""
    box = piece.BBox()
    (x0, y0), (x1, y1), (mx, my) = xy(box.GetOrigin()), xy(box.GetEnd()), xy(box.Centre())
    spots = ((x0 + i * 0.2, y0 + j * 0.2) for i in range(int((x1 - x0) / 0.2) + 1) for j in range(int((y1 - y0) / 0.2) + 1))
    for x, y in sorted(spots, key=lambda s: (round(math.dist(s, (mx, my)), 6), s)):
        if piece.Contains(V(x, y)) and fits(x, y):
            B.via("GND", x, y)
            return True
    return False


if "--islands" in sys.argv:
    pcbnew.ZONE_FILLER(B.b).Fill(B.b.Zones())
    pieces = [p for z in B.b.Zones() if z.GetNetname() == "GND" and not z.GetIsRuleArea() and z.IsOnLayer(F_Cu) for p in lost(z)]
    print(f"Islands of the front ground: {sum(map(join, pieces))} of {len(pieces)} joined by a via")


def necks(zone):
    """The gaps where a filled pour ends closer than NARROW to itself or to other copper of its net: no fab etches them.
    DRC does not see them, fab_check.py does."""
    fill = pcbnew.SHAPE_POLY_SET(zone.GetFilledPolysList(zone.GetLayer()))
    for c in [*B.b.GetTracks(), *B.b.GetPads()]:
        if c.GetNetname() == zone.GetNetname() and c.IsOnLayer(zone.GetLayer()):
            c.TransformShapeToPolygon(fill, zone.GetLayer(), 0, F(0.005), pcbnew.ERROR_INSIDE)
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
            out.append(pcbnew.SHAPE_POLY_SET(gap))
    return out


cut = []
for _ in range(3 if "--cut-necks" in sys.argv else 0):
    pcbnew.ZONE_FILLER(B.b).Fill(B.b.Zones())
    found = [(z, p) for z in B.b.Zones() if not z.GetIsRuleArea() for p in necks(z)]
    for z, hole in found:
        x, y = xy(hole.BBox().Centre())
        hole.Inflate(F(0.2), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, F(0.005))
        z.Outline().BooleanSubtract(hole)
        z.Outline().Fracture()  # a zone outline has no holes
        cut.append(f"{z.GetZoneName()} ({x:.1f}, {y:.1f})")
    if not found:
        break
print("Necks cut out of the pours:", ", ".join(cut) or "none")
B.save(sys.argv[2], fill=True)
