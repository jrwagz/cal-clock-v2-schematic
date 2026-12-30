# SPDX-License-Identifier: CERN-OHL-P-2.0
"""How each pad joins the pour of its own net, measured in the filled copper. Used by check.py.

Usage: KiCad's Python, pad_copper.py calclock.kicad_pcb    prints one line per finding, nothing if all is well

It refills the pours first, so the .kicad_dru must be beside the board under the same name.
Not covered: a pad that needs a relief and has no spoke at all (KiCad joins it by a track), and pads on wide tracks.
"""

import sys

import pcbnew
from pcbnew import FromMM as F
from pcbnew import ToMM as T

# Pads that must be solid, and why. Every other pad in a pour must have a thermal relief.
SOLID = {
    **dict.fromkeys(("J1.A1", "J1.A9", "J1.A12", "J1.B1", "J1.B4", "J1.B12"), "USB-C supply and return"),
    **dict.fromkeys(("F1.1", "F1.2", "D1.1", "C2.1", "C1.1", "R18.1", "R18.2"), "5 V power path"),
    **dict.fromkeys(("U2.1", "U2.2"), "LDO current and heat"),
    "U3.41": "radio module ground pad",
}
# Pads that no pour may touch: U7 senses at the shunt R18, and only a track from there may reach it. The no-fill areas
# U7_SENSE_P and U7_SENSE_N keep the pours away. Not covered: a pour that touches such a track on its way.
POUR_FREE = dict.fromkeys(("U7.3", "U7.4"), "current sensor, joins R18 by its own track")
SMALL = ("_0402_", "_0603_", "_0805_", "_1206_")
UNEVEN_OK = {"C1"}  # the rule "power path solid" includes it, and its VBUS pour is small


def widths(pad, layer, zone):
    """Width in mm of each piece of the pour that crosses a line 0.15 mm outside the pad, in the 0.3 mm thermal gap."""
    cut, inner = pcbnew.SHAPE_POLY_SET(), pcbnew.SHAPE_POLY_SET()
    pad.TransformShapeToPolygon(cut, layer, F(0.155), F(0.002), pcbnew.ERROR_INSIDE)
    pad.TransformShapeToPolygon(inner, layer, F(0.145), F(0.002), pcbnew.ERROR_INSIDE)
    cut.BooleanSubtract(inner)  # a band 0.01 mm wide, so area / 0.01 = width
    cut.BooleanIntersection(zone.GetFilledPolysList(layer))
    holes = lambda i: sum(cut.Hole(i, h).Area() for h in range(cut.HoleCount(i)))
    pieces = [(cut.Outline(i).Area() - holes(i)) / 1e12 / 0.01 for i in range(cut.OutlineCount())]
    return [w for w in pieces if w > 0.05]


def touches(pad, layer, zone):
    shape = pcbnew.SHAPE_POLY_SET()
    pad.TransformShapeToPolygon(shape, layer, F(0.005), F(0.002), pcbnew.ERROR_INSIDE)
    shape.BooleanIntersection(zone.GetFilledPolysList(layer))
    return shape.OutlineCount() > 0


def check(b):
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    zones = [z for z in b.Zones() if not z.GetIsRuleArea()]
    out, missing = set(), {**SOLID, **POUR_FREE}
    for f in b.GetFootprints():
        solid_pads = []
        for pad in f.Pads():
            who, joints = f"{f.GetReference()}.{pad.GetNumber()}", []
            missing.pop(who, None)
            for z in zones:
                for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
                    if z.GetNetCode() != pad.GetNetCode() or not (z.IsOnLayer(layer) and pad.IsOnLayer(layer)):
                        continue
                    if who in POUR_FREE and touches(pad, layer, z):
                        out.add(f"{who} touches the pour {z.GetZoneName()} on {b.GetLayerName(layer)}, must not: {POUR_FREE[who]}")
                    if w := widths(pad, layer, z):
                        solid = max(w) > 1.3 * T(z.GetThermalReliefSpokeWidth())  # wider than any spoke
                        joints.append(solid)
                        where = f"in {z.GetZoneName()} on {b.GetLayerName(layer)}"
                        if solid and who not in SOLID:
                            out.add(f"{who} is solid {where}, needs a thermal relief")
                        if not solid and who in SOLID:
                            out.add(f"{who} has a thermal relief {where}, must be solid: {SOLID[who]}")
            if who in SOLID and not joints:
                out.add(f"{who} touches no pour, must be solid: {SOLID[who]}")
            solid_pads.append(any(joints))
        if any(s in f.GetFPIDAsString() for s in SMALL) and f.GetReference() not in UNEVEN_OK:
            if len(solid_pads) == 2 and solid_pads[0] != solid_pads[1]:
                out.add(f"{f.GetReference()} has one solid pad: uneven heat, it can stand up in the oven")
    return sorted(out) + [f"{who} is not on the board: {missing[who]}" for who in sorted(missing)]


if __name__ == "__main__":
    print("\n".join(check((pcbnew.LoadBoard(sys.argv[1]) or sys.exit(f"KiCad cannot load {sys.argv[1]}")))))
