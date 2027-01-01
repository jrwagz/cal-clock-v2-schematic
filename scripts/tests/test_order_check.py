# SPDX-License-Identifier: CERN-OHL-P-2.0
"""order_check.py on a tiny board with one mistake at a time. It needs no KiCad, and only the test of gerber() needs gerbonara."""

import copy
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from shapely import LineString, Point, Polygon, affinity, box, unary_union

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fab_outputs  # noqa: E402
import order_check  # noqa: E402

# Y goes up, as in a Gerber file. U1 and R1 are on the front, J4 on the back is soldered by hand, X1 stays empty.
PADS = {
    "U": [(n, "smd", "rect", x, y, 0, 0.6, 0.6, [], True) for n, x, y in (("1", -1, 1), ("2", -1, -1), ("3", 1, -1), ("4", 1, 1))],
    "R": [(n, "smd", "rect", x, 0, 0, 0.8, 0.8, [], True) for n, x in (("1", -1), ("2", 1))],
    "J": [(n, "thru_hole", "circle", 0, y, 0, 1.7, 1.7, [1.0], False) for n, y in (("1", 0), ("2", -2.54))],
}
REF = {
    "parts": {"U1": ("C1", "U", True), "R1": ("C2", "R", True), "J4": ("C3", "J", True), "X1": ("C2", "R", False)},
    "net": {"U1.1": "A", "R1.1": "A", "J4.1": "A", "U1.2": "B", "R1.2": "B", "U1.3": "GND", "J4.2": "GND", "X1.2": "GND", "U1.4": "unconnected U1.4", "X1.1": "unconnected X1.1"},
    "pads": PADS,
    "drawings": {"C1": [["1", -1, 1], ["2", -1, -1], ["3", 1, -1], ["4", 1, 1]], "C2": [["1", -1, 0], ["2", 1, 0]]},
    "names": {"C1": "CHIP", "C2": "10K"}, "packages": {"C1": "SO-4", "C2": "0805"},
    "board": [0, 0, 20, 20], "window": [12, 12, 16, 16], "logo": [1, 15, 5, 19], "holes": {"H1": (18, 2, 3.2)},
}  # fmt: skip
BOM = [{"Comment": "CHIP", "Designator": "U1", "Footprint": "SO-4", "LCSC Part #": "C1", "Quantity": "1"}, {"Comment": "10K", "Designator": "R1", "Footprint": "0805", "LCSC Part #": "C2", "Quantity": "1"}]
CPL = [{"Designator": "U1", "Mid X": "5", "Mid Y": "-5", "Rotation": "0.0", "Layer": "top"}, {"Designator": "R1", "Mid X": "5", "Mid Y": "-9", "Rotation": "0.0", "Layer": "top"}]
VIA = (0.3, 7.5, -6, 7.5, -6)
J4 = [(1.0, 10, y, 10, y) for y in (-5, -7.54)]
H1 = (3.2, 18, -2, 18, -2)


def track(*points):
    return LineString(points).buffer(0.125)


def pad(x, y, size=0.6):
    return box(x - size / 2, y - size / 2, x + size / 2, y + size / 2)


def rectangle(x1, y1, x2, y2):
    c = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
    return [(*a, *b) for a, b in zip(c, c[1:] + c[:1])]


class Board:
    """The order files of the tiny board, as shapes. A test changes one thing."""

    def __init__(self):
        chip, small = [pad(x, y) for x, y in ((4, -4), (4, -6), (6, -6), (6, -4))], [pad(x, -9, 0.8) for x in (4, 6)]
        empty, pins = [pad(x, -17, 0.8) for x in (8, 10)], [Point(h[1:3]).buffer(0.85) for h in J4]
        land = Point(7.5, -6).buffer(0.3)
        self.tracks = {
            "A to J4": track((4, -4), (4, -3), (10, -3), (10, -5)), "A to R1": track((4, -4), (3, -4), (3, -9), (4, -9)),
            "B": track((4, -6), (4, -7.5), (6, -7.5), (6, -9)), "GND": track((6, -6), (7.5, -6)), "X1": track((10, -7.54), (10, -17)),
        }  # fmt: skip
        self.more = []
        self.pads = [*chip, *small, *empty, *pins, land]
        self.back = [*pins, land, track((7.5, -6), (7.5, -7.54), (10, -7.54))]
        self.flashes = [("CircleAperture", 7.5, -6, land)]
        self.open, self.open_back, self.paste = [*chip, *small, *empty, *pins], pins, [*chip, *small]
        self.paste_back = Polygon()
        self.silk, self.silk_back = Polygon(), box(8.9, -8.7, 11.1, -3.9).exterior.buffer(0.075)
        self.edge = rectangle(0, -20, 20, 0) + rectangle(12, -16, 16, -12)
        self.plated, self.unplated = [VIA, *J4], [H1]
        self.bom, self.cpl, self.ref = copy.deepcopy(BOM), copy.deepcopy(CPL), copy.deepcopy(REF)

    def check(self):
        front = unary_union([*self.tracks.values(), *self.pads, *self.more])
        shapes = {"F.Cu": front, "B.Cu": unary_union(self.back), "F.Mask": unary_union(self.open), "B.Mask": unary_union(self.open_back),
                  "F.Paste": unary_union(self.paste), "B.Paste": self.paste_back, "F.Silkscreen": self.silk, "B.Silkscreen": self.silk_back}  # fmt: skip
        layers = {n: (s, self.flashes if n.endswith("Cu") else [], []) for n, s in shapes.items()} | {"Edge.Cuts": (Polygon(), [], self.edge)}
        return order_check.check(layers, self.plated, self.unplated, self.bom, self.cpl, self.ref)


class TinyBoardTests(unittest.TestCase):
    def setUp(self):
        self.b = Board()

    def found(self, kind, *words, only=True):
        """One finding of this kind has all the words, and there is no other kind."""
        out, _ = self.b.check()
        self.assertTrue(any(k == kind and all(w in t for w in words) for k, t in out), out)
        if only:
            self.assertEqual({k for k, _ in out}, {kind}, out)

    def test_the_right_files_have_no_finding(self):
        self.assertEqual(self.b.check(), ([], []))

    def test_net_in_two_pieces(self):
        del self.b.tracks["B"]
        self.found("nets", "B is in 2 pieces", "R1.2 at (6.00, 9.00)")

    def test_two_nets_joined(self):
        self.b.more = [track((6, -6), (6, -7.5))]
        self.found("nets", "joined", "B (R1.2 at (6.00, 9.00))", "GND (J4.2", only=False)

    def test_two_nets_joined_at_a_pin_without_a_net(self):
        self.b.more = [track((6, -4), (6, -6))]
        self.found("nets", "joined", "unconnected U1.4", only=False)

    def test_loose_copper(self):
        self.b.more = [pad(2, -12)]
        self.found("nets", "loose copper on F.Cu", "(2.00, 12.00)")

    def test_loose_copper_is_allowed_in_the_logo_and_as_a_fiducial(self):
        fiducial = Point(8, -12).buffer(0.5)
        self.b.more, self.b.open = [pad(2, -17), fiducial], [*self.b.open, fiducial.buffer(0.5)]
        self.assertEqual(self.b.check(), ([], []))

    def test_lost_via(self):
        self.b.plated.remove(VIA)
        self.found("holes", "via land at (7.50, 6.00)", only=False)
        self.found("nets", "GND is in 2 pieces", only=False)

    def test_lost_via_that_no_net_needs(self):
        land = Point(8.5, -7.54).buffer(0.3)
        self.b.back.append(land)
        self.b.flashes.append(("CircleAperture", 8.5, -7.54, land))
        self.found("holes", "via land at (8.50, 7.54)")

    def test_lost_hole_of_a_part(self):
        for y in (-5.08, -7.62, -10.16):  # three more GND pins for J4: one lost hole must not hide the whole part
            pin = Point(10, y - 5).buffer(0.85)
            self.b.ref["pads"]["J"].append(("2", "thru_hole", "circle", 0, y, 0, 1.7, 1.7, [1.0], False))
            for shapes in (self.b.pads, self.b.back, self.b.open, self.b.open_back):
                shapes.append(pin)
            self.b.plated.append((1.0, 10, y - 5, 10, y - 5))
        self.b.back.append(track((10, -7.54), (10, -15.16)))
        self.b.silk_back = box(8.9, -16.3, 11.1, -3.9).exterior.buffer(0.075)
        self.assertEqual(self.b.check(), ([], []))
        self.b.plated.pop()
        self.found("holes", "J4.2 at (10.00, 15.16)", "missing", only=False)

    def test_plated_hole_in_the_unplated_file(self):
        self.b.plated.remove(VIA)
        self.b.unplated.append(VIA)
        self.found("holes", "via land at (7.50, 6.00)", only=False)
        self.found("holes", "unplated hole 0.3", "belongs to no part", only=False)
        self.found("nets", "GND is in 2 pieces", only=False)

    def test_unplated_hole_in_the_plated_file(self):
        self.b.unplated, self.b.plated = [], [*self.b.plated, H1]
        self.found("holes", "H1 at (18.00, 2.00)", "no unplated hole")

    def test_unplated_hole_cuts_a_track(self):
        self.b.unplated.append((1.0, 8, -3, 8, -3))
        self.found("nets", "A is in 2 pieces", "J4.1", only=False)

    def test_slot_too_short(self):
        self.b.ref["pads"]["J"][0] = (*PADS["J"][0][:8], [1.0, 1.4], False)
        self.found("holes", "J4.1 at (10.00, 5.00)", "wrong size")
        self.b.plated[1] = (1.0, 10, -4.8, 10, -5.2)
        self.assertEqual(self.b.check(), ([], []))

    def test_screw_hole_missing(self):
        self.b.unplated = []
        self.found("holes", "H1 at (18.00, 2.00)")

    def test_hole_that_belongs_to_nothing(self):
        self.b.unplated.append((1.0, 2, -12, 2, -12))
        self.found("holes", "unplated hole 1 at (2.00, 12.00)")

    def test_mask_opening_missing(self):
        self.b.open.remove(pad(4, -6))
        self.found("pads", "U1.2 at (4.00, 6.00)", "covered by the solder mask")

    def test_pad_without_copper(self):
        self.b.pads.remove(pad(6, -4))
        self.found("pads", "U1.4 at (6.00, 4.00)", "no copper", only=False)

    def test_paste_missing(self):
        self.b.paste.remove(pad(4, -6))
        self.found("paste", "U1.2 at (4.00, 6.00)")

    def test_paste_on_the_back(self):
        self.b.paste_back = pad(2, -2)
        self.found("paste", "paste on the back")

    def test_layers_mirrored(self):
        flip = lambda g: affinity.scale(g, -1, 1, origin=(10, 0))
        self.b.back = [flip(g) for g in self.b.back]
        self.found("holes", "touches no copper on B.Cu", only=False)
        self.b = Board()
        self.b.silk_back = affinity.translate(self.b.silk_back, 3)
        self.found("silkscreen", "J4", "mirrored")
        self.b = Board()
        self.b.silk = pad(5, -9, 3)
        self.found("silkscreen", "on the pads of F")

    def test_outline(self):
        self.b.edge = rectangle(0, -20, 20, 0)
        self.found("outline", "window is missing")
        self.b.edge = rectangle(0, -20, 20, 0) + rectangle(11.5, -16, 16, -12)
        self.found("outline", "window is from (11.5, 12)")

    def test_part_turned(self):
        for turn in ("90.0", "180.0", "270.0"):
            self.b.cpl[0]["Rotation"] = turn
            self.found("rotation", "U1 at (5.00, 5.00)", only=False)  # U1 has the most pads here, so its nets are in doubt too

    def test_part_off_its_pads(self):
        self.b.cpl[0]["Mid X"] = "6.5"
        self.found("pads", "U1.1", only=False)

    def test_place_is_not_the_centre_of_the_pads(self):
        # Our footprint's origin is 0.3 mm beside its pads. JLCPCB would put the centre of the part there.
        self.b.ref["pads"]["U"] = [(*p[:3], p[3] + 0.3, *p[4:]) for p in PADS["U"]]
        self.b.cpl[0]["Mid X"] = "4.7"
        self.found("position", "U1 at (4.70, 5.00) is 0.30 mm")

    def test_pad_numbers_of_the_drawing(self):
        self.b.ref["drawings"]["C2"] = [["9", -1, 0], ["A1B2", 1, 0]]
        for old, new in (("R1.1", "R1.A2"), ("R1.2", "R1.B2")):
            self.b.ref["net"][new] = self.b.ref["net"].pop(old)
        self.b.ref["net"]["R1.A1"] = "B"
        self.b.ref["pads"]["R"] = [("A2", *PADS["R"][0][1:]), ("B2", *PADS["R"][1][1:]), ("A1", *PADS["R"][1][1:])]
        self.b.ref["net"] = {p: n for p, n in self.b.ref["net"].items() if not p.startswith("X1")}
        del self.b.ref["parts"]["X1"]
        with patch.dict(order_check.RENUMBER, {"C2": {"9": "A2"}}):
            self.assertEqual([t for k, t in self.b.check()[0] if k == "rotation"], [])
        self.b.ref["drawings"]["C2"] = [["9", 1, 0], ["A1B2", -1, 0]]
        with patch.dict(order_check.RENUMBER, {"C2": {"9": "A2"}}):
            self.found("rotation", "3 of the 3 pads", "A2, A1, B2")

    def test_part_missing_twice_or_too_many(self):
        u1, r1 = self.b.cpl
        self.b.cpl = [r1]
        self.found("placement list", "U1 is missing")
        self.b.cpl = [u1, u1, r1]
        self.found("placement list", "U1 is there 2 times")
        self.b.cpl = [u1, r1, r1 | {"Designator": "X1", "Mid X": "9", "Mid Y": "-17"}]
        self.found("placement list", "X1 is placed, but must stay empty")
        self.b.cpl = [u1 | {"Layer": "bottom"}, r1]
        self.found("placement list", "U1 is on side 'bottom'")

    def test_parts_list(self):
        chip, small = self.b.bom
        for rows, words in (
            ([chip], ("R1 (C2) is missing",)),
            ([chip, small | {"Quantity": "2"}], ("C2: quantity 2",)),
            ([chip, small | {"Designator": "R1, X1", "Quantity": "2"}], ("X1 is in the list, but must stay empty",)),
            ([chip, small, small], ("R1 is in two rows",)),
            ([chip, small, small | {"Designator": "X1"}], ("C2 is in 2 rows", "text editor, never in Excel")),
            ([chip, small | {"Footprint": "805"}], ("C2: the package is 0805 at JLCPCB, the row says 805", "text editor, never in Excel")),
            ([chip | {"Comment": "OTHER"}, small], ("C1 is CHIP at JLCPCB", "OTHER")),
            ([chip | {"Designator": "R1"}, small | {"Designator": "U1"}], ("R1 is C1, needs C2",)),
        ):
            self.b.bom = rows
            self.found("parts list", *words, only=False)

    def test_part_number_without_a_drawing(self):
        del self.b.ref["drawings"]["C1"]
        self.found("rotation", "U1: no drawing of C1", "--add-drawings")
        self.b.ref["drawings"]["C1"] = []
        self.found("rotation", "NOT CHECKED")

    def test_approved_substitutes_are_notes(self):
        for changed in (("C160390",), ("C2913204",), ("C160390", "C2913204")):  # J5, U3, both
            self.b = Board()
            for row, (part, kind), fitted in zip(self.b.bom, (("U1", "U"), ("R1", "R")), ("C160390", "C2913204")):
                other, name = order_check.SUBSTITUTES[fitted]
                self.b.ref["parts"][part] = (fitted, kind, True)
                self.b.ref["drawings"][fitted] = self.b.ref["drawings"][row["LCSC Part #"]]
                self.b.ref["drawings"][other] = [] if fitted == "C160390" else self.b.ref["drawings"][fitted]
                row["LCSC Part #"] = other if fitted in changed else fitted
                row["Comment"] = name if fitted in changed else row["Comment"]
            out, notes = self.b.check()
            self.assertEqual(out, [], changed)
            self.assertEqual(sum("is the approved substitute" in n for n in notes), len(changed))
            self.assertEqual(sum("NOT CHECKED" in n for n in notes), "C160390" in changed)

    def test_netlist_and_schematic_differ(self):
        self.b.ref["net"]["Q9.1"] = "A"
        self.found("schematic", "Q9", only=False)


class ReadingTests(unittest.TestCase):
    def test_file_names(self):
        names = [f"x-{n}" for n in ("F_Cu.gtl", "B_Cu.gbl", "F_Mask.gts", "B_Mask.gbs", "F_Paste.gtp", "B_Paste.gbp", "F_Silkscreen.gto", "B_Silkscreen.gbo", "Edge_Cuts.gm1", "PTH.drl", "NPTH.drl", "PTH-drl_map.gbr")]
        self.assertEqual(order_check.sort_files(names)[1], [])
        self.assertEqual(order_check.sort_files(names[1:])[1], ["F.Cu: 0 files, needs 1"])
        self.assertEqual(order_check.sort_files([*names, "x-In1.g1"])[1], ["x-In1.g1: JLCPCB gives no meaning to this name"])

    def stops(self, read, data, *words):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "file"
            path.write_bytes(data if isinstance(data, bytes) else data.encode())
            with self.assertRaises(SystemExit) as e:
                read(path)
        for w in ("ORDER CHECK FAILED", *words):
            self.assertIn(w, str(e.exception))

    def test_a_file_that_is_no_list(self):
        bom = 'Comment,Designator,Footprint,LCSC Part #,Quantity\r\n10K,"R1, R2",0805,C2,2\r\n'
        cpl = "Designator,Mid X,Mid Y,Rotation,Layer\nU1,5.0,-5.0,0.0,top\n"
        both = {"bom": order_check.BOM_COLUMNS, "cpl": order_check.CPL_COLUMNS}
        for kind, text, words in (
            ("bom", bom.replace(",", ";"), "the first line must be Comment,Designator"),
            ("bom", bom.replace("LCSC Part #", "Number"), "the first line must be"),
            ("bom", cpl, "the first line must be"),
            ("cpl", cpl.replace(",", ";"), "the first line must be Designator,Mid X"),
            ("bom", "", "the first line must be"),
            ("bom", bom.replace('"', ""), "line 2: needs 5 values"),
            ("bom", bom + ",,,,\r\n", "line 3: needs 5 values"),
            ("bom", bom + "10K,R3\r\n", "line 3: needs 5 values"),
            ("bom", bom.replace(",2\r", ",two\r"), "line 2: Quantity is 'two', not a number"),
            ("cpl", cpl.replace("5.0,-5.0", '"5,0","-5,0"'), "line 2: Mid X is '5,0', not a number"),
            ("bom", bom.splitlines()[0], "the list is empty"),
            ("bom", b"PK\x03\x04\xff\xfe", "this is not a text file"),
        ):
            with self.subTest(words, text=text):
                self.stops(lambda p: order_check.read_list(p, both[kind]), text, words, "Take the list of the release again", "text editor, never in Excel")

    def test_a_proper_list(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "bom.csv"
            path.write_bytes(b'\xef\xbb\xbfComment,Designator,Footprint,LCSC Part #,Quantity\r\n10K,"R1, R2",0805,C2,2\r\n')
            self.assertEqual(order_check.read_list(path, order_check.BOM_COLUMNS), [{"Comment": "10K", "Designator": "R1, R2", "Footprint": "0805", "LCSC Part #": "C2", "Quantity": "2"}])

    def test_a_list_in_the_place_of_the_zip(self):
        self.stops(order_check.read_zip, "Comment,Designator\n", "is not a zip file", "GERBERS.zip BOM.csv CPL.csv")

    def test_drill_units_and_slots(self):
        text = "M48\n{}\nT1C{}\n%\nG90\nG05\nT1\nX{}Y{}\nG00X1.0Y2.0\nM15\nG01X3.0Y2.0\nM16\nG05\nM30\n"
        self.assertEqual(order_check.drill(text.format("METRIC", "0.3", "2.54", "-5.08")), [(0.3, 2.54, -5.08, 2.54, -5.08), (0.3, 1, 2, 3, 2)])
        self.assertAlmostEqual(order_check.drill(text.format("INCH", "0.01", "0.1", "-0.2"))[0][1], 2.54)
        with self.assertRaises(SystemExit):
            order_check.drill("METRIC\nG85\n")

    def test_gerber_polarity_and_flashes(self):
        text = "%FSLAX46Y46*%\n%MOMM*%\n%LPD*%\nG01*\n%ADD10C,1.000000*%\n%ADD11R,4.000000X2.000000*%\nD11*\nX5000000Y-3000000D03*\n%LPC*%\nD10*\nX5000000Y-3000000D03*\n%LPD*%\nX0Y0D02*\nX3000000Y0D01*\nM02*\n"
        code = ("import json, sys; sys.path.insert(0, sys.argv[1]); import order_check\n"
                "a, f, l = order_check.gerber(sys.argv[2]); print(json.dumps([a.area, [x[:3] for x in f], l]))")  # fmt: skip
        head = Path(order_check.__file__).read_text()
        packages = json.loads(re.search(r"^# dependencies = (\[.*\])$", head, re.M)[1])
        p = subprocess.run(["uv", "run", "--no-project", "--python", "3.13", *(f"--with={p}" for p in packages), "python", "-c", code, str(Path(order_check.__file__).parent), text], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        area, flashes, lines = json.loads(p.stdout)
        self.assertAlmostEqual(area, 8 - 0.785 + 3.785, 2)
        self.assertEqual(flashes, [["RectangleAperture", 5, -3]])
        self.assertEqual(lines, [[0, 0, 3, 0]])

    def test_drawing_is_measured_from_the_centre_of_the_pad_box(self):
        shapes = ["TRACK~1", "PAD~RECT~4000~3000~10~20~1~~1~0~~90~", "PAD~RECT~4020~3000~10~20~1~~2~0~~90~"]
        pads = order_check.drawing({"result": {"packageDetail": {"dataStr": {"shape": shapes}}}})
        self.assertEqual(pads, [["1", -2.54, 0], ["2", 2.54, 0]])


class ReferenceTests(unittest.TestCase):
    """What the files are compared with is still about today's design."""

    @classmethod
    def setUpClass(cls):
        cls.parts = order_check.schematic_parts()
        cls.fitted = {r: c for r, (c, _, on) in cls.parts.items() if on}

    def test_parts_equal_the_bom(self):
        self.assertEqual(self.fitted, fab_outputs.bom_md())

    def test_netlist_names_the_parts_of_the_schematic(self):
        net = order_check.netlist((order_check.ROOT / "netlist-check.txt").read_text())
        self.assertEqual({p.split(".")[0] for p in net}, set(self.parts))

    def test_each_placed_part_number_has_a_drawing_and_no_other_is_stored(self):
        stored = json.loads(order_check.DRAWINGS.read_text())["parts"]
        need = {c for r, c in self.fitted.items() if r not in fab_outputs.BY_HAND}
        need |= {s for c, (s, _) in order_check.SUBSTITUTES.items() if c in need}
        self.assertEqual(set(stored), need, "run: uv run scripts/order_check.py --add-drawings")

    def test_substitutes_are_those_of_the_bom(self):
        text = (order_check.ROOT / "BOM.md").read_text()
        for number, name in order_check.SUBSTITUTES.values():
            row = next(l for l in text.splitlines() if number in l and l.startswith("|"))
            self.assertIn(name, row)
            self.assertIn("oes on the first five boards if", row)

    def test_substitutes_have_the_package_of_the_fitted_part(self):
        jlc = fab_outputs.jlc_names((order_check.ROOT / "cost" / "parts.yaml").read_text())
        packages = order_check.packages(jlc)
        for fitted, (other, _) in order_check.SUBSTITUTES.items():
            self.assertEqual(packages.get(other), jlc[fitted][1], other)

    def test_constraints(self):
        board, window, logo, holes = order_check.constraints((order_check.ROOT / "docs" / "placement-constraints.yaml").read_text())
        self.assertEqual([window[2] - window[0] < board[2] - board[0], len(logo), len(holes)], [True, 4, 5])


if __name__ == "__main__":
    unittest.main()
