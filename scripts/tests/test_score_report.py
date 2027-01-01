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
        "edge_mm": 15.0,
        "cap_gnd_mm": 0.3,
        "cap_gnd_vias": 5,
        "cap_way": 1.0,
        "usb_bare_mm": 0.5,
        "usb_vias": 0,
        "clk_bare_mm": 0.5,
        "clk_vias": 0,
        "GND J2 to J1": 2.0,
        "VBUS J1 to F1 at 2.5 A": 3.45,
        "+5V F1 to J2": 5.0,
        "+3V3 U2 to U3": 20.0,
        "top_y": 4.0,
        "noise_pct": 3.5,
        "noise_fast_pct": 13.0,
        "noise_clock_fast_pct": 2.4,
        "noise_latch_fast_pct": 5.3,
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


# Every check written out by hand, independent of report.CHECKS:
# (label, value key, limit, goal, unit).
TABLE = (
    ("Signals without facing ground", "bare_pct", ("at most", 5), ("at most", 1.5), "%"),
    ("Longest cut in the ground", "cut_mm", ("at most", 15), ("at most", 7), "mm"),
    ("Longest run with a gap below 0.25 mm", "tight_mm", None, ("at most", 3), "mm"),
    ("Largest piece of the ground plane", "plane_pct", ("at least", 90), None, "%"),
    ("Separate pieces of ground", "ground_pieces", ("exactly", 1), None, ""),
    ("Ground under the radio module", "module_pct", ("at least", 90), None, "%"),
    ("Longest board edge without a ground via", "edge_mm", None, ("at most", 20), "mm"),
    ("Farthest ground via from a supply capacitor or its chip", "cap_gnd_mm", ("at most", 1), None, "mm"),
    ("Fewest joined ground vias at C2, C9, D1, U4 and U5", "cap_gnd_vias", ("at least", 2), None, ""),
    ("Longest way from a supply capacitor to its pin", "cap_way", ("at most", 2.5), None, "times straight"),
    ("USB without facing ground", "usb_bare_mm", ("at most", 2), None, "mm"),
    ("USB vias", "usb_vias", ("at most", 0), None, ""),
    ("Panel clock without facing ground", "clk_bare_mm", ("at most", 2), None, "mm"),
    ("Panel clock vias", "clk_vias", ("at most", 1), None, ""),
    ("Ground drop, J2 to J1", "GND J2 to J1", ("at most", 10), None, "mV"),
    ("Input drop, J1 to F1 at 2.5 A", "VBUS J1 to F1 at 2.5 A", ("at most", 11.5), None, "mV"),
    ("+5V drop, F1 to J2", "+5V F1 to J2", ("at most", 10), None, "mV"),
    ("+3V3 drop, U2 to U3", "+3V3 U2 to U3", ("at most", 35), None, "mV"),
    ("Topmost copper, y (antenna)", "top_y", ("at least", 3), None, "mm"),
    ("Worst crosstalk, typical edges", "noise_pct", ("at most", 100), None, "%"),
    ("Worst crosstalk, fast edges", "noise_fast_pct", None, ("at most", 60), "%"),
    ("Panel clock crosstalk, fast edges", "noise_clock_fast_pct", ("at most", 100), None, "%"),
    ("Latch crosstalk, fast edges", "noise_latch_fast_pct", ("at most", 100), None, "%"),
)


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

    def test_judge_has_all_checks(self):
        checks = report.judge(values())
        self.assertEqual(len(checks), 23)
        self.assertEqual(sum(c["limit"] is not None for c in checks), 20)
        self.assertEqual(sum(c["goal"] is not None for c in checks), 5)
        for check in checks:
            self.assertEqual(
                set(check),
                {"label", "value", "limit", "goal", "unit", "limit_met", "goal_met"},
            )

    def test_every_limit_goal_and_table_cell(self):
        checks = report.judge(values())
        self.assertEqual(len(TABLE), 23)
        self.assertEqual([c["label"] for c in checks], [row[0] for row in TABLE])
        text = report.markdown(values())
        lines = text.splitlines()
        for label, key, limit, goal, unit in TABLE:
            with self.subTest(label=label):
                check = row(label, values())
                self.assertEqual(check["limit"], limit[1] if limit else None)
                self.assertEqual(check["goal"], goal[1] if goal else None)
                self.assertEqual(check["unit"], unit)
                for field, rule in (("limit_met", limit), ("goal_met", goal)):
                    if rule is None:
                        self.assertIsNone(check[field])
                        continue
                    kind, bound = rule
                    self.assertTrue(row(label, values(**{key: bound}))[field])
                    if kind in ("at most", "at least"):
                        past = bound + 0.01 if kind == "at most" else bound - 0.01
                        self.assertFalse(row(label, values(**{key: past}))[field])
                    elif kind == "exactly":
                        for past in (bound - 0.01, bound + 0.01):
                            self.assertFalse(row(label, values(**{key: past}))[field])
                    else:
                        self.fail(f"unknown limit kind: {kind}")
                line = next(l for l in lines if l.startswith(f"| {label} |"))
                cells = [c.strip() for c in line.split("|")[1:-1]]
                expected = [
                    "" if rule is None else f"{rule[0]} {rule[1]:g}" + (f" {unit}" if unit else "")
                    for rule in (limit, goal)
                ]
                self.assertEqual(cells[2], expected[0])
                self.assertEqual(cells[3], expected[1])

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
        self.assertIn("**20 of 20 limits met, 4 of 5 goals met.**", text)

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
        self.assertIn("**18 of 20 limits met, 4 of 5 goals met.**", text)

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
        self.assertEqual(report.change(check, 5.06, 5.04), "+0.1 worse")
        self.assertEqual(report.change(check, 5.04, 5.06), "-0.1 better")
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
        self.assertEqual(report.change(check, 1, 0), "+1.0 better")
        self.assertEqual(report.change(check, 0, 1), "-1.0 worse")

    def test_summary_without_base(self):
        text = report.markdown(values())
        lines = text.splitlines()
        self.assertEqual(lines[0], "### Layout score")
        self.assertEqual(lines[2], "**20 of 20 limits met, 5 of 5 goals met.**")
        self.assertNotIn("Against", text)
        self.assertIn("| Check | Now | Limit | Goal | Result |", text)
        self.assertNotIn("| Check | Now | Limit | Goal | Result | Change |", text)
        self.assertEqual(
            lines[-1],
            "The limits for ground and vias, the keys in gate.BLOCKING, now fail in check.py. "
            'Everything else is still report only. ERC, DRC, netlist and panel checks are in the check "checks".',
        )
        self.assertTrue(text.endswith("\n"))
        self.assertIn("<details><summary>Board facts</summary>", text)

    def test_summary_with_base_same(self):
        vals = values()
        text = report.markdown(vals, vals, "HEAD")
        self.assertIn("**20 of 20 limits met, 5 of 5 goals met.** Against HEAD: no change.", text)
        self.assertIn("| Check | Now | Limit | Goal | Result | Change |", text)
        self.assertIn("| Board fact | Now | Base |", text)
        self.assertEqual(sum(line.endswith("| same |") for line in text.splitlines()), 23)

    def test_summary_with_better_and_worse(self):
        now = values(plane_pct=93.0, cut_mm=5.0)
        base = values(plane_pct=92.0, cut_mm=3.0)
        text = report.markdown(now, base, "main")
        self.assertIn("Against main: 1 better, 1 worse.", text)

    def test_summary_counts_each_change_alone(self):
        cases = (
            ("1 better.", values(cut_mm=4.0), values(cut_mm=5.0)),
            ("1 worse.", values(cut_mm=6.0), values(cut_mm=5.0)),
            ("1 lost.", values(cut_mm=None), values(cut_mm=5.0)),
            ("1 new.", values(cut_mm=5.0), values(cut_mm=None)),
        )
        for expected, now, base in cases:
            with self.subTest(expected=expected):
                text = report.markdown(now, base, "main")
                self.assertIn(f"Against main: {expected}", text)
                self.assertNotIn("no change.", text)

    def test_summary_counts_all_changes_together(self):
        now = values(cut_mm=4.0, plane_pct=92.0, module_pct=None, usb_bare_mm=1.0)
        base = values(cut_mm=5.0, plane_pct=93.0, module_pct=93.0, usb_bare_mm=None)
        text = report.markdown(now, base, "main")
        self.assertIn("Against main: 1 better, 1 worse, 1 lost, 1 new.", text)
        self.assertNotIn("no change.", text)

    def test_board_facts_text(self):
        text = report.markdown(values())
        for line in (
            "| Signal length | 1416 mm |",
            "| Track on the back without ground | 12.3 mm |",
            "| Vias | 297 |",
            "| Board size | 75.5 x 75.5 mm |",
        ):
            self.assertIn(line, text)
        text = report.markdown(values(logo_mm=None))
        self.assertIn("| Logo space | none |", text)

    def test_board_facts_part_names(self):
        text = report.markdown(values(name_far=["C2", 2.8], names_off=["U3", "U4"]))
        self.assertIn("| Farthest part name | C2, 2.8 mm |", text)
        self.assertIn("| Part names off the board | U3, U4 |", text)
        text = report.markdown(values(name_far=["C2", 2.8], names_off=[]))
        self.assertIn("| Part names off the board | none |", text)
        for vals in (values(), values(name_far=None, names_off=None)):
            text = report.markdown(vals)
            self.assertIn("| Farthest part name | not measured |", text)
            self.assertIn("| Part names off the board | not measured |", text)

    def test_board_facts_caps_turned(self):
        text = report.markdown(values(caps_turned=["C10", "C12"]))
        self.assertIn(
            "| Supply capacitors with their own pad in the way | C10, C12 |", text
        )
        text = report.markdown(values(caps_turned=[]))
        self.assertIn("| Supply capacitors with their own pad in the way | none |", text)
        for vals in (values(), values(caps_turned=None)):
            text = report.markdown(vals)
            self.assertIn(
                "| Supply capacitors with their own pad in the way | not measured |",
                text,
            )

    def test_caps_turned_does_not_change_rank_or_result(self):
        plain = values()
        extra = values(caps_turned=["C10", "C12"])
        self.assertEqual(report.rank(extra), report.rank(plain))
        self.assertEqual(report.judge(extra), report.judge(plain))
        self.assertEqual(
            report.markdown(extra).splitlines()[2],
            report.markdown(plain).splitlines()[2],
        )
        self.assertEqual(
            report.markdown(extra, extra, "main").splitlines()[2],
            report.markdown(plain, plain, "main").splitlines()[2],
        )

    def test_cap_paths_table_without_base(self):
        cap_paths = {
            "C3": 8.7,
            "C4": 5.6,
            "C5": 6.2,
            "C7": 2.6,
            "C8": 14.6,
            "C9": 13.6,
            "C10": 5.1,
            "C12": 1.7,
        }
        text = report.markdown(values(cap_paths=cap_paths))
        self.assertIn(
            "<details><summary>Copper from each supply capacitor to its pin</summary>",
            text,
        )
        self.assertIn("| Capacitor | Pin | Path |", text)
        self.assertNotIn("Base path", text)
        self.assertIn("| C9 | U4.20 | 13.6 mm |", text)
        self.assertIn("| C12 | D2.1 | 1.7 mm |", text)
        self.assertIn(
            "Shortest way through copper, a via counts with the board's thickness. Information only: no limit.",
            text,
        )

    def test_cap_paths_table_with_base(self):
        now_paths = {"C9": 13.6, "C12": None}
        base_paths = {"C9": 14.1, "C12": 1.7}
        text = report.markdown(
            values(cap_paths=now_paths), values(cap_paths=base_paths), "main"
        )
        self.assertIn("| Capacitor | Pin | Path | Base path |", text)
        self.assertIn("| C9 | U4.20 | 13.6 mm | 14.1 mm |", text)
        self.assertIn("| C12 | D2.1 | not measured | 1.7 mm |", text)
        self.assertIn("| C3 | U2.1 | not measured | not measured |", text)

    def test_cap_paths_table_none(self):
        text = report.markdown(values(cap_paths=None))
        self.assertIn("| C9 | U4.20 | not measured |", text)
        text = report.markdown(values(cap_paths={"C9": None}))
        self.assertIn("| C9 | U4.20 | not measured |", text)

    def test_cap_paths_table_base_without_key(self):
        text = report.markdown(
            values(cap_paths={"C9": 13.6}), values(), "main"
        )
        self.assertIn("| Capacitor | Pin | Path | Base path |", text)
        self.assertIn("| C9 | U4.20 | 13.6 mm | not measured |", text)

    def test_cap_paths_table_omitted_without_key(self):
        text = report.markdown(values())
        self.assertNotIn("Copper from each supply capacitor to its pin", text)

    def test_distances_table(self):
        distances = [
            {
                "label": "Row A",
                "value": 1.5,
                "where": "NET",
                "guide": ("at most", 2.4),
                "unit": "mm",
            },
            {
                "label": "Row B",
                "value": 3.0,
                "where": "P1",
                "guide": ("at most", 2.4),
                "unit": "mm",
            },
            {
                "label": "Row C",
                "value": None,
                "where": "",
                "guide": ("exactly", 1),
                "unit": "",
            },
        ]
        text = report.markdown(
            values(cap_paths={"C9": 13.6}, distances=distances)
        )
        block = "\n".join(
            [
                "<details><summary>Distances from design checklists</summary>",
                "",
                "| Check | Now | Guide | Result | Where |",
                "|---|---|---|---|---|",
                "| Row A | 1.5 mm | at most 2.4 mm | ok | NET |",
                "| Row B | 3.0 mm | at most 2.4 mm | look | P1 |",
                "| Row C | not measured | exactly 1 | **not measured** |  |",
                "",
                "The guides are our own. Information only: nothing fails.",
                "",
                "</details>",
            ]
        )
        self.assertIn(block, text)
        self.assertLess(
            text.index("Copper from each supply capacitor to its pin"),
            text.index("Distances from design checklists"),
        )

    def test_distances_table_omitted_without_key(self):
        text = report.markdown(values())
        self.assertNotIn("Distances from design checklists", text)
        self.assertNotIn("The guides are our own", text)

    def test_distances_do_not_change_rank_or_summary(self):
        distances = [
            {
                "label": "Row A",
                "value": 99.0,
                "where": "NET",
                "guide": ("at most", 0),
                "unit": "mm",
            }
        ]
        plain = values()
        extra = values(distances=distances)
        self.assertEqual(report.rank(extra), report.rank(plain))
        self.assertEqual(report.judge(extra), report.judge(plain))
        self.assertEqual(
            report.markdown(extra).splitlines()[2],
            report.markdown(plain).splitlines()[2],
        )
        self.assertEqual(
            report.markdown(extra, extra, "main").splitlines()[2],
            report.markdown(plain, plain, "main").splitlines()[2],
        )

    def test_part_facts_do_not_change_rank_or_summary(self):
        plain = values()
        extra = values(
            name_far=["C2", 2.8],
            names_off=["U3"],
            cap_paths={"C9": 13.6, "C12": None},
        )
        self.assertEqual(report.rank(extra), report.rank(plain))
        self.assertEqual(report.judge(extra), report.judge(plain))
        self.assertEqual(
            report.markdown(extra).splitlines()[2],
            report.markdown(plain).splitlines()[2],
        )
        self.assertEqual(
            report.markdown(extra, extra, "main").splitlines()[2],
            report.markdown(plain, plain, "main").splitlines()[2],
        )

    def test_where_line(self):
        bare = {f"N{i}": float(11 - i) for i in range(1, 7)}
        vals = values(
            cut_at=[12.0, 10.0],
            cut_nets=["A", "B"],
            tight_nets=["C", "D"],
            edge_at=[23.2, 78.0],
            cap_gnd_at="J1.A12",
            cap_gnd_vias_at="C2.2",
            cap_way_at="C12 to D2.1",
            bare_mm=bare,
        )
        text = report.markdown(vals)
        where = next(line for line in text.splitlines() if line.startswith("Where:"))
        self.assertIn("cut at 12, 10 mm (A, B)", where)
        self.assertIn("tight run C and D", where)
        self.assertIn("edge without a via ends at 23.2, 78 mm", where)
        self.assertIn("farthest ground via at J1.A12", where)
        self.assertIn("fewest ground vias at C2.2", where)
        lost = report.markdown(values(cap_gnd_mm=None, cap_gnd_at="C2.2 has no joined ground via"))
        self.assertIn("Where: C2.2 has no joined ground via", lost)
        self.assertIn("supply capacitor: C12 to D2.1", where)
        self.assertIn("N1 10.0 mm", where)
        self.assertIn("N5 6.0 mm", where)
        self.assertNotIn("N6", where)

    def test_where_line_empty_is_left_out(self):
        text = report.markdown(values())
        self.assertNotIn("Where:", text)

    def test_input_drop_uses_the_panel_current(self):
        key = "VBUS J1 to F1 at 2.5 A"
        got = report.drops(f"{key} | F1.1 11.90 mV\nVBUS J1 to F1 | F1.1 12.14 mV")
        self.assertEqual(got[key], 11.90)
        self.assertFalse(report.rank(values(**{key: got[key]}))["valid"])
        self.assertFalse(report.rank(values(**{key: 11.51}))["valid"])
        self.assertTrue(report.rank(values(**{key: 11.50}))["valid"])

    def test_drops_ignores_other_cases_and_missing(self):
        text = "\n".join(
            [
                "VBUS J1 to F1 | F1.1 123.45 mV | R_eff 1.00 mOhm",
                "+5V panel plus LDO | J2.3+J2.4 5.42 mV U2.1 2.64 mV | R_eff 10.00 mOhm",
                "+3V3 U2 to U3 | U3.2 21.68 mV | R_eff 43.37 mOhm | loss 10.8 mW",
                "GND J2 to J1 | J1.A1+J1.A12 2.39 mV | R_eff 5.00 mOhm",
            ]
        )
        got = report.drops(text)
        self.assertEqual(set(got), {"GND J2 to J1", "VBUS J1 to F1 at 2.5 A", "+5V F1 to J2", "+3V3 U2 to U3"})
        self.assertAlmostEqual(got["GND J2 to J1"], 2.39)
        self.assertAlmostEqual(got["+3V3 U2 to U3"], 21.68)
        self.assertIsNone(got["+5V F1 to J2"])
        self.assertIsNone(got["VBUS J1 to F1 at 2.5 A"])

    def test_drops_all_three(self):
        text = "\n".join(
            [
                "+5V F1 to J2 | J2.3+J2.4 6.07 mV | R_eff 10.00 mOhm",
                "+5V panel plus LDO | J2.3+J2.4 5.42 mV U2.1 2.64 mV | R_eff 10.00 mOhm",
                "+3V3 U2 to U3 | U3.2 21.68 mV | R_eff 43.37 mOhm",
                "GND J2 to J1 | J1.A1+J1.A12 2.39 mV | R_eff 5.00 mOhm",
            ]
        )
        got = report.drops(text)
        self.assertEqual(
            [round(got[k], 2) for k in ("GND J2 to J1", "+5V F1 to J2", "+3V3 U2 to U3")],
            [2.39, 6.07, 21.68],
        )

    def test_drops_takes_first_number_before_first_mv(self):
        text = "+5V F1 to J2 | J2.3 6.07 mV J2.4 7.11 mV | R_eff 2.43 mOhm"
        self.assertAlmostEqual(report.drops(text)["+5V F1 to J2"], 6.07)

    def _fake_crosstalk(self, calls):
        def fake(geometry):
            calls.append(geometry)
            x = geometry["id"]
            return {
                "noise_pct": x,
                "noise_fast_pct": x + 10,
                "noise_at": {"net": "R1_MCU", "place": "in", "event": "none", "neighbour": "HUB_C_MCU"},
                "noise_fast_at": {"net": "R1_MCU", "place": "in", "event": "none", "neighbour": "HUB_C_MCU"},
                "noise_error": None,
                "noise_groups": {
                    "panel clock": {"nominal": x + 0.1, "fast": x + 0.2},
                    "latch": {"nominal": x + 0.3, "fast": x + 0.4},
                },
            }

        return fake

    def test_add_noise_with_different_base_geometry(self):
        calls, now, base = [], {}, {}
        report.add_noise(now, {"id": 1}, base, {"id": 2}, self._fake_crosstalk(calls))
        self.assertEqual(len(calls), 2)
        self.assertEqual(now["noise_pct"], 1)
        self.assertEqual(base["noise_pct"], 2)
        self.assertEqual(now["noise_clock_fast_pct"], 1.2)
        self.assertEqual(now["noise_latch_fast_pct"], 1.4)
        self.assertEqual(base["noise_clock_fast_pct"], 2.2)
        self.assertEqual(base["noise_latch_fast_pct"], 2.4)
        self.assertNotEqual(
            now["noise_groups"]["panel clock"]["nominal"],
            now["noise_groups"]["panel clock"]["fast"],
        )

    def test_add_noise_with_same_geometry_calls_once(self):
        calls, now, base = [], {}, {}
        report.add_noise(now, {"id": 1}, base, {"id": 1}, self._fake_crosstalk(calls))
        self.assertEqual(len(calls), 1)
        for values_ in (now, base):
            self.assertEqual(values_["noise_pct"], 1)
            self.assertEqual(values_["noise_fast_pct"], 11)
            self.assertEqual(values_["noise_clock_fast_pct"], 1.2)
            self.assertEqual(values_["noise_latch_fast_pct"], 1.4)
            self.assertEqual(values_["noise_groups"]["panel clock"], {"nominal": 1.1, "fast": 1.2})
            self.assertEqual(values_["noise_groups"]["latch"], {"nominal": 1.3, "fast": 1.4})

    def test_add_noise_without_base_calls_once(self):
        calls, now = [], {}
        report.add_noise(now, {"id": 1}, None, None, self._fake_crosstalk(calls))
        self.assertEqual(len(calls), 1)
        self.assertEqual(now["noise_pct"], 1)
        self.assertEqual(now["noise_clock_fast_pct"], 1.2)
        self.assertEqual(now["noise_latch_fast_pct"], 1.4)

    def test_change_noise_step(self):
        for label in (
            "Worst crosstalk, typical edges",
            "Worst crosstalk, fast edges",
            "Panel clock crosstalk, fast edges",
            "Latch crosstalk, fast edges",
        ):
            with self.subTest(label=label):
                check = row(label, values())
                self.assertEqual(report.change(check, 13.0, 13.9), "same")
                self.assertEqual(report.change(check, 1.3, 2.3), "-1.0 better")
                self.assertEqual(report.change(check, 2.3, 1.3), "+1.0 worse")
                self.assertEqual(report.change(check, 1.3, 2.2), "same")
                self.assertEqual(report.change(check, 13.0, 14.0), "-1.0 better")
                self.assertEqual(report.change(check, 14.0, 13.0), "+1.0 worse")
                self.assertEqual(report.change(check, 13.0, 14.1), "-1.1 better")

    def test_change_other_check_still_one_tenth(self):
        check = row("Signals without facing ground", values())
        self.assertEqual(report.change(check, 5.06, 5.04), "+0.1 worse")
        self.assertEqual(report.change(check, 5.04, 5.06), "-0.1 better")

    def test_where_line_crosstalk_places(self):
        at = {"net": "R1_MCU", "place": "in", "event": "none", "neighbour": "HUB_C_MCU"}
        text = report.markdown(values(noise_fast_at=at))
        self.assertIn("crosstalk on R1_MCU, most from HUB_C_MCU (before the buffers)", text)
        text = report.markdown(values(noise_fast_at=dict(at, place="out")))
        self.assertIn("crosstalk on R1_MCU, most from HUB_C_MCU (at the panel)", text)

    def test_markdown_crosstalk_errors(self):
        now = values(
            noise_error="two nets touch",
            noise_pct=None,
            noise_fast_pct=None,
            noise_clock_fast_pct=None,
            noise_latch_fast_pct=None,
        )
        text = report.markdown(now)
        self.assertIn("Crosstalk not calculated: two nets touch", text)
        self.assertIn("| Worst crosstalk, typical edges | not measured |", text)
        base = values(noise_error="no ground via")
        text = report.markdown(now, base, "main")
        self.assertIn("Crosstalk not calculated: two nets touch", text)
        self.assertIn("Crosstalk of main not calculated: no ground via", text)

    def test_markdown_crosstalk_group_table(self):
        groups = {
            "panel clock": {"nominal": 0.53, "fast": 2.36},
            "latch": {"nominal": 1.77, "fast": 5.29},
        }
        text = report.markdown(values(noise_groups=groups))
        self.assertIn("| Signal group | Typical | Fast |", text)
        self.assertIn("| panel clock | 0.5 % | 2.4 % |", text)
        self.assertIn("| latch | 1.8 % | 5.3 % |", text)
        self.assertNotIn("Base typical", text)
        self.assertIn(
            "In % of the noise that the input tolerates. Calculated, not measured: see scripts/score/noise.md.",
            text,
        )
        base_groups = {
            "panel clock": {"nominal": 0.6, "fast": 2.5},
            "latch": {"nominal": 1.9, "fast": 5.4},
        }
        text = report.markdown(values(noise_groups=groups), values(noise_groups=base_groups), "main")
        self.assertIn("| Signal group | Typical | Fast | Base typical | Base fast |", text)
        self.assertIn("| panel clock | 0.5 % | 2.4 % | 0.6 % | 2.5 % |", text)
        self.assertIn("| latch | 1.8 % | 5.3 % | 1.9 % | 5.4 % |", text)

    def test_markdown_crosstalk_group_null_cell(self):
        groups = {
            "panel clock": {"nominal": None, "fast": 2.36},
            "latch": {"nominal": 1.77, "fast": None},
        }
        text = report.markdown(values(noise_groups=groups))
        self.assertIn("| panel clock | not measured | 2.4 % |", text)
        self.assertIn("| latch | 1.8 % | not measured |", text)

    def test_markdown_crosstalk_groups_omitted_without_key(self):
        text = report.markdown(values())
        self.assertNotIn("Crosstalk by signal group", text)

    def test_markdown_crosstalk_groups_base_without_key(self):
        groups = {"panel clock": {"nominal": 0.53, "fast": 2.36}}
        base = values()
        self.assertNotIn("noise_groups", base)
        text = report.markdown(values(noise_groups=groups), base, "main")
        self.assertIn("| Signal group | Typical | Fast | Base typical | Base fast |", text)
        self.assertIn("| panel clock | 0.5 % | 2.4 % | not measured | not measured |", text)

    def test_rank_baseline(self):
        got = report.rank(values())
        self.assertEqual(
            got,
            {"valid": True, "goals_met": 5, "limits_used_pct": 30, "board_cm2": 57.0},
        )
        self.assertEqual(set(got), {"valid", "goals_met", "limits_used_pct", "board_cm2"})

    def test_rank_each_measured_limit_counts(self):
        cases = (
            ("bare_pct", 2.0, 31),
            ("cut_mm", 6.0, 31),
            ("plane_pct", 92.0, 31),
            ("module_pct", 92.0, 31),
            ("cap_gnd_mm", 0.5, 31),
            ("cap_way", 2.0, 33),
            ("usb_bare_mm", 1.0, 32),
            ("clk_bare_mm", 1.0, 32),
            ("clk_vias", 1, 36),
            ("GND J2 to J1", 4.0, 31),
            ("VBUS J1 to F1 at 2.5 A", 4.60, 31),
            ("+5V F1 to J2", 6.0, 31),
            ("+3V3 U2 to U3", 27.5, 31),
            ("noise_pct", 13.5, 31),
            ("noise_clock_fast_pct", 12.4, 31),
            ("noise_latch_fast_pct", 15.3, 31),
        )
        for key, value, expected in cases:
            with self.subTest(key=key):
                got = report.rank(values(**{key: value}))
                self.assertTrue(got["valid"])
                self.assertEqual(got["limits_used_pct"], expected)

    def test_rank_pass_or_fail_limits(self):
        for key, value in (("usb_vias", 1), ("ground_pieces", 2), ("cap_gnd_vias", 1), ("top_y", 2.0)):
            with self.subTest(key=key):
                got = report.rank(values(**{key: value}))
                self.assertFalse(got["valid"])
                self.assertEqual(got["limits_used_pct"], 30)
        self.assertEqual(report.rank(values(top_y=9.0)), report.rank(values()))

    def test_rank_missed_limit_and_on_limit(self):
        missed = report.rank(values(plane_pct=85.0))
        self.assertFalse(missed["valid"])
        self.assertEqual(missed["goals_met"], 5)
        self.assertEqual(missed["limits_used_pct"], 35)
        exact = report.rank(values(plane_pct=90.0))
        self.assertTrue(exact["valid"])
        self.assertEqual(exact["goals_met"], 5)
        self.assertEqual(exact["limits_used_pct"], 32)

    def test_rank_missed_goal(self):
        got = report.rank(values(tight_mm=4.0))
        self.assertEqual(
            got,
            {"valid": True, "goals_met": 4, "limits_used_pct": 30, "board_cm2": 57.0},
        )
        got = report.rank(values(bare_pct=3.0))
        self.assertEqual(
            got,
            {"valid": True, "goals_met": 4, "limits_used_pct": 33, "board_cm2": 57.0},
        )

    def test_rank_missing_value(self):
        vals = values()
        del vals["bare_pct"]
        self.assertEqual(
            report.rank(vals),
            {"valid": False, "goals_met": 4, "limits_used_pct": None, "board_cm2": 57.0},
        )
        self.assertEqual(report.rank(values(bare_pct=None)), report.rank(vals))
        vals = values()
        del vals["usb_vias"]
        self.assertEqual(
            report.rank(vals),
            {"valid": False, "goals_met": 5, "limits_used_pct": 30, "board_cm2": 57.0},
        )
        self.assertEqual(
            report.rank({}),
            {"valid": False, "goals_met": 0, "limits_used_pct": None, "board_cm2": None},
        )

    def test_rank_missing_at_least_value(self):
        expected = {
            "valid": False,
            "goals_met": 5,
            "limits_used_pct": None,
            "board_cm2": 57.0,
        }
        for key in ("plane_pct", "module_pct"):
            with self.subTest(key=key):
                vals = values()
                del vals[key]
                self.assertEqual(report.rank(vals), expected)
                self.assertEqual(report.rank(values(**{key: None})), expected)

    def test_rank_board_not_square(self):
        self.assertEqual(
            report.rank(values(board_mm=[80.0, 60.7])),
            {"valid": True, "goals_met": 5, "limits_used_pct": 30, "board_cm2": 48.6},
        )

    def test_rank_missing_board_size(self):
        vals = values()
        del vals["board_mm"]
        expected = {"valid": True, "goals_met": 5, "limits_used_pct": 30, "board_cm2": None}
        self.assertEqual(report.rank(vals), expected)
        self.assertEqual(report.rank(values(board_mm=None)), expected)

    def test_base_name(self):
        self.assertEqual(report.base_name("HEAD^1"), "main")
        self.assertEqual(report.base_name("origin/main"), "main")
        self.assertEqual(report.base_name("HEAD"), "HEAD")


if __name__ == "__main__":
    unittest.main()
