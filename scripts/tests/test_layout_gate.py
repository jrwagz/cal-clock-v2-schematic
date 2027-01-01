# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Unit tests for score/gate.py and the LAYOUT job of check.py. Only PlantedFaultTests needs KiCad."""

import io
import math
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS / "score"))
sys.path.insert(0, str(SCRIPTS))

import check  # noqa: E402
import gate  # noqa: E402
import report  # noqa: E402

# Today's measured board.
TODAY = {
    "bare_pct": 1.5,
    "cut_mm": 6.8,
    "plane_pct": 94.9,
    "ground_pieces": 1,
    "module_pct": 94.0,
    "cap_gnd_mm": 0.6,
    "cap_gnd_vias": 5,
    "cap_way": 2.08,
    "usb_bare_mm": 0.0,
    "usb_vias": 0,
    "clk_bare_mm": 0.0,
    "clk_vias": 0,
}

# Every blocking key, its report label and its limit, written out by hand.
BLOCKING = (
    ("bare_pct", "Signals without facing ground", ("at most", 5)),
    ("cut_mm", "Longest cut in the ground", ("at most", 15)),
    ("plane_pct", "Largest piece of the ground plane", ("at least", 90)),
    ("ground_pieces", "Separate pieces of ground", ("exactly", 1)),
    ("module_pct", "Ground under the radio module", ("at least", 90)),
    ("cap_gnd_mm", "Farthest ground via from a supply capacitor or its chip", ("at most", 1)),
    ("cap_gnd_vias", "Fewest joined ground vias at C2, C9, D1, U4 and U5", ("at least", 2)),
    ("cap_way", "Longest way from a supply capacitor to its pin", ("at most", 2.5)),
    ("usb_bare_mm", "USB without facing ground", ("at most", 2)),
    ("usb_vias", "USB vias", ("at most", 0)),
    ("clk_bare_mm", "Panel clock without facing ground", ("at most", 2)),
    ("clk_vias", "Panel clock vias", ("at most", 1)),
)


def values(**changes):
    out = dict(TODAY)
    out.update(changes)
    return out


def message(label, value, rule):
    kind, bound = rule
    return f"layout: {label}: {value:g}, need {kind} {bound:g}"


class LimitFindingsTests(unittest.TestCase):
    def test_blocking_is_exactly_these_keys(self):
        self.assertEqual(gate.BLOCKING, tuple(key for key, _, _ in BLOCKING))

    def test_every_blocking_key_exists_with_a_limit_in_report_checks(self):
        for key, label, rule in BLOCKING:
            with self.subTest(key=key):
                specs = [c for c in report.CHECKS if c["key"] == key]
                self.assertEqual(len(specs), 1)
                self.assertEqual(specs[0]["label"], label)
                self.assertEqual(specs[0]["limit"], rule)
                self.assertIsNotNone(specs[0]["limit"])

    def test_today_passes(self):
        self.assertEqual(gate.limit_findings(values()), [])

    def test_issue_examples(self):
        self.assertEqual(
            gate.limit_findings(values(cap_gnd_mm=1.4)),
            ["layout: Farthest ground via from a supply capacitor or its chip: 1.4, need at most 1"],
        )
        self.assertEqual(
            gate.limit_findings(values(usb_bare_mm=2.5)),
            ["layout: USB without facing ground: 2.5, need at most 2"],
        )
        self.assertEqual(
            gate.limit_findings(values(ground_pieces=2)),
            ["layout: Separate pieces of ground: 2, need exactly 1"],
        )
        self.assertEqual(gate.limit_findings(values(plane_pct=90.0)), [])

    def test_missing_or_none_values(self):
        self.assertEqual(
            gate.limit_findings(values(bare_pct=None)),
            ["layout: Signals without facing ground: not measured"],
        )
        vals = values()
        del vals["clk_vias"]
        self.assertEqual(
            gate.limit_findings(vals),
            ["layout: Panel clock vias: not measured"],
        )

    def test_non_blocking_checks_are_ignored(self):
        self.assertEqual(
            gate.limit_findings(values(top_y=1.0, edge_mm=30, noise_pct=200)),
            [],
        )

    def test_each_limit_inside_and_outside(self):
        for key, label, rule in BLOCKING:
            kind, bound = rule
            with self.subTest(key=key, side="inside"):
                self.assertEqual(gate.limit_findings(values(**{key: bound})), [])
            if kind == "at most":
                if bound > 0:
                    tighter = bound - 0.01
                    with self.subTest(key=key, side="tighter"):
                        self.assertEqual(gate.limit_findings(values(**{key: tighter})), [])
                if key in ("usb_vias", "clk_vias"):
                    outside = bound + 1
                else:
                    outside = bound + 0.01
                with self.subTest(key=key, side="outside"):
                    self.assertEqual(
                        gate.limit_findings(values(**{key: outside})),
                        [message(label, outside, rule)],
                    )
            elif kind == "at least":
                with self.subTest(key=key, side="tighter"):
                    self.assertEqual(gate.limit_findings(values(**{key: bound + 0.01})), [])
                outside = bound - 0.01
                with self.subTest(key=key, side="outside"):
                    self.assertEqual(
                        gate.limit_findings(values(**{key: outside})),
                        [message(label, outside, rule)],
                    )
            elif kind == "exactly":
                for outside in (bound - 1, bound + 1):
                    with self.subTest(key=key, side="outside", value=outside):
                        self.assertEqual(
                            gate.limit_findings(values(**{key: outside})),
                            [message(label, outside, rule)],
                        )
            else:
                self.fail(f"unknown limit kind: {kind}")

    def test_every_key_none_or_missing_is_a_finding(self):
        for key, label, _ in BLOCKING:
            with self.subTest(key=key, case="none"):
                self.assertEqual(
                    gate.limit_findings(values(**{key: None})),
                    [f"layout: {label}: not measured"],
                )
            with self.subTest(key=key, case="missing"):
                vals = values()
                del vals[key]
                self.assertEqual(
                    gate.limit_findings(vals),
                    [f"layout: {label}: not measured"],
                )

    def test_every_missing_table_entry_is_a_finding(self):
        for key, _, _ in BLOCKING:
            remaining = tuple(c for c in report.CHECKS if c["key"] != key)
            with self.subTest(key=key), mock.patch.object(report, "CHECKS", remaining):
                self.assertEqual(
                    gate.limit_findings(values()),
                    [f"layout: {key}: not in report.CHECKS"],
                )

    def test_every_missing_limit_is_a_finding(self):
        for key, label, _ in BLOCKING:
            changed = tuple(dict(c, limit=None) if c["key"] == key else c for c in report.CHECKS)
            with self.subTest(key=key), mock.patch.object(report, "CHECKS", changed):
                self.assertEqual(
                    gate.limit_findings(values()),
                    [f"layout: {label}: no limit in report.CHECKS"],
                )


class MeasureTests(unittest.TestCase):
    def test_ground_via_finding_uses_the_measured_distance(self):
        got = gate.measure(
            {},
            measure_fn=lambda geometry: values(),
            ground_via=lambda geometry: [1.4, "J1.A12"],
            capacitor_way=lambda geometry: (2.08, "C12 to D2.1"),
            ground_vias=lambda geometry: (5, "U5.10"),
        )
        self.assertEqual(
            gate.limit_findings(got),
            ["layout: Farthest ground via from a supply capacitor or its chip: 1.4 (J1.A12), need at most 1"],
        )

    def test_missing_ground_pad_or_via_is_a_finding(self):
        got = gate.measure(
            {},
            measure_fn=lambda geometry: values(),
            ground_via=lambda geometry: None,
            capacitor_way=lambda geometry: (2.08, "C12 to D2.1"),
            ground_vias=lambda geometry: (5, "U5.10"),
        )
        self.assertEqual(
            gate.limit_findings(got),
            ["layout: Farthest ground via from a supply capacitor or its chip: not measured"],
        )

    def test_the_ground_vias_say_where(self):
        lost = [None, "C2.2 has no joined ground via"]
        for near, count, want in (
            ([0.6, "U2.2"], (1, "C2.2, U4.10"), ["layout: Fewest joined ground vias at C2, C9, D1, U4 and U5: 1 (C2.2, U4.10), need at least 2"]),
            ([0.6, "U2.2"], (2, "C2.2"), []),
            ([0.6, "U2.2"], (None, None), ["layout: Fewest joined ground vias at C2, C9, D1, U4 and U5: not measured"]),
            (lost, (5, "U5.10"), ["layout: Farthest ground via from a supply capacitor or its chip: C2.2 has no joined ground via"]),
        ):
            with self.subTest(near=near, count=count):
                got = gate.measure({}, lambda g: values(), lambda g: near, lambda g: (2.08, "C12 to D2.1"), lambda g: count)
                self.assertEqual(gate.limit_findings(got), want)

    def test_capacitor_way_says_where(self):
        for way, want in (
            ((22.98, "C4 to U2.3"), "22.98 (C4 to U2.3), need at most 2.5"),
            ((None, "C4 has no way to U2.3"), "C4 has no way to U2.3"),
            ((None, None), "not measured"),
        ):
            with self.subTest(way):
                got = gate.measure({}, measure_fn=lambda g: values(), ground_via=lambda g: [0.6, "C1"], capacitor_way=lambda g: way, ground_vias=lambda g: (5, "U5.10"))
                self.assertEqual(gate.limit_findings(got), [f"layout: Longest way from a supply capacitor to its pin: {want}"])

    def test_missing_net_is_a_finding(self):
        missing = values(usb_bare_mm=None, usb_vias=None, clk_bare_mm=None, clk_vias=None)
        got = gate.measure(
            {},
            measure_fn=lambda geometry: missing,
            ground_via=lambda geometry: [0.6, "C1"],
            capacitor_way=lambda geometry: (2.08, "C12 to D2.1"),
            ground_vias=lambda geometry: (5, "U5.10"),
        )
        self.assertEqual(
            gate.limit_findings(got),
            [
                "layout: USB without facing ground: not measured",
                "layout: USB vias: not measured",
                "layout: Panel clock without facing ground: not measured",
                "layout: Panel clock vias: not measured",
            ],
        )


class MainTests(unittest.TestCase):
    def _board(self, tmp):
        board = Path(tmp) / "calclock.kicad_pcb"
        board.write_text("")
        board.with_suffix(".kicad_pro").write_text("")
        board.with_suffix(".kicad_dru").write_text("")
        return board

    def test_missing_board_exits_nonzero(self):
        with tempfile.TemporaryDirectory() as tmp:
            board = Path(tmp) / "missing.kicad_pcb"
            with self.assertRaises(SystemExit) as caught:
                gate.main([str(board)])
            self.assertNotEqual(caught.exception.code, 0)

    def test_geometry_failure_exits_nonzero(self):
        with tempfile.TemporaryDirectory() as tmp:
            board = self._board(tmp)
            with mock.patch.object(gate, "run", side_effect=SystemExit("FAILED")):
                with self.assertRaises(SystemExit) as caught:
                    gate.main([str(board)])
            self.assertNotEqual(caught.exception.code, 0)

    def test_prints_findings_and_returns_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            board = self._board(tmp)

            def fake_run(*cmd):
                (Path(cmd[-1]) / "geometry.json").write_text("{}")
                return 0, ""

            out = io.StringIO()
            with mock.patch.object(gate, "run", fake_run), mock.patch.object(
                gate, "measure", lambda geometry: values(cap_gnd_mm=1.4)
            ), redirect_stdout(out):
                gate.main([str(board)])
            self.assertEqual(
                out.getvalue(),
                "layout: Farthest ground via from a supply capacitor or its chip: 1.4, need at most 1\n",
            )

    def test_prints_nothing_when_all_limits_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            board = self._board(tmp)

            def fake_run(*cmd):
                (Path(cmd[-1]) / "geometry.json").write_text("{}")
                return 0, ""

            out = io.StringIO()
            with mock.patch.object(gate, "run", fake_run), mock.patch.object(
                gate, "measure", lambda geometry: values()
            ), redirect_stdout(out):
                gate.main([str(board)])
            self.assertEqual(out.getvalue(), "")


class LayoutJobTests(unittest.TestCase):
    def test_runs_gate_and_keeps_layout_lines(self):
        board = Path("calclock.kicad_pcb")
        text = "noise\nlayout: a: 1, need at most 0\nother: b\nlayout: c: 2, need at least 1\n"
        with mock.patch.object(check, "run", return_value=(0, text)) as run:
            got = check.layout(board)
        run.assert_called_once_with("uv", "run", "-q", check.HERE / "score" / "gate.py", board)
        self.assertEqual(
            got,
            ["layout: a: 1, need at most 0", "layout: c: 2, need at least 1"],
        )

    def test_failed_gate_run_stops_check(self):
        board = Path("calclock.kicad_pcb")
        with mock.patch.object(check, "run", side_effect=SystemExit("FAILED")) as run:
            with self.assertRaises(SystemExit):
                check.layout(board)
        run.assert_called_once_with("uv", "run", "-q", check.HERE / "score" / "gate.py", board)


class PlantedFaultTests(unittest.TestCase):
    """The board of this repository with one of the two ground vias at C9.2 removed."""

    def test_one_via_less_at_c9_is_a_finding(self):
        try:
            subprocess.run([check.KPY, "-c", "import pcbnew"], check=True, capture_output=True)
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("KiCad's Python is not here")
        source = SCRIPTS.parent / "calclock.kicad_pcb"
        text = source.read_text()
        foot = next(f for f in re.findall(r"(?ms)^\t\(footprint .*?^\t\)", text) if '"Reference" "C9"' in f)
        middle = [float(v) for v in re.search(r"(?m)^\t\t\(at (\S+) ([^\s)]+)", foot).groups()]
        vias = [v for v in re.findall(r"(?ms)^\t\(via\n.*?^\t\)\n", text) if '(net "GND")' in v]
        vias = [v for v in vias if math.dist(middle, map(float, re.search(r"\(at (\S+) ([^\s)]+)", v).groups())) < 2]
        self.assertEqual(len(vias), 2, "ground vias within 2 mm of C9")
        for via in vias:
            with self.subTest(via), tempfile.TemporaryDirectory() as tmp:
                board = Path(tmp) / source.name
                for kind in (".kicad_pro", ".kicad_dru"):
                    shutil.copy(source.with_suffix(kind), tmp)
                board.write_text(text.replace(via, ""))
                want = ["layout: Fewest joined ground vias at C2, C9, D1, U4 and U5: 1 (C9.2), need at least 2"]
                self.assertEqual(check.layout(board), want)


if __name__ == "__main__":
    unittest.main()
