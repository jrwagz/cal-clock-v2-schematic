# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Unit tests for the PADS and SAVED checks of check.py. They need no KiCad."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import check  # noqa: E402

RULE = """(rule "power path solid"
\t(condition "A.Name == '5V*' && (B.memberOfFootprint('R18') || B.memberOfFootprint('C1'))")
\t(constraint zone_connection solid))
"""


def part(ref, footprint="", pad=""):
    return f'(footprint "x" (property "Reference" "{ref}") {footprint} (pad "1" smd rect (net "+5V") {pad}) (pad "2" smd rect))'


class PadsTests(unittest.TestCase):
    def pads(self, *parts, rule=RULE):
        with tempfile.TemporaryDirectory() as tmp:
            board = Path(tmp) / "calclock.kicad_pcb"
            board.write_text(f"(kicad_pcb {' '.join(parts)})")
            board.with_suffix(".kicad_dru").write_text(rule)
            return check.pads(board)

    def test_solid_and_none_pass(self):
        self.assertEqual(self.pads(part("R18", pad="(zone_connect 2)"), part("C1")), [])
        self.assertEqual(self.pads(part("R18", footprint="(zone_connect 2)"), part("C1")), [])

    def test_any_other_setting_on_a_pad_fails(self):
        for s in ("0", "1", "3"):  # no connection, thermal, thermal for plated holes only
            found = self.pads(part("R18"), part("C1", pad=f"(zone_connect {s})"))
            self.assertEqual(found, [f"pads: C1 pad 1 has its own zone connection {s}, need 2 (solid) or none"])

    def test_a_setting_on_the_footprint_fails(self):
        for s in ("0", "1", "3"):
            found = self.pads(part("R18", footprint=f"(zone_connect {s})"), part("C1"))
            self.assertEqual(found, [f"pads: R18 has its own zone connection {s}, need 2 (solid) or none"])

    def test_a_setting_for_one_layer_of_a_pad_fails(self):
        pad = '(zone_connect 2) (padstack (mode custom) (layer "B.Cu" (zone_connect 1)))'
        self.assertEqual(len(self.pads(part("R18", pad=pad), part("C1"))), 1)

    def test_parts_outside_the_rule_are_free(self):
        self.assertEqual(self.pads(part("R18"), part("C1"), part("J2", pad="(zone_connect 1)")), [])

    def test_a_missing_part_or_rule_fails(self):
        self.assertEqual(self.pads(part("R18")), ["pads: C1 is in the rule 'power path solid' but not on the board"])
        for rule in ("", RULE.replace("power path", "other"), RULE.replace("(rule", "# (rule")):
            self.assertEqual(len(self.pads(part("R18"), part("C1"), rule=rule)), 1, rule)


class SavedTests(unittest.TestCase):
    """DRC on the pours as saved. That KiCad reports emptied pours is tested by RULES in check.py."""

    def drc_twice(self, refilled, as_saved, zones=""):
        def report(source, *args):
            return refilled if "--refill-zones" in args else as_saved

        board, known = (mock.Mock(read_text=lambda text=text: text) for text in (f"(kicad_pcb {zones})", "DRC error a: known\n"))
        with mock.patch.object(check, "report", report), mock.patch.object(check, "KNOWN", known):
            return check.drc_twice(board)

    def test_fresh_pours_pass(self):
        failed, text = self.drc_twice(["error a: known"], ["error a: known"])
        self.assertFalse(failed)
        self.assertIn("SAVED: 0 findings", text)

    def test_a_finding_that_a_refill_removes_fails(self):
        failed, text = self.drc_twice(["error a: known"], ["error a: known", "error unconnected_items: x", "error unconnected_items: x"])
        self.assertTrue(failed)
        self.assertIn("SAVED: 2 findings that a refill removes {'error unconnected_items': 2}", text)
        self.assertIn("Refill the zones", text)

    def test_an_empty_pour_fails_without_a_drc_finding(self):
        full, empty, keepout = '(zone (name "A") (filled_polygon))', '(zone (name "B"))', '(zone (name "C") (keepout))'
        self.assertFalse(self.drc_twice(["error a: known"], [], full + keepout)[0])
        failed, text = self.drc_twice(["error a: known"], [], full + empty + keepout)
        self.assertTrue(failed)
        self.assertIn("SAVED: 1 findings that a refill removes {'error pour_empty': 1}", text)

    def test_a_finding_after_the_refill_still_fails(self):
        failed, text = self.drc_twice(["error a: known", "error b: new"], ["error a: known", "error b: new"])
        self.assertTrue(failed)
        self.assertIn("SAVED: 0 findings", text)


if __name__ == "__main__":
    unittest.main()
