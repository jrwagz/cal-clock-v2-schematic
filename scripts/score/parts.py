# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Measure supply capacitor paths and printed part name places from geometry JSON."""

import math

CELL = 0.1
DIAG = CELL * math.sqrt(2)

# Each supply capacitor, the pin it serves, and the ground pads that carry the return current of that pin, in report
# order. Two for C1: the USB-C connector and the ESD chip U1, which has no capacitor of its own.
CAP_PINS = (
    ("C1", "J1.A9", "J1.A12", "U1.2"),
    ("C2", "R18.1", "J2.1"),
    ("C3", "U2.1", "U2.2"),
    ("C4", "U2.3", "U2.2"),
    ("C5", "U2.3", "U2.2"),
    ("C7", "U3.2", "U3.1"),
    ("C8", "U3.2", "U3.1"),
    ("C9", "U4.20", "U4.10"),
    ("C10", "U5.20", "U5.10"),
    ("C12", "D2.1", "D2.3"),
    ("C14", "U7.5", "U7.2"),
    ("C15", "U8.2", "U8.3"),
    ("C16", "U9.9", "U9.8"),
    ("C17", "BZ1.1", "Q1.2"),
)
# Every other capacitor on the board, and why it is not above. A unit test finds one that is in neither list.
NOT_SUPPLY = {"C6": "reset delay", "C13": "current sensor filter"}
# 0.2 mm is our clearance: a pad closer than this to the straight line is in the way.
PAD_CLEARANCE = 0.2


def _build_net(geometry, net):
    """Rasterise one net on every layer and build the 0.1 mm step graph."""
    import numpy as np
    import scipy.sparse as sp
    import shapely
    from metrics import entry_shape
    from shapely.ops import unary_union

    layers = list(geometry.get("layers") or [])
    copper = geometry.get("copper") or []
    shapes_by_layer = {layer: [] for layer in layers}
    for e in copper:
        if (e.get("net") or "") != net:
            continue
        layer = e.get("layer")
        if layer not in shapes_by_layer:
            continue
        shape = entry_shape(e)
        if not shape.is_empty:
            shapes_by_layer[layer].append(shape)

    unions = {}
    bounds = None
    for layer in layers:
        shapes = shapes_by_layer[layer]
        if not shapes:
            continue
        shape = shapes[0] if len(shapes) == 1 else unary_union(shapes)
        if shape.is_empty:
            continue
        unions[layer] = shape
        b = shape.bounds
        if bounds is None:
            bounds = b
        else:
            bounds = (
                min(bounds[0], b[0]),
                min(bounds[1], b[1]),
                max(bounds[2], b[2]),
                max(bounds[3], b[3]),
            )

    if bounds is None:
        return {
            "ids": {},
            "graph": sp.csr_matrix((0, 0), dtype=float),
            "bbox": (0, 0, -1, -1, 0.0, 0.0),
        }

    # Shift the grid by the fractional part of the net's bounds, so repeated
    # runs agree: x uses minus the left bound, y the bottom bound.
    offx = ((-bounds[0]) / CELL) % 1
    offy = (bounds[3] / CELL) % 1
    ix0 = math.ceil(bounds[0] / CELL - offx)
    iy0 = math.ceil(bounds[1] / CELL - offy)
    ix1 = math.floor(bounds[2] / CELL - offx)
    iy1 = math.floor(bounds[3] / CELL - offy)
    nx = max(0, ix1 - ix0 + 1)
    ny = max(0, iy1 - iy0 + 1)
    xs = (np.arange(ix0, ix0 + nx, dtype=float) + offx) * CELL
    ys = (np.arange(iy0, iy0 + ny, dtype=float) + offy) * CELL
    grid_x, grid_y = np.meshgrid(xs, ys)

    ids_by_layer = {}
    next_id = 0
    for layer in layers:
        ids = np.full((ny, nx), -1, dtype=np.int32)
        shape = unions.get(layer)
        if shape is not None and nx and ny:
            mask = shapely.intersects_xy(shape, grid_x, grid_y)
            gy, gx = np.nonzero(mask)
            count = len(gy)
            if count:
                ids[gy, gx] = np.arange(next_id, next_id + count, dtype=np.int32)
                next_id += count
        ids_by_layer[layer] = ids

    rows = []
    cols = []
    weights = []

    def add_edges(a, b, cost):
        valid = (a >= 0) & (b >= 0)
        if not np.any(valid):
            return
        aa = a[valid]
        bb = b[valid]
        cost_array = np.full(len(aa), cost, dtype=float)
        rows.extend((aa, bb))
        cols.extend((bb, aa))
        weights.extend((cost_array, cost_array))

    for layer in layers:
        ids = ids_by_layer[layer]
        if nx > 1:
            add_edges(ids[:, :-1], ids[:, 1:], CELL)
        if ny > 1:
            add_edges(ids[:-1, :], ids[1:, :], CELL)
        if nx > 1 and ny > 1:
            add_edges(ids[:-1, :-1], ids[1:, 1:], DIAG)
            add_edges(ids[:-1, 1:], ids[1:, :-1], DIAG)

    if len(layers) > 1:
        via_step = float(geometry.get("thickness") or 0.0) / (len(layers) - 1)
        holes = set()
        for e in copper:
            if (e.get("net") or "") != net or not e.get("hole"):
                continue
            at = e.get("at")
            layer = e.get("layer")
            if at is None or len(at) < 2 or layer not in ids_by_layer:
                continue
            holes.add((float(at[0]), float(at[1])))
        for x, y in sorted(holes):
            ix = math.floor(x / CELL - offx + 0.5) - ix0
            iy = math.floor(y / CELL - offy + 0.5) - iy0
            if not (0 <= ix < nx and 0 <= iy < ny):
                continue
            for layer_a, layer_b in zip(layers, layers[1:]):
                a = int(ids_by_layer[layer_a][iy, ix])
                b = int(ids_by_layer[layer_b][iy, ix])
                if a < 0 or b < 0:
                    continue
                cost_array = np.array([via_step], dtype=float)
                rows.extend((np.array([a]), np.array([b])))
                cols.extend((np.array([b]), np.array([a])))
                weights.extend((cost_array, cost_array))

    if rows:
        row_array = np.concatenate([np.asarray(r, dtype=np.int32) for r in rows])
        col_array = np.concatenate([np.asarray(c, dtype=np.int32) for c in cols])
        weight_array = np.concatenate(weights)
        graph = sp.coo_matrix(
            (weight_array, (row_array, col_array)), shape=(next_id, next_id)
        ).tocsr()
    else:
        graph = sp.csr_matrix((next_id, next_id), dtype=float)

    return {
        "ids": ids_by_layer,
        "unions": unions,
        "graph": graph,
        "bbox": (ix0, iy0, ix1, iy1, offx, offy),
    }


def _pad_cells(shape, layer, info):
    import numpy as np
    import shapely

    ids = info["ids"].get(layer)
    if ids is None or shape.is_empty:
        return []
    ix0, iy0, ix1, iy1, offx, offy = info["bbox"]
    b = shape.bounds
    if b is None:
        return []
    ix_a = max(ix0, math.ceil(b[0] / CELL - offx))
    ix_b = min(ix1, math.floor(b[2] / CELL - offx))
    iy_a = max(iy0, math.ceil(b[1] / CELL - offy))
    iy_b = min(iy1, math.floor(b[3] / CELL - offy))
    if ix_a > ix_b or iy_a > iy_b:
        return []
    xs = (np.arange(ix_a, ix_b + 1, dtype=float) + offx) * CELL
    ys = (np.arange(iy_a, iy_b + 1, dtype=float) + offy) * CELL
    grid_x, grid_y = np.meshgrid(xs, ys)
    mask = shapely.intersects_xy(shape, grid_x, grid_y)
    gy, gx = np.nonzero(mask)
    values = ids[(iy_a - iy0) + gy, (ix_a - ix0) + gx]
    return values[values >= 0]


def capacitor_paths(geometry):
    """Shortest copper path from each supply capacitor pad to its pin, in mm."""
    import numpy as np
    from metrics import entry_shape
    from scipy.sparse.csgraph import dijkstra

    copper = geometry.get("copper") or []
    pins_by_name = {}
    pads_by_ref = {}
    for e in copper:
        if e.get("kind") != "pad":
            continue
        name = e.get("name") or ""
        pins_by_name.setdefault(name, []).append(e)
        if "." in name:
            pads_by_ref.setdefault(name.split(".", 1)[0], []).append(e)

    graphs = {}
    result = {}
    for cap, pin, *_ in CAP_PINS:
        result[cap] = None
        pin_entries = pins_by_name.get(pin) or []
        cap_entries = pads_by_ref.get(cap) or []
        if not pin_entries or not cap_entries:
            continue
        pin_nets = {e.get("net") for e in pin_entries if e.get("net")}
        cap_nets = {e.get("net") for e in cap_entries if e.get("net")}
        common = pin_nets & cap_nets
        if not common:
            continue
        net = sorted(common)[0]
        if net not in graphs:
            graphs[net] = _build_net(geometry, net)
        info = graphs[net]
        if info["graph"].shape[0] == 0:
            continue

        starts = []
        for e in cap_entries:
            if (e.get("net") or "") != net:
                continue
            starts.extend(_pad_cells(entry_shape(e), e.get("layer"), info))
        targets = []
        for e in pin_entries:
            if (e.get("net") or "") != net:
                continue
            targets.extend(_pad_cells(entry_shape(e), e.get("layer"), info))
        if not starts or not targets:
            continue
        start_ids = np.unique(np.asarray(starts, dtype=int))
        target_ids = np.unique(np.asarray(targets, dtype=int))
        distances = dijkstra(
            info["graph"], directed=False, indices=start_ids, min_only=True
        )
        best = float(np.min(distances[target_ids]))
        if not math.isfinite(best):
            continue
        result[cap] = round(best, 1)
    return result


def capacitor_way(geometry, paths=None):
    """(ratio, where): the longest way along the copper from a supply capacitor to its pin, as a multiple of the straight way.

    Both ways go from pad edge to pad edge. The ratio is None if a pair has no way, or if there is no pair at all. A pair
    of which both parts are left off the board does not count: a production board has neither U7 nor C14.
    """
    from metrics import entry_shape

    paths = capacitor_paths(geometry) if paths is None else paths
    pads = [e for e in geometry.get("copper") or [] if e.get("kind") == "pad"]
    worst, cut = (None, None), []
    for cap, pin, *_ in CAP_PINS:
        caps = [e for e in pads if e["name"].startswith(f"{cap}.")]
        pins = [e for e in pads if e["name"] == pin]
        if not caps and not any(e["name"].startswith(pin.split(".")[0] + ".") for e in pads):
            continue
        if paths.get(cap) is None:
            cut.append(f"{cap} has no way to {pin}")
            continue
        straight = min(entry_shape(a).distance(entry_shape(b)) for a in caps for b in pins if a["net"] and a["net"] == b["net"])
        # The way is measured in steps of CELL, so a gap under one step counts as one.
        ratio = round(paths[cap] / max(straight, CELL), 2)
        if worst[0] is None or ratio > worst[0]:
            worst = ratio, f"{cap} to {pin}"
    return (None, ", ".join(cut)) if cut else worst


def turned_caps(geometry):
    """Supply capacitors whose own other pad lies in the way from supply pad to pin, in CAP_PINS order."""
    from metrics import entry_shape
    from shapely.geometry import LineString

    copper = geometry.get("copper") or []
    pins_by_name = {}
    pads_by_ref = {}
    for e in copper:
        if e.get("kind") != "pad":
            continue
        name = e.get("name") or ""
        pins_by_name.setdefault(name, []).append(e)
        if "." in name:
            pads_by_ref.setdefault(name.split(".", 1)[0], []).append(e)

    result = []
    for cap, pin, *_ in CAP_PINS:
        pin_entries = pins_by_name.get(pin) or []
        cap_entries = pads_by_ref.get(cap) or []
        if not pin_entries or not cap_entries:
            continue
        pairs = 0
        blocked = True
        for supply in cap_entries:
            supply_net = supply.get("net") or ""
            if not supply_net:
                continue
            for pin_pad in pin_entries:
                if (pin_pad.get("net") or "") != supply_net:
                    continue
                layer = supply.get("layer")
                if pin_pad.get("layer") != layer:
                    continue
                supply_shape = entry_shape(supply)
                pin_shape = entry_shape(pin_pad)
                if supply_shape.is_empty or pin_shape.is_empty:
                    continue
                line = LineString([supply_shape.centroid, pin_shape.centroid])
                pairs += 1
                in_way = False
                for other in cap_entries:
                    if (other.get("net") or "") == supply_net:
                        continue
                    if other.get("layer") != layer:
                        continue
                    shape = entry_shape(other)
                    if not shape.is_empty and shape.distance(line) < PAD_CLEARANCE:
                        in_way = True
                        break
                if not in_way:
                    blocked = False
                    break
            if not blocked:
                break
        if pairs and blocked:
            result.append(cap)
    return result


def ground_via(geometry):
    """[mm, pad]: the ground pad of CAP_PINS that is farthest from a ground via. None if a pad has no via or is missing.

    From the pad's edge to the middle of the via, in a straight line. A plated ground hole counts as a via.
    """
    from metrics import entry_shape
    from shapely.geometry import MultiPoint

    ground = [e for e in geometry["copper"] if e["net"] == "GND"]
    pads = {}
    for e in ground:
        if e["kind"] == "pad":
            pads.setdefault(e["name"], []).append(e)
    # --base may compare against the reversed J2 pinout before issue 119.
    old_j2 = {"J2.3", "J2.4"} <= pads.keys() and not {"J2.1", "J2.2"} & pads.keys()
    fitted = {e["name"].split(".")[0] for e in geometry["copper"] if e["kind"] == "pad"}
    far = None
    for cap, pin, *pins in CAP_PINS:
        chip = pin.split(".")[0]
        if cap not in fitted and chip not in fitted:
            continue
        if cap not in fitted or chip not in fitted:
            return None
        if cap == "C2" and old_j2:
            pins = ["J2.3"]
        for name in ([n for n in pads if n.startswith(f"{cap}.")] or [cap]) + pins:
            for e in pads.get(name) or [None]:
                vias = MultiPoint([h["at"] for h in ground if e and h["hole"] and h["layer"] == e["layer"]])
                if vias.is_empty:
                    return None
                distance = round(entry_shape(e).distance(vias), 2)
                if far is None or distance > far[0]:
                    far = [distance, name]
    return far


def name_places(geometry):
    """Farthest printed name from its pads and names not completely on the board."""
    from shapely.geometry import Polygon, box

    names = geometry.get("names") or []
    outline = Polygon([tuple(p) for p in geometry.get("outline") or []], geometry.get("holes") or [])
    if not outline.is_valid:
        outline = outline.buffer(0)
    allowed = outline.buffer(0.01)
    name_far = None
    best = None
    names_off = []
    for item in sorted(names, key=lambda n: n.get("ref", "")):
        ref = item.get("ref", "")
        text_box = item.get("text")
        pads_box = item.get("pads")
        if not text_box or not pads_box:
            continue
        dx = max(text_box[0] - pads_box[2], pads_box[0] - text_box[2], 0.0)
        dy = max(text_box[1] - pads_box[3], pads_box[1] - text_box[3], 0.0)
        distance = math.hypot(dx, dy)
        if best is None or distance > best:
            best = distance
            name_far = [ref, round(distance, 1)]
        x0, x1 = sorted((text_box[0], text_box[2]))
        y0, y1 = sorted((text_box[1], text_box[3]))
        if not allowed.covers(box(x0, y0, x1, y1)):
            names_off.append(ref)
    names_off.sort()
    return {"name_far": name_far, "names_off": names_off}
