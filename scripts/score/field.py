# SPDX-License-Identifier: CERN-OHL-P-2.0
"""2D field solver for several traces at once, and a time-domain solver for the coupled network. noise.md has the errors."""

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as sl
from scipy.linalg import cho_factor, cho_solve

EPS0, MU0 = 8.854e-12, 4e-7 * np.pi
T_CU, T_MASK, ER, ER_MASK = 0.035, 0.0125, 4.4, 3.5  # mm; as scripts/routing/impedance.py


def axis(edges, lo, hi, fine, coarse):
    """Grid lines on every edge, `fine` next to it, growing by 1.6 to `coarse` away from it."""
    e = np.unique(np.round([lo, *edges, hi], 4))
    e = e[np.r_[True, np.diff(e) > 0.004]]
    out = [e[0]]
    for a, b in zip(e, e[1:]):
        half, step, x = [], fine, 0.0
        while x + step < (b - a) / 2:
            x += step
            half.append(x)
            step = min(step * 1.6, coarse)
        out += [a + v for v in half] + [b - v for v in half[::-1]] + [b]
    out = np.unique(np.round(out, 6))
    return out[np.r_[True, np.diff(out) > 1e-4]]


def matrices(top, bottom, gnd_top, gnd_bottom, h, plane, ret_top=(), ret_bottom=(), er=ER, wide=8.0, high=12.0, fine=0.0125, mask=T_MASK, t=T_CU, lid=False):
    """(C, L) per metre for the conductors top + bottom, each an (x0, x1) interval in mm.

    top lies on the dielectric of height h, bottom under it. gnd_* are grounded intervals.
    ret_* are further pieces of ground copper, each (x0, x1, d): d is the mm between its two vias, 0 if open.
    plane=True puts a full ground plane at y = 0 instead of the bottom layer. The sides are open.
    lid=True fills everything with the dielectric and grounds the top too (stripline: a test with an exact answer).
    """
    ret_top_iv, ret_bottom_iv = [iv[:2] for iv in ret_top], [iv[:2] for iv in ret_bottom]
    y_low = [0.0] if plane else [-t - mask, -t, 0.0]
    ys = axis([*y_low, h, h + t, h + t + mask], y_low[0] if plane else -high, 2 * h + t if lid else h + high, fine, 1.0)
    xs = axis([v for iv in (*top, *bottom, *gnd_top, *gnd_bottom, *ret_top_iv, *ret_bottom_iv) for v in iv], -wide, wide, fine, 0.8)
    nx, ny = len(xs), len(ys)
    xc, yc = (xs[:-1] + xs[1:]) / 2, (ys[:-1] + ys[1:]) / 2
    owner = np.full((nx, ny), -1)  # -1 free, 0 ground, k + 1 conductor k
    owner[:, -1] = 0
    owner[:, ys <= 1e-6 if plane else ys <= ys[0]] = 0
    on_top, on_bottom = (h, h + t), (-t, 0)
    named = [*((iv, on_top) for iv in top), *((iv, on_bottom) for iv in bottom),
             *((iv, on_top) for iv in ret_top_iv), *((iv, on_bottom) for iv in ret_bottom_iv)]
    for k, (iv, y) in [*enumerate(named, 1), *((0, (iv, on_top)) for iv in gnd_top), *((0, (iv, on_bottom)) for iv in gnd_bottom)]:
        owner[np.ix_((xs >= iv[0] - 2.1e-3) & (xs <= iv[1] + 2.1e-3), (ys >= y[0] - 1e-6) & (ys <= y[1] + 1e-6))] = k
    e = np.ones((nx - 1, ny - 1))
    e[:, (yc > 0) & (yc < h)] = er
    if mask:
        for ivs, near, over in (((*top, *gnd_top, *ret_top_iv), (h, h + mask), (h, h + t + mask)), ((*bottom, *gnd_bottom, *ret_bottom_iv), (-mask, 0), (-t - mask, 0))):
            cu = np.any([(xc > a - mask) & (xc < b + mask) for a, b in ivs], axis=0) if ivs else np.zeros(nx - 1, bool)
            row = (yc > near[0]) & (yc < near[1])
            e[:, row] = np.maximum(e[:, row], ER_MASK)
            e[np.ix_(cu, (yc > over[0]) & (yc < over[1]))] = ER_MASK
    if lid:
        e[:] = er
    n = len(named)
    dx, dy = np.diff(xs), np.diff(ys)
    idx = np.arange(nx * ny).reshape(nx, ny)

    def cap(e):
        p = np.zeros((nx + 1, ny + 1))
        p[1:-1, 1:-1] = e
        dX, dY = np.r_[0, dx, 0], np.r_[0, dy, 0]
        gx = (p[1:-1, :-1] * dY[:-1] + p[1:-1, 1:] * dY[1:]) / 2 / dx[:, None]
        gy = (p[:-1, 1:-1] * dX[:-1, None] + p[1:, 1:-1] * dX[1:, None]) / 2 / dy
        a = np.r_[idx[:-1].ravel(), idx[:, :-1].ravel()]
        b = np.r_[idx[1:].ravel(), idx[:, 1:].ravel()]
        g = np.r_[gx.ravel(), gy.ravel()]
        m = sp.coo_matrix((np.r_[g, g, -g, -g], (np.r_[a, b, a, b], np.r_[a, b, b, a])), shape=(nx * ny,) * 2).tocsr()
        o = owner.ravel()
        u = o < 0
        V = (o[:, None] == np.arange(1, n + 1)).astype(float)
        V[u] = sl.splu(m[u][:, u].tocsc(), permc_spec="MMD_AT_PLUS_A", options=dict(SymmetricMode=True)).solve(-(m[u][:, ~u] @ V[~u]))
        return V.T @ (m @ V) * EPS0

    ns = len(top) + len(bottom)
    Cf = cap(e)
    C = Cf[:ns, :ns]
    M = MU0 * EPS0 * np.linalg.inv(cap(np.ones_like(e)))
    p, ds = [], []
    for base, ret in ((ns, ret_top), (ns + len(ret_top), ret_bottom)):
        for j, iv in enumerate(ret):
            if iv[2] > 0:
                p.append(base + j)
                ds.append(iv[2])
    if not p:
        L = M[:ns, :ns]
    else:
        r = 0.15
        k = np.sqrt(r**2 + h**2)
        Lv = 2e-10 * (h * np.log((h + k) / r) + 1.5 * (r - k))
        s_idx, p_idx = np.arange(ns), np.array(p)
        Mpp = M[np.ix_(p_idx, p_idx)] + np.diag(2 * Lv / (np.array(ds) * 1e-3))
        L = M[:ns, :ns] - M[np.ix_(s_idx, p_idx)] @ np.linalg.solve(Mpp, M[np.ix_(p_idx, s_idx)])
    return C, L


def ramp(t, rise):
    """Unit edge, raised cosine; rise is the full 0 to 100 % time (10-90 % is 0.59 of it)."""
    return (1 - np.cos(np.pi * np.clip(t / rise, 0, 1))) / 2


def transient(C, L, A, G, R, J, shape, probes, dt):
    """C dv/dt + G v + A i = J shape(t), L di/dt + R i = A' v, by the trapezoidal rule from rest.

    A: nodes x branches, +1 where the branch leaves. J: nodes x cases. shape: steps x cases.
    Returns v at the probe nodes: steps x probes x cases."""
    W = cho_solve(cho_factor(2 * L / dt + np.diag(R)), np.eye(len(L)))
    AW = A @ W
    K = cho_solve(cho_factor(2 * C / dt + G + (A @ AW.T).T), np.eye(len(C)))
    Zm, Cm = 2 * L / dt - np.diag(R), 2 * C / dt - G
    v, i = np.zeros_like(J), np.zeros((len(L), J.shape[1]))
    out = [v[probes]]
    for s0, s1 in zip(shape, shape[1:]):
        hist = AW @ (A.T @ v + Zm @ i)
        v1 = K @ (Cm @ v - A @ i + J * (s0 + s1) - hist)
        i = W @ (A.T @ (v + v1) + Zm @ i)
        v = v1
        out.append(v[probes])
    return np.array(out)
