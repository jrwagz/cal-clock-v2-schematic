# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Stage 1: strip the old copper, then draw the hand-placed copper.

Everything here is explicit geometry: USB, CC, VBUS, +5V, +3V3 trunk, ground
pours, LDO heat vias, and one or more vias for every GND pad. The grid router
(route.js) works around it. This is the file to edit when a part moves.

Usage (normally via run.py): critical.py in.kicad_pcb out.kicad_pcb
"""

import math
import sys

import pcbnew
from common import B_Cu, F_Cu, In1_Cu, In2_Cu, Board, T, xy

# Where each part was on the four-layer board, when the geometry below was drawn: x, y, rotation. The two-layer board
# has other places and does not use this file: see README.md, "This board: measure only". If one
# has moved, fix the geometry near it, then update this table.
DRAWN_FOR = {
    "J1": (39.4, 102.6, -90.0),
    "U1": (48.0, 102.6, 0.0),
    "F1": (55.4, 99.6, 0.0),
    "D1": (63.0, 99.6, 0.0),
    "C1": (54.0, 104.2, 0.0),
    "C2": (76.6, 100.4, 0.0),
    "C3": (64.0, 107.2, 0.0),
    "C4": (64.0, 116.0, 0.0),
    "C5": (64.0, 111.7, 0.0),
    "U2": (72.4, 112.4, 0.0),
    "R1": (47.6, 106.9, 0.0),
    "R2": (52.6, 107.6, 0.0),
    "U3": (87.9, 49.3, 0.0),
    "U4": (90.15, 70.89, 180.0),
    "U5": (90.15, 85.68, 180.0),
    "C7": (75.65, 45.95, 90.0),
    "C8": (75.5, 51.35, 90.0),
    "C9": (81.7, 68.65, 90.0),
    "C10": (83.4, 95.5, 90.0),
    "C12": (38.9, 109.9, 0.0),
    "R3": (75.7, 62.9, 90.0),
    "R5": (76.1, 67.7, 90.0),
    "R14": (81.1, 106.6, 0.0),
    "R15": (81.1, 115.3, 0.0),
    "D2": (40.9, 114.4, 0.0),
    "TP1": (38.8, 93.4, 0.0),
    "J2": (88.355, 95.67, 0.0),
}

# GND vias per pad. Parts not listed get one.
GND_VIAS = dict(C1=2, C2=4, C3=2, C4=2, D1=3, C8=2)
# These sit in a power pour, so their GND vias may pierce it.
IN_POUR = ("C2", "D1", "C3", "D3", "C10", "C4", "C5")

B = Board(sys.argv[1])
tr, via, zone = B.track, B.via, B.zone
for ref, want in DRAWN_FOR.items():
    f = B.fp[ref]
    now = (*xy(f.GetPosition()), f.GetOrientationDegrees())
    if max(abs(a - c) for a, c in zip(now, want)) > 0.001:
        print(f"WARNING: {ref} is at {now}, but critical.py was drawn for {want}")
B.clear_copper()

# USB-C to U1, no vias. D- joins its two connector pads behind the pad row, D+
# in front of it.
tr("USB_DN_CONN", 0.2, [(43.445, 101.85), (42.3, 101.85), (42.3, 102.85), (43.445, 102.85)])
tr("USB_DN_CONN", 0.2, [(43.445, 101.85), (45.9, 101.85), (46.1, 101.65), (46.862, 101.65)])
tr("USB_DP_CONN", 0.2, [(43.445, 102.35), (44.5, 102.35), (44.7, 102.55), (44.7, 103.15), (44.5, 103.35)])
tr("USB_DP_CONN", 0.2, [(43.445, 103.35), (46.2, 103.35), (46.4, 103.55), (46.862, 103.55)])
# USB pair U1 to U3: 0.30 mm wide, 0.20 mm gap (see impedance.py), all on F.Cu.
# It keeps that gap up to the U3 pads, then only D- turns, at 45 degrees.
# U1 has D- on pins 1/6 and D+ on 3/4 so that the pair arrives uncrossed.
USB_DN = [
    (49.138, 101.65),
    (50.35, 101.65),
    (50.85, 101.15),
    # V-shaped bump: adds the 1 mm that D- loses at the U3 split. A flat top
    # would run parallel to D+ and break the pair gap rule.
    (50.85, 101.1),
    (49.7, 99.95),
    (50.85, 98.8),
    (50.85, 96.4),
    (51.35, 95.9),
    (72.85, 95.9),
    (73.35, 95.4),
    (73.35, 60.55),
    (73.85, 60.05),
    (77.9, 60.05),
    (78.67, 59.28),
]
USB_DP = [
    (49.138, 103.55),
    (50.85, 103.55),
    (51.35, 103.05),
    (51.35, 96.607),
    (51.557, 96.4),
    (73.057, 96.4),
    (73.85, 95.607),
    (73.85, 60.757),
    (74.057, 60.55),
    (79.15, 60.55),
]
tr("USB_DN", 0.3, USB_DN)
tr("USB_DP", 0.3, USB_DP)
# CC resistors
tr("CC1", 0.2, [(43.445, 101.35), (44.85, 101.35), (45.2, 101.0)])
via("CC1", 45.2, 101.0)
tr("CC1", 0.2, [(45.2, 101.0), (45.95, 101.75), (45.95, 105.85), (45.2, 106.6)], B_Cu)
via("CC1", 45.2, 106.6)
tr("CC1", 0.2, [(45.2, 106.6), (45.5, 106.9), (46.6, 106.9)])
tr("CC2", 0.2, [(43.445, 104.35), (49.7, 104.35), (51.6, 106.25), (51.6, 107.6)])
# VBUS: J1 to F1. It passes under the USB pair on B.Cu.
for x, y in [
    (47.0, 97.7),
    (48.0, 97.7),
    (49.0, 97.7),
    (50.0, 97.7),
    (47.0, 98.7),
    (48.0, 98.7),
    (49.0, 98.7),
    (50.0, 98.7),
    (47.6, 105.15),
    (48.4, 105.15),
    (49.2, 105.15),
    (46.8, 105.15),
    (50.1, 102.6),
    (52.55, 97.6),
    (52.55, 98.5),
    (52.55, 99.4),
    (52.55, 100.3),
    (52.55, 101.2),
    (52.4, 102.2),
    (53.3, 102.2),
    (54.2, 102.2),
]:
    via("VBUS_RAW", x, y)
tr("VBUS_RAW", 0.4, [(49.138, 102.6), (50.1, 102.6)])
P_VF = [
    (42.8, 99.8),
    (44.7, 99.8),
    (45.2, 99.3),
    (45.2, 96.95),
    (50.4, 96.95),
    (50.4, 101.05),
    (46.0, 101.05),
    (45.6, 100.5),
    (42.8, 100.5),
]
P_VL = [(42.8, 104.72), (49.55, 104.72), (49.9, 105.1), (49.9, 105.75), (42.8, 105.4)]
P_VR = [(51.95, 96.95), (54.6, 96.95), (54.6, 102.8), (53.6, 105.0), (51.95, 105.0)]
P_VB = [(46.3, 96.95), (54.6, 96.95), (54.6, 102.8), (53.0, 105.9), (46.3, 105.9)]
zone("VBUS_J1", "VBUS_RAW", F_Cu, P_VF, 5, clearance=0.2)
zone("VBUS_J1_LOW", "VBUS_RAW", F_Cu, P_VL, 5, clearance=0.2)
zone("VBUS_F1", "VBUS_RAW", F_Cu, P_VR, 5, clearance=0.2)
zone("VBUS_B", "VBUS_RAW", B_Cu, P_VB, 5)
# +5V: F1 to J2 on F.Cu, with branches to U4/U5, D2 and the TP1 bench input.
P_5 = [
    (56.8, 96.8),
    (81.6, 96.8),
    (81.6, 95.6),
    (84.25, 95.6),
    (84.25, 91.0),
    (86.85, 91.0),
    (86.85, 92.9),
    (90.25, 92.9),
    (90.25, 91.0),
    (96.05, 91.0),
    (96.05, 92.1),
    (94.7, 94.2),
    (94.7, 105.6),
    (83.6, 105.6),
    (81.0, 107.5),
    (79.3, 107.5),
    (79.3, 105.6),
    (70.5, 105.6),
    (70.5, 111.0),
    (67.8, 111.0),
    (66.2, 108.6),
    (61.2, 108.6),
    (61.2, 104.0),
    (56.8, 104.0),
]
zone("5V", "+5V", F_Cu, P_5, 4, spoke=1.0)
tr("+5V", 0.8, [(90.15, 93.6), (90.15, 77.0), (89.75, 76.605)])
tr("+5V", 0.5, [(94.8, 76.605), (85.5, 76.605)])
# C9 has no room beside U4's VCC pin, so a wide B.Cu track with two vias at each
# end keeps the inductance low.
tr("+5V", 0.6, [(85.5, 76.605), (85.5, 78.1), (84.8, 78.1)])
for x, y in [(85.5, 78.1), (84.8, 78.1), (81.3, 71.0), (82.0, 71.0)]:
    via("+5V", x, y)
tr("+5V", 1.0, [(85.3, 78.1), (84.8, 78.1), (83.1, 76.4), (83.1, 72.1), (82.0, 71.0), (81.3, 71.0)], B_Cu)
tr("+5V", 0.8, [(81.7, 69.6875), (81.7, 71.0)])
tr("+5V", 0.6, [(62.0, 107.6), (60.2, 109.4), (43.2, 109.4), (41.4, 111.2), (37.862, 111.2)])
tr("+5V", 0.6, [(37.862, 109.9), (37.862, 111.2), (38.45, 111.788), (38.45, 112.75)])
for x in (58.0, 58.9, 59.8):
    via("+5V", x, 97.4)
P_5B = [(37.9, 95.3), (60.5, 95.3), (60.5, 98.0), (57.4, 98.0), (56.4, 96.65), (37.9, 96.65)]
zone("5V_BENCH", "+5V", B_Cu, P_5B, 5)
tr("+5V", 1.0, [(38.8, 93.4), (38.8, 95.9)])
via("+5V", 38.8, 95.7)
via("+5V", 38.8, 94.8)
tr("+5V", 1.0, [(38.8, 94.8), (38.8, 95.9)], B_Cu)
# +3V3: pour at the LDO, then a 1.0 mm B.Cu trunk up to the module.
P_3 = [(61.3, 110.7), (63.75, 110.7), (63.75, 113.6), (70.5, 113.6), (72.9, 115.3), (72.9, 117.3), (61.3, 117.3)]
zone("3V3", "+3V3", F_Cu, P_3, 4, spoke=0.8)
for y in (115.3, 116.1, 116.9):
    via("+3V3", 71.3, y)
    via("+3V3", 72.1, y)
tr("+3V3", 0.8, [(69.25, 114.7), (71.3, 116.1), (72.1, 116.1)])
tr("+3V3", 0.8, [(69.25, 114.4), (62.438, 114.4), (62.438, 116.0)])
tr("+3V3", 0.8, [(62.438, 114.4), (62.962, 111.7)])
tr("+3V3", 1.0, [(71.7, 116.9), (71.7, 109.5), (75.4, 105.8), (75.4, 48.33)], B_Cu)
tr("+3V3", 0.5, [(72.1, 116.9), (77.8, 116.9), (78.9, 115.8), (80.1, 115.3)])
# C7, C8 and R3 each have a via just below their +3V3 pad.
via("+3V3", 75.4, 48.33, inner_pads=False)
via("+3V3", 75.4, 54.33)
# Second via for U3 and C7, a backup for the one at (75.4, 48.33). Their inner pads
# would be 0.013 mm apart, so both go without. The B.Cu track is 0.6 mm wide because
# 1.0 mm would come too close to UART_RX.
via("+3V3", 74.85, 48.6, inner_pads=False)
tr("+3V3", 0.6, [(75.4, 48.6), (74.85, 48.6)], B_Cu)
tr("+3V3", 0.6, [(74.85, 48.6), (75.4, 48.33)])
tr("+3V3", 0.6, [(75.4, 48.33), (75.65, 48.08), (75.65, 46.9875), (77.33, 45.31), (79.15, 45.31)])
tr("+3V3", 0.6, [(75.4, 54.33), (75.5, 54.23), (75.5, 52.9125)])
via("+3V3", 75.4, 65.3)
tr("+3V3", 0.4, [(75.4, 65.3), (75.7, 65.0), (75.7, 63.9)])
via("+3V3", 74.75, 68.7)
tr("+3V3", 0.4, [(74.75, 68.7), (76.1, 68.7)])
tr("+3V3", 0.4, [(74.75, 68.7), (75.4, 68.7)], B_Cu)


def gnd_vias(ref, num):
    """Put GND vias as close as possible to each GND pad with this number."""
    count, width = GND_VIAS.get(ref, 1), 0.5
    for q in B.fp[ref].Pads():
        if q.GetNetname() != "GND" or q.GetNumber() != num or q.GetDrillSize().x:
            continue
        bb = q.GetBoundingBox()
        cx, cy = xy(q.GetPosition())
        hw, hh = T(bb.GetWidth()) / 2, T(bb.GetHeight()) / 2
        w = min(width, 2 * min(hw, hh))
        spots = []
        for i in range(-36, 37):
            for j in range(-36, 37):
                dx, dy = i * 0.1, j * 0.1
                gap = math.hypot(max(0, abs(dx) - hw), max(0, abs(dy) - hh))
                if 0.5 <= gap <= 2.2:
                    spots.append((gap + 0.02 * math.hypot(dx, dy), cx + dx, cy + dy))
        n = 0
        for _, x, y in sorted(spots):
            if B.gnd_via_fits(x, y, avoid_pours=ref not in IN_POUR) and B.gnd_track_fits(cx, cy, x, y, w):
                via("GND", x, y)
                tr("GND", w, [(cx, cy), (x, y)])
                n += 1
                if n >= count:
                    break
        if n < count:
            print(f"GND vias at {ref}.{num}: {n} of {count} fit")


# J1, J2, J4: plated holes. U1, U2: drawn by hand below. U3.41 has its own vias.
for ref, f in sorted(B.fp.items()):
    if ref in ("J1", "J2", "J4", "U1", "U2", "H1", "H2", "H3"):
        continue
    nums = dict.fromkeys(q.GetNumber() for q in f.Pads() if q.GetNetname() == "GND")
    for num in nums:
        if (ref, num) != ("U3", "41"):
            gnd_vias(ref, num)
via("GND", 47.75, 102.6)
tr("GND", 0.4, [(46.862, 102.6), (47.75, 102.6)])  # U1, under the body
# USB-C ground pads
for x, y in [(44.35, 98.3), (44.35, 97.3), (44.2, 107.7), (43.3, 108.5), (44.4, 108.6)]:
    if B.gnd_via_fits(x, y):
        via("GND", x, y)
    else:
        print("J1 via no", x, y)
# U2: heat spreading around the tab
via("GND", 67.6, 112.4)
tr("GND", 0.8, [(67.6, 112.4), (69.25, 112.4)])
for x, y in [
    (77.2, 110.8),
    (77.2, 111.7),
    (77.2, 112.6),
    (77.2, 113.5),
    (78.2, 110.8),
    (78.2, 111.7),
    (78.2, 112.6),
    (78.2, 113.5),
    (74.4, 109.7),
    (75.3, 109.7),
    (76.2, 109.7),
    (77.1, 109.7),
    (74.6, 115.1),
    (75.5, 115.1),
    (76.4, 115.1),
]:
    if B.gnd_via_fits(x, y):
        via("GND", x, y)
    else:
        print("U2 via no", x, y)
tr("GND", 2.0, [(75.55, 112.4), (77.7, 112.4)])

# Ground: pours on the outer layers, unbroken planes on both inner layers.
for layer, name in ((F_Cu, "GND_F"), (In1_Cu, "GND_L2"), (In2_Cu, "GND_L3"), (B_Cu, "GND_B")):
    zone(name, "GND", layer, B.ol, 0, min_width=0.2, clearance=0.2 if layer in (F_Cu, B_Cu) else 0.25)
B.b.SetLayerType(In1_Cu, pcbnew.LT_POWER)
B.b.SetLayerType(In2_Cu, pcbnew.LT_POWER)
B.save(sys.argv[2])
