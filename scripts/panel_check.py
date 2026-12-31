# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Check the board against the panel and its edges, which DRC cannot see.

Prints one line for each finding. Runs inside KiCad's Python (via check.py):
  panel_check.py calclock.kicad_pcb

The panel zones are the assumed values in panel-verification.md, scaled from a
photo (+/-1 mm). When a real panel is measured, update them in both places.
Coordinates are panel rear-view millimetres, as in layout-notes.md.
"""

import math
import sys

import pcbnew
from pcbnew import ToMM as T

J4_PIN1, J4_TOL = (38.1, 32.7), 0.2
INSERTS, INSERT_TOL = {"H1": (16.6, 6.7), "H2": (16.6, 73.3), "H3": (67.1, 73.3), "H4": (92.4, 6.7)}, 0.1
# A plastic stud of the panel frame goes through this hole of the board. No part body within STUD_GAP of the hole.
STUD, STUD_TOL, STUD_MM, STUD_GAP = {"H5": (6.7, 55.5)}, 0.1, 5.2, 0.5
STUD_LEFT_DOWN = 0.3  # the stud may stand this far left of the hole's middle, and this far below it. STUD_TOL: right and up
OPENING = (9.4, 14, 150.6, 66)  # frame opening: left, top, right, bottom
OPENING_GAP = 1.4  # pin tails to frame
SHROUD = (32.9, 25.4, 45.9, 57.8)  # panel HUB75 header
SHROUD_GAP = 1.1  # J2 tails to shroud: its right edge may reach x 47.0
PLUG_5V, PLUG_GAP = (67.4, 30, 89, 52), 0.5  # panel 5 V connector to board edge
EDGE_GAP = 1.0  # part body (Fab outline) to board edge: our floor
# JLCPCB's assembly terms, "Notes on DFM" 3 (read Dec 26, 2026): body to board edge at least 2.5.
# A part nearer than that is listed here with the reason why it stays.
JLC_EDGE_GAP = 2.5
NEAR_EDGE = {
    "SW1": "USER button at the left edge, pressed from the side",
    "C7": "at U3's supply pin; the EN track is below",
}
# Plated holes with nothing below the board. U3: thermal vias. J1: HRO's drawing (LCSC
# C165948) gives the shell tabs as 1.01 +/-0.10, so they end inside the 1.6 board.
NO_TAILS = ("U3", "J1")
# These must cross one edge: the USB plug and the USER button are used from outside, and
# the antenna needs open space. Side, and how far the Fab outline passes the edge.
AT_EDGE, AT_EDGE_TOL = {"J1": ("left", 0.3), "SW1": ("left", 0.09), "U3": ("top", 6.0)}, 0.1


def rect(bb):
    return tuple(round(T(v) - 40, 3) for v in (bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom()))


def gap(a, b):
    """Distance between two rectangles; 0 if they touch or overlap."""
    return math.hypot(max(0, a[0] - b[2], b[0] - a[2]), max(0, a[1] - b[3], b[1] - a[3]))


def check(b):
    out = []
    poly = pcbnew.SHAPE_POLY_SET()
    if not b.GetBoardPolygonOutlines(poly, False) or poly.OutlineCount() == 0:
        return ["the board outline is not closed"]
    fps = {f.GetReference(): f for f in b.GetFootprints()}
    pos = lambda v: (T(v.x) - 40, T(v.y) - 40)
    # Edges as thin rectangles, those of windows too. The outline has only straight, axis-aligned sides.
    edges = []
    for line in (poly.Outline(0), *(poly.Hole(0, i) for i in range(poly.HoleCount(0)))):
        pts = [pos(v) for v in line.CPoints()]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
            assert min(abs(x0 - x1), abs(y0 - y1)) < 0.001, "outline is not axis-aligned; extend panel_check.py"
            edges.append((min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)))
    middle = lambda r: pcbnew.VECTOR2I_MM((r[0] + r[2]) / 2 + 40, (r[1] + r[3]) / 2 + 40)
    on_board = lambda r: poly.Contains(middle(r))

    d = math.dist(pos(fps["J4"].FindPadByNumber("1").GetPosition()), J4_PIN1)
    if d > J4_TOL:
        out.append(f"J4 pin 1 is {d:.2f} mm from the panel header")
    for holes, what in ((INSERTS, "insert"), (STUD, "stud")):
        for ref, want in holes.items():
            if ref not in fps:
                out.append(f"{ref} is missing: the hole for the panel {what} at ({want[0]}, {want[1]})")
                continue
            at = pos(fps[ref].GetPosition())
            if what == "insert":
                d = math.dist(at, want)
                if d > INSERT_TOL:
                    out.append(f"{ref} is {d:.2f} mm from the panel {what}")
                continue
            # Stud minus hole, not hole minus stud: x below 0 is a stud left of the hole's middle, y above 0 one below it
            x, y = (round(s - h, 3) + 0.0 for s, h in zip(want, at))  # + 0.0: no -0.00
            if math.hypot(max(x, 0), min(y, 0)) > STUD_TOL or max(-x, y) > STUD_LEFT_DOWN:
                out.append(f"{ref}: the panel stud is off its middle by x {x:+.2f}, y {y:+.2f} mm")
    for ref, f in sorted(fps.items()):
        if f.IsFlipped() and ref != "J4":
            out.append(f"{ref} is on the panel side; only J4 may be")
        for q in f.Pads():
            if q.GetAttribute() != pcbnew.PAD_ATTRIB_PTH or ref in NO_TAILS:
                continue
            r = rect(q.GetBoundingBox())
            at = f"{ref}.{q.GetNumber()} at ({r[0]:.1f}, {r[1]:.1f})"
            m = min(r[0] - OPENING[0], r[1] - OPENING[1], OPENING[2] - r[2], OPENING[3] - r[3])
            if m < OPENING_GAP:
                out.append(f"{at}: pin tail is over the panel frame or less than {OPENING_GAP} mm inside its opening ({m:.2f})")
            if ref != "J4" and gap(r, SHROUD) < SHROUD_GAP:
                out.append(f"{at}: pin tail {gap(r, SHROUD):.2f} mm from the panel header, need {SHROUD_GAP}")
        fab = [
            g.GetBoundingBox()
            for g in f.GraphicalItems()
            if g.GetLayer() in (pcbnew.F_Fab, pcbnew.B_Fab) and g.GetClass() == "PCB_SHAPE"
        ]
        if not fab:
            if not ref.startswith(("TP", "H")):
                out.append(f"{ref} has no Fab outline, so its edge gap is unchecked")
            continue
        body = fab[0]
        for bb in fab[1:]:
            body.Merge(bb)
        body = rect(body)
        for x, y in STUD.values():
            d = gap(body, (x, y, x, y)) - STUD_MM / 2
            if d < STUD_GAP:
                out.append(f"{ref} body is {d:.2f} mm from the stud hole, need {STUD_GAP}")
        near = edges
        if ref in AT_EDGE:
            side, want = AT_EDGE[ref]
            i = ("left", "top").index(side)
            edge = min(e[i] for e in edges)
            if abs(edge - body[i] - want) > AT_EDGE_TOL:
                out.append(f"{ref} is {edge - body[i]:.2f} mm past the {side} board edge, need {want}")
            near = [e for e in edges if not e[i] == e[i + 2] == edge]  # the other edges still need the gap
        m = min(gap(body, e) for e in near) if on_board(body) else 0.0  # 0: in a window, or beside the board
        if m < EDGE_GAP:
            out.append(f"{ref} body is {m:.2f} mm from the board edge, need {EDGE_GAP}")
        elif m < JLC_EDGE_GAP and ref not in NEAR_EDGE:
            out.append(f"{ref}: {m:.2f} mm to the board edge, JLCPCB asks for {JLC_EDGE_GAP}; move it or give a reason in NEAR_EDGE")
        if ref[0] == "C" and len(f.Pads()) == 2:  # board flex cracks a ceramic capacitor that stands end-on to the edge
            (ax, ay), (bx, by) = (pos(q.GetPosition()) for q in f.Pads())
            flat = abs(ax - bx) > abs(ay - by)
            for e in near:
                if gap(body, e) < JLC_EDGE_GAP and flat != (e[1] == e[3]):
                    out.append(f"{ref}: end-on to a board edge {gap(body, e):.2f} mm away; turn it to lie along the edge")
    m = 0.0 if on_board(PLUG_5V) else min(gap(PLUG_5V, e) for e in edges)  # 0: the board is where the connector stands
    if m < PLUG_GAP - 0.001:
        out.append(f"board edge is {m:.2f} mm from the panel 5 V connector, need {PLUG_GAP}")
    return out


if __name__ == "__main__":
    print("\n".join(check((pcbnew.LoadBoard(sys.argv[1]) or sys.exit(f"KiCad cannot load {sys.argv[1]}")))))
