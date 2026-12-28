# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Unit tests for net colors in scripts/routing/snapshot.py. Need no KiCad or PIL."""

import importlib.util
import json
import os
import subprocess
import sys
import types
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
    stubs = {}
    for name in ("pypdfium2", "PIL", "PIL.Image", "PIL.ImageChops", "PIL.ImageDraw", "pcbnew"):
        mod = types.ModuleType(name)
        mod.__getattr__ = lambda attr, mod=mod: mock.MagicMock(name=f"{mod.__name__}.{attr}")
        stubs[name] = mod
    for name in ("Image", "ImageChops", "ImageDraw"):
        setattr(stubs["PIL"], name, stubs["PIL." + name])
    sys.path[:0] = [str(SNAPSHOT.parent), str(ROOT / "scripts")]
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
            "import importlib.util, json, sys\n"
            f"spec = importlib.util.spec_from_file_location('t', {str(Path(__file__))!r})\n"
            "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)\n"
            "print(json.dumps([list(m.snapshot.net_color(n)) for n in sys.argv[1:]]))\n"
        )
        seen = []
        for seed in ("0", "1", "12345"):
            proc = subprocess.run(
                [sys.executable, "-c", child, *names],
                capture_output=True, text=True, check=False,
                env={**os.environ, "PYTHONHASHSEED": seed},
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            seen.append(json.loads(proc.stdout.strip().splitlines()[-1]))
        self.assertEqual(seen[0], seen[1])
        self.assertEqual(seen[0], seen[2])
        self.assertEqual(seen[0], [list(self.rgb(name)) for name in names])


if __name__ == "__main__":
    unittest.main()
