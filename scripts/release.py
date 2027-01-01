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
includes VERSION against the silkscreen), if the parts or their rotations differ from the
recorded ones, if the order files miss a fab limit (fab_check.py), if a render fails, or if
the cost report fails. The release notes have a cost part, from `scripts/cost_report.py`:
what an order costs, with the best coupon. It also regenerates renders/ and calclock-placement.pdf. It never
publishes: .github/workflows/release.yml does that.
"""

import re
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor

from check import CLI, KNOWN, ROOT, SILK_VERSION, read_version, run
from fab_outputs import BY_HAND, board_parts, bom_md, unconfirmed

PCB = ROOT / "calclock.kicad_pcb"
SCH = ROOT / "calclock.kicad_sch"
FAB = ROOT / "build" / "fab" / "production"
# What the preview shows at pad 1 of these parts. The place of pad 1 comes from the board.
PAD_1 = {
    "BZ1": "+", "C2": "+", "D1": "band", "D2": "pin 1", "D3": "band", "D4": "band", "D7": "band", "J5": "pin 1", "U1": "pin 1", "U2": "pin 1",
    "U3": "pin 1", "U4": "pin 1", "U5": "pin 1", "U7": "pin 1", "U8": "pin 1", "U9": "pin 1",
}  # fmt: skip
# Not at pad 1. SW2 and SW3 work the same turned by 180.
FACES = "U3 antenna over the top edge, J1 opening left, J2 opening down, SW1 plunger left, Q1 single leg left"

BOARDS = 5  # the first order: docs/prototype-test-plan.md
REMARK = (
    "The module U3 extends 5.95 mm past the top board edge. Please make a cut-out in the top edge rail around the antenna of U3. "
    "No clamp and no V-cut through this cut-out. Do not put any snapping force on the module when you remove the rails."
)
BUZZER = (
    "BZ1 (C49246948) has no 3D model in your preview. Please place it with its plus lead at the top right, beside the + on the board, "
    "and with its sound port to the bottom edge of the board."
)
XRAY = "Please X-ray U9 on all five boards and send us the pictures."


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


def faces(parts):
    """Which way each polarised part faces in JLCPCB's preview, seen from the front."""
    out = []
    for ref, mark in PAD_1.items():
        pads = parts[ref][2]
        middle = [(min(v) + max(v)) / 2 for v in zip(*pads.values())]
        x, y = (a - b for a, b in zip(pads["1"], middle))
        side = ("top " if y < 0 else "bottom ") * (abs(y) > 0.2) + ("left" if x < 0 else "right") * (abs(x) > 0.2)
        out.append(f"{ref} {mark} {side.strip()}")
    return ", ".join([*out, FACES])


def manifest(tag, commit, date, cost=""):
    board = PCB.read_text()
    get = lambda pattern: re.search(pattern, board)[1]
    layers = len(re.findall(r'(?m)^\t\t\(\d+ "[^"]+\.Cu" ', board))
    mask = get(r'\(layer "F\.Mask"\s*\(type "[^"]*"\)\s*\(color "([^"]+)"')
    silk = get(r'\(layer "F\.SilkS"\s*\(type "[^"]*"\)\s*\(color "([^"]+)"')
    finish = get(r'copper_finish .([^)]+).[)]').replace("HAL SnPb", "HASL (with lead)")
    status = gates()
    # Only these rows hold up an order: the others need a built board (owner, Dec 30, 2026). Any sign but an x is an open row.
    rows = re.findall(r"(?m)^\| \[(.*?)\] .*\| Before the order \|$", (ROOT / "panel-verification.md").read_text())
    todo = sum(sign not in ("x", "X") for sign in rows)
    blocked = not rows or todo > 0
    waived = [l for l in KNOWN.read_text().splitlines() if l.strip() and not l.startswith("#")]
    bom_rows = len({c for r, c in bom_md().items() if r not in BY_HAND})
    parts = board_parts()
    turns = unconfirmed(parts)
    f = f"calclock-{tag}"
    lines = [
        f"# CalClock V2 {tag}",
        "",
        f'**DO NOT ORDER YET: rows marked "Before the order" are open: {todo} of {len(rows)}.**' if blocked else f'All {len(rows)} rows marked "Before the order" are ticked.',
        "Counted on the day of this release. Today's count is in `panel-verification.md` on `main`.",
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
        *([cost.rstrip("\n"), ""] if cost else []),
        "## JLCPCB board settings",
        "",
        "| Setting | Value |",
        "|---|---|",
        f"| Gerber file | `{f}-gerbers.zip` |",
        f"| Quantity | {BOARDS} |",
        "| Different design / delivery format | 1 / Single PCB |",
        "| Base material | FR-4. Our files fix no grade: take what the form sets, and write down its name and Tg |",
        f"| Layers | {layers} |",
        f"| Thickness | {get(r'[(]thickness ([0-9.]+)[)]')} mm |",
        f"| Surface finish | {finish} |",
        f"| Solder mask / silkscreen | {mask} / {silk} |",
        "| Copper | 1 oz |",
        "| Via covering | Tented |",
        "| Gold fingers / castellated holes | No / No |",
        "| Mark on PCB | 2D barcode (Serial Number): 2D barcode & Number, QR code, 10*10mm, Specify Position |",
        '| Confirm production file | Yes, and tick "Do not confirm automatically": else production starts by itself after 48 hours |',
        "| Build time | The one without extra cost: our price estimate assumes it (`cost/README.md`) |",
        "",
        "## JLCPCB assembly settings",
        "",
        "| Setting | Value |",
        "|---|---|",
        "| Type | Standard, top side only (JLCPCB takes U3, D2 and U9 in Standard only) |",
        f"| Boards to assemble | {BOARDS}: all of them |",
        "| Edge Rails/Fiducials | Added by JLCPCB: 5 mm on the top and bottom edges, 100 x 85.5 mm in all |",
        f"| BOM / CPL | `{f}-bom.csv` / `{f}-cpl.csv` |",
        "| Not placed | J4 (hand-soldered on the bottom), J6 (expansion header, not fitted): in neither file. There is no J3 |",
        '| Confirm parts placement | Yes, and tick "Do not confirm automatically": else production starts by itself after 72 hours |',
        "| Board cleaning | No: BZ1 must not be washed (`BOM.md`) |",
        "| X-ray inspection | Yes, for U9 on all five boards: JLCPCB asks for it (`BOM.md`) |",
        "| Removal of the edge rails | Our files do not fix it: take what the form sets. The PCB remark protects U3 if JLCPCB removes them |",
        "",
        "## Ordering checklist",
        "",
        "### Before you pay",
        "",
        '- [ ] All rows marked "Before the order" in `panel-verification.md` are ticked. The others wait for the first board.',
        '- [ ] Somebody who has not seen the board\'s history has reviewed this version ("Fresh blind review" in `docs/board-changes.md`), and no important finding is open.',
        "- [ ] The Gerber preview shows this version on the front silkscreen.",
        f'- [ ] This text is in the PCB remark field of the order: "{REMARK}"',
        f"- [ ] First `git checkout {tag}`. Then `uv run scripts/order_check.py GERBERS.zip BOM.csv CPL.csv` passes with the three files that you upload. After a swap of J5 or U3 run it again with the changed list: it names the spare, and the order page shows the new number.",
        f"- [ ] `uv run scripts/cost_report.py --refresh-parts`, then `uv run scripts/cost_report.py`, reports no stock shortage at {BOARDS} boards: no line \"JLCPCB assembles: ... but {BOARDS} boards need\". More boards do not count. J5 needs 6 pieces (JLCPCB adds one), U3 needs 5. Look up their spares C51940129 and C2913201 by hand on `https://jlcpcb.com/parts`. Something is sold out: \"Substitutes\" in `BOM.md`.",
        f"- [ ] All {bom_rows} BOM rows are ticked, with no message about the CPL or repeated part numbers. **JLCPCB does not place an unticked row.**",
        f"- [ ] In the preview, seen from the front: {faces(parts)}. Only the preview proves the rotations. Look hardest at C2, D1, D3, D4 and D7: two pads, so a wrong turn still looks well soldered. If J5 is C51940129, compare its pin 1 too: JLCPCB has no drawing of it. If U3 is C2913201, compare its pin 1 too: that number is not in `TURN` of `scripts/fab_outputs.py`, so its rotation is not confirmed.",
        f'- [ ] The preview shows no model of BZ1, only a placeholder. This text is in the assembly remark of the order: "{BUZZER} {XRAY}"',
        *([f"- [ ] Rotation not confirmed for {', '.join(turns)}: compare pin 1 on `https://jlcpcb.com/partdetail/<part number>` with the board before the order, then add it to `TURN` in `scripts/fab_outputs.py`."] if turns else []),
        "- [ ] For a reorder, set the serial number's starting value by hand.",
        "- [ ] The loose parts are ordered from LCSC on the same day, J4 (C30734) first, one per board: \"Loose parts and spares\" in `docs/prototype-test-plan.md`.",
        f"- [ ] **Last look in the cart,** again after every step back: {BOARDS} boards, {BOARDS} assembled, Standard, top side, {finish}, all {bom_rows} rows ticked, both confirmations on, each with \"Do not confirm automatically\".",
        "",
        "### After you pay: production waits for two confirmations",
        "",
        "Look for messages of JLCPCB every day. Nothing is made until both are confirmed.",
        "",
        "- [ ] The production file shows the edge rails on the top and bottom edges only (100 x 85.5 mm with rails), with a cut-out in the top rail for the antenna of U3, and none on the left and right, where J1 and SW1 stick out. JLCPCB accepts U3, J1 and SW1 past the edge, and the parts closer than 2.5 mm that `NEAR_EDGE` in `scripts/panel_check.py` lists.",
        "- [ ] The production file shows the window cut out (24.6 x 25 mm), H5, the 5.2 mm hole above J1, as an unplated hole, and the four plated slots of J1.",
        "- [ ] The production file shows the QR code on the white square at the left edge, between SW1 and J1, with the number below it.",
        "- [ ] **First confirmation:** the production file is right in the three lines above, and confirmed.",
        "- [ ] **Second confirmation:** the parts placement shows the same directions as the preview before you paid, and is confirmed.",
        "- [ ] A question of JLCPCB's engineer is answered the same day. **A change of copper, holes or parts goes to the coordinator first.**",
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
    run("uv", "run", ROOT / "scripts/cost_report.py", "--base", "HEAD")
    cost = (ROOT / "build" / "cost" / "release.md").read_text()
    notes = manifest(tag, commit, date, cost)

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
    print(run("uv", "run", ROOT / "scripts/fab_check.py", FAB / "calclock.zip")[1], flush=True)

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
