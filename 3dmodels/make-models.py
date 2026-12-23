#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["cadquery==2.5.2"]
# ///
"""Write the simplified STEP models in this folder. Sources: README.md.

Run only when a dimension changes: `uv run 3dmodels/make-models.py`.
Axes are KiCad model axes in mm: footprint x, minus footprint y, height.
"""
from pathlib import Path

import cadquery as cq

HERE = Path(__file__).parent
METAL, BLACK, WHITE, BRASS, GREEN, PANEL = (
    cq.Color(*c) for c in [(.75, .75, .77), (.08, .08, .08), (.92, .9, .84),
                           (.8, .65, .3), (.1, .4, .2), (.2, .45, .8)])


def box(x0, x1, y0, y1, z0, z1):
    """Box from footprint coordinates (y down) and height above the board."""
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, -y1, z0))


def cyl(x, y, d, z0, z1):
    return cq.Workplane("XY").circle(d / 2).extrude(z1 - z0).translate((x, -y, z0))


def save(name, *parts):
    a = cq.Assembly(name=name)
    for shape, color in parts:
        a.add(shape, color=color)
    a.export(str(HERE / f"{name}.step"))
    b = a.toCompound().BoundingBox()
    print(f"{name}: {b.xlen:.2f} x {b.ylen:.2f} mm, z {b.zmin:.2f} to {b.zmax:.2f}")


# J1. Shell 8.94 x 7.30 (footprint F.Fab) x 3.26, opening 8.34 x 2.56.
save("USB_C_HRO_TYPE-C-31-M-12",
     (box(-4.47, 4.47, -3.65, 3.65, 0, 3.26).cut(box(-4.17, 4.17, -2, 3.65, .35, 2.91)), METAL),
     (box(-3.3, 3.3, -2, 2.9, 1.28, 1.98), BLACK))

# J2. Wafer 15.78 x 3.2 x 8.5, latch 9.4 deep; 1.14 square posts.
# Post height 4.8 and latch thickness 1.7 are scaled from the drawing.
posts = cq.Workplane("XY")
for i in range(4):
    x = 3.96 * i
    posts = posts.union(box(x - .57, x + .57, -.57, 14.9, 4.23, 5.37))
    posts = posts.union(box(x - .57, x + .57, -.57, .57, -3.4, 4.23))
save("JST_VH_B4PS-VH",
     (box(-1.95, 13.83, 4, 7.2, 0, 8.5).union(box(-.9, 12.78, 4, 13.4, 6.8, 8.5)).cut(posts), WHITE),
     (posts, BRASS))

# F1. 4.55 x 3.24 nominal; height is the 1.50 maximum.
save("Fuse_1812_SMD1812P300TF",
     (box(-1.8, 1.8, -1.62, 1.62, 0, 1.5), GREEN),
     (box(-2.275, -1.8, -1.62, 1.62, 0, 1.5), METAL),
     (box(1.8, 2.275, -1.62, 1.62, 0, 1.5), METAL))

# SW1. Body 4.5 x 2.56 x 3.3; 2.0 mm button, 0.84 long, centred 1.7 high.
save("SW_Alps_SKRTLAE010",
     (box(-2.25, 2.25, -1.35, 1.21, 0, 3.3), METAL),
     (cq.Workplane("XZ").circle(1).extrude(.84).translate((0, -1.21, 1.7)), BLACK))

# SW2, SW3. 5.1 square x 0.9, step to 1.2, 2.0 mm button to 1.5.
save("SW_XKB_TS-1187A-B-A-B",
     (box(-2.55, 2.55, -2.55, 2.55, 0, .9).edges("|Z").chamfer(1).union(
         box(-1.85, 1.85, -1.85, 1.85, .9, 1.2)), METAL),
     (cyl(0, 0, 2, 1.2, 1.5), BRASS),
     *[(box(x0, x0 + 1, y - .25, y + .25, 0, .3), METAL)
       for x0 in (-3.25, 2.25) for y in (-1.85, 1.85)])

# U6. Top-view mounting: 6.8 x 3.0 x 2.35. Dark spot marks the sensitive area.
save("Vishay_VEML7700-TT",
     (box(-3.4, 3.4, -2.5, .5, 0, 2.35).cut(cyl(0, -1.45, .8, 2.25, 2.35)), WHITE),
     (cyl(0, -1.45, .8, 2.25, 2.3), BLACK))

# Review aid only, not on the board: 160 x 80 x 14.5 HUB75 panel. Origin is the
# panel's top-left corner seen from behind, at its rear face.
save("panel-160x80", (box(0, 160, 0, 80, -14.5, 0), PANEL))
