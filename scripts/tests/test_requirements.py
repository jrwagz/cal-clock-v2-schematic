# SPDX-License-Identifier: CERN-OHL-P-2.0
"""cost/requirements.yaml agrees with BOM.md and keeps its form. Needs PyYAML only."""

import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CHANGE = {"none", "value", "firmware", "layout", "schematic"}
LEVEL = {"hard", "wish"}
BASIS = {"datasheet", "decision", "standard", "calculated", "assumed"}
CHECKED = {"datasheet", "listing", "fitted before"}


def bom_parts():
    """{ref: LCSC number} of every row of the parts table."""
    parts = {}
    for refs, lcsc in re.findall(r"^\| \d+[^|]*\| ([^|]+) \|[^|]*\|[^|]*\| (C\d+) \|", (ROOT / "BOM.md").read_text(), re.M):
        parts |= dict.fromkeys((r.strip() for r in refs.split(",")), lcsc)
    return parts


class Requirements(unittest.TestCase):
    data = yaml.safe_load((ROOT / "cost" / "requirements.yaml").read_text())
    lines = data["lines"]
    build = data["build"]

    def test_matches_bom(self):
        pairs = [(ref, line["part"]) for line in self.lines for ref in line["refs"]]
        self.assertEqual(len(pairs), len(dict(pairs)), "a reference is in two lines")
        self.assertEqual(dict(pairs), bom_parts())

    def test_build(self):
        self.assertGreaterEqual(self.build["boards"], 1)
        self.assertIn(self.build["basis"], BASIS)
        self.assertTrue(self.build["source"])

    def test_every_chip_says_why_it_is_separate(self):
        for line in self.lines:
            with self.subTest(line["id"]):
                answers = line.get("combine", {})
                chips = {r for r in line["refs"] if r.startswith("U")}
                self.assertEqual(set(answers), chips, "Can another chip do the job of this one? Answer under combine, before layout.")
                self.assertTrue(all(answers.values()), "an empty answer under combine")

    def test_form(self):
        ids = [line["id"] for line in self.lines]
        self.assertEqual(len(ids), len(set(ids)))
        for line in self.lines:
            with self.subTest(line["id"]):
                for need in line["needs"]:
                    self.assertIn(need["level"], LEVEL)
                    self.assertIn(need["basis"], BASIS)
                    self.assertTrue(need["source"] and need["why"])
                wishes = {n["what"] for n in line["needs"] if n["level"] == "wish"}
                for sub in line["substitutes"]:
                    self.assertIn(sub["change"], CHANGE)
                    self.assertIn(sub["checked"], CHECKED)
                    self.assertNotEqual(sub["part"], line["part"])
                    self.assertLessEqual(set(sub["misses"]), wishes)
                    if "approved" in sub:
                        self.assertIsInstance(sub["approved"], str)
                        self.assertTrue(sub["approved"])
                        self.assertNotEqual(sub["change"], "none")
                if not line["substitutes"]:
                    self.assertTrue(line["only_source"])


if __name__ == "__main__":
    unittest.main()
