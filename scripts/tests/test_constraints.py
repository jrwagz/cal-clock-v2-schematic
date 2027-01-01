# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Unit tests for constraints.py and docs/placement-constraints.yaml. No KiCad needed."""

import ast
import contextlib
import copy
import hashlib
import io
import json
import math
import re
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import constraints as con  # noqa: E402

DOC = yaml.safe_load(con.FILE.read_text())
VALUES = {e["id"]: e["values"] for e in con.entries(DOC)}
DRU = (con.ROOT / "calclock.kicad_dru").read_text()


def panel_constants():
    """The constants at the top of panel_check.py, read without KiCad."""
    out = {}
    for node in ast.parse((con.ROOT / "scripts" / "panel_check.py").read_text()).body:
        if isinstance(node, ast.Assign):
            names, value = node.targets[0], ast.literal_eval(node.value)
            pairs = zip(names.elts, value) if isinstance(names, ast.Tuple) else [(names, value)]
            out |= {n.id: v for n, v in pairs}
    return json.loads(json.dumps(out))  # tuples become lists


def changed(entry, key):
    """The values with one of them changed: a number is raised, a list loses its last item."""
    c = copy.deepcopy(VALUES)
    old = c[entry][key]
    c[entry][key] = old[:-1] if isinstance(old, list) else {} if isinstance(old, dict) else old + 0.1
    return c


def has_row(table, name):
    """True if panel-verification.md has this row, ticked or not."""
    return re.search(rf"^\| \[[ xX]\] \| {re.escape(name)}", table, re.M) is not None


class FileTests(unittest.TestCase):
    def test_file_has_no_mistakes(self):
        self.assertEqual(con.mistakes(DOC), [])

    def test_mistakes_are_found(self):
        for key, value, text in (
            ("level", "hrad", "level must be"),
            ("basis", "guess", "basis must be"),
            ("check", "by eye", "exclude each other"),
            ("id", "j4-direction", "used 2 times"),
            ("limit", 1, "unknown field"),
        ):
            doc = copy.deepcopy(DOC)
            con.entries(doc)[0][key] = value
            self.assertIn(text, "\n".join(con.mistakes(doc)))
        doc = copy.deepcopy(DOC)
        con.entries(doc)[0]["applies"] = "next board"
        self.assertEqual(con.mistakes(doc), ["j4-pin-1: unknown field applies"])

    def test_a_missing_field_or_entry_is_found(self):
        doc = made_up_doc()
        self.assertEqual(con.mistakes(doc), [])
        del doc["constraints"]["all"][0]["source"]
        del doc["constraints"]["all"][1]
        self.assertEqual(con.mistakes(doc), ["j4-pin-1: no source", "j4-direction: checked by constraints.py but not in the file"])

    def test_panel_rows_exist(self):
        table = (con.ROOT / "panel-verification.md").read_text()
        for e in con.entries(DOC):
            if "measure" in e:
                self.assertTrue(has_row(table, e["measure"]), e["id"])

    def test_a_ticked_row_still_counts(self):
        self.assertTrue(has_row("| [ ] | Panel depth | 14.5 |", "Panel depth"))
        self.assertTrue(has_row("| [x] | Panel depth | 14.5 |", "Panel depth"))
        self.assertFalse(has_row("| [x] | Panel depth | 14.5 |", "Panel size"))

    def test_sums(self):
        h = VALUES["part-height"]
        used = sum(h[k] for k in h if k not in ("max_height_mm", "case_depth_mm", "tallest_today_mm"))
        self.assertAlmostEqual(h["max_height_mm"], h["case_depth_mm"] - used)
        for gap in ("body-gap", "body-gap-tall"):
            self.assertEqual(VALUES[gap]["body_gap_mm"], VALUES[gap]["courtyard_gap_mm"] + 0.5)


class DriftTests(unittest.TestCase):
    """A number that is also in another file must be the same there."""

    def test_module_pads(self):
        symbols = con.kids(con.sexpr((con.ROOT / "CalClock.kicad_sym").read_text()), "symbol")
        module = next(s for s in symbols if s[1] == "ESP32-S3-WROOM-1")
        pins = [p for unit in con.kids(module, "symbol") for p in con.kids(unit, "pin")]
        names = {int(con.kids(p, "number")[0][1]): con.kids(p, "name")[0][1] for p in pins}
        self.assertEqual(len(names), 41)
        self.assertEqual({n: int(m[1]) for n, name in names.items() if (m := re.search(r"IO(\d+)", name))}, con.U3_GPIO)

    def test_panel_check(self):
        self.assertEqual(con.panel_limits(VALUES), panel_constants())

    def test_rules_file(self):
        self.assertEqual(con.with_limits(DRU, VALUES), DRU)

    def test_router_keepout(self):
        text = (con.ROOT / "scripts" / "routing" / "common.py").read_text()
        self.assertEqual(float(re.search(r"^SCREW_KEEPOUT = ([\d.]+)", text, re.M)[1]), VALUES["screw-keepout"]["router_radius_mm"])
        self.assertEqual(ast.literal_eval(re.search(r"^SCREWS = (.*)", text, re.M)[1]), con.SCREWS)

    def test_floorplan_keeps_test_pads_off_5_V(self):
        text = (con.ROOT / "scripts" / "routing" / "floorplan.py").read_text()
        gap, live, exempt = (ast.literal_eval(re.search(rf"^{n} = (.*)", text, re.M)[1]) for n in ("PROBE_GAP", "PROBE_5V", "PROBE_EXEMPT"))
        self.assertEqual({"gap_mm": gap, "nets_5v": list(live), "exempt": list(exempt)}, VALUES["probe-off-5v"])

    def test_prototype_parts_match_bom(self):
        text = (con.ROOT / "BOM.md").read_text()
        section = text.split("## Prototype only", 1)[1].split("\n## ", 1)[0]
        refs = set()
        for line in section.splitlines():
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if line.lstrip().startswith("|") and cells[0] and not set(cells[0]) <= set("-: "):
                refs |= set(re.findall(r"[A-Z]+\d+", cells[0]))
        refs.discard("R18")
        parts = {p for p in VALUES["production-pin-map"]["parts"] if not p.startswith("TP")}
        self.assertEqual(refs, parts | {"J6"})  # J6 has no fitted part to remove for production.

    def test_a_changed_number_is_noticed(self):
        for entry, key in (
            ("j4-pin-1", "pin_1"),
            ("j4-pin-1", "tolerance_mm"),
            ("screw-holes", "H1"),
            ("screw-holes", "H2"),
            ("screw-holes", "H3"),
            ("screw-holes", "H4"),
            ("stud-hole", "H5"),
            ("stud-hole", "tolerance_mm"),
            ("stud-hole", "left_down_mm"),
            ("stud-hole", "hole_mm"),
            ("stud-hole", "body_gap_mm"),
            ("screw-holes", "tolerance_mm"),
            ("tails-in-opening", "opening_box"),
            ("tails-in-opening", "gap_mm"),
            ("tails-in-opening", "exempt"),
            ("tails-off-shroud", "shroud_box"),
            ("tails-off-shroud", "gap_mm"),
            ("edge-off-5v-connector", "connector_box"),
            ("edge-off-5v-connector", "gap_mm"),
            ("body-to-edge", "gap_mm"),
            ("body-to-edge", "jlc_gap_mm"),
            ("body-to-edge", "near"),
            ("j1-left-edge", "past_edge_mm"),
            ("sw1-left-edge", "past_edge_mm"),
            ("u3-top-edge", "past_edge_mm"),
            ("j1-left-edge", "tolerance_mm"),
            ("sw1-left-edge", "tolerance_mm"),
            ("u3-top-edge", "tolerance_mm"),
        ):
            self.assertNotEqual(con.panel_limits(changed(entry, key)), panel_constants(), (entry, key))
        for entry, key in (
            ("pad-gap", "pad_gap_mm"),
            ("body-gap", "courtyard_gap_mm"),
            ("body-gap-tall", "courtyard_gap_mm"),
            ("body-gap-tall", "parts"),
        ):
            self.assertNotEqual(con.with_limits(DRU, changed(entry, key)), DRU, (entry, key))


# ---- A made-up board and made-up limits. The real ones can change without breaking these tests.

LIMITS = {
    "j4-pin-1": {"pin_1": [20, 20], "tolerance_mm": 0.2},
    "j4-direction": {"pin_2_from_pin_1": [2, 0], "pin_15_from_pin_1": [0, 14], "tolerance_mm": 0.2},
    "screw-holes": {"H1": [10, 10], "H2": [10, 70], "H3": [90, 70], "H4": [90, 10], "tolerance_mm": 0.1, "hole_mm": 3.2},
    "stud-hole": {"H5": [10, 50], "tolerance_mm": 0.1, "left_down_mm": 0.3, "hole_mm": 5.0, "plated": False, "copper_gap_mm": 0.5, "body_gap_mm": 0.5},
    "tails-in-opening": {"opening_box": [5, 5, 95, 75], "gap_mm": 1.4, "exempt": ["U3", "J1"]},
    "tails-off-shroud": {"shroud_box": [15, 15, 25, 40], "gap_mm": 1.1},
    "edge-off-5v-connector": {"connector_box": [101, 30, 120, 50], "gap_mm": 0.5},
    "edge-off-5v-margin": {"gap_mm": 1.5},
    "inside-case": {"inner_box": [-5, -5, 105, 85]},
    "two-layers": {"copper_layers": 2},
    "board-thickness": {"thickness_mm": 1.6},
    "board-max-size": {"width_mm": 110},
    "straight-edges": {"allowed_angles_deg": [0, 90]},
    "board-corner": {"left_x": 0, "top_y": 0, "tolerance_mm": 0.01},
    "board-far-corner": {"right_x": 100, "bottom_y": 80, "tolerance_mm": 0.01},
    "connector-window": {"window_box": [84, 40, 96, 60], "tolerance_mm": 0.01},
    "j1-left-edge": {"side": "left", "past_edge_mm": 0.3, "tolerance_mm": 0.1},
    "sw1-left-edge": {"side": "left", "past_edge_mm": 0.09, "tolerance_mm": 0.1},
    "u3-top-edge": {"side": "top", "past_edge_mm": 6.0, "tolerance_mm": 0.1},
    "antenna-keepout": {"box_from_u3": [-10, -12, 10, -4], "layers": ["all"], "bans": ["tracks", "vias", "pads", "copperpour", "footprints"], "tolerance_mm": 0.01},
    "one-sided": {"on_b_cu": ["J4"]},
    "j2-side-entry": {"footprint": "SIDE_ENTRY"},
    "pad-gap": {"pad_gap_mm": 1.5},
    "body-gap": {"courtyard_gap_mm": 0.5},
    "body-gap-tall": {"courtyard_gap_mm": 1.5, "parts": ["J2"]},
    "body-to-edge": {"gap_mm": 1.0, "jlc_gap_mm": 2.5, "near": {"C1": "why"}},
    "screw-keepout": {"radius_mm": 3.0},
    "logo-size": {"size_mm": [30, 20], "tolerance_mm": 0.05},
    "logo-corner": {"box": [30, 25, 60, 45], "tolerance_mm": 0.05},
    "logo-orientation": {"long_side": "horizontal"},
    "logo-clear": {"layers": ["F.Cu"], "bans": ["tracks", "vias", "pads", "copperpour", "footprints"]},
    "serial-size": {"size_mm": [12, 13], "tolerance_mm": 0.05},
    "serial-square": {"side_mm": 10, "tolerance_mm": 0.05},
    "serial-clear": {"layers": ["F.Cu"], "bans": ["tracks", "vias", "pads", "footprints"]},
    "serial-corner": {"box": [70, 20, 82, 33], "tolerance_mm": 0.05},
    "test-pads": {"pads_per_net": {"+5V": 1, "GND": 2}},
    "probe-off-5v": {"gap_mm": 2.5, "nets_5v": ["+5V"], "exempt": ["GND"]},
    "fiducials": {"count": 3, "footprint": "Fiducial_1mm_Mask2mm", "clear_mm": 2.0, "edge_mm": 4.35, "spread_pct": 60, "off_line_mm": 20},
    "one-3v3-pad": {"net": "+3V3", "pads": 1},
    "no-clock-pad": {"nets": ["HUB_CLK", "HUB_CLK_MCU"]},
    "version-text": {"lines": 1},
    "leds-off-sensor": {"parts": ["D2", "D3"], "distance_mm": 65},
    "part-turns": {"step_deg": 90},
    "gpio-map": {"fixed": {"USB_DN": 19, "BOOT": 0}, "adc1": ["SENSOR", "CURRENT"], "adc1_gpios": [1, 2, 7], "header": {35: 1, 36: 2}, "unused": [3, 26, 46], "never": {"ENABLE": [5, 6]}},
    "production-pin-map": {"parts": ["J9", "R9"], "signals": ["SDA"]},
}
U3_NETS = {35: "GPIO35", 36: "GPIO36", 19: "USB_DN", 0: "BOOT", 7: "SENSOR", 2: "CURRENT", 3: "unconnected-(U3-IO3-Pad15)", 46: "", 9: "ENABLE", 41: "SDA"}


def made_up_doc():
    texts = {k: "made up" for k in ("rule", "source", "why")}
    rows = [
        {"id": i, "values": v, "level": "hard", "basis": "assumed", "check": "constraints.py", "changed": [], **texts}
        for i, v in LIMITS.items()
    ]
    rows.append({"id": "look", "values": {}, "level": "hard", "basis": "assumed", "check": "by eye", "changed": [], **texts})
    return copy.deepcopy({"constraints": {"all": rows}})


def corners(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def copper(kind, net, layer, *at, name=""):
    """A piece of copper. `at` is its box."""
    x0, y0, x1, y1 = at
    return {"kind": kind, "net": net, "layer": layer, "name": name, "hole": False, "at": None, "polys": [[corners(*at)]]}


def pin(name, x, y):
    return copper("pad", "SIGNAL", "B", x - 0.5, y - 0.5, x + 0.5, y + 0.5, name=name) | {"hole": True, "at": [x, y]}


def made_up_board():
    """A board that keeps every limit above."""

    def part(x, y, footprint="PART", **more):
        return SimpleNamespace(**{"at": (x, y), "angle": 0.0, "back": False, "footprint": footprint, "drills": [], "bare": [], "keepouts": []} | more)

    every = ["tracks", "vias", "pads", "copperpour", "footprints"]
    antenna = SimpleNamespace(points=corners(40, -6, 60, 2), bans=list(every))
    fiducial_at = {"FID1": (5, 5), "FID2": (95, 15), "FID3": (5, 75)}
    parts = {
        "J4": part(20, 20, back=True),
        "J2": part(50, 50, "SIDE_ENTRY"),
        "U3": part(50, 6, keepouts=[antenna]),
        "U8": part(95, 5),
        "D2": part(30, 5),
        "D3": part(20, 60, angle=270.0),
    }
    parts |= {r: part(x, y, "Fiducial_1mm_Mask2mm") for r, (x, y) in fiducial_at.items()}
    parts |= {h: part(*LIMITS["screw-holes"][h], drills=[3.2], bare=[3.2]) for h in con.SCREWS}
    parts["H5"] = part(10, 50, drills=[5.0], bare=[5.0])
    panel = """J4 pin 1 is 0.20 mm from the panel header
H1 is 0.00 mm from the panel insert
H2 is 0.10 mm from the panel insert
H3 is 0.00 mm from the panel insert
H4 is 0.05 mm from the panel insert
H5: the panel stud is off its middle by x -0.30, y +0.30 mm
C1 body is 0.50 mm from the stud hole, need inf
C2 body is 7.10 mm from the stud hole, need inf
J2.1 at (47.0, 54.3): pin tail is over the panel frame or less than inf mm inside its opening (1.40)
J2.2 at (51.0, 54.3): pin tail is over the panel frame or less than inf mm inside its opening (8.98)
J2.1 at (47.0, 54.3): pin tail 1.10 mm from the panel header, need inf
J2.2 at (51.0, 54.3): pin tail 5.07 mm from the panel header, need inf
C1 body is 1.00 mm from the board edge, need inf
C2 body is 14.25 mm from the board edge, need inf
J1 is 0.40 mm past the left board edge, need 0.3
SW1 is 0.09 mm past the left board edge, need 0.09
U3 is 5.90 mm past the top board edge, need 6.0
board edge is 1.50 mm from the panel 5 V connector, need inf"""
    pads = [("TP2", "+3V3"), ("TP3", "GND"), ("TP10", "GND"), ("R1", "HUB_CLK"), ("J9", "SDA"), ("R9", "SDA")]
    geo = {
        "layers": ["F", "B"],
        "outline": corners(0, 0, 100, 80),
        "holes": [corners(84, 40, 96, 60)],
        "thickness": 1.6,
        "module": [40, -4, 60, 20],
        "names": [],
        "copper": [pin("J4.1", 20, 20), pin("J4.2", 22, 20), pin("J4.15", 20, 34)]
        + [copper("pad", "+5V", "F", 58, 60, 58.5, 60.5, name="TP1.1")]  # exactly 2.5 from TP2
        + [copper("pad", net, "F", 61 + i, 60, 61.5 + i, 60.5, name=ref + ".1") for i, (ref, net) in enumerate(pads)]
        + [copper("pad", "", "F", x - 1.6, y - 1.6, x + 1.6, y + 1.6, name=h + ".") for h, (x, y) in ((h, parts[h].at) for h in con.SCREWS)]
        + [copper("pad", "", "F", x - 0.5, y - 0.5, x + 0.5, y + 0.5, name=r + ".") for r, (x, y) in fiducial_at.items()]
        + [copper("pad", "", "F", 7.5, 47.5, 12.5, 52.5, name="H5."), copper("zone", "GND", "B", 13, 40, 20, 60)]  # exactly 0.5 from the hole
        + [copper("pad", "GPIO35", "F", 60, 23, 61, 24, name="J6.1")]
        + [copper("pad", "GPIO36", "F", 62, 23, 63, 24, name="J6.2")]
        + [copper("pad", U3_NETS.get(gpio, f"IO{gpio}"), "F", 20 + p, 72, 20.5 + p, 73, name=f"U3.{p}") for p, gpio in con.U3_GPIO.items()]
        + [copper("track", "+5V", "B", 13, 10, 14, 11)],  # exactly 3.0 from H1
    }
    zones = {
        "LOGO_RESERVE": SimpleNamespace(points=corners(30, 25, 60, 45), bans=list(every)),
        "SERIAL_RESERVE": SimpleNamespace(points=corners(70, 20, 82, 33), bans=["tracks", "vias", "pads", "footprints"]),
    }
    return SimpleNamespace(parts=parts, squares=[[71, 21, 81, 31]], zones=zones, versions=1, panel=panel.splitlines(), geo=geo, drc=[])


# Each change is written as a function of the board f.


def line(old, new=None):
    """Change a line of panel_check.py, or drop it."""

    def change(f):
        hit = [i for i, l in enumerate(f.panel) if old in l]
        assert len(hit) == 1, (old, hit)
        f.panel[hit[0] : hit[0] + 1] = [] if new is None else [f.panel[hit[0]].replace(old, new)]

    return change


def geo(**new):
    return lambda f: f.geo.update(new)


def add(*piece, **more):
    return lambda f: f.geo["copper"].append(copper(*piece, **more))


def move_pin(name, x, y):
    return lambda f: next(e for e in f.geo["copper"] if e["name"] == name).update(at=[x, y])


def on_gpio(**nets):
    """Put nets on GPIOs of U3, for example IO5="USB_DN"."""

    def change(f):
        for gpio, net in nets.items():
            pad = next(p for p, g in con.U3_GPIO.items() if g == int(gpio[2:]))
            next(e for e in f.geo["copper"] if e["name"] == f"U3.{pad}")["net"] = net

    return change


def drop_copper(name):
    return lambda f: f.geo.update(copper=[e for e in f.geo["copper"] if e["name"] != name])


def part(ref, **new):
    return lambda f: vars(f.parts.setdefault(ref, copy.deepcopy(f.parts["D2"]))).update(new)


def mark(ref, x, y):
    """Move a fiducial and its pad."""

    def change(f):
        f.parts[ref].at = (x, y)
        pad = next(e for e in f.geo["copper"] if e["name"] == ref + ".")
        pad["polys"] = [[corners(x - 0.5, y - 0.5, x + 0.5, y + 0.5)]]

    return change


def marks(*moves):
    def change(f):
        for ref, x, y in moves:
            mark(ref, x, y)(f)

    return change


def zone(name, *at):
    return lambda f: setattr(f.zones[name], "points", corners(*at))


def finding(text):
    return lambda f: f.drc.append(text)


def unban(name, ban):
    return lambda f: f.zones[name].bans.remove(ban)


def antenna_box(*at):
    return lambda f: setattr(f.parts["U3"].keepouts[0], "points", corners(*at))


GAP = "warning x: y (rule '{}' clearance 1.5000 mm; actual 1.1500 mm) | a / b"
IN_AREA = "error items_not_allowed: Items not allowed{} | Footprint R8"
LOGO, SERIAL = " (keepout area 'LOGO_RESERVE')", " (keepout area 'SERIAL_RESERVE')"

# Constraint, result, change. The made-up board stands exactly on many of the limits, so "ok" needs few rows.
CASES = [
    ("j4-pin-1", "BROKEN", line("pin 1 is 0.20", "pin 1 is 0.21")),
    ("j4-pin-1", "NOT MEASURED", line("J4 pin 1")),
    ("j4-direction", "ok", move_pin("J4.2", 22.19, 20)),
    ("j4-direction", "BROKEN", move_pin("J4.2", 22.21, 20)),
    ("j4-direction", "ok", move_pin("J4.15", 20, 34.19)),
    ("j4-direction", "BROKEN", move_pin("J4.15", 20, 34.21)),
    ("j4-direction", "NOT MEASURED", drop_copper("J4.15")),
    ("screw-holes", "BROKEN", line("H2 is 0.10", "H2 is 0.11")),
    ("screw-holes", "BROKEN", line("H3 is")),
    ("screw-holes", "BROKEN", part("H3", drills=[3.0])),
    ("screw-holes", "BROKEN", line("H4 is 0.05", "H4 is 0.20")),
    ("screw-holes", "BROKEN", line("H4 is")),
    ("screw-holes", "BROKEN", part("H4", drills=[3.0])),
    ("stud-hole", "BROKEN", line("x -0.30", "x -0.31")),  # left
    ("stud-hole", "BROKEN", line("y +0.30", "y +0.31")),  # down
    ("stud-hole", "ok", line("x -0.30, y +0.30", "x +0.10, y +0.00")),
    ("stud-hole", "BROKEN", line("x -0.30, y +0.30", "x +0.11, y +0.00")),  # right
    ("stud-hole", "ok", line("x -0.30, y +0.30", "x +0.00, y -0.10")),
    ("stud-hole", "BROKEN", line("x -0.30, y +0.30", "x +0.00, y -0.11")),  # up
    ("stud-hole", "BROKEN", line("x -0.30, y +0.30", "x +0.10, y -0.10")),  # both at once, as before
    ("stud-hole", "NOT MEASURED", line("the panel stud")),
    ("stud-hole", "BROKEN", lambda f: f.parts.pop("H5")),
    ("stud-hole", "BROKEN", part("H5", drills=[4.8], bare=[4.8])),
    ("stud-hole", "BROKEN", part("H5", bare=[])),  # plated, or with a ring
    ("stud-hole", "BROKEN", line("C1 body is 0.50", "C1 body is 0.49")),
    ("stud-hole", "BROKEN", add("zone", "GND", "F", 12.9, 40, 20, 60)),  # ground counts too
    ("stud-hole", "BROKEN", add("track", "SIGNAL", "B", 9, 45, 11, 47.1)),
    ("stud-hole", "BROKEN", add("pad", "GND", "F", 9, 52.9, 11, 54, name="R9.1")),
    ("stud-hole", "ok", add("track", "SIGNAL", "F", 9, 45, 11, 46.9)),
    ("tails-in-opening", "BROKEN", line("(1.40)", "(1.39)")),
    ("tails-in-opening", "BROKEN", line("(8.98)", "(-0.50)")),
    ("tails-off-shroud", "BROKEN", line("tail 1.10", "tail 1.09")),
    ("edge-off-5v-connector", "ok", line("edge is 1.50", "edge is 0.50")),
    ("edge-off-5v-connector", "BROKEN", line("edge is 1.50", "edge is 0.49")),
    ("edge-off-5v-margin", "BROKEN", line("edge is 1.50", "edge is 1.49")),
    ("inside-case", "ok", geo(outline=corners(-5, -5, 105, 85))),
    ("inside-case", "BROKEN", geo(outline=corners(-5.1, 0, 100, 80))),
    ("inside-case", "BROKEN", geo(outline=corners(0, -5.1, 100, 80))),
    ("inside-case", "BROKEN", geo(outline=corners(0, 0, 105.1, 80))),
    ("inside-case", "BROKEN", geo(outline=corners(0, 0, 100, 85.1))),
    ("inside-case", "BROKEN", geo(module=[40, -5.1, 60, 20])),
    ("inside-case", "BROKEN", geo(module=[40, -4, 105.1, 20])),
    ("two-layers", "BROKEN", geo(layers=["F", "1", "2", "B"])),
    ("two-layers", "BROKEN", geo(layers=["F"])),
    ("board-thickness", "BROKEN", geo(thickness=1.2)),
    ("board-thickness", "BROKEN", geo(thickness=2.0)),
    ("board-max-size", "ok", geo(outline=corners(0, 0, 110, 200))),
    ("board-max-size", "BROKEN", geo(outline=corners(0, 0, 110.1, 80))),
    ("board-max-size", "ok", geo(outline=corners(10, 5, 115, 94))),  # the size counts, not the position
    ("straight-edges", "ok", geo(outline=[(0, 0), (90, 0), (90, 40), (100, 40), (100, 80), (0, 80)])),
    ("straight-edges", "BROKEN", geo(outline=[(0, 0), (100, 0), (100, 79), (99, 80), (0, 80)])),
    ("straight-edges", "BROKEN", geo(outline=[(0, 1), (100, 1), (100, 80), (1, 80)])),  # only the last edge
    ("straight-edges", "BROKEN", geo(holes=[[(84, 40), (96, 40), (96, 59), (95, 60), (84, 60)]])),
    ("board-far-corner", "ok", geo(outline=corners(0, 0, 100.009, 79.991))),
    ("board-far-corner", "BROKEN", geo(outline=corners(0, 0, 99.98, 80))),
    ("board-far-corner", "BROKEN", geo(outline=corners(0, 0, 100, 80.02))),
    ("connector-window", "ok", geo(holes=[corners(84.009, 40, 96, 60)])),
    ("connector-window", "BROKEN", geo(holes=[corners(84.02, 40, 96, 60)])),
    ("connector-window", "BROKEN", geo(holes=[corners(84, 40, 96, 59.98)])),
    ("connector-window", "BROKEN", geo(holes=[])),
    ("connector-window", "BROKEN", geo(holes=[corners(84, 40, 96, 60), corners(40, 40, 42, 42)])),
    ("connector-window", "BROKEN", geo(holes=[[(84, 40), (96, 40), (96, 50), (90, 50), (90, 60), (84, 60)]])),  # a corner is missing
    ("board-corner", "ok", geo(outline=corners(0.009, -0.009, 100, 80))),
    ("board-corner", "BROKEN", geo(outline=corners(0.02, 0, 100, 80))),
    ("board-corner", "BROKEN", geo(outline=corners(0, -0.02, 100, 80))),
    ("j1-left-edge", "ok", line("J1 is 0.40", "J1 is 0.20")),
    ("j1-left-edge", "BROKEN", line("J1 is 0.40", "J1 is 0.41")),
    ("j1-left-edge", "BROKEN", line("J1 is 0.40", "J1 is 0.19")),
    ("sw1-left-edge", "ok", line("SW1 is 0.09", "SW1 is -0.01")),
    ("sw1-left-edge", "BROKEN", line("SW1 is 0.09", "SW1 is -0.02")),
    ("sw1-left-edge", "BROKEN", line("SW1 is 0.09", "SW1 is 0.20")),
    ("u3-top-edge", "BROKEN", line("U3 is 5.90", "U3 is 5.89")),
    ("u3-top-edge", "BROKEN", line("U3 is 5.90", "U3 is 6.11")),
    ("u3-top-edge", "NOT MEASURED", line("past the top board", "past the left board")),
    ("antenna-keepout", "ok", add("track", "GND", "F", 45, 2.1, 50, 3)),
    ("antenna-keepout", "BROKEN", add("track", "GND", "F", 45, 1, 50, 3)),
    ("antenna-keepout", "BROKEN", add("track", "GND", "B", 45, 1, 50, 3)),
    ("antenna-keepout", "BROKEN", finding(IN_AREA.format(""))),
    ("antenna-keepout", "ok", finding(IN_AREA.format(LOGO))),
    ("antenna-keepout", "ok", antenna_box(40.009, -6, 60, 2)),
    ("antenna-keepout", "BROKEN", antenna_box(40.02, -6, 60, 2)),
    ("antenna-keepout", "BROKEN", lambda f: f.parts["U3"].keepouts[0].bans.remove("tracks")),
    ("antenna-keepout", "NOT MEASURED", part("U3", keepouts=[])),
    ("one-sided", "BROKEN", part("D2", back=True)),
    ("one-sided", "BROKEN", part("J4", back=False)),
    ("j2-side-entry", "BROKEN", part("J2", footprint="TOP_ENTRY")),
    ("pad-gap", "BROKEN", finding(GAP.format("hand-solder pad gap"))),
    ("pad-gap", "ok", finding(GAP.format("body gap"))),
    ("body-gap", "BROKEN", finding(GAP.format("body gap"))),
    ("body-gap", "ok", finding(GAP.format("body gap, tall or hot-air parts"))),
    ("body-gap-tall", "BROKEN", finding(GAP.format("body gap, tall or hot-air parts"))),
    ("body-gap-tall", "ok", finding(GAP.format("body gap"))),
    ("body-to-edge", "BROKEN", line("C1 body is 1.00", "C1 body is 0.99")),
    ("body-to-edge", "BROKEN", line("C2 body is 14.25", "C2 body is 2.49")),
    ("body-to-edge", "BROKEN", line("C2 body is 14.25 mm from the board edge, need inf", "C1: end-on to a board edge 1.00 mm away")),
    ("body-to-edge", "NOT MEASURED", line("C2 body is 14.25 mm from", "C2 has no Fab outline")),
    ("screw-keepout", "BROKEN", add("track", "+3V3", "F", 12.9, 10, 14, 11)),
    ("screw-keepout", "BROKEN", add("track", "+3V3", "1", 10, 66, 11, 67.1)),
    ("screw-keepout", "BROKEN", add("zone", "+3V3", "B", 89, 66, 91, 67.1)),
    ("screw-keepout", "BROKEN", add("pad", "", "F", 11, 10, 12, 11, name="R9.1")),
    ("screw-keepout", "BROKEN", add("track", "+3V3", "F", 86, 10, 87.1, 11)),  # beside H4
    ("screw-keepout", "ok", add("track", "GND", "F", 12, 10, 14, 11)),
    ("logo-size", "ok", zone("LOGO_RESERVE", 30, 25, 50, 55)),  # turned: logo-orientation says so
    ("logo-size", "ok", zone("LOGO_RESERVE", 30, 25, 60.04, 45)),
    ("logo-size", "BROKEN", zone("LOGO_RESERVE", 30, 25, 60.06, 45)),
    ("logo-size", "BROKEN", zone("LOGO_RESERVE", 30, 25, 60, 44.94)),
    ("logo-size", "BROKEN", zone("LOGO_RESERVE", -1, 25, 29, 45)),
    ("logo-size", "NOT MEASURED", lambda f: f.zones.pop("LOGO_RESERVE")),
    ("logo-corner", "ok", zone("LOGO_RESERVE", 30.04, 25.04, 60.04, 45.04)),
    ("logo-corner", "BROKEN", zone("LOGO_RESERVE", 29.9, 25, 59.9, 45)),
    ("logo-corner", "BROKEN", zone("LOGO_RESERVE", 30, 25.1, 60, 45.1)),
    ("logo-corner", "NOT MEASURED", lambda f: f.zones.pop("LOGO_RESERVE")),
    ("logo-orientation", "BROKEN", zone("LOGO_RESERVE", 30, 25, 50, 55)),
    ("logo-clear", "BROKEN", add("track", "GND", "F", 25, 30, 31, 31)),
    ("logo-clear", "BROKEN", add("via", "GND", "F", 35, 30, 36, 31)),
    ("logo-clear", "BROKEN", add("pad", "GND", "F", 35, 30, 36, 31, name="R9.1")),
    ("logo-clear", "BROKEN", add("zone", "GND", "F", 35, 30, 36, 31)),
    ("logo-clear", "ok", add("drawing", "", "F", 35, 30, 36, 31)),  # the artwork
    ("logo-clear", "ok", add("track", "GND", "B", 25, 30, 31, 31)),
    ("logo-clear", "ok", add("zone", "GND", "F", 20, 25, 30, 45)),  # touches the box
    ("logo-clear", "BROKEN", finding(IN_AREA.format(LOGO))),
    ("logo-clear", "BROKEN", finding(IN_AREA.format(""))),
    ("logo-clear", "ok", finding(IN_AREA.format(SERIAL))),
    ("logo-clear", "BROKEN", unban("LOGO_RESERVE", "vias")),
    ("logo-clear", "NOT MEASURED", lambda f: f.zones.pop("LOGO_RESERVE")),
    ("serial-size", "BROKEN", zone("SERIAL_RESERVE", 70, 20, 82, 32)),
    ("serial-size", "BROKEN", zone("SERIAL_RESERVE", 90, 20, 102, 33)),
    ("serial-size", "BROKEN", zone("SERIAL_RESERVE", 74, 45, 86, 58)),  # partly in the window
    ("serial-square", "BROKEN", lambda f: f.squares.clear()),
    ("serial-square", "BROKEN", lambda f: f.squares.append([70.5, 20.5, 80.5, 30.5])),
    ("serial-square", "BROKEN", lambda f: f.squares[0].__setitem__(2, 80.9)),
    ("serial-square", "BROKEN", lambda f: f.squares[0].__setitem__(3, 30.9)),
    ("serial-square", "BROKEN", zone("SERIAL_RESERVE", 72, 20, 84, 33)),  # the square sticks out
    ("serial-clear", "BROKEN", add("track", "GND", "F", 75, 25, 76, 26)),
    ("serial-clear", "ok", add("zone", "GND", "F", 75, 25, 76, 26)),  # the pour is allowed
    ("serial-clear", "BROKEN", finding(IN_AREA.format(SERIAL))),
    ("serial-corner", "ok", zone("SERIAL_RESERVE", 70.04, 20.04, 82.04, 33.04)),
    ("serial-corner", "BROKEN", zone("SERIAL_RESERVE", 69.9, 20, 81.9, 33)),
    ("serial-corner", "BROKEN", zone("SERIAL_RESERVE", 70, 20.1, 82, 33.1)),
    ("serial-corner", "ok", geo(names=[{"ref": "R1", "text": [66, 20, 69, 21]}])),
    ("serial-corner", "BROKEN", geo(names=[{"ref": "R1", "text": [68, 20, 71, 21]}])),
    ("test-pads", "ok", add("pad", "GND", "F", 1, 1, 2, 2, name="TP11.1")),
    ("test-pads", "BROKEN", drop_copper("TP1.1")),
    ("test-pads", "BROKEN", drop_copper("TP10.1")),
    ("probe-off-5v", "BROKEN", add("pad", "EN", "F", 55.1, 60, 55.6, 60.5, name="TP12.1")),  # 2.4 from TP1
    ("probe-off-5v", "ok", add("pad", "EN", "F", 54.9, 60, 55.4, 60.5, name="TP12.1")),  # 2.6
    ("probe-off-5v", "BROKEN", add("pad", "", "F", 55.1, 60, 55.6, 60.5, name="TP12.1")),  # no net is no excuse
    ("probe-off-5v", "ok", add("pad", "GND", "F", 57, 60, 57.5, 60.5, name="TP12.1")),
    ("probe-off-5v", "ok", add("pad", "+5V", "F", 57, 60, 57.5, 60.5, name="TP12.1")),
    ("probe-off-5v", "ok", add("pad", "EN", "F", 57, 60, 57.5, 60.5, name="R9.1")),  # no test pad
    ("probe-off-5v", "ok", add("track", "+5V", "F", 61.6, 60, 61.8, 60.5)),  # under the mask
    ("probe-off-5v", "ok", add("pad", "+5V", "B", 61, 60, 61.5, 60.5, name="J9.1")),  # on the other side
    ("probe-off-5v", "BROKEN", lambda f: f.geo["copper"].append(pin("J9.1", 63.9, 60.2) | {"net": "+5V"})),  # a pin: 1.9 from TP2
    ("probe-off-5v", "NOT MEASURED", lambda f: next(e for e in f.geo["copper"] if e["name"] == "TP1.1").update(net="+5V_OLD")),
    ("probe-off-5v", "NOT MEASURED", drop_copper("TP1.1")),
    ("fiducials", "ok", lambda f: None),
    ("fiducials", "BROKEN", lambda f: f.parts.pop("FID3")),
    ("fiducials", "BROKEN", part("FID4", footprint="Fiducial_1mm_Mask2mm", at=(50, 40))),
    ("fiducials", "BROKEN", part("FID3", back=True)),
    ("fiducials", "BROKEN", part("FID3", footprint="OTHER")),
    ("fiducials", "ok", add("track", "SIGNAL", "F", 6, 4, 7, 6)),
    ("fiducials", "BROKEN", add("track", "SIGNAL", "F", 5.99, 4, 7, 6)),
    ("fiducials", "BROKEN", add("track", "SIGNAL", "F", 5.5, 4.5, 6.5, 5.5)),
    ("fiducials", "BROKEN", add("via", "SIGNAL", "F", 5.5, 4.5, 6.5, 5.5)),
    ("fiducials", "BROKEN", add("pad", "SIGNAL", "F", 5.5, 4.5, 6.5, 5.5, name="R9.1")),
    ("fiducials", "BROKEN", add("zone", "SIGNAL", "F", 5.5, 4.5, 6.5, 5.5)),
    ("fiducials", "BROKEN", add("drawing", "", "F", 5.5, 4.5, 6.5, 5.5)),
    ("fiducials", "ok", add("track", "SIGNAL", "B", 5.5, 4.5, 6.5, 5.5)),
    ("fiducials", "ok", mark("FID3", 5, 75.65)),
    ("fiducials", "BROKEN", mark("FID3", 5, 75.66)),
    ("fiducials", "ok", mark("FID2", 95, 35.65)),
    ("fiducials", "BROKEN", mark("FID2", 95, 35.66)),
    ("fiducials", "ok", mark("FID2", 65, 15)),
    ("fiducials", "BROKEN", mark("FID2", 64.99, 15)),
    ("fiducials", "ok", mark("FID3", 5, 53)),
    ("fiducials", "BROKEN", mark("FID3", 5, 52.99)),
    ("fiducials", "ok", marks(("FID2", 65, 25), ("FID3", 69, 53))),
    ("fiducials", "BROKEN", marks(("FID2", 66, 26), ("FID3", 69, 53))),
    ("fiducials", "BROKEN", marks(("FID2", 65, 25.05), ("FID3", 69, 53))),
    ("fiducials", "BROKEN", mark("FID1", -10, 5)),
    ("fiducials", "BROKEN", mark("FID2", 90, 50)),
    ("fiducials", "BROKEN", lambda f: (mark("FID1", 5, 4.34)(f), add("track", "SIGNAL", "F", 5.5, 3.5, 6.5, 4.5)(f))),
    ("one-3v3-pad", "BROKEN", add("pad", "+3V3", "F", 1, 1, 2, 2, name="TP11.1")),
    ("one-3v3-pad", "BROKEN", drop_copper("TP2.1")),
    ("one-3v3-pad", "ok", add("pad", "+3V3", "F", 1, 1, 2, 2, name="R9.1")),
    ("one-3v3-pad", "ok", add("pad", "+3V3", "B", 1, 1, 2, 2, name="TP2.1")),  # one pad on two layers
    ("no-clock-pad", "BROKEN", add("pad", "HUB_CLK", "F", 1, 1, 2, 2, name="TP5.1")),
    ("no-clock-pad", "BROKEN", add("pad", "HUB_CLK_MCU", "F", 1, 1, 2, 2, name="TP5.1")),
    ("version-text", "BROKEN", lambda f: setattr(f, "versions", 0)),
    ("version-text", "BROKEN", lambda f: setattr(f, "versions", 2)),
    ("leds-off-sensor", "BROKEN", part("D2", at=(30.1, 5))),
    ("leds-off-sensor", "BROKEN", part("D3", at=(61, 60))),
    ("leds-off-sensor", "NOT MEASURED", lambda f: f.parts.pop("D3")),
    ("part-turns", "BROKEN", part("D3", angle=45.0)),
    ("gpio-map", "ok", on_gpio(IO4="IO5", IO5="IO4")),  # other signals are free
    ("gpio-map", "ok", on_gpio(IO7="IO7", IO1="SENSOR")),
    ("gpio-map", "BROKEN", on_gpio(IO7="IO7", IO8="SENSOR")),
    ("gpio-map", "BROKEN", on_gpio(IO8="SENSOR")),  # on 7 and on 8
    ("gpio-map", "BROKEN", on_gpio(IO7="IO7")),  # the sensor is nowhere
    ("gpio-map", "BROKEN", on_gpio(IO2="IO2", IO8="CURRENT")),  # the second net counts too
    ("gpio-map", "BROKEN", on_gpio(IO19="IO5", IO5="USB_DN")),
    ("gpio-map", "BROKEN", on_gpio(IO0="IO0")),
    ("gpio-map", "BROKEN", on_gpio(IO5="BOOT")),  # on 0 and on 5
    ("gpio-map", "BROKEN", add("pad", "GPIO35", "F", 1, 1, 2, 2, name="R9.2")),
    ("gpio-map", "BROKEN", on_gpio(IO35="OTHER")),
    ("gpio-map", "BROKEN", drop_copper("J6.1")),
    ("gpio-map", "BROKEN", on_gpio(IO3="IO3")),
    ("gpio-map", "BROKEN", on_gpio(IO46="GND")),
    ("gpio-map", "BROKEN", on_gpio(IO9="IO9", IO5="ENABLE")),  # on a forbidden GPIO
    ("gpio-map", "BROKEN", on_gpio(IO5="ENABLE")),  # on permitted 9 and forbidden 5 at once
    ("gpio-map", "BROKEN", on_gpio(IO9="IO9")),  # ENABLE is nowhere
    ("gpio-map", "ok", on_gpio(IO9="IO9", IO10="ENABLE")),  # on another permitted GPIO
    ("gpio-map", "NOT MEASURED", drop_copper("U3.5")),
    ("production-pin-map", "ok", add("pad", "SDA", "F", 1, 1, 2, 2, name="J9.2")),
    ("production-pin-map", "BROKEN", add("pad", "SDA", "F", 1, 1, 2, 2, name="R1.2")),
    (
        "production-pin-map",
        "BROKEN",
        lambda f: (on_gpio(IO41="X")(f), add("pad", "X", "F", 1, 1, 2, 2, name="R9.2")(f)),
    ),
    ("production-pin-map", "ok", on_gpio(IO41="IO41")),  # no prototype signal on U3
]

BOARD_TEXT = """(kicad_pcb
  (footprint "Lib:SOCKET" (layer "B.Cu") (at 60 61 180) (property "Reference" "J4")
    (pad "1" thru_hole circle (at 0 0) (size 2 2) (drill 1.1)) (pad "" np_thru_hole oval (at 0 0) (size 2 1) (drill oval 2 1))
    (pad "" np_thru_hole circle (at 0 0) (size 5 5) (drill 5)) (pad "" np_thru_hole circle (at 0 0) (size 6 6) (drill 5))
    (zone (keepout (tracks not_allowed) (vias allowed)) (polygon (pts (xy 41 42) (xy 43 42) (xy 43 45)))))
  (footprint "PLAIN" (layer "F.Cu") (at 50 50) (property "Reference" "R1"))
  (gr_rect (start 61 62) (end 71 72) (fill yes) (layer "F.SilkS"))
  (gr_poly (pts (xy 40 40) (xy 41 40) (xy 41 42)) (fill solid) (layer "F.SilkS"))
  (gr_rect (start 61 62) (end 71 72) (fill no) (layer "F.SilkS"))
  (gr_rect (start 61 62) (end 71 72) (fill yes) (layer "B.SilkS"))
  (gr_text "v1.2.3" (at 1 2 0) (layer "F.SilkS"))
  (zone (name "LOGO_RESERVE") (keepout (tracks not_allowed) (copperpour not_allowed)) (polygon (pts (xy 40 50) (xy 60 70))))
  (zone (name "GND_F") (polygon (pts (xy 0 0) (xy 1 1))))
)"""


class CheckTests(unittest.TestCase):
    """Every check on made-up measurements."""

    def results(self, *changes):
        f = made_up_board()
        for change in changes:
            change(f)
        return {e["id"]: result for e, result, _ in con.judge(made_up_doc(), f)}

    def test_the_made_up_board_keeps_everything(self):
        self.assertEqual(self.results(), dict.fromkeys(LIMITS, "ok") | {"look": "by eye"})

    def test_every_pad_too_close_to_5_V_is_named(self):
        f = made_up_board()
        add("pad", "EN", "F", 55.1, 60, 55.6, 60.5, name="TP12.1")(f)
        add("pad", "OE", "F", 59.4, 60, 59.9, 60.5, name="TP4.1")(f)
        self.assertEqual(con.probe_off_5v(LIMITS["probe-off-5v"], f), (False, "0.9 at TP4 (to TP1.1), 2.4 at TP12 (to TP1.1)"))

    def test_cases(self):
        for i, (name, want, change) in enumerate(CASES):
            with self.subTest(case=i, name=name, want=want):
                self.assertEqual(self.results(change)[name], want)

    def test_fiducials_exact_messages(self):
        v = {"count": 3, "footprint": "Fiducial_1mm_Mask2mm", "clear_mm": 2.0, "edge_mm": 4.35, "spread_pct": 60, "off_line_mm": 20}

        def result(*changes):
            f = made_up_board()
            for change in changes:
                change(f)
            return con.fiducials(v, f)

        clean = (True, "FID1, FID2, FID3, spread 90 x 88 %, 58.2 mm off one line")
        self.assertEqual(result(), clean)
        self.assertEqual(result(lambda f: f.parts.pop("FID3")), (False, "2 marks on the front, need 3"))
        self.assertEqual(
            result(part("FID4", footprint="Fiducial_1mm_Mask2mm", at=(50, 40))),
            (False, "4 marks on the front, need 3"),
        )
        self.assertEqual(result(part("FID3", back=True)), (False, "2 marks on the front, need 3"))
        self.assertEqual(result(part("FID3", footprint="OTHER")), (False, "2 marks on the front, need 3"))
        self.assertEqual(result(add("track", "SIGNAL", "F", 6, 4, 7, 6)), clean)
        self.assertEqual(result(add("track", "SIGNAL", "F", 5.99, 4, 7, 6)), (False, "copper 0.99 mm from FID1"))
        for kind, net, name in (
            ("track", "SIGNAL", ""),
            ("via", "SIGNAL", ""),
            ("pad", "SIGNAL", "R9.1"),
            ("zone", "SIGNAL", ""),
            ("drawing", "", ""),
        ):
            with self.subTest(kind=kind):
                self.assertEqual(
                    result(add(kind, net, "F", 5.5, 4.5, 6.5, 5.5, name=name)),
                    (False, "copper 0.50 mm from FID1"),
                )
        self.assertEqual(result(add("track", "SIGNAL", "B", 5.5, 4.5, 6.5, 5.5)), clean)
        self.assertEqual(
            result(mark("FID3", 5, 75.65)),
            (True, "FID1, FID2, FID3, spread 90 x 88 %, 58.6 mm off one line"),
        )
        self.assertEqual(result(mark("FID3", 5, 75.66)), (False, "FID3 4.34 mm from an edge"))
        self.assertEqual(
            result(mark("FID2", 95, 35.65)),
            (True, "FID1, FID2, FID3, spread 90 x 88 %, 64.1 mm off one line"),
        )
        self.assertEqual(result(mark("FID2", 95, 35.66)), (False, "FID2 4.34 mm from an edge"))
        self.assertEqual(
            result(mark("FID2", 65, 15)),
            (True, "FID1, FID2, FID3, spread 60 x 88 %, 49.5 mm off one line"),
        )
        self.assertEqual(result(mark("FID2", 55, 15)), (False, "spread 50 x 88 %"))
        self.assertEqual(
            result(mark("FID3", 5, 53)),
            (True, "FID1, FID2, FID3, spread 90 x 60 %, 44.2 mm off one line"),
        )
        self.assertEqual(result(mark("FID3", 5, 45)), (False, "spread 90 x 50 %"))
        self.assertEqual(
            result(marks(("FID2", 65, 25), ("FID3", 69, 53))),
            (True, "FID1, FID2, FID3, spread 64 x 60 %, 20.0 mm off one line"),
        )
        self.assertEqual(result(marks(("FID2", 66, 26), ("FID3", 69, 53))), (False, "19.8 mm off one line"))
        self.assertEqual(
            result(mark("FID1", 5, 4.34), add("track", "SIGNAL", "F", 5.5, 3.5, 6.5, 4.5)),
            (False, "copper 0.50 mm from FID1, FID1 4.34 mm from an edge"),
        )
        self.assertEqual(
            result(mark("FID3", 5, 75.66), add("track", "SIGNAL", "F", 5.5, 4.5, 6.5, 5.5)),
            (False, "copper 0.50 mm from FID1, FID3 4.34 mm from an edge"),
        )
        self.assertEqual(result(mark("FID1", -10, 5)), (False, "FID1 outside the board"))
        self.assertEqual(result(mark("FID2", 90, 50)), (False, "FID2 outside the board"))
        self.assertEqual(
            result(marks(("FID2", 65, 25.05), ("FID3", 69, 53))),
            (False, "20.0 mm off one line"),
        )

    def test_fiducials_names_faults_in_reference_order(self):
        v = {"count": 3, "footprint": "Fiducial_1mm_Mask2mm", "clear_mm": 2.0, "edge_mm": 4.35, "spread_pct": 60, "off_line_mm": 20}
        f = made_up_board()
        order = ("FID3", "FID1", "FID2")
        moved = {r: f.parts.pop(r) for r in order}
        f.parts |= {r: moved[r] for r in order}
        mark("FID1", 5, 4.34)(f)
        mark("FID3", 5, 75.66)(f)
        self.assertEqual(list(k for k in f.parts if k.startswith("FID")), ["FID3", "FID1", "FID2"])
        self.assertEqual(con.fiducials(v, f), (False, "FID1 4.34 mm from an edge, FID3 4.34 mm from an edge"))

    def test_every_check_has_a_case_that_breaks_it(self):
        self.assertEqual({name for name, want, _ in CASES if want == "BROKEN"}, set(con.CHECKS))

    def test_without_panel_check_nothing_of_it_is_ok(self):
        r = self.results(lambda f: setattr(f, "panel", None))
        gone = ["j4-pin-1", "screw-holes", "stud-hole", "tails-in-opening", "tails-off-shroud", "edge-off-5v-connector", "edge-off-5v-margin"]
        gone += ["body-to-edge", *con.EDGE_PARTS.values()]
        self.assertEqual({i for i, result in r.items() if result == "NOT MEASURED"}, set(gone))
        with self.assertRaisesRegex(ValueError, "panel_check.py stopped"):
            con.panel(SimpleNamespace(panel=None), "")

    def test_four_layer_board_breaks_only_two_layers(self):
        four = geo(layers=["F", "1", "2", "B"])
        f = made_up_board()
        four(f)
        self.assertEqual(self.results(four), dict.fromkeys(LIMITS, "ok") | {"two-layers": "BROKEN", "look": "by eye"})
        self.assertEqual(con.exit_code(con.judge(made_up_doc(), f)), 1)
        r = self.results(four, add("pad", "HUB_CLK", "F", 1, 1, 2, 2, name="TP5.1"), part("D3", angle=45.0))
        self.assertEqual((r["no-clock-pad"], r["two-layers"], r["part-turns"]), ("BROKEN", "BROKEN", "BROKEN"))

    def test_antenna_box_turns_with_the_module(self):
        # Turned by 90 degrees in KiCad, the box that was above the module is on its left.
        turned = antenna_box(50 - 12, 6 - 10, 50 - 4, 6 + 10)
        self.assertEqual(self.results(turned)["antenna-keepout"], "BROKEN")
        self.assertEqual(self.results(turned, part("U3", angle=90.0))["antenna-keepout"], "ok")
        self.assertEqual(self.results(turned, part("U3", angle=270.0))["antenna-keepout"], "BROKEN")

    def test_production_pin_map_results(self):
        v = {"parts": ["J9", "R9"], "signals": ["SCL", "SDA"]}

        def board(*items):
            copper = []
            for item in items:
                if isinstance(item, tuple):
                    name, net = item
                    copper.append({"kind": "pad", "name": name, "net": net})
                else:
                    copper.append(item)
            return SimpleNamespace(geo={"copper": copper})

        base = (("U3.1", "SDA"), ("J9.1", "SDA"), ("U3.2", "A"), ("R1.1", "A"), ("R9.1", "A"))
        good = (True, "SDA serve only prototype parts")
        self.assertEqual(con.production_pin_map(v, board(*base)), good)
        self.assertEqual(
            con.production_pin_map(v, board(*base, {"kind": "track", "name": "", "net": "SDA"})), good
        )
        self.assertEqual(con.production_pin_map(v, board(*base, ("J9.2", "X"), ("R9.2", "X"))), good)
        unconnected = "unconnected-(U3-IO3-Pad15)"
        self.assertEqual(
            con.production_pin_map(
                v,
                board(
                    *base,
                    ("U3.5", unconnected),
                    ("R9.3", unconnected),
                    ("U3.6", ""),
                    ("R9.4", ""),
                ),
            ),
            good,
        )
        self.assertEqual(
            con.production_pin_map(v, board(("U3.1", "SDA"), ("J9.1", "SDA"), ("R2.1", "SDA"), ("R1.1", "SDA"))),
            (False, "wrong: SDA also on R1, R2"),
        )
        self.assertEqual(
            con.production_pin_map(v, board(("U3.1", "X"), ("R9.1", "X"), ("R9.2", "X"))),
            (False, "wrong: X only on R9, not under signals"),
        )


class ProgramTests(unittest.TestCase):
    def run_main(self, doc, measure):
        """Exit code and output of main() with this constraints file and this measure()."""
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "limits.yaml"
            file.write_text(yaml.safe_dump(doc))
            out, err = io.StringIO(), io.StringIO()
            with (
                mock.patch.object(con, "FILE", file),
                mock.patch.object(con, "measure", measure),
                mock.patch.object(sys, "argv", ["constraints.py", "some.kicad_pcb"]),
                contextlib.redirect_stdout(out),
                contextlib.redirect_stderr(err),
            ):
                return con.main(), out.getvalue(), err.getvalue(), hashlib.sha256(file.read_bytes()).hexdigest()

    def test_good_board(self):
        asked = []
        code, out, _, digest = self.run_main(made_up_doc(), lambda board, c: asked.append((board, c)) or made_up_board())
        self.assertEqual(code, 0)
        self.assertEqual(asked, [(Path("some.kicad_pcb"), LIMITS | {"look": {}})])
        self.assertIn(f"hard: 1 by eye, {len(LIMITS)} ok\n", out)
        self.assertRegex(out, rf"(?m)^constraints file: {digest[:12]}$")

    def test_broken_board(self):
        board = made_up_board()
        board.versions = 0
        code, out, _, _ = self.run_main(made_up_doc(), lambda *_: board)
        self.assertEqual(code, 1)
        self.assertRegex(out, r"(?m)^BROKEN +hard +version-text +0 +\| limit: lines 1$")

    def test_mistake_in_the_file_stops_the_program(self):
        doc = made_up_doc()
        doc["constraints"]["all"][0]["level"] = "hrad"
        measure = mock.Mock(return_value=made_up_board())
        code, _, err, _ = self.run_main(doc, measure)
        self.assertEqual(code, 2)
        self.assertIn("j4-pin-1: level must be hard or wish", err)
        measure.assert_not_called()

    def test_kicad_failure_is_not_a_broken_constraint(self):
        code, _, err, _ = self.run_main(made_up_doc(), mock.Mock(side_effect=SystemExit("FAILED: kicad")))
        self.assertEqual(code, 2)
        self.assertIn("FAILED: kicad", err)

    def test_exit_codes(self):
        hard, wish = {"level": "hard"}, {"level": "wish"}
        for rows, code in (
            ([(hard, "ok", ""), (hard, "by eye", ""), (wish, "BROKEN", "")], 0),
            ([(hard, "BROKEN", ""), (hard, "NOT MEASURED", "")], 1),
            ([(hard, "NOT MEASURED", ""), (hard, "ok", "")], 2),
            ([(wish, "NOT MEASURED", "")], 0),
        ):
            self.assertEqual(con.exit_code(rows), code)

    def test_read_board(self):
        f = con.read_board(BOARD_TEXT)
        j4, r1 = f.parts["J4"], f.parts["R1"]
        self.assertEqual((j4.at, j4.angle, j4.back, j4.footprint, j4.drills), ((20, 21), 180, True, "SOCKET", [1.1, 5, 5]))
        self.assertEqual(j4.bare, [5])  # not the plated one, not the slot, not the one with a ring
        self.assertEqual((r1.at, r1.angle, r1.back, r1.footprint, r1.keepouts), ((10, 10), 0, False, "PLAIN", []))
        self.assertEqual((j4.keepouts[0].points, j4.keepouts[0].bans), ([(1, 2), (3, 2), (3, 5)], ["tracks"]))
        self.assertEqual(f.squares, [[21, 22, 31, 32], [0, 0, 1, 2]])
        self.assertEqual(list(f.zones), ["LOGO_RESERVE"])
        self.assertEqual((f.zones["LOGO_RESERVE"].points, f.zones["LOGO_RESERVE"].bans), ([(0, 10), (20, 30)], ["tracks", "copperpour"]))
        self.assertEqual(f.versions, 1)

    def test_measure_hands_the_limits_to_kicad(self):
        """measure() with KiCad replaced: which limits reach panel_check.py and DRC."""
        c = changed("pad-gap", "pad_gap_mm")
        seen = {}

        def run(*cmd, check=True):
            if "-c" in cmd:
                seen["panel"] = json.loads(cmd[-1])
                return 0, 'noise\nPANEL["J4 pin 1 is 0.03 mm from the panel header"]\nnoise'
            out = Path(cmd[-1])
            out.mkdir()
            (out / "geometry.json").write_text('{"layers": ["F", "B"]}')
            return 0, ""

        def drc(board, parity):
            seen["dru"], seen["name"] = board.with_suffix(".kicad_dru").read_text(), board.name
            return ["a finding"]

        with tempfile.TemporaryDirectory() as tmp:
            board = Path(tmp) / "other.kicad_pcb"
            board.write_text(BOARD_TEXT)
            with mock.patch.object(con, "run", run), mock.patch.object(con, "drc", drc):
                f = con.measure(board, c)
            with mock.patch.object(con, "run", lambda *a, **k: (1, "Traceback") if "-c" in a else run(*a)), mock.patch.object(con, "drc", drc):
                self.assertIsNone(con.measure(board, c).panel)
        self.assertEqual((f.panel, f.drc, f.geo), (["J4 pin 1 is 0.03 mm from the panel header"], ["a finding"], {"layers": ["F", "B"]}))
        self.assertEqual(seen["dru"], con.with_limits(DRU, c))
        self.assertEqual(seen["name"], "calclock.kicad_pcb")
        # Every gap is asked for, and every zone comes from the file.
        self.assertEqual(seen["panel"], con.panel_limits(c) | con.REPORT_ALL)
        self.assertEqual({k for k, v in con.REPORT_ALL.items() if v == math.inf}, {"OPENING_GAP", "SHROUD_GAP", "PLUG_GAP", "EDGE_GAP", "STUD_GAP"})
        self.assertEqual({k for k, v in con.REPORT_ALL.items() if v < 0}, {"J4_TOL", "INSERT_TOL", "STUD_TOL", "STUD_LEFT_DOWN", "AT_EDGE_TOL"})


if __name__ == "__main__":
    unittest.main()
