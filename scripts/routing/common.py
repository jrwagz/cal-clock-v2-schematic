# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Helpers shared by the scripts that run inside KiCad's Python.

All coordinates are KiCad sheet millimetres. Subtract (40, 40) to get the
panel rear-view coordinates used in layout-notes.md.
"""

import math
import sys

import pcbnew
from pcbnew import B_Cu, F_Cu, In1_Cu, In2_Cu
from pcbnew import FromMM as F
from pcbnew import ToMM as T

COPPER = {"F": F_Cu, "1": In1_Cu, "2": In2_Cu, "B": B_Cu}
VIA_D, VIA_H = 0.6, 0.3  # standard via: pad and drill diameter
SCREWS = ("H1", "H2", "H3", "H4")
SCREW_KEEPOUT = 3.3  # mm radius. The DRC rule "screw head" keeps 3.4, since the holes are 3.4 wide


def V(x, y):
    return pcbnew.VECTOR2I(F(x), F(y))


def xy(v):
    return T(v.x), T(v.y)


def is_via(t):
    return t.GetClass() == "PCB_VIA"


def edge_rings(b):
    """The closed lines of the board edge: the outline, then each window in it. Drilled holes are not here.

    Each starts at its top-left corner. The outline runs clockwise on screen and a window the other way
    round, so the board is always on the same side of the line.
    """
    p = pcbnew.SHAPE_POLY_SET()
    b.GetBoardPolygonOutlines(p, False)
    out = []
    for n, c in enumerate([p.Outline(0), *(p.Hole(0, i) for i in range(p.HoleCount(0)))]):
        pts = [tuple(round(c, 3) for c in xy(v)) for v in c.CPoints()]
        if (sum(a[0] * c[1] - c[0] * a[1] for a, c in zip(pts, pts[1:] + pts[:1])) < 0) == (n == 0):
            pts.reverse()
        i = pts.index(min(pts, key=lambda q: q[0] + q[1]))
        out.append(pts[i:] + pts[:i])
    return out[:1] + sorted(out[1:])


def outline(b):
    """Board outline, clockwise as drawn on screen, from the top-left corner."""
    return edge_rings(b)[0]


def inside(p, x, y):
    r = False
    for (a, c), (d, e) in zip(p, p[-1:] + p[:-1]):
        if (c > y) != (e > y) and x < (d - a) * (y - c) / (e - c) + a:
            r = not r
    return r


def edge_dist(rings, x, y):
    """Distance from a point on the board to its nearest edge, windows included. Negative off the board."""
    d = min(seg_dist(x, y, *p, *q) for r in rings for p, q in zip(r, r[1:] + r[:1]))
    return d if inside(rings[0], x, y) and not any(inside(r, x, y) for r in rings[1:]) else -d


def own_clearance(q):
    """The clearance set on a pad itself, in mm. The hole for the panel's stud has one."""
    return T(q.GetLocalClearance() or 0)


def seg_dist(x, y, a, c, d, e):
    n = (d - a) ** 2 + (e - c) ** 2
    t = max(0, min(1, ((x - a) * (d - a) + (y - c) * (e - c)) / n)) if n else 0
    return math.hypot(x - a - t * (d - a), y - c - t * (e - c))


class Board:
    """A pcbnew board plus plain-Python geometry for fast clearance checks."""

    def __init__(self, path):
        self.b = b = pcbnew.LoadBoard(str(path)) or sys.exit(f"KiCad cannot load {path}")
        self.fp = {f.GetReference(): f for f in b.GetFootprints()}
        self.rings = edge_rings(b)
        self.ol = self.rings[0]
        self.pads = []
        for f in b.GetFootprints():
            for q in f.Pads():
                bb, h = q.GetBoundingBox(), q.GetDrillSize()
                ls = [l for l in COPPER.values() if q.IsOnLayer(l)]
                self.pads.append(
                    (
                        T(bb.GetLeft()),
                        T(bb.GetTop()),
                        T(bb.GetRight()),
                        T(bb.GetBottom()),
                        q.GetNetname(),
                        ls,
                        q,
                        T(max(h.x, h.y)) / 2,
                        *xy(q.GetPosition()),
                    )
                )
        self.rules = [z for z in b.Zones() if z.GetIsRuleArea()]
        self.rules += [z for f in b.GetFootprints() for z in f.Zones()]
        self.names = None
        self._least = {}
        self.vias, self.tracks = [], []
        for t in b.GetTracks():
            self._note(t)

    def _note(self, t):
        if is_via(t):
            self.vias.append((*xy(t.GetPosition()), t.GetNetname()))
        else:
            self.tracks.append((*xy(t.GetStart()), *xy(t.GetEnd()), T(t.GetWidth()) / 2, t.GetNetname(), t.GetLayer()))

    def avoid_names(self):
        """From now on no GND via under a printed name on the front: it would be hard to read."""
        self.names = pcbnew.SHAPE_POLY_SET()
        for t in [d for d in self.b.GetDrawings() if d.GetClass() == "PCB_TEXT"] + [f.Reference() for f in self.b.GetFootprints()]:
            if t.GetLayer() == pcbnew.F_SilkS and t.IsVisible():
                t.TransformShapeToPolygon(self.names, pcbnew.F_SilkS, 0, 5000, pcbnew.ERROR_OUTSIDE)

    def clear_copper(self):
        """Delete every track, via and copper pour. Rule areas stay."""
        for t in list(self.b.GetTracks()):
            self.b.Delete(t)
        for z in list(self.b.Zones()):
            if not z.GetIsRuleArea():
                self.b.Delete(z)
        self.vias, self.tracks = [], []

    def net(self, name):
        n = self.b.FindNet(name)
        if not n:
            raise SystemExit(f"No net named {name}")
        return n

    def track(self, net, width, pts, layer=F_Cu):
        for p, q in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(self.b)
            t.SetStart(V(*p))
            t.SetEnd(V(*q))
            t.SetWidth(F(width))
            t.SetLayer(layer)
            t.SetNet(self.net(net))
            self.b.Add(t)
            self._note(t)

    def via(self, net, x, y, inner_pads=True):
        v = pcbnew.PCB_VIA(self.b)
        v.SetPosition(V(x, y))
        v.SetWidth(F(VIA_D))
        v.SetDrill(F(VIA_H))
        v.SetNet(self.net(net))
        if not inner_pads:  # drop the pads on layers where nothing connects, keep F.Cu and B.Cu
            v.SetRemoveUnconnected(True)
            v.SetKeepStartEnd(True)
        self.b.Add(v)
        self._note(v)

    def zone(self, name, net, layer, pts, priority, clearance=0.25, min_width=0.25, spoke=0.5):
        z = pcbnew.ZONE(self.b)
        z.SetZoneName(name)
        ls = pcbnew.LSET()
        ls.AddLayer(layer)
        z.SetLayerSet(ls)
        z.SetNet(self.net(net))
        z.Outline().NewOutline()
        for p in pts:
            z.Outline().Append(V(*p))
        z.SetAssignedPriority(priority)
        z.SetMinThickness(F(min_width))
        z.SetLocalClearance(F(clearance))
        z.SetThermalReliefGap(F(0.3))
        z.SetThermalReliefSpokeWidth(F(spoke))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)  # solid pads: calclock.kicad_dru
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        self.b.Add(z)

    def clearance(self, net, least):
        """The net class clearance, or `least` if that is more."""
        if net and net not in self._least:  # a KiCad lookup is slow, and this runs in the innermost loop
            self._least[net] = T(self.net(net).GetNetClassSlow().GetClearance())
        return max(least, self._least[net]) if net else least

    def gnd_via_fits(self, x, y, clear=0.2, track_extra=0.0, own_pad=0.1, avoid_pours=True):
        """True if a GND via at (x, y) clears everything, including rule areas."""
        r = VIA_D / 2
        if edge_dist(self.rings, x, y) < 0.5 + r:
            return False
        for a, d, n in self.vias:
            if math.hypot(a - x, d - y) < (0.59 if n == "GND" else 2 * r + self.clearance(n, clear)):
                return False
        for a, d, e, g, w, n, _ in self.tracks:
            if n != "GND" and seg_dist(x, y, a, d, e, g) < w + r + self.clearance(n, clear) + track_extra:
                return False
        circle = pcbnew.SHAPE_CIRCLE(V(x, y), F(r))
        if self.names is not None and self.names.Collide(circle, 0):
            return False
        for a, d, e, g, n, ls, q, h, px, py in self.pads:
            if a - 1 < x < e + 1 and d - 1 < y < g + 1:
                c = F(own_pad if n == "GND" else self.clearance(n, clear))
                if any(q.GetEffectiveShape(l).Collide(circle, c) for l in ls):
                    return False
                if h and math.hypot(px - x, py - y) < h + r + max(0.26, own_clearance(q)):
                    return False
        keep = list(self.rules)
        if avoid_pours:
            keep += [z for z in self.b.Zones() if not z.GetIsRuleArea() and z.GetNetname() != "GND"]
        return not any(z.Outline().Collide(V(x, y), F(r)) for z in keep)

    def gnd_track_fits(self, x0, y0, x1, y1, width, clear=0.2):
        s = pcbnew.SHAPE_SEGMENT(V(x0, y0), V(x1, y1), F(width))
        if any(
            n != "GND" and F_Cu in ls and q.GetEffectiveShape(F_Cu).Collide(s, F(max(self.clearance(n, clear), own_clearance(q))))
            for *_, n, ls, q, _h, _x, _y in self.pads
        ):
            return False
        if any(z.Outline().Collide(pcbnew.SEG(V(x0, y0), V(x1, y1)), F(width / 2)) for z in self.rules):
            return False
        return not any(
            t.GetNetname() != "GND" and t.IsOnLayer(F_Cu) and t.GetEffectiveShape().Collide(s, F(self.clearance(t.GetNetname(), clear)))
            for t in self.b.GetTracks()
        )

    def save(self, path, fill=False):
        if fill:
            pcbnew.ZONE_FILLER(self.b).Fill(self.b.Zones())
        pcbnew.SaveBoard(str(path), self.b)
