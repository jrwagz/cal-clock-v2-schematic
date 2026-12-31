# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Stage 2: write the outline, copper and keepouts as JSON for route.js.

Copper of one net that already touches gets the same cluster id ("cl"), so the
router only joins clusters. Layer 0 is F.Cu, 1 is B.Cu; it never uses the
inner layers.

Usage (normally via run.py): grid_export.py in.kicad_pcb items.json
"""

import json
import math
import sys
from collections import defaultdict

import pcbnew
from common import B_Cu, F_Cu, SCREW_KEEPOUT, SCREWS, T, edge_rings, inside, own_clearance, xy

SCREW_MARGIN = 0.1  # mm more than the board asks for round a screw. The DRC rule "screw head" measures from the edge of the hole: 3.4 from its centre

b = pcbnew.LoadBoard(sys.argv[1]) or sys.exit(f"KiCad cannot load {sys.argv[1]}")
LY = [F_Cu, B_Cu]
items = []


def poly(o, l):
    p = pcbnew.SHAPE_POLY_SET()
    o.TransformShapeToPolygon(p, l, 0, pcbnew.FromMM(0.01), pcbnew.ERROR_OUTSIDE)
    return [[round(T(v.x), 3), round(T(v.y), 3)] for v in p.Outline(0).CPoints()]


objs = []
for f in b.GetFootprints():
    for q in f.Pads():
        ls = [i for i, l in enumerate(LY) if q.IsOnLayer(l)]
        h = q.GetDrillSize()
        hole = [T(q.GetPosition().x), T(q.GetPosition().y), T(min(h.x, h.y)) / 2, T(max(h.x, h.y)) / 2] if h.x else None
        if q.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
            ls = [0, 1]
        if not ls:
            continue
        objs.append(
            (
                q,
                dict(
                    net=q.GetNetname(),
                    layers=ls,
                    poly=poly(q, LY[ls[0]]),
                    hole=hole,
                    npth=q.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH,
                    name=f.GetReference() + "." + q.GetNumber(),
                    pad=True,
                    clearance=own_clearance(q),
                ),
            )
        )
    for z in f.Zones():
        ls = [i for i, l in enumerate(LY) if z.IsOnLayer(l)]
        if ls:
            items.append(
                dict(net="", layers=ls, poly=[[T(v.x), T(v.y)] for v in z.Outline().Outline(0).CPoints()], keep=True)
            )
for t in b.GetTracks():
    v = t.GetClass() == "PCB_VIA"
    ls = [0, 1] if v else [LY.index(t.GetLayer())]
    objs.append(
        (
            t,
            dict(
                net=t.GetNetname(),
                layers=ls,
                poly=poly(t, LY[ls[0]]),
                hole=[T(t.GetPosition().x), T(t.GetPosition().y), 0.15, 0.15] if v else None,
                pad=False,
            ),
        )
    )
for z in b.Zones():
    ls = [i for i, l in enumerate(LY) if z.IsOnLayer(l)]
    if z.GetNetname() == "GND" and not z.GetIsRuleArea():
        continue
    d = dict(
        net=z.GetNetname(),
        layers=ls,
        poly=[[T(v.x), T(v.y)] for v in z.Outline().Outline(0).CPoints()],
        keep=z.GetIsRuleArea(),
        zone=True,
        pad=False,
        hole=None,
    )
    if z.GetIsRuleArea():
        items.append(d)
    else:
        objs.append((None, d))
for ref in SCREWS:
    if not b.FindFootprintByReference(ref):  # H4 is new: the board before the change has three
        continue
    x, y = xy(b.FindFootprintByReference(ref).GetPosition())
    ring, r = [(math.cos(i * math.pi / 24), math.sin(i * math.pi / 24)) for i in range(48)], SCREW_KEEPOUT + SCREW_MARGIN
    items.append(dict(net="", layers=[0, 1], keep=True, poly=[[x + r * c, y + r * s] for c, s in ring]))

for f in b.GetFootprints():  # a hole that asks for more room than the net classes: the one for the panel's stud
    for q in f.Pads():
        if q.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH and own_clearance(q):
            (x, y), r = xy(q.GetPosition()), T(q.GetDrillSize().x) / 2 + own_clearance(q)
            ring = [[x + r * math.cos(i * math.pi / 24), y + r * math.sin(i * math.pi / 24)] for i in range(48)]
            items.append(dict(net="", layers=[0, 1], keep=True, poly=ring))


def touch(a, b):
    if not set(a[1]["layers"]) & set(b[1]["layers"]):
        return False
    A, B = a[1]["poly"], b[1]["poly"]
    if any(inside(B, *p) for p in A) or any(inside(A, *p) for p in B):
        return True
    if a[0] is None or b[0] is None:
        return False
    l = LY[(set(a[1]["layers"]) & set(b[1]["layers"])).pop()]
    return a[0].GetEffectiveShape(l).Collide(b[0].GetEffectiveShape(l), 0)


# KiCad orders items by random UUID; sort so the same board always routes the same.
order = lambda i: (i["net"], i["layers"], i["poly"])
items.sort(key=order)
objs.sort(key=lambda o: order(o[1]))
g = defaultdict(list)
for o in objs:
    g[o[1]["net"]].append(o)
for n, os in g.items():
    par = list(range(len(os)))

    def fd(i):
        while par[i] != i:
            i = par[i]
        return i

    if n not in ("", "GND"):
        for i in range(len(os)):
            for j in range(i):
                if fd(i) != fd(j) and touch(os[i], os[j]):
                    par[fd(i)] = fd(j)
    for i, o in enumerate(os):
        o[1]["cl"] = fd(i)
        items.append(o[1])
rings = edge_rings(b)
json.dump(dict(outline=rings[0], holes=rings[1:], items=items), open(sys.argv[2], "w"))
