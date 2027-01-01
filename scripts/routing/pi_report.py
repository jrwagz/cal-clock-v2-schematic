#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=2", "scipy>=1.14", "pillow==12.0.0"]
# ///
"""DC voltage drop: a resistive solve of the filled copper on every copper layer.

Reports the drop to each sink, effective resistance and peak sheet current
density. Copper weights (TH) and via depths (LZ) follow the board stackup.

Usage (normally via run.py): uv run pi_report.py copper.json
"""

import json
import sys

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as sl
from PIL import Image, ImageDraw

d = json.load(open(sys.argv[1]))
G = 0.2
SS = 4
ox = [p[0] for p in d["outline"]]
oy = [p[1] for p in d["outline"]]
X0, Y0 = min(ox) - 0.5, min(oy) - 0.5
NX, NY = (int((max(v) - min(v) + 1) / G + 0.5) + 2 for v in (ox, oy))
RHO = 1.72e-5 * 1.1  # copper, ohm mm, at about 45 C
TH = {"F": 0.035, "1": 0.0152, "2": 0.0152, "B": 0.035}
LZ = {"F": 0, "1": 0.25, "2": 1.33, "B": 1.6}


def mask(polys):
    im = Image.new("1", (NX * SS, NY * SS))
    dr = ImageDraw.Draw(im)
    for p in polys:
        dr.polygon([((x - X0) / G * SS, (y - Y0) / G * SS) for x, y in p], fill=1)
    return np.asarray(im, float).reshape(NY, SS, NX, SS).mean((1, 3)) > 0.5


def solve(net, src, snk):
    """(drop to each sink in V, effective resistance of the first in ohm, loss in W, peak currents per layer)."""
    ls = [l for l in "F12B" if l in d["ex"][net]]
    M = [mask(d["ex"][net][l]) for l in ls]
    idx = -np.ones((len(ls), NY, NX), int)
    m = np.array(M)
    idx[m] = np.arange(m.sum())
    N = m.sum()
    a = []
    b = []
    g = []
    for i, l in enumerate(ls):
        s = TH[l] / RHO
        for A, B in ((idx[i][:, :-1], idx[i][:, 1:]), (idx[i][:-1], idx[i][1:])):
            k = (A >= 0) & (B >= 0)
            a.append(A[k])
            b.append(B[k])
            g.append(np.full(k.sum(), s))
    for n, x, y, h in d["vias"]:
        if n != net:
            continue
        i, j = int((y - Y0) / G), int((x - X0) / G)
        c = [q for q in range(len(ls)) if idx[q, i, j] >= 0]
        for u, v in zip(c, c[1:]):
            a.append([idx[u, i, j]])
            b.append([idx[v, i, j]])
            g.append([np.pi * h * 0.02 / (RHO * abs(LZ[ls[v]] - LZ[ls[u]]))])
    a, b, g = map(np.concatenate, (a, b, g))

    def term(refs):
        o = set()
        for r, n, pl, poly in d["pads"]:
            if r in refs and n == net:
                pm = mask([poly])
                for q, l in enumerate(ls):
                    if l in pl:
                        o |= set(idx[q][pm & (idx[q] >= 0)])
        assert o, refs
        return np.array(sorted(o))

    # tie each terminal pad to a node (equipotential); inject I
    T = [term(src)] + [term(r) for r, _ in snk]
    I = np.zeros(N + len(T))
    I[N] = sum(i for _, i in snk)
    for k, (r, i) in enumerate(snk):
        I[N + 1 + k] = -i
    for k, t in enumerate(T):
        a = np.r_[a, t]
        b = np.r_[b, np.full(len(t), N + k)]
        g = np.r_[g, np.full(len(t), 1e6)]
    L = sp.coo_matrix((np.r_[g, g, -g, -g], (np.r_[a, b, a, b], np.r_[a, b, b, a])), shape=(N + len(T),) * 2).tocsr()
    nc, lab = sp.csgraph.connected_components(L)
    assert len({lab[N + k] for k in range(len(T))}) == 1, "open"
    keep = np.flatnonzero(lab == lab[N])
    keep = keep[keep != N]
    V = np.zeros(N + len(T))
    V[keep] = sl.spsolve(L[keep][:, keep].tocsc(), I[keep])
    pk = []
    for q, l in enumerate(ls):
        F = np.where(idx[q] >= 0, V[np.maximum(idx[q], 0)], np.nan)
        jx = np.abs(np.diff(F, axis=1)) * TH[l] / RHO / G
        jy = np.abs(np.diff(F, axis=0)) * TH[l] / RHO / G
        J = np.nan_to_num(np.hypot(jx[:-1], jy[:, :-1]))
        pk.append(f"{l}: p99.9 {np.quantile(J[J>.01],.999) if (J>.01).any() else 0:.2f} A/mm")
    return [V[N] - V[N + 1 + k] for k in range(len(snk))], (V[N] - V[N + 1]) / I[N], abs(V @ I), pk


def report(name, net, src, snk):
    """One line for a case. The shunt R18 splits the path to J2 into +5V and +5V_PANEL: then the drop is that of the copper
    of both nets, as it was for one net. The drop in R18 itself is not copper and is not in it."""
    legs = [(net, src, snk)]
    at_j2 = next((k for k, (r, _) in enumerate(snk) if r == PANEL), None)
    if net == "+5V" and at_j2 is not None and "+5V_PANEL" in d["ex"]:
        amps = snk[at_j2][1]
        legs = [(net, src, [(["R18.1"], i) if k == at_j2 else (r, i) for k, (r, i) in enumerate(snk)])]
        legs.append(("+5V_PANEL", ["R18.2"], [(snk[at_j2][0], amps)]))
    got = [solve(*leg) for leg in legs]
    drops, r_eff, loss, pk = got[0]
    if len(got) > 1:
        drops[at_j2] += got[1][0][0]
        r_eff, loss = r_eff + (got[1][1] if at_j2 == 0 else 0), loss + got[1][2]
        pk = [f"{leg[0]} {p}" for leg, g in zip(legs, got) for p in g[3]]
    print(
        name,
        "|",
        " ".join(f"{'+'.join(r[0:2])} {1e3*v:.2f} mV" for v, (r, _) in zip(drops, snk)),
        f"| R_eff {r_eff*1e3:.2f} mOhm | loss {loss*1e3:.1f} mW |",
        ", ".join(pk),
    )


# Score historical boards with their original J2 polarity.
PANEL, RETURN = ["J2.3", "J2.4"], ["J2.1", "J2.2"]
if any(r == "J2.1" and n in ("+5V", "+5V_PANEL") for r, n, *_ in d.get("pads", [])):
    PANEL, RETURN = RETURN, PANEL

# name: (net, source pads, [(sink pads, amps), ...]). Edit currents here.
CASES = {
    "VBUS J1 to F1": ("VBUS_RAW", ["J1.A4", "J1.A9"], [(["F1.1"], 2.55)]),
    "VBUS J1 to F1 at 2.5 A": ("VBUS_RAW", ["J1.A4", "J1.A9"], [(["F1.1"], 2.5)]),
    "+5V F1 to J2": ("+5V", ["F1.2"], [(PANEL, 2.5)]),
    "+5V panel plus LDO": ("+5V", ["F1.2"], [(PANEL, 2.05), (["U2.1"], 0.5)]),
    "+5V bench feed at TP1": ("+5V", ["F1.2"], [(["TP1.1"], 1.0)]),
    "+5V logic": ("+5V", ["F1.2"], [(["U4.20"], 0.05), (["U5.20"], 0.05), (["D2.1"], 0.04)]),
    "+3V3 U2 to U3": ("+3V3", ["U2.3"], [(["U3.2"], 0.5)]),
    "GND J2 to J1": ("GND", RETURN, [(["J1.A1", "J1.A12", "J1.B1", "J1.B12"], 2.55)]),
}

# Only the paired-supply header has these four terminals. Older boards still run the original cases.
pads = {(r, n) for r, n, *_ in d.get("pads", [])}
j6_5v = ["J6.15", "J6.16"]
j6_3v3 = ["J6.11", "J6.12"]
if all((r, "+5V") in pads for r in j6_5v) and all((r, "+3V3") in pads for r in j6_3v3):
    CASES["+5V F1 to J6"] = ("+5V", ["F1.2"], [(j6_5v, 0.2)])
    CASES["+5V all loads"] = ("+5V", ["F1.2"], [(PANEL, 2.1), (["U2.1"], 0.35), (["D2.1"], 0.04), (j6_5v, 0.2)])
    CASES["+3V3 U2 to J6"] = ("+3V3", ["U2.3"], [(["U3.2"], 0.35), (j6_3v3, 0.15)])

if __name__ == "__main__":
    for name, (net, src, snk) in CASES.items():
        report(name, net, src, snk)
