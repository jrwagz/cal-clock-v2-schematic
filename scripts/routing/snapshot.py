#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow==12.0.0", "pypdfium2==5.1.0"]
# ///
"""Before/after pictures of one copper layer, for PRs that mainly change routing.

Usage: uv run scripts/routing/snapshot.py [--layer F.Cu|B.Cu] [--box X1,Y1,X2,Y2]
           [--before REF] [--after REF]
Writes renders/routing/before.png and after.png (zoomed) and context.png (whole
board, zoomed area boxed). The default layer is the one that changed more, and
the default box is around everything that changed on it. Give --layer or --box if
that is not what matters. Box units are KiCad sheet mm. Before = merge base with
origin/main; after = the working tree. Both layers are drawn as seen from the front.
"""
import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pypdfium2
from PIL import Image, ImageChops, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
PCB = "calclock.kicad_pcb"
OUT = ROOT / "renders/routing"
CLI = (os.environ.get("KICAD_CLI") or shutil.which("kicad-cli")
       or "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli")
PX = 40        # pixels per mm
MARGIN = 3     # mm around the change
MIN_SIDE = 20  # mm, so a small change still shows its surroundings


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], check=True,
                          capture_output=True, text=True).stdout


def plot(pcb, layers):
    pdf = pcb.with_suffix(".pdf")
    subprocess.run([CLI, "pcb", "export", "pdf", "--mode-single", "--layers", layers,
                    "-o", str(pdf), str(pcb)], check=True, stdout=subprocess.DEVNULL)
    return pypdfium2.PdfDocument(pdf)[0].render(scale=PX * 25.4 / 72).to_pil().convert("RGB")


def changed(a, b):
    """Mask of changed pixels, ignoring antialiasing."""
    return ImageChops.difference(a, b).convert("L").point(lambda v: 255 * (v > 48))


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--layer", choices=["F.Cu", "B.Cu"])
    ap.add_argument("--box", type=lambda s: [float(v) for v in s.split(",")])
    ap.add_argument("--before")
    ap.add_argument("--after")
    a = ap.parse_args()
    if a.box and (len(a.box) != 4 or a.box[0] >= a.box[2] or a.box[1] >= a.box[3]):
        ap.error("--box needs X1,Y1,X2,Y2 with X1 < X2 and Y1 < Y2")
    before = a.before or git("merge-base", "origin/main", "HEAD").strip()

    with tempfile.TemporaryDirectory() as d:
        old, new = Path(d) / "before.kicad_pcb", Path(d) / "after.kicad_pcb"
        old.write_text(git("show", f"{before}:{PCB}"))
        new.write_text(git("show", f"{a.after}:{PCB}") if a.after else (ROOT / PCB).read_text())
        masks = {n: changed(plot(old, n), plot(new, n))
                 for n in ([a.layer] if a.layer else ["F.Cu", "B.Cu"])}
        area = {n: m.histogram()[255] / PX**2 for n, m in masks.items()}
        layer = max(area, key=area.get)
        print("Changed copper:", ", ".join(f"{n} {v:.1f} mm2" for n, v in area.items()))
        if not area[layer]:
            raise SystemExit("No copper change to show.")
        silk = layer[0] + ".SilkS"
        views = [plot(p, f"{layer},{silk},Edge.Cuts") for p in (old, new)]

    if a.box:
        box = [v * PX for v in a.box]
    else:
        x1, y1, x2, y2 = masks[layer].getbbox()
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        w = max(x2 - x1 + 2 * MARGIN * PX, MIN_SIDE * PX) / 2
        h = max(y2 - y1 + 2 * MARGIN * PX, MIN_SIDE * PX) / 2
        box = [cx - w, cy - h, cx + w, cy + h]
    W, H = views[0].size
    box = [round(v) for v in (max(0, box[0]), max(0, box[1]), min(W, box[2]), min(H, box[3]))]

    OUT.mkdir(parents=True, exist_ok=True)
    for name, im in zip(("before", "after"), views):
        crop = im.crop(box)
        crop.thumbnail((1600, 1600))
        crop.save(OUT / f"{name}.png", optimize=True)
    # Whole board: everything drawn on the sheet in the "after" view.
    board = views[1]
    ink = changed(board, Image.new("RGB", board.size, "white")).getbbox()
    ImageDraw.Draw(board).rectangle(box, outline="black", width=PX // 2)
    pad = MARGIN * PX
    ctx = board.crop((max(0, min(ink[0], box[0]) - pad), max(0, min(ink[1], box[1]) - pad),
                      min(W, max(ink[2], box[2]) + pad), min(H, max(ink[3], box[3]) + pad)))
    ctx.thumbnail((1000, 1000))
    ctx.save(OUT / "context.png", optimize=True)
    print(f"{layer}, box {','.join(f'{v / PX:.1f}' for v in box)} mm: wrote {OUT.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
