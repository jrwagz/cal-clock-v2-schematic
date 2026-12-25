#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.11"
# dependencies = ["gerbonara==1.5.0", "resvg-py==0.5.0", "pillow==12.0.0", "numpy==2.3.5", "pypdf==6.4.0"]
# ///
"""Run KiBot in shadow mode and compare its files with the existing ones.

Usage:
  uv run scripts/fab_outputs.py   first: makes the existing JLCPCB files
  uv run scripts/kibot.py         runs calclock.kibot.yaml, then compares
  uv run scripts/kibot.py --compare-only

KiBot runs in Docker (or directly, if it is installed) on a copy of the project, in build/kibot/src, because some of
its preflights change the design files. Output: build/kibot/out/ and the table in
build/kibot/parity.md. Nothing here is used to order boards (issue #19).

Exits 1 if KiBot fails (ERC, DRC or a missing field), if it downloads a tool that
the image should have, or if its parts differ from BOM.md. Other differences are only reported.
"""

import csv
import io
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

import gerbonara
import numpy as np
import resvg_py
from PIL import Image
from pypdf import PdfReader

from check import ROOT, read_version, run
from fab_outputs import BY_HAND, bom_md, compare as compare_bom

# KiCad must be the version in .github/workflows/checks.yml. The digest pins both.
IMAGE = (
    "ghcr.io/inti-cmnb/kicad10_auto_full:1.9.1-2_k10.0.9_u2604_b4.2.4LTS"
    "@sha256:67f23fc4b352a77e40473a355a179460c060cfe6b497f1f14536217e2fc762a8"
)
WORK = ROOT / "build" / "kibot"
OUT = WORK / "out"
FAB = ROOT / "build" / "fab" / "production"
PX = 50  # pixels per mm
GERBERS = ("gtl", "g1", "g2", "gbl", "gts", "gbs", "gtp", "gbp", "gto", "gbo", "gm1")


def run_kibot():
    shutil.rmtree(WORK, ignore_errors=True)
    src = WORK / "src"
    src.mkdir(parents=True)
    files = run("git", "-C", ROOT, "ls-files", "-co", "--exclude-standard")[1].splitlines()
    for f in files:
        if (ROOT / f).is_file() and not f.startswith("renders/"):
            (src / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / f, src / f)
    cmd = ["kibot", "-c", "calclock.kibot.yaml", "-d", "../out"]
    if not shutil.which("kibot"):  # CI already runs inside the image
        cmd = ["docker", "run", "--rm", "--platform", "linux/amd64", "-v", f"{WORK}:/w", "-w", "/w/src", IMAGE, *cmd]
    # Not uv's python3: KiBot's tools need the image's system packages (issue #29).
    env = os.environ | {"PATH": "/usr/bin:" + os.environ["PATH"]}
    p = subprocess.run(cmd, cwd=src, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    (WORK / "kibot.log").write_text(p.stdout)
    if p.returncode:
        print(p.stdout)
        raise SystemExit(f"KiBot failed with exit code {p.returncode}")
    if unpinned := [line for line in p.stdout.splitlines() if "Using downloaded" in line]:
        raise SystemExit("KiBot used a tool that is not in the pinned image:\n" + "\n".join(unpinned))


def members(path):
    """{extension or drill name: text} of the files in a Gerber zip."""
    out = {}
    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            ext = n.rsplit(".", 1)[1]
            key = ("NPTH" if "NPTH" in n else "PTH") + (" map" if ext == "gbr" else "") if ext in ("drl", "gbr") else ext
            assert key not in out, f"{path}: two files for {key}"
            out[key] = z.read(n).decode()
    return out


def drills(text):
    """Counter of (diameter, x, y) and, for slots, (diameter, x1, y1, x2, y2).

    A slot is G85 in one file and a routed move (G00, M15, G01, M16) in the other."""
    size = {t: float(d) for t, d in re.findall(r"^T(\d+)C([\d.]+)", text, re.M)}
    tool, start, hits = None, (), Counter()
    for line in text.split("\n%\n", 1)[1].splitlines():
        at = [float(n) for n in re.findall(r"[XY](-?[\d.]+)", line)]
        if m := re.fullmatch(r"T(\d+)", line):
            tool = size.get(m[1])
        elif line.startswith("G00X"):
            start = at
        elif at:
            hits[(tool, *(start if line.startswith("G01") else ()), *at)] += 1
    return hits


def bitmap(text, bounds):
    svg = str(gerbonara.GerberFile.from_string(text).to_svg(force_bounds=bounds))
    png = resvg_py.svg_to_bytes(svg_string=svg, dpi=25.4 * PX)
    return np.asarray(Image.open(io.BytesIO(bytes(png))).convert("L")) < 128


def gerber_diff(pair):
    """(mm2 only in the first, mm2 only in the second, widest difference in mm)."""
    boxes = []
    for t in pair:
        box = gerbonara.GerberFile.from_string(t).bounding_box()
        if box:
            boxes.append(box)
    if not boxes:
        return 0.0, 0.0, 0.0
    lo = [min(b[0][i] for b in boxes) - 1 for i in (0, 1)]
    hi = [max(b[1][i] for b in boxes) + 1 for i in (0, 1)]
    a, b = (bitmap(t, (lo, hi)) for t in pair)
    x, width = a ^ b, 0
    left = x.copy()
    while left.any():  # erode: each pass takes one pixel from every side
        width += 1
        p = np.pad(left, 1)
        left = left & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
    return (a & ~b).sum() / PX**2, (b & ~a).sum() / PX**2, max(0, 2 * width - 1) / PX


def cpl(path):
    rows = csv.DictReader(path.open(encoding="utf-8-sig"))
    return {r["Designator"]: (float(r["Mid X"]), float(r["Mid Y"]), float(r["Rotation"]), r["Layer"]) for r in rows}


def cpl_diff(a, b):
    """(moved, turned) for the parts in both."""
    moved, turned = [], []
    for ref in sorted(a.keys() & b.keys()):
        (ax, ay, ar, al), (bx, by, br, bl) = a[ref], b[ref]
        if abs(ax - bx) > 0.001 or abs(ay - by) > 0.001 or al != bl:
            moved.append(f"{ref} ({bx - ax:+.3f}, {by - ay:+.3f})")
        if round((br - ar) % 360, 3) not in (0, 360):
            turned.append(f"{ref} {ar:g} -> {br:g}")
    return moved, turned


def step_parts(path):
    names = re.findall(r"NEXT_ASSEMBLY_USAGE_OCCURRENCE\('[^']*','([^']*)'", path.read_text())
    return Counter(n for n in names if not n.startswith("=>"))


def self_check():
    assert IMAGE in (ROOT / ".github/workflows/kibot.yml").read_text(), "kibot.yml must use the same image as this script"
    square = "%FSLAX46Y46*%\n%MOMM*%\n%ADD10R,{0}X{0}*%\nD10*\nX5000000Y5000000D03*\nM02*\n"
    first, second, wide = gerber_diff([square.format("2.000000"), square.format("2.200000")])
    assert first == 0 and abs(second - 0.84) < 0.05 and 0.06 < wide < 0.15, (first, second, wide)
    assert gerber_diff([square.format("2.000000")] * 2) == (0, 0, 0)
    a, b = {"U1": (1, 2, 0, "top"), "U2": (1, 2, 0, "top")}, {"U1": (1, 2, 180, "top"), "U2": (1, 3, 360, "top")}
    assert cpl_diff(a, b) == (["U2 (+0.000, +1.000)"], ["U1 0 -> 180"])
    head = "M48\nT1C0.300\n%\nG90\nT1\n"
    assert drills(head + "X1.0Y-2.0\n") == drills(head + "X1.00Y-2.00\n") != drills(head + "X1.0Y-2.1\n")
    slot = drills(head + "X1.0Y-2.0G85X3.0Y-2.0\n")
    assert slot == drills(head + "G00X1.0Y-2.0\nM15\nG01X3.0Y-2.0\nM16\nG05\n") == {(0.3, 1, -2, 3, -2): 1}


def report():
    tag, rows, bad = read_version(), [], []
    one = lambda pattern: next(iter(OUT.glob(pattern)))

    def add(output, old, new, same, detail):
        rows.append((output, old, new, "match" if same else "DIFF", detail))

    for kind in ("erc", "drc"):
        d = json.loads(one(f"checks/*-{kind}.json").read_text())
        n = sum(len(s["violations"]) for s in d.get("sheets", []))
        n += sum(len(d.get(k, [])) for k in ("violations", "unconnected_items", "schematic_parity"))
        add(kind.upper(), "check.py", "preflight", not n, f"{n} findings, KiCad {d['kicad_version']}")

    old, new = members(FAB / "calclock.zip"), members(one("jlcpcb/*compress.zip"))
    add("Gerber zip: files", f"{len(old)}", f"{len(new)}", old.keys() == new.keys(), " ".join(sorted(old.keys() ^ new.keys())))
    with ProcessPoolExecutor() as pool:
        # A 2-layer board has no g1 and g2. One that is in only one of the two zips still stops the script.
        layers = [e for e in GERBERS if e not in ("g1", "g2") or e in old or e in new]
        diffs = pool.map(gerber_diff, [(old[e], new[e]) for e in layers])
        for ext, (gone, extra, wide) in zip(layers, diffs):
            add(f"Gerber {ext}", "Fabrication Toolkit", "JLCPCB template", wide <= 0.02,
                f"only existing {gone:.3f} mm2, only KiBot {extra:.3f} mm2, widest {wide:.2f} mm")  # fmt: skip
    for key in ("PTH", "NPTH"):
        a, b = drills(old[key]), drills(new[key])
        add(f"Drill {key}", f"{a.total()} holes", f"{b.total()} holes", a == b, f"{((a - b) + (b - a)).total()} differ, {sum(len(h) == 5 for h in a)} slots")

    rows_of = lambda p: list(csv.DictReader(p.open(encoding="utf-8-sig")))
    a, b = cpl(FAB / "positions.csv"), cpl(one("jlcpcb/*_cpl_jlc.csv"))
    bom, want = rows_of(one("jlcpcb/*_bom_jlc.csv")), bom_md()
    problems, _ = compare_bom(want, bom, set(b))
    bad += problems
    add("BOM against BOM.md", f"{len(want)} parts", f"{len(bom)} rows", not problems, "; ".join(problems))
    ours = rows_of(FAB / "bom.csv")
    add("Order BOM: rows", f"{len(ours)}", f"{len(bom)}", len(ours) == len(bom), "KiBot splits a part number by value and lists J4 (issue #28)")
    add("CPL: parts", f"{len(a)}", f"{len(b)}", a.keys() == b.keys(), f"not placed: {', '.join(sorted(BY_HAND))}")
    moved, turned = cpl_diff(a, b)
    add("CPL: positions", "pad centre", "footprint anchor", not moved, "; ".join(moved))
    add("CPL: rotations", "toolkit table", "KiBot table", not turned, "; ".join(turned))

    pages = lambda p: len(PdfReader(p).pages)
    placement = ROOT / "calclock-placement.pdf"
    a, b = pages(placement), pages(one("docs/*-placement.pdf"))
    add("Placement PDF", f"{a} pages", f"{b} pages", a == b, "pages only; compare the drawings by eye")
    add("Schematic PDF", "5 sheets", f"{pages(one('docs/*-schematic.pdf'))} pages", pages(one("docs/*-schematic.pdf")) == 5, "")
    add("Stackup PDF", "none", f"{pages(one('docs/*-stackup.pdf'))} page", False, "new output")
    a, b = step_parts(ROOT / "renders/calclock.step"), step_parts(one("3d/*.step"))
    diff = (a - b) + (b - a)
    add("STEP: parts", f"{a.total()}", f"{b.total()}", a == b, ", ".join(sorted(diff))[:300])
    fields = lambda p: re.search(r'"fields": (\[.*?\])', p.read_text())
    a, b = fields(ROOT / "renders/ibom.html"), fields(one("docs/*-ibom.html"))
    a, b = json.loads(a[1]) if a else [], json.loads(b[1]) if b else []
    add("Interactive BOM: columns", f"{len(a)}", f"{len(b)}", a == b, ", ".join(sorted(set(a) ^ set(b))))

    lines = [f"# KiBot parity, {tag}", "", "| Output | Existing | KiBot | Result | Detail |", "|---|---|---|---|---|"]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    text = "\n".join(lines) + "\n"
    (WORK / "parity.md").write_text(text)
    print(text)
    return bad


def main():
    if sys.argv[1:] not in ([], ["--compare-only"]):
        raise SystemExit(__doc__)
    self_check()
    if not (FAB / "calclock.zip").exists():
        raise SystemExit("Run scripts/fab_outputs.py first")
    if not sys.argv[1:]:
        run_kibot()
    if bad := report():
        raise SystemExit("KiBot's parts differ from BOM.md:\n" + "\n".join(bad))


if __name__ == "__main__":
    main()
