# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Unit tests for fab_outputs.py BOM and order checks."""

import re
import sys
import tempfile
import types
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import yaml  # noqa: E402

import cost_report  # noqa: E402
import fab_outputs  # noqa: E402
import order_check  # noqa: E402
import release  # noqa: E402
from check import ROOT  # noqa: E402

ROWS = [{"Designator": "R1, R2", "LCSC Part #": "C1"}, {"Designator": "TP1", "LCSC Part #": "-"}]


class FabOutputsTests(unittest.TestCase):
    def test_compare_ignores_test_pads(self):
        self.assertEqual(
            fab_outputs.compare({"R1": "C1", "R2": "C1"}, ROWS, {"R1", "R2"}),
            ([], {"TP1"}),
        )

    def test_compare_reports_placed_not_in_bom(self):
        self.assertEqual(
            fab_outputs.compare({"R1": "C1", "R2": "C1"}, ROWS, {"R1", "R2", "R9"}),
            (["R9: placed but not in BOM.md"], {"TP1"}),
        )

    def test_compare_reports_in_bom_not_placed(self):
        rows = ROWS + [{"Designator": "R3", "LCSC Part #": "C3"}]
        self.assertEqual(
            fab_outputs.compare({"R1": "C1", "R2": "C1", "R3": "C3"}, rows, {"R1", "R2"}),
            (["R3: in BOM.md but not placed"], {"TP1"}),
        )

    def test_compare_allows_unplaced_by_hand_part(self):
        by_hand = sorted(fab_outputs.BY_HAND)[0]
        rows = [{"Designator": by_hand, "LCSC Part #": "C1"}]
        self.assertEqual(fab_outputs.compare({by_hand: "C1"}, rows, set()), ([], set()))

    def test_bom_md_rejects_wrong_quantity(self):
        with self.assertRaises(AssertionError) as caught:
            fab_outputs.bom_md("| 2 | R1 | a | b | C1 |\n")
        self.assertTrue(str(caught.exception).startswith("BOM.md: quantity 2"))

    def test_bom_md_requires_part_rows(self):
        with self.assertRaises(AssertionError) as caught:
            fab_outputs.bom_md("nothing")
        self.assertEqual(str(caught.exception), "BOM.md: no part rows found")

    def test_jlc_names_decodes_a_quoted_name(self):
        text = '  C1:\n    mpn: A-B(C)\n    package: "SMD,P=1mm,Surface Mount\\uFF0CRight Angle"\n    class: Extended\n'
        self.assertEqual(fab_outputs.jlc_names(text), {"C1": ("A-B(C)", "SMD,P=1mm,Surface Mount\uff0cRight Angle")})

    def test_no_sign_outside_ascii_in_the_comment_column(self):
        text = '  C1:\n    mpn: "SMD8530-16\\u03A9"\n    package: SMD\n    class: Extended\n'
        self.assertEqual(fab_outputs.order_rows({"BZ1": "C1"}, fab_outputs.jlc_names(text)), [["SMD8530-16", "BZ1", "SMD", "C1", 1]])
        rows = fab_outputs.order_rows(fab_outputs.bom_md(), fab_outputs.jlc_names((ROOT / "cost/parts.yaml").read_text()))
        self.assertEqual([r[0] for r in rows if not r[0] or not r[0].isascii()], [])

    def test_order_rows_requires_part_names(self):
        with self.assertRaises(SystemExit) as caught:
            fab_outputs.order_rows({"R1": "C1"}, {})
        self.assertIn("No JLCPCB model and package in cost/parts.yaml for ['C1']", str(caught.exception))

    def test_plot_refills_the_pours(self):
        self.assertIn("-f", self.plot(["calclock.zip"]).args)

    def plot(self, files):
        with (tempfile.TemporaryDirectory() as tmp, mock.patch.object(fab_outputs, "run", return_value=(0, "why")) as run,
              mock.patch.object(fab_outputs, "tool"), mock.patch.object(fab_outputs.os, "chdir")):  # fmt: skip
            (Path(tmp) / "production").mkdir()
            for name in files:
                (Path(tmp) / "production" / name).touch()
            fab_outputs.plot(Path(tmp) / "calclock.kicad_pcb")
        return run.call_args

    def test_plot_stops_when_the_tool_fails(self):
        # The tool exits with 0 after an error. run() stops on another exit code, unless it gets check=False.
        with self.assertRaises(SystemExit) as caught:
            self.plot([])
        self.assertIn("why\nFAILED", str(caught.exception))
        self.assertTrue(self.plot(["calclock.zip"]).kwargs.get("check", True))

    def test_thin_silkscreen_lines_get_wider_and_stay_clear_of_pads(self):
        mm = 1_000_000
        point = lambda x, y: types.SimpleNamespace(x=x, y=y)

        class Shape:
            """A drawing. near: the pads that it is too close to."""

            def __init__(self, layer="F", width=0.12, start=(0, 0), end=(9, 9), kind="line", near=()):
                self.layer, self.width, self.kind, self.near = layer, round(width * mm), kind, near
                self.start, self.end = (point(round(x * mm), round(y * mm)) for x, y in (start, end))

            GetLayer = lambda self: self.layer
            GetWidth = lambda self: self.width
            GetShape = lambda self: self.kind
            GetStart = lambda self: self.start
            GetEnd = lambda self: self.end
            GetEffectiveShape = lambda self: mock.Mock(Collide=lambda pad, least: pad in self.near and least == 150000)
            SetWidth = lambda self, v: setattr(self, "width", v)
            SetStart = lambda self, v: setattr(self, "start", v)
            SetEnd = lambda self, v: setattr(self, "end", v)

        def pad(name, *sides):
            edges = dict(zip(("GetLeft", "GetTop", "GetRight", "GetBottom"), (lambda v=round(v * mm): v for v in sides)))
            return types.SimpleNamespace(IsOnLayer=lambda side: side == "F.Cu", GetEffectiveShape=lambda side: name, GetBoundingBox=lambda: types.SimpleNamespace(**edges))

        ring = Shape(end=(0.72, 0), kind="circle", near=["TP"])
        line = Shape(start=(5, 1.22), end=(5, 2.78), near=["A", "B"])  # between two pads, 0.22 from each
        far, back, filled, wide, copper = Shape(), Shape("B"), Shape(width=0), Shape(width=0.2), Shape("Cu")
        text = mock.Mock()  # not a PCB_SHAPE
        pads = [pad("TP", -0.5, -0.5, 0.5, 0.5), pad("A", 4, 0, 6, 1), pad("B", 4, 3, 6, 4)]
        part = types.SimpleNamespace(GraphicalItems=lambda: [ring, line, text, back])
        board = types.SimpleNamespace(GetDrawings=lambda: [far, filled, wide, copper], GetFootprints=lambda: [part], GetPads=lambda: pads)
        pcbnew = types.SimpleNamespace(
            PLOT_CONTROLLER=mock.Mock(), PCB_SHAPE=Shape, F_SilkS="F", B_SilkS="B", F_Cu="F.Cu", B_Cu="B.Cu", SHAPE_T_SEGMENT="line",
            SHAPE_T_CIRCLE="circle", FromMM=lambda v: round(v * mm), VECTOR2I=point)  # fmt: skip
        fakes = {"pcbnew": pcbnew, "plugins": mock.MagicMock(), "plugins.process": mock.MagicMock()}
        code = {}
        with mock.patch.dict(sys.modules, fakes), mock.patch("runpy.run_module"):
            exec(fab_outputs.GERBERS, code)
        code["widen"](board)
        self.assertEqual([d.width for d in (ring, line, far, back)], [150000] * 4)
        self.assertEqual([d.width for d in (filled, wide, copper)], [0, 200000, 120000])
        text.SetWidth.assert_not_called()
        at = lambda p: (p.x / mm, p.y / mm)
        self.assertEqual((at(ring.start), at(ring.end)), ((0, 0), (0.74, 0)))
        self.assertEqual((at(line.start), at(line.end)), ((5, 1.24), (5, 2.76)))
        self.assertEqual((at(far.start), at(far.end)), ((0, 0), (9, 9)))

    def refill(self, fills):
        """Run GERBERS on a board with two pours that have old copper, and a rule area. fills: the pours that the refill fills."""

        class Zone:
            def __init__(self, name):
                self.name, self.copper = name, name != "RULE"

            def GetIsRuleArea(self):
                return self.name == "RULE"

            def GetZoneName(self):
                return self.name

            def GetLayerSet(self):
                return mock.Mock(Seq=lambda: [0])

            def HasFilledPolysForLayer(self, layer):
                return True  # as KiCad 10 does for an empty pour

            def GetFilledPolysList(self, layer):
                return mock.Mock(OutlineCount=lambda: int(self.copper))

            def UnFill(self):
                self.copper = False

        zones = [Zone(n) for n in ("GND", "5V", "RULE")]

        class ProcessManager:
            board = mock.MagicMock(Zones=lambda: zones)

            def update_zone_fills(self):
                for z in zones:
                    z.copper = z.copper or z.name in fills

        process = types.SimpleNamespace(ProcessManager=ProcessManager)
        fakes = {"pcbnew": mock.MagicMock(), "plugins": types.SimpleNamespace(process=process), "plugins.process": process}
        with mock.patch.dict(sys.modules, fakes), mock.patch("runpy.run_module"):
            exec(fab_outputs.GERBERS, {})
        ProcessManager().update_zone_fills()
        ProcessManager.board.GetDrawings.assert_called_once_with()  # by widen()

    def test_a_failed_refill_stops_the_plot(self):
        self.refill(["GND", "5V"])
        for fills, empty in (([], "GND.*5V"), (["GND"], r"\['5V'\]")):
            with self.subTest(fills=fills), self.assertRaisesRegex(RuntimeError, empty):
                self.refill(fills)

    def check_silk(self, files):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "calclock.zip"
            with zipfile.ZipFile(path, "w") as z:
                for name, text in files.items():
                    z.writestr(name, text)
            fab_outputs.check_front_silk(path)

    def test_front_silk_without_erased_areas_passes(self):
        # Only the front silkscreen counts: the back one may have erased areas.
        self.check_silk({"b-F_Silkscreen.gto": "%LPD*%\nG36*\n", "b-B_Silkscreen.gbo": "%LPC*%\n"})

    def test_front_silk_with_erased_areas_stops(self):
        with self.assertRaises(SystemExit) as caught:
            self.check_silk({"b-F_Silkscreen.gto": "%LPD*%\nG36*\n%LPC*%\nG36*\n"})
        self.assertIn("b-F_Silkscreen.gto erases silkscreen (LPC, 1 times)", str(caught.exception))

    def test_front_silk_must_be_in_the_zip(self):
        with self.assertRaises(SystemExit) as caught:
            self.check_silk({"b-F_Mask.gts": "%LPD*%\n"})
        self.assertIn("expected one front silkscreen", str(caught.exception))

    def test_rotations(self):
        parts = fab_outputs.board_parts()
        right = {r: (parts[r][0] + fab_outputs.TURN.get(parts[r][1], 0)) % 360 for r in fab_outputs.POLARISED}
        self.assertEqual(fab_outputs.turned(parts, right), [])
        for ref in fab_outputs.POLARISED:
            for turn in (90, 180, 270):
                found = fab_outputs.turned(parts, right | {ref: right[ref] + turn})
                self.assertEqual(len(found), int(parts[ref][1] in fab_outputs.TURN), ref)
        # JLCPCB's preview of Dec 26, 2026 needed 0 for C2, J2 and U7, and 270 for U1. The board of Dec 28, 2026 has all four turned as then.
        self.assertEqual({r: right[r] for r in ("C2", "J2", "U1", "U7")}, {"C2": 0, "J2": 0, "U1": 270, "U7": 0})
        # A new part number is not confirmed: no failure, but a line in the order checklist.
        other = parts | {"U7": (parts["U7"][0], "C1")}
        self.assertEqual(fab_outputs.unconfirmed(parts), [])
        self.assertEqual(fab_outputs.unconfirmed(other), ["U7 (C1)"])

    def test_positions(self):
        # Three pads whose box is centred 3 mm right of and 1 mm below the origin at 0 degrees. Pad 3 is long and turned by 90.
        pads = [("1", 1, 0, 0, 1, 1), ("2", 1, 2, 0, 1, 1), ("3", 4.5, 1, 90, 1, 2)]
        for turn, want in ((0, (13, 21)), (90, (11, 17)), (180, (7, 19)), (30, (10 + 3 * 0.866025 + 0.5, 20 + 0.866025 - 1.5))):
            text = "".join(f'(pad "{n}" smd rect (at {x} {y} {(a + turn) % 360}) (size {w} {h}))' for n, x, y, a, w, h in pads)
            parts = fab_outputs.board_parts(f'(kicad_pcb (footprint "F" (at 10 20 {turn}) (property "Reference" "U9") {text}))')
            for axis in (0, 1):
                for off, bad in ((0.19, 0), (-0.19, 0), (0.21, 1), (-0.21, 1)):
                    at = [want[0], want[1]]
                    at[axis] += off
                    with self.subTest(turn=turn, axis="XY"[axis], off=off):
                        self.assertEqual(len(fab_outputs.off_centre(parts, {"U9": at})), bad)

    def test_position_of_the_parts_that_the_preview_showed_wrong(self):
        parts = fab_outputs.board_parts()
        # Origin of the footprint: wrong. Centre of the pads: right.
        self.assertEqual(len(fab_outputs.off_centre(parts, {"U3": (89.0, 49.3), "J1": (39.4, 102.6)})), 2)
        self.assertEqual(fab_outputs.off_centre(parts, {"U3": (89.0, 53.07), "J1": (40.835, 102.6), "SW1": (38.0, 59.0)}), [])

    def test_checklist_says_how_parts_face(self):
        parts = fab_outputs.board_parts()
        text = release.faces(parts)
        # Read from the silkscreen marks on the board of Dec 28, 2026.
        for want in ("C2 + left", "D1 band right", "D3 band left", "D4 band right", "U1 pin 1 top left", "U4 pin 1 top right", "U5 pin 1 top right"):
            self.assertIn(want, text)
        self.assertEqual({r for r in fab_outputs.POLARISED if r not in text}, {"SW2", "SW3"})
        self.assertNotIn("Rotation not confirmed", release.manifest("v0", "commit", "date"))
        with mock.patch.dict(fab_outputs.TURN):
            del fab_outputs.TURN["C5246507"]
            self.assertIn("Rotation not confirmed for C2 (C5246507)", release.manifest("v0", "commit", "date"))

    def test_only_rows_before_the_order_block(self):
        now = (ROOT / "panel-verification.md").read_text()
        first = r"(?m)^\| \[ \](?=.*\| Before the order \|$)"
        ticked = re.sub(first, "| [x]", now)
        one = lambda sign: ticked.replace("| [x]", f"| [{sign}]", 1)

        def text(panel):
            with tempfile.TemporaryDirectory() as folder, mock.patch.object(release, "ROOT", Path(folder)):
                (Path(folder) / "panel-verification.md").write_text(panel)
                return release.manifest("v0", "commit", "date")

        n = len(re.findall(r"(?m)^\| \[.\] .*\| Before the order \|$", now))
        self.assertGreater(n, 0)
        for name, panel, left in [("nothing ticked", re.sub(r"(?m)^\| \[.\]", "| [ ]", now), n), ("no mark", now.replace("| Before the order |", "| |"), 0), *((f"[{sign}]", one(sign), 1) for sign in (" ", "-", "?", "", "ok", "xx"))]:
            with self.subTest(name):
                self.assertIn(f'**DO NOT ORDER YET: rows marked "Before the order" are open: {left} of {n if left else 0}.**', text(panel))
        for sign in "xX":
            with self.subTest(sign):
                got = text(one(sign))
                self.assertNotIn("DO NOT ORDER", got)
                self.assertIn(f'All {n} rows marked "Before the order" are ticked.', got)
                self.assertRegex(got, r"- Case fit: [1-9]\d* of \d+ open")  # the rows for the first board still show

    def test_manifest_cost_part_is_between_gates_and_board_settings(self):
        cost = "## What an order costs\n\n| 20 | $1.00 |\n"
        text = release.manifest("v0", "commit", "date", cost)
        self.assertEqual(text.count(cost), 1)
        self.assertLess(text.index("## Open gates"), text.index(cost))
        self.assertLess(text.index(cost), text.index("## JLCPCB board settings"))
        self.assertIn("\n\n" + cost + "\n## JLCPCB board settings", text)
        self.assertNotIn("\n\n\n", text)

    def test_manifest_without_cost_has_no_cost_part_or_double_blank_line(self):
        text = release.manifest("v0", "commit", "date")
        self.assertNotIn("What an order costs", text)
        self.assertNotIn("\n\n\n", text)
        self.assertIn("\n\n## JLCPCB board settings", text)

    def test_manifest_asks_for_no_automatic_confirmation(self):
        text = release.manifest("v0", "commit", "date")
        production = '| Confirm production file | Yes, and tick "Do not confirm automatically": else production starts by itself after 48 hours |\n'
        placement = '| Confirm parts placement | Yes, and tick "Do not confirm automatically": else production starts by itself after 72 hours |\n'
        self.assertEqual(text.count(production), 1)
        self.assertEqual(text.count(placement), 1)
        self.assertLess(
            text.index("## JLCPCB board settings"),
            text.index(production),
        )
        self.assertLess(text.index(production), text.index("## JLCPCB assembly settings"))
        self.assertLess(text.index("## JLCPCB assembly settings"), text.index(placement))
        self.assertLess(text.index(placement), text.index("## Ordering checklist"))

    def test_checklist_has_the_remark_about_the_antenna(self):
        text = release.manifest("v0", "commit", "date")
        line = next(l for l in text[text.index("## Ordering checklist"):].splitlines() if "PCB remark" in l)
        for want in ("cut-out in the top edge rail around the antenna of U3", "No clamp and no V-cut", "snapping force on the module"):
            self.assertIn(want, line)

    def test_checklist_has_the_remark_about_the_buzzer(self):
        text = release.manifest("v0", "commit", "date")
        line = next(l for l in text[text.index("## Ordering checklist"):].splitlines() if "no model of BZ1" in l)
        for want in ("plus lead at the top right", "sound port to the bottom edge"):
            self.assertIn(want, line)

    def test_manifest_names_the_options_of_the_order_form(self):
        text = release.manifest("v0", "commit", "date")
        board, assembly = (text.split(f"## JLCPCB {part} settings", 1)[1].split("\n## ", 1)[0] for part in ("board", "assembly"))
        for table, option, value in (
            (board, "Quantity", "5 |"), (board, "Base material", "FR-4"), (board, "Build time", "The one without extra cost"),
            (assembly, "Boards to assemble", "5: all of them"), (assembly, "Board cleaning", "No: BZ1"), (assembly, "X-ray inspection", "Yes, for U9"),
            (assembly, "Removal of the edge rails", "Our files do not fix it: take what the form sets"),
        ):  # fmt: skip
            self.assertEqual(table.count(f"\n| {option} | {value}"), 1, option)

    def test_checklist_for_the_order_day(self):
        text = release.manifest("v0", "commit", "date")
        line = lambda words: next(l for l in text.split("### Before you pay\n", 1)[1].split("### After you pay")[0].splitlines() if words in l)
        parts = yaml.safe_load((ROOT / "cost" / "parts.yaml").read_text())["parts"]
        pieces = lambda c: cost_report.buy(parts[c], release.BOARDS)[0]
        self.assertIn(f"J5 needs {pieces('C160390')} pieces (JLCPCB adds one), U3 needs {pieces('C2913204')}.", line("no stock shortage"))
        for spare, _ in order_check.SUBSTITUTES.values():
            self.assertIn(spare, line("no stock shortage"))
        self.assertLess(text.index("First `git checkout v0`"), text.index("--refresh-parts"))  # it changes a file, and git then refuses the checkout
        self.assertIn("X-ray U9 on all five boards and send us the pictures", line("assembly remark"))
        self.assertIn("5 boards, 5 assembled, Standard, top side, HASL (with lead), all ", line("**Last look in the cart,**"))
        self.assertIn("\nCounted on the day of this release.", text)

    def test_checklist_is_split_at_the_payment(self):
        """The production file comes only after the payment."""
        text = release.manifest("v0", "commit", "date")
        before, after = text.split("### Before you pay\n", 1)[1].split("### After you pay: production waits for two confirmations\n")
        self.assertNotIn("production file", before)
        self.assertEqual(after.count("- [ ] The production file shows"), 3)
        for want in ("In the preview, seen from the front", "PCB remark field", "assembly remark", "no stock shortage", "BOM rows are ticked", "J4 (C30734)"):
            self.assertIn(want, before)
            self.assertNotIn(want, after)
        for want in ("**First confirmation:**", "**Second confirmation:**", "engineer is answered the same day", "goes to the coordinator first"):
            self.assertIn(want, after)

    def test_manifest_checklist_asks_for_fresh_blind_review(self):
        text = release.manifest("v0", "commit", "date")
        self.assertIn(
            '- [ ] All rows marked "Before the order" in `panel-verification.md` are ticked. The others wait for the first board.\n'
            '- [ ] Somebody who has not seen the board\'s history has reviewed this version '
            '("Fresh blind review" in `docs/board-changes.md`), and no important finding is open.\n',
            text,
        )


if __name__ == "__main__":
    unittest.main()
