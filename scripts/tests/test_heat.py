# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Unit tests for score/heat.py on boards with a known answer. No KiCad needed."""

import importlib.util
import sys
import unittest
from pathlib import Path

try:
    import numpy as np
    import scipy  # noqa: F401
except ImportError:
    raise unittest.SkipTest("numpy or scipy is not installed")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "score"))

import heat as h  # noqa: E402

FIXED = {f: dict(air=25, wall=25, h=10, view=0) for f in "FB"}
FREE = {f: dict(air=25, wall=25) for f in "FB"}


def solve(sheets, watts, air, parts=()):
    m = h.Model(sheets, parts)
    q = np.zeros(m.n)
    q[: len(watts)] = watts
    return m, m.solve(q, air)


class Heat(unittest.TestCase):
    def test_plate_of_one_temperature(self):
        s = h.Sheets(np.ones((2, 320, 320), int), 0.5)
        _, t = solve(s, np.full(s.n, 1 / s.n), FIXED)
        self.assertAlmostEqual(t.mean() - 25, 1 / (10 * (2 * 0.02**2 + 4 * 0.02 * 0.0016)), delta=0.3)

    def test_fin(self):
        s = h.Sheets(np.ones((2, 16, 1600), int), 0.5)
        s.area[:] = 0.25e-6  # no heat from the rim
        q = np.zeros(s.n)
        q[s.id[:, :, 0].ravel()] = 1 / 4
        _, t = solve(s, q, FIXED)
        km = 385 * 35e-6 + s.cfg["fr4_plane"] * 0.0008
        k = np.sqrt(10 / km)
        x = (np.arange(200) + 0.5) * 0.0005
        exact = 1 / 0.002 / km / k * np.cosh(k * (0.1 - x)) / np.sinh(k * 0.1)
        self.assertLess(abs((t[s.id[0, 0]] - 25) / exact - 1).max(), 0.001)

    def test_a_gap_between_two_nets_holds_the_heat_back(self):
        fine = np.ones((2, 160, 320), int)
        fine[0, :, 160:] = 2
        for f, joined in ((fine, False), (np.ones_like(fine), True)):
            s = h.Sheets(f, 0.5)
            q = np.zeros(s.n)
            q[s.id[0, :, 0]] = 0.5 / 20
            _, t = solve(s, q, FIXED)
            step = t[s.id[0, 5, 19]] - t[s.id[0, 5, 20]]
            self.assertTrue(step < 1.5 if joined else step > 3, step)

    def test_heat_leaves_a_part_and_the_balance_closes(self):
        s = h.Sheets(np.zeros((2, 320, 320), int), 0.5, [(10, 10, 0.3)])
        part = dict(ref="U", side=0, box=(8, 8, 12, 12), height=1.5, top=40, links=[(s.cells(0, 9, 9, 11, 11), 15)])
        m = h.Model(s, [part])
        q = np.zeros(m.n)
        q[s.n] = 0.4
        t = m.solve(q, FREE)
        self.assertAlmostEqual(m.out, 0.4, delta=1e-4)
        self.assertGreater(t[s.n], t[s.n + 1])
        self.assertGreater(t[s.n], t[: s.n].max())
        self.assertEqual(m.area[s.cells(0, 8, 8, 12, 12)].sum(), 0)  # no air under the part

    def test_after_a_long_time_the_steady_state_is_reached(self):
        s = h.Sheets(np.ones((2, 160, 160), int), 0.5)
        m = h.Model(s)
        q = np.full(m.n, 0.2 / m.n)
        cold = np.full(m.n, 25.0)
        end = m.solve(q, FREE)
        self.assertAlmostEqual(m.solve(q, FREE, cold, 5000).mean(), end.mean(), delta=0.2)
        warm = m.solve(q, FREE, cold, 5, 5).mean() - 25
        self.assertAlmostEqual(warm, 0.2 * 5 / m.mass.sum(), delta=0.1 * warm)

    def test_hotter_surfaces_cool_better(self):
        t = np.array([30.0, 60.0])
        a, b = h.convection(t, 25, 0.1)
        self.assertGreater(b, a)
        self.assertAlmostEqual(b, 5.82, delta=0.03)  # by hand: Ra 2.55e6, Nu 21.3
        self.assertAlmostEqual(h.radiation(25.0, 25.0, 1.0), 6.01, delta=0.02)
        self.assertGreater(h.convection(t, 25, 0.05, "up")[1], h.convection(t, 25, 0.05, "down")[1])

    def test_supply_current_heats_the_narrow_place(self):
        fine = np.zeros((2, 160, 640), int)
        fine[0, 40:120] = 1
        fine[0, 40:72, 240:400] = 0  # half of the 5 mm is gone for 10 mm in the middle
        fine[0, 88:120, 240:400] = 0
        s = h.Sheets(fine, 0.25)
        heat, watts = h.current(s, 1, [(s.cells(0, 0, 0, 0.25, 10), 2.0), (s.cells(0, 39.75, 0, 40, 10), -2.0)])
        rho = h.RHO * (1 + 0.0039 * 20)
        ideal = 4 * rho / 35e-6 * (29.75 / 5 + 10 / 1)
        self.assertGreater(watts, ideal)
        self.assertLess(watts, 1.15 * ideal)
        self.assertAlmostEqual(heat.sum(), watts, delta=1e-3 * watts)
        self.assertGreater(heat[s.cells(0, 14, 0, 26, 10)].sum(), 0.6 * watts)

    def test_a_via_carries_heat_through_its_wall(self):
        fine = np.ones((2, 160, 160), int)
        with_via, without = (h.Sheets(fine, 0.5, drills).edges[2].sum() for drills in ([(5, 5, 0.3)], []))
        # by hand: 385 W/(m K) x pi x 0.3 mm x 0.02 mm of plating / 1.6 mm
        self.assertAlmostEqual((with_via - without) * 1000, 4.536, delta=0.005)

    def test_current_through_one_via(self):
        fine = np.ones((2, 160, 320), int)
        s = h.Sheets(fine, 0.25, [(10, 5, 0.3)])
        heat, watts = h.current(s, 1, [(s.cells(0, 0, 0, 0.25, 10), 1.0), (s.cells(1, 19.75, 0, 20, 10), -1.0)], hot=20)
        via = 1.72e-8 * 1.6e-3 / (np.pi * 0.3e-3 * 0.02e-3)  # 1.46 mohm by hand, and the two pieces of copper come on top
        self.assertGreater(watts, via + 1.72e-8 / 35e-6 * 2)
        self.assertLess(watts, 2.5 * via)
        self.assertAlmostEqual(heat.sum(), watts, delta=1e-3 * watts)

    @unittest.skipUnless(importlib.util.find_spec("PIL"), "pillow is not installed")
    def test_raster_of_a_small_board(self):
        def rect(x0, y0, x1, y1):
            return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]

        geo = dict(
            outline=rect(-4, 2, 16, 12),
            holes=[rect(10, 5, 13, 9)],
            copper=[
                dict(kind="pad", net="+5V", layer="F", name="F1.1", polys=[[rect(0, 6, 2, 8)]]),
                dict(kind="zone", net="GND", layer="F", name="", polys=[[rect(-3, 3, 8, 11), rect(-1, 5, 3, 9)]]),
            ],
            drills=[[6, 7, 0.3, True], [-3, 11, 1.0, False]],
        )
        fine, nets, pads, drills, corner = h.raster(geo)
        self.assertEqual((fine.shape, corner), ((2, 160, 320), (-4, 2)))
        at = lambda x, y, side=0: fine[side, int((y - 2) / h.FINE), int((x + 4) / h.FINE)]  # noqa: E731
        self.assertEqual([at(-2, 4), at(1, 7), at(-0.5, 7), at(11, 7), at(-3, 11), at(1, 7, 1)], [nets["GND"], nets["+5V"], 0, -1, -1, 0])
        self.assertEqual(pads, {"F1.1": [(0, (4, 4, 6, 6), "+5V")]})
        self.assertEqual(drills, [(10, 5, 0.3)])

    def test_losses_by_hand(self):
        cfg = h.tomllib.loads((h.HERE / "heat.toml").read_text())
        w, amps = h.losses(cfg["loads"]["cap"], 5.1, cfg["losses"], cfg["parts"])
        self.assertAlmostEqual(amps["total"], 2.1 + 0.204 + 0.0041 + 0.005, places=6)
        self.assertAlmostEqual(w["F1"], amps["total"] ** 2 * 0.040, places=6)
        self.assertAlmostEqual(w["U2"], (5.1 - 0.05 * amps["total"] - 3.3) * 0.204, places=6)
        self.assertAlmostEqual(w["U3"], 0.66, places=6)


if __name__ == "__main__":
    unittest.main()
