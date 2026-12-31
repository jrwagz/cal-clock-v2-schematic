# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Tests of scripts/routing/auto/route.py without KiCad and without KiCadRoutingTools."""

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location("auto_route", SCRIPTS / "routing/auto/route.py")
auto = importlib.util.module_from_spec(spec)
spec.loader.exec_module(auto)
CONFIG = json.loads((SCRIPTS / "routing/auto/calclock.json").read_text())


def said(**long):
    return "Routing\nJSON_SUMMARY: " + json.dumps(long)


class LeftOpenTests(unittest.TestCase):
    """What the outside tool could not finish. Each case is a form of its summary that was seen."""

    def test_nothing_open(self):
        self.assertEqual(auto.left_open(said(pad_pairs_open=None, failed_single=[], failed_multipoint=[], failed_diff_pairs=None)), [])

    def test_net_with_one_pad_open(self):
        self.assertEqual(auto.left_open(said(failed_multipoint=[{"net_name": "VBUS"}])), ["VBUS"])
        self.assertEqual(auto.left_open(said(pad_pairs_open=[{"net": "VBUS"}])), ["VBUS"])
        self.assertEqual(auto.left_open(said(failed_single=["VBUS"])), ["VBUS"])

    def test_pair_that_became_two_lines(self):
        for word in auto.NOT_A_PAIR:
            self.assertEqual(auto.left_open(said(**{word: ["USB_D"]})), ["USB_D"], word)

    def test_last_summary_counts(self):
        text = said(failed_single=["A"]) + '\nJSON_SUMMARY_MIN: {"pad_pairs_open": {"count": 0, "nets": []}}'
        self.assertEqual(auto.left_open(text), [])
        self.assertEqual(auto.left_open(text + '\nJSON_SUMMARY_MIN: {"pad_pairs_open": {"count": 1, "nets": ["B"]}}'), ["B"])

    def test_no_summary_is_not_a_success(self):
        self.assertEqual(auto.left_open("Traceback"), ["no summary"])


class ConfigTests(unittest.TestCase):
    def test_clock_tries_both_supply_orders(self):
        import re

        orders = set()
        for change in CONFIG["tries"]:
            options = auto.options(CONFIG, change)
            orders.add(any(re.search(pattern, "+3V3") for pattern in options.get("first", [])))
            self.assertTrue(next(c for c in options["classes"] if re.search(c["nets"], "+3V3"))["twin"])
        self.assertEqual(orders, {False, True})
        self.assertIn("+3V3", auto.supplies(CONFIG, True))

    def test_tries_add_noise_rules_and_replace_the_rest(self):
        config = {"signals": {"noise": [1], "over": 0, "rounds": 9, "classes": []}, "supplies": {}}
        self.assertEqual(auto.options(config, {"noise": [2], "over": 4}), {"noise": [1, 2], "over": 4, "rounds": 9, "classes": []})
        self.assertEqual(auto.options(config, {}), config["signals"])

    def test_supply_with_the_signals(self):
        """route.js gets its width, as the first class, and the outside tool leaves it alone, so signals get fences and room before it."""
        signals = {"noise": [], "track": {"w": 0.2, "c": 0.2}, "classes": [{"nets": ".*", "w": 0.3, "c": 0.3}]}
        both = {"+5V": {"width": 0.8, "twin": True}, "+3V": {"width": 0.6, "with_signals": True, "twin": True}, "+1V": {"width": 0.4, "with_signals": True}}
        config = CONFIG | {"signals": signals, "supplies": both}
        classes = auto.options(config, {})["classes"]
        self.assertEqual(classes, [{"nets": "^\\+3V$", "w": 0.6, "c": 0.2, "twin": True}, {"nets": "^\\+1V$", "w": 0.4, "c": 0.2, "twin": False}, *signals["classes"]])
        for name, (_, args, free) in auto.outside_steps(config).items():
            self.assertFalse({"+3V", "+1V", "!+3V"} & {*map(str, args), *free}, name)
        self.assertIn("+5V", auto.outside_steps(config)["supplies"][1])

    def test_finished_nets_are_protected(self):
        """The outside tool rips up nets of earlier steps unless they are named with a "!"."""
        steps = auto.outside_steps(CONFIG)
        pair, front = CONFIG["pair"]["nets"], CONFIG["front"]
        for name, nets in (("front", ["GND", *pair]), ("supplies", ["GND", *pair, *front])):
            args = steps[name][1]
            self.assertLessEqual({"!" + n for n in nets}, set(args), name)
            self.assertIn("--keep-input-copper", args)

    def test_board_file_fits_route_js(self):
        js = (SCRIPTS / "routing/route.js").read_text()
        known = js[js.index("const PLAIN = {") : js.index("};")]
        for change in CONFIG["tries"]:
            for key in auto.options(CONFIG, change):
                self.assertIn(f"\n  {key}: ", known)


class FenceTests(unittest.TestCase):
    """The chain takes the longest fences that leave every net a way, and otherwise the run with the fewest open nets."""

    def outside(self, open_by_fence, step="front"):
        with tempfile.TemporaryDirectory() as tmp:
            chain = auto.Chain(CONFIG | {"fence": list(open_by_fence)}, Path("c.json"), Path(tmp))
            used, taken = [], []

            def copper(what, *args):
                if what == "fence":
                    guard = ["--pair", *CONFIG["pair"]["nets"]]
                    self.assertEqual(list(args[3:6]) == guard, step == "supplies")
                (used if what == "fence" else taken).append(args[2] if what == "fence" else used[-1])

            def tool(cmd, **_):
                nets = open_by_fence[used[-1]]
                if nets is not None:
                    Path(cmd[cmd.index(str(Path(tmp) / f"{step}-fenced.kicad_pcb")) + 1]).write_text("")
                return mock.Mock(stdout=said(failed_single=nets or []), stderr="")

            env = {"KRT": "krt", "KRT_PYTHON": "python"}
            with mock.patch.object(chain, "copper", copper), mock.patch.object(auto.subprocess, "run", tool), mock.patch.dict(auto.os.environ, env):
                with mock.patch("builtins.print"):
                    chain.outside(step, Path(tmp) / "x.kicad_pcb")
            return used, taken[-1]

    def test_guard_only_for_supplies(self):
        for step in ("pair", "front", "supplies"):
            self.outside({25: []}, step)

    def test_stops_at_the_first_success(self):
        self.assertEqual(self.outside({25: ["A"], 12: [], 0: []}), ([25, 12], 12))

    def test_keeps_the_best(self):
        self.assertEqual(self.outside({25: ["A", "B"], 12: ["A"], 0: ["A", "C"]}), ([25, 12, 0], 12))

    def test_crashed_run_does_not_count_with_the_board_before(self):
        self.assertEqual(self.outside({25: ["A", "B"], 12: None, 0: ["A", "B", "C"]}), ([25, 12, 0], 25))

    def test_run_without_a_board(self):
        self.assertEqual(self.outside({25: None, 0: ["A"]}), ([25, 0], 0))
        with self.assertRaises(SystemExit):
            self.outside({25: None})


class RankTests(unittest.TestCase):
    def test_order(self):
        best_first = [
            ({"DRC": 0, "PATHS": 0}, 2, 90),
            ({"DRC": 0, "PATHS": 1}, 5, 10),
            ({"DRC": 0, "PATHS": 3}, 5, 10),
            ({"DRC": 1, "PATHS": 1}, 5, 10),
        ]
        self.assertEqual(sorted(reversed(best_first), key=auto.rank), best_first)
        none = {"DRC": 0}
        self.assertEqual(sorted([(none, 3, None), (none, 3, 48), (none, 3, 39), (none, 4, 99)], key=auto.rank)[0], (none, 4, 99))
        self.assertEqual(sorted([(none, 3, None), (none, 3, 48), (none, 3, 39)], key=auto.rank), [(none, 3, 39), (none, 3, 48), (none, 3, None)])


if __name__ == "__main__":
    unittest.main()
