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
        near, count = self.hop(3.2, apart=2.0)
        self.assertEqual(count, 2)
        self.assertGreaterEqual(near, 2 - 1e-6)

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

    def test_the_corner_of_the_board_is_free(self):
        """A net that has no dive yet may begin anywhere, so also near the first cell of the grid."""
        code, _, text = route([pad("A", 1, 1, 0, layers=(1,)), pad("A", 5, 1, 1, layers=(1,))], PLAIN | {"apart": 2.0, "rounds": 3})
        self.assertEqual(code, 0, text)

    def test_on_boards_with_many_walls(self):
        """Six pads on both layers among walls 1 to 2 mm apart. Nets that find no way there are not the point."""
        for seed in (3, 7, 20, 31, 72):  # without the rule, or with a part of it only, dives come too close on these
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
class LoopTests(unittest.TestCase):
    """Capacitor C4 at pin U2.3, each on a bar to the right. The bars end near each other, with a wall on the front between the
    ends, so the router joins them by a dive there. Then `near` ties C4 to U2.3, and the dive only closes a loop."""

    ITEMS = [
        *(bar("V", *line, 0.6, cl=cl) for *line, cl in (((10, 3), (18, 3), 1), ((18, 3), (18, 3.8), 1), ((10, 7), (18, 7), 2), ((18, 6.2), (18, 7), 2))),
        pad("V", 10, 3, 1, name="C4.1"),
        pad("V", 10, 7, 2, name="U2.3"),
        pad("E", 4, 5, 3),
        pad("E", 15, 5, 4),
        wall(15.6, 4.7, 20, 5.3, (0,)),
    ]
    NEAR = {"pairs": [["C4", "U2.3"]], "times": 2.5}
    CHEAP = PLAIN | {"back_cost": 1, "via_factor": [{"nets": "V", "factor": 0.1}]}

    def lay(self, near, more=()):
        items = [*self.ITEMS, *more]
        code, out, text = route(items, self.CHEAP | {"near": near})
        self.assertEqual((code, unjoined(items, out)), (0, set()), text)
        return out, text

    def test_the_dive_goes_with_its_ends(self):
        before, text = self.lay(self.NEAR)
        self.assertIn("near: C4", text)
        self.assertEqual(len(vias(before, "V")), 2)
        after, _ = self.lay(self.NEAR | {"loops": 1.05})
        self.assertEqual([s for s in after if s not in before], [])
        self.assertEqual(vias(after, "V"), [])
        self.assertLess(max(s[e][0] for s in tracks(after, "V") for e in "ab"), 11)  # nothing is left at the far end

    def test_a_pad_on_the_way_to_the_dive_keeps_its_track(self):
        """One more pad between a bar and its end of the dive: it stays joined, and the dive goes."""
        out, _ = self.lay(self.NEAR | {"loops": 1.05}, [pad("V", 19.2, 4.2, 5, 0.4, 0.4)])
        self.assertEqual(vias(out, "V"), [])

    def test_no_loop_no_change(self):
        """Without `near` the same dive is the only way."""
        out, text = self.lay(self.NEAR | {"times": 0, "loops": 1.05})
        self.assertEqual((len(vias(out, "V")), "loop:" in text), (2, False))

    def test_a_second_way_for_the_current_stays(self):
        for feeds, count in (([["C4.1", "U2.3"]], 2), ([["U7.1", "U2.3"]], 0)):  # U7 is not on this board
            out, text = self.lay(self.NEAR | {"loops": 1.05, "feeds": feeds})
            self.assertEqual(len(vias(out, "V")), count, text)
        self.assertEqual(vias(self.lay(self.NEAR | {"loops": 2, "feeds": [["C4.1", "U2.3"]]})[0], "V"), [])

    def test_the_size_of_the_change(self):
        """Squares of copper: the new track alone, and beside it the long way by the bars and the dive."""
        text = self.lay(self.NEAR | {"loops": 1.05, "feeds": [["C4.1", "U2.3"]]})[1]
        worse = float(text.split("ways up to ")[1].split(" %")[0])
        new, old = 3.4 / 0.2, 2 * 7.7 / 0.6 + 2.4 / 0.2
        self.assertAlmostEqual(worse / 100, new / old, delta=0.12)

    def test_the_dive_stays_as_the_short_way_of_another_pair(self):
        more = [pad("V", 18, 3, 1, name="C8.1"), pad("V", 18, 7, 2, name="U3.2")]
        pairs = [["C4", "U2.3"], ["C8", "U3.2"]]
        for times, count in ((2.5, 2), (6, 0)):  # by the new track it is 5.7 times the straight way: too long, or still short enough
            out, text = self.lay(self.NEAR | {"loops": 1.05, "pairs": pairs, "times": times}, more)
            self.assertIn("near: C4", text)
            self.assertEqual(len(vias(out, "V")), count, text)

    def test_a_dive_that_a_pad_needs_stays(self):
        """One more pad behind a wall, below the lower bar: its dive is the only way, the one in the loop is not."""
        more = [pad("V", 14, 10.4, 5), wall(12, 8.6, 16, 9, (0,)), wall(12, 9, 12.4, 12, (0,)), wall(15.6, 9, 16, 12, (0,))]
        out, text = self.lay(self.NEAR | {"loops": 1.05}, more)
        self.assertEqual([y > 7.5 for _, y in vias(out, "V")], [True, True], text)

    def test_two_loops_in_one_net(self):
        """The same board twice, one above the other, joined by one bar."""
        low = [i | {"poly": [[x, y + 10] for x, y in i["poly"]], "net": i["net"] and i["net"].replace("E", "E2")} for i in self.ITEMS]
        for i in low:
            if i["net"] == "V":
                i |= {"cl": i["cl"] + 1, "name": {"C4.1": "C5.1", "U2.3": "U5.3"}.get(i["name"], "")}
            elif i["net"]:
                i["cl"] += 10
        items = [*self.ITEMS, *low, bar("V", (10, 7), (10, 13), 0.6, cl=2)]
        for loops, count in ((0, 4), (1.05, 0)):
            code, out, text = route(items, self.CHEAP | {"near": self.NEAR | {"loops": loops, "pairs": [["C4", "U2.3"], ["C5", "U5.3"]]}}, size=(20, 22))
            self.assertEqual((code, unjoined(items, out), len(vias(out, "V"))), (0, set(), count), text)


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


if __name__ == "__main__":
    unittest.main()
