# SPDX-License-Identifier: CERN-OHL-P-2.0
"""panel_check.py and the routing scripts on a board with a window. Needs KiCad, and node for the router; without them these tests are skipped.

The board is the one in the repository, in memory only, with a made-up edge: 100 x 75.5 with a window round the panel's
5 V connector, and the holes H4 and H5 where panel_check.py wants them. So a measured panel does not need a change here.
"""

import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

from check import KPY  # noqa: E402

CODE = r"""
import json, runpy, sys
sys.path[:0] = [sys.argv[1]]
import panel_check, pcbnew
from pcbnew import VECTOR2I_MM as V

WINDOW = (65.9, 28.5, 90.5, 53.5)
STUDS = [(-0.3, 0.3), (-0.31, 0), (0, 0.31), (0.1, 0), (0.11, 0), (0, -0.1), (0, -0.11), (0.1, -0.1)]  # stud minus hole: right, down
SCREWS = [(0.09, 0), (-0.11, 0), (0, 0.11), (0.11, 0), (0, -0.11)]
(IX, IY), (SX, SY) = H4, H5 = panel_check.INSERTS["H4"], panel_check.STUD["H5"]  # insert and stud

def board(window=WINDOW, h4=H4, h5=H5, **moved):
    b = pcbnew.LoadBoard(sys.argv[1] + "/../calclock.kicad_pcb")
    fps = {f.GetReference(): f for f in b.GetFootprints()}
    for d in list(b.GetDrawings()):
        if d.GetLayer() == pcbnew.Edge_Cuts:
            b.Delete(d)
    for x0, y0, x1, y1 in filter(None, [(-4, 2.5, 96, 78), window]):
        s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_RECT)
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetStart(V(x0 + 40, y0 + 40))
        s.SetEnd(V(x1 + 40, y1 + 40))
        b.Add(s)
    for ref, at, mm in (("H4", h4, 3.4), ("H5", h5, 5.2)):
        if ref in fps:
            b.Delete(fps[ref])
        if at:
            f = pcbnew.FOOTPRINT(b)
            f.SetReference(ref)
            q = pcbnew.PAD(f)
            q.SetAttribute(pcbnew.PAD_ATTRIB_NPTH)
            q.SetSize(pcbnew.F_Cu, V(mm, mm))
            q.SetDrillSize(V(mm, mm))
            q.SetLayerSet(pcbnew.PAD.UnplatedHoleMask())
            q.SetLocalClearance(pcbnew.FromMM(0.5))
            f.Add(q)
            f.SetPosition(V(at[0] + 40, at[1] + 40))
            b.Add(f)
    for ref, (x, y) in moved.items():
        fps[ref].SetPosition(V(x + 40, y + 40))
    return b

out = {}
for name, how in {
    "good": {},
    "part at the window": dict(R12=(91.9, 40)),
    "part in the window": dict(R12=(78, 41)),
    "window at the connector": dict(window=(67.1, 28.5, 90.5, 53.5)),
    "no window": dict(window=None),
    "H4 off": dict(h4=(IX + 0.2, IY)),
    "no H4": dict(h4=None),
    "part at the stud": dict(R12=(SX, SY + 3.8)),
}.items():
    out[name] = panel_check.check(board(**how))
b = board()  # one board for all of these: only a hole moves. The stud is beside the hole when the hole goes the other way
fps = {f.GetReference(): f for f in b.GetFootprints()}
moves = [("H5", H5, -1, d) for d in STUDS] + [(h, at, 1, d) for h, at in panel_check.INSERTS.items() for d in SCREWS]
for ref, at, way, (x, y) in moves:
    fps[ref].SetPosition(V(at[0] + way * x + 40, at[1] + way * y + 40))
    out[f"{ref} {x} {y}"] = panel_check.check(b)
    fps[ref].SetPosition(V(at[0] + 40, at[1] + 40))
pcbnew.SaveBoard(sys.argv[2] + "/w.kicad_pcb", board())
b = runpy.run_path(sys.argv[1] + "/routing/common.py")["Board"](sys.argv[2] + "/w.kicad_pcb")
b.clear_copper()
b.pads = [p for p in b.pads if p[6].GetParentFootprint().GetReference() == "H5"]
b.rules = []
fits = lambda x, y: b.gnd_via_fits(x + 40, y + 40)
out["rings"] = [[[x - 40, y - 40] for x, y in r] for r in b.rings]
out["vias"] = [fits(*p) for p in ((93, 40), (91.35, 40), (91.25, 40), (78, 41), (65, 40), (65.2, 40), (SX + 3.45, SY), (SX + 3.35, SY))]
out["tracks"] = [b.gnd_track_fits(x + 40, 50 + 40, x + 40, 60 + 40, 0.3) for x in (SX + 3.3, SX + 3.2)]  # the stud's hole ends at SX + 2.6
out["H4"], out["H5"] = H4, H5
# For stitch.py: the edge, and one ground hole to start from. All the copper of the design takes a minute
b = board()
for t in list(b.GetTracks()):
    b.Delete(t)
for f in list(b.GetFootprints()):
    if f.GetReference() != "J2":
        b.Delete(f)
pcbnew.SaveBoard(sys.argv[2] + "/s.kicad_pcb", b)
for y, net in ((75, "HUB_A"), (85, "HUB_B"), (86.27, "HUB_C")):  # and signals through the free middle of the board, two of them close
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(pcbnew.VECTOR2I_MM(65, y)), t.SetEnd(pcbnew.VECTOR2I_MM(85, y)), t.SetWidth(pcbnew.FromMM(0.2)), t.SetNet(b.FindNet(net))
    b.Add(t)
pcbnew.SaveBoard(sys.argv[2] + "/t.kicad_pcb", b)
print("OUT" + json.dumps(out))
"""

STITCHED = r"""
import json, pcbnew, sys
vias = [t.GetPosition() for t in pcbnew.LoadBoard(sys.argv[1]).GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND"]
print("OUT" + json.dumps([[v.x / 1e6 - 40, v.y / 1e6 - 40] for v in vias]))
"""


def said(*command):
    """What a script printed after OUT."""
    p = subprocess.run([str(c) for c in command], capture_output=True, text=True)
    found = [l for l in p.stdout.splitlines() if l.startswith("OUT")]
    assert found, p.stdout + p.stderr
    return json.loads(found[0][3:])


def stitched(tmp, name="s", *options):
    """The ground vias of the board after stitch.py."""
    board = Path(tmp) / "stitched.kicad_pcb"
    subprocess.run([KPY, SCRIPTS / "routing" / "stitch.py", Path(tmp) / f"{name}.kicad_pcb", board, *options], check=True, capture_output=True)
    return said(KPY, "-c", STITCHED, board)


def exported(tmp):
    """What the router and the score read about the edge of the board."""
    board, items, score = Path(tmp) / "w.kicad_pcb", Path(tmp) / "items.json", Path(tmp) / "score"
    score.mkdir()
    for kind in ("kicad_pro", "kicad_dru"):
        shutil.copy(SCRIPTS.parent / f"calclock.{kind}", board.with_suffix("." + kind))
    for command in ((SCRIPTS / "routing" / "grid_export.py", board, items), (SCRIPTS / "score" / "geometry.py", board, score)):
        subprocess.run([str(c) for c in (KPY, *command)], check=True, capture_output=True)
    return json.loads(items.read_text()), json.loads((score / "geometry.json").read_text())


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            subprocess.run([KPY, "-c", "import pcbnew"], check=True, capture_output=True)
        except (OSError, subprocess.CalledProcessError):
            raise unittest.SkipTest("KiCad's Python is not here")
        with tempfile.TemporaryDirectory() as tmp:
            cls.out = said(KPY, "-c", CODE, SCRIPTS, tmp)
            cls.vias = stitched(tmp)
            cls.beside = {nets: stitched(tmp, "t", "--beside", nets) for nets in ("^HUB_", "^NONE$")}
            cls.items, cls.geometry = exported(tmp)

    def new(self, name):
        """Findings that the good board does not have."""
        return [l for l in self.out[name] if l not in self.out["good"]]

    def test_vias_beside_a_net(self):
        """On both sides of the track along y 35, x 25 to 45, and only for the nets of the option."""
        near = lambda nets, side: sorted(x for x, y in self.beside[nets] if 26 < x < 44 and 0.7 < (y - 35) * side < 1.15)
        for side in (-1, 1):
            xs = near("^HUB_", side)
            self.assertLess(max(b - a for a, b in zip([26, *xs], [*xs, 44])), 3.6, side)
            self.assertLess(len(near("^NONE$", side)), 4)

    def test_vias_between_two_close_nets(self):
        """At y 45 and 46.27, as far apart as the pins of the chips: 0.23 mm to each track."""
        xs = sorted(x for x, y in self.beside["^HUB_"] if 26 < x < 44 and 45.6 < y < 45.67)
        self.assertLess(max(b - a for a, b in zip([26, *xs], [*xs, 44])), 3.1)

    def test_the_router_stays_as_far_from_a_screw_as_drc_asks(self):
        """DRC measures from the edge of the hole, so its limit grows with the hole. H4 is at the insert, with a hole of 3.4 mm."""
        rule = (SCRIPTS.parent / "calclock.kicad_dru").read_text().split('(rule "screw head"', 1)[1]
        need = 1.7 + float(re.search(r"hole_clearance \(min ([\d.]+)mm", rule)[1])
        x, y = (c + 40 for c in self.out["H4"])
        rings = [[math.hypot(a - x, b - y) for a, b in i["poly"]] for i in self.items["items"] if i.get("keep") and i["layers"] == [0, 1]]
        self.assertGreaterEqual(max(min(r) for r in rings if max(r) < 5), need - 1e-6)

    def test_the_good_board_has_no_finding_about_its_holes(self):
        said = "\n".join(self.out["good"])
        for text in ("connector", "insert", "H4", "H5"):
            self.assertNotIn(text, said)

    def test_a_part_at_the_window_edge(self):
        self.assertRegex("\n".join(self.new("part at the window")), r"R12 body is 0\.\d+ mm from the board edge, need 1")

    def test_a_part_in_the_window(self):
        self.assertIn("R12 body is 0.00 mm from the board edge, need 1.0", self.new("part in the window"))

    def test_the_window_is_too_close_to_the_connector(self):
        self.assertEqual(self.new("window at the connector"), ["board edge is 0.30 mm from the panel 5 V connector, need 0.5"])

    def test_the_board_covers_the_connector(self):
        self.assertIn("board edge is 0.00 mm from the panel 5 V connector, need 0.5", self.new("no window"))

    def test_holes_off_their_place(self):
        self.assertEqual(self.new("H4 off"), ["H4 is 0.20 mm from the panel insert"])
        self.assertEqual(self.new("no H4"), ["H4 is missing: the hole for the panel insert at ({}, {})".format(*self.out["H4"])])

    def test_the_stud_may_be_further_left_or_down(self):
        for at in ("-0.3 0.3", "0.1 0", "0 -0.1"):
            self.assertEqual(self.new(f"H5 {at}"), [], at)
        for x, y in ((-0.31, 0), (0, 0.31), (0.11, 0), (0, -0.11), (0.1, -0.1)):
            self.assertEqual(self.new(f"H5 {x} {y}"), [f"H5: the panel stud is off its middle by x {x:+.2f}, y {y:+.2f} mm"])

    def test_the_screw_holes_keep_their_limit(self):
        for h in ("H1", "H2", "H3", "H4"):
            self.assertEqual(self.new(f"{h} 0.09 0"), [], h)
            for at in ("-0.11 0", "0 0.11", "0.11 0", "0 -0.11"):
                self.assertEqual(self.new(f"{h} {at}"), [f"{h} is 0.11 mm from the panel insert"], at)

    def test_a_part_at_the_stud(self):
        self.assertRegex("\n".join(self.new("part at the stud")), r"R12 body is 0\.\d+ mm from the stud hole, need 0\.5")

    def test_the_window_runs_the_other_way_round(self):
        self.assertEqual(self.out["rings"], [[[-4, 2.5], [96, 2.5], [96, 78], [-4, 78]], [[65.9, 28.5], [65.9, 53.5], [90.5, 53.5], [90.5, 28.5]]])

    def test_ground_vias_keep_off_the_window_and_the_stud(self):
        self.assertEqual(self.out["vias"], [True, True, False, False, True, False, True, False])

    def test_ground_tracks_keep_off_the_stud(self):
        self.assertEqual(self.out["tracks"], [True, False])

    def test_the_router_gets_the_window_and_the_stud(self):
        window = [[[105.9, 68.5], [105.9, 93.5], [130.5, 93.5], [130.5, 68.5]]]
        self.assertEqual(self.items["holes"], window)
        stud = [v + 40 for v in self.out["H5"]]
        rings = [i["poly"] for i in self.items["items"] if i.get("keep") and i["poly"] and math.dist(i["poly"][0], stud) < 3.2]
        self.assertEqual([round(math.dist(p, stud), 3) for p in rings[0]], [3.1] * 48)

    def test_the_score_gets_the_window(self):
        self.assertEqual(self.geometry["holes"], [[[65.9, 28.5], [65.9, 53.5], [90.5, 53.5], [90.5, 28.5]]])

    def test_ground_vias_run_along_the_window(self):
        """Along its top and its bottom, 1 mm from it. The vias of the outer edge are too far away to do this."""
        for side in (27.5, 54.5):
            xs = [x for x, y in self.vias if abs(y - side) < 0.01 and 65.9 <= x <= 90.5]
            self.assertGreaterEqual(len(xs), 3, side)


@unittest.skipUnless(shutil.which("node"), "node is not here")
class RouterTests(unittest.TestCase):
    """route.js with one net, whose two pads are left and right of a window. No KiCad needed."""

    def route(self, holes):
        pad = lambda x, cl: {"net": "SIG", "layers": [0], "poly": [[x, 9.5], [x + 1, 9.5], [x + 1, 10.5], [x, 10.5]], "hole": None, "pad": True, "name": f"R{cl}.1", "cl": cl}
        with tempfile.TemporaryDirectory() as tmp:
            given, made = Path(tmp) / "items.json", Path(tmp) / "tracks.json"
            given.write_text(json.dumps({"outline": [[0, 0], [30, 0], [30, 20], [0, 20]], "holes": holes, "items": [pad(4, 1), pad(25, 2)]}))
            subprocess.run(["node", SCRIPTS / "routing" / "route.js", given, made], check=True, capture_output=True)
            return [s for s in json.loads(made.read_text()) if not s.get("via")]

    def closest(self, tracks):
        """Shortest way from the middle of a track to the window, x 10 to 20, y 5 to 15. 0 is in it."""
        points = [(a[0] + (b[0] - a[0]) * i / 50, a[1] + (b[1] - a[1]) * i / 50) for a, b in ((t["a"], t["b"]) for t in tracks) for i in range(51)]
        return min(math.hypot(max(10 - x, 0, x - 20), max(5 - y, 0, y - 15)) for x, y in points)

    def test_a_track_goes_round_the_window(self):
        self.assertEqual(self.closest(self.route([])), 0)  # without a window it goes straight
        self.assertGreater(self.closest(self.route([[[10, 5], [10, 15], [20, 15], [20, 5]]])), 0.6)


if __name__ == "__main__":
    unittest.main()
