#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# ///
"""Make the assembly guide and JLCPCB files, and compare them with BOM.md.

Usage: uv run scripts/fab_outputs.py

  renders/ibom.html       InteractiveHtmlBom: one row per part number,
                          hotplate parts first, then hand-soldered, lowest first
  build/fab/production/   Fabrication Toolkit: Gerber zip, bom.csv, positions.csv

BOM.md stays the source of truth; nothing here changes it. Exits 1 if a part
number, quantity or placed part differs from it, if cost/parts.yaml lacks a part, if
the placement file turns a polarised part in another way than TURN says, if it puts a
part away from the centre of its pads, or if order_check.py finds that the finished files do
not make the board of the schematic. The tools are downloaded to
build/tools/ on the first run.
"""

import csv
import json
import math
import os
import re
import shutil
import sys
import zipfile

from check import KPY, ROOT, run
from sexpr import kids, props, sexpr

TOOLS = ROOT / "build" / "tools"
FAB = ROOT / "build" / "fab"
REPOS = {
    "InteractiveHtmlBom": ("https://github.com/openscopeproject/InteractiveHtmlBom", "v2.13.0"),
    "Fabrication-Toolkit": ("https://github.com/bennymeg/Fabrication-Toolkit", "5.3.1"),
}
# Assembly order: lowest first within each pass. Any one reference names the
# whole part group. Heights above the board in mm, from the 3D models in
# renders/calclock.step (3dmodels/README.md); J4 is below the board.
# F1 is the maximum of its datasheet.
HOTPLATE = {  # stencil paste, place all, then heat once
    "R1": 0.45, "R3": 0.45, "R12": 0.45, "R14": 0.45, "R17": 0.45, "R18": 0.6, "F1": 0.8, "D1": 1.0, "D3": 1.1, "D5": 1.1,
    "C1": 1.25, "C6": 1.25, "U9": 0.7, "Q1": 1.1, "D7": 1.35, "U7": 1.45, "SW2": 1.5, "U1": 1.55, "C3": 1.6, "C4": 1.6, "D2": 1.6, "U2": 1.7,
    "U8": 2.35, "BZ1": 3.0,
    "U4": 2.75, "U3": 3.1, "J1": 3.25, "SW1": 3.3, "J5": 4.25, "C2": 7.7,
}  # fmt: skip
HAND = {"J2": 8.5, "J4": 8.5}  # through-hole; J4 last, with the board screwed to the panel
NOTES = {"J1": "then hand-solder the 4 shell legs"}


def steps():
    """[(ref, text for the Assembly column)] in order."""
    rows = []
    for n, (name, parts) in enumerate((("hotplate", HOTPLATE), ("hand", HAND)), 1):
        for ref, mm in sorted(parts.items(), key=lambda p: p[1]):  # stable: ties keep the order above
            rows.append((ref, f"{n} {name}, {mm} mm" + (f"; {NOTES[ref]}" if ref in NOTES else "")))
    return rows


# InteractiveHtmlBom can only sort by reference prefix, so reorder its table.
IBOM = """
import json, runpy, sys
import pcbnew
script, steps = sys.argv[1], json.loads(sys.argv[2])
sys.argv = [script] + sys.argv[3:]
sys.path.insert(0, script.rsplit("/", 2)[0])
from InteractiveHtmlBom.core import ibom
order = [ref for ref, _ in steps]
board = pcbnew.LoadBoard(sys.argv[-1]) or sys.exit(f"KiCad cannot load {sys.argv[-1]}")
lcsc = {f.GetReference(): f.GetFieldText("LCSC") for f in board.GetFootprints() if f.HasField("LCSC")}
pasted = {f.GetReference() for f in board.GetFootprints() if any(p.IsOnLayer(pcbnew.F_Paste) for p in f.Pads())}
text = {lcsc.get(ref): t for ref, t in steps}
original = ibom.generate_bom
def ordered(footprints, config):
    for f in footprints:
        f.extra_fields["Assembly"] = text.get(lcsc.get(f.ref), "")
    bom = original(footprints, config)
    key = lambda row: min((order.index(ref) for ref, _ in row if ref in order), default=-1)
    groups = [key(row) for row in bom["both"]]
    if sorted(groups) != list(range(len(order))):
        sys.exit("HOTPLATE and HAND must name each part group once. Not matched: %s" % (
            [row[0][0] for row in bom["both"] if key(row) < 0] + [order[i] for i in range(len(order)) if i not in groups]))
    wrong = [r for row in bom["both"] for r, _ in row if (r in pasted) != ("hotplate" in steps[key(row)][1])]
    if wrong:
        sys.exit("Hotplate parts need solder paste on F.Paste, hand parts must have none: %s" % wrong)
    for side in ("both", "F", "B"):
        bom[side].sort(key=key)
    return bom
ibom.generate_bom = ordered
runpy.run_path(script, run_name="__main__")
"""
# Fabrication Toolkit erases silkscreen at mask openings and has no option for it. That removes the white from
# two swatches of the logo sample, so plot the front silkscreen without it. Other layers stay as the tool makes them.
# KiCad's library draws outlines 0.12 mm wide, and JLCPCB asks for SILK_LINE. So widen them here, in memory only: on the board,
# the footprints would no longer match the library. Width 0 means a filled drawing without an outline, which stays.
# A line that then comes too close to a pad (test pad rings, SW1) goes 0.02 mm away from it.
# It also ignores a failed refill. So empty the pours first, so that no old copper hides that, and look at each one after.
SILK_LINE = 0.15  # mm. jlcpcb.com/capabilities/pcb-capabilities, "Legend"
GERBERS = f"SILK_LINE = {SILK_LINE}" + """
import math, runpy, sys
import pcbnew
from plugins.process import ProcessManager
plot = pcbnew.PLOT_CONTROLLER.PlotLayer
def plot_layer(self):
    options = self.GetPlotOptions()
    subtract = options.GetSubtractMaskFromSilk()
    options.SetSubtractMaskFromSilk(subtract and self.GetLayer() != pcbnew.F_SilkS)
    done = plot(self)
    options.SetSubtractMaskFromSilk(subtract)
    return done
pcbnew.PLOT_CONTROLLER.PlotLayer = plot_layer
fill = ProcessManager.update_zone_fills
def widen(board):
    least = pcbnew.FromMM(SILK_LINE)
    for d in [*board.GetDrawings(), *(g for f in board.GetFootprints() for g in f.GraphicalItems())]:
        if isinstance(d, pcbnew.PCB_SHAPE) and d.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS) and 0 < d.GetWidth() < least:
            d.SetWidth(least)
            if d.GetShape() in (pcbnew.SHAPE_T_SEGMENT, pcbnew.SHAPE_T_CIRCLE):
                clear_pads(board, d, least)
def clear_pads(board, d, least):
    side = pcbnew.F_Cu if d.GetLayer() == pcbnew.F_SilkS else pcbnew.B_Cu
    near = [p.GetBoundingBox() for p in board.GetPads() if p.IsOnLayer(side) and d.GetEffectiveShape().Collide(p.GetEffectiveShape(side), least)]
    # The ends of a line. Of a circle: the middle, which stays because it is in the pad, and a point on it.
    for at, put in ((d.GetStart(), d.SetStart), (d.GetEnd(), d.SetEnd)) if near else ():
        x, y = min((from_box(at, box) for box in near), key=lambda v: math.hypot(*v))
        if far := math.hypot(x, y):
            put(pcbnew.VECTOR2I(round(at.x + x / far * 20000), round(at.y + y / far * 20000)))
def from_box(at, box):
    return at.x - min(max(at.x, box.GetLeft()), box.GetRight()), at.y - min(max(at.y, box.GetTop()), box.GetBottom())
def refill(self):
    widen(self.board)
    pours = [z for z in self.board.Zones() if not z.GetIsRuleArea()]
    for z in pours:
        z.UnFill()
    fill(self)
    # Count outlines: HasFilledPolysForLayer() is true for an empty pour too.
    empty = [z.GetZoneName() or z.GetNetname() for z in pours if not all(z.GetFilledPolysList(n).OutlineCount() for n in z.GetLayerSet().Seq())]
    if empty or not pours:
        raise RuntimeError(": the refill left pours without copper: %s" % (empty or "the board has none"))
ProcessManager.update_zone_fills = refill
runpy.run_module("plugins.cli", run_name="__main__")
"""
BY_HAND = {"J4"}  # in BOM.md, but in neither JLCPCB file
# Parts that JLCPCB can place turned the wrong way.
POLARISED = ("BZ1", "C2", "D1", "D2", "D3", "D4", "D7", "J1", "J2", "J5", "SW1", "SW2", "SW3", "Q1", "U1", "U2", "U3", "U4", "U5", "U7", "U8", "U9")
# {LCSC number: rotation in the placement file minus rotation on the board}. By part number, because two makers draw one
# package differently. Source: JLCPCB's part preview of Dec 26, 2026; for C1850416 (U8), of Dec 29, 2026.
# For D7, Q1 and U9, of Dec 30, 2026, seen directly: D7 (C81598) band left, Q1 (C2150) single leg left and pin 1 at the triangle,
# U9 (C189624) pin 1 at the bottom left. BZ1 (C49246948): JLCPCB has no 3D model of it, so the preview of Dec 30, 2026 shows only a
# placeholder, at the right centre. The direction was seen with the substitute C94599 in its place: plus at the top right, beside our "+",
# sound port to the bottom edge. JLCPCB's drawings of both numbers have pad 1 and the plus in the same corner.
# Fabrication Toolkit adds 180 to each SOT-23 and CP_Elec. Its field "FT Rotation Offset" (90 on U1, 180 on C2 and U7) adds the rest.
TURN = {
    "C193402": 0, "C22461793": 0, "C84256": 0, "C165948": 0, "C160390": 0, "C110293": 0, "C318884": 0, "C2913204": 0, "C1850416": 0,
    "C5246507": 0, "C157996": 0, "C2059691": 0, "C7519": 270, "C5979": 270, "C460314": 180,
    "C49246948": 270, "C81598": 0, "C2150": 180, "C189624": 270,
}  # fmt: skip
# JLCPCB places a part by the centre of the box around its pads. Fabrication Toolkit gives the footprint's origin for an
# SMD part, unless its field "FT Origin" is "Center" (J1, U3). SW1 is 0.15 mm off, and the preview shows it in place.
OFF_CENTRE = 0.2  # mm


def tool(name):
    url, tag = REPOS[name]
    if not (TOOLS / name).exists():
        run("git", "-c", "advice.detachedHead=false", "clone", "-q", "--depth", "1", "-b", tag, url, TOOLS / name)
    return TOOLS / name


def plot(board):
    """Run Fabrication Toolkit on a copy of the board. -f refills the pours in memory, so that the order files never
    get empty or stale pours from the board file. It does not save the board. Stops if the tool fails: it logs an error,
    makes no files and still exits with 0."""
    os.chdir(tool("Fabrication-Toolkit"))
    text = run(KPY, "-c", GERBERS, "-p", board, "-t", "-e", "-f", "-nI", "-nB")[1]
    if not (board.parent / "production" / "calclock.zip").exists():
        raise SystemExit(f"{text}\nFAILED: Fabrication Toolkit made no order files")


def split(refs):
    return {r.strip() for r in refs.split(",") if r.strip()}


def bom_md(text=None):
    """{ref: LCSC number} for fitted parts, from BOM.md or from another version of its text."""
    text = text or (ROOT / "BOM.md").read_text()
    want = {}
    for row in re.findall(r"^\| (\d+) \| ([^|]+) \| [^|]+ \| [^|]+ \| (C\d+) \|", text, re.M):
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


def board_parts(text=None):
    """{ref: (rotation on the board, LCSC number, {pad: (x, y) from the part's origin, as seen on the board},
    centre of the box around the pads, on the sheet)}"""
    out = {}
    for f in kids(sexpr(text or (ROOT / "calclock.kicad_pcb").read_text()), "footprint"):
        x0, y0, turn = (*(float(v) for v in kids(f, "at")[0][1:]), 0)[:3]
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        seen = lambda x, y: (x * c + y * s, y * c - x * s)
        pads, xs, ys = {}, [], []
        for p in kids(f, "pad"):
            x, y, angle = (*(float(v) for v in kids(p, "at")[0][1:]), 0)[:3]
            w, h = (float(v) / 2 for v in kids(p, "size")[0][1:3])
            a = math.radians(angle - turn)  # the file gives a pad's angle on the board
            dx, dy = abs(w * math.cos(a)) + abs(h * math.sin(a)), abs(w * math.sin(a)) + abs(h * math.cos(a))
            pads[p[1]] = seen(x, y)
            xs += [x - dx, x + dx]
            ys += [y - dy, y + dy]
        x, y = seen((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2) if pads else (0, 0)
        out[props(f)["Reference"]] = turn, props(f).get("LCSC"), pads, (x0 + x, y0 + y)
    return out


def off_centre(parts, placed):
    """Parts that the placement file puts away from the centre of their pads. placed: {ref: (x, y) on the sheet}"""
    out = []
    for ref, at in placed.items():
        centre = parts[ref][3]
        if (off := math.dist(at, centre)) > OFF_CENTRE:
            out.append(f"{ref}: placed at X {at[0]:g} Y {-at[1]:g}, {off:.2f} mm from the centre of its pads, X {centre[0]:.3f} Y {-centre[1]:.3f}")
    return out


def turned(parts, placed):
    """Polarised parts that the placement file turns in another way than TURN says. placed: {ref: rotation}"""
    out = []
    for ref in POLARISED:
        turn, lcsc = parts[ref][:2]
        if ref in placed and lcsc in TURN and round(placed[ref] - turn - TURN[lcsc]) % 360:
            out.append(f"{ref} ({lcsc}): rotation {placed[ref]:g} in the placement file, needs {(turn + TURN[lcsc]) % 360:g}")
    return out


def unconfirmed(parts):
    """Polarised parts whose part number is not in TURN. A line for the order checklist."""
    return [f"{ref} ({parts[ref][1]})" for ref in POLARISED if parts[ref][1] not in TURN]


def jlc_names(text):
    """{LCSC number: (model, package)} as JLCPCB writes them, from cost/parts.yaml. The model without characters outside
    ASCII: an ohm sign arrives there as a wrong one."""
    rows = re.findall(r"^  (C\d+):\n    mpn: (.+)\n    package: (.+)$", text, re.M)  # no YAML library here
    # YAML writes a name with a character outside ASCII in double quotes, with JSON's escapes.
    plain = lambda name: json.loads(name) if name.startswith('"') else name.strip("'")
    return {c: (plain(mpn).encode("ascii", "ignore").decode(), plain(package)) for c, mpn, package in rows}


def order_rows(want, names):
    """Rows of the order BOM. JLCPCB unticks a row, and then leaves the part off the board, if its part number is
    also in another row, or if the model or package is not exactly its own (issue #28)."""
    groups = {}
    for ref in sorted(want.keys() - BY_HAND, key=lambda r: (re.sub(r"\d", "", r), int(re.sub(r"\D", "", r)))):
        groups.setdefault(want[ref], []).append(ref)
    if missing := sorted(groups.keys() - names.keys()):
        sys.exit(f"No JLCPCB model and package in cost/parts.yaml for {missing}. Run scripts/cost_report.py --add-parts.")
    return [[names[c][0], ", ".join(refs), names[c][1], c, len(refs)] for c, refs in groups.items()]


def check_front_silk(path):
    """Stop if the front silkscreen in the Gerber zip is missing or has erased areas (clear polarity, LPC)."""
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.endswith(".gto")]
        if len(names) != 1:
            sys.exit(f"{path.name}: expected one front silkscreen (.gto), found {names}")
        erased = len(re.findall(r"%LPC\*%", z.read(names[0]).decode()))
    if erased:
        sys.exit(f"{path.name}: {names[0]} erases silkscreen (LPC, {erased} times). Fabrication Toolkit"
                 " subtracted the mask openings, so the boards would lose artwork. See GERBERS in scripts/fab_outputs.py.")  # fmt: skip


def self_check():
    rows = [{"Designator": "R1, R2", "LCSC Part #": "C1"}, {"Designator": "TP1", "LCSC Part #": "-"}]
    assert compare({"R1": "C1", "R2": "C1"}, rows, {"R1", "R2"}) == ([], {"TP1"})
    assert len(compare({"R1": "C1", "R2": "C2"}, rows, {"R1"})[0]) == 2
    names = jlc_names("  C1:\n    mpn: X,653\n    package: '0805'\n    class: Basic\n")
    # One row per part number whatever the values are, and no J4.
    assert order_rows({"SW10": "C1", "SW2": "C1", "J4": "C9"}, names) == [["X,653", "SW2, SW10", "0805", "C1", 2]]


def main():
    self_check()
    TOOLS.mkdir(parents=True, exist_ok=True)
    os.environ["INTERACTIVE_HTML_BOM_NO_DISPLAY"] = "1"
    run(
        KPY, "-c", IBOM, tool("InteractiveHtmlBom") / "InteractiveHtmlBom/generate_interactive_bom.py",
        json.dumps(steps()), "--no-browser", "--blacklist", "TP*,FID*",
        "--dest-dir", ROOT / "renders", "--name-format", "ibom", "--highlight-pin1", "all",
        "--dnp-field", "kicad_dnp",
        # Do not add --extra-fields: it overrides both of these.
        "--show-fields", "Assembly,Value,LCSC,MPN,Note,Footprint",
        "--group-fields", "LCSC", "--checkboxes", "Sourced,Placed", ROOT / "calclock.kicad_pcb",
    )  # fmt: skip

    shutil.rmtree(FAB, ignore_errors=True)
    FAB.mkdir(parents=True)
    for ext in ("kicad_pcb", "kicad_pro", "kicad_dru"):
        shutil.copy(ROOT / f"calclock.{ext}", FAB)
    plot(FAB / "calclock.kicad_pcb")
    out = FAB / "production"
    check_front_silk(out / "calclock.zip")
    rows = lambda name: list(csv.DictReader((out / name).open(encoding="utf-8-sig")))
    bom, pos = rows("bom.csv"), rows("positions.csv")
    want = bom_md()
    bad, pads = compare(want, bom, {r["Designator"] for r in pos})
    parts = board_parts()
    wrong = turned(parts, {r["Designator"]: float(r["Rotation"]) for r in pos})
    print(f"Rotations: {len(POLARISED)} polarised parts, {len(wrong)} wrong, not confirmed: {', '.join(unconfirmed(parts)) or 'none'}")
    moved = off_centre(parts, {r["Designator"]: (float(r["Mid X"]), -float(r["Mid Y"])) for r in pos})
    print(f"Positions: {len(pos)} parts, {len(moved)} more than {OFF_CENTRE} mm from the centre of their pads")
    print(f"BOM.md: {len(want)} fitted parts, {len(set(want.values()))} part numbers. Placement file: {len(pos)} parts.")
    order = order_rows(want, jlc_names((ROOT / "cost" / "parts.yaml").read_text()))
    with (out / "bom.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #", "Quantity"])
        w.writerows(order)
    print(f"bom.csv: {len(order)} rows. Left out {len(pads)} bare test pads and {', '.join(sorted(BY_HAND))} (soldered by hand).")
    print("\n".join(bad) or "No differences from BOM.md.")
    print("".join(f"{line}\n" for line in wrong + moved), end="")
    print(f"Wrote renders/ibom.html and {out.relative_to(ROOT)}/")
    # Last, on the finished files. In its own process: it needs packages that this script does without.
    failed, text = run("uv", "run", ROOT / "scripts/order_check.py", out / "calclock.zip", out / "bom.csv", out / "positions.csv", check=False)
    print(text)
    sys.exit(int(bool(bad or wrong or moved or failed)))


if __name__ == "__main__":
    main()
