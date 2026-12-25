#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=2", "scipy>=1.14"]
# ///
"""Impedance of an outer-layer trace or pair over its ground plane.

2D finite-difference field solve with a 12.5 um solder mask. A 0.35 mm single
trace gives 50 ohm on JLC's 7628 stackup, which is the sanity check.

Usage: uv run impedance.py WIDTH [GAP] [--height 0.2104] [--er 4.4] [--side 0.2]
Our 2-layer board has 1.51 mm to the ground on the back, so give --height 1.51, and
--side for the GND pour beside the lines, which matters there.
Without GAP it reports a single trace, with it the differential impedance.
"""

import argparse

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as sl


def cap(w, s, mode, er=True, h=0.2104, t=0.035, d=0.0125, W=3.0, H=2.0, m=0.0125, ers=4.4, side=None):
    nx = int(W / d) + 1
    ny = int(H / d) + 1
    x = np.arange(nx) * d
    y = np.arange(ny) * d
    hh = round(h / d) * d
    tt = max(1, round(t / d)) * d
    # half-problem, symmetry plane at x=0: odd -> V=0 there, even -> Neumann. single: s=None, centred at x=0
    X, Y = np.meshgrid(x, y, indexing="ij")
    if s is None:
        c = X <= w / 2 + 1e-9
    else:
        c = (X >= s / 2 - 1e-9) & (X <= s / 2 + w + 1e-9)
    c &= (Y >= hh - 1e-9) & (Y <= hh + tt + 1e-9)
    xc = (x[:-1] + d / 2)[:, None]
    yc = (y[:-1] + d / 2)[None, :]
    e = np.ones((nx - 1, ny - 1))
    if er:
        e = np.where(yc < hh, ers, e)
        e = np.where((yc > hh) & (yc < hh + m + 1e-9), 3.5, e)
        lo, hi = (0, w / 2) if s is None else (s / 2, s / 2 + w)
        e = np.where((yc > hh) & (yc < hh + tt + m) & (xc > lo - m) & (xc < hi + m), 3.5, e)
    ep = np.zeros((nx + 1, ny + 1))
    ep[1:-1, 1:-1] = e
    gx = (ep[1:, :-1] + ep[1:, 1:]) / 2
    gy = (ep[:-1, 1:] + ep[1:, 1:]) / 2  # to x+1, y+1
    idx = lambda i, j: i * ny + j
    N = nx * ny
    I, J = np.meshgrid(np.arange(nx), np.arange(ny), indexing="ij")
    k = idx(I, J)
    a = k[:-1, :].ravel()
    b = k[1:, :].ravel()
    g = gx[:-1, :].ravel()
    a2 = k[:, :-1].ravel()
    b2 = k[:, 1:].ravel()
    g2 = gy[:, :-1].ravel()
    A = np.r_[a, a2]
    B = np.r_[b, b2]
    G = np.r_[g, g2]
    L = sp.coo_matrix((np.r_[G, G, -G, -G], (np.r_[A, B, A, B], np.r_[A, B, B, A])), shape=(N, N)).tocsr()
    fix = (Y < 1e-9) | (X > W - 1e-9) | (Y > H - 1e-9) | c
    if s is not None and mode == "odd":
        fix |= X < 1e-9
    if side is not None:  # GND pour beside the trace, this far away
        fix |= (X >= (w / 2 if s is None else s / 2 + w) + side - 1e-9) & (Y >= hh - 1e-9) & (Y <= hh + tt + 1e-9)
    V = np.where(c, 1.0, 0.0).ravel()
    f = fix.ravel()
    u = ~f
    V[u] = sl.spsolve(L[u][:, u], -L[u][:, f] @ V[f])
    C = V @ (L @ V) * 8.854e-12
    return C * (2 if s is None else 1)


c0 = 2.998e8


def z(w, s=None, mode="odd", **kw):
    C = cap(w, s, mode, **kw)
    C0 = cap(w, s, mode, False, **kw)
    return 1 / (c0 * np.sqrt(C * C0)), C / C0


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("width", type=float)
    a.add_argument("gap", type=float, nargs="?")
    a.add_argument("--height", type=float, default=0.2104, help="dielectric to the plane, mm")
    a.add_argument("--er", type=float, default=4.4)
    a.add_argument("--side", type=float, help="gap to a GND pour on both sides, mm")
    a = a.parse_args()
    box = dict(W=8.0, H=6.0, d=0.025) if a.height > 0.5 else {}  # a far plane needs a bigger box around the field
    ohms, eeff = z(a.width, a.gap, h=a.height, ers=a.er, side=a.side, **box)
    print(f"{'Zdiff' if a.gap else 'Z0'} {ohms * (2 if a.gap else 1):.1f} ohm, effective er {eeff:.2f}")
