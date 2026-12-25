# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Unit tests for score/report.py rules that need no KiCad or shapely."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "score"))

import report  # noqa: E402


def values(**changes):
    """A board that meets every limit and goal, then the changed values."""
    out = {
        "bare_pct": 1.0,
        "cut_mm": 5.0,
        "tight_mm": 2.0,
        "plane_pct": 93.0,
        "ground_pieces": 1,
        "module_pct": 93.0,
        "usb_bare_mm": 0.5,
        "usb_vias": 0,
        "clk_bare_mm": 0.5,
        "clk_vias": 0,
        "GND J2 to J1": 2.0,
        "+5V F1 to J2": 5.0,
        "+3V3 U2 to U3": 20.0,
        "top_y": 4.0,
        "layers": 2,
        "board_mm": [75.5, 75.5],
        "logo_mm": [10.0, 8.0],
        "vias": 297,
        "signal_mm": 1416.0,
        "back_mm": 12.3,
        "bare_mm": {},
        "cut_at": None,
        "cut_nets": [],
        "tight_nets": None,
    }
    out.update(changes)
    return out


def row(label, vals):
    return next(r for r in report.judge(vals) if r["label"] == label)


class ReportTests(unittest.TestCase):
    def test_at_most_limit(self):
        self.assertTrue(row("Signals without facing ground", values(bare_pct=5.0))["limit_met"])
        self.assertFalse(row("Signals without facing ground", values(bare_pct=5.01))["limit_met"])

    def test_at_least_limit(self):
        self.assertTrue(row("Largest piece of the ground plane", values(plane_pct=90.0))["limit_met"])
        self.assertFalse(row("Largest piece of the ground plane", values(plane_pct=89.99))["limit_met"])

    def test_exactly_limit(self):
        self.assertTrue(row("Separate pieces of ground", values(ground_pieces=1))["limit_met"])
        self.assertFalse(row("Separate pieces of ground", values(ground_pieces=0))["limit_met"])
        self.assertFalse(row("Separate pieces of ground", values(ground_pieces=2))["limit_met"])

    def test_judge_has_fourteen_checks(self):
        checks = report.judge(values())
        self.assertEqual(len(checks), 14)
        self.assertEqual(sum(c["limit"] is not None for c in checks), 13)
        self.assertEqual(sum(c["goal"] is not None for c in checks), 3)
        for check in checks:
            self.assertEqual(
                set(check),
                {"label", "value", "limit", "goal", "unit", "limit_met", "goal_met"},
            )

    def test_goal_missed_while_limit_met(self):
        vals = values(bare_pct=3.0)
        r = row("Signals without facing ground", vals)
        self.assertTrue(r["limit_met"])
        self.assertFalse(r["goal_met"])
        text = report.markdown(vals)
        self.assertIn(
            "| Signals without facing ground | 3.0 % | at most 5 % | at most 1.5 % | goal missed |",
            text,
        )
        self.assertIn("**13 of 13 limits met, 2 of 3 goals met.**", text)

        vals = values(tight_mm=4.0)
        r = row("Longest run with a gap below 0.25 mm", vals)
        self.assertIsNone(r["limit"])
        self.assertIsNone(r["limit_met"])
        self.assertFalse(r["goal_met"])
        self.assertIn(
            "| Longest run with a gap below 0.25 mm | 4.0 mm |  | at most 3 mm | goal missed |",
            report.markdown(vals),
        )

    def test_null_value_and_missing_voltage_case(self):
        vals = values(bare_pct=None)
        del vals["+5V F1 to J2"]
        checks = report.judge(vals)
        for label in ("Signals without facing ground", "+5V drop, F1 to J2"):
            r = next(c for c in checks if c["label"] == label)
            self.assertIsNone(r["value"])
            self.assertFalse(r["limit_met"])
        self.assertFalse(row("Signals without facing ground", vals)["goal_met"])
        text = report.markdown(vals)
        self.assertIn(
            "| Signals without facing ground | not measured | at most 5 % | at most 1.5 % | **not measured** |",
            text,
        )
        self.assertIn(
            "| +5V drop, F1 to J2 | not measured | at most 10 mV |  | **not measured** |",
            text,
        )
        self.assertIn("**11 of 13 limits met, 2 of 3 goals met.**", text)

    def test_limit_missed_is_over_the_limit(self):
        vals = values(plane_pct=80.0, top_y=1.0, ground_pieces=2)
        text = report.markdown(vals)
        self.assertIn(
            "| Largest piece of the ground plane | 80.0 % | at least 90 % |  | **over the limit** |",
            text,
        )
        self.assertIn(
            "| Topmost copper, y (antenna) | 1.0 mm | at least 3 mm |  | **over the limit** |",
            text,
        )
        self.assertIn(
            "| Separate pieces of ground | 2 | exactly 1 |  | **over the limit** |",
            text,
        )

    def test_change_same(self):
        check = row("Signals without facing ground", values())
        self.assertEqual(report.change(check, 5.0, 5.04), "same")
        self.assertEqual(report.change(check, 5.0, 5.0), "same")
        self.assertEqual(report.change(check, None, None), "same")

    def test_change_new_and_lost(self):
        check = row("Signals without facing ground", values())
        self.assertEqual(report.change(check, 4.0, None), "new")
        self.assertEqual(report.change(check, None, 4.0), "lost")

    def test_change_lower_is_better(self):
        check = row("Signals without facing ground", values())
        self.assertEqual(report.change(check, 3.0, 5.1), "-2.1 better")
        self.assertEqual(report.change(check, 5.1, 3.0), "+2.1 worse")
        tight = row("Longest run with a gap below 0.25 mm", values())
        self.assertEqual(report.change(tight, 1.0, 4.0), "-3.0 better")
        self.assertEqual(report.change(tight, 4.0, 1.0), "+3.0 worse")

    def test_change_higher_is_better(self):
        check = row("Largest piece of the ground plane", values())
        self.assertEqual(report.change(check, 95.0, 92.0), "+3.0 better")
        self.assertEqual(report.change(check, 92.0, 95.0), "-3.0 worse")
        top = row("Topmost copper, y (antenna)", values())
        self.assertEqual(report.change(top, 5.0, 2.0), "+3.0 better")
        self.assertEqual(report.change(top, 2.0, 5.0), "-3.0 worse")

    def test_change_ground_pieces_closer_to_one(self):
        check = row("Separate pieces of ground", values())
        self.assertEqual(report.change(check, 2, 1), "+1.0 worse")
        self.assertEqual(report.change(check, 1, 2), "-1.0 better")
        self.assertEqual(report.change(check, 3, 2), "+1.0 worse")
        self.assertEqual(report.change(check, 2, 3), "-1.0 better")

    def test_summary_without_base(self):
        text = report.markdown(values())
        lines = text.splitlines()
        self.assertEqual(lines[0], "### Layout score")
        self.assertEqual(lines[2], "**13 of 13 limits met, 3 of 3 goals met.**")
        self.assertNotIn("Against", text)
        self.assertIn("| Check | Now | Limit | Goal | Result |", text)
        self.assertNotIn("| Check | Now | Limit | Goal | Result | Change |", text)
        self.assertEqual(
            lines[-1],
            'Report only: it blocks nothing. ERC, DRC, netlist and panel checks are in the check "checks".',
        )
        self.assertIn("<details><summary>Board facts</summary>", text)

    def test_summary_with_base_same(self):
        vals = values()
        text = report.markdown(vals, vals, "HEAD")
        self.assertIn("**13 of 13 limits met, 3 of 3 goals met.** Against HEAD: no change.", text)
        self.assertIn("| Check | Now | Limit | Goal | Result | Change |", text)
        self.assertIn("| Board fact | Now | Base |", text)
        self.assertEqual(sum(line.endswith("| same |") for line in text.splitlines()), 14)

    def test_summary_with_better_and_worse(self):
        now = values(plane_pct=93.0, cut_mm=5.0)
        base = values(plane_pct=92.0, cut_mm=3.0)
        text = report.markdown(now, base, "main")
        self.assertIn("Against main: 1 better, 1 worse.", text)

    def test_where_line(self):
        bare = {f"N{i}": float(11 - i) for i in range(1, 7)}
        vals = values(
            cut_at=[12.0, 10.0],
            cut_nets=["A", "B"],
            tight_nets=["C", "D"],
            bare_mm=bare,
        )
        text = report.markdown(vals)
        where = next(line for line in text.splitlines() if line.startswith("Where:"))
        self.assertIn("cut at 12, 10 mm (A, B)", where)
        self.assertIn("tight run C and D", where)
        self.assertIn("N1 10.0 mm", where)
        self.assertIn("N5 6.0 mm", where)
        self.assertNotIn("N6", where)

    def test_where_line_empty_is_left_out(self):
        text = report.markdown(values())
        self.assertNotIn("Where:", text)

    def test_drops_ignores_other_cases_and_missing(self):
        text = "\n".join(
            [
                "VBUS J1 to F1 | F1.1 123.45 mV | R_eff 1.00 mOhm",
                "+5V panel plus LDO | J2.1+J2.2 5.42 mV U2.1 2.64 mV | R_eff 10.00 mOhm",
                "+3V3 U2 to U3 | U3.2 21.68 mV | R_eff 43.37 mOhm | loss 10.8 mW",
                "GND J2 to J1 | J1.A1+J1.A12 2.39 mV | R_eff 5.00 mOhm",
            ]
        )
        got = report.drops(text)
        self.assertEqual(set(got), {"GND J2 to J1", "+5V F1 to J2", "+3V3 U2 to U3"})
        self.assertAlmostEqual(got["GND J2 to J1"], 2.39)
        self.assertAlmostEqual(got["+3V3 U2 to U3"], 21.68)
        self.assertIsNone(got["+5V F1 to J2"])

    def test_drops_all_three(self):
        text = "\n".join(
            [
                "+5V F1 to J2 | J2.1+J2.2 6.07 mV | R_eff 10.00 mOhm",
                "+5V panel plus LDO | J2.1+J2.2 5.42 mV U2.1 2.64 mV | R_eff 10.00 mOhm",
                "+3V3 U2 to U3 | U3.2 21.68 mV | R_eff 43.37 mOhm",
                "GND J2 to J1 | J1.A1+J1.A12 2.39 mV | R_eff 5.00 mOhm",
            ]
        )
        got = report.drops(text)
        self.assertEqual(
            [round(got[k], 2) for k in ("GND J2 to J1", "+5V F1 to J2", "+3V3 U2 to U3")],
            [2.39, 6.07, 21.68],
        )

    def test_base_name(self):
        self.assertEqual(report.base_name("HEAD^1"), "main")
        self.assertEqual(report.base_name("origin/main"), "main")
        self.assertEqual(report.base_name("HEAD"), "HEAD")


if __name__ == "__main__":
    unittest.main()
