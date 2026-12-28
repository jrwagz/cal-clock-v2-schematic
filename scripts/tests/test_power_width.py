# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Unit tests for copper_paths.py power path widths and one-via reporting. No KiCad needed."""

import sys
import types
import unittest
from pathlib import Path
from unittest import mock

pcbnew = types.ModuleType("pcbnew")
pcbnew.F_Cu = 0
pcbnew.B_Cu = 31
pcbnew.FromMM = lambda mm: mm
pcbnew.ToMM = lambda value: value
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

with mock.patch.dict(sys.modules, {"pcbnew": pcbnew}):
    import copper_paths  # noqa: E402

# Written out, not read from PATHS, so a lost or changed row fails a test.
EXPECTED_PATHS = (
    ("J1.A4", "F1.1", 1.28, 0.4),
    ("J1.A9", "F1.1", 1.28, 0.5),
    ("F1.2", "R18.1", 2.5, 0.7),
    ("R18.2", "J2.3", 2.5, 0.7),
    ("R18.2", "J2.4", 2.5, 0.7),
    ("F1.2", "U2.1", 0.5, 0.5),
    ("F1.2", "TP1.1", 1.0, 0.5),
    ("U2.3", "U3.2", 0.5, 0.5),
    ("F1.2", "J6.15", 0.2, 0.5),
    ("F1.2", "J6.16", 0.2, 0.5),
    ("U2.3", "J6.11", 0.15, 0.5),
    ("U2.3", "J6.12", 0.15, 0.5),
)
PANEL_ROWS = (
    ("F1.2", "R18.1"),
    ("R18.2", "J2.3"),
    ("R18.2", "J2.4"),
)
J6_ROWS = {
    "J6.11": ("U2.3", 0.15),
    "J6.12": ("U2.3", 0.15),
    "J6.15": ("F1.2", 0.2),
    "J6.16": ("F1.2", 0.2),
}


class Pad:
    def __init__(self, ref, number, net):
        self.ref, self.number, self.net = ref, number, net

    def GetParentFootprint(self):
        return mock.Mock(GetReference=lambda: self.ref)

    def GetNumber(self):
        return self.number

    def GetNetname(self):
        return self.net


class Board:
    def __init__(self, pads):
        self._pads = pads

    def GetPads(self):
        return self._pads


def stub_supply(ways):
    class StubSupply:
        def __init__(self, board, net):
            self.pads = {f"{p.ref}.{p.number}": p for p in board.GetPads() if p.net.lstrip("/") == net}

        def ways(self, a, b, w):
            return ways(a, b, w)

    return StubSupply


def row(a, b):
    return next(r for r in copper_paths.PATHS if r[:2] == (a, b))


class PowerWidthTests(unittest.TestCase):
    def supply(self, pads, paths, ways=lambda a, b, w: (True, [])):
        board = Board([Pad(*p) for p in pads])
        with mock.patch.object(copper_paths, "Supply", stub_supply(ways)), mock.patch.object(copper_paths, "PATHS", tuple(paths)):
            return copper_paths.supply(board)

    def test_need_mm(self):
        for amps, expected in ((2.5, 0.70), (1.28, 0.28), (1.0, 0.20)):
            with self.subTest(amps=amps):
                self.assertAlmostEqual(copper_paths.need_mm(amps), expected, places=2)

    def test_every_path_row_is_present_and_unchanged(self):
        for expected in EXPECTED_PATHS:
            with self.subTest(row=expected):
                self.assertIn(expected, copper_paths.PATHS)
        self.assertEqual(len(copper_paths.PATHS), len(EXPECTED_PATHS))

    def test_every_path_row_is_wide_enough(self):
        for a, b, amps, _ in EXPECTED_PATHS:
            with self.subTest(a=a, b=b):
                actual = row(a, b)
                self.assertEqual(actual[2], amps)
                self.assertGreaterEqual(actual[3], copper_paths.need_mm(actual[2]))

    def test_panel_rows_are_at_least_07_mm(self):
        for a, b in PANEL_ROWS:
            with self.subTest(a=a, b=b):
                actual = row(a, b)
                self.assertGreaterEqual(actual[3], 0.7)

    def test_every_j6_pin_has_a_row(self):
        for pin, (source, amps) in J6_ROWS.items():
            with self.subTest(pin=pin):
                rows = [r for r in copper_paths.PATHS if r[1] == pin]
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0], (source, pin, amps, 0.5))

    def test_one_via_is_reported_only_from_03_a(self):
        message = "+3V3, U2.3 to J6.11: all current goes through one via x"
        for amps, expected in ((0.15, []), (0.29, []), (0.3, [message]), (0.5, [message])):
            with self.subTest(amps=amps):
                pads = [("U2", "3", "+3V3"), ("J6", "11", "+3V3")]
                found = self.supply(pads, [("U2.3", "J6.11", amps, 0.5)], lambda a, b, w: (True, ["via x"]))
                self.assertEqual(found, expected)

    def test_width_limit_passes_just_inside_and_fails_just_outside(self):
        pads = [("F1", "2", "+5V"), ("TP1", "1", "+5V")]
        paths = [("F1.2", "TP1.1", 1.0, 0.5)]
        cases = (
            (0.5, []),
            (0.499, ["+5V, F1.2 to TP1.1: only 0.45 wide, need 0.5"]),
            (0.0, ["+5V, F1.2 to TP1.1: no copper"]),
        )
        for available, expected in cases:
            with self.subTest(available=available):
                found = self.supply(pads, paths, lambda a, b, w, available=available: (w <= available, []))
                self.assertEqual(found, expected)

    def test_panel_width_limit_reports_widest_way(self):
        pads = [("F1", "2", "+5V"), ("R18", "1", "+5V")]
        paths = [("F1.2", "R18.1", 2.5, 0.7)]
        cases = (
            (0.7, []),
            (0.65, ["+5V, F1.2 to R18.1: only 0.65 wide, need 0.7"]),
            (0.6, ["+5V, F1.2 to R18.1: only 0.6 wide, need 0.7"]),
            (0.55, ["+5V, F1.2 to R18.1: only 0.55 wide, need 0.7"]),
            (0.5, ["+5V, F1.2 to R18.1: only 0.5 wide, need 0.7"]),
            (0.45, ["+5V, F1.2 to R18.1: only 0.45 wide, need 0.7"]),
            (0.69, ["+5V, F1.2 to R18.1: only 0.65 wide, need 0.7"]),
        )
        for available, expected in cases:
            with self.subTest(available=available):
                found = self.supply(pads, paths, lambda a, b, w, available=available: (w <= available, []))
                self.assertEqual(found, expected)

    def test_a_missing_part_pad_or_net_is_a_finding(self):
        paths = [("U2.3", "J6.11", 0.15, 0.5)]
        cases = (
            ("missing part", []),
            ("missing pad", [("U2", "3", "+3V3")]),
            ("missing net", [("U2", "3", "+3V3"), ("J6", "11", "+5V")]),
        )
        for name, pads in cases:
            with self.subTest(name):
                self.assertEqual(self.supply(pads, paths), ["U2.3 to J6.11: not two pads of one net"])


if __name__ == "__main__":
    unittest.main()
