# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Unit tests for constraints.py and docs/placement-constraints.yaml. No KiCad needed."""

import ast
import copy
import json
import re
import sys
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import constraints as con  # noqa: E402

DOC = yaml.safe_load(con.FILE.read_text())
VALUES = {e["id"]: e["values"] for e in con.entries(DOC)}
DRU = (con.ROOT / "calclock.kicad_dru").read_text()


def panel_constants():
    """The constants at the top of panel_check.py, read without KiCad."""
    out = {}
    for node in ast.parse((con.ROOT / "scripts" / "panel_check.py").read_text()).body:
        if isinstance(node, ast.Assign):
            names, value = node.targets[0], ast.literal_eval(node.value)
            pairs = zip(names.elts, value) if isinstance(names, ast.Tuple) else [(names, value)]
            out |= {n.id: v for n, v in pairs}
    return json.loads(json.dumps(out))  # tuples become lists


def changed(entry, key, value):
    c = copy.deepcopy(VALUES)
    c[entry][key] = value
    return c


class FileTests(unittest.TestCase):
    def test_file_has_no_mistakes(self):
        self.assertEqual(con.mistakes(DOC), [])

    def test_mistakes_are_found(self):
        for key, value, text in (
            ("level", "hrad", "level must be"),
            ("basis", "guess", "basis must be"),
            ("check", "by eye", "exclude each other"),
            ("id", "j4-direction", "used 2 times"),
            ("applies", "later", "applies can only"),
            ("limit", 1, "unknown field"),
        ):
            doc = copy.deepcopy(DOC)
            con.entries(doc)[0][key] = value
            self.assertIn(text, "\n".join(con.mistakes(doc)))

    def test_panel_rows_exist(self):
        table = (con.ROOT / "panel-verification.md").read_text()
        for e in con.entries(DOC):
            self.assertIn(f"| [ ] | {e.get('measure', '')}", table, e["id"])

    def test_sums(self):
        h = VALUES["part-height"]
        used = sum(h[k] for k in h if k not in ("max_height_mm", "case_depth_mm", "tallest_today_mm"))
        self.assertAlmostEqual(h["max_height_mm"], h["case_depth_mm"] - used)
        for gap in ("body-gap", "body-gap-tall"):
            self.assertEqual(VALUES[gap]["body_gap_mm"], VALUES[gap]["courtyard_gap_mm"] + 0.5)


class DriftTests(unittest.TestCase):
    """A number that is also in another file must be the same there."""

    def test_panel_check(self):
        self.assertEqual(con.panel_limits(VALUES), panel_constants())

    def test_rules_file(self):
        self.assertEqual(con.with_limits(DRU, VALUES), DRU)

    def test_router_keepout(self):
        text = (con.ROOT / "scripts" / "routing" / "common.py").read_text()
        self.assertEqual(float(re.search(r"^SCREW_KEEPOUT = ([\d.]+)", text, re.M)[1]), VALUES["screw-keepout"]["router_radius_mm"])

    def test_a_changed_number_is_noticed(self):
        for entry, key, value in (
            ("j4-pin-1", "pin_1", [38.2, 32.7]),
            ("screw-holes", "H3", [67.1, 73.4]),
            ("tails-in-opening", "gap_mm", 1.3),
            ("edge-off-5v-connector", "connector_box", [67, 30, 89, 52]),
            ("u3-top-edge", "past_edge_mm", 5.9),
            ("sw1-left-edge", "tolerance_mm", 0.2),
        ):
            self.assertNotEqual(con.panel_limits(changed(entry, key, value)), panel_constants(), entry)
        for entry, key, value in (
            ("pad-gap", "pad_gap_mm", 1.4),
            ("body-gap", "courtyard_gap_mm", 0.4),
            ("body-gap-tall", "courtyard_gap_mm", 1.4),
            ("body-gap-tall", "parts", ["J2", "C2", "U3", "U4"]),
        ):
            self.assertNotEqual(con.with_limits(DRU, changed(entry, key, value)), DRU, entry)


def square(x0, y0, x1, y1):
    return [[[x0, y0], [x1, y0], [x1, y1], [x0, y1]]]


class JudgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.board = con.read_board((con.ROOT / "calclock.kicad_pcb").read_text())

    def setUp(self):
        """Today's parts, and just enough geometry and findings to judge some constraints."""
        self.f = copy.deepcopy(self.board)
        self.f.drc = []
        self.f.panel = ["J4 pin 1 is 0.03 mm from the panel header"]
        outline = [[-4, 2.5], [64, 2.5], [64, 58], [71.5, 58], [71.5, 78], [-4, 78]]
        self.f.geo = {"layers": ["F", "1", "2", "B"], "outline": outline, "thickness": 1.6, "module": [38.85, -3.5, 56.95, 22.1], "copper": []}

    def results(self):
        return {e["id"]: result for e, result, _ in con.judge(DOC, self.f)}

    def copper(self, kind, net, layer, *corners):
        self.f.geo["copper"].append({"kind": kind, "net": net, "layer": layer, "name": "", "hole": False, "at": None, "polys": [square(*corners)]})

    def test_todays_parts_keep_what_can_be_judged(self):
        r = self.results()
        for i in ("j4-pin-1", "board-max-size", "logo-size", "logo-clear", "serial-square", "antenna-keepout", "one-sided", "leds-off-sensor"):
            self.assertEqual(r[i], "ok", i)

    def test_by_eye_and_unmeasured_are_never_ok(self):
        r = self.results()
        for e in con.entries(DOC):
            if e["check"] == "by eye":
                self.assertEqual(r[e["id"]], "by eye")
        self.assertEqual(r["body-to-edge"], "NOT MEASURED")  # no such line from panel_check.py
        self.f.panel = None
        self.assertEqual(self.results()["j4-pin-1"], "NOT MEASURED")

    def test_next_board_is_not_yet_only_with_more_layers(self):
        r = self.results()
        self.assertEqual((r["no-i2c"], r["two-layers"]), ("not yet", "not yet"))
        self.f.geo["layers"] = ["F", "B"]
        r = self.results()
        self.assertEqual((r["no-i2c"], r["two-layers"]), ("BROKEN", "ok"))

    def test_only_a_broken_hard_constraint_gives_exit_1(self):
        hard, wish = {"level": "hard"}, {"level": "wish"}
        for rows, code in (
            ([(hard, "ok", ""), (hard, "not yet", ""), (hard, "by eye", ""), (wish, "BROKEN", "")], 0),
            ([(hard, "BROKEN", ""), (hard, "NOT MEASURED", "")], 1),
            ([(hard, "NOT MEASURED", ""), (hard, "ok", "")], 2),
            ([(wish, "NOT MEASURED", "")], 0),
        ):
            self.assertEqual(con.exit_code(rows), code)

    def test_track_in_a_keepout(self):
        self.copper("track", "GND", "B", 0, 30, 5, 31)
        self.assertEqual(self.results()["logo-clear"], "ok")  # the back is allowed
        self.copper("track", "GND", "F", 0, 30, 5, 31)
        r = self.results()
        self.assertEqual((r["logo-clear"], r["antenna-keepout"], r["serial-clear"]), ("BROKEN", "ok", "ok"))

    def test_pour_is_allowed_under_the_serial_number_only(self):
        self.copper("zone", "GND", "F", 21, 5, 30, 15)
        self.assertEqual(self.results()["serial-clear"], "ok")
        self.copper("zone", "GND", "F", 0, 30, 5, 31)
        self.assertEqual(self.results()["logo-clear"], "BROKEN")

    def test_part_in_a_keepout(self):
        self.f.drc = ["error items_not_allowed: Items not allowed (keepout area 'LOGO_RESERVE') | Footprint R8"]
        r = self.results()
        self.assertEqual((r["logo-clear"], r["serial-clear"]), ("BROKEN", "ok"))
        self.f.drc = ["error items_not_allowed: Items not allowed | Footprint R8"]
        self.assertEqual(self.results()["antenna-keepout"], "BROKEN")

    def test_keepout_that_lost_a_ban(self):
        self.f.zones["LOGO_RESERVE"].bans.remove("vias")
        self.assertEqual(self.results()["logo-clear"], "BROKEN")

    def test_antenna_box_turns_with_the_module(self):
        u3 = self.f.parts["U3"]
        x, y = u3.at
        # Turned by 90 degrees in KiCad, the box that was above the module is on its left.
        u3.keepouts[0].points = [(x + dy, y - dx) for dx, dy in ((-24, -27.75), (24, -27.75), (24, -6.75), (-24, -6.75))]
        self.assertEqual(self.results()["antenna-keepout"], "BROKEN")
        u3.angle = 90.0
        self.assertEqual(self.results()["antenna-keepout"], "ok")

    def test_copper_near_a_screw(self):
        self.copper("track", "+3V3", "2", 16, 9.8, 17, 10)  # 3.1 below H1
        self.assertEqual(self.results()["screw-keepout"], "ok")
        self.copper("track", "GND", "F", 16, 8, 17, 9)
        self.assertEqual(self.results()["screw-keepout"], "ok")
        self.copper("track", "+3V3", "2", 16, 9.6, 17, 10)
        self.assertEqual(self.results()["screw-keepout"], "BROKEN")

    def test_moved_led_turned_part_and_part_on_the_back(self):
        self.f.parts["D3"].at = (45, 69.5)
        self.f.parts["R8"].angle = 45.0
        self.f.parts["R8"].back = True
        r = self.results()
        self.assertEqual({r[i] for i in ("leds-off-sensor", "part-turns", "one-sided")}, {"BROKEN"})

    def test_gap_finding(self):
        self.f.drc = ["warning x: y (rule 'body gap, tall or hot-air parts' clearance 1.5000 mm; actual 1.1500 mm) | a / b"]
        r = self.results()
        self.assertEqual((r["body-gap-tall"], r["body-gap"]), ("BROKEN", "ok"))


if __name__ == "__main__":
    unittest.main()
