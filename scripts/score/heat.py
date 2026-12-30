#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.11,<3.15"
# dependencies = ["numpy==2.3.5", "scipy==1.17.1", "pillow==12.0.0", "matplotlib==3.10.7"]
# ///
"""Calculated temperatures of the board: a table for each part and a picture of each side like the shot of a thermal camera.

Usage:
  uv run scripts/score/heat.py [--board FILE] [--air bench] [--load cap] [--vin 5.1] [--out DIR] [--grid 0.25] [--settings FILE]

--load and --vin can be given several times; the default is every load at 5.1 V. Writes heat.json, and one picture of each side
for each case, to build/heat. Report only: it always exits 0 when the board can be calculated. Settings and sources: heat.toml.

How: two sheets of cells, one for each side, each with the real copper of its face and half of the FR4. Holes join them. A
part is a heat source with a resistance to each pad and one to the top of its body; the body gives heat to the air and, through
the gap under it, to the board. Each face loses heat by natural convection and by radiation, both from its own temperature.
The heat of the supply current arises where the current flows. Nothing is measured: docs/heat-tool.md has the errors.
"""

import argparse
import json
import os
import sys
import tomllib
from pathlib import Path

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_v, "1")

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as sl

HERE = Path(__file__).resolve().parent
FINE = 0.0625  # mm, the raster of the copper; every grid must be a multiple of twice this
SIGMA, KELVIN, K_AIR = 5.67e-8, 273.15, 0.027
THICK = 1.6  # mm of FR4
RHO = 1.72e-8  # ohm m at 20 C
HEAT_CU, HEAT_FR4, HEAT_BODY = 3.45e6, 2.0e6, 2.0e6  # J/(m3 K)


def convection(t, air, size, face="vertical"):
    """W/(m2 K) of natural convection at each surface temperature. size: m, the side of the plate.

    Churchill and Chu for a vertical plate, McAdams for a face that looks up or down, with area / edge as the length.
    """
    dt = np.maximum(np.abs(t - air), 0.5)
    film = (t + air) / 2 + KELVIN
    nu, alpha, k = 1.59e-5 * (film / 300) ** 1.75, 2.25e-5 * (film / 300) ** 1.75, 0.0263 * (film / 300) ** 0.8
    n = size if face == "vertical" else size / 4
    ra = 9.81 / film * dt * n**3 / (nu * alpha)
    if face == "vertical":
        return k / n * (0.68 + 0.515 * ra**0.25)
    return k / n * (0.54 if face == "up" else 0.27) * ra**0.25


def radiation(t, wall, emissivity):
    a, b = t + KELVIN, wall + KELVIN
    return emissivity * SIGMA * (a * a + b * b) * (a + b)


class Sheets:
    """The bare board. fine: (2, H, W) raster of FINE mm: -1 no board, 0 FR4, above 0 the number of a net."""

    def __init__(self, fine, pitch, drills=(), cfg=None, copper_mm=None, emissivity=None):
        self.cfg = c = cfg or tomllib.loads((HERE / "heat.toml").read_text())["board"]
        self.p, n = pitch, round(pitch / FINE)
        assert abs(n * FINE - pitch) < 1e-9 and n % 2 == 0, "the grid must be a multiple of 0.125 mm"
        fine = fine[:, : fine.shape[1] // n * n, : fine.shape[2] // n * n]
        _, H, W = fine.shape
        H, W = H // n, W // n
        self.shape = (2, H, W)
        cell = fine.reshape(2, H, n, W, n)
        self.ok = (cell >= 0).mean((2, 4)) > 0.5
        self.cover = (cell > 0).mean((2, 4))
        self.id = np.full(self.shape, -1)
        self.id[self.ok] = np.arange(self.ok.sum())
        self.n = int(self.ok.sum())
        self.t_cu = (copper_mm or c["copper_mm"]) / 1000
        fr4 = c["fr4_plane"] * THICK / 2000
        a, b, g, self.lanes = [], [], [], []
        for axis in (1, 2):
            # A lane is a row of the fine raster from the middle of a cell to the middle of the next; it carries if one net fills it.
            f = np.moveaxis(fine, axis, 1)
            ids = np.moveaxis(self.id, axis, 1)
            rows = f[:, n // 2 : f.shape[1] - n // 2].reshape(2, -1, n, f.shape[2])
            same = np.where((rows == rows[:, :, :1]).all(2), rows[:, :, 0], 0).reshape(2, ids.shape[1] - 1, ids.shape[2], n)
            good = (ids[:, :-1] >= 0) & (ids[:, 1:] >= 0)
            i, j, s = ids[:, :-1][good], ids[:, 1:][good], same[good]
            a.append(i), b.append(j), g.append(fr4 + c["copper"] * self.t_cu * (s > 0).mean(1))
            self.lanes.append((i, j, s))
        both = self.ok.all(0)
        a.append(self.id[0][both]), b.append(self.id[1][both])
        g.append(np.full(both.sum(), c["fr4_through"] * (pitch / 1000) ** 2 / (THICK / 1000)))
        # Eight points round each plated hole, so that a finer grid does not press the heat into one cell.
        self.barrels = []
        turn = np.arange(8) * np.pi / 4 + 0.2
        for x, y, d in drills:
            i = np.clip(((y + d / 2 * np.sin(turn)) / pitch).astype(int), 0, H - 1)
            j = np.clip(((x + d / 2 * np.cos(turn)) / pitch).astype(int), 0, W - 1)
            u, v = self.id[0, i, j], self.id[1, i, j]
            k = (u >= 0) & (v >= 0)
            wall = np.pi * d * c["barrel_mm"] * 1e-3 / THICK / 8  # m of cross-section per m of length
            net = fine[0, min(int(y / FINE + d / 2 / FINE + 1), fine.shape[1] - 1), min(int(x / FINE), fine.shape[2] - 1)]
            self.barrels.append((net, u[k], v[k], wall))
            a.append(u[k]), b.append(v[k]), g.append(np.full(k.sum(), c["copper"] * wall))
        self.edges = [np.concatenate(v) for v in (a, b, g)]
        # The rim of the board belongs to the face next to it.
        pad = np.pad(self.ok, ((0, 0), (1, 1), (1, 1)))
        rim = sum((~pad[:, 1 + dy : H + 1 + dy, 1 + dx : W + 1 + dx]).astype(int) for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)))
        self.area = ((pitch**2 + rim * pitch * THICK / 2) * 1e-6)[self.ok]
        self.side = np.repeat([0, 1], [self.ok[0].sum(), self.ok[1].sum()])
        self.eps = np.full(self.n, float(c["emissivity"]))
        if emissivity is not None:  # copper without mask
            self.eps = (c["emissivity"] + (emissivity - c["emissivity"]) * self.cover)[self.ok]
        self.mass = ((self.cover * self.t_cu * HEAT_CU + THICK / 2000 * HEAT_FR4) * (pitch / 1000) ** 2)[self.ok]

    def cells(self, side, x0, y0, x1, y1):
        """Cells of one side whose middle is in the box, or the nearest one."""
        _, H, W = self.shape
        i, j = ((np.arange(m) + 0.5) * self.p for m in (H, W))
        i, j = np.flatnonzero((i >= y0) & (i < y1)), np.flatnonzero((j >= x0) & (j < x1))
        i = i if len(i) else [min(int((y0 + y1) / 2 / self.p), H - 1)]
        j = j if len(j) else [min(int((x0 + x1) / 2 / self.p), W - 1)]
        got = self.id[side][np.ix_(i, j)].ravel()
        return got[got >= 0]


def current(s, net, feeds, hot=40.0):
    """Heat in each cell (W) and the total, for direct current in one net. feeds: [(cells, amps)], the sum is zero."""
    rho = RHO * (1 + 0.0039 * (hot - 20))
    a = [i for i, _, _ in s.lanes] + [u for n, u, _, _ in s.barrels if n == net]
    b = [j for _, j, _ in s.lanes] + [v for n, _, v, _ in s.barrels if n == net]
    g = [s.t_cu / rho * (lane == net).mean(1) for _, _, lane in s.lanes] + [np.full(len(u), w / rho) for n, u, _, w in s.barrels if n == net]
    a, b, g = map(np.concatenate, (a, b, g))
    k = g > 0
    a, b, g = a[k], b[k], g[k]
    I, m = np.zeros(s.n + len(feeds)), len(a)
    for t, (cells, amps) in enumerate(feeds):
        I[s.n + t] = amps
        a, b, g = np.r_[a, cells], np.r_[b, np.full(len(cells), s.n + t)], np.r_[g, np.full(len(cells), 1e5)]
    L = laplace(a, b, g, len(I))
    part = sp.csgraph.connected_components(L)[1]
    at = part[s.n]
    if any(part[s.n + t] != at for t in range(len(feeds))):
        raise SystemExit(f"net {net}: the copper between its loads is open")
    keep = np.flatnonzero(part == at)
    keep = keep[keep != s.n]
    V = np.zeros(len(I))
    V[keep] = sl.splu(L[keep][:, keep].tocsc(), permc_spec="MMD_AT_PLUS_A", options=dict(SymmetricMode=True)).solve(I[keep])
    loss = g[:m] * (V[a[:m]] - V[b[:m]]) ** 2
    return (np.bincount(a[:m], loss / 2, s.n) + np.bincount(b[:m], loss / 2, s.n)), abs(V @ I)


def laplace(a, b, g, n):
    return sp.coo_matrix((np.r_[g, g, -g, -g], (np.r_[a, b, a, b], np.r_[a, b, b, a])), shape=(n, n)).tocsr()


class Model:
    """The board with its parts. parts: dicts with ref, side, box (mm), height, top (K/W) and links [(cells, K/W)]."""

    def __init__(self, s, parts=()):
        self.s, self.parts = s, list(parts)
        n = self.n = s.n + 2 * len(self.parts)  # after the cells: junction and top of the body of each part
        a, b, g = [[v] for v in s.edges]
        self.area = np.r_[s.area, np.zeros(2 * len(self.parts))]
        self.eps = np.r_[s.eps, np.full(2 * len(self.parts), s.cfg["emissivity"])]
        self.side = np.r_[s.side, [side for q in self.parts for side in (q["side"],) * 2]].astype(int)
        self.own = np.zeros(n)  # size of a body, for its own convection; 0 for the board
        self.mass = np.r_[s.mass, np.zeros(2 * len(self.parts))]
        gap = s.cfg["gap_mm"] / 1000
        for k, q in enumerate(self.parts):
            J, S = s.n + 2 * k, s.n + 2 * k + 1
            for cells, r in q["links"]:
                a.append(cells), b.append(np.full(len(cells), J)), g.append(np.full(len(cells), 1 / r / len(cells)))
            a.append([J]), b.append([S]), g.append([1 / q["top"]])
            x0, y0, x1, y1 = q["box"]
            w, d, h = (x1 - x0) / 1000, (y1 - y0) / 1000, q["height"] / 1000
            under = s.cells(q["side"], x0, y0, x1, y1)
            under = under[self.area[under] > 0]
            if len(under):  # moulding compound of half the body and the air gap, in series
                r = q["top"] + gap / (K_AIR * w * d)
                a.append(under), b.append(np.full(len(under), J)), g.append(np.full(len(under), 1 / r / len(under)))
                self.area[under] = 0
            self.area[S], self.own[S] = w * d + 2 * (w + d) * h, np.sqrt(w * d)
            self.mass[J] = self.mass[S] = w * d * h * HEAT_BODY / 2
        self.L = laplace(*map(np.concatenate, (a, b, g)), n)
        self.lu = {}  # one for the steady state, one for each time step

    def _faces(self, T, air):
        """(conductance to the surroundings, the same times their temperature) of each node."""
        G, Q = np.zeros(self.n), np.zeros(self.n)
        for f, name in enumerate("FB"):
            e, k = air[name], (self.side == f) & (self.area > 0)
            t, A = T[k], self.area[k]
            # The size is that of the whole board, the usual way to use these formulas.
            size = np.sqrt(self.s.area[self.s.side == f].sum())
            h = np.full(k.sum(), float(e["h"])) if "h" in e else convection(t, e["air"], np.where(self.own[k] == 0, size, self.own[k]), e.get("face", "vertical"))
            r = radiation(t, e["wall"], self.eps[k] * e.get("view", 1))
            G[k], Q[k] = A * (h + r), A * (h * e["air"] + r * e["wall"])
        return G, Q

    def solve(self, q, air, start=None, seconds=None, steps=12):
        """Temperatures in C, steady, or `seconds` after `start`. q: W in each node."""
        T = np.full(self.n, (air["F"]["air"] + air["B"]["air"]) / 2 + 20.0) if start is None else start.copy()
        C = self.mass * steps / seconds if seconds else np.zeros(self.n)
        for _ in range(steps if seconds else 1):
            old = T.copy()
            for _ in range(40):
                G, Q = self._faces(T, air)
                A, rhs = self.L + sp.diags(G + C), q + Q + C * old
                if seconds not in self.lu:
                    self.lu[seconds] = sl.splu(A.tocsc(), permc_spec="MMD_AT_PLUS_A", options=dict(SymmetricMode=True))
                new, bad = sl.cg(A, rhs, x0=T, rtol=1e-8, maxiter=60, M=sl.LinearOperator(A.shape, self.lu[seconds].solve))
                if bad:
                    del self.lu[seconds]
                    continue
                change, T = np.abs(new - T).max(), new
                if change < 0.01:
                    break
            else:
                raise SystemExit("the temperatures do not settle")
        G, Q = self._faces(T, air)
        self.out = float((G * T - Q).sum())  # W to the surroundings
        return T


# ---- the board file ----


def raster(geo):
    """(fine raster, {net: number}, {pad name: [(side, box, net)]}, plated drills, corner) of geometry.json."""
    from PIL import Image, ImageDraw

    xy = np.array(geo["outline"])
    x0, y0 = xy.min(0)
    W, H = (int(np.ceil(v / FINE / 16) * 16) for v in np.ptp(xy, axis=0))
    out = lambda ring: [((x - x0) / FINE - 0.5, (y - y0) / FINE - 0.5) for x, y in ring]
    edge = Image.new("L", (W, H))
    for i, ring in enumerate([geo["outline"], *geo["holes"]]):
        ImageDraw.Draw(edge).polygon(out(ring), int(i == 0))
    nets, pads, images = {}, {}, {"F": Image.new("I", (W, H)), "B": Image.new("I", (W, H))}
    for e in sorted((e for e in geo["copper"] if e["layer"] in images), key=lambda e: e["kind"] != "zone"):
        number = nets.setdefault(e["net"] or f"alone {len(nets)}", len(nets) + 1)
        for poly, *holes in e["polys"]:
            if holes:
                m = Image.new("L", (W, H))
                for i, ring in enumerate([poly, *holes]):
                    ImageDraw.Draw(m).polygon(out(ring), int(i == 0) * 255)
                images[e["layer"]].paste(number, (0, 0, W, H), m)
            else:
                ImageDraw.Draw(images[e["layer"]]).polygon(out(poly), number)
            if e["kind"] == "pad":
                q = np.array(poly) - (x0, y0)
                pads.setdefault(e["name"], []).append(("FB".index(e["layer"]), (*q.min(0), *q.max(0)), e["net"]))
    fine = np.stack([np.asarray(images[k]) for k in "FB"]).astype(int)
    drills = [(x - x0, y - y0, d) for x, y, d, plated in geo["drills"] if plated]
    for x, y, d, plated in geo["drills"]:
        if not plated:
            ImageDraw.Draw(edge).ellipse([(v - d / 2) / FINE for v in (x - x0, y - y0)] + [(v + d / 2) / FINE for v in (x - x0, y - y0)], fill=0)
    fine[:, np.asarray(edge) == 0] = -1
    return fine, nets, pads, drills, (x0, y0)


def body(s, ref, spec, box, side, pads):
    """One entry for Model from a [parts.X] table."""
    mine = [(name.split(".", 1)[1], b, f) for name, v in pads.items() if name.split(".", 1)[0] == ref for f, b, _ in v]
    size = lambda b: (b[2] - b[0]) * (b[3] - b[1])
    tab = max(mine, key=lambda m: size(m[1]))[1]
    links = []
    for key, r in spec.items():
        if key == "all":
            links.append((np.unique(np.concatenate([s.cells(f, *b) for _, b, f in mine if f == side])), r))
        elif key == "tab" or key.isdigit():
            links += [(s.cells(f, *b), r) for name, b, f in mine if (b is tab if key == "tab" else name == key and not ("tab" in spec and b is tab))]
    return dict(ref=ref, side=side, box=box, height=spec["height"], top=spec["top"], links=links)


def losses(load, vin, r, refs):
    """{part: W} and the currents. All formulas are those of layout-notes.md, "Heat"."""
    buffers = 2 * r["buffer_ma"] / 1000
    ldo = load["radio"] + 0.004  # and the sensors, D4 and the pull resistors
    total = load["panel"] + ldo + load["led"] + buffers + 0.002
    at = vin - total * (r["F1"] + r["J1"] / 2)  # the way back is lost too, but not in the voltage between +5V and ground at U2
    f = load["clock"] * 1e6
    out = {
        "U2": max(at - 3.3, 0) * ldo,
        "U3": 3.3 * load["radio"],
        "F1": total**2 * r["F1"],
        "J1": total**2 * r["J1"],
        "J2": load["panel"] ** 2 * r["J2"],
        "R18": load["panel"] ** 2 * r["R18"],
        "D2": at * load["led"],
        # clock, 4 colours at a quarter of it on U5; 2 colours on U4
        "U5": at**2 * r["buffer_pf"] * 1e-12 * f * (1 + 4 / 4) + at * r["buffer_ma"] / 1000,
        "U4": at**2 * r["buffer_pf"] * 1e-12 * f * (2 / 4) + at * r["buffer_ma"] / 1000,
    }
    return {k: v for k, v in out.items() if k in refs}, dict(total=total, ldo=ldo, panel=load["panel"], led=load["led"], at=at)


def copper_heat(s, nets, pads, amps):
    """W in each cell from the supply currents, and {net: W}."""

    def pad(net, *starts):
        got = [s.cells(f, *b) for name, v in pads.items() for f, b, n in v if n == net and name.startswith(starts)]
        return np.unique(np.concatenate(got)) if got else None

    five = "+5V_PANEL" if "+5V_PANEL" in nets else "+5V"
    P, I, U, D = amps["panel"], amps["total"], amps["ldo"], amps["led"]
    small = I - P - U - D  # the buffers: into the +5V copper at U5
    cases = [
        ("VBUS_RAW", [(("J1.",), I), (("F1.",), -I)]),
        ("+5V", [(("F1.",), I), (("R18.",) if five != "+5V" else ("J2.",), -P), (("U2.",), -U), (("D2.",), -D), (("U5.",), -small)]),
        ("+3V3", [(("U2.",), U), (("U3.",), -U)]),
        ("GND", [(("J1.",), -I), (("J2.",), P), (("U3.",), U), (("D2.",), D), (("U5.",), small)]),
    ]
    if five != "+5V":
        cases.append((five, [(("R18.",), P), (("J2.",), -P)]))
    heat, each = np.zeros(s.n), {}
    for net, feeds in cases:
        feeds = [(pad(net, *names), a) for names, a in feeds]
        if net not in nets or any(c is None for c, _ in feeds):
            raise SystemExit(f"{net}: a part of the supply path is missing on this board")
        q, each[net] = current(s, nets[net], feeds)
        heat += q
    return heat, each


class Board:
    def __init__(self, geo, settings, pitch=0.25):
        self.cfg = settings
        fine, self.nets, self.pads, drills, (x0, y0) = raster(geo)
        self.s = Sheets(fine, pitch, drills, settings["board"])
        self.bodies = {r: ("FB".index(f), (b[0] - x0, b[1] - y0, b[2] - x0, b[3] - y0)) for r, (f, b) in geo["bodies"].items()}
        parts = [body(self.s, r, spec, self.bodies[r][1], self.bodies[r][0], self.pads) for r, spec in settings["parts"].items() if r in self.bodies]
        self.m = Model(self.s, parts)
        self.unit, self.last = {}, {}

    def power(self, load, vin):
        watts, amps = losses(load, vin, self.cfg["losses"], self.bodies)
        key = tuple(round(v, 6) for k, v in amps.items() if k != "at")
        if key not in self.unit:
            self.unit[key] = copper_heat(self.s, self.nets, self.pads, amps)
        heat, each = self.unit[key]
        q = np.r_[heat, np.zeros(2 * len(self.m.parts))]
        for k, part in enumerate(self.m.parts):
            q[self.s.n + 2 * k] = watts.get(part["ref"], 0)
        return q, watts, each, amps

    def case(self, name, vin, setting):
        load = self.cfg["loads"][name]
        air = setting if "F" in setting else setting.get(name) or setting[load["start"]]
        q, watts, each, amps = self.power(load, vin)
        start = self.last.get((load.get("start"), vin, id(setting)))
        if "start" in load and start is None:
            start = self.case(load["start"], vin, setting)["T"]
        T = self.m.solve(q, air, start, load.get("seconds"))
        self.last = {(name, vin, id(setting)): T}
        rows = []
        for k, part in enumerate(self.m.parts):
            spec = self.cfg["parts"][part["ref"]]
            J, S = T[self.s.n + 2 * k], T[self.s.n + 2 * k + 1]
            pad = T[part["links"][0][0]].mean()
            row = dict(part=part["ref"], watts=round(watts.get(part["ref"], 0), 4), pads=round(pad, 1), body=round(S, 1))
            if spec.get("at") == "junction":
                row["junction"] = round(J, 1)
            if "limit" in spec:
                row.update(limit=spec["limit"], at=spec["at"], room=round(spec["limit"] - (J if spec["at"] == "junction" else pad), 1))
            rows.append(row)
        total = q.sum()
        return dict(load=name, vin=vin, watts=round(total, 3), copper_watts={k: round(v, 4) for k, v in each.items()}, volts_after_fuse=round(amps["at"], 3), out_watts=round(self.m.out, 3), rows=rows, T=T)

    def field(self, T, side):
        """What a camera sees: the board, and the tops of the bodies on it."""
        f = np.full(self.s.shape[1:], np.nan)
        f[self.s.ok[side]] = T[: self.s.n][self.s.side == side]
        for k, part in enumerate(self.m.parts):
            if part["side"] == side:
                x0, y0, x1, y1 = (int(round(v / self.s.p)) for v in part["box"])
                f[max(y0, 0) : y1, max(x0, 0) : x1] = T[self.s.n + 2 * k + 1]
        return f


def picture(board, result, air, title, file):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    from matplotlib.patheffects import withStroke

    lo, hi = air["scale"]
    rows = {r["part"]: r for r in result["rows"]}
    for side, name in enumerate("FB"):
        f = board.field(result["T"], side)
        H, W = (n * board.s.p for n in f.shape)
        fig, ax = plt.subplots(figsize=(11, 8.2), layout="constrained", facecolor="#101014")
        ax.set_facecolor("#101014")
        # The back is drawn as you see it when you turn the board over: left and right change places.
        im = ax.imshow(f, extent=(0, W, H, 0), cmap="inferno", vmin=lo, vmax=hi, interpolation="bilinear" if side else "nearest")
        for r, (on, (x0, y0, x1, y1)) in board.bodies.items():
            if on == side:
                ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, ec="#ffffff55", lw=0.6))
            if on == side and r in rows:
                text = f"{r}\n{rows[r]['body']:.0f}"
                small = min(x1 - x0, y1 - y0) < 5
                ax.annotate(text, ((x0 + x1) / 2, y0 if small else (y0 + y1) / 2), xytext=(0, 4 if small else 0), textcoords="offset points", ha="center", va="bottom" if small else "center", fontsize=8.5, color="white", weight="bold", path_effects=[withStroke(linewidth=2, foreground="black")])
        spot = np.unravel_index(np.nanargmax(f), f.shape)
        ax.plot((spot[1] + 0.5) * board.s.p, (spot[0] + 0.5) * board.s.p, "+", ms=16, mew=1.6, color="#66ffcc")
        ax.plot([W - 23, W - 3], [H + 2.2, H + 2.2], color="white", lw=3, clip_on=False)
        ax.text(W - 13, H + 3, "20 mm", color="white", ha="center", va="top")
        ax.set_title(f"{'Back, panel side' if side else 'Front, parts side'}: hottest spot {np.nanmax(f):.0f} °C\n{title}", color="white", loc="left", fontsize=12)
        ax.set_xlim(W, 0) if side else ax.set_xlim(0, W)
        ax.set_ylim(H + 6, 0)
        ax.axis("off")
        bar = fig.colorbar(im, ax=ax, shrink=0.85, extend="both")
        bar.set_label("Surface, °C (calculated)", color="white")
        bar.ax.tick_params(colors="white")
        fig.savefig(f"{file}-{'back' if side else 'front'}.png", dpi=110, facecolor=fig.get_facecolor())
        plt.close(fig)


def table(result):
    out = ["| Part | W | Tab or pads | Body | Junction | Limit | Room |", "|---|---|---|---|---|---|---|"]
    for r in result["rows"]:
        out.append(f"| {r['part']} | {r['watts']:.3f} | {r['pads']:.1f} | {r['body']:.1f} | {r.get('junction', '')} | {r.get('limit', '')} | {r.get('room', '')} |")
    return "\n".join(out)


def geometry(board, out):
    sys.path.insert(0, str(HERE.parent))
    from check import KPY, run

    run(KPY, HERE / "geometry.py", board, out)
    return json.loads((Path(out) / "geometry.json").read_text())


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--board", type=Path, default=HERE.parents[1] / "calclock.kicad_pcb")
    a.add_argument("--geometry", type=Path, help="use this geometry.json, without KiCad")
    a.add_argument("--settings", type=Path, default=HERE / "heat.toml")
    a.add_argument("--air", default="bench")
    a.add_argument("--load", action="append")
    a.add_argument("--vin", action="append", type=float)
    a.add_argument("--grid", type=float, default=0.25)
    a.add_argument("--out", type=Path, default=HERE.parents[1] / "build" / "heat")
    a.add_argument("--no-pictures", action="store_true")
    o = a.parse_args()
    cfg = tomllib.loads(o.settings.read_text())
    if o.air not in cfg["air"]:
        a.error(f"--air must be one of {', '.join(cfg['air'])}")
    for name in o.load or []:
        if name not in cfg["loads"]:
            a.error(f"--load must be one of {', '.join(cfg['loads'])}")
    o.out.mkdir(parents=True, exist_ok=True)
    geo = json.loads(o.geometry.read_text()) if o.geometry else geometry(o.board, o.out)
    b, air, results = Board(geo, cfg, o.grid), cfg["air"][o.air], []
    for vin in o.vin or [5.1]:
        for name in o.load or cfg["loads"]:
            r = b.case(name, vin, air)
            title = f"{name}, {vin} V at J1, {r['watts']:.2f} W, air setting {o.air}"
            print(f"\n{title}\n\n{table(r)}")
            if not o.no_pictures:
                picture(b, r, air, title, o.out / f"{o.air}-{name}-{vin}")
            r.pop("T")
            results.append(r)
    (o.out / "heat.json").write_text(json.dumps(dict(air=o.air, grid=o.grid, cases=results), indent=1) + "\n")


if __name__ == "__main__":
    main()
