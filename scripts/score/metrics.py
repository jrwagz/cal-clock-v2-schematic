#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10,<3.15"
# dependencies = ["shapely==2.1.2"]
# ///
"""Measure routing quality from a board geometry JSON file.

Usage: uv run metrics.py geometry.json
"""

import json
import math
import sys
from collections import Counter, defaultdict

from shapely.geometry import LinearRing, LineString, Point, Polygon, box
from shapely.ops import unary_union

POWER_NETS = {"+5V", "+5V_PANEL", "VBUS_RAW", "GND", "+3V3"}
TIGHT_GAP = 0.2495
# Board edge: a ground via counts up to EDGE_VIA mm from it, and both outer layers need ground within EDGE_POUR mm.
EDGE_VIA, EDGE_POUR, EDGE_STEP = 5.0, 2.0, 0.25


def polygon_parts(geom):
    """Return the non-empty polygon parts of a geometry."""
    if geom is None or geom.is_empty:
        return []
    kind = geom.geom_type
    if kind == "Polygon":
        return [geom] if geom.area > 0 else []
    if kind in ("MultiPolygon", "GeometryCollection"):
        out = []
        for part in geom.geoms:
            out.extend(polygon_parts(part))
        return out
    return []


def entry_shape(entry):
    """Union of the polygons of a copper entry, each repaired with buffer(0)."""
    parts = []
    for rings in entry.get("polys") or []:
        if not rings or len(rings[0]) < 3:
            continue
        outer = rings[0]
        holes = [ring for ring in rings[1:] if len(ring) >= 3]
        poly = Polygon(outer, holes).buffer(0)
        parts.extend(polygon_parts(poly))
    if not parts:
        return Polygon()
    if len(parts) == 1:
        return parts[0]
    return unary_union(parts)


def line_parts(geom):
    """Return the non-zero-length line parts of a geometry."""
    if geom is None or geom.is_empty:
        return []
    kind = geom.geom_type
    if kind in ("LineString", "LinearRing"):
        return [geom] if geom.length > 0 else []
    if kind in ("MultiLineString", "GeometryCollection"):
        out = []
        for part in geom.geoms:
            out.extend(line_parts(part))
        return out
    return []


def bbox_distance(a, b):
    dx = max(a[0] - b[2], b[0] - a[2], 0.0)
    dy = max(a[1] - b[3], b[1] - a[3], 0.0)
    return math.hypot(dx, dy)


def geometry_diameter(geom):
    """Largest distance between two points of a geometry."""
    if geom is None or geom.is_empty:
        return 0.0
    hull = geom.convex_hull
    if hull.is_empty:
        return 0.0
    if hull.geom_type == "Polygon":
        coords = list(hull.exterior.coords)
    elif hull.geom_type in ("LineString", "LinearRing"):
        coords = list(hull.coords)
    elif hull.geom_type == "Point":
        coords = [hull.coords[0]]
    else:
        coords = []
        for part in getattr(hull, "geoms", []):
            if part.geom_type == "Polygon":
                coords.extend(part.exterior.coords)
            elif hasattr(part, "coords"):
                coords.extend(part.coords)
    best = 0.0
    for i in range(len(coords)):
        x0, y0 = coords[i][0], coords[i][1]
        for j in range(i + 1, len(coords)):
            x1, y1 = coords[j][0], coords[j][1]
            dist = math.hypot(x0 - x1, y0 - y1)
            if dist > best:
                best = dist
    return best


def net_label(entry):
    if entry.get("net"):
        return entry["net"]
    if entry.get("name"):
        return entry["name"]
    return "no net"


def line_runs(parts):
    """Lengths of the connected runs in a collection of line parts."""
    if not parts:
        return []
    merged = unary_union(parts)
    components = line_parts(merged)
    count = len(components)
    if count == 0:
        return []
    if count == 1:
        return [components[0].length]
    parent = list(range(count))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def join(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    bounds = [c.bounds for c in components]
    for i in range(count):
        for j in range(i + 1, count):
            if bbox_distance(bounds[i], bounds[j]) > 1e-6:
                continue
            if components[i].distance(components[j]) <= 1e-6:
                join(i, j)
    groups = defaultdict(float)
    for i, component in enumerate(components):
        groups[find(i)] += component.length
    return list(groups.values())


def edge_without_via(outline, ground, holes):
    """[mm, where it ends]: the longest board edge without a ground via, on edge where every layer in ground has copper.

    Elsewhere a via has nothing to join. Measured in steps along the outline, so notches count too. outline is one
    closed line: a window in the board has its own.
    """
    ring = LinearRing(outline)
    count = int(ring.length / EDGE_STEP)
    vias = {int(ring.project(Point(h)) / EDGE_STEP) % count for h in holes if ring.distance(Point(h)) <= EDGE_VIA}
    points = [ring.interpolate(i * EDGE_STEP) for i in range(count)]
    joined = [all(g.distance(p) <= EDGE_POUR for g in ground) for p in points]
    best = run = 0
    end = None
    for i in range(2 * count):  # twice round, because the outline has no start
        k = i % count
        run = run + 1 if joined[k] and k not in vias else 0
        if best < run <= count:
            best, end = run, [round(points[k].x, 1), round(points[k].y, 1)]
    return [round(best * EDGE_STEP, 1), end]


def measure(m):
    layers = list(m["layers"])
    facing = dict(m["facing"])
    outer_layers = set(facing)
    copper_in = m.get("copper") or []
    tracks_in = m.get("tracks") or []

    entries = []
    for raw in copper_in:
        entry = dict(raw)
        entry["_shape"] = entry_shape(raw)
        entries.append(entry)

    outline = [tuple(p) for p in m["outline"]]
    xs = [p[0] for p in outline]
    ys = [p[1] for p in outline]
    board_mm = [round(max(xs) - min(xs), 2), round(max(ys) - min(ys), 2)]
    # A window is not board, so it is no cut and no missing ground. Copper that is missing beside it still counts.
    windows = [[tuple(p) for p in ring] for ring in m.get("holes") or []]
    board_poly = Polygon(outline, windows)
    if not board_poly.is_valid:
        board_poly = board_poly.buffer(0)

    logo = m.get("logo")
    logo_mm = None
    if logo is not None:
        logo_mm = [round(abs(logo[2] - logo[0]), 2), round(abs(logo[3] - logo[1]), 2)]

    ground = {}
    for layer in layers:
        shapes = [
            e["_shape"].buffer(0.001)
            for e in entries
            if e["layer"] == layer and e["net"] == "GND" and not e["_shape"].is_empty
        ]
        ground[layer] = unary_union(shapes) if shapes else Polygon()

    vias = sum(1 for e in entries if e["kind"] == "via" and e["layer"] == "F")

    tracks = []
    for raw in tracks_in:
        pts = [tuple(p) for p in raw.get("pts") or []]
        length = 0.0
        for i in range(len(pts) - 1):
            length += math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
        line = LineString(pts) if len(pts) >= 2 else None
        tracks.append(
            {
                "net": raw["net"],
                "layer": raw["layer"],
                "w": raw["w"],
                "line": line,
                "length": length,
            }
        )

    signal_tracks = [
        t for t in tracks if t["layer"] in outer_layers and t["net"] not in POWER_NETS
    ]
    signal_length = sum(t["length"] for t in signal_tracks)
    signal_mm = round(signal_length, 2)

    holes_by_layer_net = defaultdict(list)
    for e in entries:
        if e.get("hole") and not e["_shape"].is_empty:
            holes_by_layer_net[(e["layer"], e["net"])].append(e["_shape"])
    own_cache = {}
    effective_cache = {}

    def own_cover(layer, net):
        key = (layer, net)
        if key not in own_cache:
            shapes = [s.buffer(0.35) for s in holes_by_layer_net.get(key, [])]
            own_cache[key] = unary_union(shapes) if shapes else Polygon()
        return own_cache[key]

    def effective_ground(layer, net):
        key = (layer, net)
        if key not in effective_cache:
            base = ground.get(layer, Polygon())
            own = own_cover(layer, net)
            if own.is_empty:
                effective_cache[key] = base
            elif base.is_empty:
                effective_cache[key] = own
            else:
                effective_cache[key] = unary_union([base, own])
        return effective_cache[key]

    raw_bare = defaultdict(float)
    total_bare = 0.0
    for t in signal_tracks:
        if t["line"] is None or t["length"] <= 0:
            continue
        facing_layer = facing[t["layer"]]
        bare_ground = effective_ground(facing_layer, t["net"])
        if bare_ground.is_empty:
            bare = t["length"]
        else:
            bare = t["line"].difference(bare_ground).length
        raw_bare[t["net"]] += bare
        total_bare += bare

    bare_mm = {
        net: round(raw_bare[net], 2)
        for net in sorted(raw_bare)
        if raw_bare[net] > 0.05
    }
    bare_pct = round(100.0 * total_bare / signal_length, 2) if signal_length > 0 else None

    track_nets = {t["net"] for t in tracks_in}
    via_counts = Counter(
        e["net"] for e in entries if e["kind"] == "via" and e["layer"] == "F"
    )

    def has_tracks(names):
        return all(name in track_nets for name in names)

    usb_bare_names = ("USB_DP", "USB_DN")
    usb_via_names = ("USB_DP", "USB_DN", "USB_DP_CONN", "USB_DN_CONN")
    clk_names = ("HUB_CLK", "HUB_CLK_MCU")

    usb_bare_mm = None
    if has_tracks(usb_bare_names):
        # Follow each wire across U1, then report the worse of the two.
        usb_bare_mm = round(max(raw_bare[n] + raw_bare[n + "_CONN"] for n in usb_bare_names), 2)

    usb_vias = None
    if has_tracks(usb_via_names):
        usb_vias = sum(via_counts.get(n, 0) for n in usb_via_names)

    clk_bare_mm = None
    clk_vias = None
    if has_tracks(clk_names):
        clk_all = (*clk_names, "HUB_CLK_BUF")  # HUB_CLK_BUF: from the buffer to the series resistor, if there is one
        clk_bare_mm = round(max(raw_bare.get(n, 0.0) for n in clk_all), 2)
        clk_vias = max(via_counts.get(n, 0) for n in clk_all)

    # Ground pieces.
    part_geoms = []
    layer_parts = defaultdict(list)
    for layer in layers:
        for part in polygon_parts(ground[layer]):
            idx = len(part_geoms)
            part_geoms.append(part)
            layer_parts[layer].append(idx)
    part_count = len(part_geoms)
    parent = list(range(part_count))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    def touched_parts(layer, shape):
        if shape.is_empty:
            return []
        sb = shape.bounds
        out = []
        for idx in layer_parts.get(layer, []):
            pb = part_geoms[idx].bounds
            if sb[2] < pb[0] or pb[2] < sb[0] or sb[3] < pb[1] or pb[3] < sb[1]:
                continue
            if part_geoms[idx].intersects(shape):
                out.append(idx)
        return out

    gnd_holes = defaultdict(list)
    for i, e in enumerate(entries):
        if e["net"] == "GND" and e.get("hole"):
            at = e.get("at")
            key = tuple(at) if at is not None else ("__no_at__", i)
            gnd_holes[key].append(e)
    for group in gnd_holes.values():
        touched = []
        for e in group:
            touched.extend(touched_parts(e["layer"], e["_shape"]))
        touched = list(dict.fromkeys(touched))
        for other in touched[1:]:
            union(touched[0], other)

    marked = set()
    for e in entries:
        if e["net"] == "GND" and e["kind"] in ("pad", "via"):
            for idx in touched_parts(e["layer"], e["_shape"]):
                marked.add(idx)
    ground_pieces = len({find(idx) for idx in marked})

    ground_holes = {tuple(e["at"]) for e in entries if e["net"] == "GND" and e.get("hole")}
    edge_mm, edge_at = max(
        (edge_without_via(line, [ground[layer] for layer in facing], ground_holes) for line in [outline, *windows]), key=lambda found: found[0]
    )

    # Plane coverage.
    plane = facing["F"]
    plane_ground = ground.get(plane, Polygon())
    plane_parts = polygon_parts(plane_ground)
    largest_area = max((p.area for p in plane_parts), default=0.0)
    non_gnd_pads = [
        e["_shape"]
        for e in entries
        if e["layer"] == plane
        and e["kind"] == "pad"
        and e["net"] != "GND"
        and not e["_shape"].is_empty
    ]
    pad_area = unary_union(non_gnd_pads).area if non_gnd_pads else 0.0
    plane_denom = board_poly.area - pad_area
    plane_pct = round(100.0 * largest_area / plane_denom, 2) if plane_denom > 0 else 0.0

    module = m.get("module")
    if module is not None:
        module_box = box(module[0], module[1], module[2], module[3])
        clipped = module_box.intersection(board_poly)
        if clipped.is_empty or clipped.area <= 0:
            module_pct = 0.0
        else:
            module_pct = round(
                100.0 * clipped.intersection(plane_ground).area / clipped.area, 2
            )
    else:
        module_pct = 0.0

    # Cuts in the ground of the plane.
    cut_area = board_poly.buffer(-0.55, join_style="mitre")
    openings = []
    if not cut_area.is_empty:
        opening_geom = cut_area.difference(plane_ground).buffer(-0.05).buffer(0.05)
        openings = polygon_parts(opening_geom)
    openings.sort(key=lambda g: g.bounds)

    plane_entries = [
        e for e in entries if e["layer"] == plane and e["net"] != "GND"
    ]
    plane_gnd_holes = [
        e
        for e in entries
        if e["layer"] == plane
        and e["net"] == "GND"
        and e.get("hole")
        and not e["_shape"].is_empty
    ]
    gnd_covers = None
    op_data = []
    for opening in openings:
        ob = opening.bounds
        touched = []
        for e in plane_entries:
            shape = e["_shape"]
            if shape.is_empty:
                continue
            eb = shape.bounds
            if eb[2] < ob[0] or ob[2] < eb[0] or eb[3] < ob[1] or ob[3] < eb[1]:
                continue
            if shape.intersects(opening):
                touched.append(e)
        if touched:
            pin = all(bool(e.get("hole")) for e in touched)
        else:
            if gnd_covers is None:
                gnd_covers = [e["_shape"].buffer(0.6) for e in plane_gnd_holes]
            pin = False
            for cover in gnd_covers:
                cb = cover.bounds
                if cb[2] < ob[0] or ob[2] < cb[0] or cb[3] < ob[1] or ob[3] < cb[1]:
                    continue
                if cover.covers(opening):
                    pin = True
                    break
        op_data.append(
            {"geom": opening, "bounds": ob, "pin": pin, "touched": touched}
        )

    op_count = len(op_data)
    op_parent = list(range(op_count))

    def op_find(x):
        while op_parent[x] != x:
            op_parent[x] = op_parent[op_parent[x]]
            x = op_parent[x]
        return x

    def op_union(a, b):
        ra, rb = op_find(a), op_find(b)
        if ra != rb:
            op_parent[rb] = ra

    for i in range(op_count):
        di = op_data[i]
        for j in range(i + 1, op_count):
            dj = op_data[j]
            if di["pin"] and dj["pin"]:
                continue
            if bbox_distance(di["bounds"], dj["bounds"]) >= 1.0:
                continue
            if di["geom"].distance(dj["geom"]) < 1.0:
                op_union(i, j)

    cut_groups = defaultdict(list)
    for i in range(op_count):
        cut_groups[op_find(i)].append(i)

    best_cut_len = -1.0
    best_cut_geom = None
    best_cut_nets = []
    for indices in cut_groups.values():
        geoms = [op_data[i]["geom"] for i in indices]
        cut_geom = geoms[0] if len(geoms) == 1 else unary_union(geoms)
        length = geometry_diameter(cut_geom)
        if length > best_cut_len:
            labels = set()
            for i in indices:
                for e in op_data[i]["touched"]:
                    labels.add(net_label(e))
            best_cut_len = length
            best_cut_geom = cut_geom
            best_cut_nets = sorted(labels)

    if best_cut_geom is None:
        cut_mm = 0
        cut_at = None
        cut_nets = []
    else:
        cut_mm = round(best_cut_len, 2)
        centroid = best_cut_geom.centroid
        cut_at = [round(centroid.x, 2), round(centroid.y, 2)]
        cut_nets = best_cut_nets

    # Topmost copper.
    top_values = []
    for e in copper_in:
        for rings in e.get("polys") or []:
            for ring in rings:
                for point in ring:
                    top_values.append(point[1])
    top_y = round(min(top_values), 2) if top_values else None

    # Tight runs between different signal nets on the same layer.
    by_layer = defaultdict(list)
    for t in tracks:
        if t["net"] == "GND" or t["line"] is None or t["length"] <= 0:
            continue
        by_layer[t["layer"]].append(
            {
                "net": t["net"],
                "line": t["line"],
                "half": t["w"] / 2.0,
                "bounds": t["line"].bounds,
            }
        )

    pair_parts = defaultdict(list)
    for layer, items in by_layer.items():
        by_net = defaultdict(list)
        for item in items:
            by_net[item["net"]].append(item)
        net_names = sorted(by_net)
        for net_a in net_names:
            for net_b in net_names:
                if net_a == net_b:
                    continue
                if net_a.startswith("USB_") and net_b.startswith("USB_"):
                    continue
                b_items = by_net[net_b]
                for a in by_net[net_a]:
                    covers = []
                    for b in b_items:
                        radius = TIGHT_GAP + a["half"] + b["half"]
                        if bbox_distance(a["bounds"], b["bounds"]) >= radius:
                            continue
                        covers.append(
                            b["line"].buffer(
                                radius, cap_style="round", join_style="round"
                            )
                        )
                    if not covers:
                        continue
                    cover = covers[0] if len(covers) == 1 else unary_union(covers)
                    parts = line_parts(a["line"].intersection(cover))
                    if parts:
                        pair_parts[(layer, net_a, net_b)].extend(parts)

    best_tight = 0.0
    best_tight_nets = None
    for (layer, net_a, net_b), parts in pair_parts.items():
        for run_length in line_runs(parts):
            if run_length > best_tight:
                best_tight = run_length
                best_tight_nets = sorted([net_a, net_b])

    if best_tight_nets is None:
        tight_mm = 0
        tight_nets = None
    else:
        tight_mm = round(best_tight, 2)
        tight_nets = best_tight_nets

    back_length = sum(
        t["length"] for t in tracks if t["layer"] == "B" and t["net"] != "GND"
    )
    back_mm = round(back_length, 2)

    return {
        "layers": len(layers),
        "board_mm": board_mm,
        "logo_mm": logo_mm,
        "vias": vias,
        "signal_mm": signal_mm,
        "bare_mm": bare_mm,
        "bare_pct": bare_pct,
        "usb_bare_mm": usb_bare_mm,
        "usb_vias": usb_vias,
        "clk_bare_mm": clk_bare_mm,
        "clk_vias": clk_vias,
        "ground_pieces": ground_pieces,
        "plane_pct": plane_pct,
        "module_pct": module_pct,
        "cut_mm": cut_mm,
        "cut_at": cut_at,
        "cut_nets": cut_nets,
        "edge_mm": edge_mm,
        "edge_at": edge_at,
        "top_y": top_y,
        "tight_mm": tight_mm,
        "tight_nets": tight_nets,
        "back_mm": back_mm,
    }


if __name__ == "__main__":
    with open(sys.argv[1]) as f:
        data = json.load(f)
    print(json.dumps(measure(data)))
