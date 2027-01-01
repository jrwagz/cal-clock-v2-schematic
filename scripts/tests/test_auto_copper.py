# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Tests of scripts/routing/auto/copper.py, and of the via holes in scripts/pad_copper.py, on a made-up board of 40 x 30 mm.

They need KiCad's Python. Under another Python, one test runs this file in KiCad's, or skips itself where KiCad is missing.
"""

import contextlib
import io
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SCRIPTS), str(SCRIPTS / "routing/auto")]

try:
    import pcbnew
except ImportError:
    pcbnew = None

if pcbnew is None:

    class InKiCad(unittest.TestCase):
        def test_in_kicads_python(self):
            from check import KPY

            try:
                there = subprocess.run([KPY, "-c", "import pcbnew"], capture_output=True).returncode == 0
            except OSError:
                there = False
            if not there:
                self.skipTest("KiCad's Python is not here")
            p = subprocess.run([KPY, __file__], capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

else:
    import copper
    import pad_copper
    from common import Board, is_via, xy
    from pcbnew import FromMM as F

    AT = pcbnew.VECTOR2I_MM
    TMP = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(TMP.cleanup)

    def made(pads, tracks=()):
        """A Board with one-pad parts {name: (net, x, y)} and tracks (net, width, points, layer)."""
        path = tempfile.mktemp(".kicad_pcb", dir=TMP.name)
        b = pcbnew.NewBoard(path)
        ring = [(0, 0), (40, 0), (40, 30), (0, 30)]
        for p, q in zip(ring, ring[1:] + ring[:1]):
            s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_SEGMENT)
            s.SetLayer(pcbnew.Edge_Cuts), s.SetStart(AT(*p)), s.SetEnd(AT(*q))
            b.Add(s)
        for net in {"GND", *(n for n, *_ in pads.values()), *(n for n, *_ in tracks)}:
            b.Add(pcbnew.NETINFO_ITEM(b, net))
        for ref, (net, x, y) in pads.items():
            f = pcbnew.FOOTPRINT(b)
            f.SetReference(ref)
            b.Add(f)
            p = pcbnew.PAD(f)
            p.SetNumber("1"), p.SetSize(AT(0.6, 0.6)), p.SetShape(pcbnew.PAD_SHAPE_RECT)
            p.SetAttribute(pcbnew.PAD_ATTRIB_SMD), p.SetLayerSet(pcbnew.PAD.SMDMask())
            f.Add(p)
            f.SetPosition(AT(x, y))
            f.Reference().SetVisible(False)
            p.SetNet(b.FindNet(net))
        b.Save(path)
        B = Board(path)
        B.avoid_names()
        for t in tracks:
            B.track(*t)
        return B

    fences = lambda B: [z for z in B.b.Zones() if z.GetZoneName().startswith("FENCE:")]
    covers = lambda zs, x, y: any(z.Outline().Contains(AT(x, y)) for z in zs)
    vias = lambda B, net: [xy(t.GetPosition()) for t in B.b.GetTracks() if is_via(t) and t.GetNetname() == net]

    class GuardTests(unittest.TestCase):
        def test_twins_prepares_supply_and_exports_pad_clearance(self):
            board = made({"F1": ("V", 5, 5)}, [("V", 0.3, [(5, 5), (8, 5)], pcbnew.B_Cu)])
            board.fp["F1"].FindPadByNumber("1").SetLocalClearance(F(0.6))
            config, src, dst, items = [Path(TMP.name) / n for n in ("c.json", "in.kicad_pcb", "out.kicad_pcb", "items.json")]
            group = {"width": 0.2, "groups": [["1"]]}
            config.write_text(json.dumps({"supplies": {"V": {"width": 0.6, "escape": {"F1": group}}}}))
            board.save(src)
            copper.main("twins", str(config), str(src), str(dst))
            subprocess.run([sys.executable, SCRIPTS / "routing/grid_export.py", dst, items], check=True)
            exported = json.loads(items.read_text())["items"]
            self.assertEqual([i.get("clearance") for i in exported if i.get("pad")], [0.6])
            result = Board(dst)
            self.assertEqual(sorted(t.GetWidth() for t in result.b.GetTracks()), [F(0.2), F(0.4)])

        def test_zero_fence_drops_pair_guard(self):
            board = made({"P1": ("P", 5, 5)}, [("P", 0.3, [(5, 5), (15, 5)])])
            src, dst = (str(Path(TMP.name) / n) for n in ("pair.kicad_pcb", "guard.kicad_pcb"))
            board.save(src)
            for length in (10, 0):
                copper.main("fence", src, dst, str(length), "--pair", "P", "N")
                result = Board(dst)
                self.assertEqual(covers(result.b.Zones(), 10, 5), bool(length))

        def test_blocked_escape_restores_ground(self):
            pads = {"F1": ("V", 5, 5), "S1": ("S", 10, 10), "G1": ("GND", 15, 10)}
            tracks = [("V", 0.2, [(5, 5), (7, 5)]), ("GND", 0.5, [(5, 5.81), (7, 5.81)]),
                      ("S", 0.2, [(5, 4.35), (7, 4.35)])]
            board = made(pads, tracks)
            copper.reserve(board, {"V": {"by_track": {"F1.1": 0.4}}})
            widths = {t.GetNetname(): t.GetWidth() for t in board.b.GetTracks()}
            self.assertEqual((widths["V"], widths["GND"]), (F(0.2), F(0.5)))

        def test_other_via_at_three_tenths(self):
            board = made({"V1": ("V", 5, 5), "G1": ("GND", 15, 10)})
            board.via("GND", 10, 5.8)
            shape = pcbnew.SHAPE_SEGMENT(AT(8, 5), AT(12, 5), F(0.4))
            self.assertTrue(copper.free(board, shape, pcbnew.F_Cu, "V"))

        def test_small_supply_pad_leaves_by_nearest_edge(self):
            board = made({"U1": ("V", 5, 5), "U2": ("GND", 15, 5)})
            board.fp["U1"].FindPadByNumber("1").SetPosition(AT(5, 4))
            group = {"width": 0.2, "groups": [["1"]]}
            copper.escape(board, {"V": {"width": 0.6, "escape": {"U1": group, "U3": group}}})
            with self.assertRaises(ValueError):
                copper.escape(board, {"V": {"width": 0.6, "escape": {"U2": group}}})
            track, = board.b.GetTracks()
            self.assertEqual((track.GetWidth(), xy(track.GetStart())), (F(0.2), (5, 3.1)))

        def test_supply_escape_and_back_neck(self):
            pads = {"F1": ("V", 5, 5), "U2": ("V", 15, 5), "C1": ("GND", 5, 5.81)}
            tracks = [("V", 0.2, [(5, 5), (7, 5)]), ("GND", 0.5, [(5, 5.81), (7, 5.81)]),
                      ("V", 0.45, [(8, 5), (14, 5)], pcbnew.B_Cu)]
            board = made(pads, tracks)
            from unittest.mock import patch
            with patch("copper_paths.PATHS", [("F1.1", "U2.1", 1, 0.4)]):
                copper.reserve(board, {"V": {"by_track": {"F1.1": 0.4}}})
            self.assertEqual(sorted(t.GetWidth() for t in board.b.GetTracks()), [400000, 400000, 450000])
            with patch("copper_paths.PATHS", [("F1.1", "U2.1", 1, 0.5)]):
                copper.reserve(board, {"V": {}})
            self.assertEqual(max(t.GetWidth() for t in board.b.GetTracks()), 500000)

        def test_only_opposite_front_pair(self):
            tracks = [
                ("P", 0.3, [(5, 5), (15, 5)]),
                ("N", 0.3, [(5, 5.5), (15, 5.5)]),
                ("S", 0.3, [(5, 9), (15, 9)]),
                ("P", 0.3, [(5, 12), (15, 12)], pcbnew.B_Cu),
            ]
            pads = {n: (n, 5, y) for n, y in (("P", 5), ("N", 5.5), ("S", 9))}
            board = made(pads, tracks)
            copper.guard_pair(board, ["P", "N"])
            zones = list(board.b.Zones())
            for y in (4.7, 5, 5.5, 5.8):
                self.assertTrue(covers(zones, 10, y))
            for y in (4.5, 9, 12):
                self.assertFalse(covers(zones, 10, y))
            for zone in zones:
                self.assertTrue(zone.GetIsRuleArea() and zone.IsOnLayer(pcbnew.B_Cu))
                self.assertFalse(zone.IsOnLayer(pcbnew.F_Cu) or zone.GetDoNotAllowZoneFills())
                self.assertTrue(zone.GetDoNotAllowTracks() and zone.GetDoNotAllowVias())

    class FenceTests(unittest.TestCase):
        PADS = {"A1": ("S", 5, 5), "A2": ("S", 15, 5), "A3": ("S", 35, 5), "P1": ("P", 10, 6), "P2": ("P", 10, 14)}

        def test_only_short_ways_and_only_tracks(self):
            B = made(self.PADS)
            copper.fence(B, 12, ["P"])
            self.assertTrue(covers(fences(B), 7, 5))
            self.assertFalse(covers(fences(B), 25, 5), "20 mm is longer than 12")
            for z in fences(B):
                self.assertEqual((z.GetDoNotAllowTracks(), z.GetDoNotAllowVias(), z.GetDoNotAllowZoneFills(), z.IsOnLayer(pcbnew.B_Cu)), (True, False, False, False))

        def test_room_at_the_pads_of_free_nets(self):
            B = made(self.PADS)
            copper.fence(B, 12, ["P*"])
            self.assertFalse(covers(fences(B), 10, 5), "0.7 mm from pad P1")
            self.assertFalse(any("FENCE:P" == z.GetZoneName() for z in fences(B)))

        def test_no_length_no_fence(self):
            B = made(self.PADS)
            copper.fence(B, 0, ["P"])
            self.assertEqual(fences(B), [])

    class TakeTests(unittest.TestCase):
        def test_tracks_come_and_drawings_stay(self):
            """The outside tool moved the copper of the logo to the silkscreen."""
            pads = {"A1": ("S", 5, 5), "A2": ("S", 15, 5)}
            B, other = made(pads, [("S", 0.2, [(5, 9), (15, 9)])]), made(pads, [("S", 0.3, [(5, 5), (15, 5)])])
            other.via("S", 10, 5)
            for board, layer in ((B, pcbnew.F_Cu), (other, pcbnew.F_SilkS)):
                s = pcbnew.PCB_SHAPE(board.b, pcbnew.SHAPE_T_SEGMENT)
                s.SetLayer(layer), s.SetStart(AT(20, 20)), s.SetEnd(AT(25, 20))
                board.b.Add(s)
            path = str(Path(TMP.name) / "routed.kicad_pcb")
            other.save(path)
            copper.take(B, path)
            lines = [t for t in B.b.GetTracks() if not is_via(t)]
            self.assertEqual([(xy(t.GetStart()), xy(t.GetEnd()), t.GetWidth()) for t in lines], [((5, 5), (15, 5), F(0.3))])
            self.assertEqual(vias(B, "S"), [(10, 5)])
            self.assertEqual({d.GetLayer() for d in B.b.GetDrawings()}, {pcbnew.F_Cu, pcbnew.Edge_Cuts})

    class GroundTests(unittest.TestCase):
        def test_a_via_at_each_pad_and_along_the_edge(self):
            B = made({"C1": ("GND", 20, 15), "C2": ("GND", 10, 15)})
            copper.ground(B, {"skip": ["C2"], "vias": {"C1": 2}, "edge": 9})
            near = lambda x, y: sum(abs(u - x) < 3 and abs(v - y) < 3 for u, v in vias(B, "GND"))
            self.assertEqual((near(20, 15), near(10, 15)), (2, 0))
            top = sorted(u for u, v in vias(B, "GND") if abs(v - 1) < 0.01)
            self.assertGreaterEqual(len(top), 4)
            self.assertLess(max(b - a for a, b in zip(top, top[1:])), 11)

        AT = {"C2.2": (8, 8), "D1.1": (16, 8), "U4.19": (24, 8), "C3.2": (32, 8)}  # the score asks for two at C2.2 and U4.19

        def joined(self, skip=(), more={}, walls=(), net="GND", steps=("early",), later=()):
            """Ground vias at the end of a front track from the middle of each pad, and what the steps say. later: pads that come after the first step."""
            B = made({n.split(".")[0]: (net, *p) for n, p in self.AT.items()} | {"G1": ("GND", 20, 22), "S1": ("S", 35, 25)} | {f"W{i}": ("S", *p) for i, p in enumerate(walls)})
            for n in self.AT:
                B.fp[n.split(".")[0]].FindPadByNumber("1").SetNumber(n.split(".")[1])
            said = io.StringIO()
            with contextlib.redirect_stdout(said):
                for step in steps:
                    spec = {"skip": skip, "vias": more, "edge": 99}
                    copper.second_vias(B, spec) if step == "late" else copper.ground(B, spec, step == "early")
                    for p in later:
                        B.track("S", 0.2, [p, (p[0] + 0.1, p[1])])
            near = lambda p, q: math.dist(p, q) < 0.01
            ends = lambda p: [t[2:4] for t in B.tracks if near(t[:2], p) and t[5] == "GND" and t[6] == pcbnew.F_Cu]
            return [sum(any(near(v, e) for e in ends(p)) for v in vias(B, "GND")) for p in self.AT.values()], said.getvalue()

        def test_two_at_the_pads_that_the_score_asks_for(self):
            self.assertEqual(self.joined(), ([2, 1, 2, 1], ""))

        def test_the_board_file_can_ask_for_more_or_for_none(self):
            self.assertEqual(self.joined(more={"C2": 3, "U4": 1, "C3": 2}), ([3, 1, 2, 2], ""))
            self.assertEqual(self.joined(skip=["C2", "U4.19"]), ([0, 1, 0, 1], ""))

        def test_no_ground_via_at_a_pad_of_another_net(self):
            self.assertEqual(self.joined(net="S"), ([0, 0, 0, 0], ""))

        def test_late_vias_come_after_the_signals_and_not_twice(self):
            self.assertEqual(self.joined(steps=["ground"]), ([1, 1, 1, 1], ""))
            for steps in ["ground", "late"], ["ground", "late", "late"], ["late"], ["early", "late"]:
                self.assertEqual(self.joined(steps=steps)[0][::2], [2, 2], steps)
            self.assertEqual(self.joined(steps=["ground", "late"]), ([2, 1, 2, 1], ""))
            self.assertEqual(self.joined(steps=["ground", "late"], skip=["C2", "U4.19"]), ([0, 1, 0, 1], ""))
            self.assertEqual(self.joined(steps=["ground", "late"], net="S"), ([0, 0, 0, 0], ""))

        def test_a_late_via_has_no_room_where_signals_took_it(self):
            round_ = [(8 + r * math.cos(a), 8 + r * math.sin(a)) for r in (1, 1.7, 2.4) for a in (i * math.pi / 6 for i in range(12))]
            self.assertEqual(self.joined(steps=["ground", "late"], later=round_), ([1, 1, 2, 1], "ground vias at C2.2: 1 of 2 fit\n"))
            self.assertEqual(self.joined(steps=["early", "late"], later=round_), ([2, 1, 2, 1], ""))

        def test_the_steps_of_the_command_line(self):
            """ground alone: one via. ground early, or the pours: two."""
            B = made({"C2": ("GND", 8, 8), "A1": ("V", 20, 8)}, [("V", 0.6, [(20, 8), (25, 8)], pcbnew.F_Cu)])
            B.fp["C2"].FindPadByNumber("1").SetNumber("2")
            src, cfg, one, two, late = (str(Path(TMP.name) / n) for n in ("s.kicad_pcb", "s.json", "s1.kicad_pcb", "s2.kicad_pcb", "s3.kicad_pcb"))
            B.save(src)
            Path(cfg).write_text(json.dumps({"ground": {"skip": [], "vias": {}, "edge": 99}, "supplies": {"V": {"width": 0.6, "pour": 2}}}))
            copper.main("ground", cfg, src, one), copper.main("ground", cfg, src, two, "early"), copper.main("pours", cfg, one, late)
            near = lambda f: sum(math.dist(v, (8, 8)) < 3 for v in vias(Board(f), "GND"))
            self.assertEqual([near(one), near(two), near(late)], [1, 2, 2])

        def test_it_says_where_the_second_has_no_room(self):
            turn = lambda a, r=1.4: (8 + r * math.cos(math.radians(a)), 8 + r * math.sin(math.radians(a)))
            ring = [turn(0, 1.9), *(turn(a) for a in range(45, 316, 30))]  # one free place, to the right of the pad
            self.assertEqual(self.joined(walls=ring), ([1, 1, 2, 1], "ground vias at C2.2: 1 of 2 fit\n"))

    class FreeTests(unittest.TestCase):
        """Room for a track of V along y = 15, 0.6 mm wide."""

        def fits(self, B, **k):
            return copper.free(B, pcbnew.SHAPE_SEGMENT(AT(10, 15), AT(20, 15), F(0.6)), pcbnew.F_Cu, "V", **k)

        def test_pads_of_others(self):
            for net, y, to_pads, fits in (("S", 15.8, 0.25, False), ("S", 15.9, 0.25, True), ("S", 15.9, 0.35, False), ("V", 15.4, 0.25, True)):
                self.assertEqual(self.fits(made({"A1": (net, 15, y)}), to_pads=to_pads), fits, (net, y, to_pads))

        def test_rule_areas(self):
            for y, fits in ((15, False), (18, True)):
                B = made({"A1": ("V", 5, 5)})
                z = pcbnew.ZONE(B.b)
                z.SetIsRuleArea(True), z.SetLayer(pcbnew.F_Cu), z.SetDoNotAllowTracks(True)
                z.Outline().NewOutline()
                for x, dy in ((14, -1), (16, -1), (16, 1), (14, 1)):
                    z.Outline().Append(AT(x, y + dy))
                B.b.Add(z)
                path = tempfile.mktemp(".kicad_pcb", dir=TMP.name)
                B.save(path)
                self.assertEqual(self.fits(Board(path)), fits, y)

    class TwinTests(unittest.TestCase):
        CONFIG = {"supplies": {"V": {"twin": True}, "W": {"width": 0.6}}}

        def board(self, *tracks):
            B = made({"A1": ("V", 5, 5)} | {f"X{n}": (n, 35, 3 + 4 * i) for i, n in enumerate("SPNW")}, [("V", 0.8, [(10, 15), (20, 15)], pcbnew.B_Cu), *tracks])
            B.via("V", 10, 15), B.via("W", 30, 25)
            return B

        def test_a_second_via_joined_on_both_sides(self):
            B = self.board()
            copper.twins(B, self.CONFIG)
            (a, b), links = vias(B, "V"), [t for t in B.b.GetTracks() if not is_via(t) and t.GetWidth() == F(0.6)]
            self.assertTrue(0.69 < ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5 < 1.7)
            self.assertEqual({t.GetLayer() for t in links}, {pcbnew.F_Cu, pcbnew.B_Cu})
            self.assertEqual(len(vias(B, "W")), 1)

        def test_not_near_other_tracks(self):
            B = self.board(("P", 0.3, [(9, 5), (9, 25)]), ("S", 0.2, [(11.2, 5), (11.2, 25)]), ("W", 0.2, [(5, 14.2), (15, 14.2)]))
            copper.twins(B, self.CONFIG)
            for x, y in vias(B, "V"):
                self.assertTrue(9.15 + 0.39 <= x - 0.3 and x + 0.3 <= 11.1 - 0.39 and y - 0.3 >= 14.3 + 0.39, (x, y))
            self.assertEqual(len(vias(B, "V")), 2)

        def test_no_hole_at_a_pad_that_gets_paste(self):
            """Also not at a pad of its own net: solder would run into the hole, and DRC does not look."""
            B = made({"A1": ("V", 5, 5), "U1": ("V", 8.75, 15)}, [("V", 0.8, [(10, 15), (20, 15)], pcbnew.B_Cu)])
            B.via("V", 10, 15)
            copper.twins(B, self.CONFIG)
            (x, y), _ = sorted(vias(B, "V"))
            self.assertGreater(math.hypot(max(0, abs(x - 8.75) - 0.3), max(0, abs(y - 15) - 0.3)) - 0.15, 0.149, (x, y))  # the first choice leaves 0.1

        def test_no_room(self):
            ring = [(8.8, 13.8), (11.2, 13.8), (11.2, 16.2), (8.8, 16.2), (8.8, 13.8)]
            for near in (("S", 0.2, ring), ("S", 0.2, ring, pcbnew.B_Cu), ("P", 0.3, [(9.5, 5), (9.5, 25)])):
                B = self.board(near)
                copper.twins(B, self.CONFIG)
                self.assertEqual(len(vias(B, "V")), 1, near[0])

        def test_not_at_the_board_edge(self):
            B = self.board()
            B.via("V", 1.2, 15)
            copper.twins(B, self.CONFIG)
            self.assertEqual(len(vias(B, "V")), 4)
            self.assertGreaterEqual(min(x for x, _ in vias(B, "V")), 0.85)

    class NeckTests(unittest.TestCase):
        def test_ground_that_nearly_meets_between_two_pads(self):
            """0.565 mm between the pads leaves 0.165 mm for the ground, less than its least width: two tongues with a gap between them.

            With 0.05 mm of overlap the gap is too narrow for a fab, with 0.4 mm it is wide enough."""
            for overlap, cuts, options in ((-0.05, 1, ["--cut-necks"]), (0.4, 0, ["--cut-necks"]), (-0.05, 0, [])):
                B = made({"A1": ("S", 20, 15), "A2": ("P", 21.165, 15.6 - overlap), "C1": ("GND", 35, 25)}, [("GND", 0.5, [(35, 25), (35, 24)])])
                B.via("GND", 35, 24)
                for layer, name in ((pcbnew.F_Cu, "GND_F"), (pcbnew.B_Cu, "GND_B")):
                    B.zone(name, "GND", layer, B.ol, 0, min_width=0.2, clearance=0.2)
                src, dst = (str(Path(TMP.name).resolve() / f"neck{n}.kicad_pcb") for n in "ab")
                B.save(src)
                p = subprocess.run([sys.executable, str(SCRIPTS / "routing/stitch.py"), src, dst, *options], capture_output=True, text=True)
                said = [l for l in p.stdout.splitlines() if l.startswith("Necks")]
                self.assertTrue(said, p.stderr)
                self.assertEqual(said[0].count("("), cuts, (overlap, options, said))
                gap = pcbnew.SHAPE_CIRCLE(AT(20.58, 15.33), F(0.1))
                ground = [z for z in pcbnew.LoadBoard(dst).Zones() if z.GetZoneName() == "GND_F"][0].GetFilledPolysList(pcbnew.F_Cu)
                if overlap < 0:  # without the option the tongues stay
                    self.assertEqual(ground.Collide(gap, 0), not options)

        def test_a_pour_that_ends_beside_a_track_of_its_own_net(self):
            """DRC sees one net, but no fab can etch 0.08 mm. 0.15 mm is wide enough. The slit is long: a cut at one point would leave the rest."""
            for gap, cuts in (0.08, 1), (0.15, 0):
                B = made({"A1": ("V", 10, 12), "A2": ("V", 20, 15), "C1": ("GND", 35, 25)}, [("V", 0.6, [(10, 12), (5, 12), (5, 15), (20, 15)])])
                B.zone("V", "V", pcbnew.F_Cu, [(8, 9), (18, 9), (18, 14.7 - gap), (8, 14.7 - gap)], 10)
                B.via("GND", 35, 24)
                src, dst = (str(Path(TMP.name).resolve() / f"slit{n}.kicad_pcb") for n in "ab")
                B.save(src)
                p = subprocess.run([sys.executable, str(SCRIPTS / "routing/stitch.py"), src, dst, "--cut-necks"], capture_output=True, text=True)
                said = [l for l in p.stdout.splitlines() if l.startswith("Necks")]
                self.assertTrue(said, p.stderr)
                self.assertEqual(said[0].count("("), cuts, (gap, said))
                pour = [z for z in pcbnew.LoadBoard(dst).Zones() if z.GetZoneName() == "V"][0].GetFilledPolysList(pcbnew.F_Cu)
                self.assertTrue(pour.Collide(AT(13, 14), 0))
                for x in 9, 13, 17:
                    self.assertEqual(pour.Collide(AT(x, 14.7 - gap - 0.05), 0), not cuts)

    class IslandTests(unittest.TestCase):
        def test_a_piece_of_ground_inside_a_loop_gets_a_via(self):
            ring = [(10, 10), (11.8, 10), (11.8, 16.2), (18, 16.2), (18, 18), (10, 18), (10, 10)]  # an L: its middle lies outside it
            B = made({"A1": ("V", 10, 10), "C1": ("GND", 30, 20)}, [("V", 0.3, ring)])
            B.via("GND", 30, 21)
            copper.pours(B, {})
            src = str(Path(TMP.name) / "loop.kicad_pcb")
            B.save(src)
            for options, inside in ((), 0), (("--islands",), 1):
                dst = src.replace("loop", f"loop{inside}")
                p = subprocess.run([sys.executable, str(SCRIPTS / "routing/stitch.py"), src, dst, *options], capture_output=True, text=True)
                self.assertEqual(p.returncode, 0, p.stderr)
                b = pcbnew.LoadBoard(dst)
                vias = [xy(t.GetPosition()) for t in b.GetTracks() if is_via(t)]
                self.assertEqual(sum(10 < x < 18 and 10 < y < 18 and (x < 11.8 or y > 16.2) for x, y in vias), inside)
                ground = [z for z in b.Zones() if z.GetZoneName() == "GND_F"][0].GetFilledPolysList(pcbnew.F_Cu)
                self.assertEqual(ground.Collide(AT(10.9, 11), 0), bool(inside))
                # A piece where no via fits must still be left out at the next fill: nothing joins it
                self.assertEqual({z.GetIslandRemovalMode() for z in b.Zones() if z.GetNetname() == "GND"}, {pcbnew.ISLAND_REMOVAL_MODE_ALWAYS})

    class ViaPlaceTests(unittest.TestCase):
        def test_no_hole_at_a_ground_pad(self):
            """0.15 mm from the edge of the hole to the pad, or solder runs into it. DRC does not look at pads of the same net."""
            pads = {f"G{i}": ("GND", 5.2 + 1.7 * i, 15.8) for i in range(12)}
            B = made(pads | {"A1": ("S", 5, 15), "A2": ("S", 25, 15)}, [("S", 0.2, [(5, 15), (25, 15)])])
            B.via("GND", 35, 24)
            src, dst = (str(Path(TMP.name) / f"beside{n}.kicad_pcb") for n in "ab")
            B.save(src)
            p = subprocess.run([sys.executable, str(SCRIPTS / "routing/stitch.py"), src, dst, "--beside", "^S$"], capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            gap = lambda v, x, y: math.hypot(max(0, abs(v[0] - x) - 0.3), max(0, abs(v[1] - y) - 0.3)) - 0.15
            gaps = [gap(v, x, y) for v in vias(Board(dst), "GND") for _, x, y in pads.values()]
            self.assertGreater(min(gaps), 0.149)
            self.assertLess(min(gaps), 0.5)  # and there are vias beside the pads

    class HolesBesidePasteTests(unittest.TestCase):
        """The pad is 0.6 mm square at (10, 10), the hole 0.3 mm, so 0.45 from middle to middle is a gap of 0."""

        def found(self, dx, dy=0.0, ref="A1", number="1", net="GND", via_net="GND", turn=0, back=False, paste=True, drill=0.3):
            B = made({ref: (net, 10, 10), "Z1": (via_net, 30, 25)})
            pad = B.fp[ref].FindPadByNumber("1")
            pad.SetNumber(number)
            if back:
                B.fp[ref].Flip(AT(10, 10), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
            B.fp[ref].SetOrientationDegrees(turn)
            if not paste:
                pad.SetLayerSet(pad.GetLayerSet().RemoveLayer(pcbnew.F_Paste))
            v = pcbnew.PCB_VIA(B.b)
            v.SetPosition(AT(10 + dx, 10 + dy)), v.SetDrill(F(drill)), v.SetWidth(F(0.6)), v.SetNet(B.b.FindNet(via_net))
            B.b.Add(v)
            return pad_copper.holes_beside_paste(B.b)

        def test_the_limit(self):
            self.assertEqual(pad_copper.HOLE_TO_PASTE, 0.1)
            self.assertEqual(self.found(0.55), [])  # exactly 0.10
            self.assertEqual(self.found(0.548), ["the hole of the GND via at (10.55, 10.00) is 0.098 mm from A1.1 on F.Cu, needs 0.10 mm"])
            self.assertEqual(len(self.found(0.55, drill=0.32)), 1)  # from the edge of the hole, not from its middle
            self.assertEqual(self.found(0.3 + 0.18, 0.3 + 0.18), [])  # 0.105 from the corner
            self.assertIn("is in A1.1", self.found(0)[0])

        def test_the_back(self):
            self.assertIn("0.050 mm from A1.1 on B.Cu", self.found(0.5, back=True)[0])
            self.assertEqual(self.found(0.55, back=True), [])

        def test_a_turned_pad(self):
            self.assertIn("A1.1", self.found(0.62, turn=45)[0])  # its corner is 0.424 from the middle
            self.assertEqual(self.found(0.68, turn=45), [])
            self.assertEqual(self.found(0.4, 0.4, turn=45), [])  # 0.116 from its flat side

        def test_another_net(self):
            self.assertIn("the +5V via", self.found(0.5, via_net="+5V")[0])

        def test_a_pad_without_paste(self):
            self.assertEqual(self.found(0.5, paste=False), [])

        def test_a_heat_pad(self):
            for ref, number in ("U2", "2"), ("U3", "41"):
                self.assertEqual(self.found(0.1, ref=ref, number=number), [])  # the whole hole is in the pad
                self.assertEqual(len(self.found(0.2, ref=ref, number=number)), 1)  # half in: solder runs out at the edge
                self.assertEqual(len(self.found(0.5, ref=ref, number=number)), 1)
            # other pads that must be solid, but not for heat, and the supply pin of the LDO
            for ref, number, net in ("J1", "A1", "GND"), ("C2", "1", "+5V"), ("U2", "1", "+5V"), ("U2", "3", "GND"):
                self.assertEqual(len(self.found(0.1, ref=ref, number=number, net=net)), 1)

        def test_the_paste_under_the_radio_module(self):
            """It is in small pads without number, net or copper, over the pad 41, which has no paste of its own."""
            for number, count in ("41", 0), ("9", 1):
                B = made({"U3": ("GND", 10, 10)})
                pad = B.fp["U3"].FindPadByNumber("1")
                small = pcbnew.PAD(pad)
                small.SetNumber(""), small.SetAttribute(pcbnew.PAD_ATTRIB_SMD), small.SetSize(AT(0.4, 0.4)), small.SetPosition(AT(10, 10))
                small.SetLayerSet(pad.GetLayerSet().RemoveLayer(pcbnew.F_Cu))
                pad.SetNumber(number), pad.SetLayerSet(pad.GetLayerSet().RemoveLayer(pcbnew.F_Paste))
                B.fp["U3"].Add(small)
                v = pcbnew.PCB_VIA(B.b)
                v.SetPosition(AT(10, 10)), v.SetDrill(F(0.3)), v.SetWidth(F(0.6)), v.SetNet(B.b.FindNet("GND"))
                B.b.Add(v)
                found = pad_copper.holes_beside_paste(B.b)
                self.assertEqual(len(found), count)
                self.assertTrue(all("U3.paste" in t for t in found))

    class PourTests(unittest.TestCase):
        def test_no_pour_at_a_pad_that_carries_heat(self):
            # pad_copper.py lists U2.2 for its heat, knows no U2.9, and lists U3.41 for another reason
            for ref, number, near in ("U2", "2", False), ("U2", "9", True), ("U3", "41", True):
                B = made({ref: ("GND", 15, 16.2), "A1": ("V", 5, 15), "A2": ("V", 25, 15)}, [("V", 0.6, [(5, 15), (25, 15)])])
                B.fp[ref].FindPadByNumber("1").SetNumber(number)
                copper.pours(B, {"V": {"width": 0.6, "pour": 4}})
                pour = [z for z in B.b.Zones() if z.GetNetname() == "V"]
                self.assertTrue(covers(pour, 15, 15) and covers(pour, 10, 16.5))
                self.assertEqual(covers(pour, 15, 16.8) or covers(pour, 14.2, 16.2), near)

        def test_pours_keep_the_names_of_the_board(self):
            """The rules and checks of a board can ask for a pour by its name. The largest piece gets the name of the largest old pour."""
            tracks = [("V", 0.6, [(5, 5), (8, 5)]), ("V", 0.6, [(5, 20), (25, 20)]), ("V", 0.6, [(30, 5), (35, 5)])]
            made_ = lambda: made({"A1": ("V", 5, 5), "A2": ("V", 5, 20), "A3": ("V", 30, 5), "C1": ("GND", 35, 25)}, tracks)
            old = made_()
            for name, size in ("V_SMALL", 1), ("V_BIG", 5):
                old.zone(name, "V", pcbnew.F_Cu, [(5, 5), (5 + size, 5), (5 + size, 9), (5, 9)], 4)
            src, cfg, dst, before = (str(Path(TMP.name) / n) for n in ("names.kicad_pcb", "names.json", "named.kicad_pcb", "before.kicad_pcb"))
            made_().save(src), old.save(before)
            Path(cfg).write_text(json.dumps({"ground": {"skip": []}, "supplies": {"V": {"width": 0.6, "pour": 2}}}))
            for more, names in ([], ["V", "V_2", "V_3"]), ([before], ["V_BIG", "V_SMALL", "V_BIG_3"]):
                copper.main("pours", cfg, src, dst, *more)
                zones = {z.GetZoneName(): z for z in pcbnew.LoadBoard(dst).Zones() if z.GetNetname() == "V"}
                self.assertEqual(sorted(zones, key=lambda n: -zones[n].Outline().Area()), names)

        def test_no_slit_where_the_pour_stops_beside_a_track(self):
            B = made({"U2": ("GND", 15, 16.2), "A1": ("V", 5, 15.3), "A2": ("V", 25, 15.3)}, [("V", 0.6, [(5, 15.3), (25, 15.3)])])
            B.fp["U2"].FindPadByNumber("1").SetNumber("2")
            copper.pours(B, {"V": {"width": 0.6, "pour": 4}})
            pcbnew.ZONE_FILLER(B.b).Fill(B.b.Zones())
            all_ = pcbnew.SHAPE_POLY_SET([z for z in B.b.Zones() if z.GetNetname() == "V"][0].GetFilledPolysList(pcbnew.F_Cu))
            for t in B.b.GetTracks():
                t.TransformShapeToPolygon(all_, pcbnew.F_Cu, 0, F(0.02), pcbnew.ERROR_INSIDE)
            all_.Simplify()
            before = all_.Area()
            for grow in (0.05, -0.05):  # fills what is narrower than a fab can etch
                all_.Inflate(F(grow), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, F(0.002))
            self.assertLess((all_.Area() - before) / 1e12, 0.05)  # 0.04 at the corners, 0.16 with the slit

        def linked(self, *pins, other=(6.27, 20)):
            """The widths of the tracks that join these pins (part, x, y) of one supply. `other` is a ground pad."""
            B = made({ref: ("V", 5, 15) for ref, *_ in pins} | {"X": ("GND", *other)})
            for n, (ref, x, y) in enumerate(pins, 1):
                f = B.fp[ref]
                pad = f.FindPadByNumber("1")
                if pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:  # the first pin of this part is done
                    pad = pcbnew.PAD(f)
                    f.Add(pad)
                    pad.SetNumber(str(n))
                pad.SetPosition(AT(x, y))
                pad.SetAttribute(pcbnew.PAD_ATTRIB_PTH)
                pad.SetLayerSet(pcbnew.PAD.PTHMask())
                pad.SetSize(AT(1, 1))
                pad.SetDrillSize(AT(0.5, 0.5))
                pad.SetNet(B.net("V"))
            path = str(Path(TMP.name) / "pins.kicad_pcb")
            B.save(path)
            B = Board(path)
            copper.pours(B, {"V": {"width": 0.6}})
            return [t.GetWidth() for t in B.b.GetTracks()]

        def test_supply_pins_link_only_when_clear(self):
            pins = ("J1", 5, 15), ("J1", 7.54, 15)
            self.assertEqual(self.linked(*pins), [F(0.6)])
            self.assertEqual(self.linked(*pins, other=(6.27, 15)), [])

        def test_only_neighbours_in_one_row_of_one_part_link(self):
            self.assertEqual(self.linked(("J1", 5, 15), ("J1", 5, 17.54)), [F(0.6)])
            for what, *pins in (("diagonal", ("J1", 5, 15), ("J1", 6.8, 16.8)), ("far", ("J1", 5, 15), ("J1", 10.08, 15)), ("two parts", ("J1", 5, 15), ("J2", 7.54, 15))):
                self.assertEqual(self.linked(*pins), [], what)

        def test_by_track_never_narrows(self):
            B = made({"A1": ("V", 5, 15), "A2": ("V", 25, 15), "C1": ("GND", 35, 25)}, [("V", 0.8, [(5, 15), (25, 15)])])
            copper.pours(B, {"V": {"width": 0.8, "pour": 4, "by_track": {"A1.1": 0.4}}})
            self.assertEqual([t.GetWidth() for t in B.b.GetTracks()], [F(0.8)])

        def test_spoke_width(self):
            for more, width in (({}, 0.5), ({"spoke": 1.0}, 1.0)):
                B = made({"A1": ("V", 5, 15), "A2": ("V", 25, 15), "C1": ("GND", 35, 25)}, [("V", 0.8, [(5, 15), (25, 15)])])
                copper.pours(B, {"V": {"width": 0.8, "pour": 4} | more})
                self.assertEqual({z.GetThermalReliefSpokeWidth() for z in B.b.Zones() if z.GetNetname() == "V"}, {F(width)})

        def test_pour_along_the_track_but_not_at_the_free_pad(self):
            B = made({"A1": ("V", 5, 15), "A2": ("V", 25, 15), "C1": ("GND", 35, 25)}, [("V", 0.2, [(5, 15), (6, 15)]), ("V", 0.8, [(6, 15), (25, 15)]), ("V", 0.8, [(25, 20), (30, 20)], pcbnew.B_Cu)])
            copper.pours(B, {"V": {"width": 0.8, "pour": 4, "back_width": 0.5, "by_track": {"A1.1": 0.4}}})
            pour = [z for z in B.b.Zones() if z.GetNetname() == "V"]
            self.assertTrue(covers(pour, 15, 16.8) and covers(pour, 5, 16))
            self.assertFalse(covers(pour, 15, 17.2) or covers(pour, 5, 15) or covers(pour, 5.4, 15))
            widths = {(xy(t.GetStart()), t.GetLayer()): t.GetWidth() for t in B.b.GetTracks()}
            self.assertEqual(widths, {((5, 15), pcbnew.F_Cu): F(0.4), ((6, 15), pcbnew.F_Cu): F(0.8), ((25, 20), pcbnew.B_Cu): F(0.5)})
            self.assertEqual([z.GetFirstLayer() for z in B.b.Zones() if z.GetNetname() == "GND"], [pcbnew.F_Cu, pcbnew.B_Cu])


if __name__ == "__main__":
    unittest.main()
