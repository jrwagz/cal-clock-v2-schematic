# SPDX-License-Identifier: CERN-OHL-P-2.0
"""The bring-up table in panel-verification.md must match the netlist: right pads, real grounds, no rail or test pad left out."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def nets(text):
    lines = (line.split(": ", 1) for line in text.splitlines() if ": " in line)
    return {net: set(pins.split(", ")) for net, pins in lines if net != "NC"}


def problems(doc, netlist):
    board, listed, out = nets(netlist), set(), []
    section = doc.split("\n## Bring-up\n", 1)[1].split("\n## ", 1)[0]
    for row in re.findall(r"^\| \[.\] \| (.+?) \| (.+?) \| (.+?) \|", section, re.M):
        names, probes, grounds = (cell.split(", ") for cell in row)
        listed |= set(names)
        pin = lambda p: p if "." in p else p + ".1"
        if len(names) != len(probes):
            out.append(f"{names}: {len(probes)} probes")
        out += [f"{n}: {p} is not on it" for n, p in zip(names, probes) if pin(p) not in board.get(n, ())]
        out += [f"{names[0]}: {g} is not ground" for g in grounds if pin(g) not in board["GND"]]
    need = {n for n, pins in board.items() if n[0] == "+" or n == "VBUS_RAW" or any(p.startswith("TP") for p in pins)}
    return out + [f"{n}: no row" for n in sorted(need - {"GND"} - listed)]


class BringUpTests(unittest.TestCase):
    doc = (ROOT / "panel-verification.md").read_text()
    netlist = (ROOT / "netlist-check.txt").read_text()

    def test_table_matches_netlist(self):
        self.assertEqual(problems(self.doc, self.netlist), [])

    def test_finds_mistakes(self):
        for old, new, want in (
            ("| J2.2 |", "| R18.1 |", "+5V_PANEL: R18.1 is not on it"),
            ("| D4.1 |", "| D4.2 |", "+3V3: D4.2 is not ground"),
            ("| EN | TP12 |", "| EN2 | TP12 |", "EN: no row"),
            ("| VBUS_RAW | C1.1 |", "| VBUS | C1.1 |", "VBUS_RAW: no row"),
            ("| R1.1, R2.1 |", "| R1.1 |", "['CC1', 'CC2']: 1 probes"),
        ):
            with self.subTest(want):
                self.assertIn(want, problems(self.doc.replace(old, new), self.netlist))
        self.assertIn("+1V8: no row", problems(self.doc, self.netlist + "\n+1V8: U9.1\n"))


if __name__ == "__main__":
    unittest.main()
