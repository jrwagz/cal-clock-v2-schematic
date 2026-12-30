# SPDX-License-Identifier: CERN-OHL-P-2.0
"""docs/enclosure-requirements.md and its drawing must match the board and the constraints, and use each ID once."""

import re
import sys
import unittest
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from constraints import bounds, entries, panel_xy, read_board  # noqa: E402
from sexpr import kids, sexpr  # noqa: E402

NUMBER = r"-?\d+(?:\.\d+)?"


def loops(text):
    """The closed lines on Edge.Cuts as boxes in panel mm, the board's outline first."""
    lines = [[panel_xy(kids(g, end)[0]) for end in ("start", "end")] for g in kids(sexpr(text), "gr_line") if kids(g, "layer")[0][1] == "Edge.Cuts"]
    boxes = []
    while lines:
        loop = lines.pop()
        while near := [n for n in lines if set(n) & set(loop)]:
            loop += near[0]
            lines.remove(near[0])
        boxes.append(bounds(loop))
    return sorted(boxes)


def problems(doc, svg, pcb, limits):
    out, parts = [], read_board(pcb).parts
    outline, window = loops(pcb)
    values = {e["id"]: e.get("values", {}) for e in entries(limits)} | {"board": {"outline": outline, "window": window}}

    def compare(name, found, want):
        want = want if isinstance(want, (list, tuple)) else [want]
        if len(found) != len(want) or any(abs(float(a) - b) > 0.011 for a, b in zip(found, want)):
            out.append(f"{name}: {', '.join(map(str, found))} here, {', '.join(f'{w:g}' for w in want)} there")

    # Positions of the parts, in the document and in the drawing
    rows = re.findall(rf"^\| ([A-Z]+\d+) \| ({NUMBER}) \| ({NUMBER}) \| ({NUMBER}) \|", doc, re.M)
    drawn = re.findall(rf'<circle id="(\w+)" cx="({NUMBER})" cy="({NUMBER})"', svg)
    for ref, *xy in [r[:3] for r in rows] + drawn:
        compare(ref, xy, parts[ref].at) if ref in parts else out.append(f"{ref}: not on the board")
    out += [f"{ref}: not in both table and drawing" for ref in {r[0] for r in rows} ^ {d[0] for d in drawn} ^ {"U3"}]
    compare("C2 height", [r[3] for r in rows if r[0] == "C2"], float(parts["C2"].footprint.split("x")[-1]))

    # Values shared with the constraints
    shared = re.findall(r"^\| [^|]+ \| ([^|]+) \| `([^`|]+)` \|$", doc, re.M)
    out += [] if shared else ["no shared values"]
    for numbers, key in shared:
        want = values
        for step in key.split(".", 2):
            want = want.get(step, {})
        compare(key, numbers.split(", "), want) if want != {} else out.append(f"{key}: not in the constraints")

    case = [n.split(", ") for n, key in shared if key == "inside-case.outer_size_mm"]
    compare("case depth", [c[-1] for c in case], values["part-height"]["case_depth_mm"])

    # Boxes of the drawing
    width, height, _ = values["inside-case"]["outer_size_mm"]
    wall, inner = values["inside-case"]["wall_mm"], values["inside-case"]["inner_box"]
    plug, (x, y) = values["j2-plug-room"]["plug_box_from_pin_1"], parts["J2"].at
    (sx, sy), (sw, sh) = values["sensor-window"]["today"], values["sensor-window"]["size_mm"]
    left, top = inner[0] - wall, inner[1] - wall
    ux, u3_top = parts["U3"].at[0], outline[1] - values["u3-top-edge"]["past_edge_mm"]
    boxes = {
        "case": [left, top, left + width, top + height],
        "inside": inner,
        "frame-opening": values["tails-in-opening"]["opening_box"],
        "board": outline,
        "window": window,
        "u3-body": [ux - 9, u3_top, ux + 9, u3_top + 25.5],
        "j2-plug": [x + plug[0], y + plug[1], x + plug[2], y + plug[3]],
        "sensor-window": [sx - sw / 2, sy - sh / 2, sx + sw / 2, sy + sh / 2],
    }
    for name, want in boxes.items():
        found = re.search(rf'<rect id="{name}" x="({NUMBER})" y="({NUMBER})" width="({NUMBER})" height="({NUMBER})"', svg)
        a, b, w, h = map(float, found.groups())
        compare(f"drawing, {name}", [a, b, round(a + w, 3), round(b + h, 3)], want)

    # IDs. Dropped ones count as used.
    ids = Counter(re.findall(r"^\| (ENC-[A-Z]+-\d+) \|", doc, re.M) + re.findall(r"ENC-[A-Z]+-\d+", doc.split("\nDropped IDs", 1)[1]))
    out += [f"{i}: used {n} times" for i, n in ids.items() if n > 1]
    return out + [f"{i}: not defined" for i in sorted(set(re.findall(r"ENC-[A-Z]+-\d+", doc)) - set(ids))]


class EnclosureTests(unittest.TestCase):
    doc = (ROOT / "docs/enclosure-requirements.md").read_text()
    svg = (ROOT / "docs/enclosure.svg").read_text()
    pcb = (ROOT / "calclock.kicad_pcb").read_text()
    limits = (ROOT / "docs/placement-constraints.yaml").read_text()

    def found(self, **new):
        f = {k: new.get(k, getattr(self, k)) for k in ("doc", "svg", "pcb", "limits")}
        self.assertTrue(not new or any(v != getattr(self, k) for k, v in new.items()), "the mistake was not made")
        return problems(f["doc"], f["svg"], f["pcb"], yaml.safe_load(f["limits"]))

    def test_document_matches_board_and_constraints(self):
        self.assertEqual(self.found(), [])

    def test_finds_a_moved_part(self):
        at = re.search(r'\(footprint "[^"]*SKRTLA.*?(\(at [^)]*\))', self.pcb, re.S)
        moved = self.pcb[: at.start(1)] + "(at 38 60)" + self.pcb[at.end(1) :]
        self.assertEqual(self.found(pcb=moved), ["SW1: -2.0, 19.0 here, -2, 20 there", "SW1: -2, 19 here, -2, 20 there"])

    def test_finds_a_changed_case(self):
        new = self.limits.replace("outer_size_mm: [176, 96, 43]", "outer_size_mm: [176, 101, 43]")
        self.assertEqual(
            self.found(limits=new),
            ["inside-case.outer_size_mm: 176, 96, 43 here, 176, 101, 43 there", "drawing, case: -8.0, -8.0, 168.0, 88.0 here, -8, -8, 168, 93 there"],
        )

    def test_finds_a_changed_depth(self):
        self.assertEqual(self.found(limits=self.limits.replace("case_depth_mm: 43", "case_depth_mm: 44")), ["case depth: 43 here, 44 there"])

    def test_finds_wrong_ids(self):
        self.assertEqual(self.found(doc=self.doc.replace("| ENC-HEAT-2 |", "| ENC-HEAT-3 |")), ["ENC-HEAT-3: used 2 times"])
        self.assertEqual(self.found(doc=self.doc.replace("none yet.", "ENC-HEAT-3.")), ["ENC-HEAT-3: used 2 times"])
        self.assertEqual(self.found(doc=self.doc.replace("\n| ENC-Q-6 |", "\n| ENC-Q-99 |")), ["ENC-Q-6: not defined"])


if __name__ == "__main__":
    unittest.main()
