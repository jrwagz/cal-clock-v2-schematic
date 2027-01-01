# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Unit test for routing/pi_report.py: the shunt R18 does not hide a part of the +5V path. No KiCad needed.

pi_report.py reads its input when it is imported and needs Pillow, so it runs in its own process.
"""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROUTING = Path(__file__).resolve().parents[1] / "routing"
RUN = """
import json, sys
sys.path.insert(0, sys.argv[2])
import pi_report as p
for board in json.load(open(sys.argv[1]))["boards"]:
    p.d = board
    p.report("case", "+5V", ["F1.2"], [(["U2.1"], 0.5), (["J2.3", "J2.4"], 2.0)])
"""


def rect(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def strip(cut):
    """5 mm wide, F1 at x 5, U2 at x 20, J2 at x 55. cut: R18 at x 30 splits it into two nets, or None."""
    after = "+5V_PANEL" if cut else "+5V"
    pads = [("F1.2", "+5V", 5, 6), ("U2.1", "+5V", 20, 20.4), ("J2.3", after, 55, 56), ("J2.4", after, 55, 56)]
    copper = {"+5V": {"F": [rect(5, 20, 56, 25)]}}
    if cut:
        pads += [("R18.1", "+5V", cut - 0.4, cut), ("R18.2", after, cut, cut + 0.4)]
        copper = {"+5V": {"F": [rect(5, 20, cut, 25)]}, after: {"F": [rect(cut, 20, 56, 25)]}}
    return dict(outline=rect(0, 0, 75, 75), vias=[], ex=copper, pads=[[r, n, "F", rect(x0, 20, x1, 25)] for r, n, x0, x1 in pads])


@unittest.skipUnless(shutil.which("uv"), "uv is not installed")
class SplitPath(unittest.TestCase):
    def run_report(self, board, code):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "copper.json"
            file.write_text(json.dumps(board))
            deps = [a for d in ("numpy==2.3.5", "scipy==1.17.1", "pillow==12.0.0") for a in ("--with", d)]
            r = subprocess.run(["uv", "run", "-q", "--no-project", "--python", "3.13", *deps, "python", "-c", code, str(file), str(ROUTING)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_input_drop_uses_both_usb_pads_and_the_requested_load(self):
        code = """
import json, sys
sys.path.insert(0, sys.argv[2])
from pi_report import CASES
print(json.dumps(CASES["VBUS J1 to F1 at 2.5 A"]))
"""
        self.assertEqual(json.loads(self.run_report(strip(None), code)), ["VBUS_RAW", ["J1.A4", "J1.A9"], [[["F1.1"], 2.5]]])

    def test_header_cases_require_paired_supplies(self):
        code = """
import json, sys
sys.path.insert(0, sys.argv[2])
from pi_report import CASES
print(json.dumps({k: v for k, v in CASES.items() if "J6" in k or k == "+5V all loads"}))
"""
        board = strip(30)
        self.assertEqual(json.loads(self.run_report(board, code)), {})
        five, three = ["J6.15", "J6.16"], ["J6.11", "J6.12"]
        for pins, net in ((five, "+5V"), (three, "+3V3")):
            for pin in pins:
                board["pads"].append([pin, net, "F", rect(10, 20, 11, 21)])
        self.assertEqual(json.loads(self.run_report(board, code)), {
            "+5V F1 to J6": ["+5V", ["F1.2"], [[five, 0.2]]],
            "+5V all loads": ["+5V", ["F1.2"], [[["J2.3", "J2.4"], 2.1], [["U2.1"], 0.35], [["D2.1"], 0.04], [five, 0.2]]],
            "+3V3 U2 to J6": ["+3V3", ["U2.3"], [[["U3.2"], 0.35], [three, 0.15]]],
        })
        board["pads"][-1][1] = "GND"
        self.assertEqual(json.loads(self.run_report(board, code)), {})

    def test_j2_supply_and_return_for_both_pin_orders(self):
        code = """
import json, sys
sys.path.insert(0, sys.argv[2])
from pi_report import CASES
print(json.dumps([CASES["+5V F1 to J2"][2][0][0], CASES["+5V panel plus LDO"][2][0][0], CASES["GND J2 to J1"][1]]))
"""
        left, right = ["J2.1", "J2.2"], ["J2.3", "J2.4"]
        for supply, ground in ((left, right), (right, left)):
            with self.subTest(supply=supply):
                board = strip(None)
                board["pads"] = [[pin, "+5V" if pin in supply else "GND", "F", rect(i, 0, i + 1, 1)]
                                 for i, pin in enumerate(left + right)]
                self.assertEqual(json.loads(self.run_report(board, code)), [supply, supply, ground])

    def test_whole_and_cut_strip_give_the_same(self):
        board = strip(None) | {"boards": [strip(None), strip(30)]}
        whole, cut = self.run_report(board, RUN).splitlines()
        ldo, panel = (float(v.split()[0]) for v in (whole.split("U2.1 ")[1], whole.split("J2.3+J2.4 ")[1]))
        # by hand: 1.892e-5 ohm mm / 0.035 mm thick / 5 mm wide, 2.5 A over 14 mm, then 2 A over 35 mm
        self.assertAlmostEqual(ldo, 3.78, delta=0.15)
        self.assertAlmostEqual(panel, 11.35, delta=0.3)
        for part, ends in (("U2.1 ", " mV"), ("J2.3+J2.4 ", " mV"), ("R_eff ", " mOhm"), ("loss ", " mW")):
            with self.subTest(part):
                a, b = (float(line.split(part)[1].split(ends)[0]) for line in (whole, cut))
                self.assertAlmostEqual(b / a, 1, delta=0.03)


if __name__ == "__main__":
    unittest.main()
