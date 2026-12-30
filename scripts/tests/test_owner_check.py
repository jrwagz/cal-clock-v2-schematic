# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Unit tests for owner_check.py owner and check rules."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import owner_check  # noqa: E402


def judge(*changes, locked_changed=False):
    return owner_check.judge(list(changes), locked_changed)


class OwnerRulesTests(unittest.TestCase):
    def test_kicad_file_in_any_folder_needs_owner(self):
        owner, _ = judge(
            ("calclock.kicad_pcb", 1, 0, False),
            ("sheets/power.kicad_sch", 1, 0, False),
            ("CalClock.kicad_sym", 1, 0, False),
            ("symbols/CalClock.kicad_sym", 1, 0, False),
        )
        self.assertEqual(owner, [
            "CalClock.kicad_sym",
            "calclock.kicad_pcb",
            "sheets/power.kicad_sch",
            "symbols/CalClock.kicad_sym",
        ])

    def test_owner_directories_need_owner(self):
        paths = [
            "CalClock.pretty/logo.png",
            "3dmodels/switch.step",
            "renders/calclock-front.png",
            ".github/workflows/checks.yml",
            ".claude/settings.json",
        ]
        owner, _ = judge(*((p, 1, 0, False) for p in paths))
        self.assertEqual(owner, sorted(paths))

    def test_listed_root_files_and_svgs_need_owner(self):
        paths = [
            "fp-lib-table",
            "sym-lib-table",
            "netlist-check.txt",
            "design-rules.txt",
            "BOM.md",
            "VERSION",
            ".mcp.json",
            "calclock.kibot.yaml",
            "scripts/release.py",
            "calclock-placement.pdf",
            "LICENSE.txt",
            "calclock-front.svg",
            "calclock-schematic.svg",
        ]
        owner, _ = judge(*((p, 1, 0, False) for p in paths))
        self.assertEqual(owner, sorted(paths))

    def test_locked_decisions_needs_owner(self):
        owner, _ = judge(locked_changed=True)
        self.assertEqual(owner, ["docs/design-decisions.md (locked decisions)"])
        owner, _ = judge(locked_changed=False)
        self.assertEqual(owner, [])

    def test_routine_paths_are_not_owner(self):
        paths = [
            "scripts/cost_report.py",
            "cost/pricing.yaml",
            "docs/cost-review.md",
            "README.md",
            "docs/calclock-x.svg",
        ]
        owner, _ = judge(*((p, 1, 0, False) for p in paths))
        self.assertEqual(owner, [])

    def test_known_violations_needs_owner_only_when_lines_added(self):
        owner, _ = judge(("known-violations.txt", 2, 0, False))
        self.assertEqual(owner, ["known-violations.txt"])
        owner, _ = judge(("known-violations.txt", 0, 2, False))
        self.assertEqual(owner, [])


class CheckRulesTests(unittest.TestCase):
    def test_existing_check_changed(self):
        for path in (
            "scripts/check.py",
            "scripts/panel_check.py",
            "scripts/break_board.py",
            "scripts/routing/netcheck.py",
            "scripts/owner_check.py",
            "scripts/pad_copper.py",
            "scripts/rule_check.py",
            "scripts/value_check.py",
            "scripts/constraints.py",
            "scripts/sexpr.py",
            "docs/placement-constraints.yaml",
            "scripts/order_check.py",
            "scripts/jlc_pads.json",
        ):
            with self.subTest(path=path):
                _, check = judge((path, 1, 0, False))
                self.assertIn(
                    f"{path}: an existing check changed. Is anything looser?",
                    check,
                )
        _, check = judge(("scripts/check.py", 10, 0, True))
        self.assertEqual(check, [])

    def test_order_check_is_treated_as_the_other_checks(self):
        # (added, deleted): a removed finding, a wider limit, a new comment. The script cannot tell which one
        # is harmless, so it asks each time, as for check.py.
        for added, deleted in ((0, 2), (1, 1), (1, 0)):
            for path in ("scripts/order_check.py", "scripts/jlc_pads.json"):
                with self.subTest(path=path, added=added, deleted=deleted):
                    owner, check = judge((path, added, deleted, False))
                    _, other = judge(("scripts/check.py", added, deleted, False))
                    self.assertEqual(owner, [])
                    self.assertEqual(check, [line.replace("scripts/check.py", path) for line in other])
                    self.assertEqual(len(check), 1)

    def test_test_lines_removed(self):
        _, check = judge(("scripts/tests/test_example.py", 0, 2, False))
        self.assertEqual(
            check,
            ["scripts/tests/test_example.py: test lines were removed. Is anything looser?"],
        )
        _, check = judge(("scripts/tests/test_new.py", 5, 0, True))
        self.assertEqual(check, [])
        _, check = judge(("scripts/tests/test_example.py", 5, 0, False))
        self.assertEqual(check, [])

    def test_agents_rules_changed(self):
        _, check = judge(("AGENTS.md", 1, 0, False))
        self.assertEqual(check, ["AGENTS.md: the rules changed. Is anything looser?"])
        _, check = judge(("AGENTS.md", 10, 0, True))
        self.assertEqual(check, [])

    def test_schematic_needs_root_svg(self):
        message = "A schematic changed, but no calclock-*.svg did."
        _, check = judge(("power.kicad_sch", 1, 0, False))
        self.assertIn(message, check)
        _, check = judge(
            ("power.kicad_sch", 1, 0, False),
            ("calclock-front.svg", 1, 0, False),
        )
        self.assertNotIn(message, check)
        _, check = judge(
            ("power.kicad_sch", 1, 0, False),
            ("docs/calclock-front.svg", 1, 0, False),
        )
        self.assertIn(message, check)

    def test_board_needs_render(self):
        message = "The board changed, but nothing in renders/ did."
        _, check = judge(("calclock.kicad_pcb", 1, 0, False))
        self.assertIn(message, check)
        _, check = judge(
            ("calclock.kicad_pcb", 1, 0, False),
            ("renders/calclock-front.png", 1, 0, False),
        )
        self.assertNotIn(message, check)

    def test_design_needs_version(self):
        message = "The design changed, but VERSION did not."
        for path in ("power.kicad_sch", "calclock.kicad_pcb"):
            with self.subTest(path=path):
                _, check = judge((path, 1, 0, False))
                self.assertIn(message, check)
                _, check = judge(
                    (path, 1, 0, False),
                    ("VERSION", 1, 0, False),
                )
                self.assertNotIn(message, check)


class LockedTests(unittest.TestCase):
    def test_keeps_subheadings_inside(self):
        text = "## Locked decisions\nA\n### Detail\nB\n"
        self.assertEqual(owner_check.locked(text), text)

    def test_stops_at_next_second_level_heading(self):
        text = "before\n## Locked decisions\nA\n### Detail\nB\n## Assumptions\nC\n"
        self.assertEqual(
            owner_check.locked(text),
            "## Locked decisions\nA\n### Detail\nB\n",
        )

    def test_without_heading_is_empty(self):
        text = "## Other\nA\n### Locked decisions\nB\n"
        self.assertEqual(owner_check.locked(text), "")


if __name__ == "__main__":
    unittest.main()
