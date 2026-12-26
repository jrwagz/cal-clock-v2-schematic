# SPDX-License-Identifier: CERN-OHL-P-2.0
"""fab_check.py on shapes with known answers. It does not need gerbonara, which only reads the Gerber files."""

import sys
import unittest
from pathlib import Path

from shapely import LineString, Point, box, unary_union

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fab_check  # noqa: E402


def dot(x):
    return Point(x, 0).buffer(0.3, quad_segs=32)


def bar(*points):
    return LineString(points).buffer(0.125, quad_segs=32)


def fails(solid, limit=0.1, **more):
    return [(kind, round(width, 2)) for kind, width, *_ in fab_check.bad(fab_check.narrow(solid, limit), **more)]


class NarrowTests(unittest.TestCase):
    def test_gap_in_one_net(self):
        self.assertEqual(fails(unary_union([dot(0), dot(0.65)])), [("gap", 0.05)])
        joined = unary_union([dot(0), dot(0.65), bar((0, 0), (0, 2), (0.65, 2), (0.65, 0))])
        self.assertEqual(fails(joined), [("gap", 0.05)])

    def test_wide_enough_or_one_piece(self):
        self.assertEqual(fails(unary_union([dot(0), dot(0.72)])), [])
        self.assertEqual(fails(unary_union([dot(0), dot(0.4), bar((0, 0), (3, 0)), bar((0, 0), (3, 1))])), [])

    def test_pinhole_and_slit_count_from_their_length(self):
        plate = box(0, 0, 2, 2)
        self.assertEqual(fails(plate.difference(box(1, 1, 1.05, 1.05))), [])
        self.assertEqual(fails(plate.difference(box(1, 1, 1.05, 1.5))), [("pinhole", 0.05)])
        self.assertEqual(fails(plate.difference(box(1, 1, 1.05, 3))), [("slit", 0)])
        # Two round-ended tracks side by side, joined at one end, 0.06 apart.
        self.assertEqual(fails(unary_union([bar((0, 2), (0, 0), (0.31, 0), (0.31, 2))])), [("slit", 0)])

    def test_copper_bridge_and_speck(self):
        bridge = unary_union([box(0, 0, 1, 1), box(2, 0, 3, 1), box(0, 0.4, 3, 0.46)])
        self.assertEqual(fails(fab_check.around(bridge), any_pinhole=True), [("gap", 0.06)])
        speck = unary_union([box(0, 0, 1, 1), box(2, 0.4, 2.06, 0.46)])
        self.assertEqual(fails(fab_check.around(speck), any_pinhole=True), [("pinhole", 0.06)])


class SlotTests(unittest.TestCase):
    def test_slots(self):
        drill = "M48\nMETRIC\nT1C0.300\nT2C0.600\n%\nG90\nG05\nT1\nX1.0Y-1.0\nT2\nG00X42.0Y-98.0\nM15\nG01X42.4Y-98.0\nM16\nG05\nM30\n"
        self.assertEqual([tuple(round(v, 3) for v in s) for s in fab_check.slots(drill)], [(0.6, 1.0, 42.0, -98.0)])
        with self.assertRaises(SystemExit):
            fab_check.slots("T1C0.3\nR5X1\n")


if __name__ == "__main__":
    unittest.main()
