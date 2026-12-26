# SPDX-License-Identifier: CERN-OHL-P-2.0
"""The BOOT and RESET holes for the case, as written in the documents, must be over the buttons. No KiCad needed."""

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from sexpr import kids, props, sexpr  # noqa: E402

PANEL = 40  # the panel's corner on the KiCad sheet, mm
TOLERANCE = 0.1  # mm; the documents round to 0.05
HOLES = (("BOOT", "SW2"), ("RESET", "SW3"))
PLACES = (
    ("panel-verification.md", r"hole for {0}, centred on {1} \| \(([\d.]+), ([\d.]+)\)"),
    ("layout-notes.md", r"over {0} \({1}\), centred at\s+\*\*\(([\d.]+), ([\d.]+)\)"),
)


def problems(at, docs):
    """at: {reference: (x, y)} on the panel. docs: {file: text}."""
    out = []
    for file, pattern in PLACES:
        for name, ref in HOLES:
            hole = re.search(pattern.format(name, ref), docs[file])
            if not hole:
                out.append(f"{file}: no hole for {name}")
            elif any(abs(float(doc) - real) > TOLERANCE for doc, real in zip(hole.groups(), at[ref])):
                out.append(f"{file}: the hole for {name} is not over {ref}")
    return out


class HoleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        board = sexpr((ROOT / "calclock.kicad_pcb").read_text())
        cls.at = {props(f)["Reference"]: [float(v) - PANEL for v in kids(f, "at")[0][1:3]] for f in kids(board, "footprint")}
        cls.docs = {file: (ROOT / file).read_text() for file, _ in PLACES}

    def test_holes_are_over_the_buttons(self):
        self.assertEqual(problems(self.at, self.docs), [])

    def test_finds_mistakes(self):
        for name, ref in HOLES:
            for axis in (0, 1):
                moved = {**self.at, ref: [v + 0.2 * (i == axis) for i, v in enumerate(self.at[ref])]}
                self.assertEqual(problems(moved, self.docs), [f"{file}: the hole for {name} is not over {ref}" for file, _ in PLACES])
        self.assertEqual(len(problems(self.at, dict.fromkeys(self.docs, ""))), 4)


if __name__ == "__main__":
    unittest.main()
