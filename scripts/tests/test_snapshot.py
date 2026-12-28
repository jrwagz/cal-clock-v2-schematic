# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Unit tests for net colors in scripts/routing/snapshot.py. Need no KiCad or PIL."""

import importlib.util
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT = ROOT / "scripts/routing/snapshot.py"
HUB = (
    "HUB_R1", "HUB_G1", "HUB_B1", "HUB_R2", "HUB_G2", "HUB_B2",
    "HUB_A", "HUB_B", "HUB_C", "HUB_D", "HUB_LAT", "HUB_OE", "HUB_CLK",
)
POWER = ("+5V", "+3V3", "+5V_PANEL")


def load_snapshot():
    stubs = {name: mock.MagicMock() for name in ("pypdfium2", "PIL")}
    with mock.patch.dict(sys.modules, stubs):
        spec = importlib.util.spec_from_file_location("snapshot_under_test", SNAPSHOT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


snapshot = load_snapshot()


class SnapshotColorTests(unittest.TestCase):
    def rgb(self, name):
        color = snapshot.net_color(name)
        self.assertIsInstance(color, tuple, name)
        self.assertEqual(len(color), 3, name)
        for channel in color:
            self.assertIs(type(channel), int, (name, color))
            self.assertTrue(0 <= channel <= 255, (name, color))
        return color

    def test_hub_signals_are_distinct(self):
        colors = [self.rgb(name) for name in HUB]
        self.assertEqual(len(set(colors)), len(HUB), dict(zip(HUB, colors)))

    def test_gnd_muted_power_and_unassigned_neutral(self):
        gnd = self.rgb("GND")
        unassigned = self.rgb("")
        powers = [self.rgb(name) for name in POWER]
        self.assertLessEqual(max(gnd) - min(gnd), 48, gnd)
        self.assertLessEqual(max(unassigned) - min(unassigned), 24, unassigned)
        self.assertNotEqual(gnd, unassigned)
        self.assertNotIn(gnd, powers)
        self.assertNotIn(unassigned, powers)
        self.assertEqual(len(set(powers)), len(POWER), dict(zip(POWER, powers)))

    def test_colors_deterministic_across_hash_seeds(self):
        names = (*HUB, "GND", *POWER, "")
        child = (
            "from test_snapshot import snapshot, json, sys\n"
            "print(json.dumps([snapshot.net_color(n) for n in sys.argv[1:]]))"
        )
        result = subprocess.check_output(
            [sys.executable, "-c", child, *names], cwd=Path(__file__).parent,
            text=True, env={**os.environ, "PYTHONHASHSEED": "12345"},
        )
        self.assertEqual(json.loads(result), [list(self.rgb(name)) for name in names])
