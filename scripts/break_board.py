# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Break a COPY of the board in one place for each rule. Used only by check.py.

Usage: break_board.py copy-of-calclock.kicad_pcb   (overwrites it)

Coordinates are KiCad sheet mm. Each block names the rule that it breaks. When
you add a rule to calclock.kicad_dru, add a break here if check.py reports it dead.
"""

import sys

import copper_paths
import pcbnew
from pcbnew import FromMM as F
from pcbnew import ToMM as T

b = pcbnew.LoadBoard(sys.argv[1]) or sys.exit(f"KiCad cannot load {sys.argv[1]}")
fp = {f.GetReference(): f for f in b.GetFootprints()}
net = lambda n: next(v for k, v in b.GetNetsByName().items() if str(k).lstrip("/") == n)
V = lambda x, y: pcbnew.VECTOR2I(F(x), F(y))


def track(name, layer, x0, y0, x1, y1, w=0.25):
    t = pcbnew.PCB_TRACK(b)
    t.SetNet(net(name))
    t.SetLayer(layer)
    t.SetStart(V(x0, y0))
    t.SetEnd(V(x1, y1))
    t.SetWidth(F(w))
    b.Add(t)


def via(x, y, d=0.6, name="GND"):
    v = pcbnew.PCB_VIA(b)
    v.SetNet(net(name))
    v.SetPosition(V(x, y))
    v.SetDrill(F(0.3))
    v.SetWidth(F(d))
    b.Add(v)


def spot(item):
    return round(T(item.GetPosition().x), 3), round(T(item.GetPosition().y), 3)


def pad(ref, num):
    p = fp[ref].FindPadByNumber(num).GetPosition()
    return T(p.x), T(p.y)


# power path solid, for R18. Its pads are set to solid, and a pad's own setting wins over the rule.
# So take that setting away: the rule alone must then fill each pour as before.
def pours(connection):
    for p in fp["R18"].Pads():
        p.SetLocalZoneConnection(connection)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    return {z.GetNetname(): z.GetFilledArea() for z in b.Zones() if z.GetZoneName() in ("5V", "5V_PANEL")}


solid, ruled = pours(pcbnew.ZONE_CONNECTION_FULL), pours(pcbnew.ZONE_CONNECTION_INHERITED)
for p in fp["R18"].Pads():
    if solid[p.GetNetname()] == ruled[p.GetNetname()]:
        print(f"power path solid: R18 pad {p.GetNumber()}")
# check.py, PADS: a pad set to thermal by hand
fp["R18"].FindPadByNumber("1").SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_THERMAL)
# pad_copper.py: a hand-soldered pin and one end of a chip capacitor without a relief, a power pad without its pour
for ref, num, connection in (("J4", "4", "FULL"), ("C5", "2", "FULL"), ("F1", "2", "NONE")):
    fp[ref].FindPadByNumber(num).SetLocalZoneConnection(getattr(pcbnew, f"ZONE_CONNECTION_{connection}"))
fp["D1"].FindPadByNumber("1").SetNumber("9")  # and a pad of its list that is gone
# and the pours back at the current sensor: without its no-fill areas, and with pin 4 moved down to the edge of its pour
for z in b.Zones():
    if z.GetZoneName().startswith("U7_SENSE_"):
        z.SetDoNotAllowZoneFills(False)
fp["U7"].FindPadByNumber("4").Move(V(0, 1.6))

# and a via of the same net with its hole 0.05 mm from the pad: DRC allows it
x, y = pad("C14", "2")
via(x, y + 0.725 + 0.15 + 0.05)

# copper_paths.py: one +5V via left where there were two. Before the breaks below, which open the whole path.
twin = next(t for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and spot(t) == (82.5, 65.05))
b.Remove(twin)
print("\n".join(copper_paths.supply(b)))
b.Add(twin)

# score/gate.py: C2 keeps one ground via. The others stand where they were, but no copper joins them to the pad.
x, y = pad("C2", "2")
stubs = [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and fp["C2"].FindPadByNumber("2").HitTest(t.GetStart())]
# Keep the rightmost via so moving its neighbour left separates them.
stubs.sort(key=lambda t: (t.GetEnd().x, t.GetEnd().y), reverse=True)
kept = stubs[0].GetEnd()
for t in stubs[1:]:
    b.Delete(t)
for t in b.GetTracks():  # the via beside the kept one touches it
    if t.GetClass() == "PCB_VIA" and 0 < (t.GetPosition() - kept).EuclideanNorm() < F(0.65):
        t.Move(V(-0.2, 0))
bare = pcbnew.ZONE(b)
bare.SetIsRuleArea(True)
bare.SetLayer(pcbnew.F_Cu)
bare.SetDoNotAllowZoneFills(True)
for ban in (bare.SetDoNotAllowTracks, bare.SetDoNotAllowVias, bare.SetDoNotAllowPads, bare.SetDoNotAllowFootprints):
    ban(False)
bare.AddPolygon(pcbnew.VECTOR_VECTOR2I([V(x + dx, y + dy) for dx, dy in ((-2.2, -1.8), (2.2, -1.8), (2.2, 1.8), (-2.2, 1.8))]))
b.Add(bare)

# via ring, via hole spacing; also the logo keepout
via(123, 106, d=0.5)
via(123, 106.5)
# serial number keepout
via(42.7, 82.5)
# antenna keepout in U3
track("GND", pcbnew.F_Cu, 85, 38, 92, 38)
# component hole ring
fp["J2"].FindPadByNumber("1").SetSize(pcbnew.F_Cu, V(1.8, 1.8))
# component hole spacing, and J4 position on the panel
x, y = pad("J4", "3")
fp["J4"].FindPadByNumber("1").SetPosition(V(x, y - 1.3))
# silkscreen text
fp["R1"].Reference().SetTextSize(pcbnew.VECTOR2I(F(0.8), F(0.8)))
# body gap, hand-solder pad gap
x, y = T(fp["R3"].GetPosition().x), T(fp["R3"].GetPosition().y)
fp["R5"].SetPosition(V(x, y + 4))
# body gap, tall or hot-air parts: C9 closer to U4
fp["C9"].Move(V(-0.5, 0))
# USB pair skew and uncoupled length: a long detour on one side
for t in list(b.GetTracks()):
    # A horizontal run would double back on itself when shifted left.
    if t.GetNetname().lstrip("/") == "USB_DN" and T(t.GetLength()) > 25 and t.GetStart().x == t.GetEnd().x:
        (x0, y0), (x1, y1) = [(T(p.x), T(p.y)) for p in (t.GetStart(), t.GetEnd())]
        b.Delete(t)
        for a, c in (((x0, y0), (x0 - 3, y0)), ((x0 - 3, y0), (x1 - 3, y1)), ((x1 - 3, y1), (x1, y1))):
            track("USB_DN", pcbnew.F_Cu, *a, *c, 0.3)
        break
# HUB_CLK and 5V track spacing: short tracks 0.325 from the longest clock track.
# Several, because KiCad may report only a short for one that also hits a pad.
clk = max((t for t in b.GetTracks() if t.GetNetname().lstrip("/") == "HUB_CLK_BUF"), key=lambda t: t.GetLength())
(x0, y0), (x1, y1) = [(T(p.x), T(p.y)) for p in (clk.GetStart(), clk.GetEnd())]
assert abs(x0 - x1) < 0.01, "the longest clock track is no longer vertical"
for i in range(int(abs(y1 - y0) / 2)):
    y = min(y0, y1) + 2 * i + 0.5
    for dx in (-0.55, 0.55):
        track("UART_RX", pcbnew.F_Cu, x0 + dx, y, x0 + dx, y + 0.5)
# screw head, on each layer: +3V3 2.4 from the centre of H3
x, y = spot(fp["H3"])
for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
    track("+3V3", layer, x + 2.4, y - 0.4, x + 2.4, y + 0.4)
# missing courtyard
for g in list(fp["R2"].GraphicalItems()):
    if g.GetLayer() == pcbnew.F_CrtYd:
        fp["R2"].Delete(g)
# panel_check.py: insert position, panel side, edge gap, edge position, pin tail
fp["SW1"].Move(V(0.3, 0))
fp["J2"].FindPadByNumber("4").SetPosition(V(100.3, 105.5))
fp["H1"].Move(V(0.5, 0))
fp["R8"].Flip(fp["R8"].GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
fp["R12"].SetPosition(V(47.6, 117))
fp["C1"].Move(V(0, 5.06))  # within JLCPCB's 2.5 mm, and not in NEAR_EDGE
fp["C8"].SetOrientationDegrees(90)  # end-on to the top edge

# copper_paths.py: a duplicate, a second way, a loose ground track, a thin 3.3 V path. DRC: a stub, a via on one layer
b.Add(clk.Duplicate())
for a, c in (((90.905, 63), (91.4, 63)), ((91.4, 63), (91.4, 66)), ((91.4, 66), (90.905, 66))):
    track("HUB_LAT_MCU", pcbnew.F_Cu, *a, *c, 0.2)
track("GND", pcbnew.F_Cu, 45, 53, 48, 53)
track("BOOT_IO0", pcbnew.F_Cu, 113.53, 58.5, 114.1, 58.5, 0.2)
via(113.53, 60, name="BOOT_IO0")
for t in list(b.GetTracks()):
    name = t.GetNetname().lstrip("/")
    if name == "+3V3" and t.GetClass() == "PCB_TRACK" and T(t.GetWidth()) == 0.8 and T(t.GetLength()) > 7:
        t.SetWidth(F(0.3))

# The BOOT line still works, but its clamp sits at the end of a long branch.
fp["D6"].Move(V(-3, 0))
track("BOOT_IO0", pcbnew.F_Cu, 109.95, 56.5, 112.95, 56.5, 0.2)

b.Save(sys.argv[1])
