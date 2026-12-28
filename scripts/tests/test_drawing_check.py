# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Unit tests for drawing_check.py."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import drawing_check  # noqa: E402
from sexpr import kids, props, sexpr  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
BOX_LIB = '(symbol "Test:Box" (symbol "Box_0_1" (rectangle (start -1 -5) (end 2 3))))'


def parse_sheet(lib_entries, top_nodes):
    text = (
        "(kicad_sch\n"
        "  (lib_symbols\n" + "\n".join(lib_entries) + "\n  )\n"
        + "\n".join(top_nodes)
        + "\n)\n"
    )
    return sexpr(text)


def placed(lib_id="Test:Box", ref="R1", angle=0, mirror=None, unit=1, style=1):
    mirror_text = f" (mirror {mirror})" if mirror else ""
    unit_text = f" (unit {unit})" if unit is not None else ""
    style_text = f" (body_style {style})" if style is not None else ""
    return (
        f'(symbol (lib_id "{lib_id}") (at 100 100 {angle}){mirror_text}'
        f'{unit_text}{style_text} (property "Reference" "{ref}"))'
    )


def wire(ax, ay, bx, by):
    return f"(wire (pts (xy {ax} {ay}) (xy {bx} {by})))"


def library_of(sheet):
    return {e[1]: e for e in kids(kids(sheet, "lib_symbols")[0], "symbol")}


def box_for(sheet):
    return drawing_check.body_box(kids(sheet, "symbol")[0], library_of(sheet))


class BodyBoxTests(unittest.TestCase):
    def test_angle_and_mirror_table(self):
        cases = [
            (0, None, (99, 97, 102, 105)),
            (0, "x", (99, 95, 102, 103)),
            (0, "y", (98, 97, 101, 105)),
            (90, None, (97, 98, 105, 101)),
            (90, "x", (97, 99, 105, 102)),
            (90, "y", (95, 98, 103, 101)),
            (270, None, (95, 99, 103, 102)),
        ]
        for angle, mirror, expected in cases:
            with self.subTest(angle=angle, mirror=mirror):
                sheet = parse_sheet([BOX_LIB], [placed(angle=angle, mirror=mirror)])
                box = box_for(sheet)
                self.assertIsNotNone(box)
                for got, want in zip(box, expected):
                    self.assertAlmostEqual(got, want, places=9)

    def test_unit_and_body_style_selection(self):
        lib = (
            '(symbol "Test:Box"'
            ' (symbol "Box_1_1" (rectangle (start -10 -10) (end 10 10)))'
            ' (symbol "Box_2_1" (rectangle (start -2 -7) (end 2 7)))'
            ' (symbol "Box_2_2" (rectangle (start -20 -20) (end 20 20)))'
            ' (symbol "Box_0_0" (rectangle (start -5 -5) (end 5 5))))'
        )
        cases = [
            (2, 1, (95, 93, 105, 107)),
            (2, None, (95, 93, 105, 107)),
            (2, 2, (80, 80, 120, 120)),
            (1, 1, (90, 90, 110, 110)),
        ]
        for unit, style, expected in cases:
            with self.subTest(unit=unit, style=style):
                sheet = parse_sheet([lib], [placed(unit=unit, style=style)])
                box = box_for(sheet)
                self.assertIsNotNone(box)
                for got, want in zip(box, expected):
                    self.assertAlmostEqual(got, want, places=9)

    def test_unit_zero_and_body_style_zero_selection(self):
        unit_zero = (
            '(symbol "Test:Box"'
            ' (symbol "Box_2_0" (rectangle (start -1 -5) (end 2 3))))'
        )
        for unit, style, expected in [
            (2, 1, (99, 97, 102, 105)),
            (2, 2, (99, 97, 102, 105)),
        ]:
            with self.subTest(lib="Box_2_0", unit=unit, style=style):
                sheet = parse_sheet(
                    [unit_zero], [placed(unit=unit, style=style)]
                )
                box = box_for(sheet)
                self.assertIsNotNone(box)
                for got, want in zip(box, expected):
                    self.assertAlmostEqual(got, want, places=9)
        for style in (1, 2):
            with self.subTest(lib="Box_2_0", unit=1, style=style):
                sheet = parse_sheet([unit_zero], [placed(unit=1, style=style)])
                self.assertIsNone(box_for(sheet))

        style_zero = (
            '(symbol "Test:Box"'
            ' (symbol "Box_0_2" (rectangle (start -1 -5) (end 2 3))))'
        )
        for unit in (1, 2):
            with self.subTest(lib="Box_0_2", unit=unit, style=2):
                sheet = parse_sheet(
                    [style_zero], [placed(unit=unit, style=2)]
                )
                box = box_for(sheet)
                self.assertIsNotNone(box)
                for got, want in zip(box, (99, 97, 102, 105)):
                    self.assertAlmostEqual(got, want, places=9)
        for unit in (1, 2):
            with self.subTest(lib="Box_0_2", unit=unit, style=1):
                sheet = parse_sheet(
                    [style_zero], [placed(unit=unit, style=1)]
                )
                self.assertIsNone(box_for(sheet))

    def test_no_graphics_is_none(self):
        lib = (
            '(symbol "Test:Empty"'
            ' (symbol "Empty_0_1" (pin passive line (at 0 0 0) (length 2))))'
        )
        sheet = parse_sheet([lib], [placed(lib_id="Test:Empty")])
        self.assertIsNone(box_for(sheet))
        sheet = parse_sheet(
            [lib],
            [placed(lib_id="Test:Empty"), wire(95, 100, 105, 100)],
        )
        self.assertEqual(drawing_check.crossings(sheet), [])

    def test_circle_and_arc(self):
        circle_lib = (
            '(symbol "Test:Shape"'
            ' (symbol "Shape_0_1" (circle (center 0 0) (radius 5))))'
        )
        sheet = parse_sheet([circle_lib], [placed(lib_id="Test:Shape")])
        box = box_for(sheet)
        for got, want in zip(box, (95, 95, 105, 105)):
            self.assertAlmostEqual(got, want, places=9)
        sheet = parse_sheet(
            [circle_lib],
            [placed(lib_id="Test:Shape"), wire(90, 100, 110, 100)],
        )
        found = drawing_check.crossings(sheet)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0][0], "R1")

        arc_lib = (
            '(symbol "Test:Shape"'
            ' (symbol "Shape_0_1" (arc (start -2 -3) (mid 0 2) (end 3 -1))))'
        )
        sheet = parse_sheet([arc_lib], [placed(lib_id="Test:Shape")])
        box = box_for(sheet)
        for got, want in zip(box, (98, 98, 103, 103)):
            self.assertAlmostEqual(got, want, places=9)
        sheet = parse_sheet(
            [arc_lib],
            [placed(lib_id="Test:Shape"), wire(95, 100, 105, 100)],
        )
        found = drawing_check.crossings(sheet)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0][0], "R1")


class CrossingsTests(unittest.TestCase):
    def check(self, *wires, ref="R1"):
        sheet = parse_sheet(
            [BOX_LIB],
            [placed(ref=ref), *[wire(*w) for w in wires]],
        )
        return drawing_check.crossings(sheet)

    def test_wires_through_the_box_are_found(self):
        wires = [
            (95, 100, 105, 100),  # horizontal
            (100, 95, 100, 107),  # vertical
            (98, 100, 101, 97),  # sloping through a corner region
            (95, 100, 100, 100),  # ends inside
            (99.5, 98, 101, 104),  # wholly inside
        ]
        for w in wires:
            with self.subTest(wire=w):
                found = self.check(w)
                self.assertEqual(len(found), 1)
                self.assertEqual(found[0], ("R1", (w[0], w[1]), (w[2], w[3])))

    def test_wires_touching_or_outside_are_not_found(self):
        wires = [
            (99, 95, 99, 107),  # along the edge
            (95, 100, 99, 100),  # ends on the edge
            (98, 98, 100, 96),  # sloping past a corner outside
            (95, 100, 98, 100.5),  # extended line crosses, wire does not
        ]
        for w in wires:
            with self.subTest(wire=w):
                self.assertEqual(self.check(w), [])

    def test_margin(self):
        for w in [
            (95, 97.02, 105, 97.02),  # just inside the top edge
            (95, 100, 99.02, 100),  # ends just inside the left edge
        ]:
            with self.subTest(found=w):
                found = self.check(w)
                self.assertEqual(len(found), 1)
                self.assertEqual(found[0], ("R1", (w[0], w[1]), (w[2], w[3])))
        for w in [
            (95, 97.005, 105, 97.005),  # within the margin of the top edge
            (95, 100, 99.005, 100),  # within the margin of the left edge
        ]:
            with self.subTest(not_found=w):
                self.assertEqual(self.check(w), [])

    def test_power_symbol_is_ignored(self):
        self.assertEqual(self.check((95, 100, 105, 100), ref="#PWR01"), [])


class ReportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_no_findings(self):
        failed, text = drawing_check.report(self.root)
        self.assertIs(failed, False)
        self.assertEqual(text, "DRAWING: 0 wires through a symbol")

    def test_findings_report_only(self):
        (self.root / "test.kicad_sch").write_text(
            "(kicad_sch\n"
            f"  (lib_symbols {BOX_LIB})\n"
            f"  {placed()}\n"
            f"  {wire(95, 100, 105, 100)}\n"
            ")\n"
        )
        failed, text = drawing_check.report(self.root)
        self.assertIs(failed, False)
        self.assertEqual(
            text,
            "DRAWING: 1 wires through a symbol (report only)\n"
            "  test.kicad_sch: wire (95, 100) to (105, 100) through R1",
        )

    def test_sheets_are_sorted(self):
        for name, x0 in (("c", 83), ("a", 81), ("b", 82)):
            (self.root / f"{name}.kicad_sch").write_text(
                "(kicad_sch\n"
                f"  (lib_symbols {BOX_LIB})\n"
                f"  {placed()}\n"
                f"  {wire(x0, 100, x0 + 30, 100)}\n"
                ")\n"
            )
        paths = [self.root / f"{name}.kicad_sch" for name in ("c", "a", "b")]
        with patch.object(Path, "glob", return_value=paths):
            failed, text = drawing_check.report(self.root)
        self.assertIs(failed, False)
        self.assertEqual(
            text,
            "DRAWING: 3 wires through a symbol (report only)\n"
            "  a.kicad_sch: wire (81, 100) to (111, 100) through R1\n"
            "  b.kicad_sch: wire (82, 100) to (112, 100) through R1\n"
            "  c.kicad_sch: wire (83, 100) to (113, 100) through R1",
        )


class RealSheetTests(unittest.TestCase):
    def test_wire_across_r1_adds_only_r1(self):
        sheet = sexpr((ROOT / "power.kicad_sch").read_text())
        before = drawing_check.crossings(sheet)
        library = library_of(sheet)
        r1 = next(
            symbol
            for symbol in kids(sheet, "symbol")
            if props(symbol).get("Reference") == "R1"
        )
        x0, y0, x1, y1 = drawing_check.body_box(r1, library)
        mid_y = (y0 + y1) / 2
        sheet.append(
            sexpr(
                f"(wire (pts (xy {x0 - 0.5} {mid_y}) (xy {x1 + 0.5} {mid_y})))"
            )
        )
        after = drawing_check.crossings(sheet)
        self.assertEqual(len(after), len(before) + 1)
        added = [c for c in after if c not in before]
        self.assertEqual(len(added), 1)
        self.assertEqual(added[0][0], "R1")


if __name__ == "__main__":
    unittest.main()
