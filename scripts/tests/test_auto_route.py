# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Tests of scripts/routing/auto/route.py without KiCad and without KiCadRoutingTools."""

import importlib.util
import json
import re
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
    def test_the_clock_tries_three_prices_of_the_supply_with_the_signals(self):
        prices = set()
        for change in CONFIG["tries"]:
            options = auto.options(CONFIG, change)
            hit = lambda key: next(r for r in options[key] if re.search(r["nets"], "+3V3"))
            self.assertFalse(any(re.search(pattern, "+3V3") for pattern in options["first"]))
            self.assertTrue(hit("classes")["twin"])
            prices.add(hit("back_factor")["factor"])
        self.assertEqual(len(prices), 3)
        self.assertIn("+3V3", auto.supplies(CONFIG, True))

    def test_the_clock_forbids_a_slot_across_the_usb_pair(self):
        """A track on the back below either line, or below the space between them, pays as much as below the panel clock."""
        pair, half = CONFIG["pair"], CONFIG["signals"]["track"]["w"] / 2
        price = lambda net: max((r["cost"] for r in CONFIG["signals"]["noise"] if r.get("across") and re.search(r["a"], net) and re.search(r["b"], "PANEL_I") and 2 * (r["gap"] + half) >= pair["gap"]), default=0)
        for net in pair["nets"]:
            self.assertGreaterEqual(price(net), max(250, price("HUB_CLK")))

    def test_tries_add_noise_rules_and_replace_the_rest(self):
        config = {"signals": {"noise": [1], "over": 0, "rounds": 9, "classes": []}, "supplies": {}}
        self.assertEqual(auto.options(config, {"noise": [2], "over": 4}), {"noise": [1, 2], "over": 4, "rounds": 9, "classes": []})
        self.assertEqual(auto.options(config, {}), config["signals"])

    def test_near_takes_the_capacitors_of_the_score(self):
        config = {"signals": {"noise": [], "classes": []}, "supplies": {}}
        near = auto.options(config, {"near": {"times": 2.5}})["near"]
        self.assertEqual((near["times"], len(near["pairs"])), (2.5, len(auto.CAP_PINS)))
        self.assertIn(["C4", "U2.3"], near["pairs"])

    def test_through_takes_the_clamps_of_the_check(self):
        config = {"signals": {"noise": [], "classes": []}, "supplies": {}}
        self.assertEqual(auto.options(config, {"through": True})["through"], [["SW1", "D5.1", "U3.4"], ["SW2", "D6.1", "U3.27"]])
        self.assertNotIn("through", auto.options(config, {}))
        self.assertTrue(all(len(auto.options(CONFIG, change)["through"]) == 2 for change in CONFIG["tries"]))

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


class FinishTests(unittest.TestCase):
    def test_pours_get_the_names_of_the_placed_board(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp, calls = Path(tmp), []
            (tmp / "twins.kicad_pcb").write_text("")
            with mock.patch.object(auto, "run", lambda *a, **_: calls.append(a) or (0, "")):
                auto.Chain(CONFIG, Path("c.json"), tmp / "work").finish(tmp / "twins.kicad_pcb", 0, tmp / "0")
            self.assertEqual([c[6:] for c in calls if "pours" in c], [(tmp / "work/placed.kicad_pcb",)])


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


class FabTests(unittest.TestCase):
    """fab_check.py counts like the other checks, so a board that fails it does not win."""

    TEXT = """ok   F.Mask web between openings      at least 0.13  (JLC)
FAIL F.Cu copper, % of the board      at least 78  (measured 77.9)
       77.9 %: less copper than expected, a pour may be missing

FAIL B.Cu space inside one net        at least 0.1  (JLC)
       gap 0.079 wide at (61.44, 52.51)
       gap 0.081 wide at (62.00, 52.51)

FAB CHECK FAILED"""

    def fab(self, plot=(0, ""), check=(0, "ok   x   at least 1  (y)")):
        with tempfile.TemporaryDirectory() as tmp:
            files = Path(tmp) / "production"
            files.mkdir()
            (files / "calclock.zip").write_text("of the board before")

            def run(*cmd, **_):
                self.assertFalse(files.exists())
                return check if any(str(c).endswith("fab_check.py") for c in cmd) else plot

            with mock.patch.object(auto, "run", run):
                return auto.fab(Path(tmp) / "calclock.kicad_pcb")

    def test_each_finding_counts(self):
        self.assertEqual(self.fab(check=(1, self.TEXT)), [
            "F.Cu copper, % of the board: 77.9 %: less copper than expected, a pour may be missing",
            "B.Cu space inside one net: gap 0.079 wide at (61.44, 52.51)",
            "B.Cu space inside one net: gap 0.081 wide at (62.00, 52.51)",
        ])  # fmt: skip
        self.assertEqual(self.fab(), [])

    def test_no_order_files_or_a_crash_is_a_finding(self):
        self.assertEqual(self.fab(plot=(1, "no files")), ["no files"])
        self.assertEqual(self.fab(check=(1, "Traceback")), ["Traceback"])

    def test_the_judge_counts_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            board = Path(tmp) / "calclock.kicad_pcb"
            (Path(tmp) / "score.json").write_text(json.dumps({"now": {"bare_pct": 1.54}, "checks": [], "rank": {"now": {"goals_met": 0, "limits_used_pct": 20}}}))
            quiet = {n: mock.DEFAULT for n in ("drc", "panel", "pads", "copper", "paths", "layout")}
            with mock.patch.multiple(auto.gate, **quiet) as checks, mock.patch.object(auto, "run", return_value=(0, "")), mock.patch.object(auto, "fab", return_value=["a slit"]):
                for m in checks.values():
                    m.return_value = []
                bad = auto.judge(board)
                checks["copper"].return_value = [
                    "copper: U7.3 is not on the board: sensor",
                    "copper: U7.4 is not on the board: sensor",
                    "copper: U7.3 touches the pour",
                    "copper: D1.1 is not on the board: power",
                ]
                for refs, count in [(("R1",), 2), (("U7",), 4), (("C14",), 4), (("U7", "C14"), 4)]:
                    footprints = "".join(f'(footprint "part" (property "Reference" "{ref}"))' for ref in refs)
                    board.write_text(f"(kicad_pcb {footprints})")
                    self.assertEqual(auto.judge(board)[0]["COPPER"], count, refs)
            self.assertEqual(bad[0]["FAB"], 1)
            self.assertEqual(bad[1:], (1, 0, 20))
            self.assertGreater(auto.rank(bad), auto.rank(({"FAB": 0}, 2, 2, 90)))


class RankTests(unittest.TestCase):
    def test_small_misses_do_not_break_a_tie(self):
        exact = dict(bare_pct=1.5, cut_mm=7, tight_mm=3, edge_mm=20, noise_fast_pct=60)
        for key, floor in zip(exact, (0.2, 1, 0.5, 1, 6)):
            with self.subTest(key=key):
                at = exact[key] + floor
                self.assertEqual(auto.ranking_goals({**exact, key: at - 0.01}), 5)
                self.assertEqual(auto.ranking_goals({**exact, key: at}), 4)
                self.assertEqual(auto.ranking_goals({**exact, key: None}), 4)
        near = auto.ranking_goals(dict(exact, bare_pct=1.54))
        self.assertGreater(auto.rank(({}, near, 4, 28)), auto.rank(({}, 5, 5, 30)))
        self.assertGreater(auto.rank(({}, 5, 3, 29)), auto.rank(({}, 5, 5, 30)))
        self.assertLess(auto.rank(({}, 5, 3, 31)), auto.rank(({}, 4, 4, 30)))
        self.assertGreater(auto.rank(({"SCORE": 1}, near, 4, 28)), auto.rank(({}, 4, 4, 30)))

    def test_order(self):
        best_first = [
            ({"DRC": 0, "PATHS": 0}, 2, 2, 90),
            ({"DRC": 0, "PATHS": 1}, 5, 5, 10),
            ({"DRC": 0, "PATHS": 3}, 5, 5, 10),
            ({"DRC": 1, "PATHS": 1}, 5, 5, 10),
        ]
        self.assertEqual(sorted(reversed(best_first), key=auto.rank), best_first)
        none = {"DRC": 0}
        self.assertEqual(sorted([(none, 3, 3, None), (none, 3, 3, 48), (none, 3, 3, 39), (none, 4, 4, 99)], key=auto.rank)[0], (none, 4, 4, 99))
        self.assertEqual(sorted([(none, 3, 3, None), (none, 3, 3, 48), (none, 3, 3, 39)], key=auto.rank), [(none, 3, 3, 39), (none, 3, 3, 48), (none, 3, 3, None)])


class RoundTests(unittest.TestCase):
    """The second round, with the second ground vias before the signals, comes only if the best board of the first has too few."""

    def rounds(self, *boards):
        """boards: (vias, goals) of each try. Returns the rounds, the folders and the number of the best board."""
        seen = []

        class Chain:
            def __init__(self, *_):
                pass

            def start(self, placed, *early):
                seen.append(early)
                return len(seen)

            def finish(self, supplied, i, folder):
                folder.mkdir()
                (folder / "round").write_text(f"{supplied} {i}")
                (folder / "calclock.kicad_pcb").write_text(folder.name)
                return folder / "calclock.kicad_pcb"

        def judge(board):
            joined, goals = boards[int(board.parent.name)]
            rows = [{"label": c["label"], "limit_met": None if c["limit"] is None else c["key"] != "cap_gnd_vias" or joined >= 2} for c in auto.CHECKS]
            (board.parent / "score.json").write_text(json.dumps({"checks": rows}))
            (board.parent / "judge.txt").write_text("")
            return {"LAYOUT": int(joined < 2)}, goals, goals, 30

        with tempfile.TemporaryDirectory() as tmp, mock.patch.multiple(auto, Chain=Chain, judge=judge), mock.patch.object(auto.fab_outputs, "tool"):
            with mock.patch.object(sys, "argv", ["route.py", "x.kicad_pcb", tmp]), mock.patch.dict(auto.os.environ, KRT="x", KRT_PYTHON="x"), mock.patch("builtins.print"):
                with self.assertRaises(SystemExit) as end:
                    auto.main()
            folders = [(p / "round").read_text() for p in sorted(Path(tmp).iterdir()) if p.is_dir()]
            return seen, folders, (Path(tmp) / "calclock.kicad_pcb").read_text(), end.exception.code

    def test_one_round_is_enough(self):
        self.assertEqual(self.rounds((1, 5), (2, 3), (1, 5)), ([()], ["1 0", "1 1", "1 2"], "1", False))

    def test_a_second_round_and_all_boards_compete(self):
        both = ["1 0", "1 1", "1 2", "2 0", "2 1", "2 2"]
        self.assertEqual(self.rounds((1, 5), (1, 5), (1, 5), (2, 3), (2, 4), (1, 5)), ([(), ("early",)], both, "4", False))
        self.assertEqual(self.rounds((1, 4), (1, 5), (1, 3), (1, 4), (1, 4), (1, 4)), ([(), ("early",)], both, "1", True))


if __name__ == "__main__":
    unittest.main()
