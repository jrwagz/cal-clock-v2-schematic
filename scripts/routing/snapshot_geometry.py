# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Write the per-net copper polygons of one layer as JSON for snapshot.py.

Run with KiCad's Python: snapshot_geometry.py BOARD LAYER OUT_JSON
Coordinates are KiCad sheet millimetres, matching the PDF page origin.
Each entry has a kind, a net name and a list of polygons (outer ring then holes).
Zones come first so later pads, tracks and vias draw over their clearances.
"""

import json
import sys

import pcbnew

LAYERS = {"F.Cu": pcbnew.F_Cu, "B.Cu": pcbnew.B_Cu}
ERROR = pcbnew.FromMM(0.002)


def r(v):
    return round(float(v), 3) + 0.0


def pt(v):
    return [r(pcbnew.ToMM(v.x)), r(pcbnew.ToMM(v.y))]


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


def main():
    if len(sys.argv) != 4:
        raise SystemExit("Usage: snapshot_geometry.py BOARD LAYER OUT_JSON")
    board_path, layer_name, out_path = sys.argv[1:4]
    if layer_name not in LAYERS:
        raise SystemExit(f"Unsupported layer: {layer_name}")
    layer = LAYERS[layer_name]
    b = pcbnew.LoadBoard(board_path) or sys.exit(f"KiCad cannot load {board_path}")
    entries = []

    def add(kind, net, polys):
        if polys:
            entries.append({"kind": kind, "net": net, "polys": polys})

    for z in b.Zones():
        if z.GetIsRuleArea() or not z.IsOnLayer(layer):
            continue
        p = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(layer))
        add("zone", net_name(z), rings(p))

    for t in b.GetTracks():
        cls = t.GetClass()
        if cls == "PCB_VIA":
            if t.IsOnLayer(layer):
                add("via", net_name(t), shape_polys(t, layer))
        elif t.GetLayer() == layer:
            add("arc" if cls == "PCB_ARC" else "track", net_name(t), shape_polys(t, layer))

    for f in b.GetFootprints():
        for q in f.Pads():
            if q.IsOnLayer(layer):
                add("pad", net_name(q), shape_polys(q, layer))

    with open(out_path, "w") as fh:
        json.dump({"layer": layer_name, "entries": entries}, fh)


if __name__ == "__main__":
    main()
