# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Write the copper and board geometry of a KiCad board as JSON.

Run with KiCad's Python: geometry.py BOARD OUT_DIR

Copies BOARD and its .kicad_pro and .kicad_dru files to OUT_DIR, fills the
pours on the copy, and writes OUT_DIR/geometry.json in panel coordinates
(KiCad sheet position minus 40 mm on both axes, y downward).
"""

import json
import shutil
import sys
from pathlib import Path

import pcbnew

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "routing"))

from common import COPPER, T, edge_rings

SHIFT = 40.0
ERROR = pcbnew.FromMM(0.002)


def r(v):
    return round(float(v), 4) + 0.0


def pt(v):
    return [r(T(v.x) - SHIFT), r(T(v.y) - SHIFT)]


def net_name(o):
    n = o.GetNetname() if hasattr(o, "GetNetname") else ""
    n = n or ""
    return n[1:] if n.startswith("/") else n


def rings(p):
    p.Simplify()
    out = []
    for i in range(p.OutlineCount()):
        poly = [[pt(v) for v in p.Outline(i).CPoints()]]
        for j in range(p.HoleCount(i)):
            poly.append([pt(v) for v in p.Hole(i, j).CPoints()])
        out.append(poly)
    return out


def shape_polys(o, layer):
    p = pcbnew.SHAPE_POLY_SET()
    o.TransformShapeToPolygon(p, layer, 0, ERROR, pcbnew.ERROR_INSIDE)
    return rings(p)


def entry(kind, net, layer, name="", hole=False, at=None):
    return {
        "kind": kind,
        "net": net,
        "layer": layer,
        "name": name,
        "hole": hole,
        "at": at,
        "polys": [],
    }


def box(bb):
    return [
        r(T(bb.GetLeft()) - SHIFT),
        r(T(bb.GetTop()) - SHIFT),
        r(T(bb.GetRight()) - SHIFT),
        r(T(bb.GetBottom()) - SHIFT),
    ]


def main():
    if len(sys.argv) != 3:
        raise SystemExit("Usage: geometry.py BOARD OUT_DIR")
    board = Path(sys.argv[1])
    out_dir = Path(sys.argv[2])
    pro = board.with_suffix(".kicad_pro")
    dru = board.with_suffix(".kicad_dru")
    for src in (board, pro, dru):
        if not src.is_file():
            raise SystemExit(f"Missing file: {src}")
    out_dir.mkdir(parents=True, exist_ok=True)
    dst_board = out_dir / "board.kicad_pcb"
    shutil.copyfile(board, dst_board)
    shutil.copyfile(pro, out_dir / "board.kicad_pro")
    shutil.copyfile(dru, out_dir / "board.kicad_dru")

    b = pcbnew.LoadBoard(str(dst_board)) or sys.exit(f"KiCad cannot load {dst_board}")
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(str(dst_board), b)

    layers = [k for k, l in COPPER.items() if b.IsLayerEnabled(l)]
    layer_key = {COPPER[k]: k for k in layers}
    facing = {"F": layers[1], "B": layers[-2]} if len(layers) >= 2 else {}
    copper = []
    tracks = []

    for t in b.GetTracks():
        cls = t.GetClass()
        if cls == "PCB_VIA":
            net = net_name(t)
            at = pt(t.GetPosition())
            for k in layers:
                l = COPPER[k]
                if not t.IsOnLayer(l):
                    continue
                polys = shape_polys(t, l)
                if not polys:
                    continue
                e = entry("via", net, k, hole=True, at=at)
                e["polys"] = polys
                copper.append(e)
            continue
        l = t.GetLayer()
        if l not in layer_key:
            continue
        k = layer_key[l]
        net = net_name(t)
        polys = shape_polys(t, l)
        if polys:
            e = entry("track", net, k)
            e["polys"] = polys
            copper.append(e)
        if cls == "PCB_ARC":
            vpts = [t.GetStart(), t.GetMid(), t.GetEnd()]
        else:
            vpts = [t.GetStart(), t.GetEnd()]
        tracks.append(
            {
                "net": net,
                "layer": k,
                "w": r(T(t.GetWidth())),
                "pts": [pt(v) for v in vpts],
            }
        )

    for f in b.GetFootprints():
        ref = f.GetReference()
        for q in f.Pads():
            net = net_name(q)
            drill = q.GetDrillSize()
            hole = bool(drill.x or drill.y)
            at = pt(q.GetPosition()) if hole else None
            name = ref + "." + q.GetNumber()
            for k in layers:
                l = COPPER[k]
                if not q.IsOnLayer(l):
                    continue
                polys = shape_polys(q, l)
                if not polys:
                    continue
                e = entry("pad", net, k, name, hole, at)
                e["polys"] = polys
                copper.append(e)

    for z in b.Zones():
        if z.GetIsRuleArea():
            continue
        net = net_name(z)
        name = z.GetZoneName() or ""
        for k in layers:
            l = COPPER[k]
            if not z.IsOnLayer(l):
                continue
            p = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(l))
            polys = rings(p)
            if not polys:
                continue
            e = entry("zone", net, k, name)
            e["polys"] = polys
            copper.append(e)

    def add_drawing(o):
        if o.GetClass() == "PCB_GROUP":
            return
        for k in layers:
            l = COPPER[k]
            if not o.IsOnLayer(l):
                continue
            polys = shape_polys(o, l)
            if not polys:
                continue
            e = entry("drawing", net_name(o), k)
            e["polys"] = polys
            copper.append(e)

    for o in b.GetDrawings():
        add_drawing(o)
    for f in b.GetFootprints():
        for o in f.GraphicalItems():
            add_drawing(o)

    module = None
    u3 = b.FindFootprintByReference("U3")
    if u3:
        p = pcbnew.SHAPE_POLY_SET()
        for g in u3.GraphicalItems():
            if g.GetLayer() == pcbnew.F_Fab and g.GetClass() == "PCB_SHAPE":
                g.TransformShapeToPolygon(p, pcbnew.F_Fab, 0, 5000, pcbnew.ERROR_INSIDE)
        if p.OutlineCount():
            module = box(p.BBox())

    logo = None
    for z in b.Zones():
        if z.GetZoneName() == "LOGO_RESERVE":
            logo = box(z.Outline().BBox())
            break

    # For heat.py: every drill as [x, y, diameter, plated], and the size of each body, drawn on the Fab layers.
    drills = [[*pt(t.GetPosition()), r(T(t.GetDrillValue())), True] for t in b.GetTracks() if t.GetClass() == "PCB_VIA"]
    bodies = {}
    for f in b.GetFootprints():
        drills += [
            [*pt(q.GetPosition()), r(T(q.GetDrillSize().x)), q.GetAttribute() != pcbnew.PAD_ATTRIB_NPTH]
            for q in f.Pads()
            if q.GetDrillSize().x
        ]
        side, fab = ("B", pcbnew.B_Fab) if f.IsFlipped() else ("F", pcbnew.F_Fab)
        p = pcbnew.SHAPE_POLY_SET()
        for g in f.GraphicalItems():
            if g.GetLayer() == fab and g.GetClass() == "PCB_SHAPE":
                g.TransformShapeToPolygon(p, fab, 0, 5000, pcbnew.ERROR_INSIDE)
        if p.OutlineCount():
            bodies[f.GetReference()] = [side, box(p.BBox())]

    names = []
    for f in b.GetFootprints():
        pads = list(f.Pads())
        if not pads:
            continue
        text = f.Reference()
        if not text.IsVisible() or text.GetLayer() not in (pcbnew.F_SilkS, pcbnew.B_SilkS):
            continue
        p = pcbnew.SHAPE_POLY_SET()
        text.TransformTextToPolySet(p, 0, ERROR, pcbnew.ERROR_INSIDE)
        if not p.OutlineCount():
            continue
        pad_boxes = [box(q.GetBoundingBox()) for q in pads]
        names.append(
            {
                "ref": f.GetReference(),
                "text": box(p.BBox()),
                "pads": [
                    min(v[0] for v in pad_boxes),
                    min(v[1] for v in pad_boxes),
                    max(v[2] for v in pad_boxes),
                    max(v[3] for v in pad_boxes),
                ],
            }
        )

    edge = [[[r(x - SHIFT), r(y - SHIFT)] for x, y in ring] for ring in edge_rings(b)]
    geo = {
        "layers": layers,
        "facing": facing,
        "thickness": r(T(b.GetDesignSettings().GetBoardThickness())),
        "outline": edge[0],
        "holes": edge[1:],
        "module": module,
        "logo": logo,
        "copper": copper,
        "tracks": tracks,
        "names": names,
        "drills": drills,
        "bodies": bodies,
    }
    with open(out_dir / "geometry.json", "w") as f:
        json.dump(geo, f, separators=(",", ":"))


if __name__ == "__main__":
    main()
