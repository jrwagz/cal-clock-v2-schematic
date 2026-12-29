# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Stage 4: add GND return vias at layer changes and stitching vias, then fill.

Usage (normally via run.py): stitch.py in.kicad_pcb out.kicad_pcb [--avoid-names]
--avoid-names puts no via under a printed name
"""

import math
import sys

from common import Board, is_via, xy

RETURN_MAX = 2.4  # furthest a return via may be from the signal via it serves
EDGE_PITCH = 5.0  # minimum spacing to other GND vias along the board edge
FIELD_PITCH = 4.5  # same, for the interior

B = Board(sys.argv[1])
if "--avoid-names" in sys.argv:
    B.avoid_names()
holes = [(p[8], p[9]) for p in B.pads if p[4] == "GND" and p[7]]


def gnd():
    return [(x, y) for x, y, n in B.vias if n == "GND"] + holes


def nearest(p):
    return min(math.dist(p, g) for g in gnd())


def fits(x, y):
    return B.gnd_via_fits(x, y, clear=0.21, track_extra=0.1, own_pad=0.2)


ring = sorted((math.hypot(i, j) * 0.2, i * 0.2, j * 0.2) for i in range(-12, 13) for j in range(-12, 13))
counts, missing = [len(gnd())], []
# Sorted, because KiCad orders items by random UUID.
served = sorted((*xy(t.GetPosition()), t.GetNetname()) for t in B.b.GetTracks() if is_via(t))
for x, y, net in served:
    if net in ("GND", "+5V", "+5V_PANEL", "VBUS_RAW"):
        continue
    if nearest((x, y)) < 1.6:
        continue
    for r, dx, dy in ring:
        if 0.8 <= r <= RETURN_MAX and fits(x + dx, y + dy):
            B.via("GND", x + dx, y + dy)
            break
    else:
        missing.append(f"{net} ({x:.1f}, {y:.1f})")
counts.append(len(gnd()))
for line in B.rings:
    for (x0, y0), (x1, y1) in zip(line, line[1:] + line[:1]):
        length = math.dist((x0, y0), (x1, y1))
        k = int(length / 2)
        for i in range(k + 1):
            # 1 mm in from the edge; the outline runs clockwise on screen
            x = x0 + (x1 - x0) * i / k - (y1 - y0) / length
            y = y0 + (y1 - y0) * i / k + (x1 - x0) / length
            if fits(x, y) and nearest((x, y)) > EDGE_PITCH:
                B.via("GND", x, y)
counts.append(len(gnd()))
left, top = min(p[0] for p in B.ol), min(p[1] for p in B.ol)
right, bottom = max(p[0] for p in B.ol), max(p[1] for p in B.ol)
for i in range(int((right - left) / 6.3) + 1):
    for j in range(int((bottom - top) / 6.3) + 1):
        x, y = left + 3 + 6.3 * i, top + 3 + 6.3 * j
        for _, dx, dy in ring:
            if fits(x + dx, y + dy):
                if nearest((x + dx, y + dy)) > FIELD_PITCH:
                    B.via("GND", x + dx, y + dy)
                break
counts.append(len(gnd()))
print(
    f"GND vias: {counts[0]} at pads and in plated holes, then {counts[1] - counts[0]} return, "
    f"{counts[2] - counts[1]} edge, {counts[3] - counts[2]} interior"
)
print(f"No new return via fits within {RETURN_MAX} mm of:", ", ".join(missing) or "none")
B.save(sys.argv[2], fill=True)
