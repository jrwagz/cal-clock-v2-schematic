# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Programming access. No KiCad needed: check.py proves that netlist-check.txt matches the board.

The BOOT and RESET holes for the case, as written in the documents, must be over the buttons. And the panel must stay
dark while no firmware runs, so OE (low = lit) must not be on a GPIO that is low then.
"""

import re
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from constraints import U3_GPIO  # noqa: E402
from sexpr import kids, props, sexpr  # noqa: E402

PANEL = 40  # the panel's corner on the KiCad sheet, mm
TOLERANCE = 0.1  # mm; the documents round to 0.05
HOLES = (("BOOT", "SW2"), ("RESET", "SW3"))
PLACES = (
    ("panel-verification.md", r"hole for {0}, centred on {1} \| \(([\d.]+), ([\d.]+)\)"),
    ("layout-notes.md", r"over {0} \({1}\), centred at\s+\*\*\(([\d.]+), ([\d.]+)\)"),
)
# GPIOs that the chip pulls low without firmware. R5 (10 kohm) cannot hold OE high against them.
LOW = {
    **dict.fromkeys((38, 39), "in USB download mode"),  # ESP32-S3 reference manual v1.8, table 33.4-2: VMO, and VPO on MTCK
    **dict.fromkeys(range(1, 21), "for 60 us at power-up"),  # datasheet v2.2, table 2-2
}


def oe_low(netlist):
    """Why the panel can light without firmware, or nothing. netlist: text of netlist-check.txt."""
    pads = re.findall(r"\bU3\.(\d+)", re.search(r"(?m)^HUB_OE_MCU: (.*)", netlist)[1])
    return [f"OE is on GPIO{U3_GPIO[int(p)]}, low {LOW[U3_GPIO[int(p)]]}" for p in pads if U3_GPIO[int(p)] in LOW] if pads else ["OE is not on U3"]


def problems(at, docs):
    """at: {reference: (x, y)} on the panel. docs: {file: text}."""
    out = []
    for file, pattern in PLACES:
        for name, ref in HOLES:
            hole = re.search(pattern.format(name, ref), docs[file])
            if not hole:
                out.append(f"{file}: no hole for {name}")
            elif any(abs(float(doc) - real) > TOLERANCE for doc, real in zip(hole.groups(), at[ref])):
                out.append(f"{file}: the hole for {name} is not over {ref}")
    return out


class HoleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        board = sexpr((ROOT / "calclock.kicad_pcb").read_text())
        cls.at = {props(f)["Reference"]: [float(v) - PANEL for v in kids(f, "at")[0][1:3]] for f in kids(board, "footprint")}
        cls.docs = {file: (ROOT / file).read_text() for file, _ in PLACES}

    def test_holes_are_over_the_buttons(self):
        self.assertEqual(problems(self.at, self.docs), [])

    def test_finds_mistakes(self):
        for name, ref in HOLES:
            for axis in (0, 1):
                moved = {**self.at, ref: [v + 0.2 * (i == axis) for i, v in enumerate(self.at[ref])]}
                self.assertEqual(problems(moved, self.docs), [f"{file}: the hole for {name} is not over {ref}" for file, _ in PLACES])
        self.assertEqual(len(problems(self.at, dict.fromkeys(self.docs, ""))), 4)


class OutputEnableTests(unittest.TestCase):
    netlist = (ROOT / "netlist-check.txt").read_text()

    def test_panel_stays_dark_without_firmware(self):
        self.assertEqual(oe_low(self.netlist), [])

    def test_finds_mistakes(self):
        for pad, want in ((32, "OE is on GPIO39, low in USB download mode"), (38, "OE is on GPIO2, low for 60 us at power-up")):
            self.assertEqual(oe_low(re.sub(r"(?m)^(HUB_OE_MCU: .*?)U3\.\d+", rf"\g<1>U3.{pad}", self.netlist)), [want])
        self.assertEqual(oe_low("HUB_OE_MCU: TP4.1, U5.3"), ["OE is not on U3"])

    def test_constraints_never_list_matches_low(self):
        doc = yaml.safe_load((ROOT / "docs" / "placement-constraints.yaml").read_text())
        entry = next(e for group in doc["constraints"].values() for e in group if e["id"] == "gpio-map")
        self.assertEqual(sorted(entry["values"]["never"]["HUB_OE_MCU"]), sorted(LOW))


if __name__ == "__main__":
    unittest.main()
