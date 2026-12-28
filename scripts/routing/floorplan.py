#!/usr/bin/env python3
# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Search many floor plans and pin maps with simulated annealing.

Usage:
  floorplan.py score  PROBLEM PLAN
  floorplan.py search PROBLEM --out DIR (--seconds S | --moves M)
             [--jobs J] [--seeds K] [--seed N] [--keep B] [--start PLAN]

PROBLEM and PLAN are JSON files. This script uses only the Python standard
library, never reads or writes KiCad files, and is not part of the CI checks.
"""

from __future__ import annotations

import argparse
import colorsys
import hashlib
import json
import math
import multiprocessing
import os
import random
import sys
import time
import traceback
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape

TOL = 1e-6
GRID = 0.05
MOVE_KINDS = (
    "shift", "random", "turn", "swap", "near", "token_move", "token_swap",
)


class ProblemError(Exception):
    """Bad problem file or unknown problem entry."""


class PlanError(Exception):
    """Bad plan file or unknown plan entry."""


# ---------------------------------------------------------------------------
# Problem and plan loading


def _is_num(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _num(value, what):
    if not _is_num(value) or not math.isfinite(float(value)):
        raise ProblemError(f"{what}: expected a finite number")
    return float(value)


def _box(value, what):
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        raise ProblemError(f"{what}: expected a box [x0, y0, x1, y1]")
    x0, y0, x1, y1 = (_num(v, what) for v in value)
    if x0 > x1 or y0 > y1:
        raise ProblemError(f"{what}: box has min greater than max")
    return (x0, y0, x1, y1)


def _box_list(value, what):
    if value is None:
        return []
    if isinstance(value, (list, tuple)) and len(value) == 4 and all(
            _is_num(v) for v in value):
        return [_box(value, what)]
    if isinstance(value, (list, tuple)):
        return [_box(v, f"{what}[{i}]") for i, v in enumerate(value)]
    raise ProblemError(f"{what}: expected a box or a list of boxes")


def _number_str(value):
    if isinstance(value, bool):
        raise ProblemError("pad number: expected a number or string")
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return str(value)
    if isinstance(value, str):
        return value
    raise ProblemError("pad number: expected a number or string")


@dataclass
class PadSpec:
    number: str
    index: int
    net: str | None
    x: float
    y: float


@dataclass
class PartSpec:
    ref: str
    boxes: list
    pads: list
    gap: float
    xmin: float
    xmax: float
    ymin: float
    ymax: float
    turns: list
    loose: bool
    free_edge: bool
    pads_in: list
    pads_out: list
    pad_by_number: dict = field(default_factory=dict)

    @property
    def x_fixed(self):
        return abs(self.xmax - self.xmin) <= 1e-12

    @property
    def y_fixed(self):
        return abs(self.ymax - self.ymin) <= 1e-12

    @property
    def fixed(self):
        return self.x_fixed and self.y_fixed and len(self.turns) == 1


@dataclass
class TokenSpec:
    name: str
    nets: list
    allow: set | None


@dataclass
class GroupSpec:
    name: str
    slots: dict          # slot -> list of pad keys (ref, pad index)
    tokens: dict         # token name -> TokenSpec


@dataclass
class NearPin:
    kind: str            # "pad" or "netpad"
    ref: str
    value: object        # pad index or net name


@dataclass
class NearSpec:
    a: NearPin
    b: NearPin
    max_dist: float
    cost: float
    refs: set


@dataclass
class FarSpec:
    a: str
    b: str
    min_dist: float
    cost: float
    refs: set


@dataclass
class Problem:
    outline: tuple
    edge: float
    windows: list
    parts: dict
    slots: dict
    wire_skip: set
    wire_default: float
    wire_weights: dict
    obstacles: list
    cross_cost: float
    cross_skip: set
    near: list
    far: list
    anchors: list


def _parse_part_ref(ref, parts, what):
    if not isinstance(ref, str) or ref not in parts:
        raise ProblemError(f"{what}: unknown part {ref!r}")
    return ref


def _parse_pad_pin(text, parts, what):
    if not isinstance(text, str) or "." not in text:
        raise ProblemError(f"{what}: bad pin {text!r}")
    ref, number = text.rsplit(".", 1)
    if ref not in parts:
        raise ProblemError(f"{what}: unknown part {ref!r} in pin {text!r}")
    spec = parts[ref]
    if number not in spec.pad_by_number:
        raise ProblemError(f"{what}: unknown pad {text!r}")
    return (ref, spec.pad_by_number[number])


def _parse_near_pin(text, parts, what):
    if not isinstance(text, str) or not text:
        raise ProblemError(f"{what}: bad pin {text!r}")
    if "@" in text:
        net, ref = text.rsplit("@", 1)
        if not net:
            raise ProblemError(f"{what}: bad pin {text!r}")
        if ref not in parts:
            raise ProblemError(f"{what}: unknown part {ref!r} in pin {text!r}")
        return NearPin("netpad", ref, net)
    if "." not in text:
        raise ProblemError(f"{what}: bad pin {text!r}")
    ref, number = text.rsplit(".", 1)
    if ref not in parts:
        raise ProblemError(f"{what}: unknown part {ref!r} in pin {text!r}")
    spec = parts[ref]
    if number not in spec.pad_by_number:
        raise ProblemError(f"{what}: unknown pad {text!r}")
    return NearPin("pad", ref, spec.pad_by_number[number])


def load_problem(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        raise ProblemError(f"{path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ProblemError(f"{path}: top level must be an object")

    for key in ("outline", "edge", "parts"):
        if key not in data:
            raise ProblemError(f"{path}: missing key {key!r}")

    outline = _box(data["outline"], "outline")
    edge = _num(data["edge"], "edge")
    if edge < 0:
        raise ProblemError("edge: must not be negative")

    raw_windows = data.get("windows", [])
    if not isinstance(raw_windows, list):
        raise ProblemError("windows: expected a list")
    windows = [_box(b, f"windows[{i}]") for i, b in enumerate(raw_windows)]

    raw_parts = data["parts"]
    if not isinstance(raw_parts, dict):
        raise ProblemError("parts: expected an object")
    parts = {}
    for ref in sorted(raw_parts):
        raw = raw_parts[ref]
        if not isinstance(ref, str) or not isinstance(raw, dict):
            raise ProblemError(f"parts: bad entry {ref!r}")
        for key in ("boxes", "pads", "gap", "x", "y", "turns"):
            if key not in raw:
                raise ProblemError(f"part {ref}: missing key {key!r}")
        raw_boxes = raw["boxes"]
        if not isinstance(raw_boxes, list):
            raise ProblemError(f"part {ref}: boxes must be a list")
        boxes = [_box(b, f"part {ref} boxes[{i}]")
                 for i, b in enumerate(raw_boxes)]
        raw_pads = raw["pads"]
        if not isinstance(raw_pads, list):
            raise ProblemError(f"part {ref}: pads must be a list")
        pads = []
        pad_by_number = {}
        for i, p in enumerate(raw_pads):
            if not isinstance(p, (list, tuple)) or len(p) != 4:
                raise ProblemError(
                    f"part {ref}: pad {i} must be [number, net, x, y]")
            number = _number_str(p[0])
            net = p[1]
            if net is not None and not isinstance(net, str):
                raise ProblemError(f"part {ref}: pad {number} net is bad")
            px = _num(p[2], f"part {ref} pad {number} x")
            py = _num(p[3], f"part {ref} pad {number} y")
            if number in pad_by_number:
                raise ProblemError(f"part {ref}: duplicate pad {number}")
            pad = PadSpec(number, len(pads), net, px, py)
            pads.append(pad)
            pad_by_number[number] = len(pads) - 1

        gap = _num(raw["gap"], f"part {ref} gap")
        xr, yr = raw["x"], raw["y"]
        if not (isinstance(xr, (list, tuple)) and len(xr) == 2):
            raise ProblemError(f"part {ref}: x must be [min, max]")
        if not (isinstance(yr, (list, tuple)) and len(yr) == 2):
            raise ProblemError(f"part {ref}: y must be [min, max]")
        xmin = _num(xr[0], f"part {ref} x min")
        xmax = _num(xr[1], f"part {ref} x max")
        ymin = _num(yr[0], f"part {ref} y min")
        ymax = _num(yr[1], f"part {ref} y max")
        if xmin > xmax or ymin > ymax:
            raise ProblemError(f"part {ref}: range has min greater than max")
        raw_turns = raw["turns"]
        if not isinstance(raw_turns, list) or not raw_turns:
            raise ProblemError(f"part {ref}: turns must be a non-empty list")
        turns = []
        for t in raw_turns:
            tf = _num(t, f"part {ref} turn")
            if not any(abs(tf - old) <= TOL for old in turns):
                turns.append(tf)
        pads_in = _box_list(raw.get("pads_in"), f"part {ref} pads_in")
        pads_out = _box_list(raw.get("pads_out"), f"part {ref} pads_out")
        parts[ref] = PartSpec(
            ref=ref, boxes=boxes, pads=pads, gap=gap,
            xmin=xmin, xmax=xmax, ymin=ymin, ymax=ymax, turns=turns,
            loose=bool(raw.get("loose", False)),
            free_edge=bool(raw.get("free_edge", False)),
            pads_in=pads_in, pads_out=pads_out,
            pad_by_number=pad_by_number,
        )

    raw_slots = data.get("slots", {})
    if not isinstance(raw_slots, dict):
        raise ProblemError("slots: expected an object")
    slots = {}
    for gname in sorted(raw_slots):
        raw = raw_slots[gname]
        if not isinstance(raw, dict):
            raise ProblemError(f"slot group {gname}: expected an object")
        if "slots" not in raw or "tokens" not in raw:
            raise ProblemError(
                f"slot group {gname}: needs slots and tokens")
        raw_group_slots = raw["slots"]
        raw_tokens = raw["tokens"]
        if not isinstance(raw_group_slots, dict):
            raise ProblemError(f"slot group {gname}: slots must be an object")
        if not isinstance(raw_tokens, dict):
            raise ProblemError(f"slot group {gname}: tokens must be an object")
        group_slots = {}
        for sname in sorted(raw_group_slots):
            pins = raw_group_slots[sname]
            if not isinstance(pins, list):
                raise ProblemError(
                    f"slot group {gname} slot {sname}: pins must be a list")
            group_slots[sname] = [
                _parse_pad_pin(pin, parts,
                               f"slot group {gname} slot {sname}")
                for pin in pins
            ]
        tokens = {}
        for tname in sorted(raw_tokens):
            raw_tok = raw_tokens[tname]
            if not isinstance(raw_tok, dict):
                raise ProblemError(
                    f"slot group {gname} token {tname}: expected an object")
            if "nets" not in raw_tok:
                raise ProblemError(
                    f"slot group {gname} token {tname}: missing nets")
            nets = raw_tok["nets"]
            if not isinstance(nets, list) or not all(
                    isinstance(n, str) for n in nets):
                raise ProblemError(
                    f"slot group {gname} token {tname}: nets must be strings")
            allow_raw = raw_tok.get("allow")
            if allow_raw is None:
                allow = None
            else:
                if not isinstance(allow_raw, list) or not all(
                        isinstance(s, str) for s in allow_raw):
                    raise ProblemError(
                        f"slot group {gname} token {tname}: bad allow list")
                for s in allow_raw:
                    if s not in group_slots:
                        raise ProblemError(
                            f"slot group {gname} token {tname}: "
                            f"unknown slot {s!r} in allow")
                allow = set(allow_raw)
            tokens[tname] = TokenSpec(tname, list(nets), allow)
        slots[gname] = GroupSpec(gname, group_slots, tokens)

    raw_wire = data.get("wire", {})
    if not isinstance(raw_wire, dict):
        raise ProblemError("wire: expected an object")
    wire_skip = set()
    for n in raw_wire.get("skip", []) or []:
        if not isinstance(n, str):
            raise ProblemError("wire.skip: nets must be strings")
        wire_skip.add(n)
    wire_default = _num(raw_wire.get("default", 1.0), "wire.default")
    raw_weights = raw_wire.get("weights", {}) or {}
    if not isinstance(raw_weights, dict):
        raise ProblemError("wire.weights: expected an object")
    wire_weights = {}
    for n, w in raw_weights.items():
        if not isinstance(n, str):
            raise ProblemError("wire.weights: net names must be strings")
        wire_weights[n] = _num(w, f"wire.weights[{n}]")

    raw_obstacles = data.get("obstacles", [])
    if not isinstance(raw_obstacles, list):
        raise ProblemError("obstacles: expected a list")
    obstacles = []
    for i, ob in enumerate(raw_obstacles):
        if not isinstance(ob, dict) or "box" not in ob or "extra" not in ob:
            raise ProblemError(f"obstacles[{i}]: needs box and extra")
        obstacles.append((
            _box(ob["box"], f"obstacles[{i}].box"),
            _num(ob["extra"], f"obstacles[{i}].extra"),
        ))

    raw_cross = data.get("cross", {})
    if not isinstance(raw_cross, dict):
        raise ProblemError("cross: expected an object")
    cross_cost = _num(raw_cross.get("cost", 0.0), "cross.cost")
    cross_skip = set()
    for n in raw_cross.get("skip", []) or []:
        if not isinstance(n, str):
            raise ProblemError("cross.skip: nets must be strings")
        cross_skip.add(n)

    raw_near = data.get("near", [])
    if not isinstance(raw_near, list):
        raise ProblemError("near: expected a list")
    near = []
    for i, item in enumerate(raw_near):
        if not isinstance(item, dict):
            raise ProblemError(f"near[{i}]: expected an object")
        for key in ("pins", "max", "cost"):
            if key not in item:
                raise ProblemError(f"near[{i}]: missing {key!r}")
        pins = item["pins"]
        if not isinstance(pins, (list, tuple)) or len(pins) != 2:
            raise ProblemError(f"near[{i}]: pins must have two entries")
        a = _parse_near_pin(pins[0], parts, f"near[{i}]")
        b = _parse_near_pin(pins[1], parts, f"near[{i}]")
        near.append(NearSpec(
            a, b, _num(item["max"], f"near[{i}].max"),
            _num(item["cost"], f"near[{i}].cost"), {a.ref, b.ref}))

    raw_far = data.get("far", [])
    if not isinstance(raw_far, list):
        raise ProblemError("far: expected a list")
    far = []
    for i, item in enumerate(raw_far):
        if not isinstance(item, dict):
            raise ProblemError(f"far[{i}]: expected an object")
        for key in ("parts", "min", "cost"):
            if key not in item:
                raise ProblemError(f"far[{i}]: missing {key!r}")
        refs = item["parts"]
        if not isinstance(refs, (list, tuple)) or len(refs) != 2:
            raise ProblemError(f"far[{i}]: parts must have two entries")
        a = _parse_part_ref(refs[0], parts, f"far[{i}]")
        b = _parse_part_ref(refs[1], parts, f"far[{i}]")
        far.append(FarSpec(
            a, b, _num(item["min"], f"far[{i}].min"),
            _num(item["cost"], f"far[{i}].cost"), {a, b}))

    raw_anchors = data.get("anchors", [])
    if not isinstance(raw_anchors, list):
        raise ProblemError("anchors: expected a list")
    anchors = []
    for i, ref in enumerate(raw_anchors):
        anchors.append(_parse_part_ref(ref, parts, f"anchors[{i}]"))

    return Problem(
        outline=outline, edge=edge, windows=windows, parts=parts,
        slots=slots, wire_skip=wire_skip, wire_default=wire_default,
        wire_weights=wire_weights, obstacles=obstacles,
        cross_cost=cross_cost, cross_skip=cross_skip, near=near, far=far,
        anchors=anchors,
    )


def load_plan(path, problem):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        raise PlanError(f"{path}: {exc}") from exc
    if not isinstance(data, dict):
        raise PlanError(f"{path}: top level must be an object")
    if "place" not in data:
        raise PlanError(f"{path}: missing key 'place'")
    if "slots" not in data:
        raise PlanError(f"{path}: missing key 'slots'")
    raw_place = data["place"]
    if not isinstance(raw_place, dict):
        raise PlanError(f"{path}: place must be an object")
    place = {}
    for ref in raw_place:
        if ref not in problem.parts:
            raise PlanError(f"unknown part {ref!r} in place")
    for ref in sorted(problem.parts):
        if ref not in raw_place:
            raise PlanError(f"missing part {ref!r} in place")
        value = raw_place[ref]
        if not isinstance(value, (list, tuple)) or len(value) != 3:
            raise PlanError(f"part {ref}: expected [x, y, turn]")
        vals = []
        for v in value:
            if not _is_num(v) or not math.isfinite(float(v)):
                raise PlanError(f"part {ref}: expected finite numbers")
            vals.append(float(v))
        place[ref] = vals

    raw_slots = data["slots"]
    if not isinstance(raw_slots, dict):
        raise PlanError(f"{path}: slots must be an object")
    for gname in raw_slots:
        if gname not in problem.slots:
            raise PlanError(f"unknown slot group {gname!r} in slots")
    for gname in sorted(problem.slots):
        if gname not in raw_slots:
            raise PlanError(f"missing slot group {gname!r} in slots")
        group = problem.slots[gname]
        mapping = raw_slots[gname]
        if not isinstance(mapping, dict):
            raise PlanError(f"slot group {gname}: expected an object")
        for sname, token in mapping.items():
            if sname not in group.slots:
                raise PlanError(
                    f"slot group {gname}: unknown slot {sname!r}")
            if not isinstance(token, str):
                raise PlanError(
                    f"slot group {gname} slot {sname}: "
                    "token must be a string")
            if token not in group.tokens:
                raise PlanError(
                    f"slot group {gname}: unknown token {token!r}")
    slots = {
        gname: dict(raw_slots[gname]) for gname in sorted(problem.slots)
    }
    return {"place": place, "slots": slots}


# ---------------------------------------------------------------------------
# Geometry and full evaluation helpers


def rotate_point(x, y, turn):
    """Rotate a turn-0 relative point by KiCad turn degrees (y down)."""
    a = turn % 360.0
    q = round(a / 90.0)
    if abs(a - q * 90.0) <= 1e-9:
        q %= 4
        if q == 0:
            return x, y
        if q == 1:
            return y, -x
        if q == 2:
            return -x, -y
        return -y, x
    r = math.radians(a)
    c, s = math.cos(r), math.sin(r)
    return x * c + y * s, -x * s + y * c


def transform_box(box, x, y, turn):
    x0, y0, x1, y1 = box
    corners = [
        rotate_point(x0, y0, turn),
        rotate_point(x1, y0, turn),
        rotate_point(x1, y1, turn),
        rotate_point(x0, y1, turn),
    ]
    xs = [x + p[0] for p in corners]
    ys = [y + p[1] for p in corners]
    return (min(xs), min(ys), max(xs), max(ys))


def box_axis_distance(a0, a1, b0, b1):
    if a1 <= b0:
        return b0 - a1
    if b1 <= a0:
        return a0 - b1
    return -min(a1, b1) + max(a0, b0)


def box_distance(a, b):
    dx = box_axis_distance(a[0], a[2], b[0], b[2])
    dy = box_axis_distance(a[1], a[3], b[1], b[3])
    return max(dx, dy)


def _point_in_box(x, y, box):
    return (box[0] - TOL <= x <= box[2] + TOL and
            box[1] - TOL <= y <= box[3] + TOL)


@dataclass
class PartRuntime:
    spec: PartSpec
    x: float
    y: float
    turn: float
    boxes: list = field(default_factory=list)
    pad_positions: list = field(default_factory=list)


def update_geometry(part):
    spec = part.spec
    part.boxes = [transform_box(b, part.x, part.y, part.turn)
                  for b in spec.boxes]
    positions = []
    for pad in spec.pads:
        rx, ry = rotate_point(pad.x, pad.y, part.turn)
        positions.append((part.x + rx, part.y + ry))
    part.pad_positions = positions


@dataclass
class NetState:
    name: str
    pads: set = field(default_factory=set)
    edges: list = field(default_factory=list)
    cost: float = 0.0


def segment_box_length(p, q, box):
    px, py = p
    qx, qy = q
    dx, dy = qx - px, qy - py
    t0, t1 = 0.0, 1.0
    for pcoord, delta, lo, hi in (
            (px, dx, box[0], box[2]), (py, dy, box[1], box[3])):
        if abs(delta) <= 1e-15:
            if pcoord < lo or pcoord > hi:
                return 0.0
        else:
            ta = (lo - pcoord) / delta
            tb = (hi - pcoord) / delta
            if ta > tb:
                ta, tb = tb, ta
            if ta > t0:
                t0 = ta
            if tb < t1:
                t1 = tb
            if t0 > t1:
                return 0.0
    if t1 <= t0:
        return 0.0
    return (t1 - t0) * math.hypot(dx, dy)


def connection_length(p, q, obstacles):
    straight = math.hypot(q[0] - p[0], q[1] - p[1])
    length = straight
    for box, extra in obstacles:
        length += extra * segment_box_length(p, q, box)
    return length


def _cross2(ax, ay, bx, by):
    return ax * by - ay * bx


def segments_cross(e1, e2):
    x1, y1, x2, y2 = e1
    x3, y3, x4, y4 = e2
    if (max(x1, x2) <= min(x3, x4) or max(x3, x4) <= min(x1, x2) or
            max(y1, y2) <= min(y3, y4) or max(y3, y4) <= min(y1, y2)):
        return False
    o1 = _cross2(x2 - x1, y2 - y1, x3 - x1, y3 - y1)
    o2 = _cross2(x2 - x1, y2 - y1, x4 - x1, y4 - y1)
    o3 = _cross2(x4 - x3, y4 - y3, x1 - x3, y1 - y3)
    o4 = _cross2(x4 - x3, y4 - y3, x2 - x3, y2 - y3)
    eps = 1e-9
    return ((o1 > eps and o2 < -eps) or (o1 < -eps and o2 > eps)) and (
        (o3 > eps and o4 < -eps) or (o3 < -eps and o4 > eps))


def count_edge_crossings(edges_a, edges_b):
    total = 0
    for e1 in edges_a:
        for e2 in edges_b:
            if segments_cross(e1, e2):
                total += 1
    return total


def single_problems(part, problem):
    spec = part.spec
    ref = spec.ref
    probs = []
    if part.x < spec.xmin - TOL or part.x > spec.xmax + TOL:
        probs.append(
            f"{ref}: x {part.x:g} outside [{spec.xmin:g}, {spec.xmax:g}]")
    if part.y < spec.ymin - TOL or part.y > spec.ymax + TOL:
        probs.append(
            f"{ref}: y {part.y:g} outside [{spec.ymin:g}, {spec.ymax:g}]")
    if not any(abs(part.turn - t) <= TOL for t in spec.turns):
        probs.append(f"{ref}: turn {part.turn:g} not allowed")

    ox0, oy0, ox1, oy1 = problem.outline
    edge = problem.edge
    for bi, box in enumerate(part.boxes):
        if not spec.free_edge:
            if (box[0] < ox0 + edge - TOL or
                    box[1] < oy0 + edge - TOL or
                    box[2] > ox1 - edge + TOL or
                    box[3] > oy1 - edge + TOL):
                probs.append(f"{ref}: box {bi} outside outline edge")
        for wi, window in enumerate(problem.windows):
            if box_distance(box, window) < edge - TOL:
                probs.append(f"{ref}: box {bi} too close to window {wi}")

    for pad in spec.pads:
        for bi, box in enumerate(spec.pads_in):
            if not _point_in_box(pad.x, pad.y, box):
                probs.append(
                    f"{ref}: pad {pad.number} outside pads_in {bi}")
        for bi, box in enumerate(spec.pads_out):
            if _point_in_box(pad.x, pad.y, box):
                probs.append(
                    f"{ref}: pad {pad.number} inside pads_out {bi}")
    return probs


def pair_problems(a, b, problem):
    sa, sb = a.spec, b.spec
    if sa.fixed and sb.fixed:
        return []
    needed = 0.0
    if not sa.loose and not sb.loose:
        needed = max(sa.gap, sb.gap)
    probs = []
    for ia, box_a in enumerate(a.boxes):
        for ib, box_b in enumerate(b.boxes):
            if box_distance(box_a, box_b) < needed - TOL:
                probs.append(
                    f"{sa.ref} and {sb.ref}: boxes {ia},{ib} too close")
    return probs


def group_problems(group, slot_tokens):
    probs = []
    token_slots = {}
    for slot, token in slot_tokens.items():
        token_slots.setdefault(token, []).append(slot)
    for token_name in sorted(group.tokens):
        token = group.tokens[token_name]
        slots = sorted(token_slots.get(token_name, []))
        if not slots:
            probs.append(
                f"slot group {group.name}: token {token_name} not on a slot")
            continue
        if len(slots) > 1:
            probs.append(
                f"slot group {group.name}: token {token_name} on "
                f"{len(slots)} slots")
            continue
        slot = slots[0]
        if token.allow is not None and slot not in token.allow:
            probs.append(
                f"slot group {group.name}: token {token_name} "
                f"not allowed on slot {slot}")
    return probs


def token_net(token, k):
    if token is None:
        return None
    if k < len(token.nets):
        return token.nets[k]
    return None


# ---------------------------------------------------------------------------
# Incremental evaluator


class Evaluator:
    """Holds a plan and updates trees, crossings, overlaps and penalties."""

    def __init__(self, problem, plan_state):
        self.problem = problem
        self.part_refs = tuple(sorted(problem.parts))
        self.parts = {}
        for ref in self.part_refs:
            x, y, turn = plan_state["place"][ref]
            runtime = PartRuntime(problem.parts[ref], float(x), float(y),
                                  float(turn))
            update_geometry(runtime)
            self.parts[ref] = runtime
        self.pad_pos = {}
        for ref in self.part_refs:
            part = self.parts[ref]
            for pad in part.spec.pads:
                self.pad_pos[(ref, pad.index)] = part.pad_positions[pad.index]

        self.slot_tokens = {
            gname: dict(plan_state["slots"].get(gname, {}))
            for gname in sorted(problem.slots)
        }

        # Static pad nets are overridden by slot pins, empty slots have none.
        self.pad_net = {}
        for ref in self.part_refs:
            for pad in self.parts[ref].spec.pads:
                self.pad_net[(ref, pad.index)] = pad.net
        for gname in sorted(problem.slots):
            group = problem.slots[gname]
            for sname in sorted(group.slots):
                for pk in group.slots[sname]:
                    self.pad_net[pk] = None
        for gname in sorted(problem.slots):
            group = problem.slots[gname]
            for sname in sorted(self.slot_tokens[gname]):
                token_name = self.slot_tokens[gname][sname]
                token = group.tokens.get(token_name)
                if token is None:
                    continue
                for k, pk in enumerate(group.slots[sname]):
                    self.pad_net[pk] = token_net(token, k)

        net_names = set()
        for net in self.pad_net.values():
            if net is not None:
                net_names.add(net)
        net_names.update(problem.wire_skip)
        net_names.update(problem.wire_weights)
        net_names.update(problem.cross_skip)
        for group in problem.slots.values():
            for token in group.tokens.values():
                net_names.update(token.nets)
        self.net_names = tuple(sorted(net_names))
        self.cross_net_names = tuple(
            n for n in self.net_names if n not in problem.cross_skip)
        self.nets = {name: NetState(name) for name in self.net_names}
        for pk, net in self.pad_net.items():
            if net is not None:
                self.nets[net].pads.add(pk)

        for name in self.net_names:
            ns = self.nets[name]
            ns.edges, ns.cost = self._compute_net(name)
        self.crossings = 0
        for i, name_a in enumerate(self.cross_net_names):
            edges_a = self.nets[name_a].edges
            if not edges_a:
                continue
            for name_b in self.cross_net_names[i + 1:]:
                edges_b = self.nets[name_b].edges
                if not edges_b:
                    continue
                self.crossings += count_edge_crossings(edges_a, edges_b)

        self.near_values = [
            self._compute_near(term) for term in problem.near
        ]
        self.far_values = [
            self._compute_far(term) for term in problem.far
        ]

        self.single_probs = {}
        for ref in self.part_refs:
            self.single_probs[ref] = single_problems(
                self.parts[ref], problem)
        self.pair_probs = {}
        for i, ref_a in enumerate(self.part_refs):
            for ref_b in self.part_refs[i + 1:]:
                self.pair_probs[(ref_a, ref_b)] = pair_problems(
                    self.parts[ref_a], self.parts[ref_b], problem)
        self.group_probs = {
            gname: group_problems(problem.slots[gname],
                                  self.slot_tokens[gname])
            for gname in sorted(problem.slots)
        }
        self.illegal_count = sum(len(v) for v in self.single_probs.values())
        self.illegal_count += sum(len(v) for v in self.pair_probs.values())
        self.illegal_count += sum(len(v) for v in self.group_probs.values())

    # -- tree and crossing helpers

    def _compute_net(self, name):
        ns = self.nets[name]
        pads = sorted(ns.pads)
        if name in self.problem.wire_skip or len(pads) < 2:
            return [], 0.0
        positions = [self.pad_pos[pk] for pk in pads]
        n = len(pads)
        used = [False] * n
        used[0] = True
        best = [math.inf] * n
        parent = [0] * n
        for j in range(1, n):
            p = positions[0]
            q = positions[j]
            best[j] = math.hypot(q[0] - p[0], q[1] - p[1])
        edges = []
        total = 0.0
        obstacles = self.problem.obstacles
        for _ in range(n - 1):
            v = -1
            bd = math.inf
            for j in range(n):
                if not used[j] and best[j] < bd:
                    bd = best[j]
                    v = j
            if v < 0:
                break
            used[v] = True
            p = positions[parent[v]]
            q = positions[v]
            total += connection_length(p, q, obstacles)
            edges.append((p[0], p[1], q[0], q[1]))
            for j in range(n):
                if not used[j]:
                    r = positions[j]
                    d = math.hypot(r[0] - q[0], r[1] - q[1])
                    if d < best[j]:
                        best[j] = d
                        parent[j] = v
        weight = self.problem.wire_weights.get(
            name, self.problem.wire_default)
        return edges, weight * total

    def _count_cross_others(self, name, edges):
        if not edges or name in self.problem.cross_skip:
            return 0
        count = 0
        for other_name in self.cross_net_names:
            if other_name == name:
                continue
            other_edges = self.nets[other_name].edges
            if other_edges:
                count += count_edge_crossings(edges, other_edges)
        return count

    def _refresh_nets(self, names):
        for name in sorted(set(n for n in names if n is not None)):
            ns = self.nets.get(name)
            if ns is None:
                ns = NetState(name)
                self.nets[name] = ns
            old_edges = ns.edges
            skip_cross = name in self.problem.cross_skip
            if not skip_cross:
                self.crossings -= self._count_cross_others(name, old_edges)
            new_edges, new_cost = self._compute_net(name)
            ns.edges = new_edges
            ns.cost = new_cost
            if not skip_cross:
                self.crossings += self._count_cross_others(name, new_edges)

    # -- near and far

    def _pin_positions(self, pin):
        if pin.kind == "pad":
            return [self.pad_pos[(pin.ref, pin.value)]]
        positions = []
        part = self.parts[pin.ref]
        for pad in part.spec.pads:
            if self.pad_net.get((pin.ref, pad.index)) == pin.value:
                positions.append(part.pad_positions[pad.index])
        return positions

    def _compute_near(self, term):
        pa = self._pin_positions(term.a)
        pb = self._pin_positions(term.b)
        if not pa or not pb:
            return 0.0
        best = math.inf
        for p in pa:
            for q in pb:
                d = math.hypot(q[0] - p[0], q[1] - p[1])
                if d < best:
                    best = d
        if best > term.max_dist:
            return term.cost * (best - term.max_dist)
        return 0.0

    def _compute_far(self, term):
        pa = self.parts[term.a]
        pb = self.parts[term.b]
        d = math.hypot(pb.x - pa.x, pb.y - pa.y)
        if d < term.min_dist:
            return term.cost * (term.min_dist - d)
        return 0.0

    def _update_near_far(self, affected_refs):
        if not affected_refs:
            return
        for i, term in enumerate(self.problem.near):
            if term.refs & affected_refs:
                self.near_values[i] = self._compute_near(term)
        for i, term in enumerate(self.problem.far):
            if term.refs & affected_refs:
                self.far_values[i] = self._compute_far(term)

    # -- legality updates

    def _replace_single(self, ref):
        old = len(self.single_probs[ref])
        new_list = single_problems(self.parts[ref], self.problem)
        self.single_probs[ref] = new_list
        self.illegal_count += len(new_list) - old

    def _replace_pair(self, ref_a, ref_b):
        if ref_a > ref_b:
            ref_a, ref_b = ref_b, ref_a
        key = (ref_a, ref_b)
        old = len(self.pair_probs[key])
        new_list = pair_problems(
            self.parts[ref_a], self.parts[ref_b], self.problem)
        self.pair_probs[key] = new_list
        self.illegal_count += len(new_list) - old

    def _replace_group(self, gname):
        old = len(self.group_probs[gname])
        new_list = group_problems(
            self.problem.slots[gname], self.slot_tokens[gname])
        self.group_probs[gname] = new_list
        self.illegal_count += len(new_list) - old

    # -- mutations

    def set_part(self, ref, x, y, turn):
        part = self.parts[ref]
        old = (part.x, part.y, part.turn)
        if old == (x, y, turn):
            return old
        part.x, part.y, part.turn = float(x), float(y), float(turn)
        update_geometry(part)
        for pad in part.spec.pads:
            self.pad_pos[(ref, pad.index)] = part.pad_positions[pad.index]
        affected_nets = {
            self.pad_net[(ref, pad.index)]
            for pad in part.spec.pads
            if self.pad_net.get((ref, pad.index)) is not None
        }
        self._refresh_nets(affected_nets)
        self._replace_single(ref)
        for other in self.part_refs:
            if other != ref:
                self._replace_pair(ref, other)
        self._update_near_far({ref})
        return old

    def set_group_slots(self, gname, new_slots):
        old_slots = dict(self.slot_tokens[gname])
        if old_slots == new_slots:
            return old_slots
        group = self.problem.slots[gname]
        changed = sorted(set(old_slots) | set(new_slots))
        affected_nets = set()
        affected_refs = set()
        for sname in changed:
            old_token_name = old_slots.get(sname)
            new_token_name = new_slots.get(sname)
            if old_token_name == new_token_name:
                continue
            old_token = (group.tokens.get(old_token_name)
                         if old_token_name is not None else None)
            new_token = (group.tokens.get(new_token_name)
                         if new_token_name is not None else None)
            for k, pk in enumerate(group.slots[sname]):
                old_net = token_net(old_token, k)
                new_net = token_net(new_token, k)
                if old_net == new_net:
                    continue
                if old_net is not None:
                    self.nets[old_net].pads.discard(pk)
                    affected_nets.add(old_net)
                if new_net is not None:
                    ns = self.nets.get(new_net)
                    if ns is None:
                        ns = NetState(new_net)
                        self.nets[new_net] = ns
                    ns.pads.add(pk)
                    affected_nets.add(new_net)
                self.pad_net[pk] = new_net
                affected_refs.add(pk[0])
        self.slot_tokens[gname] = dict(new_slots)
        self._refresh_nets(affected_nets)
        self._replace_group(gname)
        self._update_near_far(affected_refs)
        return old_slots

    # -- metrics and state

    def current_total(self):
        wire = math.fsum(self.nets[n].cost for n in self.net_names)
        near = math.fsum(self.near_values)
        far = math.fsum(self.far_values)
        return (wire + self.problem.cross_cost * self.crossings +
                near + far)

    def metrics(self):
        wire = math.fsum(self.nets[n].cost for n in self.net_names)
        near = math.fsum(self.near_values)
        far = math.fsum(self.far_values)
        total = (wire + self.problem.cross_cost * self.crossings +
                 near + far)
        return {
            "wire": wire,
            "crossings": self.crossings,
            "near": near,
            "far": far,
            "total": total,
            "illegal": self.illegal_count,
        }

    def all_problems(self):
        probs = []
        for ref in self.part_refs:
            probs.extend(self.single_probs[ref])
        for key in sorted(self.pair_probs):
            probs.extend(self.pair_probs[key])
        for gname in sorted(self.group_probs):
            probs.extend(self.group_probs[gname])
        return probs

    def snapshot_state(self):
        place = {}
        for ref in self.part_refs:
            part = self.parts[ref]
            place[ref] = [part.x, part.y, part.turn]
        slots = {
            gname: dict(self.slot_tokens[gname])
            for gname in sorted(self.slot_tokens)
        }
        return {"place": place, "slots": slots}


# ---------------------------------------------------------------------------
# Moves


def _grid_bounds(lo, hi):
    imin = math.ceil(lo / GRID - 1e-9)
    imax = math.floor(hi / GRID + 1e-9)
    return imin, imax


def _grid_value(index):
    return round(index * GRID, 6)


def _random_grid(rng, lo, hi, current):
    if abs(hi - lo) <= 1e-12:
        return current
    imin, imax = _grid_bounds(lo, hi)
    if imin > imax:
        # A range with no grid point: keep the nearest point in the range.
        value = round((lo + hi) / 2.0 / GRID) * GRID
        return min(max(value, lo), hi)
    return _grid_value(rng.randint(imin, imax))


def _clamp_grid(value, lo, hi, current):
    if abs(hi - lo) <= 1e-12:
        return current
    imin, imax = _grid_bounds(lo, hi)
    if imin > imax:
        return min(max(value, lo), hi)
    index = round(value / GRID)
    if index < imin:
        index = imin
    elif index > imax:
        index = imax
    return _grid_value(index)


def _on_grid(value):
    return abs(value / GRID - round(value / GRID)) <= 1e-5


def random_plan(problem, rng):
    place = {}
    for ref in sorted(problem.parts):
        spec = problem.parts[ref]
        x = (spec.xmin if spec.x_fixed
             else _random_grid(rng, spec.xmin, spec.xmax, spec.xmin))
        y = (spec.ymin if spec.y_fixed
             else _random_grid(rng, spec.ymin, spec.ymax, spec.ymin))
        turn = rng.choice(spec.turns)
        place[ref] = [x, y, turn]
    slots = {}
    for gname in sorted(problem.slots):
        group = problem.slots[gname]
        token_names = sorted(group.tokens)
        rng.shuffle(token_names)
        unused = sorted(group.slots)
        chosen = {}
        for tname in token_names:
            token = group.tokens[tname]
            if token.allow is None:
                allowed = list(unused)
            else:
                allowed = [s for s in unused if s in token.allow]
            if not allowed:
                continue
            slot = rng.choice(allowed)
            chosen[slot] = tname
            unused.remove(slot)
        slots[gname] = chosen
    return {"place": place, "slots": slots}


def _move_shift(ev, rng, progress):
    movable = [
        ref for ref in ev.part_refs
        if not (ev.parts[ref].spec.x_fixed and ev.parts[ref].spec.y_fixed)
    ]
    if not movable:
        return []
    ref = rng.choice(movable)
    part = ev.parts[ref]
    spec = part.spec
    sigma = max(GRID, 20.0 * ((1.0 - progress) ** 2) + GRID)
    dxi = round(rng.gauss(0.0, sigma) / GRID)
    dyi = round(rng.gauss(0.0, sigma) / GRID)
    if dxi == 0 and dyi == 0:
        if not spec.x_fixed:
            dxi = 1 if rng.random() < 0.5 else -1
        elif not spec.y_fixed:
            dyi = 1 if rng.random() < 0.5 else -1
    newx = part.x
    newy = part.y
    if not spec.x_fixed:
        imin, imax = _grid_bounds(spec.xmin, spec.xmax)
        if imin <= imax:
            idx = round(part.x / GRID) + dxi
            idx = min(imax, max(imin, idx))
            newx = _grid_value(idx)
    if not spec.y_fixed:
        imin, imax = _grid_bounds(spec.ymin, spec.ymax)
        if imin <= imax:
            idx = round(part.y / GRID) + dyi
            idx = min(imax, max(imin, idx))
            newy = _grid_value(idx)
    if newx == part.x and newy == part.y:
        return []
    old = ev.set_part(ref, newx, newy, part.turn)
    return [("part", ref, old[0], old[1], old[2])]


def _move_random(ev, rng, progress):
    movable = [
        ref for ref in ev.part_refs
        if not (ev.parts[ref].spec.x_fixed and ev.parts[ref].spec.y_fixed)
    ]
    if not movable:
        return []
    ref = rng.choice(movable)
    part = ev.parts[ref]
    spec = part.spec
    newx = (part.x if spec.x_fixed
            else _random_grid(rng, spec.xmin, spec.xmax, part.x))
    newy = (part.y if spec.y_fixed
            else _random_grid(rng, spec.ymin, spec.ymax, part.y))
    if newx == part.x and newy == part.y:
        return []
    old = ev.set_part(ref, newx, newy, part.turn)
    return [("part", ref, old[0], old[1], old[2])]


def _move_turn(ev, rng, progress):
    choices = [ref for ref in ev.part_refs
               if len(ev.parts[ref].spec.turns) > 1]
    if not choices:
        return []
    ref = rng.choice(choices)
    part = ev.parts[ref]
    spec = part.spec
    others = [t for t in spec.turns
              if abs(t - part.turn) > TOL]
    if not others:
        return []
    newturn = rng.choice(others)
    old = ev.set_part(ref, part.x, part.y, newturn)
    return [("part", ref, old[0], old[1], old[2])]


def _compatible_place(spec, x, y):
    if x < spec.xmin - TOL or x > spec.xmax + TOL:
        return False
    if y < spec.ymin - TOL or y > spec.ymax + TOL:
        return False
    if not spec.x_fixed and not _on_grid(x):
        return False
    if not spec.y_fixed and not _on_grid(y):
        return False
    return True


def _move_swap(ev, rng, progress):
    if len(ev.part_refs) < 2:
        return []
    refs = list(ev.part_refs)
    for _ in range(30):
        a, b = rng.sample(refs, 2)
        pa, pb = ev.parts[a], ev.parts[b]
        if not (_compatible_place(pa.spec, pb.x, pb.y) and
                _compatible_place(pb.spec, pa.x, pa.y)):
            continue
        if pa.x == pb.x and pa.y == pb.y:
            continue
        old_a = ev.set_part(a, pb.x, pb.y, pa.turn)
        old_b = ev.set_part(b, pa.x, pa.y, pb.turn)
        return [
            ("part", a, old_a[0], old_a[1], old_a[2]),
            ("part", b, old_b[0], old_b[1], old_b[2]),
        ]
    return []


def _move_near(ev, rng, progress):
    movable = [
        ref for ref in ev.part_refs
        if not (ev.parts[ref].spec.x_fixed and ev.parts[ref].spec.y_fixed)
    ]
    if not movable:
        return []
    for _ in range(40):
        a = rng.choice(movable)
        pa = ev.parts[a]
        entries = []
        for pad in pa.spec.pads:
            net = ev.pad_net.get((a, pad.index))
            if net is not None:
                entries.append((pad.index, net))
        if not entries:
            continue
        idx, net = rng.choice(entries)
        others = sorted(
            pk for pk in ev.nets[net].pads if pk[0] != a)
        if not others:
            continue
        q = rng.choice(others)
        qpos = ev.pad_pos[q]
        pad = pa.spec.pads[idx]
        rx, ry = rotate_point(pad.x, pad.y, pa.turn)
        jitter_x = rng.randint(-10, 10) * GRID
        jitter_y = rng.randint(-10, 10) * GRID
        tx = qpos[0] - rx + jitter_x
        ty = qpos[1] - ry + jitter_y
        newx = _clamp_grid(tx, pa.spec.xmin, pa.spec.xmax, pa.x)
        newy = _clamp_grid(ty, pa.spec.ymin, pa.spec.ymax, pa.y)
        if newx == pa.x and newy == pa.y:
            continue
        old = ev.set_part(a, newx, newy, pa.turn)
        return [("part", a, old[0], old[1], old[2])]
    return []


def _move_token(ev, rng, progress):
    groups = [g for g in sorted(ev.problem.slots)
              if ev.problem.slots[g].slots]
    if not groups:
        return []
    gname = rng.choice(groups)
    group = ev.problem.slots[gname]
    slots_sorted = sorted(group.slots)
    current = ev.slot_tokens[gname]
    free = [s for s in slots_sorted if s not in current]
    if not free:
        return []
    all_tokens = sorted(group.tokens)
    if not all_tokens:
        return []
    used = set(current.values())
    unplaced = [t for t in all_tokens if t not in used]
    if unplaced and rng.random() < 0.7:
        token_name = rng.choice(unplaced)
    else:
        token_name = rng.choice(all_tokens)
    token = group.tokens[token_name]
    if token.allow is not None:
        allowed_free = [s for s in free if s in token.allow]
        slot = rng.choice(allowed_free if allowed_free else free)
    else:
        slot = rng.choice(free)
    new_slots = {
        s: t for s, t in current.items() if t != token_name
    }
    new_slots[slot] = token_name
    old = ev.set_group_slots(gname, new_slots)
    return [("slots", gname, old)]


def _move_token_swap(ev, rng, progress):
    groups = [g for g in sorted(ev.problem.slots)
              if len(ev.slot_tokens[g]) >= 2]
    if not groups:
        return []
    gname = rng.choice(groups)
    occupied = sorted(ev.slot_tokens[gname])
    a, b = rng.sample(occupied, 2)
    new_slots = dict(ev.slot_tokens[gname])
    new_slots[a], new_slots[b] = new_slots[b], new_slots[a]
    old = ev.set_group_slots(gname, new_slots)
    return [("slots", gname, old)]


def apply_move(ev, kind, rng, progress):
    if kind == "shift":
        return _move_shift(ev, rng, progress)
    if kind == "random":
        return _move_random(ev, rng, progress)
    if kind == "turn":
        return _move_turn(ev, rng, progress)
    if kind == "swap":
        return _move_swap(ev, rng, progress)
    if kind == "near":
        return _move_near(ev, rng, progress)
    if kind == "token_move":
        return _move_token(ev, rng, progress)
    if kind == "token_swap":
        return _move_token_swap(ev, rng, progress)
    raise ValueError(f"unknown move kind {kind}")


def revert_move(ev, undo):
    for entry in reversed(undo or []):
        if entry[0] == "part":
            _, ref, x, y, turn = entry
            ev.set_part(ref, x, y, turn)
        elif entry[0] == "slots":
            _, gname, old = entry
            ev.set_group_slots(gname, old)


# ---------------------------------------------------------------------------
# Search


def _run_seed(problem, seed_index, seed_value, use_start, start_state,
              moves, deadline, total_seconds):
    rng = random.Random(seed_value)
    if use_start and start_state is not None:
        state = {
            "place": {r: list(v) for r, v in start_state["place"].items()},
            "slots": {g: dict(v) for g, v in start_state["slots"].items()},
        }
    else:
        state = random_plan(problem, rng)
    ev = Evaluator(problem, state)
    scale = max(1.0, abs(ev.current_total()))
    t_start = max(1.0, 0.2 * scale)
    t_end = max(1e-5, t_start * 1e-4)
    penalty_end = max(1e5, scale * 1e4)

    best_state = None
    best_total = None
    if ev.illegal_count == 0:
        best_total = ev.current_total()
        best_state = ev.snapshot_state()

    start_clock = time.monotonic()
    step = 0
    if moves is not None:
        total_moves = moves
        for step in range(total_moves):
            progress = (step / (total_moves - 1)
                        if total_moves > 1 else 1.0)
            temperature = t_start * ((t_end / t_start) ** progress)
            penalty = penalty_end * (progress ** 8)
            old_energy = (ev.current_total() +
                          penalty * ev.illegal_count)
            if problem.slots:
                kind = rng.choice(MOVE_KINDS)
            else:
                kind = rng.choice(MOVE_KINDS[:5])
            undo = apply_move(ev, kind, rng, progress)
            new_energy = (ev.current_total() +
                          penalty * ev.illegal_count)
            delta = new_energy - old_energy
            if delta <= 0.0 or (
                    temperature > 0.0 and
                    rng.random() < math.exp(-delta / temperature)):
                if ev.illegal_count == 0:
                    total = ev.current_total()
                    if best_total is None or total < best_total:
                        best_total = total
                        best_state = ev.snapshot_state()
            else:
                revert_move(ev, undo)
        moves_done = total_moves
    else:
        while True:
            now = time.monotonic()
            if now >= deadline:
                break
            elapsed_all = total_seconds - max(0.0, deadline - now)
            progress = min(1.0, max(0.0, elapsed_all / total_seconds))
            temperature = t_start * ((t_end / t_start) ** progress)
            penalty = penalty_end * (progress ** 8)
            old_energy = (ev.current_total() +
                          penalty * ev.illegal_count)
            if problem.slots:
                kind = rng.choice(MOVE_KINDS)
            else:
                kind = rng.choice(MOVE_KINDS[:5])
            undo = apply_move(ev, kind, rng, progress)
            new_energy = (ev.current_total() +
                          penalty * ev.illegal_count)
            delta = new_energy - old_energy
            if delta <= 0.0 or (
                    temperature > 0.0 and
                    rng.random() < math.exp(-delta / temperature)):
                if ev.illegal_count == 0:
                    total = ev.current_total()
                    if best_total is None or total < best_total:
                        best_total = total
                        best_state = ev.snapshot_state()
            else:
                revert_move(ev, undo)
            step += 1
        moves_done = step
    elapsed = time.monotonic() - start_clock

    if best_state is not None:
        chosen = best_state
        kept_total = best_total
    else:
        chosen = ev.snapshot_state()
        kept_total = ev.current_total()
    fresh = Evaluator(problem, chosen)
    metrics = fresh.metrics()
    problems = fresh.all_problems()
    if abs(metrics["total"] - kept_total) > 1e-6:
        raise RuntimeError(
            f"seed {seed_value}: incremental total {kept_total!r} "
            f"does not match full recomputation {metrics['total']!r}")
    return {
        "index": seed_index,
        "seed": seed_value,
        "plan": fresh.snapshot_state(),
        "metrics": metrics,
        "problems": problems,
        "moves": moves_done,
        "elapsed": elapsed,
        "moves_per_second": (moves_done / elapsed if elapsed > 0 else 0.0),
    }


def _worker_entry(conn, problem_path, job):
    try:
        problem = load_problem(problem_path)
        result = _run_seed(
            problem,
            job["index"],
            job["seed"],
            job["use_start"],
            job.get("start_state"),
            job["moves"],
            job["deadline"],
            job["total_seconds"],
        )
        conn.send(("ok", result))
    except BaseException as exc:  # report any failure to the parent
        conn.send(("err", str(exc) + "\n" + traceback.format_exc()))
    finally:
        conn.close()


def _parse_turn_number(turn):
    if isinstance(turn, float) and turn.is_integer():
        return int(turn)
    return turn


def _clean_number(value):
    if isinstance(value, float):
        if abs(value) < 5e-10:
            value = 0.0
        return value
    return value


def _plan_json(state, metrics, problems):
    place = {}
    for ref in sorted(state["place"]):
        x, y, turn = state["place"][ref]
        place[ref] = [_clean_number(round(float(x), 6)),
                      _clean_number(round(float(y), 6)),
                      _parse_turn_number(round(float(turn), 6))]
    slots = {
        g: {s: t for s, t in sorted(mapping.items())}
        for g, mapping in sorted(state["slots"].items())
    }
    return {
        "place": place,
        "slots": slots,
        "metrics": {
            "wire": metrics["wire"],
            "crossings": metrics["crossings"],
            "near": metrics["near"],
            "far": metrics["far"],
            "total": metrics["total"],
            "illegal": metrics["illegal"],
        },
        "problems": problems,
    }


def _net_color(name):
    if not name:
        return "#888888"
    digest = hashlib.sha1(name.encode("utf-8")).digest()
    h = digest[0] / 255.0
    s = 0.65 + digest[1] / 255.0 * 0.20
    v = 0.55 + digest[2] / 255.0 * 0.25
    r, g, b = colorsys.hsv_to_rgb(h, s, v)
    return f"#{round(r * 255):02x}{round(g * 255):02x}{round(b * 255):02x}"


def render_svg(problem, ev, path):
    xs = [problem.outline[0], problem.outline[2]]
    ys = [problem.outline[1], problem.outline[3]]
    for box in problem.windows:
        xs.extend((box[0], box[2]))
        ys.extend((box[1], box[3]))
    for box, _ in problem.obstacles:
        xs.extend((box[0], box[2]))
        ys.extend((box[1], box[3]))
    for part in ev.parts.values():
        for box in part.boxes:
            xs.extend((box[0], box[2]))
            ys.extend((box[1], box[3]))
    margin = 3.0
    x0, x1 = min(xs) - margin, max(xs) + margin
    y0, y1 = min(ys) - margin, max(ys) + margin
    width = max(1e-3, x1 - x0)
    height = max(1e-3, y1 - y0)
    font = max(0.6, min(2.5, min(width, height) / 70.0))
    pad_r = max(0.18, min(0.6, min(width, height) / 250.0))
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="{x0:.4f} {y0:.4f} {width:.4f} {height:.4f}" '
        f'width="{width:.2f}mm" height="{height:.2f}mm">',
        f'<rect x="{x0:.4f}" y="{y0:.4f}" width="{width:.4f}" '
        f'height="{height:.4f}" fill="#ffffff"/>',
    ]
    ox0, oy0, ox1, oy1 = problem.outline
    lines.append(
        f'<rect class="outline" x="{ox0:.4f}" y="{oy0:.4f}" '
        f'width="{ox1 - ox0:.4f}" height="{oy1 - oy0:.4f}" '
        f'fill="#f7f7f7" stroke="#000000" stroke-width="0.4"/>')
    for i, (wx0, wy0, wx1, wy1) in enumerate(problem.windows):
        lines.append(
            f'<rect class="window window-{i}" x="{wx0:.4f}" '
            f'y="{wy0:.4f}" width="{wx1 - wx0:.4f}" '
            f'height="{wy1 - wy0:.4f}" fill="#ffffff" '
            f'stroke="#000000" stroke-width="0.25" '
            f'stroke-dasharray="1 0.5"/>')
    for i, (box, extra) in enumerate(problem.obstacles):
        bx0, by0, bx1, by1 = box
        lines.append(
            f'<rect class="obstacle obstacle-{i}" x="{bx0:.4f}" '
            f'y="{by0:.4f}" width="{bx1 - bx0:.4f}" '
            f'height="{by1 - by0:.4f}" fill="#ffd49a" '
            f'fill-opacity="0.55" stroke="#b06a00" '
            f'stroke-width="0.2" data-extra="{escape(str(extra))}"/>')
    for net_name in ev.net_names:
        ns = ev.nets[net_name]
        if not ns.edges:
            continue
        color = _net_color(net_name)
        for ex1, ey1, ex2, ey2 in ns.edges:
            lines.append(
                f'<line class="net" data-net="{escape(net_name)}" '
                f'x1="{ex1:.4f}" y1="{ey1:.4f}" '
                f'x2="{ex2:.4f}" y2="{ey2:.4f}" '
                f'stroke="{color}" stroke-width="0.28" '
                f'stroke-linecap="round"/>')
    for ref in ev.part_refs:
        part = ev.parts[ref]
        for bi, box in enumerate(part.boxes):
            bx0, by0, bx1, by1 = box
            lines.append(
                f'<rect class="part-box" data-part="{escape(ref)}" '
                f'x="{bx0:.4f}" y="{by0:.4f}" '
                f'width="{bx1 - bx0:.4f}" height="{by1 - by0:.4f}" '
                f'fill="#6f9cff" fill-opacity="0.14" '
                f'stroke="#334466" stroke-width="0.2"/>')
        lines.append(
            f'<text class="part-name" data-part="{escape(ref)}" '
            f'x="{part.x:.4f}" y="{part.y:.4f}" '
            f'font-family="sans-serif" font-size="{font:.3f}" '
            f'text-anchor="middle" dominant-baseline="middle" '
            f'fill="#111111">{escape(ref)}</text>')
        for pad in part.spec.pads:
            px, py = part.pad_positions[pad.index]
            net = ev.pad_net.get((ref, pad.index))
            color = _net_color(net) if net else "#666666"
            lines.append(
                f'<circle class="pad" data-part="{escape(ref)}" '
                f'data-pad="{escape(pad.number)}" '
                f'cx="{px:.4f}" cy="{py:.4f}" r="{pad_r:.3f}" '
                f'fill="{color}" stroke="#ffffff" stroke-width="0.08"/>')
    lines.append("</svg>")
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def plans_alike(problem, state_a, state_b):
    for ref in problem.anchors:
        ax, ay, at = state_a["place"][ref]
        bx, by, bt = state_b["place"][ref]
        diff = abs((float(at) - float(bt)) % 360.0)
        diff = min(diff, 360.0 - diff)
        if diff > TOL:
            return False
        if math.hypot(float(ax) - float(bx), float(ay) - float(by)) >= 5.0:
            return False
    return True


def _run_jobs(problem_path, jobs, max_workers):
    try:
        ctx = multiprocessing.get_context("fork")
    except ValueError:
        ctx = multiprocessing.get_context("spawn")
    pending = deque(range(len(jobs)))
    running = {}
    results = [None] * len(jobs)
    errors = []

    def start_one():
        idx = pending.popleft()
        parent_conn, child_conn = ctx.Pipe(duplex=False)
        proc = ctx.Process(
            target=_worker_entry,
            args=(child_conn, problem_path, jobs[idx]))
        proc.start()
        child_conn.close()
        running[proc] = (idx, parent_conn)

    while pending or running:
        while pending and len(running) < max_workers:
            start_one()
        for proc in list(running):
            idx, conn = running[proc]
            if conn.poll():
                try:
                    status, payload = conn.recv()
                except EOFError:
                    status, payload = "err", f"seed {jobs[idx]['index']} died"
                conn.close()
                proc.join()
                del running[proc]
                if status == "ok":
                    results[idx] = payload
                else:
                    errors.append(payload)
            elif not proc.is_alive():
                conn.close()
                proc.join()
                del running[proc]
                errors.append(f"seed {jobs[idx]['index']} died")
        if running:
            time.sleep(0.005)
    if errors:
        raise RuntimeError(errors[0])
    return results


def run_search(problem, problem_path, args):
    jobs = args.jobs
    if jobs is None:
        jobs = max(1, (os.cpu_count() or 2) - 2)
    if jobs < 1:
        raise ValueError("--jobs must be at least 1")
    seeds = args.seeds
    if seeds is None:
        seeds = 2 * jobs
    if seeds < 1:
        raise ValueError("--seeds must be at least 1")
    keep = args.keep
    if keep < 1:
        raise ValueError("--keep must be at least 1")
    if args.seconds is not None and args.seconds <= 0:
        raise ValueError("--seconds must be positive")
    if args.moves is not None and args.moves < 0:
        raise ValueError("--moves must not be negative")

    start_state = None
    if args.start is not None:
        start_state = load_plan(args.start, problem)

    base_seed = args.seed
    max_workers = min(jobs, seeds)
    total_seconds = args.seconds
    if total_seconds is not None:
        waves = (seeds + max_workers - 1) // max_workers
        slice_seconds = total_seconds / waves
        global_start = time.monotonic()
    else:
        slice_seconds = None
        global_start = None
    job_list = []
    for index in range(seeds):
        if total_seconds is not None:
            wave = index // max_workers
            slice_start = global_start + wave * slice_seconds
            deadline = slice_start + slice_seconds
            job_seconds = slice_seconds
        else:
            deadline = None
            job_seconds = None
        job_list.append({
            "index": index,
            "seed": base_seed + index,
            "use_start": (start_state is not None and index % 2 == 0),
            "start_state": start_state,
            "moves": args.moves,
            "deadline": deadline,
            "total_seconds": job_seconds,
        })
    results = _run_jobs(problem_path, job_list, max_workers)

    results.sort(key=lambda r: (
        0 if r["metrics"]["illegal"] == 0 else 1,
        r["metrics"]["total"],
        r["index"],
    ))
    kept = []
    for result in results:
        if any(plans_alike(problem, result["plan"], other["plan"])
               for other in kept):
            continue
        kept.append(result)
        if len(kept) >= keep:
            break

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in list(out_dir.glob("plan-*.json")) + list(
            out_dir.glob("plan-*.svg")):
        try:
            old.unlink()
        except OSError:
            pass
    table = [
        "# Floor plan search",
        "",
        "| plan | total | wire | crossings | near | far | illegal | seed "
        "| moves per second |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for number, result in enumerate(kept, 1):
        base = f"plan-{number:02d}"
        state = result["plan"]
        metrics = result["metrics"]
        problems = result["problems"]
        plan_doc = _plan_json(state, metrics, problems)
        (out_dir / f"{base}.json").write_text(
            json.dumps(plan_doc, indent=2, sort_keys=True) + "\n",
            encoding="utf-8")
        ev = Evaluator(problem, state)
        render_svg(problem, ev, out_dir / f"{base}.svg")
        table.append(
            f"| {base}.json | {metrics['total']:.3f} | "
            f"{metrics['wire']:.3f} | {metrics['crossings']} | "
            f"{metrics['near']:.3f} | {metrics['far']:.3f} | "
            f"{metrics['illegal']} | {result['seed']} | "
            f"{result['moves_per_second']:.1f} |")
    (out_dir / "summary.md").write_text(
        "\n".join(table) + "\n", encoding="utf-8")
    return kept


# ---------------------------------------------------------------------------
# CLI


def _print_score(problem, plan_state):
    ev = Evaluator(problem, plan_state)
    metrics = ev.metrics()
    problems = ev.all_problems()
    for key in ("wire",):
        print(f"{key}: {metrics[key]:.6f}")
    print(f"crossings: {metrics['crossings']}")
    for key in ("near", "far", "total"):
        print(f"{key}: {metrics[key]:.6f}")
    print(f"illegal: {len(problems)}")
    for text in problems:
        print(f"problem: {text}")


def build_parser():
    parser = argparse.ArgumentParser(
        description="Floor plan scoring and simulated annealing search.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    score = sub.add_parser("score", help="score one plan against a problem")
    score.add_argument("problem", help="problem JSON file")
    score.add_argument("plan", help="plan JSON file")

    search = sub.add_parser(
        "search", help="search for the best floor plans with annealing")
    search.add_argument("problem", help="problem JSON file")
    search.add_argument("--out", required=True, help="output directory")
    timing = search.add_mutually_exclusive_group(required=True)
    timing.add_argument("--seconds", type=float,
                        help="wall time for all seeds together")
    timing.add_argument("--moves", type=int,
                        help="moves per seed (deterministic)")
    search.add_argument("--jobs", type=int,
                        help="seeds running at once (default: cores - 2)")
    search.add_argument("--seeds", type=int,
                        help="number of seeds (default: twice jobs)")
    search.add_argument("--seed", type=int, default=1,
                        help="base random seed (default: 1)")
    search.add_argument("--keep", type=int, default=8,
                        help="number of plans to keep (default: 8)")
    search.add_argument("--start", help="start plan JSON file")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "score":
        try:
            problem = load_problem(args.problem)
            plan_state = load_plan(args.plan, problem)
        except (ProblemError, PlanError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        _print_score(problem, plan_state)
        return 0

    try:
        problem = load_problem(args.problem)
        run_search(problem, args.problem, args)
    except (ProblemError, PlanError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
