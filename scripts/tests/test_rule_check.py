# SPDX-License-Identifier: CERN-OHL-P-2.0
"""rule_check.py must report each way to loosen a rule. No KiCad needed."""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import rule_check  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PRO, DRU, PCB, SCH = "calclock.kicad_pro", "calclock.kicad_dru", "calclock.kicad_pcb", "hub75.kicad_sch"
# What changes: file, old text, new text, and a part of the line that must be reported.
LOOSER = {
    "track floor": (PRO, '"min_track_width": 0.2', '"min_track_width": 0.1', "NOW  board setup min_track_width 0.1"),
    "mask setting": (PCB, "(pad_to_mask_clearance 0)", "(pad_to_mask_clearance 0.1)", "NOW  board setup pad_to_mask_clearance 0.1"),
    "net class": (PRO, '"clearance": 0.3', '"clearance": 0.2', "NOW  net class HUB_CLK: clearance 0.2"),
    "net class pattern": (PRO, '"pattern": "+5V"', '"pattern": "+5V_OLD"', "WAS  net class 5V: net +5V"),
    "net class by hand": (PRO, '"netclass_assignments": {}', '"netclass_assignments": {"+5V": ["Default"]}', "NOW  net class assignment +5V"),
    "net class flag": (SCH, "(kicad_sch", '(kicad_sch (netclass_flag "Default")', "NOW  net class flag in hub75.kicad_sch"),
    "narrower track": (PCB, "(width 0.3)", "(width 0.15)", "narrowest track on the board 0.15"),
    "DRC severity": (PRO, '"unconnected_items": "error"', '"unconnected_items": "ignore"', "NOW  DRC severity unconnected_items ignore"),
    "ERC severity": (PRO, '"pin_not_driven": "error"', '"pin_not_driven": "ignore"', "NOW  ERC severity pin_not_driven ignore"),
    "DRC exclusion": (PRO, '"drc_exclusions": []', '"drc_exclusions": [["clearance|1|2|a|b", ""]]', "NOW  DRC EXCLUSION"),
    "ERC exclusion": (PRO, '"erc_exclusions": []', '"erc_exclusions": [["pin_to_pin|1|2|a|b", ""]]', "NOW  ERC EXCLUSION"),
    "custom rule": (DRU, "(min 0.4mm)", "(min 0.35mm)", "(min 0.35mm)"),
    "second limit in a pour rule": (
        DRU, "(constraint min_resolved_spokes 1)", "(constraint min_resolved_spokes 1) (constraint clearance (min 0.1mm))", "(min 0.1mm)"),
    "pad override": (PCB, "(pad ", "(pad (clearance 0.1) ", "NOW  override"),
    "footprint override": (PCB, "(attr smd", "(clearance 0.1) (attr smd", "NOW  override"),
    "footprint attribute": (PCB, "(attr smd", "(attr smd allow_soldermask_bridges", "attr allow_soldermask_bridges"),
    "pour": (PCB, "(thermal_bridge_width 1)", "(thermal_bridge_width 0.3)", "spoke 0.3"),
    "keepout": (PCB, "(tracks not_allowed)", "(tracks allowed)", "keepout (tracks allowed)"),
    "corner cut off a keepout": (PCB, "(xy 134.6 95.2)", "(xy 124.6 95.2) (xy 134.6 105.2)", "NOW  zone LOGO_RESERVE"),
}  # fmt: skip


class RuleCheckTests(unittest.TestCase):
    def test_looser_rules_are_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            for f in (*ROOT.glob("*.kicad_*"), ROOT / rule_check.NAME):
                shutil.copy(f, tmp)
            self.assertEqual(rule_check.report(tmp)[0], False)
            for name, (file, old, new, line) in LOOSER.items():
                with self.subTest(name):
                    text = (tmp / file).read_text()
                    self.assertIn(old, text)
                    (tmp / file).write_text(text.replace(old, new, 1))
                    failed, found = rule_check.report(tmp)
                    (tmp / file).write_text(text)
                    self.assertTrue(failed)
                    self.assertIn(line, found)

    def test_an_override_on_one_layer_of_a_pad(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            for f in ROOT.glob("*.kicad_*"):
                shutil.copy(f, tmp)
            pad = '(footprint "x" (property "Reference" "X1") (pad "7" smd rect (net "GND") (padstack (layer "B.Cu" (zone_connect 1)))))'
            text = (tmp / PCB).read_text().rstrip()
            (tmp / PCB).write_text(text[:-1] + pad + ")")
            self.assertIn("override X1 pad 7 zone_connect 1", rule_check.rules(tmp))


if __name__ == "__main__":
    unittest.main()
