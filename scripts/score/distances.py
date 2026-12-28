# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Checklist distances and lengths from geometry JSON, as information only."""

import copy
import math
from collections import defaultdict

from shapely.geometry import LinearRing, LineString, Point, box
from shapely.ops import unary_union

import metrics
import parts

FAST_NETS = frozenset(
    {
        "USB_DP",
        "USB_DN",
        "USB_DP_CONN",
        "USB_DN_CONN",
        "HUB_CLK",
        "HUB_CLK_BUF",
        "HUB_CLK_MCU",
        "HUB_LAT",
        "HUB_LAT_MCU",
    }
)
CLOCK_NETS = ("HUB_CLK_MCU", "HUB_CLK_BUF", "HUB_CLK")


def _track_line(track):
    pts = [tuple(point) for point in track.get("pts") or []]
    if len(pts) < 2:
        return None
    return LineString(pts)


def _track_length(track):
    pts = track.get("pts") or []
    total = 0.0
    for a, b in zip(pts, pts[1:]):
        total += math.hypot(b[0] - a[0], b[1] - a[1])
    return total


def _half_width(track):
    return float(track.get("w") or 0.0) / 2.0


def _board_boundary(geometry):
    rings = []
    outline = geometry.get("outline") or []
    if len(outline) >= 3:
        rings.append(LinearRing([tuple(point) for point in outline]))
    for hole in geometry.get("holes") or []:
        if len(hole) >= 3:
            rings.append(LinearRing([tuple(point) for point in hole]))
    if not rings:
        return None
    return unary_union(rings)


def _gnd_hole_coords(geometry):
    holes = {}
    for entry in geometry.get("copper") or []:
        if entry.get("net") != "GND" or not entry.get("hole"):
            continue
        at = entry.get("at")
        if at is None or len(at) < 2:
            continue
        key = (float(at[0]), float(at[1]))
        holes[key] = key
    return sorted(holes)


def _gnd_hole_points(geometry):
    return [Point(coord) for coord in _gnd_hole_coords(geometry)]


def _signal_vias(geometry):
    vias = {}
    for entry in geometry.get("copper") or []:
        net = entry.get("net") or ""
        if entry.get("kind") != "via" or not net or net in metrics.POWER_NETS:
            continue
        at = entry.get("at")
        if at is None or len(at) < 2:
            continue
        key = (net, float(at[0]), float(at[1]))
        vias[key] = key
    return [vias[key] for key in sorted(vias)]


def _pad_ref(name):
    return name.split(".", 1)[0]


def _antenna_box(geometry):
    module = geometry.get("module")
    outline = geometry.get("outline") or []
    if not module or len(module) < 4 or len(outline) < 3:
        return None
    top = min(float(point[1]) for point in outline)
    x0, x1 = sorted((float(module[0]), float(module[2])))
    y0, y1 = sorted((float(module[1]), float(module[3])))
    bottom = min(y1, top)
    if bottom <= y0:
        return None
    return box(x0, y0, x1, bottom)


def signal_via_to_ground(geometry):
    """Largest distance from a signal via to the nearest GND hole."""
    vias = _signal_vias(geometry)
    if not vias:
        return 0, ""
    holes = _gnd_hole_points(geometry)
    if not holes:
        return None, ""
    best = None
    for net, x, y in vias:
        point = Point(x, y)
        distance = min(point.distance(hole) for hole in holes)
        if best is None or distance > best[0] + 1e-12:
            best = (distance, net)
    return best


def ground_to_ground_via(geometry):
    """Largest distance on a 0.5 mm grid with GND on both outer layers to a GND hole."""
    layers = list(geometry.get("layers") or [])
    facing = geometry.get("facing") or {}
    if facing:
        outer = list(dict.fromkeys(facing))
    elif len(layers) >= 2:
        outer = [layers[0], layers[-1]]
    else:
        outer = layers[:]
    if len(outer) < 2:
        return None, ""
    copper = geometry.get("copper") or []

    def layer_ground(layer):
        shapes = []
        for entry in copper:
            if entry.get("net") != "GND" or entry.get("layer") != layer:
                continue
            shape = metrics.entry_shape(entry)
            if not shape.is_empty:
                shapes.append(shape)
        if not shapes:
            return None
        return unary_union(shapes) if len(shapes) > 1 else shapes[0]

    first = layer_ground(outer[0])
    second = layer_ground(outer[-1])
    if first is None or second is None:
        return None, ""
    common = first.intersection(second)
    if common.is_empty:
        return None, ""
    hole_coords = _gnd_hole_coords(geometry)
    if not hole_coords:
        return None, ""

    import numpy as np
    import shapely
    from scipy.spatial import cKDTree

    step = 0.5
    minx, miny, maxx, maxy = common.bounds
    ix0, ix1 = math.ceil(minx / step), math.floor(maxx / step)
    iy0, iy1 = math.ceil(miny / step), math.floor(maxy / step)
    if ix0 > ix1 or iy0 > iy1:
        return None, ""
    xs = np.arange(ix0, ix1 + 1, dtype=float) * step
    ys = np.arange(iy0, iy1 + 1, dtype=float) * step
    grid_x, grid_y = np.meshgrid(xs, ys)
    mask = shapely.intersects_xy(common, grid_x, grid_y)
    if not np.any(mask):
        return None, ""
    points = np.column_stack([grid_x[mask], grid_y[mask]])
    distances, _ = cKDTree(np.asarray(hole_coords, dtype=float)).query(points)
    index = int(np.argmax(distances))
    x, y = points[index]
    return float(distances[index]), f"{x:g}, {y:g}"


def _signal_track_edge(geometry, predicate):
    boundary = _board_boundary(geometry)
    if boundary is None:
        return None, ""
    tracks = sorted(
        geometry.get("tracks") or [],
        key=lambda track: (
            track.get("net") or "",
            track.get("layer") or "",
            tuple(tuple(point) for point in track.get("pts") or []),
        ),
    )
    best = None
    for track in tracks:
        net = track.get("net") or ""
        if not predicate(net):
            continue
        line = _track_line(track)
        if line is None:
            continue
        distance = max(0.0, line.distance(boundary) - _half_width(track))
        if best is None or distance < best[0] - 1e-12:
            best = (distance, net)
    if best is None:
        return None, ""
    return best


def fast_track_to_edge(geometry):
    """Smallest distance from a fast track's copper to the outline or a cutout."""
    return _signal_track_edge(geometry, lambda net: net in FAST_NETS)


def other_signal_track_to_edge(geometry):
    """Smallest distance from another signal track's copper to the outline or a cutout."""
    return _signal_track_edge(
        geometry,
        lambda net: bool(net)
        and net not in metrics.POWER_NETS
        and net not in FAST_NETS,
    )


def track_beside_edge(geometry):
    """Largest per-net track length whose copper edge is within 1 mm of the edge."""
    boundary = _board_boundary(geometry)
    if boundary is None:
        return None, ""
    lengths = defaultdict(float)
    found = False
    for track in geometry.get("tracks") or []:
        net = track.get("net") or ""
        if net == "GND":
            continue
        line = _track_line(track)
        if line is None:
            continue
        found = True
        corridor = boundary.buffer(1.0 + _half_width(track))
        part = line.intersection(corridor)
        if not part.is_empty:
            lengths[net] += part.length
    if not found:
        return None, ""
    if not lengths:
        return 0.0, ""
    net = max(sorted(lengths), key=lambda name: lengths[name])
    if lengths[net] <= 1e-9:
        return 0.0, ""
    return lengths[net], net


def screw_to_antenna(geometry):
    """Smallest distance from the centre of H1 to H4 to the antenna box."""
    antenna = _antenna_box(geometry)
    if antenna is None:
        return None, ""
    copper = sorted(
        geometry.get("copper") or [],
        key=lambda entry: (entry.get("name") or "", entry.get("layer") or ""),
    )
    centers = {}
    for hole in ("H1", "H2", "H3", "H4"):
        center = None
        for entry in copper:
            if entry.get("kind") != "pad":
                continue
            name = entry.get("name") or ""
            if not name.startswith(hole + "."):
                continue
            at = entry.get("at")
            if at is not None and len(at) >= 2:
                center = (float(at[0]), float(at[1]))
            else:
                shape = metrics.entry_shape(entry)
                if shape.is_empty:
                    continue
                centroid = shape.centroid
                center = (centroid.x, centroid.y)
            break
        if center is None:
            return None, ""
        centers[hole] = center
    best = None
    for hole in ("H1", "H2", "H3", "H4"):
        distance = Point(centers[hole]).distance(antenna)
        if best is None or distance < best[0] - 1e-12:
            best = (distance, hole)
    return best


def part_to_antenna(geometry):
    """Smallest distance from pad copper of U4, U5, J4 or J2 to the antenna box."""
    antenna = _antenna_box(geometry)
    if antenna is None:
        return None, ""
    refs = {"U4", "U5", "J4", "J2"}
    pads = sorted(
        (
            entry
            for entry in geometry.get("copper") or []
            if entry.get("kind") == "pad"
        ),
        key=lambda entry: (entry.get("name") or "", entry.get("layer") or ""),
    )
    found = set()
    best = None
    for entry in pads:
        name = entry.get("name") or ""
        ref = _pad_ref(name)
        if ref not in refs:
            continue
        shape = metrics.entry_shape(entry)
        if shape.is_empty:
            continue
        found.add(ref)
        distance = shape.distance(antenna)
        if best is None or distance < best[0] - 1e-12:
            best = (distance, name)
    if found != refs or best is None:
        return None, ""
    return best


def panel_track_to_antenna(geometry):
    """Smallest distance from panel track copper to the antenna box."""
    antenna = _antenna_box(geometry)
    if antenna is None:
        return None, ""

    def panel_net(net):
        return net.startswith("HUB_") or net.startswith("RGB_") or net.endswith("_MCU")

    tracks = sorted(
        geometry.get("tracks") or [],
        key=lambda track: (
            track.get("net") or "",
            track.get("layer") or "",
            tuple(tuple(point) for point in track.get("pts") or []),
        ),
    )
    best = None
    for track in tracks:
        net = track.get("net") or ""
        if not panel_net(net):
            continue
        line = _track_line(track)
        if line is None:
            continue
        distance = max(0.0, line.distance(antenna) - _half_width(track))
        if best is None or distance < best[0] - 1e-12:
            best = (distance, net)
    if best is None:
        return None, ""
    return best


def panel_clock_length(geometry):
    """Sum of the track lengths of the three panel clock nets."""
    lengths = {net: 0.0 for net in CLOCK_NETS}
    seen = set()
    for track in geometry.get("tracks") or []:
        net = track.get("net")
        if net not in lengths:
            continue
        seen.add(net)
        lengths[net] += _track_length(track)
    if seen != set(CLOCK_NETS):
        return None, ""
    return sum(lengths.values()), ""


def panel_driver_to_connector(geometry):
    """Largest over signal nets of the smallest J4-to-driver pad copper distance."""
    groups = defaultdict(lambda: {"J4": [], "drv": []})
    pads = sorted(
        (
            entry
            for entry in geometry.get("copper") or []
            if entry.get("kind") == "pad"
        ),
        key=lambda entry: (entry.get("name") or "", entry.get("layer") or ""),
    )
    for entry in pads:
        net = entry.get("net") or ""
        if not net or net in metrics.POWER_NETS:
            continue
        ref = _pad_ref(entry.get("name") or "")
        if ref == "J4":
            key = "J4"
        elif ref in ("U4", "U5", "R17"):
            key = "drv"
        else:
            continue
        shape = metrics.entry_shape(entry)
        if shape.is_empty:
            continue
        groups[net][key].append(shape)
    best = None
    for net in sorted(groups):
        group = groups[net]
        if not group["J4"] or not group["drv"]:
            continue
        distance = min(
            a.distance(b) for a in group["J4"] for b in group["drv"]
        )
        if best is None or distance > best[0] + 1e-12:
            best = (distance, net)
    if best is None:
        return None, ""
    return best


def usb_track_width(geometry):
    """Length of USB tracks with a width other than 0.3 mm, away from same-net pads."""
    usb_tracks = [
        track
        for track in geometry.get("tracks") or []
        if (track.get("net") or "").startswith("USB_")
    ]
    if not usb_tracks:
        return None, ""
    pads_by_net = defaultdict(list)
    for entry in geometry.get("copper") or []:
        if entry.get("kind") != "pad":
            continue
        net = entry.get("net") or ""
        if not net.startswith("USB_"):
            continue
        shape = metrics.entry_shape(entry)
        if not shape.is_empty:
            pads_by_net[net].append(shape)
    lengths = defaultdict(float)
    for track in usb_tracks:
        net = track.get("net") or ""
        if abs(float(track.get("w") or 0.0) - 0.3) <= 0.001:
            continue
        line = _track_line(track)
        if line is None:
            continue
        length = line.length
        pads = pads_by_net.get(net) or []
        if pads:
            cover = unary_union([pad.buffer(1.0) for pad in pads])
            length = line.difference(cover).length
        lengths[net] += length
    if not lengths:
        return 0.0, ""
    net = max(sorted(lengths), key=lambda name: lengths[name])
    if lengths[net] <= 1e-9:
        return 0.0, ""
    return lengths[net], net


def bulk_cap_to_fuse(geometry):
    """Distance between the middles of the pad boxes of C2 and F1."""
    copper = geometry.get("copper") or []
    centers = {}
    for ref in ("C2", "F1"):
        bounds = None
        for entry in copper:
            if entry.get("kind") != "pad":
                continue
            name = entry.get("name") or ""
            if not name.startswith(ref + "."):
                continue
            shape = metrics.entry_shape(entry)
            if shape.is_empty:
                continue
            box_bounds = shape.bounds
            if bounds is None:
                bounds = list(box_bounds)
            else:
                bounds = [
                    min(bounds[0], box_bounds[0]),
                    min(bounds[1], box_bounds[1]),
                    max(bounds[2], box_bounds[2]),
                    max(bounds[3], box_bounds[3]),
                ]
        if bounds is None:
            return None, ""
        centers[ref] = (
            (bounds[0] + bounds[2]) / 2.0,
            (bounds[1] + bounds[3]) / 2.0,
        )
    ax, ay = centers["C2"]
    bx, by = centers["F1"]
    return math.hypot(ax - bx, ay - by), ""


def ground_neck_pieces(geometry):
    """Ground piece count after shrinking and growing each GND zone by 0.15 mm."""
    if not any(
        entry.get("kind") == "zone" and entry.get("net") == "GND"
        for entry in geometry.get("copper") or []
    ):
        return None, ""
    data = copy.deepcopy(geometry)
    for entry in data.get("copper") or []:
        if entry.get("kind") != "zone" or entry.get("net") != "GND":
            continue
        shape = metrics.entry_shape(entry)
        if shape.is_empty:
            entry["polys"] = []
            continue
        opened = shape.buffer(-0.15).buffer(0.15)
        polys = []
        for part in metrics.polygon_parts(opened):
            rings = [[[x, y] for x, y in part.exterior.coords]]
            for interior in part.interiors:
                rings.append([[x, y] for x, y in interior.coords])
            polys.append(rings)
        entry["polys"] = polys
    return metrics.measure(data)["ground_pieces"], ""


def small_cap_farther(geometry):
    """Number of (C7, C8) and (C5, C4) pairs whose first path is not shorter."""
    paths = parts.capacitor_paths(geometry)
    bad = []
    for first, second in (("C7", "C8"), ("C5", "C4")):
        a = paths.get(first)
        b = paths.get(second)
        if a is None or b is None:
            return None, ""
        if a >= b:
            bad.append(first)
    return len(bad), ", ".join(bad)


def shared_ground_via(geometry):
    """Supply capacitors whose nearest GND hole is also another capacitor's nearest."""
    hole_coords = _gnd_hole_coords(geometry)
    if not hole_coords:
        return None, ""
    hole_points = [Point(coord) for coord in hole_coords]
    copper = geometry.get("copper") or []
    pad_shapes = {}
    for cap, *_ in parts.CAP_PINS:
        shapes = []
        for entry in copper:
            if entry.get("kind") != "pad" or entry.get("net") != "GND":
                continue
            name = entry.get("name") or ""
            if not name.startswith(cap + "."):
                continue
            shape = metrics.entry_shape(entry)
            if not shape.is_empty:
                shapes.append(shape)
        if not shapes:
            return None, ""
        pad_shapes[cap] = unary_union(shapes) if len(shapes) > 1 else shapes[0]
    nearest = {}
    for cap, *_ in parts.CAP_PINS:
        shape = pad_shapes[cap]
        _, coord = min(
            (
                (round(shape.distance(point), 9), coord)
                for point, coord in zip(hole_points, hole_coords)
            ),
            key=lambda item: item,
        )
        nearest[cap] = coord
    counts = defaultdict(int)
    for coord in nearest.values():
        counts[coord] += 1
    shared = [
        cap for cap, *_ in parts.CAP_PINS if counts[nearest[cap]] > 1
    ]
    return len(shared), ", ".join(shared)


def signal_back_pct(geometry):
    """Back-layer length of measure in % of signal_mm."""
    measured = metrics.measure(geometry)
    signal = measured.get("signal_mm")
    back = measured.get("back_mm")
    if not signal or back is None:
        return None, ""
    return 100.0 * back / signal, ""


ROWS = (
    ("Signal via to the nearest ground via", signal_via_to_ground, ("at most", 2.4), "mm"),
    ("Ground to the nearest ground via", ground_to_ground_via, ("at most", 10), "mm"),
    ("Fast track to the board edge", fast_track_to_edge, ("at least", 6), "mm"),
    ("Other signal track to the board edge", other_signal_track_to_edge, ("at least", 1), "mm"),
    ("Track beside the board edge", track_beside_edge, ("at most", 20), "mm"),
    ("Screw to the antenna", screw_to_antenna, ("at least", 18.15), "mm"),
    ("Buffer or cable connector to the antenna", part_to_antenna, ("at least", 15), "mm"),
    ("Panel track to the antenna", panel_track_to_antenna, ("at least", 5), "mm"),
    ("Panel clock, whole length", panel_clock_length, ("at most", 60), "mm"),
    ("Panel driver to the connector", panel_driver_to_connector, ("at most", 20), "mm"),
    ("USB track with another width", usb_track_width, ("at most", 0), "mm"),
    ("Bulk capacitor to the fuse", bulk_cap_to_fuse, ("at most", 15), "mm"),
    ("Ground pieces without necks below 0.3 mm", ground_neck_pieces, ("exactly", 1), ""),
    ("Small capacitor farther than the big one", small_cap_farther, ("at most", 0), ""),
    ("Supply capacitors that share a ground via", shared_ground_via, ("at most", 0), ""),
    ("Signal length on the back", signal_back_pct, ("at most", 5), "%"),
)


def measure_all(geometry):
    """All checklist distances, with values rounded to 2 decimals."""
    out = []
    for label, function, guide, unit in ROWS:
        value, where = function(geometry)
        if value is not None:
            value = round(value, 2)
        out.append(
            {
                "label": label,
                "value": value,
                "where": where,
                "guide": guide,
                "unit": unit,
            }
        )
    return out
