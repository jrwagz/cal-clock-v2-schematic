# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Unit tests for fab_outputs.py BOM and order checks."""

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fab_outputs  # noqa: E402

ROWS = [{"Designator": "R1, R2", "LCSC Part #": "C1"}, {"Designator": "TP1", "LCSC Part #": "-"}]


class FabOutputsTests(unittest.TestCase):
    def test_compare_ignores_test_pads(self):
        self.assertEqual(
            fab_outputs.compare({"R1": "C1", "R2": "C1"}, ROWS, {"R1", "R2"}),
            ([], {"TP1"}),
        )

    def test_compare_reports_placed_not_in_bom(self):
        self.assertEqual(
            fab_outputs.compare({"R1": "C1", "R2": "C1"}, ROWS, {"R1", "R2", "R9"}),
            (["R9: placed but not in BOM.md"], {"TP1"}),
        )

    def test_compare_reports_in_bom_not_placed(self):
        rows = ROWS + [{"Designator": "R3", "LCSC Part #": "C3"}]
        self.assertEqual(
            fab_outputs.compare({"R1": "C1", "R2": "C1", "R3": "C3"}, rows, {"R1", "R2"}),
            (["R3: in BOM.md but not placed"], {"TP1"}),
        )

    def test_compare_allows_unplaced_by_hand_part(self):
        by_hand = sorted(fab_outputs.BY_HAND)[0]
        rows = [{"Designator": by_hand, "LCSC Part #": "C1"}]
        self.assertEqual(fab_outputs.compare({by_hand: "C1"}, rows, set()), ([], set()))

    def test_bom_md_rejects_wrong_quantity(self):
        with self.assertRaises(AssertionError) as caught:
            fab_outputs.bom_md("| 2 | R1 | a | b | C1 |\n")
        self.assertTrue(str(caught.exception).startswith("BOM.md: quantity 2"))

    def test_bom_md_requires_part_rows(self):
        with self.assertRaises(AssertionError) as caught:
            fab_outputs.bom_md("nothing")
        self.assertEqual(str(caught.exception), "BOM.md: no part rows found")

    def test_jlc_names_decodes_a_quoted_name(self):
        text = '  C1:\n    mpn: A-B(C)\n    package: "SMD,P=1mm,Surface Mount\\uFF0CRight Angle"\n    class: Extended\n'
        self.assertEqual(fab_outputs.jlc_names(text), {"C1": ("A-B(C)", "SMD,P=1mm,Surface Mount\uff0cRight Angle")})

    def test_order_rows_requires_part_names(self):
        with self.assertRaises(SystemExit) as caught:
            fab_outputs.order_rows({"R1": "C1"}, {})
        self.assertIn("No JLCPCB model and package in cost/parts.yaml for ['C1']", str(caught.exception))

    def check_silk(self, files):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "calclock.zip"
            with zipfile.ZipFile(path, "w") as z:
                for name, text in files.items():
                    z.writestr(name, text)
            fab_outputs.check_front_silk(path)

    def test_front_silk_without_erased_areas_passes(self):
        # Only the front silkscreen counts: the back one may have erased areas.
        self.check_silk({"b-F_Silkscreen.gto": "%LPD*%\nG36*\n", "b-B_Silkscreen.gbo": "%LPC*%\n"})

    def test_front_silk_with_erased_areas_stops(self):
        with self.assertRaises(SystemExit) as caught:
            self.check_silk({"b-F_Silkscreen.gto": "%LPD*%\nG36*\n%LPC*%\nG36*\n"})
        self.assertIn("b-F_Silkscreen.gto erases silkscreen (LPC, 1 times)", str(caught.exception))

    def test_front_silk_must_be_in_the_zip(self):
        with self.assertRaises(SystemExit) as caught:
            self.check_silk({"b-F_Mask.gts": "%LPD*%\n"})
        self.assertIn("expected one front silkscreen", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
