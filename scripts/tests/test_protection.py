# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Protection parts of the power and USB input: nets, approved parts, placement and ground via. Needs no KiCad.

The distance limits and the connector lists (EXTERNAL and INTERNAL) are choices the owner may change.
"""

import copy
import math
import re
import sys
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sexpr import kids, props, sexpr  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
REQUIREMENTS = ROOT / "cost" / "requirements.yaml"

PROTECTED = {
    "VBUS_RAW": {"J1.A4", "J1.A9", "J1.B4", "J1.B9", "U1.5", "C1.1", "F1.1", "TP16.1"},
    "USB_DP_CONN": {"J1.A6", "J1.B6", "U1.3"},
    "USB_DN_CONN": {"J1.A7", "J1.B7", "U1.1"},
    "CC1": {"J1.A5", "R1.1"},
    "CC2": {"J1.B5", "R2.1"},
}
EXTERNAL = {"J1"}
INTERNAL = {"J2", "J4", "J5", "J6"}
PROTECTION_REFS = {"usb-esd": "U1", "tvs": "D1", "input-fuse": "F1"}


def nets(text):
    lines = (line.split(": ", 1) for line in text.splitlines() if ": " in line)
    return {net: set(pins.split(", ")) for net, pins in lines if net != "NC"}


def approved_parts():
    """Reference -> allowed LCSC parts, read from cost/requirements.yaml."""
    data = yaml.safe_load(REQUIREMENTS.read_text())
    out = {}
    for line in data["lines"]:
        ref = PROTECTION_REFS.get(line["id"])
        if ref:
            allowed = {line["part"]}
            allowed.update(s["part"] for s in line.get("substitutes") or [])
            out[ref] = allowed
    return out


def node_net(node):
    found = kids(node, "net")
    if not found:
        return None
    return found[0][-1].removeprefix("/")


def pad_positions(board):
    """Reference -> pin number -> list of (x, y) pad centres on the board."""
    out = {}
    for footprint in kids(board, "footprint"):
        ref = props(footprint).get("Reference")
        at = kids(footprint, "at")[0]
        fx, fy = float(at[1]), float(at[2])
        angle = math.radians(float(at[3]) if len(at) > 3 else 0.0)
        ca, sa = math.cos(angle), math.sin(angle)
        pins = {}
        for pad in kids(footprint, "pad"):
            number = pad[1]
            pat = kids(pad, "at")
            if not number or not pat:
                continue
            px, py = float(pat[0][1]), float(pat[0][2])
            x = fx + px * ca + py * sa
            y = fy - px * sa + py * ca
            pins.setdefault(number, []).append((x, y))
        out[ref] = pins
    return out


def schematic_props(sheets):
    """Reference -> properties of each symbol on the sheets."""
    out = {}
    for sheet in sheets:
        for symbol in kids(sheet, "symbol"):
            p = props(symbol)
            if "Reference" in p:
                out[p["Reference"]] = p
    return out


def netlist_refs(text):
    refs = set()
    for line in text.splitlines():
        if ": " not in line:
            continue
        _, pins = line.split(": ", 1)
        for pin in pins.split(", "):
            if "." in pin:
                refs.add(pin.split(".", 1)[0])
    return refs


def problems(netlist_text, sheets, board, approved=None):
    if approved is None:
        approved = approved_parts()
    out = []
    board_nets = nets(netlist_text)

    for net, expected in PROTECTED.items():
        if board_nets.get(net, set()) != expected:
            out.append(f"{net}: pins differ from the protected input")

    for pin, net in (
        ("F1.2", "+5V"),
        ("D1.1", "+5V"),
        ("D1.2", "GND"),
        ("U1.2", "GND"),
        ("R1.2", "GND"),
        ("R2.2", "GND"),
    ):
        if pin not in board_nets.get(net, set()):
            out.append(f"{pin}: not on {net}")

    refs = netlist_refs(netlist_text)
    for sheet in sheets:
        refs.update(props(s)["Reference"] for s in kids(sheet, "symbol") if "Reference" in props(s))
    refs.update(props(f)["Reference"] for f in kids(board, "footprint") if "Reference" in props(f))

    for ref in sorted(refs):
        if re.fullmatch(r"J\d+", ref) and ref not in EXTERNAL | INTERNAL:
            out.append(f"{ref}: new connector, decide if it is reachable and give it ESD protection")
        if re.fullmatch(r"(K|M|BT)\d+", ref):
            out.append(f"{ref}: coil, motor or battery needs a protection review")

    parts = schematic_props(sheets)
    for ref in ("R1", "R2"):
        if parts.get(ref, {}).get("Value") != "5.1k":
            out.append(f"{ref}: CC resistor must be 5.1k")

    for ref in sorted(PROTECTION_REFS.values()):
        if not approved.get(ref):
            out.append(f"{ref}: no approved parts found in cost/requirements.yaml")
            continue
        lcsc = parts.get(ref, {}).get("LCSC", "")
        if lcsc not in approved[ref]:
            out.append(f"{ref}: {lcsc} is not an approved protection part")

    positions = pad_positions(board)
    for pin, other_ref, other_pin, limit in (
        ("3", "J1", "A6", 5.0),
        ("1", "J1", "A7", 5.0),
        ("5", "J1", "A4", 8.0),
    ):
        here = positions.get("U1", {}).get(pin, [])
        there = positions.get(other_ref, {}).get(other_pin, [])
        d = min((math.dist(a, b) for a in here for b in there), default=math.inf)
        if d > limit:
            out.append(f"U1.{pin}: {d:.2f} mm from J1, limit {limit}")

    u12 = positions.get("U1", {}).get("2", [])
    gnd_vias = []
    for via in kids(board, "via"):
        if node_net(via) != "GND":
            continue
        at = kids(via, "at")[0]
        gnd_vias.append((float(at[1]), float(at[2])))
    if not any(math.dist(centre, via) <= 2.0 for centre in u12 for via in gnd_vias):
        out.append("U1.2: no ground via within 2 mm")

    return out


def with_property(sheets, ref, name, value):
    sheets = copy.deepcopy(sheets)
    for sheet in sheets:
        for symbol in kids(sheet, "symbol"):
            if props(symbol).get("Reference") != ref:
                continue
            for prop in kids(symbol, "property"):
                if prop[1] == name:
                    prop[2] = value
    return sheets


def without_footprint(board, ref):
    board = copy.deepcopy(board)
    board[:] = [
        node
        for node in board
        if not (isinstance(node, list) and node and node[0] == "footprint" and props(node).get("Reference") == ref)
    ]
    return board


def move_pad_to(board, ref, pin, x, y):
    """Move one pad of a footprint so its centre on the board is at (x, y)."""
    board = copy.deepcopy(board)
    for footprint in kids(board, "footprint"):
        if props(footprint).get("Reference") != ref:
            continue
        at = kids(footprint, "at")[0]
        fx, fy = float(at[1]), float(at[2])
        angle = math.radians(float(at[3]) if len(at) > 3 else 0.0)
        ca, sa = math.cos(angle), math.sin(angle)
        dx, dy = x - fx, y - fy
        px = ca * dx - sa * dy
        py = sa * dx + ca * dy
        for pad in kids(footprint, "pad"):
            if pad[1] != pin:
                continue
            pat = kids(pad, "at")
            if not pat:
                continue
            pat[0][1] = str(px)
            pat[0][2] = str(py)
            return board
        raise AssertionError(f"{ref}.{pin} pad not found")
    raise AssertionError(f"{ref} footprint not found")


def with_sheet_symbol(sheets, ref):
    sheets = copy.deepcopy(sheets)
    sheets[0].append(["symbol", ["property", "Reference", ref]])
    return sheets


def with_board_footprint(board, ref):
    board = copy.deepcopy(board)
    board.append(["footprint", ["property", "Reference", ref], ["at", "0", "0"]])
    return board


def with_via(board, net, x, y):
    board = copy.deepcopy(board)
    board.append(["via", ["at", str(x), str(y)], ["net", net]])
    return board


def replace_on_line(text, net, old, new):
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith(net + ": "):
            lines[i] = line.replace(old, new, 1)
    return "\n".join(lines) + "\n"


def edited_net(text, net, *, add=(), remove=()):
    pins = (nets(text)[net] | set(add)) - set(remove)
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith(net + ": "):
            lines[i] = f"{net}: {', '.join(sorted(pins))}"
    return "\n".join(lines) + "\n"


def appended_line(text, line):
    return text.rstrip("\n") + "\n" + line + "\n"


def without_near_gnd_vias(board, ref, pin, radius=2.0):
    board = copy.deepcopy(board)
    centre = pad_positions(board)[ref][pin][0]

    def near_gnd_via(node):
        if not (isinstance(node, list) and node and node[0] == "via"):
            return False
        if node_net(node) != "GND":
            return False
        at = kids(node, "at")[0]
        return math.dist(centre, (float(at[1]), float(at[2]))) <= radius

    board[:] = [node for node in board if not near_gnd_via(node)]
    return board


class ProtectionTests(unittest.TestCase):
    maxDiff = None
    netlist = (ROOT / "netlist-check.txt").read_text()
    sheets = [sexpr(p.read_text()) for p in sorted(ROOT.glob("*.kicad_sch"))]
    board = sexpr((ROOT / "calclock.kicad_pcb").read_text())

    def test_real_files_have_no_problems(self):
        self.assertEqual(problems(self.netlist, self.sheets, self.board), [])

    def test_protected_net_pins(self):
        for net in ("VBUS_RAW", "USB_DP_CONN", "USB_DN_CONN", "CC1", "CC2"):
            for pin in sorted(nets(self.netlist)[net]):
                with self.subTest(net=net, removed=pin):
                    text = edited_net(self.netlist, net, remove=(pin,))
                    self.assertEqual(
                        problems(text, self.sheets, self.board),
                        [f"{net}: pins differ from the protected input"],
                    )
            with self.subTest(net=net, added="R99.1"):
                text = edited_net(self.netlist, net, add=("R99.1",))
                self.assertEqual(
                    problems(text, self.sheets, self.board),
                    [f"{net}: pins differ from the protected input"],
                )

    def test_protection_pins_on_their_rails(self):
        for pin, net in (
            ("F1.2", "+5V"),
            ("D1.1", "+5V"),
            ("D1.2", "GND"),
            ("U1.2", "GND"),
            ("R1.2", "GND"),
            ("R2.2", "GND"),
        ):
            with self.subTest(pin=pin, net=net):
                text = edited_net(self.netlist, net, remove=(pin,))
                self.assertEqual(problems(text, self.sheets, self.board), [f"{pin}: not on {net}"])

    def test_new_connector_in_each_source(self):
        for source in ("netlist", "schematic", "board"):
            for ref in ("J3", "J7"):
                with self.subTest(source=source, ref=ref):
                    text, sheets, board = self.netlist, self.sheets, self.board
                    if source == "netlist":
                        text = appended_line(text, f"NEW: {ref}.1")
                    elif source == "schematic":
                        sheets = with_sheet_symbol(sheets, ref)
                    else:
                        board = with_board_footprint(board, ref)
                    self.assertEqual(
                        problems(text, sheets, board),
                        [f"{ref}: new connector, decide if it is reachable and give it ESD protection"],
                    )

    def test_coil_motor_or_battery(self):
        for ref in ("K1", "M1", "BT1"):
            with self.subTest(ref=ref):
                text = appended_line(self.netlist, f"NEW: {ref}.1")
                self.assertEqual(
                    problems(text, self.sheets, self.board),
                    [f"{ref}: coil, motor or battery needs a protection review"],
                )

    def test_cc_resistor_value(self):
        for ref in ("R1", "R2"):
            with self.subTest(ref=ref):
                sheets = with_property(self.sheets, ref, "Value", "1k")
                self.assertEqual(
                    problems(self.netlist, sheets, self.board),
                    [f"{ref}: CC resistor must be 5.1k"],
                )

    def test_unapproved_protection_part(self):
        for ref in ("U1", "D1", "F1"):
            with self.subTest(ref=ref):
                sheets = with_property(self.sheets, ref, "LCSC", "C999999")
                self.assertEqual(
                    problems(self.netlist, sheets, self.board),
                    [f"{ref}: C999999 is not an approved protection part"],
                )

    def test_missing_approved_entry(self):
        for ref in ("U1", "D1", "F1"):
            with self.subTest(ref=ref):
                approved = approved_parts()
                del approved[ref]
                self.assertEqual(
                    problems(self.netlist, self.sheets, self.board, approved),
                    [f"{ref}: no approved parts found in cost/requirements.yaml"],
                )

    def test_substitute_protection_parts(self):
        for ref, lcsc in (
            ("U1", "C2969755"),
            ("D1", "C151296"),
            ("F1", "C163127"),
            ("F1", "C187596"),
            ("F1", "C2937379"),
        ):
            with self.subTest(ref=ref, lcsc=lcsc):
                sheets = with_property(self.sheets, ref, "LCSC", lcsc)
                self.assertEqual(problems(self.netlist, sheets, self.board), [])

    def test_separate_channels_at_u1_are_not_approved(self):
        """USB runs through U1. These parts do not join pins 1 and 6, or 3 and 4, so USB would be open."""
        for lcsc in ("C465736", "C260431"):
            with self.subTest(lcsc=lcsc):
                sheets = with_property(self.sheets, "U1", "LCSC", lcsc)
                self.assertEqual(
                    problems(self.netlist, sheets, self.board),
                    [f"U1: {lcsc} is not an approved protection part"],
                )

    def test_five_amp_fuse_is_not_approved(self):
        sheets = with_property(self.sheets, "F1", "LCSC", "C136351")
        self.assertEqual(
            problems(self.netlist, sheets, self.board),
            ["F1: C136351 is not an approved protection part"],
        )

    def test_moved_esd_array(self):
        board = self.board
        for pin, j1_pin in (("3", "A6"), ("1", "A7"), ("5", "A4")):
            anchor = pad_positions(board)["J1"][j1_pin][0]
            board = move_pad_to(board, "U1", pin, anchor[0] + 20.0, anchor[1])
        self.assertEqual(
            problems(self.netlist, self.sheets, board),
            [
                "U1.3: 20.00 mm from J1, limit 5.0",
                "U1.1: 20.00 mm from J1, limit 5.0",
                "U1.5: 20.00 mm from J1, limit 8.0",
            ],
        )

    def test_each_distance_limit(self):
        for pin, j1_pin, limit in (("3", "A6", 5.0), ("1", "A7", 5.0), ("5", "A4", 8.0)):
            anchor = pad_positions(self.board)["J1"][j1_pin][0]
            with self.subTest(pin=pin, side="over"):
                board = move_pad_to(self.board, "U1", pin, anchor[0] + limit + 0.1, anchor[1])
                self.assertEqual(
                    problems(self.netlist, self.sheets, board),
                    [f"U1.{pin}: {limit + 0.1:.2f} mm from J1, limit {limit}"],
                )
            with self.subTest(pin=pin, side="under"):
                board = move_pad_to(self.board, "U1", pin, anchor[0] + limit - 0.1, anchor[1])
                self.assertEqual(problems(self.netlist, self.sheets, board), [])

    def test_missing_esd_array_footprint(self):
        board = without_footprint(self.board, "U1")
        self.assertEqual(
            problems(self.netlist, self.sheets, board),
            [
                "U1.3: inf mm from J1, limit 5.0",
                "U1.1: inf mm from J1, limit 5.0",
                "U1.5: inf mm from J1, limit 8.0",
                "U1.2: no ground via within 2 mm",
            ],
        )

    def test_pad_positions_rotation(self):
        for angle, expected in (
            (0, (101, 102)),
            (90, (102, 99)),
            (180, (99, 98)),
            (270, (98, 101)),
        ):
            with self.subTest(angle=angle):
                text = (
                    '(kicad_pcb (footprint "test" (property "Reference" "X1") '
                    f'(at 100 100 {angle}) (pad "1" smd rect (at 1 2))))'
                )
                positions = pad_positions(sexpr(text))["X1"]["1"]
                self.assertEqual(len(positions), 1)
                self.assertAlmostEqual(positions[0][0], expected[0], places=9)
                self.assertAlmostEqual(positions[0][1], expected[1], places=9)

    def test_ground_via(self):
        no_gnd = without_near_gnd_vias(self.board, "U1", "2")
        cx, cy = pad_positions(no_gnd)["U1"]["2"][0]

        with self.subTest(case="another net does not count"):
            board = with_via(no_gnd, "+3V3", cx + 0.5, cy)
            self.assertEqual(
                problems(self.netlist, self.sheets, board),
                ["U1.2: no ground via within 2 mm"],
            )
        with self.subTest(case="GND via at 1.9 mm counts"):
            board = with_via(no_gnd, "GND", cx + 1.9, cy)
            self.assertEqual(problems(self.netlist, self.sheets, board), [])
        with self.subTest(case="GND via at 2.1 mm does not count"):
            board = with_via(no_gnd, "GND", cx + 2.1, cy)
            self.assertEqual(
                problems(self.netlist, self.sheets, board),
                ["U1.2: no ground via within 2 mm"],
            )


if __name__ == "__main__":
    unittest.main()
