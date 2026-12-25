# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Unit tests for the PADS check of check.py. They need no KiCad."""

import sys
import tempfile
import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
