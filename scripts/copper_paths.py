# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Find leftover copper and thin supply paths, which DRC does not report. Used by check.py.

Usage: KiCad's Python, copper_paths.py calclock.kicad_pcb    prints one line per finding, nothing if all is well

It refills the pours first, so the .kicad_dru must be beside the board under the same name.
Coordinates are panel rear-view millimetres, as in layout-notes.md. DRC itself reports free track ends, vias on
one layer and islands; break_board.py proves that. Not covered: a ground via that nobody needs, and a spare track
or via on a net with a pour, because a second way is good there.
"""

import sys
from collections import Counter, defaultdict

import pcbnew
from pcbnew import FromMM as F
from pcbnew import ToMM as T


def need_mm(amps, rise=20.0):
    """IPC-2221 external-layer track width in mm for 1 oz copper (35 um, 1.378 mil)."""
    area_mil2 = (amps / (0.048 * rise**0.44)) ** (1 / 0.725)
    return area_mil2 / 1.378 * 0.0254


POURED = ("GND", "+5V", "+5V_PANEL", "VBUS_RAW", "+3V3")
# From pad, to pad, current in A, narrowest copper in mm: today's width or need_mm(amps), rounded up to 0.05.
# Every path from 0.3 A (pi_report.py, CASES) never uses one via alone.
PATHS = (
    ("J1.A4", "F1.1", 1.28, 0.4),  # 0.48 is the most that fits between J1's peg hole and pad B8
    ("J1.A9", "F1.1", 1.28, 0.5),
    ("F1.2", "R18.1", 2.5, 0.7),
    ("R18.2", "J2.3", 2.5, 0.7),
    ("R18.2", "J2.4", 2.5, 0.7),
    ("F1.2", "U2.1", 0.5, 0.5),
    ("F1.2", "TP1.1", 1.0, 0.5),
    ("U2.3", "U3.2", 0.5, 0.5),
    ("F1.2", "J6.15", 0.2, 0.5),
    ("F1.2", "J6.16", 0.2, 0.5),
    ("U2.3", "J6.11", 0.15, 0.5),
    ("U2.3", "J6.12", 0.15, 0.5),
)
LAYERS = (pcbnew.F_Cu, pcbnew.B_Cu)

is_via = lambda t: t.GetClass() == "PCB_VIA"
at = lambda v: f"({T(v.x) - 40:.2f}, {T(v.y) - 40:.2f})"


def label(t):
    if is_via(t):
        return f"via {at(t.GetPosition())}"
    return f"track {t.GetLayerName()} {at(t.GetStart())} to {at(t.GetEnd())}"


def joined(p, q):
    """Two items of one net meet: tracks on their centre lines, all others where a centre or an end is in the copper."""
    if not any(p.IsOnLayer(l) and q.IsOnLayer(l) for l in LAYERS):
        return False
    tracks = [i for i in (p, q) if i.GetClass() == "PCB_TRACK"]
    if len(tracks) == 2:
        a, b = (pcbnew.SEG(t.GetStart(), t.GetEnd()) for t in tracks)
        return a.Distance(b) < F(0.01)
    if tracks:
        other = q if p is tracks[0] else p
        return any(other.HitTest(end) for end in (tracks[0].GetStart(), tracks[0].GetEnd())) or tracks[0].HitTest(other.GetPosition())
    return p.HitTest(q.GetPosition()) or q.HitTest(p.GetPosition())


def reach(start, links, without=None):
    seen, todo = {start}, [start]
    while todo:
        for k in links[todo.pop()]:
            if k != without and k not in seen:
                seen.add(k)
                todo.append(k)
    return seen


def leftovers(net, items):
    """Tracks and vias of a net without a pour that can go, one at a time, and leave all its pads joined.

    Not a track that lies in one pad or via: it only leads the line to the middle.
    """
    links = {i: [j for j in range(len(items)) if j != i and joined(items[i], items[j])] for i in range(len(items))}
    pads = {i for i, x in enumerate(items) if x.GetClass() == "PAD"}
    if len(pads) < 2:
        return [f"{net}: {label(x)} goes to one pad only" for i, x in enumerate(items) if i not in pads]
    first = min(pads)
    if not pads <= reach(first, links):
        return [f"{net}: its tracks do not meet on their centre lines, so leftovers cannot be found"]
    inside = lambda x: not is_via(x) and any(p.HitTest(x.GetStart()) and p.HitTest(x.GetEnd()) for p in items if p.GetClass() != "PCB_TRACK")
    spare = [x for i, x in enumerate(items) if i not in pads and pads <= reach(first, links, i)]
    return [f"{net}: {label(x)} is not needed" for x in spare if not inside(x)]


def loose_ground(items):
    """Ground tracks tie a pad or a via to another one. An end that is on neither ends in nothing."""
    ends = [i for i in items if i.GetClass() != "PCB_TRACK"]
    return [
        f"GND: {label(t)} ends in nothing at {at(e)}"
        for t in items
        if t.GetClass() == "PCB_TRACK"
        for e in (t.GetStart(), t.GetEnd())
        if not any(i.IsOnLayer(t.GetLayer()) and i.HitTest(e) for i in ends)
    ]


def wide(copper, w):
    """The separate pieces of the copper that are at least w wide everywhere."""
    thin = pcbnew.SHAPE_POLY_SET(copper)
    thin.Deflate(F(w / 2) - 1000, pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, F(0.002))
    pieces = [pcbnew.SHAPE_POLY_SET(thin.UnitSet(i)) for i in range(thin.OutlineCount())]
    for p in pieces:
        p.Inflate(F(w / 2) - 1000, pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, F(0.002))
    return pieces


class Supply:
    """The copper of one net as a graph: pieces of a given width, joined by vias, and by pads with a hole."""

    def __init__(self, board, net):
        self.items = [t for t in board.GetTracks() if t.GetNetname().lstrip("/") == net]
        self.pads = {f"{p.GetParentFootprint().GetReference()}.{p.GetNumber()}": p for p in board.GetPads() if p.GetNetname().lstrip("/") == net}
        self.copper = {}
        for l in LAYERS:
            c = pcbnew.SHAPE_POLY_SET()
            for i in [*self.items, *self.pads.values()]:
                if i.IsOnLayer(l):
                    i.TransformShapeToPolygon(c, l, 0, F(0.002), pcbnew.ERROR_INSIDE)
            for z in board.Zones():
                if not z.GetIsRuleArea() and z.GetNetname().lstrip("/") == net and z.IsOnLayer(l):
                    c.Append(z.GetFilledPolysList(l))
            c.Simplify()
            self.copper[l] = c

    def ways(self, a, b, w):
        """(is there a way at least w wide, vias that it cannot do without)."""
        links, vias = defaultdict(set), []
        pieces = [(l, p) for l in LAYERS for p in wide(self.copper[l], w)]
        for x in [*self.pads.items(), *((label(t), t) for t in self.items if is_via(t))]:
            for k, (l, p) in enumerate(pieces):
                if x[1].IsOnLayer(l) and p.Collide(x[1].GetPosition()):
                    links[x[0]].add(k)
                    links[k].add(x[0])
            if x[0].startswith("via"):
                vias.append(x[0])
        if b not in reach(a, links):
            return False, []
        return True, [v for v in vias if b not in reach(a, links, v)]


def supply(board):
    out, nets = [], {}
    for a, b, amps, need in PATHS:
        pad = next((p for p in board.GetPads() if f"{p.GetParentFootprint().GetReference()}.{p.GetNumber()}" == a), None)
        name = pad.GetNetname().lstrip("/") if pad else "?"
        net = nets.setdefault(name, Supply(board, name))
        if a not in net.pads or b not in net.pads:
            out.append(f"{a} to {b}: not two pads of one net")
            continue
        good, single = net.ways(a, b, need)
        if not good:
            least = next((w for w in (0.65, 0.6, 0.55, 0.5, 0.45, 0.4, 0.35, 0.3, 0.25, 0.2) if w < need and net.ways(a, b, w)[0]), 0)
            out.append(f"{name}, {a} to {b}: only {least:g} wide, need {need:g}" if least else f"{name}, {a} to {b}: no copper")
            single = net.ways(a, b, least)[1] if least else []
        if amps >= 0.3:
            out += [f"{name}, {a} to {b}: all current goes through one {v}" for v in single]
    return out


def check(board):
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    nets, same = defaultdict(list), Counter()
    for i in [*board.GetPads(), *board.GetTracks()]:
        nets[i.GetNetname().lstrip("/")].append(i)
    for t in board.GetTracks():
        ends = sorted((v.x, v.y) for v in ((t.GetPosition(),) if is_via(t) else (t.GetStart(), t.GetEnd())))
        same[f"{t.GetNetname().lstrip('/')}: {label(t)}", str(ends)] += 1
    out = [f"{name} is there {n} times" for (name, _), n in same.items() if n > 1]
    for net, items in sorted(nets.items()):
        if net == "GND":
            out += loose_ground(items)
        elif net and net not in POURED:
            out += leftovers(net, items)
    return out + supply(board)


if __name__ == "__main__":
    print("\n".join(check((pcbnew.LoadBoard(sys.argv[1]) or sys.exit(f"KiCad cannot load {sys.argv[1]}")))))
