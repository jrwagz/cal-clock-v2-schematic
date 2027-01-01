# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Unit tests for scripts/routing/floorplan.py. Need no KiCad."""

import importlib.util
import json
import math
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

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


class FakeConnection:
    def __init__(self, polls=None, messages=None, error=None):
        self._polls = list(polls or [])
        self._messages = list(messages or [])
        self._error = error
        self.closed = False

    def poll(self):
        if self._polls:
            return self._polls.pop(0)
        return False

    def recv(self):
        if self._error is not None:
            raise self._error
        if not self._messages:
            raise EOFError
        return self._messages.pop(0)

    def close(self):
        self.closed = True


class FakeProcess:
    def __init__(self, alive):
        self._alive = list(alive)
        self.started = False
        self.joined = False

    def start(self):
        self.started = True

    def is_alive(self):
        if len(self._alive) > 1:
            return self._alive.pop(0)
        return self._alive[0]

    def join(self):
        self.joined = True


class FakeContext:
    def __init__(self, pipes, alive):
        self._pipes = list(pipes)
        self._alive = list(alive)

    def Pipe(self, duplex=False):
        spec = self._pipes.pop(0)
        return FakeConnection(*spec), FakeConnection()

    def Process(self, target, args):
        return FakeProcess(self._alive.pop(0))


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

    def test_dynamic_net_names_with_several_pads_uses_nearest(self):
        data = make_problem(
            {
                "A": fixed_part(pads=[
                    [1, "Y", 0.0, 0.0],
                    [2, "Y", 8.0, 0.0],
                ]),
                "B": fixed_part(pads=[[1, "Y", 0.0, 0.0]],
                                x=(10.0, 10.0), y=(0.0, 0.0)),
            },
            near=[{"pins": ["Y@A", "B.1"], "max": 1.0, "cost": 2.0}],
        )
        _, metrics, _ = self.evaluate(
            data, {"A": [0.0, 0.0, 0], "B": [10.0, 0.0, 0]})
        # Nearest Y pad on A is (8, 0), distance 2 from B.1 at (10, 0).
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

    def probe_problem(self, tp=("TP1", "EN"), size=(1.0, 1.0), **more):
        """A round test pad and U1, whose 5 V pad is 2 wide and 0.6 high."""
        return make_problem({
            tp[0]: make_part(pads=[[1, tp[1], 0, 0, *size]], x=(-20, 20), y=(-20, 20), **more),
            "U1": make_part(pads=[[1, "+5V", 0, 0, 2.0, 0.6], [2, "GND", 0, 5]], turns=[0, 90], **more),
        })

    def test_test_pad_stays_off_5_v(self):
        for gap, count in ((2.4, 1), (2.5, 0), (2.6, 0)):
            for turn, half in ((0, 1.0), (90, 0.3)):  # U1 turned: its pad is narrow along x
                _, _, problems = self.evaluate(self.probe_problem(), {"TP1": [half + gap + 0.5, 0.0, 0], "U1": [0.0, 0.0, turn]})
                self.assertEqual(len(problems), count, (gap, turn, problems))
        self.assertEqual(problems, [])
        _, _, problems = self.evaluate(self.probe_problem(), {"TP1": [2.0, 0.0, 0], "U1": [0.0, 0.0, 0]})
        self.assertEqual(problems, ["TP1: pad 1 is 0.50 mm from 5 V at U1.1, need 2.5"])
        for tp in (("TP1", "GND"), ("TP1", "+5V_PANEL"), ("R1", "EN")):  # the rule is not for these
            _, _, problems = self.evaluate(self.probe_problem(tp), {tp[0]: [2.0, 0.0, 0], "U1": [0.0, 0.0, 0]})
            self.assertEqual(problems, [], tp)

    def test_the_5_v_part_may_come_first(self):
        """Parts stand in the order of their names, so C1 is the first of its pair and U1 the second."""
        data = self.probe_problem()
        data["parts"]["C1"] = data["parts"].pop("U1")
        _, _, problems = self.evaluate(data, {"TP1": [2.0, 0.0, 0], "C1": [0.0, 0.0, 0]})
        self.assertEqual(problems, ["TP1: pad 1 is 0.50 mm from 5 V at C1.1, need 2.5"])

    def test_test_pad_moves_count_as_a_fresh_plan_does(self):
        """Also with one overlapping box at each part, which adds to the same pair."""
        data = self.probe_problem(boxes=[[-1, -1, 1, 1]])
        ev, _, _ = self.evaluate(data, {"TP1": [9.0, 0.0, 0], "U1": [0.0, 0.0, 0]})
        for x, count in ((1.0, 2), (3.0, 1), (4.0, 0), (1.5, 2)):
            ev.set_part("TP1", x, 0.0, 0)
            fresh, _, problems = self.evaluate(data, {"TP1": [x, 0.0, 0], "U1": [0.0, 0.0, 0]})
            self.assertEqual((ev.illegal_count, fresh.illegal_count, len(problems)), (count,) * 3, x)
            self.assertAlmostEqual(ev.penalty_score, fresh.penalty_score)

    def test_test_pad_without_a_size_is_an_error(self):
        with self.assertRaisesRegex(floorplan.ProblemError, "TP1: pad 1 needs its width and height"):
            self.load_problem(self.probe_problem(size=()))
        with self.assertRaisesRegex(floorplan.ProblemError, "size must be above 0"):
            self.load_problem(self.probe_problem(size=(0, 1)))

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

    def test_rule4_pads_in_out_board_coordinates_and_lists(self):
        data = make_problem(
            {"A": make_part(
                boxes=[],
                pads=[[1, None, 2.0, 1.0]],
                x=(0.0, 20.0), y=(0.0, 25.0), turns=[0, 90],
                pads_in=[[0.0, 0.0, 1.0, 1.0],
                         [10.0, 17.0, 12.0, 19.0]])},
            outline=[-50.0, -50.0, 50.0, 50.0],
        )
        # At turn 0 the pad is at (12, 21), outside both pads_in boxes.
        ev, _, problems = self.evaluate(data, {"A": [10.0, 20.0, 0]})
        self.assertEqual(ev.illegal_count, 1)
        self.assertIn("A", problems[0])
        # At turn 90 the pad is at (11, 18), inside the second box.
        ev2, _, problems2 = self.evaluate(data, {"A": [10.0, 20.0, 90]})
        self.assertEqual(ev2.illegal_count, 0)
        self.assertEqual(problems2, [])

        out_data = make_problem(
            {
                "A": make_part(
                    boxes=[], pads=[[1, None, 0.5, 0.5]],
                    x=(0.0, 0.0), y=(0.0, 0.0),
                    pads_out=[[0.0, 0.0, 1.0, 1.0],
                              [2.0, 2.0, 3.0, 3.0]]),
                "B": make_part(
                    boxes=[], pads=[[1, None, 0.5, 0.5]],
                    x=(0.0, 0.0), y=(0.0, 0.0)),
            },
            outline=[-10.0, -10.0, 10.0, 10.0],
        )
        ev3, _, problems3 = self.evaluate(
            out_data, {"A": [0.0, 0.0, 0], "B": [0.0, 0.0, 0]})
        # Only A's own pad counts against A's pads_out.
        self.assertEqual(ev3.illegal_count, 1)
        self.assertEqual(len(problems3), 1)
        self.assertIn("A", problems3[0])

        out_rot = make_problem(
            {"A": make_part(
                boxes=[], pads=[[1, None, 2.0, 1.0]],
                x=(0.0, 20.0), y=(0.0, 25.0), turns=[0, 90],
                pads_out=[10.0, 17.0, 12.0, 19.0])},
            outline=[-50.0, -50.0, 50.0, 50.0],
        )
        ev4, _, problems4 = self.evaluate(
            out_rot, {"A": [10.0, 20.0, 90]})
        self.assertEqual(ev4.illegal_count, 1)
        self.assertIn("A", problems4[0])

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

    def test_loose_parts_and_two_fixed_parts(self):
        data = make_problem(
            {
                "A": make_part(boxes=[[0, 0, 1, 1]], gap=0.5,
                               x=(0, 2), y=(0, 2), loose=True),
                "B": make_part(boxes=[[0, 0, 1, 1]], gap=0.5,
                               x=(0, 2), y=(0, 2)),
            },
            outline=[-10, -10, 10, 10],
        )
        ev, _, problems = self.evaluate(
            data, {"A": [0.0, 0.0, 0], "B": [1.2, 0.0, 0]})
        self.assertEqual(ev.illegal_count, 0)
        self.assertEqual(problems, [])

        data_no_loose = make_problem(
            {
                "A": make_part(boxes=[[0, 0, 1, 1]], gap=0.5,
                               x=(0, 2), y=(0, 2)),
                "B": make_part(boxes=[[0, 0, 1, 1]], gap=0.5,
                               x=(0, 2), y=(0, 2)),
            },
            outline=[-10, -10, 10, 10],
        )
        ev2, _, problems2 = self.evaluate(
            data_no_loose, {"A": [0.0, 0.0, 0], "B": [1.2, 0.0, 0]})
        self.assertEqual(ev2.illegal_count, 1)
        self.assertIn("A", problems2[0])

        fixed_overlap = make_problem(
            {
                "A": fixed_part(boxes=[[0, 0, 1, 1]], gap=1.0),
                "B": fixed_part(boxes=[[0, 0, 1, 1]], gap=1.0),
            },
            outline=[-10, -10, 10, 10],
        )
        ev3, _, problems3 = self.evaluate(
            fixed_overlap, {"A": [0.0, 0.0, 0], "B": [0.0, 0.0, 0]})
        self.assertEqual(ev3.illegal_count, 0)
        self.assertEqual(problems3, [])

    def test_free_edge_still_keeps_distance_to_window(self):
        data = make_problem(
            {"A": fixed_part(boxes=[[0, 0, 2, 2]], free_edge=True)},
            outline=[-10, -10, 10, 10], edge=1.0,
            windows=[[2.5, 0.0, 4.0, 2.0]],
        )
        ev, _, problems = self.evaluate(data, {"A": [0.0, 0.0, 0]})
        self.assertEqual(ev.illegal_count, 1)
        self.assertIn("A", problems[0])

    def test_penalty_grows_with_missing_distance(self):
        parts = {
            "A": make_part(boxes=[[0, 0, 1, 1]], gap=0.5,
                           x=(0, 2), y=(0, 2)),
            "B": make_part(boxes=[[0, 0, 1, 1]], gap=0.5,
                           x=(0, 2), y=(0, 2)),
        }
        data = make_problem(parts, outline=[-10, -10, 10, 10])
        shallow, _, _ = self.evaluate(
            data, {"A": [0.0, 0.0, 0], "B": [1.4, 0.0, 0]})
        deep, _, _ = self.evaluate(
            data, {"A": [0.0, 0.0, 0], "B": [0.5, 0.0, 0]})
        self.assertEqual(shallow.illegal_count, 1)
        self.assertEqual(deep.illegal_count, 1)
        self.assertGreater(deep.penalty_score, shallow.penalty_score)

        pad_data = make_problem(
            {"A": fixed_part(
                pads=[[1, None, 2.0, 0.0]],
                pads_in=[0.0, 0.0, 1.0, 1.0])},
            outline=[-10, -10, 10, 10],
        )
        pad_deep, _, _ = self.evaluate(
            pad_data, {"A": [0.0, 0.0, 0]})
        pad_data2 = make_problem(
            {"A": fixed_part(
                pads=[[1, None, 1.2, 0.0]],
                pads_in=[0.0, 0.0, 1.0, 1.0])},
            outline=[-10, -10, 10, 10],
        )
        pad_shallow, _, _ = self.evaluate(
            pad_data2, {"A": [0.0, 0.0, 0]})
        self.assertGreater(
            pad_deep.penalty_score, pad_shallow.penalty_score)

    def test_random_plan_matches_all_tokens(self):
        data = make_problem(
            {"A": fixed_part()},
            slots={"G": {
                "slots": {"S1": [], "S2": [], "S3": [], "S4": []},
                "tokens": {
                    "T1": {"nets": [], "allow": ["S1", "S2"]},
                    "T2": {"nets": [], "allow": ["S1", "S2"]},
                    "T3": {"nets": [], "allow": ["S2", "S3"]},
                    "T4": {"nets": [], "allow": ["S3", "S4"]},
                },
            }},
        )
        problem = self.load_problem(data)
        group = problem.slots["G"]
        for seed in range(100):
            plan = floorplan.random_plan(
                problem, floorplan.random.Random(seed))
            chosen = plan["slots"]["G"]
            self.assertEqual(set(chosen.values()), set(group.tokens))
            self.assertEqual(len(chosen), len(set(chosen.values())))
            for slot, token in chosen.items():
                allowed = group.tokens[token].allow
                self.assertTrue(allowed is None or slot in allowed)

        two_tokens = make_problem(
            {"A": fixed_part()},
            slots={"G": {
                "slots": {"S1": [], "S2": []},
                "tokens": {
                    "T1": {"nets": [], "allow": ["S1"]},
                    "T2": {"nets": [], "allow": ["S1", "S2"]},
                },
            }},
        )
        problem2 = self.load_problem(two_tokens)
        for seed in range(20):
            plan = floorplan.random_plan(
                problem2, floorplan.random.Random(seed))
            self.assertEqual(
                plan["slots"]["G"], {"S1": "T1", "S2": "T2"})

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


class JobRunnerTests(unittest.TestCase):
    def run_jobs_with(self, pipes, alive, jobs):
        ctx = FakeContext(pipes, alive)
        with mock.patch.object(
                floorplan.multiprocessing, "get_context",
                return_value=ctx):
            return floorplan._run_jobs("problem.json", jobs, 1)

    def test_result_queued_before_exit_is_kept(self):
        payload = {"index": 0, "seed": 1}
        results = self.run_jobs_with(
            [([False], [("ok", payload)])], [[False]],
            [{"index": 0}])
        self.assertEqual(results, [payload])

    def test_eof_without_message_reports_dead_seed(self):
        with self.assertRaises(RuntimeError) as cm:
            self.run_jobs_with(
                [([False], [])], [[False]], [{"index": 4}])
        self.assertIn("seed 4 died", str(cm.exception))

    def test_worker_error_after_exit_is_preserved(self):
        with self.assertRaises(RuntimeError) as cm:
            self.run_jobs_with(
                [([False], [("err", "seed 7 failed: boom")])],
                [[False]], [{"index": 7}])
        self.assertIn("boom", str(cm.exception))

    def test_recv_oserror_reports_seed(self):
        with self.assertRaises(RuntimeError) as cm:
            self.run_jobs_with(
                [([False], [], OSError("boom"))],
                [[False]], [{"index": 3}])
        self.assertIn("seed 3", str(cm.exception))
        self.assertIn("boom", str(cm.exception))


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
        rejected = 0
        for step in range(2500):
            kind = floorplan.MOVE_KINDS[step % len(floorplan.MOVE_KINDS)]
            progress = step / 2499.0
            undo = floorplan.apply_move(ev, kind, rng, progress)
            if undo:
                moved.add(kind)
            # Reject some moves to exercise the rollback path too.
            rejected_now = False
            if step % 3 == 1 and undo:
                floorplan.revert_move(ev, undo)
                rejected += 1
                rejected_now = True
            if rejected_now or step % 100 == 0 or step == 2499:
                fresh = floorplan.Evaluator(problem, ev.snapshot_state())
                self.assertLessEqual(
                    abs(ev.current_total() - fresh.current_total()), 1e-6,
                    (step, kind))
                self.assertAlmostEqual(
                    ev.wire_total, fresh.wire_total, places=6)
                self.assertAlmostEqual(
                    ev.near_total, fresh.near_total, places=6)
                self.assertAlmostEqual(
                    ev.far_total, fresh.far_total, places=6)
                self.assertAlmostEqual(
                    ev.penalty_score, fresh.penalty_score, places=6)
                inc, full = ev.metrics(), fresh.metrics()
                for key in ("wire", "near", "far", "total"):
                    self.assertAlmostEqual(
                        inc[key], full[key], places=6, msg=(step, kind, key))
                self.assertEqual(inc["crossings"], full["crossings"], step)
                self.assertEqual(ev.illegal_count, fresh.illegal_count, step)
                self.assertEqual(set(ev.all_problems()),
                                 set(fresh.all_problems()), step)
        self.assertEqual(moved, set(floorplan.MOVE_KINDS))
        self.assertGreater(rejected, 100)

    def test_start_plan_never_worse_and_heat_option(self):
        data = make_problem(
            {
                "A": make_part(
                    boxes=[[0, 0, 1, 1]], pads=[[1, "N", 0, 0]],
                    gap=0.5, x=(0, 10), y=(0, 0), turns=[0]),
                "B": fixed_part(
                    boxes=[[0, 0, 1, 1]], pads=[[1, "N", 0, 0]],
                    gap=0.5, x=(8, 8), y=(0, 0), turns=[0]),
            },
            outline=[-5, -5, 20, 10], edge=0.2,
        )
        problem_path = self.write_json(data, "start-problem.json")
        start_plan = {
            "place": {"A": [6.0, 0.0, 0], "B": [8.0, 0.0, 0]},
            "slots": {},
        }
        start_path = self.write_json(start_plan, "start-plan.json")
        problem = self.load_problem(data)
        start_ev = floorplan.Evaluator(problem, start_plan)
        start_total = start_ev.metrics()["total"]
        self.assertEqual(start_ev.metrics()["illegal"], 0)
        for label, extra in (("default", []), ("heat", ["--heat", "0.05"])):
            with self.subTest(label=label):
                out = self.dir / f"start-{label}"
                result = subprocess.run(
                    [sys.executable, str(FLOORPLAN), "search",
                     str(problem_path), "--out", str(out),
                     "--moves", "800", "--seeds", "1", "--jobs", "1",
                     "--seed", "5", "--keep", "1", "--start",
                     str(start_path), *extra],
                    capture_output=True, text=True,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                best = json.loads(
                    (out / "plan-01.json").read_text(encoding="utf-8"))
                self.assertEqual(best["metrics"]["illegal"], 0)
                self.assertLessEqual(
                    best["metrics"]["total"], start_total + 1e-6)

    def run_start_search(self, data, start, name, moves=50):
        problem_path = self.write_json(data, f"{name}-problem.json")
        start_path = self.write_json(start, f"{name}-start.json")
        out = self.dir / f"{name}-out"
        result = subprocess.run(
            [sys.executable, str(FLOORPLAN), "search",
             str(problem_path), "--out", str(out),
             "--moves", str(moves), "--seeds", "1", "--jobs", "1",
             "--seed", "5", "--keep", "1", "--start", str(start_path)],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(
            (out / "plan-01.json").read_text(encoding="utf-8"))

    def test_start_repairs_fixed_coordinate(self):
        data = make_problem({
            "A": make_part(boxes=[], x=(5.0, 5.0), y=(0.0, 10.0),
                           turns=[0]),
            "B": make_part(boxes=[], x=(0.0, 10.0), y=(5.0, 5.0),
                           turns=[0]),
        })
        best = self.run_start_search(
            data,
            {"place": {"A": [9.0, 1.0, 0], "B": [1.0, 9.0, 0]},
             "slots": {}},
            "start-fixed-coordinate")
        self.assertEqual(best["metrics"]["illegal"], 0)
        self.assertEqual(best["problems"], [])
        self.assertEqual(best["place"]["A"][0], 5.0)
        self.assertEqual(best["place"]["B"][1], 5.0)

    def test_start_repairs_fixed_turn(self):
        data = make_problem({
            "A": make_part(boxes=[], x=(0.0, 10.0), y=(0.0, 10.0),
                           turns=[0]),
        })
        best = self.run_start_search(
            data, {"place": {"A": [1.0, 1.0, 90]}, "slots": {}},
            "start-fixed-turn")
        self.assertEqual(best["metrics"]["illegal"], 0)
        self.assertEqual(best["problems"], [])

    def test_start_repairs_duplicate_and_missing_tokens(self):
        data = make_problem(
            {"A": fixed_part()},
            slots={"G": {
                "slots": {"S1": [], "S2": []},
                "tokens": {
                    "T1": {"nets": [], "allow": None},
                    "T2": {"nets": [], "allow": None},
                },
            }},
        )
        best = self.run_start_search(
            data,
            {"place": {"A": [0.0, 0.0, 0]},
             "slots": {"G": {"S1": "T1", "S2": "T1"}}},
            "start-duplicate-token")
        self.assertEqual(best["metrics"]["illegal"], 0)
        self.assertEqual(best["problems"], [])
        self.assertEqual(set(best["slots"]["G"].values()), {"T1", "T2"})

    def test_repair_start_leaves_legal_plan_and_rng_unchanged(self):
        data = make_problem(
            {
                "A": make_part(boxes=[], x=(5.0, 5.0), y=(0.0, 10.0),
                               turns=[0, 90]),
                "B": fixed_part(boxes=[]),
            },
            slots={"G": {
                "slots": {"S1": [], "S2": [], "S3": []},
                "tokens": {
                    "T1": {"nets": [], "allow": None},
                    "T2": {"nets": [], "allow": None},
                },
            }},
        )
        problem = self.load_problem(data)
        state = {
            "place": {"A": [5.0, 4.0, 90], "B": [0.0, 0.0, 0]},
            "slots": {"G": {"S1": "T1", "S2": "T2"}},
        }
        expected = json.loads(json.dumps(state))
        rng = floorplan.random.Random(123)
        before = rng.getstate()
        result = floorplan._repair_start_state(problem, state, rng)
        self.assertEqual(result, expected)
        self.assertEqual(rng.getstate(), before)

    def test_heat_defaults_and_override(self):
        data = make_problem(
            {"A": make_part(boxes=[[0, 0, 1, 1]],
                            x=(0, 5), y=(0, 5))},
            outline=[-5, -5, 10, 10], edge=0.5,
        )
        problem_path = self.write_json(data, "heat-problem.json")
        start_plan = {
            "place": {"A": [1.0, 1.0, 0]},
            "slots": {},
        }
        start_path = self.write_json(start_plan, "heat-plan.json")
        problem = self.load_problem(data)
        captured = []

        def fake_jobs(_problem_path, jobs, _max_workers):
            captured.append(jobs)
            return []

        parser = floorplan.build_parser()
        args = parser.parse_args([
            "search", str(problem_path), "--out", str(self.dir / "heat1"),
            "--moves", "10", "--seeds", "4", "--jobs", "2",
            "--start", str(start_path),
        ])
        with mock.patch.object(floorplan, "_run_jobs", side_effect=fake_jobs):
            floorplan.run_search(problem, str(problem_path), args)
        self.assertEqual(
            [job["heat"] for job in captured[0]],
            [0.01, 0.2, 0.01, 0.2])
        self.assertEqual(
            [job["use_start"] for job in captured[0]],
            [True, False, True, False])

        args2 = parser.parse_args([
            "search", str(problem_path), "--out", str(self.dir / "heat2"),
            "--moves", "10", "--seeds", "4", "--jobs", "2",
            "--start", str(start_path), "--heat", "0.35",
        ])
        with mock.patch.object(floorplan, "_run_jobs", side_effect=fake_jobs):
            floorplan.run_search(problem, str(problem_path), args2)
        self.assertEqual(
            [job["heat"] for job in captured[1]],
            [0.35, 0.35, 0.35, 0.35])

    def test_seconds_ends_in_time(self):
        data = make_problem(
            {
                "A": make_part(
                    boxes=[[0, 0, 1, 1]],
                    pads=[[1, "N", 0, 0], [2, "M", 1, 0]],
                    x=(0, 8), y=(0, 8), turns=[0, 90]),
                "B": fixed_part(
                    boxes=[[0, 0, 1, 1]],
                    pads=[[1, "N", 0, 0], [2, "M", 0, 0]]),
            },
            outline=[-5, -5, 15, 15], edge=0.5,
            cross={"cost": 2.0, "skip": []},
        )
        problem_path = self.write_json(data, "seconds.json")
        out = self.dir / "seconds-out"
        started = time.monotonic()
        result = subprocess.run(
            [sys.executable, str(FLOORPLAN), "search",
             str(problem_path), "--out", str(out),
             "--seconds", "0.4", "--seeds", "2", "--jobs", "2",
             "--keep", "1"],
            capture_output=True, text=True,
        )
        elapsed = time.monotonic() - started
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertLess(elapsed, 5.0)
        self.assertTrue((out / "plan-01.json").exists())
        self.assertTrue((out / "summary.md").exists())

    def test_written_plan_precision_and_score_matches(self):
        doc = floorplan._plan_json(
            {"place": {"A": [1.1234567890123, 2.9876543210987, 90.0]},
             "slots": {}},
            {"wire": 0.0, "crossings": 0, "near": 0.0, "far": 0.0,
             "total": 0.0, "illegal": 0},
            [],
        )
        self.assertEqual(doc["place"]["A"],
                         [1.1234567890123, 2.9876543210987, 90.0])

        data = make_problem(
            {
                "A": make_part(
                    boxes=[[0, 0, 1, 1]],
                    pads=[[1, "N", 0, 0], [2, "M", 1, 0]],
                    x=(0, 8), y=(0, 8), turns=[0, 90], gap=0.2),
                "B": fixed_part(
                    boxes=[[0, 0, 1, 1]],
                    pads=[[1, "N", 0, 0], [2, "M", 0, 0]]),
            },
            outline=[-5, -5, 15, 15], edge=0.5,
            cross={"cost": 2.0, "skip": []},
            near=[{"pins": ["N@A", "N@B"], "max": 1.0, "cost": 1.0}],
            far=[{"parts": ["A", "B"], "min": 5.0, "cost": 1.0}],
        )
        problem_path = self.write_json(data, "precision.json")
        out = self.dir / "precision-out"
        result = subprocess.run(
            [sys.executable, str(FLOORPLAN), "search",
             str(problem_path), "--out", str(out),
             "--moves", "300", "--seeds", "1", "--jobs", "1",
             "--keep", "1"],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        plan_path = out / "plan-01.json"
        plan_doc = json.loads(plan_path.read_text(encoding="utf-8"))
        score = subprocess.run(
            [sys.executable, str(FLOORPLAN), "score",
             str(problem_path), str(plan_path)],
            capture_output=True, text=True,
        )
        self.assertEqual(score.returncode, 0, score.stderr)
        total = None
        for line in score.stdout.splitlines():
            if line.startswith("total: "):
                total = float(line.split(":", 1)[1])
        self.assertIsNotNone(total)
        self.assertLessEqual(
            abs(total - plan_doc["metrics"]["total"]), 1e-6)

    def test_impossible_slot_assignment_exits_two(self):
        data = make_problem(
            {"A": fixed_part()},
            slots={"G": {
                "slots": {"S1": []},
                "tokens": {
                    "T1": {"nets": [], "allow": ["S1"]},
                    "T2": {"nets": [], "allow": ["S1"]},
                },
            }},
        )
        problem_path = self.write_json(data, "impossible-slots.json")
        plan_path = self.write_json(
            {"place": {"A": [0.0, 0.0, 0]}, "slots": {"G": {}}},
            "impossible-plan.json",
        )
        result = subprocess.run(
            [sys.executable, str(FLOORPLAN), "score",
             str(problem_path), str(plan_path)],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(len(result.stderr.strip().splitlines()), 1)
        self.assertIn("G", result.stderr)
        search = subprocess.run(
            [sys.executable, str(FLOORPLAN), "search",
             str(problem_path), "--out", str(self.dir / "impossible-out"),
             "--moves", "5", "--seeds", "1", "--jobs", "1"],
            capture_output=True, text=True,
        )
        self.assertEqual(search.returncode, 2)
        self.assertEqual(len(search.stderr.strip().splitlines()), 1)
        self.assertIn("G", search.stderr)

    def test_wrong_types_and_nonfinite_exit_two(self):
        good_data = make_problem(
            {"A": fixed_part()},
        )
        good_problem = self.write_json(good_data, "good-types.json")
        good_plan = self.write_json(
            {"place": {"A": [0.0, 0.0, 0]}, "slots": {}},
            "good-types-plan.json",
        )
        for field, bad in (
                ("wire.skip", "N"),
                ("wire.skip", [1]),
                ("wire.skip", None),
                ("cross.skip", {"N": 1}),
                ("cross.skip", [1]),
                ("cross.skip", None),
        ):
            with self.subTest(field=field, bad=bad):
                data = make_problem({"A": fixed_part()})
                if field == "wire.skip":
                    data["wire"]["skip"] = bad
                else:
                    data["cross"]["skip"] = bad
                path = self.write_json(data, None)
                result = subprocess.run(
                    [sys.executable, str(FLOORPLAN), "score",
                     str(path), str(good_plan)],
                    capture_output=True, text=True,
                )
                self.assertEqual(result.returncode, 2)
                self.assertEqual(
                    len(result.stderr.strip().splitlines()), 1)
                self.assertIn(field, result.stderr)
                self.assertNotIn("Traceback", result.stderr)

        bad_number = make_problem({"A": fixed_part()})
        bad_number["edge"] = float("nan")
        path = self.write_json(bad_number, "nan-edge.json")
        result = subprocess.run(
            [sys.executable, str(FLOORPLAN), "score",
             str(path), str(good_plan)],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(len(result.stderr.strip().splitlines()), 1)
        self.assertIn("edge", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

        for value in ("nan", "inf"):
            with self.subTest(seconds=value):
                result = subprocess.run(
                    [sys.executable, str(FLOORPLAN), "search",
                     str(good_problem), "--out",
                     str(self.dir / f"bad-seconds-{value}"),
                     "--seconds", value, "--seeds", "1", "--jobs", "1"],
                    capture_output=True, text=True,
                )
                self.assertEqual(result.returncode, 2)
                self.assertEqual(
                    len(result.stderr.strip().splitlines()), 1)
                self.assertIn("--seconds", result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_svg_view_includes_pads(self):
        data = make_problem(
            {"A": fixed_part(
                boxes=[[0, 0, 1, 1]], pads=[[1, "N", 40.0, 40.0]],
                x=(0, 0), y=(0, 0))},
            outline=[-5, -5, 5, 5], edge=0.0,
        )
        problem = self.load_problem(data)
        ev = floorplan.Evaluator(
            problem, {"place": {"A": [0.0, 0.0, 0]}, "slots": {}})
        svg_path = self.dir / "pads.svg"
        floorplan.render_svg(problem, ev, svg_path)
        text = svg_path.read_text(encoding="utf-8")
        svg_line = next(
            line for line in text.splitlines()
            if line.startswith("<svg"))
        view = [
            float(v) for v in
            svg_line.split("viewBox=\"", 1)[1].split("\"", 1)[0].split()
        ]
        vx, vy, vw, vh = view
        self.assertLessEqual(vx, 40.0)
        self.assertGreaterEqual(vx + vw, 40.0)
        self.assertLessEqual(vy, 40.0)
        self.assertGreaterEqual(vy + vh, 40.0)
        self.assertIn('class="pad"', text)

    def test_legal_plan_ranked_before_illegal_lower_total(self):
        data = make_problem(
            {
                "A": make_part(
                    boxes=[[0, 0, 1, 1]], pads=[[1, "N", 0, 0]],
                    gap=0.5, x=(0, 10), y=(0, 0), turns=[0]),
                "B": fixed_part(
                    boxes=[[0, 0, 1, 1]], pads=[[1, "N", 0, 0]],
                    gap=0.5, x=(0, 0), y=(0, 0), turns=[0]),
            },
            outline=[-2, -2, 15, 5], edge=0.2,
            anchors=["A"],
        )
        problem_path = self.write_json(data, "rank-problem.json")
        problem = self.load_problem(data)
        legal_state = {"place": {"A": [8.0, 0.0, 0], "B": [0.0, 0.0, 0]},
                       "slots": {}}
        illegal_state = {"place": {"A": [1.0, 0.0, 0], "B": [0.0, 0.0, 0]},
                         "slots": {}}

        def make_result(index, state):
            ev = floorplan.Evaluator(problem, state)
            return {
                "index": index,
                "seed": index + 1,
                "plan": state,
                "metrics": ev.metrics(),
                "problems": ev.all_problems(),
                "moves": 1,
                "elapsed": 2.0,
                "moves_per_second": 0.5,
            }

        illegal_result = make_result(0, illegal_state)
        legal_result = make_result(1, legal_state)
        self.assertEqual(illegal_result["metrics"]["illegal"], 1)
        self.assertEqual(legal_result["metrics"]["illegal"], 0)
        self.assertLess(
            illegal_result["metrics"]["total"],
            legal_result["metrics"]["total"])
        out = self.dir / "rank-out"
        args = floorplan.build_parser().parse_args([
            "search", str(problem_path), "--out", str(out),
            "--moves", "1", "--seeds", "2", "--jobs", "1",
            "--keep", "2",
        ])
        with mock.patch.object(
                floorplan, "_run_jobs",
                side_effect=lambda *_: [illegal_result, legal_result]):
            floorplan.run_search(problem, str(problem_path), args)
        first = json.loads(
            (out / "plan-01.json").read_text(encoding="utf-8"))
        second = json.loads(
            (out / "plan-02.json").read_text(encoding="utf-8"))
        self.assertEqual(first["metrics"]["illegal"], 0)
        self.assertEqual(second["metrics"]["illegal"], 1)
        self.assertLess(second["metrics"]["total"],
                        first["metrics"]["total"])

    def test_overflow_and_nonfinite_exit_two(self):
        good_problem = self.write_json(
            make_problem({"A": fixed_part()}), "overflow-good-problem.json")
        good_plan = self.write_json(
            {"place": {"A": [0.0, 0.0, 0]}, "slots": {}},
            "overflow-good-plan.json")
        huge = 10 ** 350
        for label, value in (("huge", huge),
                             ("inf", float("inf")),
                             ("nan", float("nan"))):
            with self.subTest(problem_edge=label):
                data = make_problem({"A": fixed_part()})
                data["edge"] = value
                path = self.write_json(data, None)
                result = subprocess.run(
                    [sys.executable, str(FLOORPLAN), "score",
                     str(path), str(good_plan)],
                    capture_output=True, text=True)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(
                    len(result.stderr.strip().splitlines()), 1)
                self.assertIn("edge", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
            with self.subTest(plan_origin=label):
                path = self.write_json(
                    {"place": {"A": [value, 0.0, 0]}, "slots": {}}, None)
                result = subprocess.run(
                    [sys.executable, str(FLOORPLAN), "score",
                     str(good_problem), str(path)],
                    capture_output=True, text=True)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(
                    len(result.stderr.strip().splitlines()), 1)
                self.assertIn("A", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
        for axis in ("x", "y"):
            with self.subTest(problem_origin=axis):
                data = make_problem(
                    {"A": fixed_part(**{axis: (huge, huge)})})
                path = self.write_json(data, None)
                result = subprocess.run(
                    [sys.executable, str(FLOORPLAN), "score",
                     str(path), str(good_plan)],
                    capture_output=True, text=True)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(
                    len(result.stderr.strip().splitlines()), 1)
                self.assertIn("A", result.stderr)
                self.assertIn(axis, result.stderr)
                self.assertNotIn("Traceback", result.stderr)
        path = self.write_json(
            {"place": {"A": [0.0, huge, 0]}, "slots": {}}, None)
        result = subprocess.run(
            [sys.executable, str(FLOORPLAN), "score",
             str(good_problem), str(path)],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(len(result.stderr.strip().splitlines()), 1)
        self.assertIn("A", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_negative_cross_cost_exit_two_zero_valid(self):
        data = make_problem(
            {"A": fixed_part(pads=[[1, "N", 0.0, 0.0]])},
            cross={"cost": -1.0, "skip": []},
        )
        problem_path = self.write_json(data, "negative-cross.json")
        plan_path = self.write_json(
            {"place": {"A": [0.0, 0.0, 0]}, "slots": {}},
            "negative-cross-plan.json")
        score = subprocess.run(
            [sys.executable, str(FLOORPLAN), "score",
             str(problem_path), str(plan_path)],
            capture_output=True, text=True)
        self.assertEqual(score.returncode, 2)
        self.assertEqual(len(score.stderr.strip().splitlines()), 1)
        self.assertIn("cross.cost", score.stderr)
        self.assertNotIn("Traceback", score.stderr)
        search = subprocess.run(
            [sys.executable, str(FLOORPLAN), "search",
             str(problem_path), "--out", str(self.dir / "negative-cross-out"),
             "--moves", "5", "--seeds", "1", "--jobs", "1"],
            capture_output=True, text=True)
        self.assertEqual(search.returncode, 2)
        self.assertEqual(len(search.stderr.strip().splitlines()), 1)
        self.assertIn("cross.cost", search.stderr)
        self.assertNotIn("Traceback", search.stderr)

        zero_problem = self.write_json(
            make_problem(
                {"A": fixed_part(pads=[[1, "N", 0.0, 0.0]])},
                cross={"cost": 0.0, "skip": []}),
            "zero-cross.json")
        score_zero = subprocess.run(
            [sys.executable, str(FLOORPLAN), "score",
             str(zero_problem), str(plan_path)],
            capture_output=True, text=True)
        self.assertEqual(score_zero.returncode, 0, score_zero.stderr)
        search_zero = subprocess.run(
            [sys.executable, str(FLOORPLAN), "search",
             str(zero_problem), "--out", str(self.dir / "zero-cross-out"),
             "--moves", "5", "--seeds", "1", "--jobs", "1"],
            capture_output=True, text=True)
        self.assertEqual(search_zero.returncode, 0, search_zero.stderr)

    def test_output_cleanup_preserves_unrelated_and_input_files(self):
        data = make_problem(
            {"A": make_part(
                boxes=[[0, 0, 1, 1]],
                x=(0.0, 100.0), y=(0.0, 0.0), turns=[0])},
            outline=[-100, -100, 300, 100], edge=0.0,
            anchors=["A"],
        )
        problem_path = self.write_json(data, "cleanup-problem.json")
        start_text = json.dumps(
            {"place": {"A": [50.0, 0.0, 0]}, "slots": {}},
            indent=2, sort_keys=True) + "\n"
        outs = [self.dir / "cleanup-a", self.dir / "cleanup-b"]
        for out in outs:
            out.mkdir()
            (out / "plan-notes.json").write_text(
                '{"note": "keep me"}\n', encoding="utf-8")
            (out / "plan-personal.svg").write_text(
                "<svg>keep me</svg>\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(FLOORPLAN), "search",
                 str(problem_path), "--out", str(out),
                 "--moves", "0", "--seeds", "3", "--jobs", "1",
                 "--seed", "1", "--keep", "3"],
                capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                sorted(p.name for p in out.glob("plan-[0-9][0-9].json")),
                ["plan-01.json", "plan-02.json", "plan-03.json"])
            self.assertEqual(
                (out / "plan-notes.json").read_text(encoding="utf-8"),
                '{"note": "keep me"}\n')
            self.assertEqual(
                (out / "plan-personal.svg").read_text(encoding="utf-8"),
                "<svg>keep me</svg>\n")
        for name in ("plan-01.json", "plan-02.json", "plan-03.json",
                     "plan-01.svg", "plan-02.svg", "plan-03.svg"):
            self.assertEqual(
                (outs[0] / name).read_bytes(),
                (outs[1] / name).read_bytes(), name)
        for out in outs:
            (out / "plan-99.json").write_text(start_text, encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(FLOORPLAN), "search",
                 str(problem_path), "--out", str(out),
                 "--moves", "0", "--seeds", "1", "--jobs", "1",
                 "--seed", "1", "--keep", "3",
                 "--start", str(out / "plan-99.json")],
                capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            names = sorted(
                p.name for p in out.glob("plan-[0-9][0-9].json"))
            self.assertEqual(names, ["plan-01.json", "plan-99.json"])
            self.assertFalse((out / "plan-02.svg").exists())
            self.assertFalse((out / "plan-03.svg").exists())
            self.assertEqual(
                (out / "plan-99.json").read_text(encoding="utf-8"),
                start_text)
            self.assertEqual(
                (out / "plan-notes.json").read_text(encoding="utf-8"),
                '{"note": "keep me"}\n')
            self.assertEqual(
                (out / "plan-personal.svg").read_text(encoding="utf-8"),
                "<svg>keep me</svg>\n")
        self.assertEqual(
            (outs[0] / "plan-01.json").read_bytes(),
            (outs[1] / "plan-01.json").read_bytes())
        self.assertEqual(
            (outs[0] / "plan-01.svg").read_bytes(),
            (outs[1] / "plan-01.svg").read_bytes())

    def test_output_cleanup_preserves_problem_file_in_output(self):
        data = make_problem(
            {"A": make_part(boxes=[], x=(0.0, 10.0), y=(0.0, 0.0),
                            turns=[0])},
        )
        out = self.dir / "protected-problem"
        out.mkdir()
        problem_path = out / "plan-08.json"
        problem_text = json.dumps(data, indent=2, sort_keys=True) + "\n"
        problem_path.write_text(problem_text, encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(FLOORPLAN), "search",
             str(problem_path), "--out", str(out),
             "--moves", "10", "--seeds", "1", "--jobs", "1",
             "--seed", "1", "--keep", "1"],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(problem_path.exists())
        self.assertEqual(
            problem_path.read_text(encoding="utf-8"), problem_text)
        self.assertTrue((out / "plan-01.json").exists())

    def test_huge_integer_digits_exit_two(self):
        good_problem = self.write_json(
            make_problem({"A": fixed_part()}),
            "digits-good-problem.json")
        good_plan = self.write_json(
            {"place": {"A": [0.0, 0.0, 0]}, "slots": {}},
            "digits-good-plan.json")
        digits = "9" * 5001
        problem_text = json.dumps(make_problem({"A": fixed_part()}))
        needle = '"edge": 0.0'
        self.assertIn(needle, problem_text)
        problem_path = self.dir / "digits-problem.json"
        problem_path.write_text(
            problem_text.replace(needle, f'"edge": {digits}', 1),
            encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(FLOORPLAN), "score",
             str(problem_path), str(good_plan)],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(len(result.stderr.strip().splitlines()), 1)
        self.assertIn("digits-problem.json", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

        plan_path = self.dir / "digits-plan.json"
        plan_path.write_text(
            '{"place": {"A": [' + digits + ', 0.0, 0]}, "slots": {}}',
            encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(FLOORPLAN), "score",
             str(good_problem), str(plan_path)],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(len(result.stderr.strip().splitlines()), 1)
        self.assertIn("digits-plan.json", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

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
