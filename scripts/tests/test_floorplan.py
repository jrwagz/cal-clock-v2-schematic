# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Unit tests for scripts/routing/floorplan.py. Need no KiCad."""

import importlib.util
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FLOORPLAN = ROOT / "scripts/routing/floorplan.py"


def load_floorplan():
    spec = importlib.util.spec_from_file_location("floorplan_under_test",
                                                   FLOORPLAN)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


floorplan = load_floorplan()


def make_part(boxes=None, pads=None, gap=0.0, x=(0.0, 10.0), y=(0.0, 10.0),
              turns=None, **extra):
    part = {
        "boxes": [] if boxes is None else boxes,
        "pads": [] if pads is None else pads,
        "gap": gap,
        "x": list(x),
        "y": list(y),
        "turns": [0] if turns is None else list(turns),
    }
    part.update(extra)
    return part


def make_problem(parts, **extra):
    problem = {
        "outline": [-100.0, -100.0, 100.0, 100.0],
        "edge": 0.0,
        "windows": [],
        "parts": parts,
        "slots": {},
        "wire": {"skip": [], "default": 1.0, "weights": {}},
        "obstacles": [],
        "cross": {"cost": 0.0, "skip": []},
        "near": [],
        "far": [],
        "anchors": [],
    }
    problem.update(extra)
    return problem


def fixed_part(**kwargs):
    kwargs.setdefault("x", (0.0, 0.0))
    kwargs.setdefault("y", (0.0, 0.0))
    return make_part(**kwargs)


class FloorplanTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.count = 0

    def write_json(self, data, name=None):
        self.count += 1
        path = self.dir / (name or f"file-{self.count}.json")
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def load_problem(self, data):
        return floorplan.load_problem(str(self.write_json(data)))

    def evaluate(self, data, place, slots=None):
        problem = self.load_problem(data)
        state = {"place": place, "slots": slots or {}}
        ev = floorplan.Evaluator(problem, state)
        return ev, ev.metrics(), ev.all_problems()


class GeometryAndMetricTests(FloorplanTestCase):
    def test_pad_rotation_table(self):
        data = make_problem({"A": fixed_part(
            pads=[[1, "N", 2.0, 1.0]], x=(10.0, 10.0), y=(20.0, 20.0),
            turns=[0, 90, 180, 270])})
        expected = {
            0: (12.0, 21.0),
            90: (11.0, 18.0),
            180: (8.0, 19.0),
            270: (9.0, 22.0),
        }
        for turn, want in expected.items():
            with self.subTest(turn=turn):
                ev, _, _ = self.evaluate(
                    data, {"A": [10.0, 20.0, turn]})
                got = ev.parts["A"].pad_positions[0]
                self.assertAlmostEqual(got[0], want[0], places=9)
                self.assertAlmostEqual(got[1], want[1], places=9)

    def test_wire_mst_weighted(self):
        data = make_problem(
            {"A": fixed_part(pads=[
                [1, "N", 0.0, 0.0],
                [2, "N", 3.0, 0.0],
                [3, "N", 3.0, 4.0],
            ])},
            wire={"skip": [], "default": 1.0, "weights": {"N": 2.0}},
        )
        _, metrics, problems = self.evaluate(data, {"A": [0.0, 0.0, 0]})
        self.assertEqual(problems, [])
        self.assertAlmostEqual(metrics["wire"], 14.0, places=9)

    def test_obstacle_extra_length(self):
        data = make_problem(
            {"A": fixed_part(pads=[
                [1, "N", 0.0, 0.0],
                [2, "N", 10.0, 0.0],
            ])},
            obstacles=[{"box": [2.0, -1.0, 6.0, 1.0], "extra": 3.0}],
        )
        _, metrics, _ = self.evaluate(data, {"A": [0.0, 0.0, 0]})
        self.assertAlmostEqual(metrics["wire"], 22.0, places=9)

    def test_crossing_count_and_skip(self):
        pads = [
            [1, "N1", 0.0, 0.0],
            [2, "N1", 10.0, 10.0],
            [3, "N2", 0.0, 10.0],
            [4, "N2", 10.0, 0.0],
        ]
        data = make_problem({"A": fixed_part(pads=pads)})
        _, metrics, _ = self.evaluate(data, {"A": [0.0, 0.0, 0]})
        self.assertEqual(metrics["crossings"], 1)
        data_skip = make_problem(
            {"A": fixed_part(pads=pads)},
            cross={"cost": 0.0, "skip": ["N1"]},
        )
        _, metrics_skip, _ = self.evaluate(
            data_skip, {"A": [0.0, 0.0, 0]})
        self.assertEqual(metrics_skip["crossings"], 0)

    def test_touching_lines_do_not_cross(self):
        pads = [
            [1, "N1", 0.0, 0.0],
            [2, "N1", 10.0, 0.0],
            [3, "N2", 5.0, 0.0],
            [4, "N2", 5.0, 5.0],
        ]
        data = make_problem({"A": fixed_part(pads=pads)})
        _, metrics, _ = self.evaluate(data, {"A": [0.0, 0.0, 0]})
        self.assertEqual(metrics["crossings"], 0)

    def test_near_penalty(self):
        data = make_problem(
            {
                "A": fixed_part(pads=[[1, "N1", 0.0, 0.0]]),
                "B": fixed_part(pads=[[1, "N2", 0.0, 0.0]],
                                x=(10.0, 10.0)),
            },
            near=[{"pins": ["A.1", "B.1"], "max": 4.0, "cost": 8.0}],
        )
        _, metrics, _ = self.evaluate(
            data, {"A": [0.0, 0.0, 0], "B": [10.0, 0.0, 0]})
        self.assertAlmostEqual(metrics["near"], 48.0, places=9)

    def test_far_penalty(self):
        data = make_problem(
            {
                "A": fixed_part(),
                "B": fixed_part(x=(60.0, 60.0)),
            },
            far=[{"parts": ["A", "B"], "min": 65.0, "cost": 1.0}],
        )
        _, metrics, _ = self.evaluate(
            data, {"A": [0.0, 0.0, 0], "B": [60.0, 0.0, 0]})
        self.assertAlmostEqual(metrics["far"], 5.0, places=9)

    def test_dynamic_net_names_in_near(self):
        # NET@REF chooses the pad carrying that net in the current plan.
        data = make_problem(
            {
                "A": fixed_part(pads=[
                    [1, "X", 0.0, 0.0],
                    [2, "Y", 8.0, 0.0],
                ]),
                "B": fixed_part(pads=[[1, "Y", 0.0, 0.0]],
                                x=(10.0, 10.0)),
            },
            near=[{"pins": ["Y@A", "B.1"], "max": 1.0, "cost": 2.0}],
        )
        _, metrics, _ = self.evaluate(
            data, {"A": [0.0, 0.0, 0], "B": [10.0, 0.0, 0]})
        # Y@A is pad (8, 0), distance to B (10, 0) is 2; cost 2 * (2 - 1).
        self.assertAlmostEqual(metrics["near"], 2.0, places=9)


class LegalityTests(FloorplanTestCase):
    def test_gap_rule_illegal_and_legal(self):
        parts = {
            "A": make_part(boxes=[[0, 0, 1, 1]], gap=0.5,
                           x=(0, 1), y=(0, 1)),
            "B": make_part(boxes=[[0, 0, 1, 1]], gap=0.1,
                           x=(1, 2), y=(0, 2)),
        }
        data = make_problem(parts, outline=[-10, -10, 10, 10])
        ev, _, problems = self.evaluate(
            data, {"A": [0.0, 0.0, 0], "B": [1.4, 1.4, 0]})
        self.assertEqual(ev.illegal_count, len(problems))
        self.assertTrue(any("A" in p and "B" in p for p in problems))
        ev2, _, problems2 = self.evaluate(
            data, {"A": [0.0, 0.0, 0], "B": [1.5, 0.5, 0]})
        self.assertEqual(ev2.illegal_count, 0)
        self.assertEqual(problems2, [])

    def test_rule1_origin_and_turn(self):
        data = make_problem(
            {"A": fixed_part(boxes=[], x=(0, 0), y=(0, 0), turns=[0])})
        _, _, problems = self.evaluate(data, {"A": [1.0, 0.0, 0]})
        self.assertEqual(len(problems), 1)
        self.assertIn("A", problems[0])
        _, _, problems = self.evaluate(data, {"A": [0.0, 0.0, 90]})
        self.assertEqual(len(problems), 1)
        self.assertIn("A", problems[0])

    def test_rule2_part_overlap(self):
        data = make_problem(
            {
                "A": make_part(boxes=[[0, 0, 1, 1]], x=(0, 2), y=(0, 2)),
                "B": make_part(boxes=[[0, 0, 1, 1]], x=(0, 2), y=(0, 2)),
            },
            outline=[-10, -10, 10, 10],
        )
        _, _, problems = self.evaluate(
            data, {"A": [0.0, 0.0, 0], "B": [0.5, 0.5, 0]})
        self.assertEqual(len(problems), 1)
        self.assertIn("A", problems[0])
        self.assertIn("B", problems[0])

    def test_rule3_outline_window_and_free_edge(self):
        data = make_problem(
            {"A": fixed_part(boxes=[[0, 0, 2, 2]], x=(0, 0), y=(0, 0))},
            outline=[0, 0, 10, 10], edge=1.0,
        )
        _, _, problems = self.evaluate(data, {"A": [0.0, 0.0, 0]})
        self.assertEqual(len(problems), 1)
        self.assertIn("A", problems[0])

        data_free = make_problem(
            {"A": fixed_part(boxes=[[0, 0, 2, 2]], x=(0, 0), y=(0, 0),
                             free_edge=True)},
            outline=[0, 0, 10, 10], edge=1.0,
        )
        _, _, problems = self.evaluate(data_free, {"A": [0.0, 0.0, 0]})
        self.assertEqual(problems, [])

        data_window = make_problem(
            {"A": fixed_part(boxes=[[0, 0, 2, 2]], x=(0, 0), y=(0, 0))},
            outline=[-10, -10, 10, 10], edge=1.0,
            windows=[[2, 2, 4, 4]],
        )
        _, _, problems = self.evaluate(data_window, {"A": [0.0, 0.0, 0]})
        self.assertEqual(len(problems), 1)
        self.assertIn("A", problems[0])

    def test_rule4_pads_in_and_out(self):
        inside = make_problem(
            {"A": fixed_part(
                boxes=[[0, 0, 2, 2]], x=(0, 0), y=(0, 0),
                pads=[[1, None, 3.0, 1.0]],
                pads_in=[0, 0, 2, 2])},
            outline=[-10, -10, 10, 10],
        )
        _, _, problems = self.evaluate(inside, {"A": [0.0, 0.0, 0]})
        self.assertEqual(len(problems), 1)
        self.assertIn("A", problems[0])

        outside = make_problem(
            {"A": fixed_part(
                boxes=[[0, 0, 2, 2]], x=(0, 0), y=(0, 0),
                pads=[[1, None, 1.0, 1.0]],
                pads_out=[[0.5, 0.5, 1.5, 1.5]])},
            outline=[-10, -10, 10, 10],
        )
        _, _, problems = self.evaluate(outside, {"A": [0.0, 0.0, 0]})
        self.assertEqual(len(problems), 1)
        self.assertIn("A", problems[0])

    def test_rule5_slot_allow_and_missing_token(self):
        data = make_problem(
            {"A": fixed_part()},
            slots={"G": {
                "slots": {"S1": [], "S2": []},
                "tokens": {"T": {"nets": [], "allow": ["S1"]}},
            }},
        )
        _, _, problems = self.evaluate(
            data, {"A": [0.0, 0.0, 0]}, {"G": {"S2": "T"}})
        self.assertEqual(len(problems), 1)
        self.assertIn("T", problems[0])
        _, _, problems = self.evaluate(
            data, {"A": [0.0, 0.0, 0]}, {"G": {}})
        self.assertEqual(len(problems), 1)
        self.assertIn("T", problems[0])

    def test_token_with_two_nets_moves_both(self):
        data = make_problem(
            {"A": fixed_part(pads=[
                [1, None, 0.0, 0.0],
                [2, None, 1.0, 0.0],
                [3, None, 0.0, 1.0],
                [4, None, 1.0, 1.0],
            ])},
            slots={"G": {
                "slots": {
                    "C1": ["A.1", "A.2"],
                    "C2": ["A.3", "A.4"],
                },
                "tokens": {
                    "T": {"nets": ["N1", "N2"], "allow": None},
                },
            }},
        )
        problem = self.load_problem(data)
        state = {"place": {"A": [0.0, 0.0, 0]},
                 "slots": {"G": {"C1": "T"}}}
        ev = floorplan.Evaluator(problem, state)
        self.assertEqual(ev.pad_net[("A", 0)], "N1")
        self.assertEqual(ev.pad_net[("A", 1)], "N2")
        self.assertIsNone(ev.pad_net[("A", 2)])
        self.assertIsNone(ev.pad_net[("A", 3)])
        ev.set_group_slots("G", {"C2": "T"})
        self.assertIsNone(ev.pad_net[("A", 0)])
        self.assertIsNone(ev.pad_net[("A", 1)])
        self.assertEqual(ev.pad_net[("A", 2)], "N1")
        self.assertEqual(ev.pad_net[("A", 3)], "N2")


class SearchAndCliTests(FloorplanTestCase):
    def search_problem(self):
        parts = {
            "P0": make_part(
                boxes=[[0, 0, 1, 1]],
                pads=[[1, None, 0, 0], [2, None, 1, 0],
                      [3, None, 0, 1], [4, None, 1, 1]],
                gap=0.5, x=(0, 15), y=(0, 15),
                turns=[0, 90, 180, 270]),
            "P1": make_part(
                boxes=[[0, 0, 1, 1]],
                pads=[[1, "S1", 0, 0], [2, "S2", 0, 0]],
                gap=0.5, x=(0, 15), y=(0, 15),
                turns=[0, 90, 180, 270]),
            "P2": make_part(
                boxes=[[0, 0, 1, 1]],
                pads=[[1, "S1", 0, 0], [2, "S2", 0, 0]],
                gap=0.5, x=(0, 15), y=(0, 15),
                turns=[0, 90, 180, 270]),
            "P3": make_part(
                boxes=[[0, 0, 1, 1]],
                pads=[[1, None, 0, 0], [2, None, 0, 0]],
                gap=0.5, x=(0, 15), y=(0, 15),
                turns=[0, 90, 180, 270]),
        }
        return make_problem(
            parts,
            outline=[-5, -5, 25, 25], edge=0.5,
            windows=[[18, 18, 22, 22]],
            slots={"G": {
                "slots": {
                    "S1": ["P0.1", "P0.2"],
                    "S2": ["P0.3", "P0.4"],
                    "S3": ["P3.1", "P3.2"],
                },
                "tokens": {
                    "T1": {"nets": ["S1", "S2"], "allow": None},
                    "T2": {"nets": ["S2", "S1"], "allow": None},
                },
            }},
            wire={"skip": [], "default": 1.0, "weights": {"S1": 2.0}},
            obstacles=[{"box": [5, 5, 7, 7], "extra": 2.0}],
            cross={"cost": 3.0, "skip": []},
            near=[{"pins": ["S1@P1", "P2.1"], "max": 2.0, "cost": 5.0}],
            far=[{"parts": ["P1", "P2"], "min": 10.0, "cost": 1.0}],
            anchors=["P0", "P1"],
        )

    def test_incremental_matches_full_after_many_moves(self):
        data = self.search_problem()
        problem = self.load_problem(data)
        state = {
            "place": {ref: [2.0 + i * 3.0, 2.0 + i, 0]
                      for i, ref in enumerate(sorted(problem.parts))},
            "slots": {"G": {"S1": "T1", "S2": "T2"}},
        }
        ev = floorplan.Evaluator(problem, state)
        rng = floorplan.random.Random(1234)
        moved = set()
        for step in range(2500):
            kind = floorplan.MOVE_KINDS[step % len(floorplan.MOVE_KINDS)]
            progress = step / 2499.0
            undo = floorplan.apply_move(ev, kind, rng, progress)
            if undo:
                moved.add(kind)
            # Reject some moves to exercise the rollback path too.
            if step % 3 == 1 and undo:
                floorplan.revert_move(ev, undo)
            if step % 100 == 0 or step == 2499:
                fresh = floorplan.Evaluator(problem, ev.snapshot_state())
                self.assertLessEqual(
                    abs(ev.current_total() - fresh.current_total()), 1e-6,
                    (step, kind))
                self.assertEqual(ev.metrics()["crossings"],
                                 fresh.metrics()["crossings"], step)
                self.assertEqual(ev.illegal_count, fresh.illegal_count, step)
                self.assertEqual(set(ev.all_problems()),
                                 set(fresh.all_problems()), step)
        self.assertEqual(moved, set(floorplan.MOVE_KINDS))

    def test_moves_twice_identical_plan_files(self):
        data = make_problem(
            {
                "A": make_part(
                    boxes=[[0, 0, 1, 1]],
                    pads=[[1, "N1", 0, 0], [2, "N2", 1, 0]],
                    x=(0, 8), y=(0, 8), turns=[0, 90],
                    gap=0.2),
                "B": fixed_part(
                    boxes=[[0, 0, 1, 1]], pads=[[1, "N1", 0, 0],
                                                [2, "N2", 0, 0]]),
            },
            outline=[-5, -5, 15, 15], edge=0.5,
            cross={"cost": 2.0, "skip": []},
            anchors=["A"],
        )
        problem_path = self.write_json(data, "problem.json")
        outputs = []
        for name in ("out1", "out2"):
            out = self.dir / name
            result = subprocess.run(
                [sys.executable, str(FLOORPLAN), "search",
                 str(problem_path), "--out", str(out),
                 "--moves", "120", "--seeds", "3", "--jobs", "2",
                 "--seed", "7", "--keep", "4"],
                capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            outputs.append(out)
        files1 = sorted(p.name for p in outputs[0].glob("plan-*.json"))
        files2 = sorted(p.name for p in outputs[1].glob("plan-*.json"))
        self.assertTrue(files1)
        self.assertEqual(files1, files2)
        for name in files1:
            self.assertEqual(
                (outputs[0] / name).read_bytes(),
                (outputs[1] / name).read_bytes(), name)
            svg = outputs[0] / name.replace(".json", ".svg")
            self.assertTrue(svg.exists())
            text = svg.read_text(encoding="utf-8")
            self.assertIn("<svg", text)
            self.assertIn('class="outline"', text)
            self.assertIn('data-part="A"', text)
        summary = (outputs[0] / "summary.md").read_text(encoding="utf-8")
        self.assertIn("| plan | total | wire | crossings | near | far | "
                      "illegal | seed | moves per second |", summary)

    def test_known_best_reversed_pins_finds_zero_crossings(self):
        chip_pads = []
        connector_pads = []
        for i in range(1, 7):
            chip_pads.append([
                i, f"S{i}", 5.0, -2.5 + (i - 1) * 1.0,
            ])
            connector_pads.append([
                i, f"S{i}", 0.0, 2.5 - (i - 1) * 1.0,
            ])
        data = make_problem(
            {
                "CHIP": make_part(
                    boxes=[], pads=chip_pads, x=(16, 24), y=(-2, 2),
                    turns=[0, 180]),
                "J": fixed_part(
                    boxes=[], pads=connector_pads,
                    x=(14, 14), y=(0, 0)),
            },
            outline=[-5, -10, 35, 12], edge=0.0,
            cross={"cost": 20.0, "skip": []},
            anchors=["CHIP"],
        )
        problem_path = self.write_json(data, "six.json")
        out = self.dir / "six-out"
        result = subprocess.run(
            [sys.executable, str(FLOORPLAN), "search",
             str(problem_path), "--out", str(out),
             "--moves", "1500", "--seeds", "2", "--jobs", "2",
             "--seed", "3", "--keep", "1"],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        best = json.loads((out / "plan-01.json").read_text(encoding="utf-8"))
        self.assertEqual(best["metrics"]["crossings"], 0)
        self.assertEqual(best["metrics"]["illegal"], 0)
        self.assertEqual(best["problems"], [])

    def test_alike_plans_are_dropped(self):
        data = make_problem(
            {"A": fixed_part(boxes=[[0, 0, 1, 1]])},
            outline=[-5, -5, 5, 5], edge=0.5, anchors=["A"],
        )
        problem_path = self.write_json(data, "alike.json")
        out = self.dir / "alike-out"
        result = subprocess.run(
            [sys.executable, str(FLOORPLAN), "search",
             str(problem_path), "--out", str(out),
             "--moves", "30", "--seeds", "4", "--jobs", "2",
             "--keep", "8"],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            sorted(p.name for p in out.glob("plan-*.json")),
            ["plan-01.json"])

        problem = self.load_problem(data)
        state_a = {"place": {"A": [0.0, 0.0, 0]}, "slots": {}}
        state_close = {"place": {"A": [3.0, 3.0, 0]}, "slots": {}}
        state_five = {"place": {"A": [3.0, 4.0, 0]}, "slots": {}}
        state_far = {"place": {"A": [4.0, 4.0, 0]}, "slots": {}}
        state_turn = {"place": {"A": [0.0, 0.0, 90]}, "slots": {}}
        self.assertTrue(floorplan.plans_alike(problem, state_a, state_close))
        self.assertFalse(floorplan.plans_alike(problem, state_a, state_five))
        self.assertFalse(floorplan.plans_alike(problem, state_a, state_far))
        self.assertFalse(floorplan.plans_alike(problem, state_a, state_turn))

    def test_score_prints_metrics_and_problems_exit_zero(self):
        data = make_problem(
            {"A": fixed_part(boxes=[], x=(0, 0), y=(0, 0), turns=[0])})
        problem_path = self.write_json(data, "bad-plan-problem.json")
        plan_path = self.write_json({
            "place": {"A": [1.0, 0.0, 0]},
            "slots": {},
        }, "illegal-plan.json")
        result = subprocess.run(
            [sys.executable, str(FLOORPLAN), "score",
             str(problem_path), str(plan_path)],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("wire:", result.stdout)
        self.assertIn("illegal: 1", result.stdout)
        self.assertIn("A", result.stdout)

    def test_bad_files_and_references_exit_two(self):
        bad = self.dir / "broken.json"
        bad.write_text("{not json", encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(FLOORPLAN), "score", str(bad), str(bad)],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(len(result.stderr.strip().splitlines()), 1)
        self.assertIn("broken.json", result.stderr)

        data = make_problem(
            {"A": fixed_part()},
            near=[{"pins": ["A.99", "A.1"], "max": 1, "cost": 1}],
        )
        problem_path = self.write_json(data, "unknown-pin.json")
        plan_path = self.write_json(
            {"place": {"A": [0.0, 0.0, 0]}, "slots": {}}, "ok-plan.json")
        result = subprocess.run(
            [sys.executable, str(FLOORPLAN), "score",
             str(problem_path), str(plan_path)],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(len(result.stderr.strip().splitlines()), 1)
        self.assertIn("A.99", result.stderr)

        data2 = make_problem(
            {"A": fixed_part()},
            slots={"G": {
                "slots": {"S": []},
                "tokens": {"T": {"nets": [], "allow": None}},
            }},
        )
        problem2 = self.write_json(data2, "slots-problem.json")
        bad_plan = self.write_json(
            {"place": {"A": [0.0, 0.0, 0]}, "slots": {}}, "bad-slots.json")
        result = subprocess.run(
            [sys.executable, str(FLOORPLAN), "score",
             str(problem2), str(bad_plan)],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(len(result.stderr.strip().splitlines()), 1)
        self.assertIn("G", result.stderr)

        unknown_plan = self.write_json({
            "place": {"A": [0.0, 0.0, 0], "Z": [0.0, 0.0, 0]},
            "slots": {"G": {}},
        }, "unknown-part.json")
        result = subprocess.run(
            [sys.executable, str(FLOORPLAN), "score",
             str(problem2), str(unknown_plan)],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(len(result.stderr.strip().splitlines()), 1)
        self.assertIn("Z", result.stderr)


if __name__ == "__main__":
    unittest.main()
