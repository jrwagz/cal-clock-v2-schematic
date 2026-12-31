# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Which parts are fitted: BOM.md, the schematic and the board must agree. Needs no KiCad.

bom.csv comes from BOM.md and the placement file from the board's DNP flag. fab_outputs.py compares them too,
but it runs only for a release.
"""

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import release  # noqa: E402
from fab_outputs import BY_HAND, POLARISED, ROOT, bom_md  # noqa: E402
from sexpr import kids, props, sexpr  # noqa: E402

BOM = (ROOT / "BOM.md").read_text()
SHEETS = [sexpr(p.read_text()) for p in sorted(ROOT.glob("*.kicad_sch"))]
BOARD = sexpr((ROOT / "calclock.kicad_pcb").read_text())


def bom_parts(text):
    """(fitted, not fitted) references."""
    rows = re.findall(r"^\| 0 \(DNP\) \| ([^|]+) \|", text, re.M)
    return set(bom_md(text)), {r.strip() for row in rows for r in row.split(",")}


def drawn_parts(nodes, dnp):
    """The same for symbols or footprints. Include the unpriced J6 footprint alongside parts with an LCSC number."""
    out = set(), set()
    for n in nodes:
        p = props(n)
        if p.get("Reference") == "J6" or re.fullmatch(r"C\d+", p.get("LCSC", "")):
            out[dnp(n)].add(p["Reference"])
    return out


def schematic_parts(sheets):
    return drawn_parts([s for sheet in sheets for s in kids(sheet, "symbol")], lambda s: kids(s, "dnp")[0][1] == "yes")


def board_parts(board):
    return drawn_parts(kids(board, "footprint"), lambda f: any("dnp" in a for a in kids(f, "attr")))


def missing_in_ranges(text, parts):
    """The parts of ranges like TP15-TP17 that are not on the board. A line of a change log, which starts with its date, may name old parts."""
    out = []
    for line in text.splitlines():
        if not re.match(r"[|\s*-]*[A-Z][a-z]{2} \d+, \d{4}", line):
            for kind, a, b in re.findall(r"\b([A-Z]{1,3})(\d+)[-–]\1(\d+)\b", line):
                out += [f"{kind}{n}" for n in range(int(a), int(b) + 1) if f"{kind}{n}" not in parts]
    return out


class FittedParts(unittest.TestCase):
    maxDiff = None

    def test_bom_schematic_and_board_agree(self):
        self.assertEqual(schematic_parts(SHEETS), bom_parts(BOM), "schematic against BOM.md: (fitted, DNP)")
        self.assertEqual(board_parts(BOARD), bom_parts(BOM), "board against BOM.md: (fitted, DNP)")

    def test_a_flipped_part_moves_to_the_other_list(self):
        fitted, dnp = bom_parts(BOM)
        self.assertIn("R17", fitted)  # without it the panel has no clock
        flipped = fitted - {"R17"}, dnp | {"R17"}
        text = "\n".join(p.read_text() for p in sorted(ROOT.glob("*.kicad_sch")))
        block = next(b for b in re.findall(r"\n\t\(symbol\n.*?\n\t\)", text, re.S) if '"Reference" "R17"' in b)
        sheet = sexpr(f"(x {text.replace(block, block.replace('(dnp no)', '(dnp yes)'))})")
        self.assertEqual(schematic_parts(kids(sheet, "kicad_sch")), flipped)

        text = (ROOT / "calclock.kicad_pcb").read_text()
        block = next(b for b in re.findall(r"\n\t\(footprint .*?\n\t\)", text, re.S) if '"Reference" "R17"' in b)
        self.assertEqual(board_parts(sexpr(text.replace(block, block.replace("(attr smd", "(attr smd dnp")))), flipped)

        row = next(l for l in BOM.splitlines() if re.match(r"\| \d+ \| R17 \|", l))
        self.assertEqual(bom_parts(BOM.replace(row, row.replace("| 1 |", "| 0 (DNP) |", 1))), flipped)

    def test_release_notes_name_every_part_that_is_not_placed(self):
        row = re.search(r"^\| Not placed \| (.+?): in neither file", release.manifest("v0", "commit", "date"), re.M)[1]
        self.assertEqual(set(re.findall(r"\b[A-Z]+\d+\b", row)), bom_parts(BOM)[1] | BY_HAND, "row 'Not placed' in scripts/release.py")

    def test_every_part_that_can_be_turned_is_in_polarised(self):
        # A bidirectional clamp works both ways. A part that is soldered by hand has no rotation in the placement file.
        both_ways = {r.strip() for row in re.findall(r"^\| \d+ \| ([^|]+) \| [^|]*bidirectional", BOM, re.M) for r in row.split(",")}
        turnable = {r for r in bom_md(BOM) if re.fullmatch(r"(BZ|D|J|Q|SW|U)\d+|C2", r)}
        self.assertEqual(sorted(POLARISED), sorted(turnable - both_ways - BY_HAND), "POLARISED in scripts/fab_outputs.py")

    def test_ranges_in_the_documents_name_parts_of_the_board(self):
        parts = {props(f).get("Reference") for f in kids(BOARD, "footprint")}
        files = [p for p in ROOT.rglob("*.md") if not {"build", "study"} & set(p.relative_to(ROOT).parts)]
        self.assertEqual({str(p.relative_to(ROOT)): m for p in files if (m := missing_in_ranges(p.read_text(), parts))}, {})
        self.assertEqual(missing_in_ranges("Pads TP12-TP17 and TP1–TP4", parts), ["TP14"])
        self.assertEqual(missing_in_ranges("| Dec 27, 2026 | TP12-TP17 |\n`scale` = 500 x (I2 - I1)", parts), [])

    def test_first_line_of_the_netlist_counts_the_lines_below_it(self):
        head, *rest = (ROOT / "netlist-check.txt").read_text().splitlines()
        nets = {k: v.split(", ") for k, v in (line.split(": ") for line in rest if line)}
        parts, nc = {pin.split(".")[0] for pins in nets.values() for pin in pins}, nets.pop("NC")
        self.assertEqual(head, f"components={len(parts)} nets={len(nets)} nc_pins={len(nc)}")


if __name__ == "__main__":
    unittest.main()
