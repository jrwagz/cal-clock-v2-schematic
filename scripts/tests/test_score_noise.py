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


def board(move=(), slot=None, guard=None):
    """One straight lane per net on F, 3 mm apart, over a ground plane on B. move: {net: y in mm}.
    slot: (y0, y1) without ground on B. guard: (y0, y1) of a ground strip on F."""
    copper, tracks = [], []
    add = lambda kind, net, layer, box, name="", hole=False, holes=(): copper.append(
        dict(kind=kind, net=net, layer=layer, name=name, hole=hole, at=None, polys=[[rect(*box), *[rect(*h) for h in holes]]])
    )
    add("zone", "GND", "B", (-20, -20, 30, 140), holes=[(-15, slot[0], 25, slot[1])] if slot else [])
    if guard:
        add("track", "GND", "F", (-10, guard[0], 20, guard[1]))
    for k, (net, pins) in enumerate(PINS.items()):
        y = dict(move).get(net, 3.0 * k)
        tracks.append(dict(net=net, layer="F", w=0.2, pts=[[0, y], [LENGTH, y]]))
        add("track", net, "F", (-0.1, y - 0.1, LENGTH + 0.1, y + 0.1))
        for x, pin in zip((0, LENGTH), pins):
            name = pin if pin in FIXED else f"{pin.split('.')[0]}.{k + 1}"
            add("pad", net, "F", (x - 0.1, y - 0.1, x + 0.1, y + 0.1), name)
    return dict(layers=["F", "B"], thickness=1.6, copper=copper, tracks=tracks)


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
        self.assertLess(self.peak(1.0, guard=(-5.8, -5.4)), 0.8 * wide)
        self.assertGreater(self.peak(1.0, slot=(-9, -2)), 1.3 * wide)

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

    def test_process_pool_gives_the_same(self):
        keys = [(((-0.1, 0.1), (0.3 + 0.02 * k, 0.5 + 0.02 * k)), (), (), (), 1.51, True) for k in range(60)]
        with mock.patch("os.cpu_count", return_value=1):
            one = noise.solve_all(keys)
        with mock.patch("os.cpu_count", return_value=2):
            two = noise.solve_all(keys)
        for k in keys:
            np.testing.assert_array_equal(one[k], two[k])

    def test_mirrored_section(self):
        key = (((-0.1, 0.1), (0.3, 0.5)), (), ((-7.0, -1.0),), (), 1.51, True)
        flipped = (((-0.1, 0.1), (-0.5, -0.3)), (), ((1.0, 7.0),), (), 1.51, True)
        both = noise.solve_all([key, flipped])
        np.testing.assert_allclose(both[key], both[flipped])
        np.testing.assert_allclose(both[flipped], matrices(*flipped), rtol=1e-9)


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
        self.refused(drop("copper", lambda c: c["net"] == "HUB_OE"), "HUB_OE", "no pin")
        self.refused(drop("tracks", lambda t: t["net"] == "ALS_OUT"), "ALS_OUT", "no track")
        self.refused(lambda m: m.update(layers=["F"]), "1 copper layers")
        self.refused(lambda m: m["tracks"][0].update(layer="1"), "inner layer")
        self.refused(lambda m: m.pop("thickness"), "failed", "thickness")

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
