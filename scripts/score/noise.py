#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10,<3.15"
# dependencies = [
#   "shapely==2.1.2",
#   "numpy==2.2.6; python_version < '3.11'", "numpy==2.3.5; python_version >= '3.11'",
#   "scipy==1.15.3; python_version < '3.11'", "scipy==1.17.1; python_version >= '3.11'",
# ]
# ///
"""Crosstalk of every signal: real copper -> cross sections -> coupled network -> noise. noise.md explains it.

Usage: uv run scripts/score/noise.py geometry.json    prints JSON. geometry.json comes from geometry.py.
"""

import json
import math
import os
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path
from typing import NamedTuple

import numpy as np
import scipy.sparse as sp
import shapely
from field import matrices, ramp, transient
from scipy.sparse.csgraph import connected_components
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

POWER = ("GND", "+5V", "+5V_PANEL", "+3V3", "VBUS_RAW")
CELL = 1.5  # mm of track per network cell; noise.md has the error
REACH = 6.0  # mm: conductors further to the side are left out
DATA, ROW = ("R1", "G1", "B1", "R2", "G2", "B2"), "ABCD"
SIGNALS = (*DATA, *ROW, "CLK", "LAT", "OE")
MCU = {s: (s if s in DATA else "HUB_" + s) + "_MCU" for s in SIGNALS}  # 3.3 V, from the ESP32-S3
OUT = {s: "HUB_" + s for s in SIGNALS}  # 5 V, from the 74HCT245 buffers
BUS = {"in": MCU, "out": OUT}
DT, STEPS = 0.1e-9, 250  # 25 ns: half a clock at 20 MHz
PARALLEL = math.cos(math.radians(45))

# Resistors (ohm) and capacitors from a net or pin to a quiet rail: schematic values
SHUNT_R = {"EN": 10e3, "BOOT_IO0": 10e3, "BTN_USER": 10e3, "HUB_OE_MCU": 10e3, "I2C_SDA": 5.1e3, "I2C_SCL": 5.1e3, "RGB_DATA_MCU": 10e3, "ALS_OUT": 47e3}
SHUNT_C = ("C6.1",)  # 100 nF or more: it holds its node
LATER_C = ("C11.1", "C13.1")  # the same, on boards that have it. C11: with the analog light sensor, until v0.1.0-alpha.13
# Series resistors between two nets (ohm). R17 splits the clock after its buffer. A board without R17 has one net there.
SERIES = {("R12.1", "R12.2"): 330, ("R17.1", "R17.2"): 0.01}


class Drive(NamedTuple):
    """Source resistance (ohm), 0 to 100 % ramp (s) and swing (V) of both driver chips, and the loads (F)."""

    esp_r: float = 15
    esp_ramp: float = 3.4e-9
    buf_r: float = 25
    buf_ramp: float = 3.4e-9
    buf_v: float = 5.0
    c_buf_in: float = 10e-12
    c_panel: float = 15e-12


# Sources are in noise.md. nominal: 2 ns 10-90 %. fast: 1 ns ESP32-S3 edges, the buffer's fast corner, light loads.
DRIVES = {"nominal": Drive(), "fast": Drive(11, 1.7e-9, 16, 1.65e-9, 5.5, 3.5e-12, 5e-12)}

# net|place. "in": noise from the 3.3 V lines, "out": from the 5 V lines. noise_pct covers every net in both places, so it can be
# larger than all groups. In no group: each net above the 5 V lines and each panel line above the 3.3 V lines, the I2C, UART,
# light sensor, USB-C CC and USB_*_CONN lines, the LED data after the buffer, and the power LEDs.
GROUPS = {
    "panel clock": ["HUB_CLK_MCU|in"],
    "latch": ["HUB_LAT_MCU|in"],
    "output enable": ["HUB_OE_MCU|in"],
    "LED data": ["RGB_DATA_MCU|in"],
    "colours R1 to B2": [MCU[s] + "|in" for s in DATA],
    "address A to D": [MCU[s] + "|in" for s in ROW],
    "all lines at the panel": [n + "|out" for n in OUT.values()],
    "buttons and boot": ["EN|in", "BOOT_IO0|in", "BTN_USER|in"],
    "USB": ["USB_DP|in", "USB_DN|in", "USB|in"],  # USB: the difference of the pair
}
# These must be on the board. So must a result for every other net with two or more pads, or with a track.
NEEDED = {*MCU.values(), *OUT.values(), "EN", "BOOT_IO0", "BTN_USER", "RGB_DATA_MCU", "USB_DP", "USB_DN", "RGB_DATA", "RGB_DIN"}


def merge(ivs):
    out = []
    for a, b in sorted(ivs):
        if out and a <= out[-1][1] + 0.01:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return tuple((a, b) for a, b in out)


def solve_all(keys):
    """{cross section: (C, L)}. A mirrored section is the same section, so it is solved once."""

    def mirror(k):
        flip = lambda ivs: tuple((-b, -a) for a, b in ivs)
        return (*map(flip, k[:4]), *k[4:6],
                tuple((-b, -a, d) for a, b, d in k[6]), tuple((-b, -a, d) for a, b, d in k[7]))

    mirrored = {k: mirror(k) for k in keys}
    todo = list(dict.fromkeys(min(k, mirrored[k]) for k in keys))
    workers = min(4, os.cpu_count() or 1, 1 + len(todo) // 50)
    if workers == 1:
        solved = [matrices(*k) for k in todo]
    else:
        os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # for the workers: one thread each, or they get in each other's way on Linux
        # spawn: the same start on macOS and Linux, and no fork of a process with threads
        with ProcessPoolExecutor(workers, get_context("spawn")) as pool:
            solved = list(pool.map(matrices, *zip(*todo), chunksize=20))
    solved = dict(zip(todo, solved))
    return {k: solved[min(k, mirrored[k])] for k in keys}


def possible(k):
    """Coupling factors k, corrected where no real copper could have them: two cuts never agree exactly on uneven copper.
    Only the impossible combinations of tracks change, so the rest of the board keeps its values."""
    w, v = np.linalg.eigh(k)
    if w[0] >= 0.02:
        return k
    k = k + (v * np.maximum(0.02 - w, 0)) @ v.T
    d = np.sqrt(np.diag(k))
    return k / d[:, None] / d


class Network:
    """Every signal net as short cells, and all the coupling between them. ValueError if a signal cannot be calculated."""

    def __init__(self, m):
        if len(m["layers"]) not in (2, 4):
            raise ValueError(f"The board has {len(m['layers'])} copper layers, not 2 or 4.")
        self.four = len(m["layers"]) == 4
        self.h = 0.2104 if self.four else m["thickness"] - 0.09  # mm between a signal layer and the copper that faces it
        self._copper(m)
        self._graph(m)
        self._check()
        self._couple()

    def _copper(self, m):
        by = defaultdict(list)
        self.pads = defaultdict(list)
        for c in m["copper"]:
            if c["layer"] not in "FB" or not c["net"]:
                continue
            polys = [Polygon(r[0], r[1:]).buffer(0) for r in c["polys"]]
            by[c["layer"], c["net"]] += polys
            if c["kind"] == "pad":
                self.pads[c["net"]].append((c["name"], c["layer"], unary_union(polys)))
        self.geo = {l: [] for l in "FB"}
        for (l, net), ps in by.items():
            u = unary_union(ps)
            self.geo[l] += [(net, g) for g in getattr(u, "geoms", [u])]
        self.tree = {l: shapely.STRtree([g for _, g in self.geo[l]]) for l in "FB"}
        for l, geo in self.geo.items():
            for i, j in self.tree[l].query([g for _, g in geo], predicate="intersects").T:
                if geo[i][0] != geo[j][0]:
                    raise ValueError(f"The copper of {geo[i][0]} and {geo[j][0]} touches on layer {l}.")
        self.plane = None  # index of the plane piece on B of a two-layer board
        if not self.four:
            areas = [(g.area, i) for i, (net, g) in enumerate(self.geo["B"]) if net == "GND"]
            if areas:
                self.plane = max(areas, key=lambda v: v[0])[1]
        gnd_holes = defaultdict(list)
        for c in m["copper"]:
            if c["net"] != "GND" or not c["hole"] or c["layer"] not in "FB" or not c["polys"]:
                continue
            gnd_holes[c["layer"]].append(Point(Polygon(c["polys"][0][0]).buffer(0).centroid.coords[0]))
        self.holes = {}
        for l in "FB":
            for i, (net, g) in enumerate(self.geo[l]):
                if net == "GND":
                    self.holes[l, i] = [pt for pt in gnd_holes[l] if g.distance(pt) < 0.15]

    def _graph(self, m):
        """Nodes and branches of CELL length. Ends that touch are one node; tracks split where another one joins them."""
        parent, at = [], defaultdict(list)  # at: (net, layer) -> [(point, node)]
        cells, vias, pad_node = [], [], {}

        def node(net, l, p):
            for q, i in at[net, l]:
                if math.dist(p, q) < 0.03:
                    return i
            at[net, l].append((p, len(parent)))
            parent.append(len(parent))
            return len(parent) - 1

        def find(i):
            while parent[i] != i:
                i = parent[i]
            return i

        def join(a, b):
            parent[find(a)] = find(b)

        tracks = [t for t in m["tracks"] if t["net"] not in POWER]
        for t in tracks:
            if t["layer"] not in ("F", "B"):
                raise ValueError(f"{t['net']} has a track on inner layer {t['layer']}, which this calculation does not cover.")
        front = []
        for c in m["copper"]:
            if c["hole"] and c["layer"] == "F":
                poly = Polygon(c["polys"][0][0]).buffer(0)
                front.append((c["kind"], c["net"], poly, poly.centroid.coords[0]))
        gnd_vias = [p for _, net, _, p in front if net == "GND"]
        holes = [(net, poly, p) for kind, net, poly, p in front if kind == "via" and net not in POWER]
        if holes and not gnd_vias:
            raise ValueError("The board has signal vias but no ground via.")
        ends = defaultdict(list)
        for t in tracks:
            ends[t["net"], t["layer"]] += [t["pts"][0], t["pts"][-1]]
        for net, poly, p in holes:
            ends[net, "F"].append(p)
            ends[net, "B"].append(p)
        for net, ps in self.pads.items():
            for _, l, g in ps:
                ends[net, l].append(g.centroid.coords[0])
        for t in tracks:
            line = LineString(t["pts"])
            cuts = sorted({0.0, line.length} | {line.project(Point(p)) for p in ends[t["net"], t["layer"]] if line.distance(Point(p)) < t["w"] / 2})
            cuts = [c for c, d in zip(cuts, [-1, *cuts]) if c - d > 0.03]
            for a, b in zip(cuts, cuts[1:]):
                n = max(1, math.ceil((b - a) / CELL))
                pts = [line.interpolate(a + (b - a) * k / n).coords[0] for k in range(n + 1)]
                ids = [node(t["net"], t["layer"], p) for p in pts]
                for p, q, i, j in zip(pts, pts[1:], ids, ids[1:]):
                    d = math.dist(p, q)
                    cells.append((t["net"], t["layer"], ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2), ((q[0] - p[0]) / d, (q[1] - p[1]) / d), d, i, j))
        for net, poly, p in holes:
            f, b = node(net, "F", p), node(net, "B", p)
            for l, end in (("F", f), ("B", b)):
                for q, i in at[net, l]:
                    if poly.distance(Point(q)) <= 0.1:
                        join(i, end)
            vias.append((f, b, min(math.dist(p, g) for g in gnd_vias)))
        for net, ps in self.pads.items():
            if net in POWER:
                continue
            for name, l, g in ps:
                for q, i in at[net, l]:
                    if g.buffer(0.01).contains(Point(q)):
                        join(i, pad_node.setdefault(name, i))
        num = {r: k for k, r in enumerate(sorted({find(i) for i in range(len(parent))}))}
        idx = lambda i: num[find(i)]
        self.n = len(num)
        self.cells = [(*c[:5], idx(c[5]), idx(c[6])) for c in cells]  # net, layer, middle, direction, length, node a, node b
        self.vias = [(idx(f), idx(b), d) for f, b, d in vias]  # node F, node B, distance to the nearest GND via
        self.pad_node = {k: idx(v) for k, v in pad_node.items()}

    def _check(self):
        """Every signal has a driver, a receiver and one connected track. Fills pins, driver and receivers."""
        self.pins = {n: sorted({p for p, *_ in ps}) for n, ps in self.pads.items() if n not in POWER}
        tracked = {c[0] for c in self.cells}
        self.nets = sorted(tracked | NEEDED | {n for n, ps in self.pins.items() if len(ps) > 1})
        links = [c[5:7] for c in self.cells] + [v[:2] for v in self.vias]
        a, b = np.array(links or [(0, 0)]).T
        size = max(self.n, 1)
        _, part = connected_components(sp.coo_matrix((np.ones(len(a)), (a, b)), shape=(size, size)))
        self.ends = {}
        for net in self.nets:
            pins = self.pins.get(net)
            if not pins:
                raise ValueError(f"The net {net} has no pin on this board.")
            if net not in tracked:
                raise ValueError(f"The net {net} has no track.")
            loose = [p for p in pins if p not in self.pad_node]
            if loose:
                raise ValueError(f"No track of {net} ends in the pad {loose[0]}.")
            if len({part[self.pad_node[p]] for p in pins}) > 1:
                raise ValueError(f"The tracks of {net} do not connect all its pins.")
            self.ends[net] = self._ends(net, pins)
        for p in (*SHUNT_C, "R12.1", "R12.2"):
            if p not in self.pad_node:
                raise ValueError(f"The pin {p} is missing.")

    def _ends(self, net, pins):
        """(driver pin or None, receiver pins) of a net."""

        def chip(*refs, net=net, pins=pins):
            found = [p for p in pins if p.split(".")[0] in refs]
            if not found:
                raise ValueError(f"The net {net} has no pin on {' or '.join(refs)}.")
            return found

        if net in MCU.values() or net == "RGB_DATA_MCU":
            return chip("U3")[0], chip("U4", "U5")
        if net == "HUB_CLK" and "R17.2" in pins:
            buf = self.pins.get("HUB_CLK_BUF", [])
            return chip("U4", "U5", net="HUB_CLK_BUF", pins=buf)[0], chip("J4")  # the buffer drives it through R17
        if net == "HUB_CLK_BUF":
            return None, chip("R17")  # its driver is counted at HUB_CLK
        if net == "PANEL_I_AMP":
            return chip("U7")[0], chip("R19")
        if net in OUT.values():
            return chip("U4", "U5")[0], chip("J4")
        if net == "RGB_DATA":
            return chip("U5")[0], chip("R12")
        if net in ("USB_DP", "USB_DN"):
            return chip("U1")[0], chip("U3")  # as a victim: the host drives, the ESP32-S3 listens
        if net in ("USB_DP_CONN", "USB_DN_CONN"):
            return chip("J1")[0], chip("U1")
        if net == "UART_TX":
            return chip("U3")[0], chip("TP8")
        if net == "RGB_DIN":
            return None, chip("D2")
        if net in SHUNT_R:
            return None, chip("U3")
        return None, [p for p in pins if p.startswith("U3.")] or pins[-1:]

    def _return_d(self, l, g, poly, x, y, nx, ny, a, b):
        """Length d in mm between the vias that let return current flow through piece g, or 0 if open."""
        holes = self.holes.get((l, g), ())
        if len(holes) < 2:
            return 0
        ux, uy, half = ny, -nx, 0.002  # perpendicular to the line across the cell
        p0 = (x + nx * (a - 0.02), y + ny * (a - 0.02))
        p1 = (x + nx * (b + 0.02), y + ny * (b + 0.02))
        slit = Polygon([
            (p0[0] - ux * half, p0[1] - uy * half), (p1[0] - ux * half, p1[1] - uy * half),
            (p1[0] + ux * half, p1[1] + uy * half), (p0[0] + ux * half, p0[1] + uy * half),
        ])
        mid = Point(x + nx * (a + b) / 2, y + ny * (a + b) / 2)
        cut = poly.difference(slit)
        parts = []
        for p in getattr(cut, "geoms", [cut]):
            if p.geom_type != "Polygon" or p.area <= 0.001 or p.distance(slit) >= 0.01:
                continue
            near = [pt for pt in holes if p.distance(pt) < 0.15]
            if not near:
                return 0
            parts.append(max(mid.distance(pt) for pt in near))
        if not parts:
            return 0
        parts.sort(reverse=True)
        d = 2 * parts[0] if len(parts) == 1 else parts[0] + parts[1]
        return max(1, round(d))

    def _cut(self, i):
        """What a line across cell i crosses: signals {layer: [(net, a, b)]}, power {layer: [(net, a, b, d)]}."""
        _, l, (x, y), (ux, uy), *_ = self.cells[i]
        nx, ny = -uy, ux
        line = LineString([(x - nx * REACH, y - ny * REACH), (x + nx * REACH, y + ny * REACH)])
        signals, ground = {"F": [], "B": []}, {"F": [], "B": []}
        for k in l if self.four else "FB":
            for g in self.tree[k].query(line, predicate="intersects"):
                other, poly = self.geo[k][g]
                part = line.intersection(poly)
                for s in getattr(part, "geoms", [part]):
                    if s.geom_type != "LineString" or s.length < 0.02:
                        continue
                    a, b = sorted((px - x) * nx + (py - y) * ny for px, py in (s.coords[0], s.coords[-1]))
                    if other in POWER:
                        plane = not self.four and k == "B" and g == self.plane
                        d = None if plane else (0 if other != "GND" else self._return_d(k, g, poly, x, y, nx, ny, a, b))
                        ground[k].append((other, a, b, d))
                    else:
                        signals[k].append((other, a, b))
        return signals, ground, (nx, ny)

    def _beside(self, i, tracks, spans):
        """For each (a, b) in spans, where one net crosses the line across cell i: {cell of that net: length beside cell i in mm}.
        The length is negative if the two cells run in opposite directions."""
        out = [{} for _ in spans]
        _, _, (x, y), (ux, uy), size, *_ = self.cells[i]
        ids, mid, way, half = tracks
        turn = np.array([[ux, -uy], [uy, ux]])  # to (along, across) cell i
        (along, across), (cos, sin) = ((mid - (x, y)) @ turn).T, (way @ turn).T
        lo, hi = np.maximum(along - half * abs(cos), -size / 2), np.minimum(along + half * abs(cos), size / 2)
        for j in np.flatnonzero((hi - lo > 1e-6) & (abs(cos) > PARALLEL)):
            u = (lo[j] + hi[j]) / 2
            v = across[j] + (u - along[j]) * sin[j] / cos[j]
            n = min(range(len(spans)), key=lambda n: abs(v - sum(spans[n]) / 2))
            a, b = spans[n]
            if a - abs(u) <= v <= b + abs(u):  # a track may bend by up to 45 degrees between the line and u
                out[n][ids[j]] = math.copysign(hi[j] - lo[j], cos[j])
        return out

    def _section(self, i, at, pad_near):
        """(conductors, key of the cross section) at cell i. Conductor: layer, a, b, "self" or what _beside() gives, node of a pad
        if no track runs beside the cell."""
        net, l, (x, y), (ux, uy), *_ = self.cells[i]
        signals, ground, (nx, ny) = self._cut(i)
        q = lambda v: round(round(v / 0.02) * 0.02, 2)
        cond = []
        for k in "FB":
            nets = defaultdict(list)
            for other, a, b in signals[k]:
                nets[other].append((a, b))
            cond += [(k, q(a), q(b), "self", None) for a, b in nets.pop(net, []) if k == l and a <= 0 <= b]
            for other, spans in nets.items():
                spans = [(a, b) for a, b in spans if b > -7.5 and a < 7.5]  # the field box ends at 8 mm
                beside = self._beside(i, at[other, k], spans) if spans and (other, k) in at else [{} for _ in spans]
                for (a, b), cells in zip(spans, beside):
                    p = Point(x + nx * (a + b) / 2, y + ny * (a + b) / 2)
                    pad = None if cells else next((nd for g, nd in pad_near[other, k] if g.distance(p) < 0.05), None)
                    if cells or pad is not None:  # else a crossing track: it couples over less than its own width
                        cond.append((k, q(a), q(b), cells, pad))
        # the cell's own layer is on top; four layers have a full plane under it, taken as unbroken
        order = [c for c in cond if c[0] == l] + [c for c in cond if c[0] != l]
        far = lambda v: q(v) if abs(v) < 2 else round(v, 1)  # ground edges far away: a coarse place is enough
        gnd, ret = {}, {}
        for k in "FB":
            entries = [(far(a), far(b), d) for _, a, b, d in ground[k]]
            plane = merge([(a, b) for a, b, d in entries if d is None and b > a])
            pieces = sorted((a, b, d) for a, b, d in entries if d is not None and b > a)
            kept, prev = [], None
            for a, b, d in pieces:
                before = ([prev] if prev is not None else []) + [pb for pa, pb in plane if pa < b]
                if before:
                    end = max(before)
                    if a - end < 0.05:
                        a = end + 0.1
                if b - a < 0.05:
                    continue
                kept.append((a, b, d))
                prev = b
            gnd[k], ret[k] = plane, tuple(kept)
        row = lambda own: tuple((a, b) for k, a, b, *_ in order if (k == l) == own)
        other = "B" if l == "F" else "F"
        return order, (row(True), row(False), gnd[l], gnd[other], self.h, self.four, ret[l], ret[other])

    def _couple(self):
        nb = len(self.cells)
        self.C, L = np.zeros((self.n, self.n)), np.zeros((nb, nb))
        at, pad_near = defaultdict(list), defaultdict(list)
        for i, c in enumerate(self.cells):
            at[c[0], c[1]].append(i)
        for k, ids in at.items():
            _, _, mid, way, size, *_ = zip(*(self.cells[i] for i in ids))
            at[k] = ids, np.array(mid), np.array(way), np.array(size) / 2
        for net, ps in self.pads.items():
            for name, l, g in ps:
                if name in self.pad_node:
                    pad_near[net, l].append((g, self.pad_node[name]))
        jobs = [self._section(i, at, pad_near) for i in range(nb)]
        solved = solve_all([key for _, key in jobs])

        def tie(a, b, c):
            """Capacitance c between two nodes."""
            self.C[a, a] += c
            self.C[b, b] += c
            self.C[a, b] -= c
            self.C[b, a] -= c

        pairs = defaultdict(list)
        for i, (order, key) in enumerate(jobs):
            Cm, Lm = solved[key]
            size, mine = self.cells[i][4], self.cells[i][5:7]
            s = next(j for j, c in enumerate(order) if c[3] == "self")
            L[i, i] = Lm[s, s] * size * 1e-3
            for me in mine:
                self.C[me, me] += Cm[s].sum() * size * 1e-3 / 2
            for j, (*_, beside, pad) in enumerate(order):
                if j == s:
                    continue
                for c, mm in beside.items():
                    pairs[min(i, c), max(i, c)].append((-Cm[s, j] * abs(mm) * 1e-3, Lm[s, j] * mm * 1e-3))
                rest = -Cm[s, j] * max(size - sum(map(abs, beside.values())), 0) * 1e-3 / 2
                for me in mine:  # where no track of this neighbour runs beside the cell: its pad, or else ground
                    if pad is None:
                        self.C[me, me] += rest
                    else:
                        tie(me, pad, rest)
        # Coupling goes by the length that two cells share, so it does not depend on where the tracks are cut into cells.
        # The cuts at both cells see the same pair: take the mean.
        for (i, j), seen in pairs.items():
            c, L[i, j] = np.mean(seen, axis=0)
            L[j, i] = L[i, j]
            for a in self.cells[i][5:7]:
                for b in self.cells[j][5:7]:
                    tie(a, b, c / 4)
        d = np.sqrt(np.diag(L))
        k = possible(L / d[:, None] / d)
        size = nb + len(self.vias)
        self.L = np.zeros((size, size))
        self.L[:nb, :nb] = k * d[:, None] * d
        A = sp.lil_matrix((self.n, size))
        for i, (*_, a, b) in enumerate([*self.cells, *((f, b) for f, b, _ in self.vias)]):
            if a != b:
                A[a, i], A[b, i] = 1, -1
        for v, (f, b, near) in enumerate(self.vias, nb):
            # signal and return via, 0.3 mm holes, `near` apart
            self.L[v, v] = 0.4e-9 * max(0 if self.four else self.h, 0.2) * math.log(max(near, 0.6) / 0.15)
            for e in (f, b):
                self.C[e, e] += 0.15e-12  # about 0.3 pF for a 0.6 mm via, assumed
        self.A = sp.csr_matrix(A)

    def simulate(self, d):
        """{(aggressor, victim): noise waveform at the victim's receiver for a unit swing of one line of the two buses}."""
        G, C, pin = np.zeros((self.n, self.n)), self.C.copy(), self.pad_node
        load = {"U3": 2e-12, "U4": d.c_buf_in, "U5": d.c_buf_in, "J4": d.c_panel, "D2": 5e-12}
        aggressors = [*MCU.values(), *OUT.values()]
        buffered = {n for n in self.ends if n in OUT.values() or n == "RGB_DATA"}
        outputs = {self.ends[n][0] for n in buffered}  # their load is the buffer itself
        J = np.zeros((self.n, len(aggressors)))
        for net, (drv, _) in self.ends.items():
            buf = net in buffered
            if drv:
                g = 1 / (d.buf_r if buf else 45 if net.startswith("USB") else d.esp_r)
                G[pin[drv], pin[drv]] += g
                if net in aggressors:
                    J[pin[drv], aggressors.index(net)] = g
            for p in self.pins[net]:
                if p not in outputs:
                    C[pin[p], pin[p]] += load.get(p.split(".")[0], 0)
            if net in SHUNT_R:
                k = pin[self.pins[net][0]]
                G[k, k] += 1 / SHUNT_R[net]
        for p in (*SHUNT_C, *LATER_C):
            if p in pin:
                G[pin[p], pin[p]] += 1 / 0.05
        for (p, q), ohm in SERIES.items():
            if p in pin and q in pin:
                a, b = pin[p], pin[q]
                G[np.ix_([a, b], [a, b])] += np.array([[1, -1], [-1, 1]]) / ohm
        G += np.eye(self.n) * 1e-9
        length = np.r_[[c[4] for c in self.cells], np.full(len(self.vias), 1.5)]
        R = 1.72e-5 * length / (0.2 * 0.035) * 3  # 0.2 mm wide; about 3 x the DC value, for skin effect near 200 MHz
        t = np.arange(STEPS + 1)[:, None] * DT
        shape = ramp(t, np.array([d.esp_ramp] * len(MCU) + [d.buf_ramp] * len(OUT)))
        probes = sorted({pin[p] for _, rec in self.ends.values() for p in rec})
        out = transient(C, self.L, self.A, G, R, J, shape, probes, DT)
        if not np.isfinite(out).all():
            raise ValueError("The network calculation has no finite result.")
        res = {}
        for v, (_, rec) in self.ends.items():
            at = [probes.index(pin[p]) for p in rec]
            for k, a in enumerate(aggressors):
                w = out[:, at, k]
                res[a, v] = w[:, np.argmax(np.abs(w).max(0))]
        return res


def events(bus, victim):
    """[(name, {net: sign}, [nets of either sign])]. Library of hub75-timing.md, read at commit b0249c8: every line
    changes on the same clock tick. LAT rises alone with data; it falls while the row address steps by one."""
    data = [bus[s] for s in DATA]
    out = [("data", {}, data), ("OE + data", {bus["OE"]: 1}, data)]
    if victim != bus["CLK"]:
        out.append(("CLK", {bus["CLK"]: 1}, []))
    if victim != bus["LAT"]:  # its own edges are in the same tick as the others: a second latch then changes nothing
        out.append(("LAT up + data", {bus["LAT"]: 1}, data))
        for n in range(16):
            step = {bus[s]: (new >> k & 1) - (n >> k & 1) for new in [(n + 1) % 16] for k, s in enumerate(ROW)}
            out.append((f"row {n} to {(n + 1) % 16}, LAT down, data", {bus["LAT"]: -1, **{a: v for a, v in step.items() if v}}, data))
    return [(what, {a: s for a, s in fixed.items() if a != victim}, [a for a in free if a != victim]) for what, fixed, free in out]


def limits(net, place):
    """Noise that still leaves a good level: (above a low line, below a high line), V. Sources are in noise.md."""
    if net == "USB":
        return 0.2, 0.2  # USB 2.0, differential
    if net in OUT.values() and place == "out":
        return 1.5, 1.5  # panel, 74HC245 at 5 V
    if net in ("EN", "BOOT_IO0", "BTN_USER", "UART_RX", "I2C_SDA", "I2C_SCL"):
        return 0.825, 0.825  # ESP32-S3, 0.25 x VDD from either rail
    return 0.8, 1.3  # 74HCT245: 0.8 V, and 2.0 V below 3.3 V


def worst(waves, bus, victim, limit):
    """The worst event for one victim, as a share of its limit. waves: {aggressor: noise in V}."""
    waves = {a: waves[a] for a in bus.values() if a != victim}
    zero = np.zeros(STEPS + 1)
    share, event = 0.0, "none"
    for what, fixed, free in events(bus, victim):
        base = sum((s * waves[a] for a, s in fixed.items()), zero)
        spare = sum((np.abs(waves[a]) for a in free), zero)
        # the clock goes both ways
        up, down = (np.abs(base),) * 2 if what == "CLK" else (base + spare, spare - base)
        now = max(up.max() / limit[0], down.max() / limit[1])
        if now > share:
            share, event = float(now), what
    return dict(share=share, event=event, neighbour=max(waves, key=lambda a: np.abs(waves[a]).max()))


def shares(net, drive):
    """{"net|place": worst()} for every signal net, and USB, the difference of the pair."""
    res, out = net.simulate(drive), {}
    for place, bus in BUS.items():
        swing = 3.3 if place == "in" else drive.buf_v
        for v in [*net.nets, "USB"]:
            waves = {a: swing * (res[a, "USB_DP"] - res[a, "USB_DN"] if v == "USB" else res[a, v]) for a in bus.values()}
            own = "HUB_CLK" if v == "HUB_CLK_BUF" else v  # one signal, on both sides of R17
            out[f"{v}|{place}"] = worst(waves, bus, own, limits(own, place))
    return out


def crosstalk(m):
    """The noise values of one board, from geometry.json. All of them are null, and noise_error says why, if any signal has no result."""
    out = dict(noise_pct=None, noise_fast_pct=None, noise_at=None, noise_fast_at=None, noise_error=None)
    out["noise_groups"] = {g: dict.fromkeys(DRIVES) for g in GROUPS}
    try:
        net = Network(m)
        found = {name: shares(net, drive) for name, drive in DRIVES.items()}
    except ValueError as e:
        return {**out, "noise_error": str(e)}
    except Exception as e:  # report only: a failure must not stop the score, but it must show
        return {**out, "noise_error": f"The noise calculation failed: {e!r}."}
    pct = lambda s, keys: round(100 * max(s[k]["share"] for k in keys), 2)
    for name, s in found.items():
        key = "noise_fast" if name == "fast" else "noise"
        top = max(s, key=lambda k: s[k]["share"])
        out[key + "_pct"] = pct(s, s)
        out[key + "_at"] = dict(net=top.split("|")[0], place=top.split("|")[1], event=s[top]["event"], neighbour=s[top]["neighbour"])
        for g, keys in GROUPS.items():
            out["noise_groups"][g][name] = pct(s, keys)
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    print(json.dumps(crosstalk(json.loads(Path(sys.argv[1]).read_text())), indent=1))
