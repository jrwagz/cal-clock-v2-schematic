#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow==12.0.0", "pypdf==6.4.0"]
# ///
"""Regenerate renders/ and calclock-placement.pdf from calclock.kicad_pcb.

Usage: uv run scripts/render-3d.py
Needs KiCad 10 with its 3D model library. Set KICAD_CLI if kicad-cli is not on
PATH or in the default macOS location. Fails if any part has no 3D model.
"""
import os
import re
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image
from pypdf import PdfWriter

ROOT = Path(__file__).resolve().parent.parent
PCB = ROOT / "calclock.kicad_pcb"
OUT = ROOT / "renders"
CLI = (os.environ.get("KICAD_CLI") or shutil.which("kicad-cli")
       or "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli")

# The panel's top-left corner, seen from behind, is at (40, 40) on the sheet.
# Its rear face is 0.5 mm (assumed gap) below the 1.6 mm board.
PANEL = """
	(footprint "panel" (layer "F.Cu") (at 40 40) (attr board_only)
		(model "${KIPRJMOD}/3dmodels/panel-160x80.step" (opacity 0.35)
			(offset (xyz 0 0 -2.1)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0))))
)
"""

# Fixed cameras, orthographic. Changing one breaks comparison with old commits.
VIEWS = {
    "front": ["--side", "top", "--zoom", "0.8"],
    "back": ["--side", "bottom", "--zoom", "0.8"],
    "iso": ["--rotate", "315,0,45", "--zoom", "0.85"],
    "edge": ["--side", "front"],
    "iso-panel": ["--rotate", "315,0,45", "--zoom", "0.45", "--pivot", "4.6,0,0"],
}
RENDER = ["--width", "1600", "--height", "1200", "--quality", "high",
          "--background", "opaque", "--use-board-stackup-colors"]


def kicad(*args):
    p = subprocess.run([CLI, *map(str, args)], stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, text=True)
    # kicad-cli exits 0 when a model file is missing.
    if p.returncode or "Could not add 3D model" in p.stdout:
        raise SystemExit(f"kicad-cli {' '.join(map(str, args))}\n{p.stdout}")


def check_models(board):
    """kicad-cli says nothing about a part that has no model field at all."""
    bare = []
    for block in re.split(r"\n\t\(footprint ", board)[1:]:
        block = block.split("\n\t)\n")[0]
        ref = re.search(r'"Reference" "([^"]*)"', block)[1]
        if "(model " not in block and not re.match(r"(TP|H)\d", ref):
            bare.append(ref)
    if bare:
        raise SystemExit(f"No 3D model assigned: {', '.join(bare)}")


def main():
    board = PCB.read_text()
    check_models(board)
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        # Board copy with the panel added, so the real board never contains it.
        (tmp / "3dmodels").symlink_to(ROOT / "3dmodels")
        shutil.copy(PCB.with_suffix(".kicad_pro"), tmp)
        panel_pcb = tmp / PCB.name
        panel_pcb.write_text(board.rstrip().removesuffix(")") + PANEL.lstrip("\n"))

        step = tmp / "calclock.step"
        jobs = [["pcb", "export", "step", "--force", "--no-dnp",
                 "--user-origin", "40x40mm", "-o", step, PCB]]
        jobs += [["pcb", "render", *RENDER, *cam, "-o", tmp / f"{name}.png",
                  panel_pcb if name == "iso-panel" else PCB]
                 for name, cam in VIEWS.items()]
        plot = ["pcb", "export", "pdf", "--mode-single"]
        jobs += [[*plot, "--layers", "F.Cu,F.Mask,F.SilkS,F.CrtYd,Dwgs.User,Edge.Cuts",
                  "-o", tmp / "p1.pdf", PCB],
                 [*plot, "--mirror", "--layers", "B.Cu,B.SilkS,Edge.Cuts",
                  "-o", tmp / "p2.pdf", PCB]]
        # Two at a time: the renderer already uses every core.
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda job: kicad(*job), jobs))

        for name in ("front", "back"):
            Image.open(tmp / f"{name}.png").convert("RGB").save(
                tmp / f"{name}.pdf", resolution=150, quality=90)
        pdf = PdfWriter()
        for page in ("p1", "p2", "front", "back"):
            pdf.append(tmp / f"{page}.pdf", import_outline=False)
        pdf.write(ROOT / "calclock-placement.pdf")

        shutil.copy(step, OUT)
        for name in VIEWS:
            shutil.copy(tmp / f"{name}.png", OUT)
    print(f"Wrote {OUT} and calclock-placement.pdf")


if __name__ == "__main__":
    main()
