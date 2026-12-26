# SPDX-License-Identifier: CERN-OHL-P-2.0
"""fab_check.py on shapes with known answers. It does not need gerbonara: only read() does."""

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


PLATE = box(0, 0, 2, 2)


def apart(gap):
    return unary_union([PLATE, box(2 + gap, 0, 4, 2)])


def bridge(width):
    return unary_union([PLATE, box(3, 0, 5, 2), box(1, 1, 4, 1 + width)])


def speck(size):
    return unary_union([PLATE, box(3, 1, 3 + size, 1 + size)])


def pinhole(width, length):
    return PLATE.difference(box(1, 1, 1 + width, 1 + length))


def slit(depth):
    return PLATE.difference(box(1, 2 - depth, 1.05, 3))


def slot(width, length):
    return fab_check.slots(f"T1C{width:.3f}\nT1\nG00X5.0Y-5.0\nG01X{5 + length - width:.4f}Y-5.0\n")


# (files, rule, shape that must fail, shape that must pass): just below and just above each limit.
LIMITS = [
    ("F_Cu.gtl B_Cu.gbl", "Cu space inside one net", apart(0.095), apart(0.105)),
    ("F_Cu.gtl B_Cu.gbl", "Cu space inside one net", slit(0.32), slit(0.28)),
    ("F_Cu.gtl B_Cu.gbl", "Cu space inside one net", pinhole(0.05, 0.32), pinhole(0.05, 0.28)),
    ("F_Cu.gtl B_Cu.gbl", "Cu space inside one net", pinhole(0.024, 0.5), pinhole(0.016, 0.5)),
    ("F_Cu.gtl B_Cu.gbl", "Cu copper bridge or speck", bridge(0.095), bridge(0.105)),
    ("F_Cu.gtl B_Cu.gbl", "Cu copper bridge or speck", speck(0.095), speck(0.105)),
    ("F_Cu.gtl B_Cu.gbl", "Cu copper bridge or speck", speck(0.024), speck(0.016)),
    ("F_Mask.gts B_Mask.gbs", "Mask web between openings", apart(0.125), apart(0.135)),
    ("F_Mask.gts B_Mask.gbs", "Mask web between openings", apart(0.125), pinhole(0.05, 0.5)),
    ("PTH.drl", "plated slot width", slot(0.49, 1.5), slot(0.50, 1.5)),
    ("PTH.drl", "plated slot length / width", slot(0.6, 1.19), slot(0.6, 1.20)),
    ("NPTH.drl", "unplated slot width", slot(0.99, 3), slot(1.0, 3)),
    ("NPTH.drl", "unplated slot width", slot(0.99, 1.5), slot(1.0, 1.5)),  # no length limit without plating
]


class CheckTests(unittest.TestCase):
    def failed(self, name, content):
        files = dict.fromkeys(("F_Cu.gtl", "B_Cu.gbl", "F_Mask.gts", "B_Mask.gbs"), PLATE) | {"PTH.drl": [], "NPTH.drl": []}
        rows = fab_check.check(files | {name: content})
        self.assertEqual(len(rows), 9)
        return [rule for rule, *_, found in rows if found]

    def test_each_limit_from_both_sides(self):
        for i, (names, rule, below, above) in enumerate(LIMITS):
            for name in names.split():
                with self.subTest(case=i, file=name):
                    side = "" if name.endswith("drl") else name[0] + "."
                    self.assertEqual(self.failed(name, below), [side + rule])
                    self.assertEqual(self.failed(name, above), [])


if __name__ == "__main__":
    unittest.main()
