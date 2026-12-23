#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# ///
"""Make the assembly guide and JLCPCB files, and compare them with BOM.md.

Usage: uv run scripts/fab_outputs.py

  renders/ibom.html       InteractiveHtmlBom: one row per part number,
                          in hand-assembly order (ORDER below)
  build/fab/production/   Fabrication Toolkit: Gerber zip, bom.csv, positions.csv

BOM.md stays the source of truth; nothing here changes it. Exits 1 if a part
number, quantity or placed part differs from it. The tools are downloaded to
build/tools/ on the first run.
"""

import csv
import os
import re
import shutil
import sys

from check import KPY, ROOT, run

TOOLS = ROOT / "build" / "tools"
FAB = ROOT / "build" / "fab"
REPOS = {
    "InteractiveHtmlBom": ("https://github.com/openscopeproject/InteractiveHtmlBom", "v2.13.0"),
    "Fabrication-Toolkit": ("https://github.com/bennymeg/Fabrication-Toolkit", "5.3.1"),
}
# Hand-assembly order, one entry per part number: hot-air parts and fine pitch
# while the board is empty, then low to tall, with heat-sensitive parts late and
# J4 last, screwed to the panel. Any one reference names the whole group.
ORDER = (
    "J1 U6 SW1 U3 "  # hot air: USB-C, light sensor, USER button (reflow only), module
    "U1 U4 U2 F1 D1 "  # ICs, fuse, TVS
    "R1 R3 R6 R12 R14 R15 C1 C6 "  # 0805
    "C3 C4 "  # 1206
    "D3 D2 SW2 "  # LEDs and buttons
    "C2 J2 J4"  # tall
).split()
# InteractiveHtmlBom can only sort by reference prefix, so reorder its table.
IBOM = """
import runpy, sys
script, order = sys.argv[1], sys.argv[2].split(",")
sys.argv = [script] + sys.argv[3:]
sys.path.insert(0, script.rsplit("/", 2)[0])
from InteractiveHtmlBom.core import ibom
original = ibom.generate_bom
def ordered(footprints, config):
    bom = original(footprints, config)
    key = lambda row: min((order.index(ref) for ref, _ in row if ref in order), default=-1)
    groups = [key(row) for row in bom["both"]]
    if sorted(groups) != list(range(len(order))):
        sys.exit("ORDER in fab_outputs.py must name each part group once. Not matched: %s" % (
            [row[0][0] for row in bom["both"] if key(row) < 0] + [order[i] for i in range(len(order)) if i not in groups]))
    for side in ("both", "F", "B"):
        bom[side].sort(key=key)
    return bom
ibom.generate_bom = ordered
runpy.run_path(script, run_name="__main__")
"""
BY_HAND = {"J4"}  # in the BOM, not in the placement file


def tool(name):
    url, tag = REPOS[name]
    if not (TOOLS / name).exists():
        run("git", "-c", "advice.detachedHead=false", "clone", "-q", "--depth", "1", "-b", tag, url, TOOLS / name)
    return TOOLS / name


def split(refs):
    return {r.strip() for r in refs.split(",") if r.strip()}


def bom_md():
    """{ref: LCSC number} for fitted parts."""
    want = {}
    for row in re.findall(r"^\| (\d+) \| ([^|]+) \| [^|]+ \| [^|]+ \| (C\d+) \|", (ROOT / "BOM.md").read_text(), re.M):
        qty, refs, lcsc = int(row[0]), split(row[1]), row[2]
        assert qty == len(refs), f"BOM.md: quantity {qty} for {refs}"
        want |= dict.fromkeys(refs, lcsc)
    assert want, "BOM.md: no part rows found"
    return want


def compare(want, bom, placed):
    """Differences that matter, and remarks that do not."""
    got = {r: row["LCSC Part #"] for row in bom for r in split(row["Designator"])}
    pads = {r for r, n in got.items() if r.startswith("TP") and not n.startswith("C")}
    for r in pads:
        del got[r]
    bad = [f"{r}: BOM.md {want.get(r)}, generated {got.get(r)}" for r in sorted(want | got) if want.get(r) != got.get(r)]
    bad += [f"{r}: placed but not in BOM.md" for r in sorted(placed - set(want))]
    bad += [f"{r}: in BOM.md but not placed" for r in sorted(set(want) - placed - BY_HAND)]
    return bad, pads


def self_check():
    rows = [{"Designator": "R1, R2", "LCSC Part #": "C1"}, {"Designator": "TP1", "LCSC Part #": "-"}]
    assert compare({"R1": "C1", "R2": "C1"}, rows, {"R1", "R2"}) == ([], {"TP1"})
    assert len(compare({"R1": "C1", "R2": "C2"}, rows, {"R1"})[0]) == 2


def main():
    self_check()
    TOOLS.mkdir(parents=True, exist_ok=True)
    os.environ["INTERACTIVE_HTML_BOM_NO_DISPLAY"] = "1"
    run(
        KPY, "-c", IBOM, tool("InteractiveHtmlBom") / "InteractiveHtmlBom/generate_interactive_bom.py",
        ",".join(ORDER), "--no-browser", "--blacklist", "TP*",
        "--dest-dir", ROOT / "renders", "--name-format", "ibom", "--highlight-pin1", "all",
        "--dnp-field", "kicad_dnp",
        # Do not add --extra-fields: it overrides both of these.
        "--show-fields", "Value,LCSC,MPN,Note,Footprint",
        "--group-fields", "LCSC", "--checkboxes", "Sourced,Placed", ROOT / "calclock.kicad_pcb",
    )  # fmt: skip

    shutil.rmtree(FAB, ignore_errors=True)
    FAB.mkdir(parents=True)
    for ext in ("kicad_pcb", "kicad_pro", "kicad_dru"):
        shutil.copy(ROOT / f"calclock.{ext}", FAB)
    os.chdir(tool("Fabrication-Toolkit"))
    run(KPY, "-m", "plugins.cli", "-p", FAB / "calclock.kicad_pcb", "-t", "-e", "-nI", "-nB", check=False)
    out = FAB / "production"
    rows = lambda name: list(csv.DictReader((out / name).open(encoding="utf-8-sig")))
    bom, pos = rows("bom.csv"), rows("positions.csv")
    want = bom_md()
    bad, pads = compare(want, bom, {r["Designator"] for r in pos})
    print(f"BOM.md: {len(want)} fitted parts, {len(set(want.values()))} part numbers. Placement file: {len(pos)} parts.")
    if pads:
        print(f"bom.csv also lists {len(pads)} bare test pads with no part number: delete those rows before upload.")
    print("\n".join(bad) or "No differences from BOM.md.")
    print(f"Wrote renders/ibom.html and {out.relative_to(ROOT)}/")
    sys.exit(int(bool(bad)))


if __name__ == "__main__":
    main()
