# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Signal checks: lengths, vias, reference planes, neighbours, keepouts.

Also writes the power and ground copper as JSON for pi_report.py.
The board's zones must be filled.

Usage (normally via run.py): si_report.py board.kicad_pcb copper.json [--copper-only]
"""

import collections
import heapq
import itertools
import json
import math
import sys

import pcbnew
from common import B_Cu, COPPER, F_Cu, SCREWS, T, outline, seg_dist, xy

COPPER_ONLY = "--copper-only" in sys.argv
if COPPER_ONLY:
    sys.argv.remove("--copper-only")
b = pcbnew.LoadBoard(sys.argv[1])
C = COPPER
P = xy
# ---- export copper for PI
ex = collections.defaultdict(lambda: collections.defaultdict(list))
vias = []
pads = []


def pl(o, l):
    p = pcbnew.SHAPE_POLY_SET()
    o.TransformShapeToPolygon(p, l, 0, 10000, pcbnew.ERROR_INSIDE)
    return [P(v) for v in p.Outline(0).CPoints()]


NP = ("+5V", "+5V_PANEL", "VBUS_RAW", "GND", "+3V3")
for t in b.GetTracks():
    if t.GetNetname() in NP:
        if t.GetClass() == "PCB_VIA":
            vias.append((t.GetNetname(), *P(t.GetPosition()), 0.3))
            ls = "F12B"
        else:
            ls = [k for k in C if t.GetLayer() == C[k]]
        for k in ls:
            ex[t.GetNetname()][k].append(pl(t, C[k]))
for f in b.GetFootprints():
    for q in f.Pads():
        if q.GetNetname() in NP:
            ls = [k for k in C if q.IsOnLayer(C[k])]
            for k in ls:
                ex[q.GetNetname()][k].append(pl(q, C[k]))
            if q.GetDrillSize().x:
                vias.append((q.GetNetname(), *P(q.GetPosition()), T(q.GetDrillSize().x)))
            pads.append((f.GetReference() + "." + q.GetNumber(), q.GetNetname(), ls, pl(q, C[ls[0]])))
planes = {}  # what each outer layer faces: "1" under F.Cu, "2" under B.Cu
FACE = {"1": "1", "2": "2"} if b.GetCopperLayerCount() > 2 else {"B": "1", "F": "2"}
for z in b.Zones():
    if z.GetIsRuleArea():
        continue
    for k in C:
        if z.IsOnLayer(C[k]):
            fp = z.GetFilledPolysList(C[k])
            print("zone", z.GetZoneName(), k, "islands", fp.OutlineCount(), "area %.0f mm2" % (fp.Area() / 1e12))
            for i in range(fp.OutlineCount()):
                assert fp.HoleCount(i) == 0
                ex[z.GetNetname()][k].append([P(v) for v in fp.Outline(i).CPoints()])
            if k in FACE and z.GetNetname() == "GND":
                planes[FACE[k]] = fp
json.dump(dict(outline=outline(b), ex=ex, vias=vias, pads=pads), open(sys.argv[2], "w"))
if COPPER_ONLY:
    sys.exit(0)
# ---- SI
padpos = collections.defaultdict(list)
for f in b.GetFootprints():
    for q in f.Pads():
        padpos[q.GetNetname()].append((f.GetReference() + "." + q.GetNumber(), q))


def path(net, a, z):
    adj = collections.defaultdict(list)
    R = lambda p: (round(p[0], 2), round(p[1], 2))
    segs = []
    for t in b.GetTracks():
        if t.GetNetname() != net:
            continue
        if t.GetClass() == "PCB_VIA":
            p = R(P(t.GetPosition()))
            adj[(p, "F")].append(((p, "B"), 1.6))
            adj[(p, "B")].append(((p, "F"), 1.6))
        else:
            segs.append((R(P(t.GetStart())), R(P(t.GetEnd())), "F" if t.GetLayer() == F_Cu else "B"))
    pts = {(p, l) for s, e, l in segs for p in (s, e)} | set(adj)
    for s, e, l in segs:  # split at T junctions
        on = sorted(
            (math.dist(s, p), p)
            for p, m in pts
            if m == l and abs(math.dist(s, p) + math.dist(p, e) - math.dist(s, e)) < 0.004
        )
        for (d0, p), (d1, q) in zip(on, on[1:]):
            adj[(p, l)].append(((q, l), d1 - d0))
            adj[(q, l)].append(((p, l), d1 - d0))
    for r, q in padpos[net]:
        for l in "FB":
            if q.IsOnLayer(C[l]):
                for p, m in list(pts):
                    if m == l and q.HitTest(pcbnew.VECTOR2I(*[pcbnew.FromMM(v) for v in p])):
                        adj["P" + r].append(((p, l), 0))
                        adj[(p, l)].append(("P" + r, 0))
    D = {"P" + a: 0}
    pv = {}
    H = [(0, 0, "P" + a)]
    n = 0
    while H:
        d, _, u = heapq.heappop(H)
        if d > D[u]:
            continue
        if u == "P" + z:
            break
        for v, w in adj[u]:
            if d + w < D.get(v, 1e9):
                n += 1
                D[v] = d + w
                pv[v] = u
                heapq.heappush(H, (d + w, n, v))
    u = "P" + z
    nv = 0
    if u not in D:
        return None, 0
    while u in pv:
        nv += isinstance(u, tuple) and isinstance(pv[u], tuple) and u[1] != pv[u][1]
        u = pv[u]
    return D["P" + z], nv


row = []
print("| HUB75 mm (vias) | U3 to buffer | buffer to J4 | Total |\n|---|---|---|---|")
for s, u, i, o, j in [
    ("R1", "U4", "9", "11", "1"),
    ("G1", "U4", "8", "12", "2"),
    ("B1", "U4", "7", "13", "3"),
    ("R2", "U4", "6", "14", "5"),
    ("G2", "U4", "5", "15", "6"),
    ("B2", "U4", "4", "16", "7"),
    ("A", "U4", "3", "17", "9"),
    ("B", "U4", "2", "18", "10"),
    ("C", "U5", "9", "11", "11"),
    ("D", "U5", "8", "12", "12"),
    ("CLK", "U5", "7", "13", "13"),
    ("LAT", "U5", "6", "14", "14"),
    ("OE", "U5", "3", "17", "15"),
]:
    mn = s + "_MCU" if s in ("R1", "G1", "B1", "R2", "G2", "B2") else "HUB_" + s + "_MCU"
    m = [r for r, _ in padpos[mn] if r.startswith("U3")][0]
    a, va = path(mn, m, u + "." + i)
    if s == "CLK" and padpos["HUB_CLK_BUF"]:  # R17 splits this net: count both parts
        parts = path("HUB_CLK_BUF", "U5.13", "R17.1"), path("HUB_CLK", "R17.2", "J4.13")
        c, vc = (sum(v) for v in zip(*parts))
    else:
        c, vc = path("HUB_" + s, u + "." + o, "J4." + j)
    row.append((s, a, va, c, vc, a + c))
    print(f"| {s} | {a:.1f} ({va}) | {c:.1f} ({vc}) | {a+c:.1f} |")
clk = [r for r in row if r[0] == "CLK"][0][5]
print("skew vs CLK: min %.1f max %.1f" % (min(r[5] for r in row) - clk, max(r[5] for r in row) - clk))
for n, a, z in [
    ("USB_DP", "U1.4", "U3.14"),
    ("USB_DN", "U1.6", "U3.13"),
    ("USB_DP_CONN", "J1.A6", "U1.3"),
    ("USB_DN_CONN", "J1.B7", "U1.1"),
    ("HUB_OE_MCU", "U3.38", "TP4.1"),
    ("RGB_DATA_MCU", "U3.39", "U5.2"),
    ("RGB_DATA", "U5.18", "R12.1"),
    ("RGB_DIN", "R12.2", "D2.4"),
    ("ALS_OUT", "U3.6", "U6.2"),
    ("EN", "U3.3", "C6.1"),
    ("+5V", "C12.1", "D2.1"),
    ("+3V3", "C7.1", "U3.2"),
]:
    d, v = path(n, a, z)
    print(f"{n}: {a} to {z} " + (f"{d:.1f} mm, {v} vias" if d is not None else "joined by a pour, not by tracks"))
# reference plane under every signal track
own = collections.defaultdict(list)
for t in b.GetTracks():
    if t.GetClass() == "PCB_VIA":
        own[t.GetNetname()].append((P(t.GetPosition()), 0.62))
for f in b.GetFootprints():
    for q in f.Pads():
        if q.GetDrillSize().x:
            own[q.GetNetname()].append((P(q.GetPosition()), 1.2))
for f in b.GetFootprints():
    if f.GetReference() in SCREWS:
        print(
            f.GetReference(),
            "copper under screw head (r 3.0):",
            {
                t.GetNetname()
                for t in b.GetTracks()
                if t.GetNetname() != "GND" and t.GetEffectiveShape().Collide(f.GetPosition(), pcbnew.FromMM(3.0))
            },
        )
bad = collections.defaultdict(float)
tot = 0
for t in b.GetTracks():
    if t.GetClass() == "PCB_VIA" or t.GetNetname() in NP:
        continue
    k = "1" if t.GetLayer() == F_Cu else "2"
    s, e = P(t.GetStart()), P(t.GetEnd())
    L = math.dist(s, e)
    n = max(1, int(L / 0.1))
    for i in range(n + 1):
        x, y = s[0] + (e[0] - s[0]) * i / n, s[1] + (e[1] - s[1]) * i / n
        tot += L / (n + 1)
        if any(math.dist((x, y), v) < w for v, w in own[t.GetNetname()]):
            continue
        if not planes[k].Contains(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))):
            bad[t.GetNetname()] += L / (n + 1)
print(
    "signal length %.0f mm; length over a plane gap, own via/pin holes excluded:" % tot,
    {k: round(v, 2) for k, v in bad.items()},
)
# CLK / USB neighbours: closest foreign signal track
CLK_NETS = [n for n in ("HUB_CLK", "HUB_CLK_BUF", "HUB_CLK_MCU") if padpos[n]]
for g in (*CLK_NETS, "USB_DP", "USB_DN"):
    r = []
    for t in b.GetTracks():
        if t.GetNetname() != g or t.GetClass() == "PCB_VIA":
            continue
        for u in b.GetTracks():
            if u.GetClass() == "PCB_VIA" or u.GetNetname() in (g, "GND") or u.GetLayer() != t.GetLayer():
                continue
            for c in (0.25, 0.45, 0.75):
                if t.GetEffectiveShape().Collide(u.GetEffectiveShape(), pcbnew.FromMM(c)):
                    r.append((c, u.GetNetname()))
                    break
    print(g, "same-layer neighbours, by distance limit (mm):", sorted(set(r)))
# USB / CLK: distance to the board edge, to the nearest hole in the plane (another
# net's via or pin; the planes have no splits), and to the nearest foreign copper
ol = outline(b)
for g in ("USB_DP", "USB_DN", *CLK_NETS):
    edge, hole, near = 1e9, 1e9, (1e9, "")
    for t in b.GetTracks():
        if t.GetNetname() != g or t.GetClass() == "PCB_VIA":
            continue
        s, e = P(t.GetStart()), P(t.GetEnd())
        n = max(1, int(math.dist(s, e) / 0.2))
        for i in range(n + 1):
            x, y = s[0] + (e[0] - s[0]) * i / n, s[1] + (e[1] - s[1]) * i / n
            edge = min(edge, *(seg_dist(x, y, *p, *q) for p, q in zip(ol, ol[1:] + ol[:1])))
            hole = min(hole, min(math.dist((x, y), v) for m, l in own.items() if m not in (g, "GND") for v, _ in l))
        for u in b.GetTracks():
            if u.GetNetname() not in (g, "GND") and u.IsOnLayer(t.GetLayer()):
                d = T(t.GetEffectiveShape().GetClearance(u.GetEffectiveShape(t.GetLayer())))
                near = min(near, (round(d, 2), u.GetNetname()))
    print(f"{g}: board edge {edge:.1f} mm, nearest via or pin of another net {hole:.2f} mm centre to centre, nearest copper {near}")
# placement gaps + keepouts
fl = list(b.GetFootprints())
for f, g in itertools.combinations(fl, 2):
    if any(x.GetReference()[0:2] == "TP" or x.GetReference()[0] == "H" for x in (f, g)):
        continue
    if not f.GetBoundingBox(False).GetInflated(pcbnew.FromMM(1.6)).Intersects(g.GetBoundingBox(False)):
        continue
    if any(
        p.GetEffectiveShape(l).Collide(q.GetEffectiveShape(l), pcbnew.FromMM(1.49))
        for p in f.Pads()
        for q in g.Pads()
        for l in (F_Cu, B_Cu)
        if p.IsOnLayer(l) and q.IsOnLayer(l)
    ):
        print("pads <1.5mm:", f.GetReference(), g.GetReference())
lg = [z for z in b.Zones() if z.GetZoneName() == "LOGO_RESERVE"][0].Outline()
print(
    "F.Cu tracks and vias in the logo reserve:",
    sum(
        lg.Collide(t.GetStart(), t.GetWidth(F_Cu) // 2 if t.GetClass() == "PCB_VIA" else t.GetWidth() // 2)
        or lg.Collide(t.GetEnd(), 1000)
        for t in b.GetTracks()
        if t.IsOnLayer(F_Cu)
    ),
)
print("topmost track or via, sheet y", min(T(t.GetBoundingBox().GetTop()) for t in b.GetTracks()))
