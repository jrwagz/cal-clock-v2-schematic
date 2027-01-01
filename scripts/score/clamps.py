# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Copper used only by a discharge clamp. See docs/design-rule-checks.md."""

import math

from metrics import entry_shape
from parts import _build_net, _pad_cells
from scipy.sparse.csgraph import dijkstra
from shapely import get_parts, prepare

# Each millimetre adds about 14 V in the example in USBLC6-2 section 2.2.
LIMIT = 1.0
BUTTONS = (("SW1", "D5", "U3.4"), ("SW2", "D6", "U3.27"))
USB = (("J1.A7", "J1.B7", "U1.1", "U1.6", "U3.13"),
       ("J1.A6", "J1.B6", "U1.3", "U1.4", "U3.14"))


class Copper:
    def __init__(self, geometry, net):
        self.info = _build_net(geometry, net)
        self.graph = self.info["graph"]
        self.net = net

    def cells(self, pad):
        if not pad or pad["net"] != self.net:
            return []
        return list(_pad_cells(entry_shape(pad), pad["layer"], self.info))

    def distances(self, pad, **options):
        return dijkstra(self.graph, indices=self.cells(pad), min_only=True, **options)

    def branch(self, clamp, chip, contacts):
        """Follow each shortest button-to-chip path. Measure back to it from the clamp."""
        if not self.cells(chip) or not self.cells(clamp):
            return math.inf
        distance, previous, _ = self.distances(chip, return_predecessors=True)
        stub = self.distances(clamp)
        lengths = []
        for contact in contacts:
            cells = self.cells(contact)
            if not cells:
                return math.inf
            i = min(cells, key=distance.take)
            if not math.isfinite(distance[i]):
                return math.inf
            length = math.inf
            while i >= 0:
                length = min(length, stub[i])
                i = previous[i]
            lengths.append(length)
        return max(lengths)


def ground_paths(geometry):
    """Keep separate islands separate even when two grid points straddle a tiny gap."""
    ground = Copper(dict(geometry, layers=["F"]), "GND")
    vias = [e for e in geometry["copper"] if e["kind"] == "via" and e["layer"] == "F" and e["net"] == "GND"]
    islands = get_parts(ground.info.get("unions", {}).get("F"))
    prepare(islands)
    cache = {}

    def distance(pad):
        cells = ground.cells(pad)
        if not cells:
            return math.inf
        for i, island in enumerate(islands):
            if not island.intersects(entry_shape(pad)):
                continue
            if i not in cache:
                starts = [k for via in vias if island.intersects(entry_shape(via)) for k in ground.cells(via)]
                cache[i] = dijkstra(ground.graph, indices=starts, min_only=True) if starts else None
            return min(cache[i][cells]) if cache[i] is not None else math.inf
        return math.inf

    return distance


def usb_branch(geometry, pads):
    """Separate nets enter and leave U1. A connected pair has no side branch."""
    def connected(start, *ends):
        pad = pads.get(start)
        if not pad:
            return False
        net = Copper(geometry, pad["net"])
        if not net.cells(pad):
            return False
        dist = net.distances(pad)
        return all(any(math.isfinite(dist[i]) for i in net.cells(pads.get(end))) for end in ends)

    for a, b, pin, out, cpu in USB:
        if not connected(pin, a, b) or not connected(out, cpu):
            return math.inf
    return 0.0


def paths(geometry):
    """Yield reference, position, signal branch and ground path in mm."""
    copper = geometry.get("copper", [])
    pads = {e["name"]: e for e in copper if e["kind"] == "pad" and e["layer"] == "F"}
    refs = {name.split(".")[0] for name in pads}
    ground = None
    for source, ref, chip in (*BUTTONS, ("J1", "U1", None)):
        if source not in refs and ref not in refs:
            continue
        signal = pads.get(ref + ".1")
        anchor = signal or pads.get(source + (".A7" if chip is None else ".1"))
        at = entry_shape(anchor).centroid if anchor else None
        place = f"({at.x:.2f}, {at.y:.2f})" if at else "(unknown)"
        if ref not in refs:
            yield ref + " missing", place, math.inf, math.inf
            continue

        if ground is None:
            ground = ground_paths(geometry)
        back = ground(pads.get(ref + ".2"))
        if chip:
            contacts = [pads.get(source + suffix) for suffix in (".1", ".2")]
            branch = Copper(geometry, signal["net"]).branch(signal, pads.get(chip), contacts) if signal else math.inf
        else:
            branch = usb_branch(geometry, pads)
        yield ref, place, branch, back


def findings(geometry):
    def mm(value):
        return f"{value:.2f} mm" if math.isfinite(value) else "no path"

    for ref, place, branch, back in paths(geometry):
        if max(branch, back) > LIMIT + 1e-9:
            yield f"layout: {ref} at {place}: branch {mm(branch)}, ground {mm(back)}, need at most {LIMIT:g} mm each"
