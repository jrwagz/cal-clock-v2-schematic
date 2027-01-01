# SPDX-License-Identifier: CERN-OHL-P-2.0
"""The copper of auto/route.py that no router draws. Runs in KiCad's Python; route.py calls it.

  copper.py clear IN OUT                   no tracks, vias or pours
  copper.py fence IN OUT LONGEST [--pair P N] NET...    keep the outside tool off the short ways that other nets need later. NET: nets without a fence
  copper.py take IN ROUTED OUT             IN with the tracks and vias of ROUTED, and nothing else of it
  copper.py ground CONFIG IN OUT [early]   a ground via with a short track at each ground pad, and vias along the board edge. early: two at the pads of VIA_PADS
  copper.py twins CONFIG IN OUT            a second via beside each via of a supply
  copper.py pours CONFIG IN OUT [BOARD]    the second via at the pads of VIA_PADS (score/parts.py), supply pours along their tracks, with the names they have in BOARD, and ground on both sides
"""

import json
import math
import sys
from fnmatch import fnmatchcase
from itertools import combinations
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[i]) for i in (1, 2)] + [str(Path(__file__).resolve().parents[2] / "score")]
import pcbnew  # noqa: E402
from common import B_Cu, F_Cu, T, Board, edge_dist, is_via, own_clearance, xy  # noqa: E402
from parts import VIA_PADS  # noqa: E402
from pcbnew import FromMM as F  # noqa: E402

HEAT = 1.0  # mm of ground round a pad that carries heat away
PASTE = 0.15  # mm from the edge of a new via's hole to a pad with solder paste. The router keeps more than the limit of pad_copper.py


def shortest_tree(points):
    """The edges of the shortest tree that joins the points, as (length, point, point)."""
    points = sorted(points)
    joined, rest, out = points[:1], points[1:], []
    while rest:
        edge = min((math.dist(p, q), p, q) for p in joined for q in rest)
        out.append(edge)
        joined.append(edge[2])
        rest.remove(edge[2])
    return out


def guard_pair(B, pair):
    """Temporarily reserve the return plane under the front pair, including clearance to a crossing via."""
    area = pcbnew.SHAPE_POLY_SET()
    for t in B.b.GetTracks():
        if not is_via(t) and t.GetNetname() in pair and t.GetLayer() == F_Cu:
            t.TransformShapeToPolygon(area, F_Cu, F(0.2), F(0.02), pcbnew.ERROR_OUTSIDE)
    area.Simplify()
    area.Fracture()
    for i in range(area.OutlineCount()):
        z = pcbnew.ZONE(B.b)
        z.SetLayer(B_Cu)
        z.SetIsRuleArea(True)
        z.SetDoNotAllowTracks(True)
        z.SetDoNotAllowVias(True)
        z.SetDoNotAllowZoneFills(False)
        z.SetDoNotAllowFootprints(False)
        z.SetDoNotAllowPads(False)
        z.SetZoneName("PAIR_RETURN")
        z.Outline().AddOutline(area.COutline(i))
        B.b.Add(z)


def fence(B, longest, free):
    """A thin rule area without tracks along each way of up to `longest` mm between two pads of a net.

    It stays 1 mm away from the pads of the nets in `free`, which are routed first.
    """
    nets, open_ = {}, pcbnew.SHAPE_POLY_SET()
    for p in B.b.GetPads():
        if any(fnmatchcase(p.GetNetname(), f) for f in free):
            p.TransformShapeToPolygon(open_, F_Cu, F(1), F(0.005), pcbnew.ERROR_OUTSIDE)
        elif p.GetNetname():
            nets.setdefault(p.GetNetname(), []).append(xy(p.GetPosition()))
    open_.Simplify()
    for net, points in sorted(nets.items()):
        for length, a, b in shortest_tree(points):
            if not 0 < length <= longest:
                continue
            nx, ny = (a[1] - b[1]) / length * 0.15, (b[0] - a[0]) / length * 0.15
            area = pcbnew.SHAPE_POLY_SET()
            area.NewOutline()
            for x, y in ((a[0] + nx, a[1] + ny), (b[0] + nx, b[1] + ny), (b[0] - nx, b[1] - ny), (a[0] - nx, a[1] - ny)):
                area.Append(F(x), F(y))
            area.BooleanSubtract(open_)
            area.Fracture()
            for i in range(area.OutlineCount()):
                if area.COutline(i).Area() < F(1) * F(0.05):
                    continue
                z = pcbnew.ZONE(B.b)
                z.SetLayer(F_Cu)
                z.SetIsRuleArea(True)
                z.SetDoNotAllowTracks(True)
                for allow in (z.SetDoNotAllowVias, z.SetDoNotAllowPads, z.SetDoNotAllowZoneFills, z.SetDoNotAllowFootprints):
                    allow(False)
                z.SetZoneName(f"FENCE:{net}")
                z.Outline().AddOutline(area.COutline(i))
                B.b.Add(z)


def take(B, routed):
    """Only the tracks and vias: the outside tool also changes drawings, for example the copper of the logo."""
    for t in list(B.b.GetTracks()):
        B.b.Delete(t)
    source = pcbnew.LoadBoard(routed) or sys.exit(f"KiCad cannot load {routed}")
    for t in source.GetTracks():
        if is_via(t):
            new = pcbnew.PCB_VIA(B.b)
            new.SetPosition(t.GetPosition())
            new.SetWidth(t.GetWidth(F_Cu))
            new.SetDrill(t.GetDrillValue())
        elif t.GetClass() == "PCB_TRACK" and t.GetLayer() in (F_Cu, B_Cu):
            new = pcbnew.PCB_TRACK(B.b)
            new.SetStart(t.GetStart())
            new.SetEnd(t.GetEnd())
            new.SetWidth(t.GetWidth())
            new.SetLayer(t.GetLayer())
        else:
            raise SystemExit(f"Not a track or via of a two-layer board: {t.GetClass()} on {t.GetLayerName()}")
        new.SetNet(B.net(t.GetNetname()))
        B.b.Add(new)


def pad_vias(B, pad, count):
    """Ground vias near a pad, each with a track. Outside the part first: the room between its pins is the way out of others."""
    mx, my = xy(pad.GetParentFootprint().GetPosition())
    b, (cx, cy) = pad.GetBoundingBox(), xy(pad.GetPosition())
    hw, hh = T(b.GetWidth()) / 2, T(b.GetHeight()) / 2
    names, spots = B.names, []
    for i in range(-60, 61):
        for j in range(-60, 61):
            dx, dy = i * 0.05, j * 0.05
            gap = math.hypot(max(0, abs(dx) - hw), max(0, abs(dy) - hh))
            if 0.42 <= gap <= 2.2:
                inner = math.hypot(cx + dx - mx, cy + dy - my) < math.hypot(cx - mx, cy - my)
                under = names.Collide(pcbnew.VECTOR2I_MM(cx + dx, cy + dy), F(0.3))  # hard to read, but better than a far via
                spots.append((round(gap + 0.02 * math.hypot(dx, dy) + 0.6 * inner + 0.4 * under, 6), cx + dx, cy + dy))
    n, w, B.names = 0, min(0.5, 2 * min(hw, hh)), None
    for _, x, y in sorted(spots):
        if n < count and B.gnd_via_fits(x, y) and B.gnd_track_fits(cx, cy, x, y, w):
            B.via("GND", x, y)
            B.track("GND", w, [(cx, cy), (x, y)])
            n += 1
    B.names = names
    return n


def ground(B, spec, early=False):
    pads = [(f"{r}.{q.GetNumber()}", r, q) for r, f in B.fp.items() for q in f.Pads() if q.GetNetname() == "GND" and not q.GetDrillSize().x]
    for name, ref, q in sorted(pads, key=lambda p: (p[0], *xy(p[2].GetPosition()))):
        want = 0 if {name, ref} & set(spec["skip"]) else max(spec["vias"].get(ref, 1), 2 * (early and name in VIA_PADS))
        if want and (n := pad_vias(B, q, want)) < want:
            print(f"ground vias at {name}: {n} of {want} fit")
    # 1 mm inside the board edge: later a supply along the edge would leave no room
    for line in B.rings:
        for (x0, y0), (x1, y1) in zip(line, line[1:] + line[:1]):
            length = math.dist((x0, y0), (x1, y1))
            for i in range(int(length) + 1):
                x, y = x0 + ((x1 - x0) * i - (y1 - y0)) / length, y0 + ((y1 - y0) * i + (x1 - x0)) / length
                if min((math.dist((x, y), v[:2]) for v in B.vias if v[2] == "GND"), default=99) >= spec["edge"] and B.gnd_via_fits(x, y):
                    B.via("GND", x, y)


def second_vias(B, spec):
    """Two ground vias with a track at each pad of VIA_PADS, before the pours take the room. The signals are there already, and stay."""
    near = lambda p, q: math.dist(p, q) < 0.01
    ground_vias = [v[:2] for v in B.vias if v[2] == "GND"]
    for name in VIA_PADS:
        ref, number = name.split(".")
        for q in B.fp[ref].Pads() if ref in B.fp and not {name, ref} & set(spec["skip"]) else []:
            if q.GetNumber() != number or q.GetNetname() != "GND":
                continue
            ends = [t[2:4] for t in B.tracks if t[5] == "GND" and t[6] == F_Cu and near(t[:2], xy(q.GetPosition()))]
            have = sum(any(near(v, e) for e in ends) for v in ground_vias)
            if have < 2 and (n := pad_vias(B, q, 2 - have)) < 2 - have:
                print(f"ground vias at {name}: {have + n} of 2 fit")


def free(B, shape, layer, net, to_pads=0.25):
    """The 0.4 mm track-to-track rule does not apply to vias. Keep 0.25 mm to those."""
    for t in B.b.GetTracks():
        if t.GetNetname() != net and t.IsOnLayer(layer) and t.GetEffectiveShape(layer).Collide(shape, F(0.25 if is_via(t) else 0.4)):
            return False
    for *_, n, ls, q, _h, _x, _y in B.pads:
        if n != net and layer in ls and q.GetEffectiveShape(layer).Collide(shape, F(max(to_pads, own_clearance(q)))):
            return False
    return not any(z.Outline().Collide(shape, 0) for z in B.rules)


def twins(B, config):
    """A second via beside each via of a supply: no current above 0.3 A through one via alone (copper_paths.py)."""
    from pad_copper import beside_paste, paste_pads

    pads = paste_pads(B.b)
    ring = sorted((math.hypot(i, j) * 0.1, i * 0.1, j * 0.1) for i in range(-16, 17) for j in range(-16, 17))
    for x, y, net in sorted(v for v in B.vias if config["supplies"].get(v[2], {}).get("twin")):
        for r, dx, dy in ring:
            u, v = x + dx, y + dy
            if not 0.7 <= r <= 1.6 or edge_dist(B.rings, u, v) < 0.85 or min(math.dist((u, v), w[:2]) for w in B.vias) < 0.7:
                continue
            if any(q[7] and math.dist((u, v), q[8:10]) < q[7] + 0.45 for q in B.pads):
                continue
            if beside_paste(pads, pcbnew.VECTOR2I_MM(u, v), F(0.15), PASTE):
                continue
            link = pcbnew.SHAPE_SEGMENT(pcbnew.VECTOR2I_MM(x, y), pcbnew.VECTOR2I_MM(u, v), F(0.6))
            if all(free(B, link, l, net) for l in (F_Cu, B_Cu)):
                B.via(net, u, v)
                for l in (F_Cu, B_Cu):
                    B.track(net, 0.6, [(x, y), (u, v)], l)
                break
        else:
            print(f"{net}: no room for a second via at ({x:.1f}, {y:.1f})")


def escape(B, supplies):
    """Lead fine-pitch supply pads out to where a full-width track can reach."""
    for net, spec in supplies.items():
        for ref, escape_spec in spec.get("escape", {}).items():
            if ref not in B.fp:
                continue
            fp = B.fp[ref]
            center = xy(fp.GetPosition())
            width = escape_spec["width"]
            for pins in escape_spec["groups"]:
                pads = [fp.FindPadByNumber(pin) for pin in pins]
                if not all(p and p.GetNetname() == net for p in pads):
                    raise ValueError(f"{ref} pins {pins} must be on {net}")
                points = [xy(p.GetPosition()) for p in pads]
                start = points[0]
                axis = max(range(2), key=lambda i: abs(start[i] - center[i]))
                end = list(start)
                end[axis] += math.copysign(spec["width"] + 0.3, start[axis] - center[axis])
                B.track(net, width, [end, *points])


def reserve(B, supplies):
    """Protect pad escapes and back tracks that cannot rely on front pours."""
    from copper_paths import PATHS

    widths = {}
    for a, b, _, width in PATHS:
        for name in (a, b):
            ref, pin = name.split(".")
            pad = B.fp[ref].FindPadByNumber(pin) if ref in B.fp else None
            if pad and pad.GetNetname() in supplies:
                net = pad.GetNetname()
                widths[net] = min(widths.get(net, width), width)
    tracks = [t for t in B.b.GetTracks() if not is_via(t)]
    for t in tracks:
        net = t.GetNetname()
        if net not in widths:
            continue
        width = widths[net]
        if t.GetLayer() == B_Cu:
            if t.GetWidth() < F(width):
                t.SetWidth(F(width))
            continue
        for name, target in supplies[net].get("by_track", {}).items():
            ref, pin = name.split(".")
            pad = B.fp[ref].FindPadByNumber(pin)
            if not pad.GetEffectiveShape(F_Cu).Collide(t.GetEffectiveShape(), F(0.2)):
                continue
            wide = pcbnew.SHAPE_SEGMENT(t.GetStart(), t.GetEnd(), F(max(width, target)))
            if t.GetWidth() >= F(max(width, target)):
                continue
            changed = []
            for g in tracks:
                if g.GetNetname() == "GND" and g.GetLayer() == F_Cu and g.GetEffectiveShape().Collide(wide, F(0.4)):
                    changed.append((g, g.GetWidth()))
                    g.SetWidth(min(g.GetWidth(), F(0.4)))
            if free(B, wide, F_Cu, net, to_pads=0.2):
                t.SetWidth(F(max(width, target)))
            else:
                for g, original in changed:
                    g.SetWidth(original)


def heat_paths(B):
    """The room round each ground pad that carries heat away (pad_copper.py says which). A supply pour here would cut it off."""
    from pad_copper import SOLID

    area = pcbnew.SHAPE_POLY_SET()
    for *_, net, _layers, q, _h, _x, _y in B.pads:
        if net == "GND" and "heat" in SOLID.get(f"{q.GetParentFootprint().GetReference()}.{q.GetNumber()}", ""):
            q.TransformShapeToPolygon(area, F_Cu, F(HEAT), F(0.005), pcbnew.ERROR_OUTSIDE)
    area.Simplify()
    return area


def pour_names(board):
    """{net: names of its pours, the largest first}. The rules and checks of a board can ask for a pour by its name."""
    zones = [z for z in board.Zones() if not z.GetIsRuleArea() and z.GetZoneName()]
    names = {}
    for z in sorted(zones, key=lambda z: -z.Outline().Area()):
        names.setdefault(z.GetNetname(), []).append(z.GetZoneName())
    return names


def pours(B, supplies, names={}):
    """Widen each supply to a pour: its front tracks, grown to `pour` mm in total. KiCad cuts it back around other copper.
    `names` are the names to use for each net, for the largest piece first."""
    heat = heat_paths(B)
    for rank, (net, spec) in enumerate(supplies.items()):
        area = pcbnew.SHAPE_POLY_SET()
        for t in B.b.GetTracks():
            if is_via(t) or t.GetNetname() != net:
                continue
            if t.GetLayer() != F_Cu:  # a narrower slot in the ground under other lines
                t.SetWidth(min(t.GetWidth(), F(spec.get("back_width", 99))))
            elif spec.get("pour"):
                t.TransformShapeToPolygon(area, F_Cu, F(max(0, spec["pour"] - T(t.GetWidth())) / 2), F(0.02), pcbnew.ERROR_INSIDE)
        area.Simplify()
        if area.Collide(heat):
            area.BooleanSubtract(heat)
            for c in [*B.b.GetTracks(), *B.b.GetPads()]:  # no slit between the new edge and other copper of this supply: no fab could etch it
                if c.GetNetname() == net and c.IsOnLayer(F_Cu):
                    c.TransformShapeToPolygon(area, F_Cu, 0, F(0.02), pcbnew.ERROR_INSIDE)
            for grow in (0.2, -0.2):
                area.Inflate(F(grow), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, F(0.002))
            area.Fracture()  # a zone outline has no holes
        for name, width in spec.get("by_track", {}).items():  # a pad that no pour may touch
            ref, number = name.split(".")
            pad = B.fp[ref].FindPadByNumber(number)
            shape = pcbnew.SHAPE_POLY_SET()
            pad.TransformShapeToPolygon(shape, F_Cu, F(0.2), F(0.005), pcbnew.ERROR_OUTSIDE)
            area.BooleanSubtract(shape)
            for t in B.b.GetTracks():
                if not is_via(t) and t.GetNetname() == net and t.IsOnLayer(F_Cu) and shape.Collide(t.GetEffectiveShape(), 0):
                    wide = pcbnew.SHAPE_SEGMENT(t.GetStart(), t.GetEnd(), F(width))
                    if t.GetWidth() < F(width) and free(B, wide, F_Cu, net, to_pads=0.2):
                        t.SetWidth(F(width))
            area.Fracture()  # a zone outline has no holes
        known = names.get(net) or [net.strip("+")]
        for i, piece in enumerate(sorted((area.Outline(i) for i in range(area.OutlineCount())), key=lambda o: -abs(o.Area()))):
            name = known[i] if i < len(known) else f"{known[0]}_{i + 1}"
            B.zone(name, net, F_Cu, [xy(p) for p in piece.CPoints()], 10 + rank, spoke=spec.get("spoke", 0.5))
    # Adjacent thermal reliefs can leave a hairline gap between supply pins.
    pins = [p for p in B.pads if p[7] and p[4] in supplies]
    for a, b in combinations(pins, 2):
        net = a[4]
        if net != b[4] or a[6].GetParentFootprint().GetReference() != b[6].GetParentFootprint().GetReference():
            continue
        dx, dy = abs(a[8] - b[8]), abs(a[9] - b[9])
        if min(dx, dy) or not 0 < max(dx, dy) <= 2.540001:
            continue
        width = supplies[net]["width"]
        shape = pcbnew.SHAPE_SEGMENT(a[6].GetPosition(), b[6].GetPosition(), F(width))
        if free(B, shape, F_Cu, net):
            B.track(net, width, [a[8:], b[8:]], F_Cu)
    for layer, name in ((F_Cu, "GND_F"), (B_Cu, "GND_B")):
        B.zone(name, "GND", layer, B.ol, 0, min_width=0.2, clearance=0.2)


def main(what, *args):
    config = json.loads(Path(args[0]).read_text()) if what in ("ground", "twins", "pours") else None
    src, *rest = args[1:] if config else args
    B = Board(src)
    B.avoid_names()
    if what == "clear":
        B.clear_copper()
        dst = rest[0]
    elif what == "fence":
        longest, free_nets = float(rest[1]), rest[2:]
        if free_nets[:1] == ["--pair"]:
            if longest:  # the last resort, no fences, must still be available
                guard_pair(B, free_nets[1:3])
            free_nets = free_nets[3:]
        fence(B, longest, free_nets)
        dst = rest[0]
    elif what == "take":
        take(B, rest[0])
        dst = rest[1]
    elif what == "ground":
        ground(B, config["ground"], rest[1:] == ["early"])
        dst = rest[0]
    elif what == "twins":
        twins(B, config)
        reserve(B, config["supplies"])
        escape(B, config["supplies"])
        dst = rest[0]
    elif what == "pours":
        second_vias(B, config["ground"])
        pours(B, config["supplies"], pour_names(Board(rest[1]).b) if rest[1:] else {})
        dst = rest[0]
    else:
        raise SystemExit(__doc__)
    B.save(dst)


if __name__ == "__main__":
    main(*sys.argv[1:])
