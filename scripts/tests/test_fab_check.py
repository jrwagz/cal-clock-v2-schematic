# SPDX-License-Identifier: CERN-OHL-P-2.0
"""fab_check.py on shapes with known answers. It does not need gerbonara: only read() does, and uv gets it for the test of pads()."""

import json
import math
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from shapely import LineString, Point, Polygon, affinity, box, unary_union

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import check  # noqa: E402
import fab_check  # noqa: E402
from sexpr import kids, sexpr  # noqa: E402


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

    def test_holes(self):
        drill = ("M48\nMETRIC\n"
                 "; #@! TA.AperFunction,Plated,PTH,ViaDrill\nT1C0.300\n"
                 "; #@! TA.AperFunction,Plated,PTH,ComponentDrill\nT2C1.000\n"
                 "T3C0.600\n%\nG90\nG05\nT1\nX1.0Y-2.0\nT2\n"
                 "G00X3.0Y-4.0\nM15\nG01X3.4Y-4.0\nM16\nG05\nX5.0Y-6.0\n"
                 "T3\nX7.0Y-8.0\nM30\n")
        self.assertEqual(fab_check.holes(drill), [
            (0.3, 1.0, -2.0, "ViaDrill"),
            (1.0, 5.0, -6.0, "ComponentDrill"),
            (0.6, 7.0, -8.0, ""),
        ])
        self.assertEqual([tuple(round(v, 3) for v in s) for s in fab_check.slots(drill)], [(1.0, 1.4, 3.0, -4.0)])

    def test_metric_without_decimal_point_stops(self):
        drill = "M48\nMETRIC,TZ\nT1C0.300\n%\nT1\nX1.0Y-2.0\nM30\n"
        for func in (fab_check.slots, fab_check.holes):
            with self.subTest(function=func.__name__):
                with self.assertRaises(SystemExit):
                    func(drill)

    def test_hole_without_a_tool_stops(self):
        drill = "M48\nMETRIC\n%\nT9\nX1.0Y-2.0\nM30\n"
        with self.assertRaises(SystemExit) as error:
            fab_check.holes(drill)
        self.assertEqual(str(error.exception), "fab_check.py: hole without a tool: X1.0Y-2.0")


GERBER = "%FSLAX46Y46*%\n%MOMM*%\n%LPD*%\nG01*\n%ADD10C,0.000000*%\n%ADD11C,0.120000*%\n%ADD12C,0.150000*%\n%ADD13R,1.0X1.0*%\n"


class SilkscreenTests(unittest.TestCase):
    def test_strokes(self):
        line = "X1000000Y-2000000D02*\nX3000000Y-4000000D01*\n"
        arc = "X5000000Y0D02*\nG02*\nG75*\nX7000000Y0I1000000J0D01*\nG01*\n"
        area = "D10*\nG36*\n" + line + "G37*\n"
        self.assertEqual(fab_check.strokes(GERBER + area + "D11*\n" + line + "D12*\n" + arc), [(0.12, 3, -4), (0.15, 7, 0)])
        self.assertEqual(fab_check.strokes(GERBER + "D11*\n%LPC*%\n" + line + "%LPD*%\nD12*\n" + line), [(0.15, 3, -4)])

    def test_strokes_stops_at_what_it_cannot_read(self):
        for text in (GERBER + "D13*\nX1Y1D01*\n", GERBER + "D11*\nX1D01*\n", GERBER.replace("46", "36") + "D11*\nX1Y1D01*\n"):
            with self.subTest(text=text), self.assertRaises(SystemExit):
                fab_check.strokes(text)

    def test_pads_are_flashed_and_open_in_the_mask(self):
        square = "X{0}000000Y0D02*\nX{1}000000Y0D01*\nX{1}000000Y1000000D01*\nX{0}000000Y1000000D01*\nX{0}000000Y0D01*\n"
        copper = (GERBER + "D13*\nX1000000Y2000000D03*\n"  # a pad, open in the mask
                  "X5000000Y2000000D03*\n"  # a via, covered
                  "G36*\n" + square.format(0, 2) + "G37*\nM02*\n")  # a filled area, open in the mask
        code = ("import json, sys; sys.path.insert(0, sys.argv[1]); import fab_check; from shapely import box\n"
                "print(json.dumps([p.bounds for p in fab_check.pads(sys.argv[2], box(-1, -1, 3, 3))]))")
        # The tests run without gerbonara, so read the Gerber text with the packages of fab_check.py.
        packages = re.search(r"^# dependencies = (\[.*\])$", Path(fab_check.__file__).read_text(), re.M)[1]
        command = ["uv", "run", "--no-project", *(f"--with={p}" for p in json.loads(packages)), "python", "-c", code]
        p = subprocess.run([*command, str(Path(fab_check.__file__).parent), copper], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout), [[0.5, 1.5, 1.5, 2.5]])

    def test_shape_of_an_arc(self):
        class Arc:
            def __init__(self, x1, y1, x2, y2, clockwise):
                self.__dict__ |= {"x1": x1, "y1": y1, "x2": x2, "y2": y2, "cx": 0, "cy": 0, "clockwise": clockwise, "width": 0.2}

        ring = fab_check.shape(Arc(1, 0, 1, 0, True))
        self.assertAlmostEqual(ring.area, 0.4 * math.pi, 2)
        self.assertAlmostEqual(ring.distance(Point(0, 0)), 0.9, 2)
        for clockwise, y in ((True, -1), (False, 1)):  # Y goes up: anticlockwise from the right to the left goes over the top
            half = fab_check.shape(Arc(1, 0, -1, 0, clockwise))
            self.assertTrue(half.covers(Point(0, y)))
            self.assertFalse(half.covers(Point(0, -y)))


class OrderFileTests(unittest.TestCase):
    def test_missing(self):
        names = ("F_Cu.gtl", "B_Cu.gbl", "F_Mask.gts", "B_Mask.gbs", "F_Paste.gtp", "B_Paste.gbp",
                 "F_Silkscreen.gto", "B_Silkscreen.gbo", "Edge_Cuts.gm1", "PTH.drl", "NPTH.drl")
        self.assertEqual(fab_check.missing(names), [])
        self.assertEqual(fab_check.missing([]), sorted(names))
        for name in names:
            with self.subTest(file=name):
                self.assertEqual(fab_check.missing([n for n in names if n != name]), [name])

    def test_has_content(self):
        self.assertTrue(fab_check.has_content("%ADD10C,1*%\nX1Y1D02*\nX2Y1D01*\n"))
        self.assertTrue(fab_check.has_content("%ADD10C,1*%\nX1Y1D03*\n"))
        self.assertFalse(fab_check.has_content("%FSLAX46Y46*%\n%ADD10C,0.1*%\nD10*\nX1Y1D02*\nM02*\n"))

    def test_empty(self):
        drawn = "%ADD10C,1*%\nX1Y1D03*\n"
        names = ("F_Paste.gtp", "F_Silkscreen.gto", "B_Silkscreen.gbo")
        full = dict.fromkeys(names, drawn)
        self.assertEqual(fab_check.empty(full), [])
        for name in names:
            with self.subTest(file=name):
                self.assertEqual(fab_check.empty(full | {name: ""}), [name])
        self.assertEqual(fab_check.empty(dict.fromkeys(names, "")), sorted(names))


PLATE = box(0, 0, 2, 2)
OUTLINE = PLATE.buffer(0.05).difference(PLATE)
WINDOW = box(0.5, 0.5, 1, 1)
WINDOW_EDGE = WINDOW.buffer(0.02).difference(WINDOW)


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
    ("F_Cu.gtl", "Cu copper, % of the board", box(0, 0, 2, 1.55), box(0, 0, 2, 1.57)),  # 77.5 and 78.5 %
    ("B_Cu.gbl", "Cu copper, % of the board", box(0, 0, 2, 1.79), box(0, 0, 2, 1.81)),  # 89.5 and 90.5 %
    ("F_Mask.gts B_Mask.gbs", "Mask web between openings", apart(0.125), apart(0.135)),
    ("F_Mask.gts B_Mask.gbs", "Mask web between openings", apart(0.125), pinhole(0.05, 0.5)),
    ("PTH.drl", "plated slot width", slot(0.49, 1.5), slot(0.50, 1.5)),
    ("PTH.drl", "plated slot length / width", slot(0.6, 1.19), slot(0.6, 1.20)),
    ("NPTH.drl", "unplated slot width", slot(0.99, 3), slot(1.0, 3)),
    ("NPTH.drl", "unplated slot width", slot(0.99, 1.5), slot(1.0, 1.5)),  # no length limit without plating
]


def board(**more):
    return dict.fromkeys(("F_Cu.gtl", "B_Cu.gbl", "F_Mask.gts", "B_Mask.gbs"), PLATE) | {
        "PTH.drl": [], "NPTH.drl": [], "Edge_Cuts.gm1": OUTLINE, "F_Paste.gtp": Polygon(), "holes": [], "empty": [],
        "F_Silkscreen.gto": Polygon(), "B_Silkscreen.gbo": Polygon(), "F lines": [], "B lines": [], "F pads": [PLATE], "B pads": [PLATE],
    } | more


class CheckTests(unittest.TestCase):
    def failed(self, name, content):
        rows = fab_check.check(board(**{name: content}))
        self.assertEqual(len(rows), 19)
        return [rule for rule, *_, found in rows if found]

    def row(self, name, **files):
        rows = fab_check.check(board(**files))
        self.assertEqual(len(rows), 19)
        return next(row for row in rows if row[0] == name)

    def test_each_limit_from_both_sides(self):
        for i, (names, rule, below, above) in enumerate(LIMITS):
            for name in names.split():
                with self.subTest(case=i, file=name):
                    side = "" if name.endswith("drl") else name[0] + "."
                    self.assertEqual(self.failed(name, below), [side + rule])
                    self.assertEqual(self.failed(name, above), [])

    def test_silkscreen_line_width(self):
        for side in "FB":
            with self.subTest(side=side):
                self.assertEqual(self.failed(f"{side} lines", [(0.15, 1, -2), (0.12, 3, -4)]), [f"{side}.Silkscreen line width"])
                self.assertEqual(self.failed(f"{side} lines", [(0.15, 1, -2), (0.2, 3, -4)]), [])
        self.assertEqual(self.row("F.Silkscreen line width", **{"F lines": [(0.12, 3, -4)]})[3], ["0.12 wide, to (3.00, 4.00)"])

    def test_silkscreen_to_pad(self):
        for side, silk in (("F", "F_Silkscreen.gto"), ("B", "B_Silkscreen.gbo")):
            for gap, expected in ((0.145, ["0.145 from the pad at (1.00, -1.00)"]), (0.15, []), (0, ["0.000 from the pad at (1.00, -1.00)"])):
                with self.subTest(side=side, gap=gap):
                    found = self.row(f"{side}.Silkscreen to pad", **{f"{side} pads": [PLATE], silk: box(2 + gap, 0, 3, 2)})[3]
                    self.assertEqual(found, expected)

    def test_a_side_without_pads_fails(self):
        for side, mask in (("F", "F_Mask.gts"), ("B", "B_Mask.gbs")):
            with self.subTest(side=side):
                rule = f"{side}.Silkscreen to pad"
                self.assertEqual(self.failed(f"{side} pads", []), [rule])
                self.assertEqual(self.row(rule, **{f"{side} pads": [], mask: Polygon()})[3], [])

    def test_an_open_outline_stops(self):
        for edge in (Polygon(), OUTLINE.difference(box(-1, 1, 1, 1.1))):
            with self.assertRaises(SystemExit):
                fab_check.share(PLATE, edge)

    def test_an_open_outline_stops_beside_a_closed_window_too(self):
        gap = box(-1, 1, 0.1, 1.1)
        for edge in (OUTLINE.difference(gap).union(WINDOW_EDGE), OUTLINE.union(WINDOW_EDGE.difference(box(0, 0.7, 0.6, 0.8)))):
            with self.assertRaises(SystemExit):
                fab_check.share(PLATE, edge)

    def test_a_window_is_not_board(self):
        window, edge = WINDOW, OUTLINE.union(WINDOW_EDGE)
        self.assertAlmostEqual(fab_check.share(PLATE.difference(window), edge), 100)
        self.assertAlmostEqual(fab_check.share(box(0, 0, 2, 0.5), edge), 100 / 3.75)

    def test_the_measured_share_is_shown_when_it_passes_too(self):
        for copper, percent in ((PLATE, "100.0"), (box(0, 0, 2, 1), "50.0")):
            files = board(**{"F_Cu.gtl": copper, "B_Cu.gbl": copper})
            shown = [source for rule, _, source, _ in fab_check.check(files) if "% of the board" in rule]
            self.assertEqual(shown, [f"measured {percent}, see COPPER_SHARE"] * 2)

    def test_new_rows_are_last_and_ours(self):
        rows = fab_check.check(board())
        self.assertEqual(rows[-4:], [
            ("order file without content", 0, "ours", []),
            ("plated hole outside copper", 0, "ours", []),
            ("solder hole under mask", 0, "ours", []),
            ("paste under mask", 0, "ours", []),
        ])

    def test_order_file_without_content(self):
        self.assertEqual(self.row("order file without content")[3], [])
        found = self.row("order file without content", empty=["B_Paste.gbp", "F_Silkscreen.gto"])[3]
        self.assertEqual(found, ["B_Paste.gbp is empty", "F_Silkscreen.gto is empty"])

    def test_plated_hole_must_lie_in_copper(self):
        big = box(-1, -1, 3, 3)
        inside, outside = 2 - 0.15 - 0.001, 2 - 0.15 + 0.01
        for side, copper in (("F", "F_Cu.gtl"), ("B", "B_Cu.gbl")):
            other = "B_Cu.gbl" if copper == "F_Cu.gtl" else "F_Cu.gtl"
            with self.subTest(side=side):
                found = self.row("plated hole outside copper", **{
                    copper: PLATE, other: big, "holes": [(0.3, inside, 1.0, "ViaDrill")],
                })[3]
                self.assertEqual(found, [])
                found = self.row("plated hole outside copper", **{
                    copper: PLATE, other: big, "holes": [(0.3, outside, 1.0, "ViaDrill")],
                })[3]
                self.assertEqual(found, [f"{side}.Cu: 0.3 at ({outside:.2f}, -1.00)"])

    def test_solder_hole_must_be_open_in_mask(self):
        big = box(-1, -1, 3, 3)
        for side, mask in (("F", "F_Mask.gts"), ("B", "B_Mask.gbs")):
            other = "B_Mask.gbs" if mask == "F_Mask.gts" else "F_Mask.gts"
            with self.subTest(side=side):
                found = self.row("solder hole under mask", **{
                    "F_Cu.gtl": big, "B_Cu.gbl": big, mask: PLATE, other: big,
                    "holes": [(1.0, 1.0, 1.0, "ComponentDrill")],
                })[3]
                self.assertEqual(found, [])
                found = self.row("solder hole under mask", **{
                    "F_Cu.gtl": big, "B_Cu.gbl": big, mask: PLATE, other: big,
                    "holes": [(1.0, 2.5, 1.0, "ComponentDrill")],
                })[3]
                self.assertEqual(found, [f"{side}.Mask: 1 at (2.50, -1.00)"])

    def test_solder_hole_size_limit(self):
        big = box(-1, -1, 3, 3)
        files = {"F_Cu.gtl": big, "B_Cu.gbl": big, "F_Mask.gts": PLATE, "B_Mask.gbs": big}
        for diameter, use, expected in (
            (0.5, "ComponentDrill", []),
            (0.503, "ComponentDrill", ["F.Mask: 0.503 at (2.50, -1.00)"]),
            (0.51, "ComponentDrill", ["F.Mask: 0.51 at (2.50, -1.00)"]),
            (1.0, "ViaDrill", []),
        ):
            with self.subTest(diameter=diameter, use=use):
                found = self.row("solder hole under mask", **files, holes=[(diameter, 2.5, 1.0, use)])[3]
                self.assertEqual(found, expected)

    def test_paste_must_be_in_front_mask(self):
        self.assertEqual(self.row("paste under mask", **{"F_Paste.gtp": box(0.5, 0.5, 1.5, 1.5)})[3], [])
        found = self.row("paste under mask", **{"F_Paste.gtp": box(3, 1, 3.5, 1.5)})[3]
        self.assertEqual(found, ["0.250 mm2 at (3.25, -1.25)"])

    def test_eps_growth_at_the_edge(self):
        big = box(-1, -1, 3, 3)
        for side, copper in (("F", "F_Cu.gtl"), ("B", "B_Cu.gbl")):
            other = "B_Cu.gbl" if copper == "F_Cu.gtl" else "F_Cu.gtl"
            for over, expected in ((0.0005, []), (0.01, [f"{side}.Cu: 0.3 at (1.86, -1.00)"])):
                with self.subTest(kind="copper", side=side, over=over):
                    found = self.row("plated hole outside copper", **{
                        copper: PLATE, other: big,
                        "holes": [(0.3, 2 - 0.15 + over, 1.0, "ViaDrill")],
                    })[3]
                    self.assertEqual(found, expected)
        for side, mask in (("F", "F_Mask.gts"), ("B", "B_Mask.gbs")):
            other = "B_Mask.gbs" if mask == "F_Mask.gts" else "F_Mask.gts"
            for over, expected in ((0.0005, []), (0.01, [f"{side}.Mask: 1 at (1.51, -1.00)"])):
                with self.subTest(kind="mask", side=side, over=over):
                    found = self.row("solder hole under mask", **{
                        "F_Cu.gtl": big, "B_Cu.gbl": big, mask: PLATE, other: big,
                        "holes": [(1.0, 2 - 0.5 + over, 1.0, "ComponentDrill")],
                    })[3]
                    self.assertEqual(found, expected)
        for over, expected in ((0.0005, []), (0.01, ["0.009 mm2 at (1.76, -1.00)"])):
            with self.subTest(kind="paste", over=over):
                paste = box(2 + over - 0.5, 0.5, 2 + over, 1.5)
                found = self.row("paste under mask", **{"F_Paste.gtp": paste})[3]
                self.assertEqual(found, expected)

    def test_paste_uses_front_mask_not_back(self):
        open_front = box(0.5, 0.5, 1.0, 1.0)
        far = box(3, 3, 4, 4)
        found = self.row("paste under mask", **{
            "F_Mask.gts": PLATE, "B_Mask.gbs": far, "F_Paste.gtp": open_front,
        })[3]
        self.assertEqual(found, [])
        found = self.row("paste under mask", **{
            "F_Mask.gts": far, "B_Mask.gbs": PLATE, "F_Paste.gtp": open_front,
        })[3]
        self.assertEqual(found, ["0.250 mm2 at (0.75, -0.75)"])

    def test_paste_area_limit(self):
        passing = box(3, 1, 3.0001, 1.5)  # 0.00005 mm2 outside the mask
        failing = box(3, 1, 3.02, 1.5)  # 0.01 mm2 outside the mask
        self.assertEqual(self.row("paste under mask", **{"F_Paste.gtp": passing})[3], [])
        self.assertEqual(self.row("paste under mask", **{"F_Paste.gtp": failing})[3],
                         ["0.010 mm2 at (3.01, -1.25)"])

    def test_holes_failing_on_both_sides_list_F_before_B(self):
        holes = [(0.3, 2.5, 1.0, "ViaDrill"), (0.3, 3.5, 1.0, "ViaDrill")]
        self.assertEqual(self.row("plated hole outside copper", holes=holes)[3], [
            "F.Cu: 0.3 at (2.50, -1.00)",
            "F.Cu: 0.3 at (3.50, -1.00)",
            "B.Cu: 0.3 at (2.50, -1.00)",
            "B.Cu: 0.3 at (3.50, -1.00)",
        ])


def drawn(text, side):
    """(copper, outline) of one side of the board file: pours, polygons, tracks, vias, and each pad as a rectangle. That is
    within 1 % of the board area of the plotted layer, and needs no KiCad."""
    board, name = sexpr(text), f"{side}.Cu"
    xy = lambda node, key: [float(v) for v in kids(node, key)[0][1:3]]
    line = lambda t, w: LineString([xy(t, "start"), xy(t, "end")]).buffer(w / 2)
    filled = [f for z in kids(board, "zone") for f in kids(z, "filled_polygon")] + kids(board, "gr_poly")
    out = [Polygon([[float(v) for v in p[1:3]] for p in kids(kids(f, "pts")[0], "xy")]).buffer(0) for f in filled if kids(f, "layer")[0][1] == name]
    out += [line(t, xy(t, "width")[0]) for t in kids(board, "segment") if kids(t, "layer")[0][1] == name]
    out += [Point(xy(v, "at")).buffer(xy(v, "size")[0] / 2) for v in kids(board, "via")]
    for f in kids(board, "footprint"):
        x0, y0, turn = (*(float(v) for v in kids(f, "at")[0][1:]), 0)[:3]
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        for p in kids(f, "pad"):
            if p[2] != "np_thru_hole" and {name, "*.Cu"} & set(kids(p, "layers")[0]):
                x, y, angle = (*(float(v) for v in kids(p, "at")[0][1:]), 0)[:3]
                w, h = xy(p, "size")
                pad = affinity.rotate(box(-w / 2, -h / 2, w / 2, h / 2), -angle, origin=(0, 0))
                out.append(affinity.translate(pad, x0 + x * c + y * s, y0 + y * c - x * s))
    edge = [line(g, 0.05) for g in kids(board, "gr_line") if kids(g, "layer")[0][1] == "Edge.Cuts"]
    return unary_union(out), unary_union(edge)


class MainTests(unittest.TestCase):
    def test_missing_order_file_stops(self):
        names = ("F_Cu.gtl", "B_Cu.gbl", "F_Mask.gts", "B_Mask.gbs", "F_Paste.gtp",
                 "F_Silkscreen.gto", "B_Silkscreen.gbo", "Edge_Cuts.gm1", "PTH.drl", "NPTH.drl")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "board.zip"
            with zipfile.ZipFile(path, "w") as z:
                for name in names:
                    z.writestr("board-" + name, "")
            with patch.object(sys, "argv", ["fab_check.py", str(path)]):
                with self.assertRaises(SystemExit) as error:
                    fab_check.main()
        self.assertEqual(str(error.exception), "fab_check.py: the zip has no B_Paste.gbp")


class BoardTests(unittest.TestCase):
    def test_this_board_passes_and_without_its_pours_it_fails(self):
        text = (check.ROOT / "calclock.kicad_pcb").read_text()
        empty = check.FILL.sub("", text)
        self.assertNotIn("(filled_polygon", empty)
        for side, least in fab_check.COPPER_SHARE.items():
            with self.subTest(side=side):
                self.assertGreater(fab_check.share(*drawn(text, side)), least)
                self.assertLess(fab_check.share(*drawn(empty, side)), least)


if __name__ == "__main__":
    unittest.main()
