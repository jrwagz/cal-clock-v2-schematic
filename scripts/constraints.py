#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10,<3.15"
# dependencies = ["pyyaml==6.0.3", "shapely==2.1.2"]
# ///
"""Check a board against docs/placement-constraints.yaml, one line for each constraint.

Usage: uv run scripts/constraints.py [BOARD.kicad_pcb]     default: calclock.kicad_pcb

  ok            measured, and inside the limit
  BROKEN        measured, and outside the limit
  by eye        no automatic check: look at the board
  NOT MEASURED  the check could not run

Every limit comes from the constraints file. The project and rule files come from this
repository, whatever board is given. Exits 1 if a hard constraint is BROKEN, 2 if one is
NOT MEASURED or the constraints file has a mistake. Needs KiCad 10.0.9 or later.
"""

import argparse
import hashlib
import json
import math
import re
import shutil
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import yaml
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parent))

from check import KPY, ROOT, SILK_VERSION, drc, run  # noqa: E402
from sexpr import kids, props, sexpr  # noqa: E402

FILE = ROOT / "docs" / "placement-constraints.yaml"
FIELDS = {"id", "rule", "values", "level", "basis", "source", "why", "check", "changed"}
OPTIONAL = {"measure", "question"}
BASES = {"measured", "datasheet", "photo", "assumed", "decision"}
SCREWS = ("H1", "H2", "H3", "H4")
STUD = "H5"  # the hole for the plastic stud of the panel frame
EDGE_PARTS = {"J1": "j1-left-edge", "SW1": "sw1-left-edge", "U3": "u3-top-edge"}
# Pad of the ESP32-S3-WROOM-1 (U3) to GPIO. Espressif's datasheet v1.8, table 3-1; a unit test compares it with the
# symbol in CalClock.kicad_sym. Pads 1, 2, 3, 40 and 41 are power, ground and reset.
U3_GPIO = {
    4: 4, 5: 5, 6: 6, 7: 7, 8: 15, 9: 16, 10: 17, 11: 18, 12: 8, 13: 19, 14: 20, 15: 3,
    16: 46, 17: 9, 18: 10, 19: 11, 20: 12, 21: 13, 22: 14, 23: 21, 24: 47, 25: 48, 26: 45, 27: 0,
    28: 35, 29: 36, 30: 37, 31: 38, 32: 39, 33: 40, 34: 41, 35: 42, 36: 44, 37: 43, 38: 2, 39: 1,
}  # fmt: skip
# With these, panel_check.py reports every distance, not only the bad ones.
REPORT_ALL = dict.fromkeys(("OPENING_GAP", "SHROUD_GAP", "PLUG_GAP", "EDGE_GAP", "STUD_GAP"), math.inf)
REPORT_ALL |= dict.fromkeys(("J4_TOL", "INSERT_TOL", "STUD_TOL", "STUD_LEFT_DOWN", "AT_EDGE_TOL"), -1)
PANEL_RUN = (
    "import json, sys, pcbnew, panel_check as p; vars(p).update(json.loads(sys.argv[2])); "
    "print('PANEL' + json.dumps(p.check((pcbnew.LoadBoard(sys.argv[1]) or sys.exit(f'KiCad cannot load {sys.argv[1]}')))))"
)


# ---- The constraints file


def entries(doc):
    return [e for group in doc["constraints"].values() for e in group]


def mistakes(doc):
    """What is wrong with the file itself. A typo must not switch a constraint off."""
    out = []
    for e in entries(doc):
        name = e.get("id", "an entry without id")
        out += [f"{name}: no {k}" for k in sorted(FIELDS - set(e))]
        out += [f"{name}: unknown field {k}" for k in sorted(set(e) - FIELDS - OPTIONAL)]
        if e.get("level") not in ("hard", "wish"):
            out.append(f"{name}: level must be hard or wish")
        if e.get("basis") not in BASES:
            out.append(f"{name}: basis must be one of {', '.join(sorted(BASES))}")
        if (e.get("check") == "by eye") == (name in CHECKS):
            out.append(f"{name}: 'by eye' and an automatic check in constraints.py exclude each other")
    count = Counter(e.get("id") for e in entries(doc))
    out += [f"{i}: used {n} times" for i, n in count.items() if n > 1]
    return out + [f"{i}: checked by constraints.py but not in the file" for i in CHECKS if i not in count]


def panel_limits(c):
    """The constants of panel_check.py, from the constraints file. c: values by id."""
    screws, stud = c["screw-holes"], c["stud-hole"]
    tolerances = sorted({c[i]["tolerance_mm"] for i in EDGE_PARTS.values()})
    return {
        "J4_PIN1": c["j4-pin-1"]["pin_1"],
        "J4_TOL": c["j4-pin-1"]["tolerance_mm"],
        "INSERTS": {h: screws[h] for h in SCREWS},
        "INSERT_TOL": screws["tolerance_mm"],
        "STUD": {STUD: stud[STUD]},
        "STUD_TOL": stud["tolerance_mm"],
        "STUD_LEFT_DOWN": stud["left_down_mm"],
        "STUD_MM": stud["hole_mm"],
        "STUD_GAP": stud["body_gap_mm"],
        "OPENING": c["tails-in-opening"]["opening_box"],
        "OPENING_GAP": c["tails-in-opening"]["gap_mm"],
        "NO_TAILS": c["tails-in-opening"]["exempt"],
        "SHROUD": c["tails-off-shroud"]["shroud_box"],
        "SHROUD_GAP": c["tails-off-shroud"]["gap_mm"],
        "PLUG_5V": c["edge-off-5v-connector"]["connector_box"],
        "PLUG_GAP": c["edge-off-5v-connector"]["gap_mm"],
        "EDGE_GAP": c["body-to-edge"]["gap_mm"],
        "JLC_EDGE_GAP": c["body-to-edge"]["jlc_gap_mm"],
        "NEAR_EDGE": c["body-to-edge"]["near"],
        "AT_EDGE": {r: [c[i]["side"], c[i]["past_edge_mm"]] for r, i in EDGE_PARTS.items()},
        "AT_EDGE_TOL": tolerances[0] if len(tolerances) == 1 else tolerances,
    }


def with_limits(dru, c):
    """The text of calclock.kicad_dru with the gaps of the constraints file."""
    tall = c["body-gap-tall"]
    for name, gap in (
        ("hand-solder pad gap", c["pad-gap"]["pad_gap_mm"]),
        ("body gap", c["body-gap"]["courtyard_gap_mm"]),
        ("body gap, tall or hot-air parts", tall["courtyard_gap_mm"]),
    ):
        dru, n = re.subn(rf'(\(rule "{name}"(?:(?!\(rule ).)*?\(min )[\d.]+mm', rf"\g<1>{gap}mm", dru, flags=re.S)
        assert n == 1, f"rule {name!r} not found in calclock.kicad_dru"
    refs = " || ".join(f"A.Reference == '{r}'" for r in tall["parts"])
    dru, n = re.subn(r"\(A\.Reference == '[^()]*\)", f"({refs})", dru)
    assert n == 1, "the list of tall parts was not found in calclock.kicad_dru"
    return dru


# ---- The board


def bounds(points):
    xs, ys = zip(*points)
    return [min(xs), min(ys), max(xs), max(ys)]


def panel_xy(node):
    return float(node[1]) - 40, float(node[2]) - 40


def area(z):
    """A keepout: its corners, and what it bans."""
    bans = [k[0] for k in kids(z, "keepout")[0][1:] if k[1] == "not_allowed"]
    return SimpleNamespace(points=[panel_xy(p) for p in kids(kids(kids(z, "polygon")[0], "pts")[0], "xy")], bans=bans)


def read_board(text):
    """Parts, keepouts and silkscreen boxes of a .kicad_pcb file, in panel mm."""
    b = sexpr(text)
    parts = {}
    for f in kids(b, "footprint"):
        at = kids(f, "at")[0]
        drills = [float(d[1]) for p in kids(f, "pad") for d in kids(p, "drill") if d[1] != "oval"]
        parts[props(f)["Reference"]] = SimpleNamespace(
            at=panel_xy(at),
            angle=float(at[3]) if len(at) > 3 else 0.0,
            back=kids(f, "layer")[0][1] == "B.Cu",
            footprint=f[1].split(":")[-1],
            drills=drills,
            # Holes without copper: not plated, and the pad is no bigger than the drill
            bare=[float(kids(p, "drill")[0][1]) for p in kids(f, "pad") if p[2] == "np_thru_hole" and [kids(p, "drill")[0][1]] * 2 == kids(p, "size")[0][1:3]],
            keepouts=[area(z) for z in kids(f, "zone") if kids(z, "keepout")],
        )
    squares = []
    for g in kids(b, "gr_rect") + kids(b, "gr_poly"):
        if kids(g, "layer")[0][1] == "F.SilkS" and kids(g, "fill") and kids(g, "fill")[0][1] in ("yes", "solid"):
            points = kids(kids(g, "pts")[0], "xy") if g[0] == "gr_poly" else kids(g, "start") + kids(g, "end")
            squares.append(bounds([panel_xy(p) for p in points]))
    zones = {kids(z, "name")[0][1]: area(z) for z in kids(b, "zone") if kids(z, "keepout") and kids(z, "name")}
    return SimpleNamespace(parts=parts, squares=squares, zones=zones, versions=len(SILK_VERSION.findall(text)))


def measure(board, c):
    """Everything the checks need to know about the board."""
    f = read_board(board.read_text())
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        copy = tmp / "calclock.kicad_pcb"  # KiCad reads the rules only under this name
        shutil.copy(board, copy)
        for name in ("calclock.kicad_pro", "fp-lib-table"):
            shutil.copy(ROOT / name, tmp)
        shutil.copytree(ROOT / "CalClock.pretty", tmp / "CalClock.pretty")
        (tmp / "calclock.kicad_dru").write_text(with_limits((ROOT / "calclock.kicad_dru").read_text(), c))

        def panel():
            code = f"import sys; sys.path.insert(0, {str(ROOT / 'scripts')!r}); {PANEL_RUN}"
            text = run(KPY, "-c", code, copy, json.dumps(panel_limits(c) | REPORT_ALL), check=False)[1]
            found = re.search(r"^PANEL(.*)$", text, re.M)
            return json.loads(found[1]) if found else None  # None: panel_check.py cannot read this board

        def geometry():
            run(KPY, ROOT / "scripts" / "score" / "geometry.py", copy, tmp / "geometry")
            return json.loads((tmp / "geometry" / "geometry.json").read_text())

        with ThreadPoolExecutor(3) as pool:
            jobs = [pool.submit(job) for job in (panel, geometry, lambda: drc(copy, parity=False))]
            f.panel, f.geo, f.drc = (j.result() for j in jobs)
    return f


# ---- The checks. Each takes the values of its entry and the board, and returns (kept, measured).


def panel(f, pattern):
    """Numbers in the lines of panel_check.py that match, by part. They are rounded to 0.01 mm."""
    if f.panel is None:
        raise ValueError("panel_check.py stopped on this board")
    return {m[1]: float(m[2]) for m in (re.search(pattern, l) for l in f.panel) if m}


def smallest(found, limit):
    name = min(found, key=found.get)
    return found[name] >= limit, f"{found[name]:g} at {name}"


def j4_pin_1(v, f):
    d = panel(f, r"^(J4) pin 1 is ([\d.]+) mm")["J4"]
    return d <= v["tolerance_mm"], f"{d:g} mm off"


def pin(f, name):
    return next(e["at"] for e in f.geo["copper"] if e["name"] == name and e["hole"])


def j4_direction(v, f):
    one, off = pin(f, "J4.1"), []
    for name, want in (("J4.2", v["pin_2_from_pin_1"]), ("J4.15", v["pin_15_from_pin_1"])):
        off.append(math.dist(pin(f, name), (one[0] + want[0], one[1] + want[1])))
    return max(off) <= v["tolerance_mm"], f"pin 2 is {off[0]:.2f} mm off, pin 15 {off[1]:.2f}"


def screw_holes(v, f):
    off = panel(f, r"^(H\d) is ([\d.]+) mm from the panel insert")
    holes = {d for h in off for d in f.parts[h].drills}
    good = set(off) == set(SCREWS) and max(off.values()) <= v["tolerance_mm"] and holes == {v["hole_mm"]}
    return good, ", ".join(f"{h} {d:g} mm off" for h, d in off.items()) + f", holes {sorted(holes)}"


def stud_hole(v, f):
    """Position and bodies from panel_check.py, the hole from the board file, the copper measured here."""
    if STUD not in f.parts:
        return False, f"no {STUD}"
    x, y = (panel(f, rf"^({STUD}): the panel stud is off .*{a} ([-+][\d.]+)")[STUD] for a in "xy")  # stud minus hole, as there
    near = math.hypot(max(x, 0), min(y, 0)) <= v["tolerance_mm"] and max(-x, y) <= v["left_down_mm"]
    bodies = panel(f, r"^(\S+) body is (-?[\d.]+) mm from the stud hole")
    centre, part = Point(f.parts[STUD].at), f.parts[STUD]
    copper = {}
    for e in f.geo["copper"]:
        if e["name"] != STUD + ".":
            for p in e["polys"]:
                name = e["name"] or f"{e['kind']} {e['net'] or 'no net'}"
                copper[name] = min(copper.get(name, math.inf), round(centre.distance(Polygon(p[0], p[1:])) - v["hole_mm"] / 2, 3))
    good_copper, copper_text = smallest(copper, v["copper_gap_mm"])
    good_body, body_text = smallest(bodies, v["body_gap_mm"])
    hole = part.drills == part.bare == [v["hole_mm"]]
    text = f"stud x {x:+g}, y {y:+g} from its middle, hole {part.drills}{'' if hole else ' (wrong size, plated or with a ring)'}, copper {copper_text}, body {body_text}"
    return near and hole and good_copper and good_body, text


def tails_in_opening(v, f):
    return smallest(panel(f, r"^(\S+) at .* inside its opening \((-?[\d.]+)\)"), v["gap_mm"])


def tails_off_shroud(v, f):
    return smallest(panel(f, r"^(\S+) at .* pin tail ([\d.]+) mm from the panel header"), v["gap_mm"])


def off_connector(v, f):
    d = panel(f, r"^(board edge) is ([\d.]+) mm from the panel 5 V")["board edge"]
    return d >= v["gap_mm"], f"{d:g} mm"


def body_to_edge(v, f):
    if bare := [l.split()[0] for l in f.panel or () if "no Fab outline" in l]:
        raise ValueError(f"no Fab outline: {', '.join(bare)}")
    gaps = panel(f, r"^(\S+) body is ([\d.]+) mm from the board edge")
    ok, text = smallest(gaps, v["gap_mm"])
    bad = [f"{r} {d} without a reason" for r, d in sorted(gaps.items()) if d < v["jlc_gap_mm"] and r not in v["near"]]
    bad += sorted({l.split(":")[0] + " end-on" for l in f.panel if "end-on to a board edge" in l})
    return ok and not bad, ", ".join([text, *bad])


def past_edge(ref):
    def check(v, f):
        d = panel(f, rf"^({ref}) is (-?[\d.]+) mm past the {v['side']} board edge")[ref]
        return round(abs(d - v["past_edge_mm"]), 3) <= v["tolerance_mm"], f"{d:g} mm past the {v['side']} edge"

    return check


def inside_case(v, f):
    b = bounds(f.geo["outline"] + [f.geo["module"][:2], f.geo["module"][2:]])
    c = v["inner_box"]
    return b[0] >= c[0] and b[1] >= c[1] and b[2] <= c[2] and b[3] <= c[3], f"board and U3 {b}"


def board_size(v, f):
    b = bounds(f.geo["outline"])
    w, h = b[2] - b[0], b[3] - b[1]
    return w <= v["width_mm"], f"{w:g} wide, {h:g} high"


def straight_edges(v, f):
    sides = [s for o in (f.geo["outline"], *f.geo["holes"]) for s in zip(o, o[1:] + o[:1])]
    bad = sum(min(abs(a[0] - b[0]), abs(a[1] - b[1])) > 0.001 for a, b in sides)
    return not bad, f"{bad} of {len(sides)} edges slanted or curved"


def board_corner(v, f):
    x, y = bounds(f.geo["outline"])[:2]
    good = max(abs(x - v["left_x"]), abs(y - v["top_y"])) <= v["tolerance_mm"]
    return good, f"left x {x:g}, top y {y:g}"


def board_far_corner(v, f):
    x, y = bounds(f.geo["outline"])[2:]
    good = max(abs(x - v["right_x"]), abs(y - v["bottom_y"])) <= v["tolerance_mm"]
    return good, f"right x {x:g}, bottom y {y:g}"


def connector_window(v, f):
    """One window, and it is the whole box: its area says that no corner is missing."""
    holes = f.geo["holes"]
    if len(holes) != 1:
        return False, f"{len(holes)} windows"
    b = bounds(holes[0])
    off = max(abs(p - q) for p, q in zip(b, v["window_box"]))
    full = abs(Polygon(holes[0]).area - (b[2] - b[0]) * (b[3] - b[1])) < 0.01
    return off <= v["tolerance_mm"] and full, f"window {b}" + ("" if full else ", not a rectangle")


def two_layers(v, f):
    n = len(f.geo["layers"])
    return n == v["copper_layers"], f"{n}"


def thickness(v, f):
    return f.geo["thickness"] == v["thickness_mm"], f"{f.geo['thickness']:g}"


def one_sided(v, f):
    back = sorted(r for r, p in f.parts.items() if p.back)
    return back == sorted(v["on_b_cu"]), f"on B.Cu: {', '.join(back) or 'none'}"


def j2_side_entry(v, f):
    return f.parts["J2"].footprint == v["footprint"], f.parts["J2"].footprint


def drc_gap(rule):
    def check(v, f):
        found = [l for l in f.drc if f"(rule '{rule}'" in l]
        gaps = [float(m[1]) for m in (re.search(r"actual (-?[\d.]+)", l) for l in found) if m]
        return not found, f"{len(found)} findings" + (f", smallest gap {min(gaps):g}" if gaps else "")

    return check


def keeps(v, f, z, name=""):
    """Copper is measured here, because DRC does not always say which area a track is in. DRC finds the parts."""
    kinds = {{"tracks": "track", "vias": "via", "pads": "pad", "copperpour": "zone"}.get(b) for b in v["bans"]}
    layers = {l[0] for l in v["layers"]}  # geometry.py writes F, 1, 2, B for the copper layers
    inside = Polygon(z.points).buffer(-0.01)
    found = set()
    for e in f.geo["copper"]:
        if e["kind"] in kinds and ("all" in v["layers"] or e["layer"] in layers):
            if any(inside.intersects(Polygon(p[0], p[1:])) for p in e["polys"]):
                found.add(f"{e['kind']} {e['name'] or e['net']}")
    for l in f.drc:
        # A finding without an area name counts for every area: better blamed twice than missed.
        if m := re.search(r"Items not allowed( \(keepout area '(.*?)'\))? \| Footprint (\S+)", l):
            if m[2] in (None, name):
                found.add(f"part {m[3]}")
    lost = sorted(set(v["bans"]) - set(z.bans))
    text = f"inside: {', '.join(sorted(found)) or 'nothing'}" + (f"; no longer bans {', '.join(lost)}" if lost else "")
    return not found and not lost, text


def keepout(name):
    return lambda v, f: keeps(v, f, f.zones[name], name)


def antenna_keepout(v, f):
    u3 = f.parts["U3"]
    a = math.radians(u3.angle)
    turned = []
    for x, y in u3.keepouts[0].points:
        x, y = x - u3.at[0], y - u3.at[1]
        turned.append((x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)))
    moved = max(abs(p - q) for p, q in zip(bounds(turned), v["box_from_u3"])) > v["tolerance_mm"]
    good, text = keeps(v, f, u3.keepouts[0])
    return good and not moved, text + (", and the box has changed" if moved else "")


def screw_keepout(v, f):
    gaps = {}
    for h in SCREWS:
        if h not in f.parts:  # screw_holes says so
            continue
        at = Point(f.parts[h].at)
        for e in f.geo["copper"]:
            if e["net"] != "GND" and e["name"] != h + ".":
                for p in e["polys"]:
                    name = f"{h} ({e['net'] or 'no net'})"
                    gaps[name] = min(gaps.get(name, math.inf), round(at.distance(Polygon(p[0], p[1:])), 2))
    return smallest(gaps, v["radius_mm"])


def serial_corner(v, f):
    b = bounds(f.zones["SERIAL_RESERVE"].points)
    off = max(abs(p - q) for p, q in zip(b, v["box"]))
    names = sorted(n["ref"] for n in f.geo["names"] if box(*n["text"]).intersects(box(*b)))
    return off <= v["tolerance_mm"] and not names, f"box {show([round(p, 3) for p in b])}" + (f", with the names {', '.join(names)} in it" if names else "")


def logo_corner(v, f):
    b = bounds(f.zones["LOGO_RESERVE"].points)
    return max(abs(p - q) for p, q in zip(b, v["box"])) <= v["tolerance_mm"], f"box {show([round(p, 3) for p in b])}"


def area_size(name):
    def check(v, f):
        b = bounds(f.zones[name].points)
        size = b[2] - b[0], b[3] - b[1]
        wrong = max(abs(p - q) for p, q in zip(sorted(size), sorted(v["size_mm"]))) > v["tolerance_mm"]
        off = not Polygon(f.geo["outline"], f.geo["holes"]).buffer(0.001).covers(box(*b))
        return not wrong and not off, f"{size[0]:.2f} x {size[1]:.2f} at ({b[0]:.2f}, {b[1]:.2f})" + (", not completely on the board" if off else "")

    return check


def logo_orientation(v, f):
    b = bounds(f.zones["LOGO_RESERVE"].points)
    side = "horizontal" if b[2] - b[0] > b[3] - b[1] else "vertical"
    return side == v["long_side"], f"long side {side}"


def serial_square(v, f):
    zone = box(*bounds(f.zones["SERIAL_RESERVE"].points)).buffer(0.001)
    inside = [b for b in f.squares if zone.covers(box(*b))]
    good = [b for b in inside if max(abs(b[i + 2] - b[i] - v["side_mm"]) for i in (0, 1)) <= v["tolerance_mm"]]
    return len(good) == 1, f"{len(good)} of {v['side_mm']} mm"


def pads_per_net(f):
    pads = {(e["name"], e["net"]) for e in f.geo["copper"] if e["kind"] == "pad" and e["name"].startswith("TP")}
    return Counter(net for _, net in pads)


def test_pads(v, f):
    have = pads_per_net(f)
    return all(have[n] >= k for n, k in v["pads_per_net"].items()), ", ".join(f"{n} {have[n]}" for n in v["pads_per_net"])


def probe_off_5v(v, f):
    """From each test pad to the nearest 5 V pad that a tip on the same side can touch. A pin through the board counts on both."""
    pads = [(e, unary_union([Polygon(p[0], p[1:]) for p in e["polys"]])) for e in f.geo["copper"] if e["kind"] == "pad"]
    live = [(e, s) for e, s in pads if e["net"] in v["nets_5v"]]
    if gone := sorted(set(v["nets_5v"]) - {e["net"] for e, _ in live}):
        raise ValueError(f"no pad on {', '.join(gone)}")  # renamed? Then its pads would not count
    gaps = {}
    for e, s in pads:
        if e["name"].startswith("TP") and e["net"] not in v["nets_5v"] + v["exempt"]:
            near = [(round(s.distance(t), 3), o["name"]) for o, t in live if o["hole"] or o["layer"] == e["layer"]]
            gap, name = min(near, default=(math.inf, "nothing"))
            gaps[f"{e['name'].split('.')[0]} (to {name})"] = gap
    good, text = smallest(gaps, v["gap_mm"])
    low = sorted((g, n) for n, g in gaps.items() if g < v["gap_mm"])
    return good, text if good else ", ".join(f"{g:g} at {n}" for g, n in low)


def fiducials(v, f):
    marks = sorted(r for r, p in f.parts.items() if p.footprint == v["footprint"] and not p.back)
    if len(marks) != v["count"]:
        return False, f"{len(marks)} marks on the front, need {v['count']}"
    tol = 0.001
    faults = []
    outline = Polygon(f.geo["outline"])
    holes = [Polygon(h) for h in f.geo["holes"]]
    for ref in marks:
        centre = Point(f.parts[ref].at)
        gaps = [
            centre.distance(Polygon(p[0], p[1:]))
            for e in f.geo["copper"]
            if e["layer"] == "F" and e["name"] != ref + "."
            for p in e["polys"]
        ]
        nearest = min(gaps, default=math.inf)
        if nearest < v["clear_mm"] / 2 - tol:
            faults.append(f"copper {nearest:.2f} mm from {ref}")
        if not (outline.covers(centre) and not any(h.contains(centre) for h in holes)):
            faults.append(f"{ref} outside the board")
        else:
            edge = min([centre.distance(outline.exterior), *(centre.distance(h) for h in holes)])
            if edge < v["edge_mm"] - tol:
                faults.append(f"{ref} {edge:.2f} mm from an edge")
    xs = [f.parts[r].at[0] for r in marks]
    ys = [f.parts[r].at[1] for r in marks]
    b = bounds(f.geo["outline"])
    w = (max(xs) - min(xs)) / (b[2] - b[0]) * 100
    h = (max(ys) - min(ys)) / (b[3] - b[1]) * 100
    if w < v["spread_pct"] - tol or h < v["spread_pct"] - tol:
        faults.append(f"spread {w:.0f} x {h:.0f} %")
    far = max(
        ((a, c) for i, a in enumerate(marks) for c in marks[i + 1 :]),
        key=lambda pair: math.dist(f.parts[pair[0]].at, f.parts[pair[1]].at),
    )
    rest = next(r for r in marks if r not in far)
    p1, p2 = (f.parts[r].at for r in far)
    x0, y0 = f.parts[rest].at
    (x1, y1), (x2, y2) = p1, p2
    length = math.dist(p1, p2)
    off = abs((x2 - x1) * (y1 - y0) - (x1 - x0) * (y2 - y1)) / length if length else 0.0
    if off < v["off_line_mm"] - tol:
        faults.append(f"{off:.1f} mm off one line")
    if faults:
        return False, ", ".join(faults)
    return True, f"{', '.join(marks)}, spread {w:.0f} x {h:.0f} %, {off:.1f} mm off one line"


def one_3v3_pad(v, f):
    n = pads_per_net(f)[v["net"]]
    return n == v["pads"], f"{n}"


def no_clock_pad(v, f):
    n = sum(pads_per_net(f)[net] for net in v["nets"])
    return n == 0, f"{n}"


def version_text(v, f):
    return f.versions == v["lines"], f"{f.versions}"


def leds_off_sensor(v, f):
    return smallest({r: round(math.dist(f.parts[r].at, f.parts["U8"].at), 1) for r in v["parts"]}, v["distance_mm"])


def part_turns(v, f):
    bad = sorted(r for r, p in f.parts.items() if p.angle % v["step_deg"])
    return not bad, "all" if not bad else f"not {', '.join(bad)}"


def gpio_map(v, f):
    pads = {e["name"]: e["net"] for e in f.geo["copper"] if e["kind"] == "pad"}
    nets = {gpio: pads[f"U3.{pad}"] for pad, gpio in U3_GPIO.items()}
    on = lambda net: sorted(g for g, n in nets.items() if n == net)
    wrong = [f"{net} on {on(net)}" for net, gpio in v["fixed"].items() if on(net) != [gpio]]
    wrong += [f"{net} on {on(net)}" for net in v["adc1"] if not on(net) or set(on(net)) - set(v["adc1_gpios"])]
    wrong += [
        f"{net} on {on(net)}"
        for net, gpios in v["never"].items()
        if not on(net) or set(on(net)) & set(gpios)
    ]
    # KiCad names the net of a pin without a connection "unconnected-(...)".
    wrong += [f"{nets[g]} on [{g}]" for g in v["unused"] if nets.get(g) and not nets[g].startswith("unconnected-")]
    module_pad = {gpio: f"U3.{pad}" for pad, gpio in U3_GPIO.items()}
    for gpio, pin in v["header"].items():
        net = f"GPIO{gpio}"
        expected = {module_pad[gpio], f"J6.{pin}"}
        actual = {pad for pad, name in pads.items() if name == net}
        if actual != expected:
            wrong.append(f"{net} on {sorted(actual)}, expected {sorted(expected)}")
    adc = ", ".join(f"{net} on {on(net)}" for net in v["adc1"])
    return not wrong, f"wrong: {', '.join(wrong)}" if wrong else f"fixed, header and unused pins right, {adc}"


def production_pin_map(v, f):
    by_net = {}
    u3_nets = set()
    for e in f.geo["copper"]:
        if e["kind"] != "pad":
            continue
        net = e.get("net") or ""
        if not net or net.startswith("unconnected-"):
            continue
        ref = e["name"].split(".", 1)[0]
        by_net.setdefault(net, set()).add(ref)
        if ref == "U3":
            u3_nets.add(net)
    proto, signals = set(v["parts"]), set(v["signals"])
    wrong = []
    for net in sorted(u3_nets):
        others = by_net[net] - {"U3"}
        if net in signals:
            stay = sorted(others - proto)
            if stay:
                wrong.append(f"{net} also on {', '.join(stay)}")
        elif others and others <= proto:
            wrong.append(f"{net} only on {', '.join(sorted(others))}, not under signals")
    if wrong:
        return False, f"wrong: {', '.join(wrong)}"
    served = sorted(signals & u3_nets)
    return True, f"{', '.join(served)} serve only prototype parts" if served else "no prototype signal"


CHECKS = {
    "j4-pin-1": j4_pin_1,
    "j4-direction": j4_direction,
    "screw-holes": screw_holes,
    "stud-hole": stud_hole,
    "tails-in-opening": tails_in_opening,
    "tails-off-shroud": tails_off_shroud,
    "edge-off-5v-connector": off_connector,
    "edge-off-5v-margin": off_connector,
    "inside-case": inside_case,
    "two-layers": two_layers,
    "board-thickness": thickness,
    "board-max-size": board_size,
    "straight-edges": straight_edges,
    "board-corner": board_corner,
    "board-far-corner": board_far_corner,
    "connector-window": connector_window,
    "j1-left-edge": past_edge("J1"),
    "sw1-left-edge": past_edge("SW1"),
    "u3-top-edge": past_edge("U3"),
    "antenna-keepout": antenna_keepout,
    "one-sided": one_sided,
    "j2-side-entry": j2_side_entry,
    "pad-gap": drc_gap("hand-solder pad gap"),
    "body-gap": drc_gap("body gap"),
    "body-gap-tall": drc_gap("body gap, tall or hot-air parts"),
    "body-to-edge": body_to_edge,
    "screw-keepout": screw_keepout,
    "logo-size": area_size("LOGO_RESERVE"),
    "logo-corner": logo_corner,
    "logo-orientation": logo_orientation,
    "logo-clear": keepout("LOGO_RESERVE"),
    "serial-size": area_size("SERIAL_RESERVE"),
    "serial-square": serial_square,
    "serial-clear": keepout("SERIAL_RESERVE"),
    "serial-corner": serial_corner,
    "test-pads": test_pads,
    "probe-off-5v": probe_off_5v,
    "fiducials": fiducials,
    "one-3v3-pad": one_3v3_pad,
    "no-clock-pad": no_clock_pad,
    "version-text": version_text,
    "leds-off-sensor": leds_off_sensor,
    "part-turns": part_turns,
    "gpio-map": gpio_map,
    "production-pin-map": production_pin_map,
}


# ---- The report


def show(v):
    if isinstance(v, dict):
        return ", ".join(f"{k} {show(x)}" for k, x in v.items())
    return f"[{', '.join(map(show, v))}]" if isinstance(v, list) else str(v)


def judge(doc, f):
    """(entry, result, measured) for each constraint."""
    rows = []
    for e in entries(doc):
        if e["id"] not in CHECKS:
            rows.append((e, "by eye", "-"))
            continue
        try:
            kept, text = CHECKS[e["id"]](e["values"], f)
            result = "ok" if kept else "BROKEN"
        except (KeyError, ValueError, IndexError, StopIteration, TypeError) as err:  # for example, the part is missing
            result, text = "NOT MEASURED", f"{type(err).__name__}: {err}"
        rows.append((e, result, text))
    return rows


def exit_code(rows):
    hard = {result for e, result, _ in rows if e["level"] == "hard"}
    return 1 if "BROKEN" in hard else 2 if "NOT MEASURED" in hard else 0


def report(rows, digest):
    out = [f"{r:12}  {e['level']}  {e['id']:21}  {text}  | limit: {show(e['values'])}" for e, r, text in rows]
    count = Counter((e["level"], r) for e, r, _ in rows)
    out.append("")
    for level in ("hard", "wish"):
        out.append(f"{level}: " + ", ".join(f"{n} {r}" for (l, r), n in sorted(count.items()) if l == level))
    return "\n".join(out + [f"constraints file: {digest}"])


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("board", nargs="?", type=Path, default=ROOT / "calclock.kicad_pcb")
    board = a.parse_args().board
    raw = FILE.read_bytes()
    doc = yaml.safe_load(raw)
    if wrong := mistakes(doc):
        print(f"{FILE.name} has mistakes:\n  " + "\n  ".join(wrong), file=sys.stderr)
        return 2
    try:
        found = measure(board, {e["id"]: e["values"] for e in entries(doc)})
    except (SystemExit, OSError) as err:  # check.run() stops with SystemExit, which would look like exit code 1
        print(f"Cannot measure {board}:\n{err}", file=sys.stderr)
        return 2
    rows = judge(doc, found)
    print(report(rows, hashlib.sha256(raw).hexdigest()[:12]))
    return exit_code(rows)


if __name__ == "__main__":
    sys.exit(main())
