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
Copper colors follow net names across revisions. Set KICAD_PYTHON to KiCad's
Python interpreter if KiCad is outside the default macOS location.
"""
import argparse
import colorsys
import hashlib
import json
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


UNASSIGNED = (164, 164, 164)
POWER = {"+5V": (222, 70, 48), "+5V_PANEL": (232, 132, 32),
         "+3V3": (214, 168, 36), "VBUS_RAW": (178, 72, 170)}
KPY = os.environ.get("KICAD_PYTHON") or "/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3"
GEOMETRY = Path(__file__).with_name("snapshot_geometry.py")


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], check=True,
                          capture_output=True, text=True).stdout


def plot(pcb, layers):
    pdf = pcb.with_suffix(".pdf")
    subprocess.run([CLI, "pcb", "export", "pdf", "--mode-single", "--layers", layers,
                    "-o", str(pdf), str(pcb)], check=True, stdout=subprocess.DEVNULL)
    return pypdfium2.PdfDocument(pdf)[0].render(scale=PX * 25.4 / 72).to_pil().convert("RGB")


def net_color(name):
    """Keep colors independent of KiCad net numbers and the order of the nets."""
    n = name.strip()
    if not n or n == "<no net>" or n.lower().startswith("unconnected"):
        return UNASSIGNED
    if n == "GND":
        return (112, 128, 130)
    if n in POWER:
        return POWER[n]
    d = hashlib.sha1(n.encode()).digest()
    h, s, v = int.from_bytes(d[:4], "big") / 2**32, 0.72 + d[4] / 255 * .18, 0.72 + d[5] / 255 * .20
    return tuple(round(c * 255) for c in colorsys.hsv_to_rgb(h, s, v))


def colored_plot(pcb, layer):
    view = plot(pcb, f"{layer},{layer[0]}.SilkS,Edge.Cuts")
    cop = plot(pcb, layer)
    # Channel spread measures copper coverage, excluding white paper and black drills.
    r, g, b = cop.split()
    spread = ImageChops.subtract(ImageChops.lighter(ImageChops.lighter(r, g), b),
                                 ImageChops.darker(ImageChops.darker(r, g), b))
    box = spread.getbbox()
    if not box:
        return view
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    peak = spread.getextrema()[1]
    alpha = spread.crop(box).point(lambda v: round(v * 255 / peak))
    out = Path(str(pcb) + f".{layer}.json")
    subprocess.run([KPY, str(GEOMETRY), str(pcb), layer, str(out)], check=True, stdout=subprocess.DEVNULL)
    entries = json.loads(out.read_text())["entries"]
    cmap = Image.new("RGB", (w, h), UNASSIGNED)
    draw = ImageDraw.Draw(cmap)

    def px(ring):
        return [(round(x * PX - x0), round(y * PX - y0)) for x, y in ring]

    for e in entries:
        color = net_color(e["net"])
        if e["kind"] == "zone":
            m = Image.new("L", (w, h), 0)
            md = ImageDraw.Draw(m)
            for poly in e["polys"]:
                if poly and len(poly[0]) >= 3:
                    md.polygon(px(poly[0]), fill=255, outline=255)
                    for hole in poly[1:]:
                        if len(hole) >= 3:
                            md.polygon(px(hole), fill=0)
            cmap.paste(color, (0, 0), m)
        else:
            for poly in e["polys"]:
                if poly and len(poly[0]) >= 3:
                    draw.polygon(px(poly[0]), fill=color, outline=color)
    # Leave silk and outline pixels from the composite KiCad plot intact.
    diff = ImageChops.difference(view.crop(box), cop.crop(box)).convert("L")
    # Blend edges against paper to avoid a fringe in the original layer color.
    cmap.paste("white", (0, 0, w, h), ImageChops.invert(alpha))
    visible = ImageChops.subtract(alpha.point(lambda v: 255 if v else 0),
                                  diff.point(lambda v: 255 if v else 0))
    view.paste(cmap, box, visible)
    return view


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
        views = [colored_plot(p, layer) for p in (old, new)]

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
