#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# ///
"""Build the release package: everything needed to place a JLCPCB order.

Usage:
  uv run scripts/release.py           write build/release/<version>/
  uv run scripts/release.py --stamp   copy VERSION to the board silkscreen

The package is made from the files on disk. It stops if check.py fails (which
includes VERSION against the silkscreen), if the parts differ from BOM.md, or if a
render fails. It also regenerates renders/ and calclock-placement.pdf. It never
publishes: .github/workflows/release.yml does that.
"""

import re
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor

from check import CLI, KNOWN, ROOT, SILK_VERSION, read_version, run
from fab_outputs import BY_HAND, bom_md

PCB = ROOT / "calclock.kicad_pcb"
SCH = ROOT / "calclock.kicad_sch"
FAB = ROOT / "build" / "fab" / "production"
# Parts that JLCPCB can place turned the wrong way.
POLARISED = "C2, D1, D2, D3, D4, J1, J2, SW1, SW2, SW3, U1, U2, U3, U4, U5, U6"


def stamp(tag):
    text, n = SILK_VERSION.subn(rf"\g<1>{tag}\g<3>", PCB.read_text())
    if n != 1:
        raise SystemExit(f"Found {n} version texts on F.SilkS, need 1")
    PCB.write_text(text)
    print(f"Silkscreen now says {tag}. Run scripts/check.py and scripts/render-3d.py.")


def gates():
    """[(section, open items, all items)] from panel-verification.md."""
    out = []
    for part in re.split(r"(?m)^## ", (ROOT / "panel-verification.md").read_text())[1:]:
        todo, done = part.count("[ ]"), len(re.findall(r"\[[xX]\]", part))
        if todo + done:
            out.append((part.splitlines()[0], todo, todo + done))
    assert {"Panel fit", "Case fit"} <= {name for name, _, _ in out}, "panel-verification.md: gate tables not found"
    return out


def manifest(tag, commit, date):
    board = PCB.read_text()
    get = lambda pattern: re.search(pattern, board)[1]
    layers = len(re.findall(r'(?m)^\t\t\(\d+ "[^"]+\.Cu" ', board))
    mask = get(r'\(layer "F\.Mask"\s*\(type "[^"]*"\)\s*\(color "([^"]+)"')
    silk = get(r'\(layer "F\.SilkS"\s*\(type "[^"]*"\)\s*\(color "([^"]+)"')
    status = gates()
    blocked = any(todo for name, todo, _ in status if name in ("Panel fit", "Case fit"))
    waived = [l for l in KNOWN.read_text().splitlines() if l.strip() and not l.startswith("#")]
    rows = len({c for r, c in bom_md().items() if r not in BY_HAND})
    f = f"calclock-{tag}"
    lines = [
        f"# CalClock V2 {tag}",
        "",
        "**DO NOT ORDER YET: the panel-fit and case-fit gates are open.**" if blocked else "Panel-fit and case-fit gates are closed.",
        "",
        f"- Commit: {commit}",
        f"- Commit date: {date}",
        f"- Accepted ERC, DRC and panel findings: {len(waived)}",
        *(f"  - {l}" for l in waived),
        "",
        "## Open gates (`panel-verification.md`)",
        "",
        *(f"- {name}: {todo} of {total} open" for name, todo, total in status),
        "",
        "## JLCPCB board settings",
        "",
        "| Setting | Value |",
        "|---|---|",
        f"| Gerber file | `{f}-gerbers.zip` |",
        f"| Layers | {layers} |",
        f"| Thickness | {get(r'[(]thickness ([0-9.]+)[)]')} mm |",
        f"| Surface finish | {get(r'copper_finish .([^)]+).[)]').replace('HAL SnPb', 'HASL (with lead)')} |",
        f"| Solder mask / silkscreen | {mask} / {silk} |",
        "| Copper | 1 oz outer, 0.5 oz inner |",
        "| Stackup | 7628, 0.2104 mm prepreg (JLC04161H-7628) |",
        "| Via covering | Tented |",
        "| Mark on PCB | 2D barcode (Serial Number): 2D barcode & Number, QR code, 10*10mm, Specify Position |",
        "| Confirm production file | Yes |",
        "",
        "## JLCPCB assembly settings",
        "",
        "| Setting | Value |",
        "|---|---|",
        "| Type | Standard, top side only (JLCPCB takes U3 and D2 in Standard only) |",
        f"| BOM / CPL | `{f}-bom.csv` / `{f}-cpl.csv` |",
        "| Not placed | J4 (hand-soldered on the bottom) and J5 (DNP): in neither file. There is no J3 |",
        "| Confirm parts placement | Yes |",
        "",
        "## Ordering checklist",
        "",
        "- [ ] The gates above are closed.",
        "- [ ] The Gerber preview shows this version on the front silkscreen.",
        "- [ ] Assembly accepts parts past the board edge (U3, J1).",
        "- [ ] Ask whether fiducials are needed. The board has none.",
        "- [ ] `uv run scripts/cost_report.py --refresh-parts`, then `uv run scripts/cost_report.py`, reports no stock shortage. Substitutes: `BOM.md`.",
        f"- [ ] All {rows} BOM rows are ticked, with no message about the CPL or repeated part numbers. **JLCPCB does not place an unticked row.** Look at D2, SW2, SW3, U4 and U5 first.",
        "- [ ] J4 (C30734) is ordered separately from LCSC, one per board.",
        f"- [ ] Rotation is correct in the preview for {POLARISED}. The CPL rotations are not verified against JLCPCB's library.",
        "- [ ] The production file shows the QR code on the white square beside C7, with the number below it.",
        "- [ ] For a reorder, set the serial number's starting value by hand.",
        "",
    ]
    return "\n".join(lines)


def main():
    tag = read_version()
    if sys.argv[1:] == ["--stamp"]:
        return stamp(tag)
    if sys.argv[1:]:
        raise SystemExit(__doc__)
    # Before the renders change the working tree.
    commit = run("git", "-C", ROOT, "rev-parse", "HEAD")[1]
    date = run("git", "-C", ROOT, "log", "-1", "--format=%cI")[1]
    if run("git", "-C", ROOT, "status", "--porcelain")[1]:
        commit += " plus uncommitted changes"
    notes = manifest(tag, commit, date)

    out = ROOT / "build" / "release" / tag
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    f = out / f"calclock-{tag}"
    report = ("--format", "json", "--severity-error", "--severity-warning")
    jobs = [
        (sys.executable, ROOT / "scripts/check.py"),
        (sys.executable, ROOT / "scripts/fab_outputs.py"),
        ("uv", "run", ROOT / "scripts/render-3d.py"),
        (CLI, "sch", "export", "pdf", "-o", f"{f}-schematic.pdf", SCH),
        (CLI, "sch", "erc", *report, "-o", f"{f}-erc.json", SCH),
        (CLI, "pcb", "drc", *report, "--schematic-parity", "--refill-zones", "-o", f"{f}-drc.json", PCB),
    ]
    with ThreadPoolExecutor(3) as pool:
        for _, text in pool.map(lambda job: run(*job), jobs):  # run() stops the release on a failure
            print(text, flush=True)

    for src, name in (
        (FAB / "calclock.zip", "gerbers.zip"),
        (FAB / "bom.csv", "bom.csv"),
        (FAB / "positions.csv", "cpl.csv"),
        (ROOT / "calclock-placement.pdf", "placement.pdf"),
        (ROOT / "renders/calclock.step", "board.step"),
        (ROOT / "renders/ibom.html", "ibom.html"),
        (ROOT / "netlist-check.txt", "netlist-check.txt"),
        *((p, f"render-{p.name}") for p in sorted((ROOT / "renders").glob("*.png"))),
    ):
        shutil.copy(src, f"{f}-{name}")
    (out / "RELEASE-NOTES.md").write_text(notes)
    print(f"\nWrote {out.relative_to(ROOT)}/:")
    for p in sorted(out.iterdir()):
        assert p.stat().st_size, f"{p.name} is empty"
        print(f"  {p.stat().st_size:>9} {p.name}")


if __name__ == "__main__":
    main()
