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
    "VBUS_RAW": {"J1.A4", "J1.A9", "J1.B4", "J1.B9", "U1.5", "C1.1", "F1.1"},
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

    for ref in sorted(approved):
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


def moved_footprint(board, ref, dx, dy=0.0):
    board = copy.deepcopy(board)
    for footprint in kids(board, "footprint"):
        if props(footprint).get("Reference") != ref:
            continue
        at = kids(footprint, "at")[0]
        at[1] = str(float(at[1]) + dx)
        at[2] = str(float(at[2]) + dy)
    return board


def replace_on_line(text, net, old, new):
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith(net + ": "):
            lines[i] = line.replace(old, new, 1)
    return "\n".join(lines) + "\n"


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
    netlist = (ROOT / "netlist-check.txt").read_text()
    sheets = [sexpr(p.read_text()) for p in sorted(ROOT.glob("*.kicad_sch"))]
    board = sexpr((ROOT / "calclock.kicad_pcb").read_text())

    def test_real_files_have_no_problems(self):
        self.assertEqual(problems(self.netlist, self.sheets, self.board), [])

    def assertProblem(self, wanted, found):
        self.assertTrue(any(wanted in problem for problem in found), found)

    def test_removed_vbus_pin(self):
        text = replace_on_line(self.netlist, "VBUS_RAW", "U1.5, ", "")
        self.assertProblem("VBUS_RAW", problems(text, self.sheets, self.board))

    def test_tvs_not_on_5v(self):
        text = replace_on_line(self.netlist, "+5V", ", D1.1", "")
        self.assertProblem("D1.1: not on +5V", problems(text, self.sheets, self.board))

    def test_new_connector(self):
        self.assertProblem("J7: new connector", problems(self.netlist + "\nX: J7.1\n", self.sheets, self.board))

    def test_coil_motor_or_battery(self):
        self.assertProblem("K1: coil", problems(self.netlist + "\nY: K1.1\n", self.sheets, self.board))

    def test_cc_resistor_value(self):
        sheets = with_property(self.sheets, "R1", "Value", "1k")
        self.assertProblem("R1: CC resistor", problems(self.netlist, sheets, self.board))

    def test_unapproved_protection_part(self):
        sheets = with_property(self.sheets, "F1", "LCSC", "C136351")
        self.assertProblem("F1: C136351", problems(self.netlist, sheets, self.board))

    def test_moved_esd_array(self):
        board = moved_footprint(self.board, "U1", 10.0)
        self.assertProblem("U1.3:", problems(self.netlist, self.sheets, board))

    def test_missing_ground_via(self):
        board = without_near_gnd_vias(self.board, "U1", "2")
        self.assertProblem("no ground via", problems(self.netlist, self.sheets, board))


if __name__ == "__main__":
    unittest.main()
