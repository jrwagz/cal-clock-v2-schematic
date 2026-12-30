# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Tests that scripts call KiCad's Python without a call that crashes the process."""

import re
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
REMOVE = re.compile(r"\b(?:b|board)\.Remove\(")


def bad_lines(text):
    """(line number, line) for each KiCad call that may crash Python in source text."""
    found = []
    for n, line in enumerate(text.splitlines(), 1):
        code = line.strip()
        if not code or code.startswith("#"):
            continue
        if "LoadBoard(" in code and "or sys.exit(" not in code.split("LoadBoard(", 1)[1]:
            found.append((n, code))
        if ".SetOutline(" in code:
            found.append((n, code))
        if any(
            not re.match(r"[A-Za-z_]\w*\s*\)", code[m.end() :])
            for m in REMOVE.finditer(code)
        ):
            found.append((n, code))
    return found


class KiCadCallTests(unittest.TestCase):
    def test_load_board(self):
        self.assertEqual(bad_lines('b = pcbnew.LoadBoard(p) or sys.exit(f"KiCad cannot load {p}")\n'), [])
        self.assertEqual(bad_lines("b = pcbnew.LoadBoard(p)\n"), [(1, "b = pcbnew.LoadBoard(p)")])

    def test_set_outline(self):
        self.assertEqual(bad_lines("z.Outline().AddOutline(poly.COutline(0))\n"), [])
        self.assertEqual(bad_lines("z.SetOutline(poly)\n"), [(1, "z.SetOutline(poly)")])

    def test_remove(self):
        self.assertEqual(bad_lines("b.Remove(twin)\n"), [])
        self.assertEqual(bad_lines("board.Remove(twin)\n"), [])
        self.assertEqual(bad_lines("b.Remove(tracks[0])\n"), [(1, "b.Remove(tracks[0])")])
        self.assertEqual(bad_lines("board.Remove(foo())\n"), [(1, "board.Remove(foo())")])
        self.assertEqual(
            bad_lines("board.Remove(\n    item\n)\n"), [(1, "board.Remove(")]
        )

    def test_comment(self):
        self.assertEqual(bad_lines("# b.Remove(item)\n# z.SetOutline(poly)\n# pcbnew.LoadBoard(p)\n"), [])

    def test_scripts(self):
        load_board_files = 0
        for path in sorted(SCRIPTS.rglob("*.py")):
            if "tests" in path.relative_to(SCRIPTS).parts:
                continue
            text = path.read_text()
            if "LoadBoard(" in text:
                load_board_files += 1
            for n, line in bad_lines(text):
                self.fail(f"{path}:{n}: {line}")
        self.assertGreaterEqual(
            load_board_files,
            14,
            "search found too few files that contain LoadBoard(",
        )


if __name__ == "__main__":
    unittest.main()
