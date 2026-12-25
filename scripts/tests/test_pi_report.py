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
    p.report("case", "+5V", ["F1.2"], [(["U2.1"], 0.5), (["J2.1", "J2.2"], 2.0)])
"""


def rect(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def strip(cut):
    """5 mm wide, F1 at x 5, U2 at x 20, J2 at x 55. cut: R18 at x 30 splits it into two nets, or None."""
    after = "+5V_PANEL" if cut else "+5V"
    pads = [("F1.2", "+5V", 5, 6), ("U2.1", "+5V", 20, 20.4), ("J2.1", after, 55, 56), ("J2.2", after, 55, 56)]
    copper = {"+5V": {"F": [rect(5, 20, 56, 25)]}}
    if cut:
        pads += [("R18.1", "+5V", cut - 0.4, cut), ("R18.2", after, cut, cut + 0.4)]
        copper = {"+5V": {"F": [rect(5, 20, cut, 25)]}, after: {"F": [rect(cut, 20, 56, 25)]}}
    return dict(outline=rect(0, 0, 75, 75), vias=[], ex=copper, pads=[[r, n, "F", rect(x0, 20, x1, 25)] for r, n, x0, x1 in pads])


@unittest.skipUnless(shutil.which("uv"), "uv is not installed")
class SplitPath(unittest.TestCase):
    def test_whole_and_cut_strip_give_the_same(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "copper.json"
            file.write_text(json.dumps(strip(None) | {"boards": [strip(None), strip(30)]}))
            deps = [a for d in ("numpy==2.3.5", "scipy==1.17.1", "pillow==12.0.0") for a in ("--with", d)]
            r = subprocess.run(["uv", "run", "-q", "--no-project", "--python", "3.13", *deps, "python", "-c", RUN, str(file), str(ROUTING)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        whole, cut = r.stdout.splitlines()
        ldo, panel = (float(v.split()[0]) for v in (whole.split("U2.1 ")[1], whole.split("J2.1+J2.2 ")[1]))
        # by hand: 1.892e-5 ohm mm / 0.035 mm thick / 5 mm wide, 2.5 A over 14 mm, then 2 A over 35 mm
        self.assertAlmostEqual(ldo, 3.78, delta=0.15)
        self.assertAlmostEqual(panel, 11.35, delta=0.3)
        for part, ends in (("U2.1 ", " mV"), ("J2.1+J2.2 ", " mV"), ("R_eff ", " mOhm"), ("loss ", " mW")):
            with self.subTest(part):
                a, b = (float(line.split(part)[1].split(ends)[0]) for line in (whole, cut))
                self.assertAlmostEqual(b / a, 1, delta=0.03)


if __name__ == "__main__":
    unittest.main()
