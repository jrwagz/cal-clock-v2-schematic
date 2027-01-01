# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Small copper shapes for the discharge checks."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "score"))
import clamps  # noqa: E402


def rect(name, net, x, y, w=.4, h=.4):
    ring = [(x, y), (x+w, y), (x+w, y+h), (x, y+h)]
    kind = "via" if name == "via" else "pad" if name else "track"
    return dict(name=name, net=net, layer="F", kind=kind, polys=[[ring]])


def button(branch=.5, ground=.5):
    return dict(layers=["F"], copper=[
        rect("SW2.1", "boot", 0, 0), rect("SW2.2", "boot", .5, 0),
        rect("U3.27", "boot", 8, 0), rect("", "boot", 0, 0, 8),
        rect("", "boot", 4, 0, .4, branch+.4), rect("D6.1", "boot", 4, branch),
        rect("D6.2", "GND", 4, 7), rect("", "GND", 4, 7, ground+.4),
        rect("via", "GND", 4+ground, 7),
    ])


class Clamps(unittest.TestCase):
    def test_branch_and_return_are_independent(self):
        self.assertEqual(list(clamps.findings(button())), [])
        for branch, ground in [(3, .5), (.5, 3)]:
            g = button(branch, ground)
            line, = clamps.findings(g)
            self.assertIn("layout: D6 at (", line)
            self.assertIn("ground", line)
            _, _, a, b = next(clamps.paths(g))
            self.assertEqual(a > 1, branch > 1)
            self.assertEqual(b > 1, ground > 1)

    def test_missing_pair_and_missing_clamp(self):
        self.assertEqual(list(clamps.findings({})), [])
        g = button()
        g["copper"] = [e for e in g["copper"] if not e["name"].startswith("D6.")]
        self.assertIn("D6 missing", next(clamps.findings(g)))

    def test_nearby_disconnected_via_does_not_count(self):
        g = button(ground=.5)
        g["copper"] = [e for e in g["copper"] if e["net"] != "GND" or e["name"]]
        self.assertIn("ground no path", next(clamps.findings(g)))

    def test_missing_via_and_broken_line(self):
        for name, message in [("via", "ground no path"), ("U3.27", "branch no path")]:
            g = button()
            g["copper"] = [e for e in g["copper"] if e["name"] != name]
            self.assertIn(message, next(clamps.findings(g)))

    def test_both_usb_lines_must_reach_both_sides(self):
        copper = [rect("U1.2", "GND", 0, 6), rect("via", "GND", .3, 6)]
        for y, (a, b, pin, out, cpu) in enumerate(clamps.USB):
            copper.extend([rect(a, a, 0, y), rect(b, a, .3, y), rect(pin, a, .6, y),
                           rect(out, out, 2, y), rect(cpu, out, 2.3, y)])
        g = dict(layers=["F"], copper=copper)
        self.assertEqual(list(clamps.findings(g)), [])
        for pad in copper[2:]:
            broken = dict(g, copper=[p for p in copper if p != pad])
            self.assertIn("branch no path", next(clamps.findings(broken)))

    def test_worse_button_contact_sets_branch_length(self):
        for short in ("SW2.1", "SW2.2"):
            with self.subTest(short=short):
                g = button(branch=3)
                # Only this contact passes D6 on its way to the processor.
                g["copper"] = [e for e in g["copper"] if e["name"] != short]
                g["copper"].extend([rect(short, "boot", 4, 4), rect("", "boot", 4, 3, .4, 1)])
                _, _, branch, _ = next(clamps.paths(g))
                self.assertAlmostEqual(branch, 3.0, delta=.1)

    def test_second_usb_contact_loses_its_own_track(self):
        copper = [rect("U1.2", "GND", 0, 6), rect("via", "GND", .3, 6)]
        for y, (a, b, pin, out, cpu) in enumerate(clamps.USB):
            copper.extend([rect(a, a, 0, y), rect(pin, a, .3, y), rect(b, a, 2, y),
                           rect(out, out, 3, y), rect(cpu, out, 3.3, y)])
        tracks = [rect("", a, .6, y, 1.5) for y, (a, *_) in enumerate(clamps.USB)]
        g = dict(layers=["F"], copper=copper + tracks)
        self.assertEqual(list(clamps.findings(g)), [])
        for remaining in tracks:
            broken = dict(g, copper=copper + [remaining])
            self.assertIn("branch no path", next(clamps.findings(broken), ""))
