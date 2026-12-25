# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Unit tests for score/noise.py and score/field.py: known answers, and a small board made here."""

import copy
import sys
import unittest
from pathlib import Path
from unittest import mock

try:
    import numpy as np
    import scipy.sparse as sp
    import shapely  # noqa: F401
    from scipy.special import ellipk
except ImportError:
    raise unittest.SkipTest("shapely, numpy or scipy is not installed")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "score"))

import noise  # noqa: E402
from field import MU0, matrices, ramp, transient  # noqa: E402
from noise import MCU, OUT  # noqa: E402

LENGTH = 6.0  # mm of every lane
PINS = {n: ("U3.1", "U4.1") for n in MCU.values()} | {n: ("U5.1", "J4.1") for n in OUT.values()}
PINS |= {"RGB_DATA_MCU": ("U3.1", "U5.1"), "RGB_DATA": ("U5.1", "R12.1"), "RGB_DIN": ("R12.2", "D2.4"), "USB_DP": ("U1.1", "U3.1"), "USB_DN": ("U1.1", "U3.1")}
PINS |= {"EN": ("C6.1", "U3.1"), "ALS_OUT": ("C11.1", "U3.1"), "BOOT_IO0": ("SW2.1", "U3.1"), "BTN_USER": ("SW1.1", "U3.1")}
FIXED = ("C6.1", "C11.1", "R12.1", "R12.2")


def rect(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def board(move=(), slot=None, guard=None, skip=()):
    """One straight lane per net on F, 3 mm apart, over a ground plane on B. move: {net: y in mm}. skip: nets without a lane.
    slot: (x0, y0, x1, y1) without ground on B. guard: (y0, y1) of a ground strip on F."""
    copper, tracks = [], []
    add = lambda kind, net, layer, box, name="", hole=False, holes=(): copper.append(
        dict(kind=kind, net=net, layer=layer, name=name, hole=hole, at=None, polys=[[rect(*box), *[rect(*h) for h in holes]]])
    )
    add("zone", "GND", "B", (-20, -20, 30, 140), holes=[slot] if slot else [])
    if guard:
        add("track", "GND", "F", (-10, guard[0], 20, guard[1]))
    for k, (net, pins) in enumerate(PINS.items()):
        if net in skip:
            continue
        y = dict(move).get(net, 3.0 * k)
        tracks.append(dict(net=net, layer="F", w=0.2, pts=[[0, y], [LENGTH, y]]))
        add("track", net, "F", (-0.1, y - 0.1, LENGTH + 0.1, y + 0.1))
        for x, pin in zip((0, LENGTH), pins):
            name = pin if pin in FIXED else f"{pin.split('.')[0]}.{k + 1}"
            add("pad", net, "F", (x - 0.1, y - 0.1, x + 0.1, y + 0.1), name)
    return dict(layers=["F", "B"], thickness=1.6, copper=copper, tracks=tracks)


def crowd(four=False):
    """A board with what a real one has: close lines before and after the buffers, cells that do not line up, a slanted track,
    a T-joint to a second receiver, a via beside a ground via, a pad beside a track, and ground with a hole and an end."""
    lanes = {"HUB_OE_MCU": -10.0, "HUB_CLK_MCU": -10.53, "HUB_LAT_MCU": -11.17, "R1_MCU": -12.31, "USB_DP": -15.07, "USB_DN": -15.55, "HUB_B_MCU": -18.17}
    lanes |= {"HUB_CLK": -30.0, "HUB_LAT": -30.47, "RGB_DIN": -31.41, "RGB_DATA": -32.33, "ALS_OUT": -34.21}
    wires = {
        "RGB_DATA_MCU": [("F", (0.43, -11.71), (6.59, -11.71))],
        "HUB_A_MCU": [("F", (0.37, -12.83), (3.11, -12.83), (6.47, -14.61))],  # slanted against R1, EN and USB
        "EN": [("F", (0.71, -13.37), (2.97, -13.37))],
        "G1_MCU": [("F", (-0.67, -16.09), (5.93, -16.09))],
        "HUB_G1": [("F", (0.31, -30.93), (2.17, -30.93), (2.24, -30.93), (6.83, -30.93))],  # with a very short piece
        "HUB_R1": [("F", (0.59, -31.87), (6.21, -31.87))],
        "HUB_OE": [("F", (0.0, -33.03), (2.87, -33.03)), ("B", (3.02, -33.03), (3.02, -31.13), (6.77, -31.13))],
        "HUB_B1": [("F", (0.23, -33.67), (6.31, -33.67))],
    }
    m = board(lanes, slot=(1.63, -17.3, 4.27, -9.1), guard=(-15.33, -15.28) if four else (-29.61, -29.23), skip=wires)
    under = [] if four else [(-20, -36, 2.21, -20), (4.87, -30.57, 30, -20), (4.87, -36, 30, -31.83)]  # more ground on B, with a gap
    entry = lambda kind, net, layer, polygon, name="", hole=False: m["copper"].append(
        dict(kind=kind, net=net, layer=layer, name=name, hole=hole, at=None, polys=[[list(map(list, polygon.exterior.coords))]])
    )
    for box in under:
        entry("zone", "GND", "B", shapely.box(*box))

    def lay(net, layer, *pts):
        for a, b in zip(pts, pts[1:]):
            m["tracks"].append(dict(net=net, layer=layer, w=0.2, pts=[list(a), list(b)]))
            entry("track", net, layer, shapely.LineString([a, b]).buffer(0.1, cap_style="square"))

    def pad(net, layer, name, x, y, wide=0.1, high=0.1):
        entry("pad", net, layer, shapely.box(x - wide, y - high, x + wide, y + high), name)

    for net, parts in wires.items():
        for layer, *pts in parts:
            lay(net, layer, *pts)
        k = list(PINS).index(net) + 1
        ends = (parts[0][0], parts[0][1]), (parts[-1][0], parts[-1][-1])
        for (layer, p), pin in zip(ends, PINS[net]):
            pad(net, layer, pin if pin in FIXED else f"{pin.split('.')[0]}.{k}", *p)
    for net, x, y in (("HUB_OE", 3.02, -33.03), ("GND", 3.61, -34.77)):  # the front track ends 0.15 mm beside the first one
        for layer in "FB":
            entry("via", net, layer, shapely.box(x - 0.2, y - 0.2, x + 0.2, y + 0.2), hole=True)
    lay("R1_MCU", "F", (3.57, -12.31), (3.57, -12.53))  # T-joint: a stub to a second receiver
    pad("R1_MCU", "F", "U4.0", 3.57, -12.53, 0.12, 0.05)  # sorted before U4.1, which has more noise
    pad("G1_MCU", "F", "TP1.1", 2.03, -17.77, 1.1, 0.13)  # a long pad beside HUB_B_MCU, away from any parallel track of its own
    lay("G1_MCU", "F", (2.03, -16.09), (2.03, -17.77))
    if four:
        m["layers"] = ["F", "1", "2", "B"]
    return m


def split_clock(m, driver_pin, hub_c_pin=None):
    """In crowd(), put R17 in the clock lane: HUB_CLK_BUF from the driver at driver_pin to R17.1, HUB_CLK from R17.2 to J4."""
    y, cut = -30.0, 1.0
    t = next(t for t in m["tracks"] if t["net"] == "HUB_CLK")
    c = next(c for c in m["copper"] if c["kind"] == "track" and c["net"] == "HUB_CLK")
    driver = next(c for c in m["copper"] if c["net"] == "HUB_CLK" and c["name"].startswith("U5."))
    m["tracks"].remove(t)
    m["copper"].remove(c)
    old = driver["name"]
    driver.update({"net": "HUB_CLK_BUF", "name": driver_pin})
    other = next((c for c in m["copper"] if c["kind"] == "pad" and c["name"] == driver_pin and c is not driver), None)
    if other is not None:  # keep pin names unique: the board names them by net order
        other["name"] = old
    if hub_c_pin:
        pad = next(c for c in m["copper"] if c["net"] == "HUB_C" and c["kind"] == "pad" and c["name"].startswith("U5."))
        pad["name"] = hub_c_pin
    for net, a, b, pin, x in (("HUB_CLK_BUF", 0, cut, "R17.1", cut), ("HUB_CLK", cut + 0.3, LENGTH, "R17.2", cut + 0.3)):
        m["tracks"].append(dict(net=net, layer="F", w=0.2, pts=[[a, y], [b, y]]))
        for kind, name, x0, x1 in (("track", "", a, b), ("pad", pin, x, x)):
            m["copper"].append(dict(kind=kind, net=net, layer="F", name=name, hole=False, at=None, polys=[[rect(x0 - 0.1, y - 0.1, x1 + 0.1, y + 0.1)]]))
    return m


def add_vias(m, net, xs, y, half=0.2, layers="FB"):
    """Add vias of 2*half mm at each x, y: one copper entry per layer."""
    for x in xs:
        for layer in layers:
            poly = shapely.box(x - half, y - half, x + half, y + half)
            m["copper"].append(dict(kind="via", net=net, layer=layer, name="", hole=True, at=None,
                                    polys=[[list(map(list, poly.exterior.coords))]]))
    return m


class FieldTests(unittest.TestCase):
    """Exact or published answers, with the errors that noise.md lists."""

    def near(self, got, want, limit):
        self.assertLess(abs(got / want - 1), limit, f"{got} is not {want}")

    def test_coupled_stripline(self):
        # S. B. Cohn 1955: edge-coupled stripline of zero thickness in one dielectric, exact
        for w, s in ((0.3, 0.2), (0.2, 0.6)):
            C, _ = matrices([(-s / 2 - w, -s / 2), (s / 2, s / 2 + w)], [], [], [], 0.5, True, mask=0, t=0.0, lid=True, fine=0.005)
            a, b = np.tanh(np.pi * w / 2), np.tanh(np.pi * (w + s) / 2)
            for k, c in ((a * b, C[0, 0] + C[0, 1]), (a / b, C[0, 0] - C[0, 1])):
                self.near(4.4**0.5 / 2.998e8 / c, 30 * np.pi / 4.4**0.5 * ellipk(1 - k**2) / ellipk(k**2), 0.03)

    def test_mutual_inductance(self):
        # Zeeff et al., IEEE EMC Symposium 1999, table 1: w = h = 1.143 mm, t = 0.032 mm, their field solver, nH/m
        h = 1.143
        for r, lm in ((1, 78.101), (4, 15.664), (6.67, 6.896)):
            s = r * h
            _, L = matrices([(-s / 2 - h, -s / 2), (s / 2, s / 2 + h)], [], [], [], h, True, wide=60, high=60, mask=0, t=0.032)
            self.near(L[0, 1] * 1e9, lm, 0.03)

    def test_wires_over_a_plane(self):
        # by images, exact for thin wires. A square bar of side a acts as a wire of radius 0.59 a.
        a = 0.05
        _, L = matrices([(-0.5 - a / 2, -0.5 + a / 2), (0.5 - a / 2, 0.5 + a / 2)], [], [], [], 1 - a / 2, True, er=1, wide=20, high=20, mask=0, t=a, fine=0.006)
        self.near(L[0, 1], MU0 / 4 / np.pi * np.log(5), 0.03)
        self.near(L[0, 0], MU0 / 2 / np.pi * np.log(2 / 0.59 / a), 0.03)

    def test_microstrip_permittivity(self):
        # effective permittivity by Hammerstad, for w = h without mask and with thin copper
        C, L = matrices([(-0.5, 0.5)], [], [], [], 1.0, True, mask=0, t=0.005)
        self.near(C[0, 0] * L[0, 0] * 2.998e8**2, 2.7 + 1.7 / 13**0.5, 0.02)

    def test_layers_are_symmetric(self):
        # one line on each layer: turning the board over changes nothing
        C, L = matrices([(-0.1, 0.1)], [(0.5, 0.7)], [(1, 7)], [(-7, -1)], 1.51, False)
        C2, L2 = matrices([(0.5, 0.7)], [(-0.1, 0.1)], [(-7, -1)], [(1, 7)], 1.51, False)
        np.testing.assert_allclose(C, C2[::-1, ::-1], rtol=1e-3)
        np.testing.assert_allclose(L, L2[::-1, ::-1], rtol=1e-3)

    def test_return_path_pieces(self):
        lines = [(-0.1, 0.1), (0.9, 1.1)]
        want = {None: (0.7506, 0.2316), 0: (0.7271, 0.2542), 4: (0.5710, 0.0980), 12: (0.5346, 0.0616), 1e6: (0.5091, 0.0361)}
        Cg, Lg = matrices(lines, [], [(0.3, 0.7)], [(-7.9, 7.9)], 1.51, False)
        for d, (self_l, mutual_l) in want.items():
            ret = () if d is None else ((0.3, 0.7, d),)
            C, L = matrices(lines, [], [], [(-7.9, 7.9)], 1.51, False, ret_top=ret)
            self.near(L[0, 0] * 1e6, self_l, 0.01)
            self.near(L[0, 1] * 1e6, mutual_l, 0.01)
            if d is not None:
                np.testing.assert_allclose(C, Cg, rtol=1e-3, atol=1e-16)
        C, L = matrices(lines, [], [], [(-7.9, 7.9)], 1.51, False, ret_top=((0.3, 0.7, 1e6),))
        np.testing.assert_allclose(L, Lg, rtol=1e-3)

    def test_return_piece_in_bottom_is_mirrored(self):
        C, L = matrices([(-0.1, 0.1)], [], [], [(-7.9, 7.9)], 1.51, False, ret_top=((0.3, 0.7, 12),))
        C2, L2 = matrices([], [(-0.1, 0.1)], [(-7.9, 7.9)], [], 1.51, False, ret_bottom=((-0.7, -0.3, 12),))
        np.testing.assert_allclose(C, C2[::-1, ::-1], rtol=1e-3)
        np.testing.assert_allclose(L, L2[::-1, ::-1], rtol=1e-3)

    def test_matched_pair_in_time(self):
        # a symmetric pair with both modes matched is two pure delays: 80 mm, 1 ns edge, exact
        C, L = matrices([(-0.3, -0.1), (0.1, 0.3)], [], [], [], 1.51, True)
        n, dt = 80, 10e-12
        even, odd = ((L[0, 0] + s * L[0, 1], C[0, 0] + s * C[0, 1]) for s in (1, -1))
        z, delay = zip(*(((l / c) ** 0.5, 0.08 * (l * c) ** 0.5) for l, c in (even, odd)))
        y = np.array([[1 / z[0] + 1 / z[1], 1 / z[0] - 1 / z[1]], [1 / z[0] - 1 / z[1], 1 / z[0] + 1 / z[1]]]) / 2
        share = np.diag(np.r_[0.5, np.ones(n - 1), 0.5]) * 1e-3
        A = np.kron(np.eye(2), np.eye(n + 1, n) - np.eye(n + 1, n, -1))
        G = np.kron(y, np.diag(np.r_[1.0, np.zeros(n - 1), 1.0]))
        J = np.zeros((2 * n + 2, 1))
        J[[0, n + 1], 0] = y[0]
        t = np.arange(301) * dt
        v = transient(np.kron(C, share), np.kron(L, np.eye(n)) * 1e-3, sp.csr_matrix(A), G, np.zeros(2 * n), J, ramp(t, 1e-9)[:, None], [2 * n + 1], dt)
        want = (ramp(t - delay[0], 1e-9) - ramp(t - delay[1], 1e-9)) / 4
        self.near(np.ptp(v), np.ptp(want), 0.03)

    def test_loss_and_ramp_in_time(self):
        # one node, 1 S to ground, and a branch to ground
        def run(C, R, shape):
            one = np.ones((1, 1))
            return transient(C * one, 1e-12 * one, sp.csr_matrix(one), one, np.array([R]), one, shape[:, None], [0], 0.1)[:, 0, 0]

        self.assertAlmostEqual(run(0.01, 0.25, np.ones(400))[-1], 1 / (1 + 4), 6)  # 1 ohm beside 0.25 ohm
        t = np.arange(50) * 0.1
        np.testing.assert_allclose(run(1.0, 1e9, t), t - 1 + np.exp(-t), atol=1e-3)  # RC behind a linear ramp, exact


class NetworkTests(unittest.TestCase):
    CLK, LAT = MCU["CLK"], MCU["LAT"]

    def peak(self, gap, **more):
        """Noise of LAT on CLK, V per V, with `gap` mm of space between the two 0.2 mm lanes."""
        net = noise.Network(board({self.CLK: -5.0, self.LAT: -5.2 - gap}, **more))
        return float(np.abs(net.simulate(noise.DRIVES["fast"])[self.LAT, self.CLK]).max())

    def test_spacing_ground_and_slot(self):
        close, wide = self.peak(0.2), self.peak(1.0)
        self.assertGreater(close, 1.5 * wide)
        m = add_vias(board({self.CLK: -5.0, self.LAT: -6.2}, guard=(-5.8, -5.4)), "GND", (0, LENGTH), -5.6)
        guard = float(np.abs(noise.Network(m).simulate(noise.DRIVES["fast"])[self.LAT, self.CLK]).max())
        self.assertLess(guard, 0.8 * wide)
        self.assertGreater(self.peak(1.0, slot=(-15, -9, 25, -2)), 1.3 * wide)

    def test_coupling_adds_up_to_the_section(self):
        # two lanes, one drawn the other way round: the network holds the whole mutual C, and L with its sign
        m = board({self.CLK: -5.0, self.LAT: -6.0})
        next(t for t in m["tracks"] if t["net"] == self.LAT)["pts"].reverse()
        net = noise.Network(m)
        C, L = matrices([(-0.1, 0.1), (0.9, 1.1)], [], [], [(-8, 8)], 1.51, False)
        cells = [[i for i, c in enumerate(net.cells) if c[0] == n] for n in (self.CLK, self.LAT)]
        nodes = [sorted({k for i in ids for k in net.cells[i][5:7]}) for ids in cells]
        self.assertAlmostEqual(net.L[np.ix_(*cells)].sum() / (-L[0, 1] * LENGTH * 1e-3), 1, 2)
        self.assertAlmostEqual(net.C[np.ix_(*nodes)].sum() / (C[0, 1] * LENGTH * 1e-3), 1, 2)

    def test_only_the_shared_length_couples(self):
        # LAT starts 2.35 mm further to the right, so the cells do not line up and only 3.65 mm run side by side
        m = board({self.CLK: -5.0, self.LAT: -6.0})
        for t in m["tracks"]:
            if t["net"] == self.LAT:
                t["pts"] = [[x + 2.35, y] for x, y in t["pts"]]
        for c in m["copper"]:
            if c["net"] == self.LAT:
                c["polys"] = [[[[x + 2.35, y] for x, y in ring] for ring in poly] for poly in c["polys"]]
        net = noise.Network(m)
        C, L = matrices([(-0.1, 0.1), (0.9, 1.1)], [], [], [(-8, 8)], 1.51, False)
        cells = [[i for i, c in enumerate(net.cells) if c[0] == n] for n in (self.CLK, self.LAT)]
        nodes = [sorted({k for i in ids for k in net.cells[i][5:7]}) for ids in cells]
        self.assertAlmostEqual(net.L[np.ix_(*cells)].sum() / (L[0, 1] * 3.65e-3), 1, 2)
        self.assertAlmostEqual(net.C[np.ix_(*nodes)].sum() / (C[0, 1] * 3.65e-3), 1, 2)
        # what is not beside LAT couples to ground instead: the total capacitance of the lane stays
        self.assertAlmostEqual(net.C[np.ix_(nodes[0], nodes[0])].sum() / (C[0, 0] * LENGTH * 1e-3), 1, 1)

    def test_splitting_a_track_changes_nothing(self):
        # the same copper, with LAT described as two pieces and a very short one between them
        pairs = {self.CLK: -5.0, self.LAT: -5.4, OUT["CLK"]: -20.0, OUT["LAT"]: -20.4}
        whole, split = board(pairs), board(pairs)
        lane = next(t for t in split["tracks"] if t["net"] == self.LAT)
        y = lane["pts"][0][1]
        split["tracks"].remove(lane)
        split["tracks"] += [{**lane, "pts": [[a, y], [b, y]]} for a, b in ((0, 2.2), (2.2, 2.25), (2.25, LENGTH))]
        a, b = (noise.shares(noise.Network(m), noise.DRIVES["fast"]) for m in (whole, split))
        for key in ("HUB_CLK_MCU|in", "HUB_LAT_MCU|in", "HUB_CLK|out", "HUB_LAT|out"):  # beside the split, and far away
            with self.subTest(key):
                self.assertGreater(a[key]["share"], 0.05)
                self.assertAlmostEqual(b[key]["share"] / a[key]["share"], 1, delta=1e-3)

    def test_a_correction_stays_local(self):
        # tracks 0 and 1 couple more than any copper could; 2 and 3 are fine, and 4 couples to 1
        k = np.eye(5)
        for i, j, v in ((0, 1, 1.19), (2, 3, 0.6), (1, 4, 0.1)):
            k[i, j] = k[j, i] = v
        good = noise.possible(k)
        np.testing.assert_allclose(good, good.T)
        np.testing.assert_allclose(np.diag(good), 1)
        self.assertGreater(np.linalg.eigvalsh(good)[0], 0.005)
        self.assertGreater(good[0, 1], 0.95)
        np.testing.assert_allclose(good[2:4, 2:4], k[2:4, 2:4], atol=1e-9)
        fine = k[2:4, 2:4]
        np.testing.assert_array_equal(noise.possible(fine), fine)

    def test_network_uses_the_correction(self):
        m = board({self.CLK: -5.0, self.LAT: -5.4})
        with mock.patch.object(noise, "possible", lambda k: np.eye(len(k))):
            net = noise.Network(m)
        self.assertEqual(np.count_nonzero(net.L), len(net.L))

    def test_which_cells_run_beside(self):
        # cell 0 is 2 mm long and points right. The other net crosses the line across it twice, 0.5 mm above and 1.5 mm above.
        def beside(*cells):
            net = noise.Network.__new__(noise.Network)
            net.cells = [("A", "F", (0.0, 0.0), (1.0, 0.0), 2.0)]
            mid, way, size = (np.array(v, float) for v in zip(*cells))
            tracks = list(range(1, len(cells) + 1)), mid, way / np.hypot(*way.T)[:, None], size / 2
            return [{j: round(v, 6) for j, v in found.items()} for found in net._beside(0, tracks, [(0.4, 0.6), (1.4, 1.6)])]

        self.assertEqual(beside(((0.2, 0.5), (1, 0), 1.0), ((0, 1.5), (-1, 0), 3.0)), [{1: 1.0}, {2: -2.0}])
        self.assertEqual(beside(((0.8, 0.5), (1, 0), 1.0), ((2.0, 0.5), (1, 0), 1.0)), [{1: 0.7}, {}])  # partly, and not at all
        self.assertEqual(beside(((0, 0.5), (1, 2), 1.0), ((0.5, 2.9), (1, 0), 1.0)), [{}, {}])  # too steep; another track, too far up
        # 30 degrees up to the right: at the end of cell 0 it is 0.5 mm above, though its middle is 1.2 mm above
        slope = 3**-0.5
        (low, high) = beside(((0.75 + 0.7 / slope, 1.2), (1, slope), 2.8))
        self.assertEqual((list(low), high), ([1], {}))

    def test_own_net_on_the_other_side(self):
        m = board({self.CLK: -5.0}, slot=(-3, -7, 9, -3))
        m["copper"].append(dict(kind="track", net=self.CLK, layer="B", name="", hole=False, at=None, polys=[[rect(0, -5.1, 6, -4.9)]]))
        self.assertIsNone(noise.crosstalk(m)["noise_error"])

    def test_process_pool_gives_the_same(self):
        keys = [(((-0.1, 0.1), (0.3 + 0.02 * k, 0.5 + 0.02 * k)), (), (), (), 1.51, True, (), ()) for k in range(60)]
        with mock.patch("os.cpu_count", return_value=1):
            one = noise.solve_all(keys)
        with mock.patch("os.cpu_count", return_value=2):
            two = noise.solve_all(keys)
        for k in keys:
            np.testing.assert_array_equal(one[k], two[k])

    def test_mirrored_section(self):
        key = (((-0.1, 0.1), (0.3, 0.5)), (), ((-7.0, -1.0),), (), 1.51, True, (), ())
        flipped = (((-0.1, 0.1), (-0.5, -0.3)), (), ((1.0, 7.0),), (), 1.51, True, (), ())
        both = noise.solve_all([key, flipped])
        np.testing.assert_allclose(both[key], both[flipped])
        np.testing.assert_allclose(both[flipped], matrices(*flipped), rtol=1e-9)

    def test_mirrored_section_with_bottom_piece(self):
        key = (((0.1, 0.3),), (), ((5.0, 7.0),), (), 1.51, False, (), ((0.3, 0.5, 4),))
        flipped = (((-0.3, -0.1),), (), ((-7.0, -5.0),), (), 1.51, False, (), ((-0.5, -0.3, 4),))
        both = noise.solve_all([key, flipped])
        np.testing.assert_allclose(both[key], both[flipped], rtol=1e-3)
        np.testing.assert_allclose(both[flipped], matrices(*flipped), rtol=1e-9)

    def test_ring_counts_twice_its_distance(self):
        ring = shapely.Polygon([(0, 0), (10, 0), (10, 10), (0, 10)], [[(4, 4), (6, 4), (6, 6), (4, 6)]])
        net = noise.Network.__new__(noise.Network)
        net.holes = {("F", 0): [shapely.Point(1, 2), shapely.Point(9, 3)]}
        self.assertEqual(net._return_d("F", 0, ring, 5, 0, 0, 1, 0, 4), 8)

    def test_tiny_ring_is_at_least_one_mm(self):
        ring = shapely.Polygon([(-1, 0), (1, 0), (1, 1), (-1, 1)], [[(-0.8, 0.2), (0.8, 0.2), (0.8, 0.8), (-0.8, 0.8)]])
        net = noise.Network.__new__(noise.Network)
        net.holes = {("F", 0): [shapely.Point(0.1, 0.1), shapely.Point(0.2, 0.1)]}
        self.assertEqual(net._return_d("F", 0, ring, 0, 0, 0, 1, 0, 0.2), 1)

    def test_return_d_uses_the_outer_via_on_a_side(self):
        strip = shapely.box(-10, 0, 20, 1)
        net = noise.Network.__new__(noise.Network)
        net.holes = {("F", 0): [shapely.Point(-9, 0.5), shapely.Point(-8, 0.5), shapely.Point(19, 0.5)]}
        # two vias left of the line at x = 0, one right: the farthest left via (9 mm) counts, not 8 mm
        self.assertEqual(net._return_d("F", 0, strip, 0, 0, 0, 1, 0, 1), 28)

    def test_return_d_keeps_the_two_farthest_parts(self):
        comb = shapely.Polygon([
            (0, 0.5), (1, 0.5), (1, 1.0), (9, 1.0), (9, 1.4), (1, 1.4),
            (1, 2.5), (9, 2.5), (9, 2.9), (1, 2.9), (1, 4.5), (0, 4.5),
        ])
        net = noise.Network.__new__(noise.Network)
        net.holes = {("F", 0): [shapely.Point(0.5, 2.0), shapely.Point(8.5, 1.2), shapely.Point(6.0, 2.7)]}
        # the slit at x = 5 cuts it into three parts at 4.5, 3.59 and 1.22 mm from the middle
        self.assertEqual(net._return_d("F", 0, comb, 5, 0, 0, 1, 0, 4), 8)

    def test_return_d_ignores_a_sliver(self):
        piece = shapely.unary_union([shapely.box(0, 0, 4.99, 4), shapely.box(4.99, 1.98, 5.02, 2.02)])
        net = noise.Network.__new__(noise.Network)
        net.holes = {("F", 0): [shapely.Point(1, 2), shapely.Point(5.011, 2)]}
        # the tab leaves a 0.018 x 0.04 mm sliver (0.00072 mm2) beyond the slit
        self.assertEqual(net._return_d("F", 0, piece, 5, 0, 0, 1, 0, 4), 8)

    def test_hole_must_be_near_its_centre_not_its_copper(self):
        m = board({self.CLK: -5.0})
        strip = shapely.box(-10, -8, 9, -7.6)
        m["copper"].append(dict(kind="track", net="GND", layer="F", name="", hole=False, at=None,
                                polys=[[list(map(list, strip.exterior.coords))]]))
        add_vias(m, "GND", (0, 6), -7.8, half=0.25, layers="F")
        net = noise.Network.__new__(noise.Network)
        net.four, net.h = False, 1.51
        net._copper(m)
        net.cells = [("CLK", "F", (6.35, -5.0), (1.0, 0.0), 1.5)]
        _, ground, _ = net._cut(0)
        self.assertEqual([d for n, a, b, d in ground["F"] if n == "GND"], [0])

    def test_holes_not_on_the_piece_do_not_count(self):
        m = board({self.CLK: -5.0})
        strip = shapely.box(-10, -8, 20, -7.6)
        m["copper"].append(dict(kind="track", net="GND", layer="F", name="", hole=False, at=None,
                                polys=[[list(map(list, strip.exterior.coords))]]))
        add_vias(m, "GND", (0, 6), -9.0, layers="F")
        net = noise.Network(m)
        strip_i = next(i for i, (n, g) in enumerate(net.geo["F"]) if n == "GND" and g.contains(shapely.Point(0, -7.8)))
        self.assertEqual(net.holes["F", strip_i], [])
        i = next(i for i, c in enumerate(net.cells) if c[0] == self.CLK)
        _, ground, _ = net._cut(i)
        ds = [d for n, a, b, d in ground["F"] if n == "GND"]
        self.assertTrue(ds)
        self.assertTrue(all(d == 0 for d in ds))

    def test_power_piece_is_open(self):
        m = board({self.CLK: -5.0})
        strip = shapely.box(-10, -8, 20, -7.6)
        m["copper"].append(dict(kind="track", net="+5V", layer="F", name="", hole=False, at=None,
                                polys=[[list(map(list, strip.exterior.coords))]]))
        add_vias(m, "+5V", (0, 6), -7.8, layers="F")
        net = noise.Network(m)
        i = next(i for i, c in enumerate(net.cells) if c[0] == self.CLK)
        _, ground, _ = net._cut(i)
        ds = [d for n, a, b, d in ground["F"] if n == "+5V"]
        self.assertTrue(ds)
        self.assertTrue(all(d == 0 for d in ds))

    def test_pad_hole_counts_as_a_via(self):
        m = board({self.CLK: -5.0})
        strip = shapely.box(-10, -8, 20, -7.6)
        m["copper"].append(dict(kind="track", net="GND", layer="F", name="", hole=False, at=None,
                                polys=[[list(map(list, strip.exterior.coords))]]))
        add_vias(m, "GND", (0,), -7.8)
        pad = shapely.box(5.8, -8, 6.2, -7.6)
        m["copper"].append(dict(kind="pad", net="GND", layer="F", name="J1.1", hole=True, at=None,
                                polys=[[list(map(list, pad.exterior.coords))]]))
        net = noise.Network(m)
        i = next(i for i, c in enumerate(net.cells) if c[0] == self.CLK and c[2][0] == 2.25)
        _, ground, _ = net._cut(i)
        ds = [d for n, a, b, d in ground["F"] if n == "GND"]
        self.assertIn(6, ds)

    def test_pieces_too_close_after_rounding(self):
        net = noise.Network.__new__(noise.Network)
        net.cells = [("A", "F", (0.0, 0.0), (1.0, 0.0), 1.5)]
        net.h, net.four = 1.51, False
        ground = {"F": [("GND", -0.1, -0.02, 4), ("GND", 0.0, 0.2, 6), ("GND", 0.22, 0.24, 8)], "B": []}
        with mock.patch.object(net, "_cut", lambda i: ({"F": [], "B": []}, ground, (0.0, 1.0))):
            _, key = net._section(0, {}, {})
        self.assertEqual(key[6], ((-0.1, -0.02, 4), (0.08, 0.2, 6)))

    def test_piece_moves_away_from_the_plane_after_rounding(self):
        net = noise.Network.__new__(noise.Network)
        net.cells = [("A", "F", (0.0, 0.0), (1.0, 0.0), 1.5)]
        net.h, net.four = 1.51, False
        ground = {"F": [("GND", -1.0, 0.10, None), ("GND", 0.12, 0.4, 6)], "B": []}
        with mock.patch.object(net, "_cut", lambda i: ({"F": [], "B": []}, ground, (0.0, 1.0))):
            _, key = net._section(0, {}, {})
        self.assertEqual(key[2], ((-1.0, 0.1),))
        self.assertEqual(key[6], ((0.2, 0.4, 6),))


class EventTests(unittest.TestCase):
    def events(self, victim, bus=MCU):
        return {what: (fixed, free) for what, fixed, free in noise.events(bus, victim)}

    def test_what_switches_together(self):
        e = self.events("EN")
        data = [MCU[s] for s in noise.DATA]
        self.assertEqual(len(e), 20)
        self.assertEqual(e["CLK"], ({"HUB_CLK_MCU": 1}, []))
        self.assertEqual(e["OE + data"], ({"HUB_OE_MCU": 1}, data))
        self.assertEqual(e["LAT up + data"], ({"HUB_LAT_MCU": 1}, data))
        self.assertEqual(e["row 0 to 1, LAT down, data"], ({"HUB_LAT_MCU": -1, "HUB_A_MCU": 1}, data))
        self.assertEqual(e["row 3 to 4, LAT down, data"][0], {"HUB_LAT_MCU": -1, "HUB_A_MCU": -1, "HUB_B_MCU": -1, "HUB_C_MCU": 1})
        self.assertEqual(e["row 15 to 0, LAT down, data"][0], {"HUB_LAT_MCU": -1, **{MCU[s]: -1 for s in "ABCD"}})

    def test_a_line_does_not_disturb_itself(self):
        self.assertNotIn("CLK", self.events("HUB_CLK_MCU"))
        self.assertEqual(set(self.events("HUB_LAT_MCU")), {"data", "OE + data", "CLK"})
        self.assertEqual(self.events("HUB_OE_MCU")["OE + data"][0], {})
        self.assertNotIn("R1_MCU", self.events("R1_MCU")["data"][1])
        self.assertIn("LAT up + data", self.events("HUB_LAT_MCU", OUT))

    def test_limits(self):
        for net, place, want in (
            ("HUB_CLK_MCU", "in", (0.8, 1.3)), ("HUB_CLK_MCU", "out", (0.8, 1.3)), ("HUB_CLK", "out", (1.5, 1.5)), ("HUB_CLK", "in", (0.8, 1.3)),
            ("EN", "in", (0.825, 0.825)), ("USB_DP", "in", (0.8, 1.3)), ("USB", "out", (0.2, 0.2)),
        ):  # fmt: skip
            self.assertEqual(noise.limits(net, place), want)

    def worst(self, victim="EN", **peaks):
        waves = {n: np.full(noise.STEPS + 1, float(peaks.get(s, 0))) for s, n in MCU.items()}
        return noise.worst(waves, MCU, victim, (0.8, 1.3))

    def test_usb_is_the_difference(self):
        one = np.ones(noise.STEPS + 1)
        res = {(a, v): one * (a == "HUB_OE_MCU") * k for a in (*MCU.values(), *OUT.values()) for v, k in (("USB_DP", 0.05), ("USB_DN", 0.02))}
        net = mock.Mock(nets=["USB_DP", "USB_DN"], simulate=lambda d: res)
        s = noise.shares(net, noise.DRIVES["nominal"])
        self.assertAlmostEqual(s["USB|in"]["share"], 3.3 * 0.03 / 0.2)
        self.assertAlmostEqual(s["USB_DP|in"]["share"], 3.3 * 0.05 / 0.8)
        self.assertEqual(s["USB|out"]["share"], 0)

    def test_worst_event(self):
        # data adds up whatever its sign; the limit above a low line is the smaller one
        w = self.worst(R1=0.1, G1=-0.2, OE=0.1)
        self.assertEqual((w["event"], w["neighbour"]), ("OE + data", "G1_MCU"))
        self.assertAlmostEqual(w["share"], 0.4 / 0.8)
        # A falls and B rises from row 1 to 2, while LAT falls: 0.3 + 0.1 + 0.2, up
        w = self.worst(A=-0.3, B=0.1, LAT=-0.2)
        self.assertEqual(w["event"], "row 1 to 2, LAT down, data")
        self.assertAlmostEqual(w["share"], 0.6 / 0.8)
        # OE only rises, so noise that goes down counts against the other limit; the clock goes both ways
        self.assertAlmostEqual(self.worst(OE=-0.4)["share"], 0.4 / 1.3)
        self.assertAlmostEqual(self.worst(CLK=-0.4)["share"], 0.4 / 0.8)


# Results in % (nominal, fast) of crowd(False) and crowd(True), recorded from the code that couples tracks by the length they share.
# They hold the calculation where it is; the known answers above, not these values, say that it is right. The values before that change
# came from the study's code, which let one very short piece of track lower the noise of the whole board: crowd() has such a piece.
RECORDED = {
    False: dict(
        shares={
            "HUB_CLK_MCU|in": (14.7354, 27.7203), "HUB_LAT_MCU|in": (10.522, 28.0981), "RGB_DATA_MCU|in": (17.9606, 32.5926),
            "R1_MCU|in": (11.0056, 20.697), "HUB_A_MCU|in": (14.3451, 27.7538), "HUB_B_MCU|in": (4.72068, 8.60762),
            "EN|in": (7.28894, 14.6713), "USB_DP|in": (13.9098, 22.1764), "USB|in": (10.6867, 16.5068),
            "HUB_CLK|out": (23.1001, 62.5538), "HUB_LAT|out": (21.7132, 62.1555), "HUB_G1|out": (18.2115, 49.1415),
            "HUB_OE|out": (17.1748, 51.3381), "RGB_DATA|out": (45.462, 105.993), "RGB_DIN|out": (46.0638, 61.5145),
            "ALS_OUT|out": (42.4939, 99.7136),
        },
        groups={
            "panel clock": (14.74, 27.72), "latch": (10.52, 28.1), "output enable": (11.33, 22.31),
            "LED data": (17.96, 32.59), "colours R1 to B2": (11.01, 20.7), "address A to D": (14.35, 27.75),
            "all lines at the panel": (23.1, 62.55), "buttons and boot": (7.29, 14.67), "USB": (13.91, 22.18),
        },
        worst=(46.06, 105.99),
        at=(("RGB_DIN", "out", "LAT up + data", "HUB_R1"), ("RGB_DATA", "out", "LAT up + data", "HUB_R1")),
    ),
    True: dict(
        shares={
            "HUB_CLK_MCU|in": (0.77029, 1.41339), "HUB_LAT_MCU|in": (0.50012, 1.05569), "RGB_DATA_MCU|in": (1.41434, 3.19339),
            "R1_MCU|in": (0.540873, 1.34892), "HUB_A_MCU|in": (0.772522, 1.83634), "HUB_B_MCU|in": (0.102836, 0.187323),
            "EN|in": (0.417287, 0.924352), "USB_DP|in": (0.397188, 0.676051), "USB|in": (2.22861, 3.93135),
            "HUB_CLK|out": (1.14135, 2.51517), "HUB_LAT|out": (0.939516, 2.04379), "HUB_G1|out": (1.05396, 2.32149),
            "HUB_OE|out": (0.312552, 0.776948), "RGB_DATA|out": (2.55797, 4.26333), "RGB_DIN|out": (7.3046, 10.4932),
            "ALS_OUT|out": (1.54725, 4.05062),
        },
        groups={
            "panel clock": (0.77, 1.41), "latch": (0.5, 1.06), "output enable": (0.7, 1.45),
            "LED data": (1.41, 3.19), "colours R1 to B2": (0.54, 1.35), "address A to D": (0.77, 1.84),
            "all lines at the panel": (1.14, 2.52), "buttons and boot": (0.42, 0.92), "USB": (2.23, 3.93),
        },
        worst=(7.3, 10.49),
        at=(("RGB_DIN", "out", "LAT up + data", "HUB_R1"), ("RGB_DIN", "out", "LAT up + data", "HUB_R1")),
    ),
}  # fmt: skip


class CrosstalkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.board = board({MCU["LAT"]: 3.0 * list(PINS).index(MCU["CLK"]) + 0.4})
        cls.good = noise.crosstalk(cls.board)

    def test_good_board(self):
        r = self.good
        self.assertIsNone(r["noise_error"])
        self.assertEqual(set(r["noise_groups"]), set(noise.GROUPS))
        for key, name in (("noise", "nominal"), ("noise_fast", "fast")):
            groups = [v[name] for v in r["noise_groups"].values()]
            self.assertNotIn(None, groups)
            self.assertGreater(r["noise_groups"]["panel clock"][name], 1)
            self.assertGreaterEqual(r[key + "_pct"], max(groups))
            self.assertEqual(r[key + "_pct"], round(r[key + "_pct"], 2))
            self.assertEqual(set(r[key + "_at"]), {"net", "place", "event", "neighbour"})
        self.assertGreater(r["noise_fast_pct"], r["noise_pct"])
        # the close pair is the worst place, and it is named
        self.assertEqual({r["noise_at"]["net"], r["noise_at"]["neighbour"]}, {MCU["CLK"], MCU["LAT"]})
        self.assertEqual(r["noise_at"]["place"], "in")

    def test_recorded_values(self):
        for four, want in RECORDED.items():
            found, shares = [], noise.shares
            with mock.patch.object(noise, "shares", lambda *a: found.append(shares(*a)) or found[-1]):
                r = noise.crosstalk(crowd(four))
            self.assertIsNone(r["noise_error"])
            for k, name in enumerate(noise.DRIVES):
                for key, values in want["shares"].items():
                    with self.subTest(four=four, drive=name, signal=key):
                        self.assertAlmostEqual(100 * found[k][key]["share"] / values[k], 1, delta=1e-3)
                for group, values in want["groups"].items():
                    with self.subTest(four=four, drive=name, group=group):
                        self.assertAlmostEqual(r["noise_groups"][group][name], values[k], delta=0.011 + 1e-3 * values[k])
            for key, worst, at in zip(("noise", "noise_fast"), want["worst"], want["at"]):
                self.assertAlmostEqual(r[key + "_pct"], worst, delta=0.011 + 1e-3 * worst)
                self.assertEqual(tuple(r[key + "_at"][k] for k in ("net", "place", "event", "neighbour")), at)

    def test_series_resistor_in_the_clock(self):
        """R17 cuts the clock lane in two nets. The noise at the panel stays, and both sides count as the clock."""
        whole = noise.shares(noise.Network(crowd()), noise.DRIVES["fast"])
        base = None
        for driver_pin, hub_c_pin in (("U5.13", None), ("U5.15", "U5.13")):
            with self.subTest(driver=driver_pin):
                cut_net = noise.Network(split_clock(crowd(), driver_pin, hub_c_pin))
                self.assertEqual(cut_net.ends["HUB_CLK"], (driver_pin, [n for n in cut_net.pins["HUB_CLK"] if n.startswith("J4.")]))
                self.assertEqual(cut_net.ends["HUB_CLK_BUF"], (None, ["R17.1"]))  # noise counts at the resistor, not at the driver
                split = noise.shares(cut_net, noise.DRIVES["fast"])
                self.assertAlmostEqual(split["HUB_CLK|out"]["share"] / whole["HUB_CLK|out"]["share"], 1, delta=0.1)
                self.assertGreater(split["HUB_CLK_BUF|out"]["share"], 0)
                self.assertNotEqual(split["HUB_CLK_BUF|out"]["event"], "CLK")  # the clock does not disturb itself
                if base is None:
                    base = split["HUB_C|out"]["share"]
                else:
                    self.assertAlmostEqual(split["HUB_C|out"]["share"] / base, 1, delta=1e-3)

    def test_clock_buffer_pin_must_be_on_the_buffer(self):
        m = split_clock(crowd(), "TP9.1")
        with self.assertRaisesRegex(ValueError, "HUB_CLK_BUF"):
            noise.Network(m)
        m = split_clock(crowd(), "U5.13")
        m["copper"] = [c for c in m["copper"] if c["net"] != "HUB_CLK_BUF"]
        m["tracks"] = [t for t in m["tracks"] if t["net"] != "HUB_CLK_BUF"]
        with self.assertRaisesRegex(ValueError, "HUB_CLK_BUF"):
            noise.Network(m)

    def test_supply_after_the_shunt_is_not_a_signal(self):
        m = crowd()
        for net, y in (("+5V", -50.0), ("+5V_PANEL", -54.0)):
            for name, x in (("R18.1" if net == "+5V" else "R18.2", 0.0), ("J2.1", 5.0)):  # two pads joined by a pour, without a track
                m["copper"].append(dict(kind="pad", net=net, layer="F", name=name, hole=False, at=None, polys=[[rect(x, y, x + 1, y + 1)]]))
        self.assertIsNone(noise.crosstalk(m)["noise_error"])
        self.assertFalse({"+5V", "+5V_PANEL"} & set(noise.Network(m).nets))

    def test_filter_capacitor_holds_the_current_reading(self):
        def share(cap):
            m, y = crowd(), -10.265  # between OE and CLK
            m["tracks"].append(dict(net="PANEL_I", layer="F", w=0.1, pts=[[0, y], [LENGTH, y]]))
            for kind, name, x0, x1 in (("track", "", 0, LENGTH), ("pad", cap, 0, 0), ("pad", "U3.99", LENGTH, LENGTH)):
                m["copper"].append(dict(kind=kind, net="PANEL_I", layer="F", name=name, hole=False, at=None, polys=[[rect(x0 - 0.05, y - 0.05, x1 + 0.05, y + 0.05)]]))
            return noise.shares(noise.Network(m), noise.DRIVES["fast"])["PANEL_I|in"]["share"]

        self.assertLess(share("C13.1"), 0.8 * share("C99.1"))

    def test_guard_strip_needs_vias_on_both_sides(self):
        for xs, typical, fast in (((), 23.10, 62.55), ((-9,), 23.10, 62.55), ((-9, -8), 23.10, 62.55), ((-9, 19), 11.57, 36.46)):
            with self.subTest(xs=xs):
                r = noise.crosstalk(add_vias(crowd(), "GND", xs, -29.42))
                self.assertIsNone(r["noise_error"])
                group = r["noise_groups"]["all lines at the panel"]
                self.assertAlmostEqual(group["nominal"], typical, delta=0.011 + 1e-3 * typical)
                self.assertAlmostEqual(group["fast"], fast, delta=0.011 + 1e-3 * fast)

    def test_via_joins_a_track_end_within_its_copper(self):
        # HUB_OE's via is a 0.4 x 0.4 mm box around (3.02, -33.03); a track end within 0.1 mm of it joins.
        def moved(layer, x, y):
            m = crowd()
            t = next(t for t in m["tracks"] if t["net"] == "HUB_OE" and t["layer"] == layer)
            t["pts"][0 if layer == "B" else -1] = [x, y]
            c = next(c for c in m["copper"] if c["kind"] == "track" and c["net"] == "HUB_OE" and c["layer"] == layer)
            poly = shapely.LineString(t["pts"]).buffer(0.1, cap_style="square")
            c["polys"] = [[list(map(list, poly.exterior.coords))]]
            return noise.crosstalk(m)

        for layer in "FB":
            with self.subTest(layer=layer):
                self.assertIsNone(moved(layer, 3.28, -32.77)["noise_error"])
                self.assertIn("do not connect", moved(layer, 3.30, -32.75)["noise_error"])

    def refused(self, change, *words):
        m = copy.deepcopy(self.board)
        change(m)
        r = noise.crosstalk(m)
        for key in ("noise_pct", "noise_fast_pct", "noise_at", "noise_fast_at"):
            self.assertIsNone(r[key])
        self.assertEqual({v for g in r["noise_groups"].values() for v in g.values()}, {None})
        for word in words:
            self.assertIn(word, r["noise_error"])

    def test_no_number_without_a_result(self):
        def drop(key, test):
            return lambda m: m.update({key: [x for x in m[key] if not test(x)]})

        pad = lambda net, chip: lambda c: c["kind"] == "pad" and c["net"] == net and c["name"].startswith(chip)
        self.refused(drop("copper", pad("HUB_CLK_MCU", "U4")), "HUB_CLK_MCU", "U4 or U5")
        self.refused(drop("copper", pad("USB_DP", "U1")), "USB_DP", "U1")
        self.refused(drop("copper", pad("EN", "C6")), "C6.1 is missing")
        self.refused(drop("copper", pad("EN", "U3")), "EN has no pin on U3")
        self.refused(drop("copper", lambda c: c["net"] == "HUB_OE"), "HUB_OE", "no pin")
        self.refused(drop("tracks", lambda t: t["net"] == "ALS_OUT"), "ALS_OUT", "no track")
        self.refused(lambda m: m.update(layers=["F"]), "1 copper layers")
        self.refused(lambda m: m["tracks"][0].update(layer="1"), "inner layer")
        self.refused(lambda m: m.pop("thickness"), "failed", "thickness")

    def test_nets_that_are_not_there(self):
        for net in ("HUB_CLK", "RGB_DIN"):
            self.assertIn(f"The net {net} has no pin on this board", noise.crosstalk(board(skip=[net]))["noise_error"])

    def test_signal_via_without_ground_via(self):
        m = crowd()
        m["copper"] = [c for c in m["copper"] if not (c["kind"] == "via" and c["net"] == "GND")]
        self.assertIn("no ground via", noise.crosstalk(m)["noise_error"])

    def test_two_nets_that_touch(self):
        r = noise.crosstalk(board({"HUB_A": -5.0, "HUB_B": -5.15}))
        self.assertIsNone(r["noise_pct"])
        self.assertRegex(r["noise_error"], "^The copper of HUB_[AB] and HUB_[AB] touches on layer F.$")

    def test_open_track(self):
        def shorten(m):
            next(t for t in m["tracks"] if t["net"] == "HUB_A")["pts"][1][0] -= 2

        def split(m):
            t = next(t for t in m["tracks"] if t["net"] == "HUB_A")
            (x0, y), (x1, _) = t["pts"]
            m["tracks"].append({**t, "pts": [[4, y], [x1, y]]})
            t["pts"] = [[x0, y], [2, y]]

        self.refused(shorten, "HUB_A", "ends in the pad")
        self.refused(split, "HUB_A", "do not connect")

    def test_not_a_number(self):
        with mock.patch.object(noise, "transient", lambda *a: np.full((noise.STEPS + 1, 200, 26), np.nan)):
            self.refused(lambda m: None, "no finite result")


if __name__ == "__main__":
    unittest.main()
