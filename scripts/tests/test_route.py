# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Tests of scripts/routing/route.js on made-up boards. They need Node, not KiCad.

A board is 20 x 12 mm unless a test says otherwise, all pads 0.6 mm square.
"""

import json
import math
import random
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

JS = Path(__file__).resolve().parents[1] / "routing/route.js"
PLAIN = {"classes": [], "gaps": [], "soft": [], "via_factor": [], "noise": [], "back_cost": 8, "rounds": 60}


def pad(net, x, y, cl, w=0.6, h=0.6, layers=(0,), **k):
    p = [[x - w / 2, y - h / 2], [x + w / 2, y - h / 2], [x + w / 2, y + h / 2], [x - w / 2, y + h / 2]]
    return {"net": net, "layers": list(layers), "poly": p, "hole": None, "pad": True, "npth": False, "name": f"{net}.{cl}", "cl": cl, **k}


def bar(net, a, b, w, layer=0, **k):
    """A straight horizontal or vertical piece of fixed copper."""
    (x0, y0), (x1, y1) = a, b
    return pad(net, (x0 + x1) / 2, (y0 + y1) / 2, 90, abs(x1 - x0) + w, abs(y1 - y0) + w, (layer,)) | {"pad": False} | k


def wall(x0, y0, x1, y1, layers=(0, 1)):
    return {"net": "", "layers": list(layers), "keep": True, "poly": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]}


def route(items, options=None, size=(20, 12), node=(), board="", limit=120):
    """(exit code, tracks, printed text). `board` names the board in the message when the router does not end."""
    w, h = size
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        (t / "i.json").write_text(json.dumps({"outline": [[0, 0], [w, 0], [w, h], [0, h]], "holes": [], "items": items}))
        args = []
        if options is not None:
            (t / "o.json").write_text(json.dumps(options))
            args = [t / "o.json"]
        try:
            p = subprocess.run(["node", *node, JS, t / "i.json", t / "t.json", *args], capture_output=True, text=True, timeout=limit)
        except subprocess.TimeoutExpired as e:
            text = b"".join(x for x in (e.stdout, e.stderr) if x).decode(errors="replace")  # bytes, also with text=True
            done = "written" if (t / "t.json").exists() else "not written"
            raise AssertionError(f"route.js did not end within {limit} s. Board: {board or 'no name'}. Tracks: {done}. It printed:\n{text}") from None
        out = json.loads((t / "t.json").read_text()) if (t / "t.json").exists() else None
        return p.returncode, out, p.stdout + p.stderr


def dist(s, q):
    """Smallest distance between two segments' centre lines, sampled finely enough for a 0.1 mm grid."""
    pts = lambda s: [(s["a"][0] + (s["b"][0] - s["a"][0]) * i / 200, s["a"][1] + (s["b"][1] - s["a"][1]) * i / 200) for i in range(201)]
    return min(math.dist(a, b) for a in pts(s) for b in pts(q))


def from_point(p, s):
    """Distance from a point to a segment's centre line."""
    (x, y), (ax, ay), (bx, by) = p, s["a"], s["b"]
    t = ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2)
    t = max(0, min(1, t))
    return math.dist(p, (ax + t * (bx - ax), ay + t * (by - ay)))


tracks = lambda out, net, layer=None: [s for s in out if s["net"] == net and "via" not in s and layer in (None, s["l"])]
vias = lambda out, net: [s["via"] for s in out if s["net"] == net and "via" in s]
length = lambda ts: sum(math.dist(s["a"], s["b"]) for s in ts)


def near(out, a, b, gap):
    """mm of net a's front track with less than gap, edge to edge, to net b's front track."""
    n = 0
    for s in tracks(out, a, 0):
        steps = max(1, round(math.dist(s["a"], s["b"]) / 0.1))
        for i in range(steps):
            p = [s["a"][k] + (s["b"][k] - s["a"][k]) * (i + 0.5) / steps for k in (0, 1)]
            n += 0.1 * any(from_point(p, q) - s["w"] / 2 - q["w"] / 2 < gap - 1e-6 for q in tracks(out, b, 0))
    return n


def unjoined(items, out):
    """The nets with a pad that the tracks do not reach, read from the copper alone. Not for overlapping nets."""
    left = set()
    for net in {i["net"] for i in items if i["net"]}:
        cells = {}  # (layer, x, y) in 0.1 mm: the pieces of copper there
        for i in (i for i in items if i["net"] == net):
            (x0, y0), _, (x1, y1), _ = i["poly"]
            for x in range(math.ceil(x0 * 10), math.floor(x1 * 10) + 1):
                for y in range(math.ceil(y0 * 10), math.floor(y1 * 10) + 1):
                    for l in i["layers"]:
                        cells.setdefault((l, x, y), set()).add(i["cl"])
        pads = set().union(*cells.values())
        for n, s in enumerate(s for s in out if s["net"] == net):
            ends = [s["via"]] * 2 if "via" in s else [s["a"], s["b"]]
            (ax, ay), (bx, by) = [[round(v * 10) for v in e] for e in ends]
            steps = max(abs(bx - ax), abs(by - ay), 1)
            for i in range(steps + 1):
                for l in (0, 1) if "via" in s else (s["l"],):
                    cells.setdefault((l, ax + (bx - ax) * i // steps, ay + (by - ay) * i // steps), set()).add(f"piece {n}")
        joined = {min(pads)}
        while more := [c for c in cells.values() if c & joined and c - joined]:
            joined.update(*more)
        if pads - joined:
            left.add(net)
    return left


def two_lines(apart=0.5):
    return [pad("A", 2, 6, 0), pad("A", 18, 6, 1), pad("B", 2, 6 + apart + 0.3, 0), pad("B", 18, 6 + apart + 0.3, 1)]


@unittest.skipUnless(shutil.which("node"), "node is not here")
class Rounds(unittest.TestCase):
    def test_clock_does_not_matter(self):
        with tempfile.TemporaryDirectory() as t:
            fast = Path(t) / "clock.js"
            fast.write_text("let n = Date.now(); Date.now = () => (n += 3600000); performance.now = Date.now; process.hrtime.bigint = () => BigInt(Date.now()) * 1000000n;\n")
            code, plain, _ = route(crossing(), PLAIN)
            code2, late, _ = route(crossing(), PLAIN, node=("-r", str(fast)))
        self.assertEqual((code, code2), (0, 0))
        self.assertEqual(plain, late)

    def test_round_cap(self):
        few = route(crossing(), PLAIN | {"rounds": 1})
        self.assertEqual(few[0], 1)
        self.assertIn("ROUTING INCOMPLETE", few[2])
        self.assertIsNotNone(few[1])


@unittest.skipUnless(shutil.which("node"), "node is not here")
class Ending(unittest.TestCase):
    """Issue 185: process.exit() can wait forever for a compiler thread of Node. So route.js has to run to its end."""

    def preload(self, text):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        js = Path(t.name) / "preload.js"
        js.write_text(text)
        return "-r", str(js)

    def test_it_never_calls_exit(self):
        guard = self.preload("process.exit = () => { console.log('process.exit called'); process.reallyExit(99); };\n")
        for options, code, says in ((PLAIN | {"rounds": 1}, 1, "ROUTING INCOMPLETE"), (PLAIN | {"typo": 1}, 2, "Unknown option: typo"), (PLAIN, 0, "segs")):
            got, out, text = route(crossing(), options, node=guard)
            self.assertEqual((got, out is None), (code, code == 2), text)
            self.assertIn(says, text)

    def test_the_message_when_it_does_not_end(self):
        hang = self.preload("process.on('exit', () => { for (;;); });\n")
        with self.assertRaises(AssertionError) as e:
            route(two_lines(), PLAIN, node=hang, board="seed 7", limit=5)
        for part in ("within 5 s", "seed 7", "Tracks: written", "conflict cells", "segs"):
            self.assertIn(part, str(e.exception))


def crossing():
    """Eight nets that all want the same gap in a wall."""
    items = [wall(9.5, 0, 10.5, 4), wall(9.5, 8, 10.5, 12)]
    for i in range(8):
        items += [pad(f"N{i}", 2, 1.5 + 1.2 * i, 0), pad(f"N{i}", 18, 1.5 + 1.2 * ((i * 3) % 8), 1)]
    return items


@unittest.skipUnless(shutil.which("node"), "node is not here")
class Failed(unittest.TestCase):
    def test_failed_net_is_not_forgotten(self):
        """The others still fight for many rounds: the net without a way must not count as done meanwhile."""
        lid = [wall(18.5, 10.5, 20, 10.7), wall(18.5, 10.5, 18.7, 12)]
        code, _, text = route([*crossing(), *lid, pad("SHUT", 19.3, 11.3, 0, 0.3, 0.3), pad("SHUT", 1, 0.9, 1, 0.3, 0.3)], PLAIN)
        self.assertGreater(text.count("conflict cells"), 5, text)
        self.assertEqual((code, text.strip().splitlines()[-1]), (1, "ROUTING INCOMPLETE: SHUT"))

    def test_names_the_nets_that_its_copper_leaves_open(self):
        """Wide via spacing makes a net fail in one round and not in another. The boards were found by trying many."""
        for seed, open_ in ((86, 0), (21, 1), (191, 0), (281, 0)):  # fails: only early; in the kept round; in the last round; in a later round without an overlap
            r = random.Random(seed)
            items = [wall(x, y, x + r.uniform(0.3, 2.5), y + r.uniform(0.3, 2.5), (r.randrange(2),)) for x, y in ((r.uniform(0.5, 8), r.uniform(0.5, 6)) for _ in range(6))]
            items += [pad(f"N{n}", r.uniform(1, 9), r.uniform(1, 7), c, 0.4, 0.4, (r.randrange(2),)) for n in range(4) for c in range(3)]
            noise = [{"a": ".*", "b": ".*", "gap": 0.6, "cost": 4}]
            code, out, text = route(items, PLAIN | {"back_cost": 30, "rounds": 15, "own_via": 3.0, "noise": noise}, size=(10, 8))
            last = text.strip().splitlines()[-1]
            named = set(last.removeprefix("ROUTING INCOMPLETE: ").split(", ")) if last.startswith("ROUTING INCOMPLETE") else set()
            self.assertEqual((code, len(named)), (min(open_, 1), open_), (seed, last))
            self.assertEqual(named, unjoined(items, out), seed)

    def test_walled_in_net_is_reported(self):
        box = [wall(1, 1, 5, 1.4), wall(1, 4.6, 5, 5), wall(1, 1, 1.4, 5), wall(4.6, 1, 5, 5)]
        items = [*box, pad("SHUT", 3, 3, 0), pad("SHUT", 15, 3, 1), *two_lines()]
        code, out, text = route(items, PLAIN)
        self.assertEqual(code, 1, text)
        self.assertIn("ROUTING INCOMPLETE", text)
        self.assertRegex(text.strip().splitlines()[-1], r"SHUT")
        self.assertTrue(tracks(out, "A") and tracks(out, "B"))


@unittest.skipUnless(shutil.which("node"), "node is not here")
class Options(unittest.TestCase):
    def test_without_a_file_as_for_the_four_layer_board(self):
        items = [pad(n, x, y, x) for n, y in (("HUB_CLK_X", 2), ("+3V3", 5), ("S", 8)) for x in (2, 18)]
        code, out, text = route(items)
        self.assertEqual(code, 0, text)
        self.assertEqual({n: {s["w"] for s in tracks(out, n)} for n in ("HUB_CLK_X", "+3V3", "S")}, {"HUB_CLK_X": {0.25}, "+3V3": {0.4}, "S": {0.25}})
        self.assertRegex(text, r"(?s)HUB_CLK_X fail 0.*\+3V3 fail 0")  # these first, then the rest

    def test_class_width_and_clearance(self):
        o = PLAIN | {"classes": [{"nets": "^P", "w": 1.0, "c": 0.5}]}
        code, out, text = route([pad("P1", 2, 6, 0, 1, 1), pad("P1", 18, 6, 1, 1, 1), pad("S", 10, 2, 0), pad("S", 10, 11, 1), pad("Q", 2, 7.4, 0), pad("Q", 18, 7.4, 1)], o)
        self.assertEqual(code, 0, text)
        self.assertEqual({s["w"] for s in tracks(out, "P1")}, {1.0})
        for q in tracks(out, "Q", 0):
            for p in tracks(out, "P1", 0):
                self.assertGreaterEqual(dist(p, q) - 0.6, 0.5 - 1e-6)

    def test_unconnected_pad_clearance(self):
        fiducial = pad("", 10, 6, 0, clearance=0.6)
        code, out, text = route([pad("A", 2, 6, 0), pad("A", 18, 6, 1), fiducial], PLAIN)
        self.assertEqual(code, 0, text)
        for t in tracks(out, "A", 0):
            self.assertGreaterEqual(from_point((10, 6), t), 0.3 + 0.6 + t["w"] / 2 - 1e-6)

    def test_first_class_wins(self):
        o = PLAIN | {"classes": [{"nets": "^P1$", "w": 0.5, "c": 0.2}, {"nets": "^P", "w": 0.8, "c": 0.2}]}
        _, out, _ = route([pad("P1", 2, 3, 0), pad("P1", 18, 3, 1), pad("P2", 2, 8, 0), pad("P2", 18, 8, 1)], o)
        self.assertEqual(({s["w"] for s in tracks(out, "P1")}, {s["w"] for s in tracks(out, "P2")}), ({0.5}, {0.8}))

    def test_gap_between_tracks_only(self):
        """A gap rule holds against tracks, fixed or new, and not against pads."""
        o = PLAIN | {"gaps": [{"nets": "^K", "gap": 0.8}]}
        fixed = bar("Z", (6, 5.8), (14, 5.8), 0.2)
        code, out, text = route([pad("K", 2, 6, 0), pad("K", 18, 6, 1), pad("B", 2, 7.6, 0), pad("B", 18, 7.6, 1), fixed], o)
        self.assertEqual(code, 0, text)
        for k in tracks(out, "K", 0):
            for b in [*tracks(out, "B", 0), {"a": [6, 5.8], "b": [14, 5.8]}]:
                self.assertGreaterEqual(dist(k, b) - 0.2, 0.8 - 1e-6)

    def test_fixed_copper_keeps_its_own_gap_and_clearance(self):
        """The rule of the net that is on the board already counts too."""
        items = [pad("A", 2, 6, 0), pad("A", 18, 6, 1), bar("Z", (6, 6.4), (14, 6.4), 0.2)]
        for rule, least in (({"gaps": [{"nets": "^Z", "gap": 0.8}]}, 0.8), ({"classes": [{"nets": "^Z", "w": 0.2, "c": 0.5}]}, 0.5)):
            code, out, text = route(items, PLAIN | rule)
            self.assertEqual(code, 0, text)
            self.assertGreaterEqual(min(dist(s, {"a": [6, 6.4], "b": [14, 6.4]}) for s in tracks(out, "A", 0)) - 0.2, least - 1e-6)

    def test_wide_track_at_the_board_edge(self):
        """Copper stays 0.5 mm inside the edge, although the way nearer to it is cheaper."""
        o = PLAIN | {"classes": [{"nets": "^A$", "w": 1.0, "c": 0.2}], "soft": [{"layer": 0, "box": [0, 0.95, 20, 12], "cost": 3}]}
        code, out, text = route([pad("A", 2, 0.95, 0, 0.6, 0.7), pad("A", 18, 0.95, 1, 0.6, 0.7)], o)
        self.assertEqual(code, 0, text)
        self.assertGreaterEqual(min(y for s in tracks(out, "A") for _, y in (s["a"], s["b"])), 1.0)

    def test_soft_area(self):
        items = [pad("A", 2, 6, 0), pad("A", 18, 6, 1)]
        straight = route(items, PLAIN)[1]
        self.assertLess(length(tracks(straight, "A")), 16.2)
        o = PLAIN | {"soft": [{"layer": 0, "box": [8, 4, 12, 8], "cost": 6}]}
        _, out, _ = route(items, o)
        inside = [s for s in tracks(out, "A", 0) if any(8.2 < x < 11.8 and 4.2 < y < 7.8 for x, y in (s["a"], s["b"], [(s["a"][0] + s["b"][0]) / 2, (s["a"][1] + s["b"][1]) / 2]))]
        self.assertEqual(inside, [])

    def test_back_cost_and_via_factor(self):
        """A wall on the front with a long way round: cheap back dives under it, a dear one or dear vias go round."""
        items = [wall(9.8, 2.5, 10.2, 12, (0,)), pad("A", 7, 8, 0), pad("A", 13, 8, 1)]
        self.assertEqual(len(vias(route(items, PLAIN | {"back_cost": 1})[1], "A")), 2)
        self.assertEqual(len(vias(route(items, PLAIN | {"back_cost": 60})[1], "A")), 0)
        self.assertEqual(len(vias(route(items, PLAIN | {"back_cost": 1, "via_factor": [{"nets": "^A$", "factor": 20}]})[1], "A")), 0)

    def test_back_factor(self):
        """The dear back of the test above, but not for the net of the rule."""
        items = [wall(9.8, 2.5, 10.2, 12, (0,)), pad("A", 7, 8, 0), pad("A", 13, 8, 1)]
        for nets, hops in (("^A$", 2), ("^B$", 0)):
            _, out, _ = route(items, PLAIN | {"back_cost": 60, "back_factor": [{"nets": nets, "factor": 1 / 60}]})
            self.assertEqual(len(vias(out, "A")), hops, nets)

    def test_unknown_option_is_an_error(self):
        code, out, text = route(two_lines(), PLAIN | {"back_kost": 1})
        self.assertNotEqual(code, 0)
        self.assertIn("back_kost", text)
        self.assertIsNone(out)

    def test_missing_option_has_a_default(self):
        self.assertEqual(route(two_lines(), {})[0], 0)


@unittest.skipUnless(shutil.which("node"), "node is not here")
class Noise(unittest.TestCase):
    rule = {"a": "^A$", "b": ".*", "gap": 1.2, "cost": 3}

    def test_moves_apart(self):
        before = route(two_lines(0.4), PLAIN)[1]
        code, out, text = route(two_lines(0.4), PLAIN | {"noise": [self.rule]})
        self.assertEqual(code, 0, text)
        self.assertGreater(near(before, "A", "B", 1.2), 14)
        self.assertLess(near(out, "A", "B", 1.2), 4)

    def test_either_side_moves(self):
        """A lies fixed: the rule prices B beside A as well as A beside B."""
        a = {"net": "A", "l": 0, "w": 0.2, "a": [4, 6], "b": [16, 6]}
        items = [bar("A", a["a"], a["b"], 0.2), pad("B", 2, 6.7, 0), pad("B", 18, 6.7, 1)]
        self.assertGreater(near([a, *route(items, PLAIN)[1]], "B", "A", 1.2), 11)
        self.assertLess(near([a, *route(items, PLAIN | {"noise": [self.rule]})[1]], "B", "A", 1.2), 4)

    def test_own_fixed_track_is_free(self):
        """Otherwise the way to its own track would be dear, and the net would leave the front."""
        items = [pad("A", 10, 10, 0), bar("A", (10, 2), (10, 6), 0.2, cl=1)]
        code, out, text = route(items, PLAIN | {"back_cost": 1, "noise": [{"a": ".*", "b": ".*", "gap": 3, "cost": 10}]})
        self.assertEqual((code, vias(out, "A")), (0, []), text)

    def test_first_net_moves_away_from_a_later_one(self):
        """A is routed before B is there, and only A has room to move."""
        shut = [wall(1, 7.2, 19, 8.2, (0, 1))]
        _, out, _ = route([*shut, *two_lines(0.4)], PLAIN | {"noise": [self.rule]})
        self.assertLess(near(out, "A", "B", 1.2), 4)

    def test_nets_without_an_overlap_move_while_others_overlap(self):
        """Six nets through one gap: the three rounds at the end alone leave 9 mm of them side by side."""
        r = random.Random(49)
        y = [0.7 + 1.1 * i for i in range(7)]
        other = y[:]
        r.shuffle(other)
        items = [wall(4.5, 0, 5.5, 2.2), wall(4.5, 5.8, 5.5, 8)]
        for i in range(6):
            items += [pad(f"N{i}", 1, y[i], 0, 0.4, 0.4), pad(f"N{i}", 9, other[i], 1, 0.4, 0.4)]
        code, out, text = route(items, PLAIN | {"back_cost": 1, "noise": [{"a": ".*", "b": ".*", "gap": 0.8, "cost": 4}]}, size=(10, 8))
        self.assertEqual(code, 0, text)
        self.assertLess(sum(near(out, f"N{i}", f"N{j}", 0.8) for i in range(6) for j in range(6) if i != j), 5)

    def test_fixed_copper_counts(self):
        items = [pad("A", 2, 6, 0), pad("A", 18, 6, 1), bar("B", (4, 6.7), (16, 6.7), 0.2)]
        _, out, _ = route(items, PLAIN | {"noise": [self.rule]})
        d = [dist(s, {"a": [5, 6.7], "b": [15, 6.7]}) - 0.2 for s in tracks(out, "A") if s["a"][0] > 5.5 and s["b"][0] < 14.5]
        self.assertTrue(all(x >= 1.2 - 1e-6 for x in d), d)

    def test_soft_only(self):
        """No room for the gap: both nets still get through."""
        items = [wall(5, 0, 15, 5.6, (0, 1)), wall(5, 7.2, 15, 12, (0, 1)), *two_lines(0.4)]
        code, out, text = route(items, PLAIN | {"noise": [self.rule]})
        self.assertEqual(code, 0, text)
        self.assertGreater(near(out, "A", "B", 1.2), 8)

    def test_not_against_itself_or_others(self):
        """Nets that no rule names keep their way."""
        items = [pad("C", 2, 6, 0), pad("C", 18, 6, 1), pad("D", 2, 6.7, 0), pad("D", 18, 6.7, 1)]
        self.assertEqual(route(items, PLAIN)[1], route(items, PLAIN | {"noise": [self.rule]})[1])
        one = [pad("A", 2, 6, 0), pad("A", 10, 6, 1), pad("A", 18, 6, 2)]
        self.assertLess(length(tracks(route(one, PLAIN | {"noise": [self.rule]})[1], "A")), 16.2)

    def test_not_across_layers(self):
        """Copper on the back is no neighbour of a track on the front."""
        items = [pad("A", 2, 6, 0), pad("A", 18, 6, 1), bar("B", (4, 6.2), (16, 6.2), 0.2, layer=1)]
        _, out, _ = route(items, PLAIN | {"noise": [self.rule]})
        self.assertLess(length(tracks(out, "A")), 16.2)

    def test_plated_pads_count_for_a_rule_with_pads(self):
        """A track on the back passes the pin of a connector. Pads without a hole and pads on the front stay free."""
        for pads, hole, moves in ((True, True, True), (False, True, False), (True, False, False)):
            pin = pad("B", 10, 6.8, 0, layers=(0, 1) if hole else (1,)) | {"hole": [10, 6.8, 0.15, 0.15] if hole else None}
            rule = {"a": ".*", "b": ".*", "layer": 1, "gap": 1.4, "cost": 20, "pads": pads}
            _, out, _ = route([pad("A", 2, 6, 0, layers=(1,)), pad("A", 18, 6, 1, layers=(1,)), pin], PLAIN | {"back_cost": 1, "noise": [rule]})
            self.assertEqual(min(from_point((10, 6.8), s) for s in tracks(out, "A", 1)) > 1.6, moves, (pads, hole))

    def test_into_the_own_pad_and_not_along_it(self):
        """A long pad beside a track of another net: the noise price must not keep the track outside, 0.005 mm from its own pad."""
        items = [pad("A", 5, 1, 0), pad("A", 5.205, 6, 1, 0.6, 6), bar("B", (6.2, 2), (6.2, 3.6), 0.2)]
        o = PLAIN | {"noise": [{"a": ".*", "b": ".*", "gap": 1.2, "cost": 30}]}
        beside = lambda out: length([s for s in tracks(out, "A") if s["a"][0] == s["b"][0] and 4.7 < s["a"][0] < 4.85 and max(s["a"][1], s["b"][1]) > 3.5])
        self.assertLess(beside(route(items, o | {"slide": 10})[1]), 0.01)
        self.assertGreater(beside(route(items, o)[1]), 1)  # without the option nothing changes

    def test_layer_of_a_rule(self):
        """A rule with a layer prices that layer only."""
        self.assertGreater(near(route(two_lines(0.4), PLAIN | {"noise": [self.rule | {"layer": 1}]})[1], "A", "B", 1.2), 14)
        self.assertLess(near(route(two_lines(0.4), PLAIN | {"noise": [self.rule | {"layer": 0}]})[1], "A", "B", 1.2), 4)


@unittest.skipUnless(shutil.which("node"), "node is not here")
class Over(unittest.TestCase):
    """The price of a step above or below another net's track: there the ground is missing."""

    def covered(self, out, y, x0, x1):
        return length([s for s in tracks(out, "A", 0) if abs(s["a"][1] - y) < 0.3 and abs(s["b"][1] - y) < 0.3 and x0 < s["a"][0] < x1])

    def test_leaves_fixed_copper_on_the_back(self):
        items = [pad("A", 2, 6, 0), pad("A", 18, 6, 1), bar("B", (4, 6), (16, 6), 0.2, layer=1)]
        self.assertGreater(self.covered(route(items, PLAIN)[1], 6, 0, 20), 14)
        code, out, text = route(items, PLAIN | {"over": 4})
        self.assertEqual(code, 0, text)
        self.assertLess(self.covered(out, 6, 5, 15), 1)

    def test_leaves_routed_copper(self):
        items = [pad("B", 2, 6, 0, layers=(1,)), pad("B", 18, 6, 1, layers=(1,)), pad("A", 2, 6, 0), pad("A", 18, 6, 1)]
        _, out, _ = route(items, PLAIN | {"over": 4, "back_cost": 1})
        a, b = tracks(out, "A"), tracks(out, "B")
        both = [s for s in a if any(s["l"] != q["l"] and dist(s, q) < 0.29 for q in b) and length([s]) > 3]
        self.assertEqual(both, [])

    def test_a_crossing_is_allowed(self):
        code, out, text = route([pad("A", 2, 6, 0), pad("A", 18, 6, 1), bar("B", (10, 1), (10, 11), 0.2, layer=1)], PLAIN | {"over": 4})
        self.assertEqual(code, 0, text)
        self.assertLess(length(tracks(out, "A", 0)), 17)

    def test_own_copper_and_pads_are_free(self):
        items = [pad("A", 2, 6, 0), pad("A", 18, 6, 1), bar("A", (4, 6), (16, 6), 0.2, layer=1, cl=0), pad("Q", 10, 6, 0, 8, 1, (1,))]
        items[2]["cl"] = 0
        self.assertEqual(route(items, PLAIN)[1], route(items, PLAIN | {"over": 4})[1])


@unittest.skipUnless(shutil.which("node"), "node is not here")
class Repair(unittest.TestCase):
    def test_less_copper_on_the_back(self):
        """Six nets of three pads each on 12 x 10 mm. The seeds were found by trying many."""
        for seed in (0, 25, 18):
            r = random.Random(seed)
            spots = [(x, y) for x in range(1, 13, 2) for y in range(1, 10, 2)]
            r.shuffle(spots)
            items = [pad(n, *spots.pop(), c) for n in "ABCDEF" for c in (0, 1, 2)]
            options = PLAIN | {"back_cost": 20, "via_factor": [{"nets": ".*", "factor": 4}]}
            before, after = (route(items, options | {"repair": turns}, size=(12, 10)) for turns in (0, 3))
            back = lambda out: sum(length(tracks(out, n, 1)) for n in "ABCDEF")
            self.assertEqual((after[0], unjoined(items, after[1])), (0, set()), seed)
            self.assertLess(back(after[1]), 0.8 * back(before[1]), seed)
            lines = [s for s in after[1] if "via" not in s]
            for s in lines:  # tracks that come too near or cross do so within 0.1 mm of an end or a grid point
                steps = max(1, round(max(abs(s["a"][k] - s["b"][k]) for k in (0, 1)) * 10))
                for p in ([s["a"][k] + (s["b"][k] - s["a"][k]) * i / steps for k in (0, 1)] for i in range(steps + 1)):
                    self.assertFalse([q for q in lines if s["net"] != q["net"] and s["l"] == q["l"] and from_point(p, q) < 0.39], seed)

    def test_wide_net_keeps_clear(self):
        """Net A is 0.6 mm wide. Alone, it does not see that it comes too near a thin net. The seeds were found by trying many."""
        for seed in (26, 53, 99):
            r = random.Random(seed)
            spots = [(x, y) for x in range(1, 13, 2) for y in range(1, 10, 2)]
            r.shuffle(spots)
            items = [pad(n, *spots.pop(), c) for n in "ABCDEF" for c in (0, 1, 2)]
            options = PLAIN | {"back_cost": 20, "classes": [{"nets": "^A$", "w": 0.6, "c": 0.2}], "repair": 2}
            code, out, _ = route(items, options, size=(12, 10))
            self.assertEqual(code, 0, seed)
            thin = [s for n in "BCDEF" for layer in (0, 1) for s in tracks(out, n, layer)]
            wide = tracks(out, "A", 0) + tracks(out, "A", 1)
            near = [from_point(s[end], t) for a in wide for b in thin if a["l"] == b["l"] for s, t in ((a, b), (b, a)) for end in "ab"]
            self.assertGreater(min(near), 0.55, seed)  # 0.6, less the rounding of the grid at a corner


@unittest.skipUnless(shutil.which("node"), "node is not here")
class Twins(unittest.TestCase):
    """A supply that hops under a wall, 0.6 mm wide."""

    CLASS = {"nets": "^A$", "w": 0.6, "c": 0.2}

    def hop(self, twin, *more):
        items = [wall(9.8, 0, 10.2, 12, (0,)), pad("A", 5, 6, 0), pad("A", 15, 6, 1), *more]
        code, out, text = route(items, PLAIN | {"back_cost": 1, "classes": [self.CLASS | {"twin": twin}]})
        return items, out, code

    def test_large_pad_clearance_for_twins(self):
        # The pad starts at y=7.35. A straight 0.6 mm track fits, but its twin vias must move.
        _, out, code = self.hop(True, pad("", 10, 7.85, 0, 20, 1, clearance=1))
        self.assertEqual((code, len(vias(out, "A"))), (0, 4))
        self.assertLessEqual(max(y for x, y in vias(out, "A")), 7.35 - 1 - 0.3)

    def test_large_pad_clearance_for_wide_track(self):
        items = [pad("A", x, 6, x) for x in (2, 18)] + [pad("", 10, 7.85, 0, 4, 1, clearance=1)]
        code, out, text = route(items, PLAIN | {"classes": [self.CLASS | {"w": 1.4}]})
        self.assertEqual(code, 0, text)
        self.assertGreaterEqual(min(from_point((10, 7.35), s) for s in tracks(out, "A", 0)), 1 + 0.7)

    def test_two_vias_joined_on_both_layers(self):
        for twin, count in ((False, 2), (True, 4)):
            items, out, code = self.hop(twin)
            self.assertEqual((code, len(vias(out, "A")), unjoined(items, out)), (0, count, set()))
        a, b = vias(out, "A")[:2]
        self.assertAlmostEqual(math.dist(a, b), 0.7, delta=0.02)
        for layer in (0, 1):
            self.assertTrue(any({tuple(s["a"]), tuple(s["b"])} == {tuple(a), tuple(b)} for s in tracks(out, "A", layer)), layer)

    def test_both_vias_keep_clear(self):
        """A channel on the back: 2 mm wide has room for a pair in any direction, 1.2 mm only for a single via."""
        for half, single, pair in ((1.0, 0, 0), (0.6, 0, 1)):
            sides = [wall(0, 0, 20, 6 - half, (1,)), wall(0, 6 + half, 20, 12, (1,)), wall(0, 0, 20, 6 - half, (0,)), wall(0, 6 + half, 20, 12, (0,))]
            self.assertEqual([self.hop(t, *sides)[2] for t in (False, True)], [single, pair], half)

    def test_signals_keep_clear_of_both(self):
        """B wants to pass where the second via stands."""
        _, out, code = self.hop(True, pad("B", 1, 6.9, 0), pad("B", 19, 6.9, 1), wall(0, 8.5, 20, 12, (0, 1)))
        self.assertEqual(code, 0)
        for v in vias(out, "A"):
            for s in tracks(out, "B"):
                self.assertGreaterEqual(from_point(v, s) - 0.3 - 0.1, 0.19)

    def test_vias_of_two_hops_keep_own_via(self):
        """Two lanes on the back beside a thin wall, joined by a bridge on the front: at its ends the pairs face each other."""
        items = [wall(9.95, 0, 10.05, 12, (1,)), pad("A", 9.3, 10, 0, layers=(1,)), pad("A", 10.7, 10, 1, layers=(1,))]
        code, out, _ = route(items, PLAIN | {"back_cost": 1, "own_via": 1.0, "classes": [self.CLASS | {"twin": True}]})
        v = vias(out, "A")
        self.assertEqual((code, len(v), unjoined(items, out)), (0, 4, set()))
        self.assertGreaterEqual(min(math.dist(a, b) for a in v[:2] for b in v[2:]), 1.0 - 1e-6)

    def test_both_vias_keep_from_the_board_edge(self):
        """The pads lie 0.9 mm from the edge. A single via may stand there, 0.85 mm is its limit, but not a pair across the way."""
        items = [wall(9.8, 0, 10.2, 12, (0,)), pad("A", 5, 0.9, 0), pad("A", 15, 0.9, 1)]
        for twin, count in ((False, 2), (True, 4)):
            code, out, _ = route(items, PLAIN | {"back_cost": 1, "classes": [self.CLASS | {"twin": twin}]})
            v = vias(out, "A")
            self.assertEqual((code, len(v)), (0, count))
            self.assertGreaterEqual(min(min(x, 20 - x, y, 12 - y) for x, y in v), 0.85 - 1e-6, twin)


class OwnVias(unittest.TestCase):
    def test_holes_of_one_net_keep_apart(self):
        """0.3 mm holes, 0.28 mm between them: two vias of one net stand on the same place or 0.58 mm apart."""
        bad = []
        for seed in (6, 132, 143):  # boards on which it once went wrong
            r = random.Random(seed)
            items = [wall(x, y, x + r.uniform(0.3, 3), y + r.uniform(0.3, 3), (r.randrange(2),)) for x, y in ((r.uniform(1, 18), r.uniform(1, 9)) for _ in range(9))]
            for n in range(9):
                for c in range(3):
                    items.append(pad(f"N{n}", r.uniform(1, 19), r.uniform(1, 11), c, 0.4, 0.4, (r.randrange(2),)))
            _, out, _ = route(items, PLAIN | {"back_cost": 30, "rounds": 12}, board=f"seed {seed}")
            for n in range(9):
                v = sorted(set(map(tuple, vias(out, f"N{n}"))))
                bad += [(seed, n, a, b) for a in v for b in v if a < b and math.dist(a, b) < 0.58]
        self.assertEqual(bad, [])


@unittest.skipUnless(shutil.which("node"), "node is not here")
class LongestTests(unittest.TestCase):
    """How far a net may go on the back from where it left the front: `longest`."""

    CHEAP = PLAIN | {"back_cost": 1, "via_factor": [{"nets": ".*", "factor": 0.1}]}

    def test_the_way_round_instead_of_a_long_dive(self):
        items = [pad("A", 4, 6, 0), pad("A", 16, 6, 1), wall(7, 1.5, 13, 12, (0,))]  # a wall of 6 mm on the front
        for longest, under in ((0, True), (8, True), (5, False)):
            code, out, text = route(items, self.CHEAP | {"longest": longest})
            back = max([math.dist(s["a"], s["b"]) for s in tracks(out, "A", 1)], default=0)  # it may still cut a corner
            self.assertEqual((code, back > 5, unjoined(items, out)), (0, under, set()), text)

    def test_a_branch_counts_from_the_same_place(self):
        """At the pad in the middle there is room for one via only, so the way to the third pad belongs to the same dive."""
        holes = [wall(0, 0, 20, 5.4, (0,)), wall(0, 6.6, 20, 12, (0,)), wall(4.6, 5, 9.4, 7, (0,)), wall(11.4, 5, 15.4, 7, (0,))]
        items = [*(pad("A", x, 6, x) for x in (4, 10, 16)), *holes]
        for longest, fails in ((14, 0), (8, 1)):
            self.assertEqual(route(items, self.CHEAP | {"longest": longest, "rounds": 3})[0], fails)


@unittest.skipUnless(shutil.which("node"), "node is not here")
class ApartTests(unittest.TestCase):
    """Two dives of one net keep so much ground between them that they are two slots and not one: `apart`."""

    SHORT = PLAIN | {"back_cost": 20, "via_factor": [{"nets": ".*", "factor": 0.1}]}  # rather two vias more than a longer way on the back

    def dives(self, out, net="A"):
        """The smallest distance between two stretches on the back, and how many there are."""
        lots = []
        for s in tracks(out, net, 1):
            touch = [lot for lot in lots if any(dist(s, t) < 0.01 for t in lot)]
            lots = [lot for lot in lots if lot not in touch] + [[s, *(t for lot in touch for t in lot)]]
        return min((dist(s, t) for i, a in enumerate(lots) for b in lots[:i] for s in a for t in b), default=None), len(lots)

    def hop(self, gap, more=(), **options):
        """Two walls on the front, `gap` apart, between two pads."""
        items = [pad("A", 3, 6, 0), pad("A", 17, 6, 1), wall(8, 0, 8.4, 12, (0,)), wall(8.4 + gap, 0, 8.8 + gap, 12, (0,)), *more]
        code, out, text = route(items, self.SHORT | options)
        self.assertEqual((code, unjoined(items, out)), (0, set()), text)
        return self.dives(out)

    def test_two_walls_close_together_are_one_dive(self):
        near, count = self.hop(2.0)
        self.assertEqual(count, 2)
        self.assertLess(near, 2)
        self.assertEqual(self.hop(2.0, apart=2.0), (None, 1))

    def test_two_walls_far_apart_stay_two_dives(self):
        """And they come as close as the rule allows: 2.8 mm between the walls leave just 2.0 mm between the vias."""
        near, count = self.hop(2.8, apart=2.0)
        self.assertEqual(count, 2)
        self.assertGreaterEqual(near, 2 - 1e-6)
        self.assertLess(near, 2.05)

    def test_two_vias_side_by_side_need_more(self):
        """Two lanes on the back with a bridge on the front between them: there the pairs of vias face each other."""
        items = [pad("A", 8, 10, 0, layers=(1,)), pad("A", 12, 10, 1, layers=(1,)), wall(9.95, 0, 10.05, 12, (1,)), wall(0, 7, 20, 12, (0,))]
        twin = {"classes": [{"nets": "^A$", "w": 0.6, "c": 0.2, "twin": True}]}
        for apart, close in ((0, True), (2.0, False)):
            code, out, text = route(items, self.SHORT | twin | {"apart": apart, "back_cost": 1})
            self.assertEqual((code, unjoined(items, out)), (0, set()), text)
            near, count = self.dives(out)
            self.assertEqual((count, near < 2 - 1e-6), (2, close), near)

    def test_a_later_branch_keeps_away_too(self):
        """The third pad hangs on a dive of its own, beside the one that the net has already."""
        items = [pad("A", 7, 4, 0), pad("A", 10, 4, 1), wall(8.3, 0, 8.7, 12, (0,)), wall(8.7, 5, 20, 5.4, (0,)), pad("A", 10, 7, 2)]
        for apart, close in ((0, True), (2.0, False)):
            code, out, text = route(items, self.SHORT | {"apart": apart})
            self.assertEqual((code, unjoined(items, out)), (0, set()), text)
            near, count = self.dives(out)
            self.assertEqual(count > 1 and near < 2 - 1e-6, close, (near, count))

    def test_the_third_dive_keeps_away_from_the_first(self):
        """One way with three dives: to the right under a wall, down under the next one, and back to the left beside the first dive."""
        front = [wall(4.8, 0, 5.2, 12, (0,)), wall(0, 3.6, 20, 4, (0,))]
        back = [wall(0, 0, 20, 2.6, (1,)), wall(0, 3.4, 11, 4, (1,)), wall(7, 2.6, 11, 12, (1,)), wall(13, 2.6, 20, 12, (1,))]  # room at the three crossings only
        items = [pad("A", 2, 3, 0), pad("A", 2, 5, 1), *front, *back]
        for apart, close in ((0, True), (2.0, False)):
            code, out, text = route(items, self.SHORT | {"apart": apart})
            self.assertEqual((code, unjoined(items, out)), (0, set()), text)
            near, count = self.dives(out)
            self.assertEqual((count, near < 2 - 1e-6), (3, close), near)

    def test_the_corner_of_the_board_is_free(self):
        """A net that has no dive yet may begin anywhere, so also near the first cell of the grid."""
        code, _, text = route([pad("A", 1, 1, 0, layers=(1,)), pad("A", 5, 1, 1, layers=(1,))], PLAIN | {"apart": 2.0, "rounds": 3})
        self.assertEqual(code, 0, text)

    def test_on_boards_with_many_walls(self):
        """Six pads on both layers among walls 1 to 2 mm apart. Nets that find no way there are not the point."""
        # Without the rule, or with a part of it only, dives come too close on these. The last two need the whole way back.
        for seed in (3, 7, 20, 31, 72, 125 * 7919 + 5, 160 * 7919 + 5):
            r = random.Random(seed)
            u, xs = r.uniform, [1.0]
            while xs[-1] < 8.5:
                xs.append(xs[-1] + u(0.9, 2.2))
            items = [wall(x, u(0, 3), x + 0.3, u(4, 8), (r.choice((0, 0, 1)),)) for x in xs]
            items += [pad("A", u(0.9, 9.1), u(0.9, 7.1), k, 0.4, 0.4, (r.choice((0, 1)),)) for k in range(6)]
            _, out, _ = route(items, self.SHORT | {"apart": 2.0, "rounds": 3}, size=(10, 8), board=f"seed {seed}")
            self.assertGreaterEqual(self.dives(out)[0] or 9, 2 - 1e-6, seed)


@unittest.skipUnless(shutil.which("node"), "node is not here")
class GrowTests(unittest.TestCase):
    """M starts and ends 0.3 mm beside A. C is 2.4 mm further on."""

    ITEMS = [bar("A", (1, 4), (19, 4), 0.2), bar("C", (1, 7), (19, 7), 0.2), pad("M", 2, 4.7, 0), pad("M", 18, 4.7, 1), wall(0, 0, 20, 12, (1,)), wall(0, 0, 20, 3.6), wall(0, 7.4, 20, 12)]

    def gaps(self, routed=False, **rule):
        """Between M and its two neighbours in the middle of the board. These are fixed copper, or routed before M."""
        items, first = self.ITEMS, []
        if routed:
            items, first = [*(pad(n, x, y, x, 0.4, 0.4) for n, y in (("A", 4), ("C", 7)) for x in (1, 19)), *self.ITEMS[2:]], ["^A$", "^C$"]
        code, out, text = route(items, PLAIN | {"first": first, "noise": [{"a": "^M$", "b": "^[AC]$", "gap": 3, "cost": 20} | rule]})
        self.assertEqual(code, 0, text)
        y = next(s["a"][1] for s in tracks(out, "M") if min(s["a"][0], s["b"][0]) < 10 < max(s["a"][0], s["b"][0]))
        return y - 0.1 - 4.1, 6.9 - y - 0.1

    def test_a_flat_price_leaves_the_track_beside_one(self):
        self.assertLess(self.gaps()[0], 1)

    def test_a_growing_price_moves_it_to_the_middle(self):
        for routed in (False, True):
            a, c = self.gaps(routed, grow=True)
            self.assertAlmostEqual(a, c, delta=0.41)

    def test_it_ends_at_the_gap(self):
        """1 mm from A nothing is left to pay, so it goes no further."""
        self.assertAlmostEqual(self.gaps(grow=True, gap=1)[0], 1, delta=0.21)


@unittest.skipUnless(shutil.which("node"), "node is not here")
class NearTests(unittest.TestCase):
    """Capacitor C4 at pin U2.3, 3.4 mm apart. Fixed copper of the same net joins them the long way round, and E runs between them."""

    ITEMS = [
        *(bar("V", *line, 0.6) for line in (((12, 3), (18, 3)), ((18, 3), (18, 7)), ((12, 7), (18, 7)))),
        pad("V", 10, 3, 1, name="C4.1"),
        pad("V", 10, 7, 2, name="U2.3"),
        pad("E", 4, 5, 3),
        pad("E", 16.5, 5, 4),
    ]
    PAIR = [["C9", "U9.1"], ["C4", "U2.3"]]  # C9 is not on this board

    def direct(self, near, more=()):
        """Is there a track between the capacitor and its pin? Did E move? And what the router said."""
        items = [*self.ITEMS, *more]
        code, out, text = route(items, PLAIN | {"near": near})
        self.assertEqual((code, unjoined(items, out)), (0, set()), text)
        self.assertGreater(min(dist(a, b) for a in tracks(out, "V", 0) for b in tracks(out, "E", 0)), 0.3, text)
        return any(s["a"][0] < 11 and min(s["a"][1], s["b"][1]) < 5 < max(s["a"][1], s["b"][1]) for s in tracks(out, "V")), self.moved(out), text

    def moved(self, out):
        """E goes round, or under the track by two vias. Straight it is 12.5 mm long."""
        return length(tracks(out, "E")) > 13 or bool(vias(out, "E"))

    def test_the_net_between_moves(self):
        for times, want in ((0, False), (2.5, True)):
            tied, moved, text = self.direct({"pairs": self.PAIR, "times": times})
            self.assertEqual((tied, moved), (want, want), text)

    def test_the_rest_of_the_net_stays(self):
        """Only the new track from C4 to U2.3 comes on top, although the net then needs one of its old tracks less."""
        old, new = (route(self.ITEMS, PLAIN | {"near": {"pairs": self.PAIR, "times": times}})[1] for times in (0, 2.5))
        self.assertGreater(len(tracks(new, "V")), len(tracks(old, "V")))
        self.assertEqual([s for s in tracks(old, "V") if s not in new], [])

    def test_a_way_that_is_short_enough_stays(self):
        """It is about 18 mm long, 5.4 times the straight way."""
        for times, want in ((5, True), (6, False)):
            tied, _, text = self.direct({"pairs": self.PAIR, "times": times})
            self.assertEqual(tied, want, text)

    def shut(self):
        """The long way is on the back here, and E fills a corridor on the front, so it cannot move."""
        c4, u2 = (pad("V", 10, y, 1, layers=(0, 1), name=name) for y, name in ((3, "C4.1"), (7, "U2.3")))
        long = [bar("V", *line, 0.6, 1, cl=1) for line in (((10, 3), (18, 3)), ((18, 3), (18, 7)), ((10, 7), (18, 7)))]
        walls = [wall(*w, (0,)) for w in ((0, 0, 9, 4.6), (11, 0, 20, 4.6), (9, 0, 11, 1), (0, 5.4, 9, 12), (11, 5.4, 20, 12), (9, 7.5, 11, 12))]
        return [c4, u2, *long, *walls, wall(0, 3.6, 17, 6.4, (1,)), pad("V", 10, 1.5, 5), *self.ITEMS[-2:]]

    def test_the_old_way_stays_if_the_net_between_cannot_move(self):
        code, out, text = route(self.shut(), PLAIN | {"near": {"pairs": self.PAIR, "times": 2.5}})
        self.assertIn("not kept: ", text)
        self.assertEqual((code, out), (0, route(self.shut(), PLAIN)[1]))

    def test_a_pair_that_failed_leaves_nothing_behind(self):
        """The track that was taken back must not count as copper for the next pair: here the same one again."""
        code, out, text = route(self.shut(), PLAIN | {"near": {"pairs": self.PAIR * 2, "times": 2.5}})
        self.assertEqual((code, text.count("near: C4 to U2.3"), text.count("not kept: ")), (0, 2, 2), text)
        self.assertEqual(out, route(self.shut(), PLAIN)[1])

    def test_the_new_track_stays_on_the_front(self):
        """A wall on the front, the back is free: two vias in the way of a supply capacitor would cost more than they bring."""
        items = [*self.ITEMS[:5], wall(0, 4, 17.4, 6, (0,))]
        out, text = route(items, PLAIN | {"back_cost": 1, "near": {"pairs": self.PAIR, "times": 2.5}})[1:]
        self.assertIn("not kept: ", text)
        self.assertEqual(vias(out, "V"), [])

    def test_hardly_shorter_is_not_worth_it(self):
        """A wall stands between them, so the new track can only follow the old way round, a little shorter."""
        items = [*self.ITEMS[:5], wall(0, 0, 20, 12, (1,)), wall(0, 4, 17.4, 6, (0,))]
        out, text = route(items, PLAIN | {"near": {"pairs": self.PAIR, "times": 2.5}})[1:]
        self.assertIn("not kept: ", text)
        self.assertEqual(out, route(items, PLAIN)[1])


@unittest.skipUnless(shutil.which("node"), "node is not here")
class ThroughTests(unittest.TestCase):
    """Button S with two pads, its clamp D, the chip U and a resistor R on net B. A spark at S has to meet D before it can reach U."""

    PADS = {"S.1": (6, 3), "S.2": (6, 9), "D.1": (3, 6), "U.5": (17, 6), "R.2": (12, 3)}
    RULE = {"through": [["X", "Y.1", "Z.1"], ["S", "D.1", "U.5"]]}  # X is not on this board

    def items(self, move={}, **more):
        return [pad("B", *p, i, name=n, **more.get(n[0], {})) for i, (n, p) in enumerate((self.PADS | move).items())]

    def side(self, out, pad, clamp, layer=0):
        """The bits of copper that still join the pad if all within 1 mm of the clamp is cut away."""
        left, found = self.cut(out, clamp, 1), []
        ends = lambda s: [(round(x, 2), round(y, 2), l) for x, y in ([s["via"]] if "via" in s else [s["a"], s["b"]]) for l in ((0, 1) if "via" in s else (s["l"],))]
        reached = {(round(pad[0] + i / 10, 2), round(pad[1] + j / 10, 2), layer) for i in range(-3, 4) for j in range(-3, 4)}
        while more := [s for s in left if s not in found and reached & set(ends(s))]:
            found += more
            reached |= {e for s in more for e in ends(s)}
        return found

    def cut(self, out, clamp, room):
        """The tracks in bits of 0.1 mm, and the vias, without those within `room` of the clamp."""
        bits = []
        for s in out:
            if "via" in s:
                bits += [s] if math.dist(s["via"], clamp) > room else []
                continue
            n = max(1, round(max(abs(s["a"][k] - s["b"][k]) for k in (0, 1)) * 10))
            dots = [[s["a"][k] + (s["b"][k] - s["a"][k]) * i / n for k in (0, 1)] for i in range(n + 1)]
            bits += [s | {"a": a, "b": b} for a, b in zip(dots, dots[1:]) if min(math.dist(a, clamp), math.dist(b, clamp)) > room]
        return bits

    def past(self, items, out, room=1):
        """Does copper still join a pad of the button to the chip if all tracks within `room` of the clamp are cut away?"""
        at = {i["name"]: [sum(c) / 4 for c in zip(*i["poly"])] for i in items if i.get("name")}
        bits = self.cut(out, at["D.1"], room)
        return any(not unjoined([i for i in items if i.get("name") in (button, "U.5", "R.2")], bits) for button in ("S.1", "S.2"))

    def ways(self, items, options=None):
        """(exit code, all pads joined?, does a way from the button to the chip lead past the clamp?, the tracks)"""
        code, out, text = route(items, PLAIN | (self.RULE if options is None else options))
        return code, not unjoined(items, out), self.past(items, out), out

    def test_the_way_leads_over_the_clamp(self):
        self.assertEqual(self.ways(self.items(), {})[:3], (0, True, True))  # shorter: the clamp on a side branch
        self.assertEqual(self.ways(self.items())[:3], (0, True, False))

    def test_wherever_the_clamp_stands(self):
        for clamp in (3, 2), (3, 10), (6, 6), (10, 6), (10, 10), (18, 9), (17, 3):
            move = {"D.1": clamp}
            self.assertEqual(self.ways(self.items(move))[:3], (0, True, False), clamp)

    def test_a_pad_near_the_button_joins_last(self):
        """R stands beside the button. It gets a short branch there and no way of its own to the chip."""
        move = {"R.2": (8, 3)}
        code, whole, past, out = self.ways(self.items(move))
        self.assertEqual((code, whole, past), (0, True, False))
        self.assertTrue(any(max(math.dist(s[e], (7, 3)) for e in "ab") < 1.5 for s in tracks(out, "B")), out)
        self.assertLess(length(tracks(out, "B")), 29, out)  # no piece of the way is there twice

    def test_the_button_side_does_not_lead_over_the_chip_or_another_pad(self):
        """Their copper joins the net too. R is long: the button's track touches one end, and the way to the chip would cross it."""
        for name, move, more in (
            ("chip", {"S.1": (3, 3), "S.2": (6.3, 6.1), "D.1": (18, 2.2), "U.5": (9, 3.4), "R.2": (3, 10)}, {}),
            ("chip between the contacts", {"S.1": (3, 6), "S.2": (9, 6), "D.1": (17, 6), "U.5": (6, 6), "R.2": (3, 10)}, {}),
            ("R", {"S.1": (2, 3), "S.2": (3.5, 3), "D.1": (12, 3), "U.5": (2, 8), "R.2": (7, 6.1)}, {"R": {"w": 3, "h": 6}}),
        ):
            self.assertEqual(self.ways(self.items(move, **more))[:3], (0, True, False), name)

    def test_the_way_to_the_chip_keeps_off_the_button_side(self):
        """Further than 1 mm from the clamp the two sides keep 0.2 mm apart, vias too, also if the chip lies behind the button."""
        for clamp, back in (((3, 6), 8), ((3, 3), 8), ((3, 9), 0.5), ((3, 6), 0.5), ((3, 2), 0.5), ((9, 9), 0.5), ((9, 2), 0.5), ((4, 11), 0.5)):
            items = [i for i in self.items({"D.1": clamp, "S.2": (6, 5)}) if i["name"] != "R.2"]
            self.apart(items, clamp, back)
        # The chip is on the back, and the back is open only above the clamp: the via would like to stand beside the button's track
        items = self.items({"S.1": (3, 2), "S.2": (3, 3), "D.1": (3, 6), "U.5": (17, 2)}, U={"layers": (1,)})[:4]
        self.apart([*items, wall(0, 0, 2.4, 12, (0,)), wall(4, 3.9, 20, 12, (0,)), wall(0, 5.5, 20, 12, (1,))], (3, 6), 1, (17, 2), 1)

    def apart(self, items, clamp, back, chip=(17, 6), layer=0):
        code, whole, past, out = self.ways(items, self.RULE | {"back_cost": back, "via_factor": [{"nets": "B", "factor": 0.05}]})
        self.assertEqual((code, whole, past), (0, True, False))
        chip = self.side(out, chip, clamp, layer)
        self.assertTrue(chip)
        other = [s for s in self.cut(out, clamp, 1) if s not in chip]
        for a in chip:
            for b in other:
                if "via" in a or "via" in b or a["l"] == b["l"]:
                    ends = [(s["via"], s["via"]) if "via" in s else (s["a"], s["b"]) for s in (a, b)]
                    wide = sum(0.3 if "via" in s else s["w"] / 2 for s in (a, b))
                    self.assertGreater(min(math.dist(p, q) for p in ends[0] for q in ends[1]) - wide, 0.14, (clamp, a, b))

    def test_the_other_layer_is_no_way_past_it(self):
        """All pads on both layers, and the back as cheap as the front."""
        both = {k: {"layers": (0, 1)} for k in "SDUR"}
        self.assertEqual(self.ways(self.items(**both), self.RULE | {"back_cost": 1, "via_factor": [{"nets": "B", "factor": 0.01}]})[:3], (0, True, False))

    def test_the_old_way_stays_if_there_is_no_other(self):
        """Walls leave the clamp one narrow way, and the button's track takes it."""
        walls = [wall(0, 0, 4.6, 12, (1,)), wall(0, 4.2, 4.6, 5.0), wall(0, 7.0, 4.6, 7.8), wall(3.9, 5.0, 4.6, 5.75), wall(3.9, 6.25, 4.6, 7.0)]
        items = [*self.items(), *walls]
        code, out, text = route(items, PLAIN | self.RULE)
        self.assertIn("not kept: ", text)
        self.assertEqual((code, out), (0, route(items, PLAIN)[1]))

    def test_a_net_moves_if_that_is_cheaper_for_all(self):
        """A wall has two gaps, each for one track. B goes through the upper one, so E has the lower one. Over its clamp, B is
        shorter through the lower one. It gets it only if E is about as short through the upper one."""
        walls = [wall(0, 0, 20, 12, (1,)), *(wall(9.5, a, 10.5, b) for a, b in ((0, 1.75), (2.25, 8.75), (9.25, 12)))]
        pads = self.items({"S.1": (6, 2), "S.2": (4, 2), "D.1": (3, 10), "R.2": (7, 2)})
        top = lambda out, net: any(min(s["a"][1], s["b"][1]) < 2.5 and max(s["a"][0], s["b"][0]) > 9.5 for s in tracks(out, net))
        for y, moves in ((5.5, True), (8.2, False)):
            items = [*pads, *walls, pad("E", 8, y, 7), pad("E", 12, y, 8)]
            before = route(items, PLAIN)[1]
            code, whole, past, out = self.ways(items)
            self.assertEqual((top(before, "B"), top(before, "E")), (True, False))
            self.assertEqual((code, whole, past, top(out, "B"), top(out, "E")), (0, True, False, not moves, moves), y)
            stays = self.ways(items, self.RULE | {"near": {"pairs": [["E", "E.8"]], "times": 99}})[3]  # a net with a short way to its capacitor
            self.assertEqual(tracks(stays, "E"), tracks(before, "E"))

    def test_the_cheapest_way_for_all_nets_stays(self):
        """The router tries several starting prices. The last of them gives 49 mm of track here, and another one 38 mm."""
        gaps = [0, 3.36, 3.86, 6.27, 6.77, 8.8, 9.3, 12]
        items = [*self.items({"S.1": (6, 2), "S.2": (4, 2), "D.1": (3, 10), "R.2": (7, 2)}), wall(0, 0, 20, 12, (1,))]
        items += [wall(9.5, a, 10.5, b) for a, b in zip(gaps[::2], gaps[1::2])]
        items += [pad("E", 8, 7, 7), pad("E", 12, 9, 8), pad("F", 8, 9.4, 9), pad("F", 12, 7.9, 10)]
        code, whole, past, out = self.ways(items)
        self.assertEqual((code, whole, past), (0, True, False))
        self.assertLess(sum(length(tracks(out, n)) for n in "BEF"), 42)

    def test_a_clamp_that_is_on_the_way_changes_nothing(self):
        items = self.items({"D.1": (9, 3), "S.2": (4, 3), "R.2": (12, 9)})
        code, out, text = route(items, PLAIN | self.RULE)
        self.assertEqual((code, out), (0, route(items, PLAIN)[1]))
        self.assertNotIn("through: ", text)

    def test_other_nets_and_boards_without_the_parts_stay(self):
        items = [pad("E", 2, 1, 1), pad("E", 18, 11, 2), *self.items()]
        for left_out in "S", "D", "U":
            some = [i for i in items if i["net"] == "E" or not i["name"].startswith(left_out)]
            self.assertEqual(route(some, PLAIN | self.RULE)[:2], route(some, PLAIN)[:2], left_out)

    def test_copper_that_joins_them_already_stays(self):
        items = self.items()
        for i in items:
            i["cl"] = 0 if i["name"] in ("S.1", "U.5") else i["cl"]
        code, out, text = route(items, PLAIN | self.RULE)
        self.assertEqual((code, out), route(items, PLAIN)[:2])
        self.assertNotIn("through: ", text)  # no search for a way that cannot be


if __name__ == "__main__":
    unittest.main()
