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
import re
import sys
import time
import traceback
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape

TOL = 1e-6
GRID = 0.05
# probe-off-5v in docs/placement-constraints.yaml. A unit test compares them.
PROBE_GAP = 2.5
PROBE_5V = ("VBUS_RAW", "+5V", "+5V_PANEL")
PROBE_EXEMPT = ("GND",)
PENALTY_CONSTANT = 1.0
PENALTY_SLOPE = 4.0
MOVE_KINDS = (
    "shift", "random", "turn", "swap", "near", "token_move", "token_swap",
)
GENERATED_PLAN_RE = re.compile(
    r"^plan-(?:0[1-9]|[1-9][0-9]+)\.(?:json|svg)$")


class ProblemError(Exception):
    """Bad problem file or unknown problem entry."""


class PlanError(Exception):
    """Bad plan file or unknown plan entry."""


# ---------------------------------------------------------------------------
# Problem and plan loading


def _is_num(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _finite_float(value):
    if not _is_num(value):
        return None
    try:
        number = float(value)
    except (OverflowError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def _num(value, what):
    number = _finite_float(value)
    if number is None:
        raise ProblemError(f"{what}: expected a finite number")
    return number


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


def _string_list(value, what):
    if not isinstance(value, list):
        raise ProblemError(f"{what}: expected a list of strings")
    out = []
    for i, item in enumerate(value):
        if not isinstance(item, str):
            raise ProblemError(f"{what}[{i}]: expected a string")
        out.append(item)
    return out


def _number_str(value):
    if isinstance(value, bool):
        raise ProblemError("pad number: expected a number or string")
    if isinstance(value, int):
        try:
            return str(value)
        except ValueError:
            raise ProblemError(
                "pad number: integer too large") from None
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ProblemError(
                "pad number: expected a finite number or string")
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
    box: tuple | None = None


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
    fixed_value: bool = field(default=False, init=False)
    probes: list = field(default_factory=list, init=False)  # test pads that must stay off 5 V
    live: list = field(default_factory=list, init=False)    # 5 V pads

    def __post_init__(self):
        # Nets from a slot group do not count: no free pin may carry 5 V.
        self.live = [p for p in self.pads if p.net in PROBE_5V]
        if self.ref.startswith("TP"):
            self.probes = [p for p in self.pads
                           if p.net not in PROBE_5V + PROBE_EXEMPT]
        self.fixed_value = (
            abs(self.xmax - self.xmin) <= 1e-12 and
            abs(self.ymax - self.ymin) <= 1e-12 and
            len(self.turns) == 1)

    @property
    def x_fixed(self):
        return abs(self.xmax - self.xmin) <= 1e-12

    @property
    def y_fixed(self):
        return abs(self.ymax - self.ymin) <= 1e-12

    @property
    def fixed(self):
        return self.fixed_value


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


def _allowed_group_slots(group, token_name):
    token = group.tokens[token_name]
    if token.allow is None:
        return sorted(group.slots)
    return sorted(s for s in token.allow if s in group.slots)


def _match_group(group, rng=None):
    """Find a complete token-to-slot matching, or raise ProblemError."""
    tokens = sorted(group.tokens)
    allowed = {
        t: _allowed_group_slots(group, t)
        for t in tokens
    }
    if rng is not None:
        rng.shuffle(tokens)
        for t in tokens:
            rng.shuffle(allowed[t])
    match_slot = {}

    def augment(token_name, seen):
        for slot in allowed[token_name]:
            if slot in seen:
                continue
            seen.add(slot)
            previous = match_slot.get(slot)
            if previous is None or augment(previous, seen):
                match_slot[slot] = token_name
                return True
        return False

    for token_name in tokens:
        if not augment(token_name, set()):
            raise ProblemError(
                f"slot group {group.name}: no complete token assignment")
    return {slot: token for slot, token in match_slot.items()}


def _assign_group(group, rng):
    """Random assignment, putting the most constrained tokens first."""
    allowed = {
        t: _allowed_group_slots(group, t)
        for t in sorted(group.tokens)
    }
    order = sorted(group.tokens)
    rng.shuffle(order)
    order.sort(key=lambda t: len(allowed[t]))
    unused = set(group.slots)
    chosen = {}
    stuck = False
    for token_name in order:
        free = [s for s in allowed[token_name] if s in unused]
        if not free:
            stuck = True
            break
        slot = rng.choice(free)
        chosen[slot] = token_name
        unused.remove(slot)
    if stuck:
        chosen = _match_group(group, rng)
    return chosen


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
    except (OSError, ValueError, OverflowError) as exc:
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
            if not isinstance(p, (list, tuple)) or len(p) not in (4, 6):
                raise ProblemError(
                    f"part {ref}: pad {i} must be [number, net, x, y] "
                    "or [number, net, x, y, width, height]")
            number = _number_str(p[0])
            net = p[1]
            if net is not None and not isinstance(net, str):
                raise ProblemError(f"part {ref}: pad {number} net is bad")
            px = _num(p[2], f"part {ref} pad {number} x")
            py = _num(p[3], f"part {ref} pad {number} y")
            if number in pad_by_number:
                raise ProblemError(f"part {ref}: duplicate pad {number}")
            pad = PadSpec(number, len(pads), net, px, py)
            if len(p) == 6:
                w = _num(p[4], f"part {ref} pad {number} width") / 2
                h = _num(p[5], f"part {ref} pad {number} height") / 2
                if w <= 0 or h <= 0:
                    raise ProblemError(
                        f"part {ref}: pad {number} size must be above 0")
                pad.box = (px - w, py - h, px + w, py + h)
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

    # Without the size of these pads the rule could not be kept.
    probing = [p for p in parts.values() if p.probes]
    feeding = [p for p in parts.values() if p.live]
    if probing and feeding and not all(
            p.fixed_value for p in probing + feeding):
        for part in probing + feeding:
            for pad in part.probes + part.live:
                if pad.box is None:
                    raise ProblemError(
                        f"part {part.ref}: pad {pad.number} needs its width "
                        "and height, for the distance of a test pad to 5 V")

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
        group_spec = GroupSpec(gname, group_slots, tokens)
        _match_group(group_spec)
        slots[gname] = group_spec

    raw_wire = data.get("wire", {})
    if not isinstance(raw_wire, dict):
        raise ProblemError("wire: expected an object")
    if "skip" in raw_wire:
        wire_skip = set(_string_list(raw_wire["skip"], "wire.skip"))
    else:
        wire_skip = set()
    wire_default = _num(raw_wire.get("default", 1.0), "wire.default")
    if "weights" in raw_wire:
        raw_weights = raw_wire["weights"]
        if not isinstance(raw_weights, dict):
            raise ProblemError("wire.weights: expected an object")
    else:
        raw_weights = {}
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
    if cross_cost < 0:
        raise ProblemError("cross.cost: must not be negative")
    if "skip" in raw_cross:
        cross_skip = set(_string_list(raw_cross["skip"], "cross.skip"))
    else:
        cross_skip = set()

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
    except (OSError, ValueError, OverflowError) as exc:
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
            number = _finite_float(v)
            if number is None:
                raise PlanError(f"part {ref}: expected finite numbers")
            vals.append(number)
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
    geom: list = field(default_factory=list)
    bbox: tuple | None = None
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


def _prepare_edges(edges):
    out = []
    for x1, y1, x2, y2 in edges:
        if x1 <= x2:
            minx, maxx = x1, x2
        else:
            minx, maxx = x2, x1
        if y1 <= y2:
            miny, maxy = y1, y2
        else:
            miny, maxy = y2, y1
        out.append((minx, maxx, miny, maxy, x1, y1,
                    x2 - x1, y2 - y1))
    out.sort()
    return out


def _geom_bbox(geom):
    if not geom:
        return None
    minx = geom[0][0]
    maxx = geom[0][1]
    miny = geom[0][2]
    maxy = geom[0][3]
    for g in geom[1:]:
        if g[1] > maxx:
            maxx = g[1]
        if g[2] < miny:
            miny = g[2]
        if g[3] > maxy:
            maxy = g[3]
    return (minx, maxx, miny, maxy)


def _count_prepared(a_edges, b_edges):
    eps = 1e-9
    if len(a_edges) == 1 and len(b_edges) == 1:
        (minx1, maxx1, miny1, maxy1,
         x1, y1, dx1, dy1) = a_edges[0]
        (minx2, maxx2, miny2, maxy2,
         x3, y3, dx2, dy2) = b_edges[0]
        if (maxx1 <= minx2 or maxx2 <= minx1 or
                maxy1 <= miny2 or maxy2 <= miny1):
            return 0
        x2 = x1 + dx1
        y2 = y1 + dy1
        x4 = x3 + dx2
        y4 = y3 + dy2
        o1 = dx1 * (y3 - y1) - dy1 * (x3 - x1)
        o2 = dx1 * (y4 - y1) - dy1 * (x4 - x1)
        if not ((o1 > eps and o2 < -eps) or
                (o1 < -eps and o2 > eps)):
            return 0
        o3 = dx2 * (y1 - y3) - dy2 * (x1 - x3)
        o4 = dx2 * (y2 - y3) - dy2 * (x2 - x3)
        return 1 if ((o3 > eps and o4 < -eps) or
                     (o3 < -eps and o4 > eps)) else 0
    total = 0
    for (minx1, maxx1, miny1, maxy1,
         x1, y1, dx1, dy1) in a_edges:
        x2 = x1 + dx1
        y2 = y1 + dy1
        for (minx2, maxx2, miny2, maxy2,
             x3, y3, dx2, dy2) in b_edges:
            if minx2 >= maxx1:
                break
            if (maxx2 <= minx1 or maxy2 <= miny1 or maxy1 <= miny2):
                continue
            x4 = x3 + dx2
            y4 = y3 + dy2
            o1 = dx1 * (y3 - y1) - dy1 * (x3 - x1)
            o2 = dx1 * (y4 - y1) - dy1 * (x4 - x1)
            if not ((o1 > eps and o2 < -eps) or
                    (o1 < -eps and o2 > eps)):
                continue
            o3 = dx2 * (y1 - y3) - dy2 * (x1 - x3)
            o4 = dx2 * (y2 - y3) - dy2 * (x2 - x3)
            if ((o3 > eps and o4 < -eps) or
                    (o3 < -eps and o4 > eps)):
                total += 1
    return total


def count_edge_crossings(edges_a, edges_b):
    return _count_prepared(_prepare_edges(edges_a), _prepare_edges(edges_b))


def point_box_distance(x, y, box):
    if x < box[0]:
        dx = box[0] - x
    elif x > box[2]:
        dx = x - box[2]
    else:
        dx = 0.0
    if y < box[1]:
        dy = box[1] - y
    elif y > box[3]:
        dy = y - box[3]
    else:
        dy = 0.0
    return math.hypot(dx, dy)


def single_score(part, problem, texts=None):
    spec = part.spec
    ref = spec.ref
    count = 0
    pen = 0.0
    if part.x < spec.xmin - TOL or part.x > spec.xmax + TOL:
        missing = max(spec.xmin - part.x, part.x - spec.xmax)
        count += 1
        pen += PENALTY_CONSTANT + PENALTY_SLOPE * missing
        if texts is not None:
            texts.append(
                f"{ref}: x {part.x:g} outside "
                f"[{spec.xmin:g}, {spec.xmax:g}]")
    if part.y < spec.ymin - TOL or part.y > spec.ymax + TOL:
        missing = max(spec.ymin - part.y, part.y - spec.ymax)
        count += 1
        pen += PENALTY_CONSTANT + PENALTY_SLOPE * missing
        if texts is not None:
            texts.append(
                f"{ref}: y {part.y:g} outside "
                f"[{spec.ymin:g}, {spec.ymax:g}]")
    if not any(abs(part.turn - t) <= TOL for t in spec.turns):
        count += 1
        pen += PENALTY_CONSTANT
        if texts is not None:
            texts.append(f"{ref}: turn {part.turn:g} not allowed")

    ox0, oy0, ox1, oy1 = problem.outline
    edge = problem.edge
    ix0, iy0, ix1, iy1 = ox0 + edge, oy0 + edge, ox1 - edge, oy1 - edge
    for bi, box in enumerate(part.boxes):
        if not spec.free_edge:
            if (box[0] < ix0 - TOL or box[1] < iy0 - TOL or
                    box[2] > ix1 + TOL or box[3] > iy1 + TOL):
                missing = max(
                    ix0 - box[0], box[2] - ix1,
                    iy0 - box[1], box[3] - iy1, 0.0)
                count += 1
                pen += PENALTY_CONSTANT + PENALTY_SLOPE * missing
                if texts is not None:
                    texts.append(f"{ref}: box {bi} outside outline edge")
        for wi, window in enumerate(problem.windows):
            dist = box_distance(box, window)
            if dist < edge - TOL:
                missing = edge - dist
                count += 1
                pen += PENALTY_CONSTANT + PENALTY_SLOPE * missing
                if texts is not None:
                    texts.append(f"{ref}: box {bi} too close to window {wi}")

    for pad in spec.pads:
        px, py = part.pad_positions[pad.index]
        if spec.pads_in and not any(
                _point_in_box(px, py, box) for box in spec.pads_in):
            missing = min(
                point_box_distance(px, py, box) for box in spec.pads_in)
            count += 1
            pen += PENALTY_CONSTANT + PENALTY_SLOPE * missing
            if texts is not None:
                texts.append(f"{ref}: pad {pad.number} outside pads_in")
        for bi, box in enumerate(spec.pads_out):
            if _point_in_box(px, py, box):
                depth = min(
                    px - box[0], box[2] - px, py - box[1], box[3] - py)
                missing = max(0.0, depth)
                count += 1
                pen += PENALTY_CONSTANT + PENALTY_SLOPE * missing
                if texts is not None:
                    texts.append(
                        f"{ref}: pad {pad.number} inside pads_out {bi}")
    return count, pen


def single_problems(part, problem):
    texts = []
    single_score(part, problem, texts)
    return texts


def probe_score(a, b, texts=None):
    """A test pad of one part too close to a 5 V pad of the other."""
    count = 0
    pen = 0.0
    for tp, hot in ((a, b), (b, a)):
        for p in tp.spec.probes:
            for q in hot.spec.live:
                ax0, ay0, ax1, ay1 = transform_box(
                    p.box, tp.x, tp.y, tp.turn)
                bx0, by0, bx1, by1 = transform_box(
                    q.box, hot.x, hot.y, hot.turn)
                dist = math.hypot(max(bx0 - ax1, ax0 - bx1, 0.0),
                                  max(by0 - ay1, ay0 - by1, 0.0))
                if dist < PROBE_GAP - TOL:
                    count += 1
                    pen += (PENALTY_CONSTANT +
                            PENALTY_SLOPE * (PROBE_GAP - dist))
                    if texts is not None:
                        texts.append(
                            f"{tp.spec.ref}: pad {p.number} is {dist:.2f} mm "
                            f"from 5 V at {hot.spec.ref}.{q.number}, "
                            f"need {PROBE_GAP:g}")
    return count, pen


def pair_score(a, b, problem, texts=None):
    sa, sb = a.spec, b.spec
    if sa.fixed_value and sb.fixed_value:
        return 0, 0.0
    needed = 0.0
    if not sa.loose and not sb.loose:
        needed = sa.gap if sa.gap >= sb.gap else sb.gap
    limit = needed - TOL
    count, pen = probe_score(a, b, texts)
    boxes_a = a.boxes
    boxes_b = b.boxes
    if len(boxes_a) == 1 and len(boxes_b) == 1:
        ax0, ay0, ax1, ay1 = boxes_a[0]
        bx0, by0, bx1, by1 = boxes_b[0]
        if ax1 <= bx0:
            dx = bx0 - ax1
        elif bx1 <= ax0:
            dx = ax0 - bx1
        else:
            dx = (ax0 if ax0 > bx0 else bx0) - (
                ax1 if ax1 < bx1 else bx1)
        if ay1 <= by0:
            dy = by0 - ay1
        elif by1 <= ay0:
            dy = ay0 - by1
        else:
            dy = (ay0 if ay0 > by0 else by0) - (
                ay1 if ay1 < by1 else by1)
        dist = dx if dx >= dy else dy
        if dist < limit:
            missing = needed - dist
            if texts is not None:
                texts.append(
                    f"{sa.ref} and {sb.ref}: boxes 0,0 too close")
            return count + 1, pen + (
                PENALTY_CONSTANT + PENALTY_SLOPE * missing)
        return count, pen
    for ia in range(len(boxes_a)):
        ax0, ay0, ax1, ay1 = boxes_a[ia]
        for ib in range(len(boxes_b)):
            bx0, by0, bx1, by1 = boxes_b[ib]
            if ax1 <= bx0:
                dx = bx0 - ax1
            elif bx1 <= ax0:
                dx = ax0 - bx1
            else:
                dx = (ax0 if ax0 > bx0 else bx0) - (
                    ax1 if ax1 < bx1 else bx1)
            if ay1 <= by0:
                dy = by0 - ay1
            elif by1 <= ay0:
                dy = ay0 - by1
            else:
                dy = (ay0 if ay0 > by0 else by0) - (
                    ay1 if ay1 < by1 else by1)
            dist = dx if dx >= dy else dy
            if dist < limit:
                missing = needed - dist
                count += 1
                pen += PENALTY_CONSTANT + PENALTY_SLOPE * missing
                if texts is not None:
                    texts.append(
                        f"{sa.ref} and {sb.ref}: boxes {ia},{ib} too close")
    return count, pen


def pair_problems(a, b, problem):
    texts = []
    pair_score(a, b, problem, texts)
    return texts


def group_score(group, slot_tokens, texts=None):
    count = 0
    pen = 0.0
    token_slots = {}
    for slot, token in slot_tokens.items():
        token_slots.setdefault(token, []).append(slot)
    for token_name in sorted(group.tokens):
        token = group.tokens[token_name]
        slots = sorted(token_slots.get(token_name, []))
        if not slots:
            count += 1
            pen += PENALTY_CONSTANT
            if texts is not None:
                texts.append(
                    f"slot group {group.name}: token {token_name} "
                    "not on a slot")
            continue
        if len(slots) > 1:
            count += 1
            pen += PENALTY_CONSTANT
            if texts is not None:
                texts.append(
                    f"slot group {group.name}: token {token_name} on "
                    f"{len(slots)} slots")
            continue
        slot = slots[0]
        if token.allow is not None and slot not in token.allow:
            count += 1
            pen += PENALTY_CONSTANT
            if texts is not None:
                texts.append(
                    f"slot group {group.name}: token {token_name} "
                    f"not allowed on slot {slot}")
    return count, pen


def group_problems(group, slot_tokens):
    texts = []
    group_score(group, slot_tokens, texts)
    return texts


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
        self.cross_net_set = set(self.cross_net_names)
        self.nets = {name: NetState(name) for name in self.net_names}
        for pk, net in self.pad_net.items():
            if net is not None:
                self.nets[net].pads.add(pk)

        for name in self.net_names:
            ns = self.nets[name]
            ns.edges, ns.cost = self._compute_net(name)
            ns.geom = _prepare_edges(ns.edges)
            ns.bbox = _geom_bbox(ns.geom)
        self.wire_total = math.fsum(
            self.nets[name].cost for name in self.net_names)
        self.crossings = 0
        self.net_cross = {name: 0 for name in self.net_names}
        self.cross_index = {
            name: i for i, name in enumerate(self.cross_net_names)
        }
        self.cross_pairs = tuple(enumerate(self.cross_net_names))
        m = len(self.cross_net_names)
        self.cross_matrix = [[0] * m for _ in range(m)]
        for i, name_a in enumerate(self.cross_net_names):
            geom_a = self.nets[name_a].geom
            if not geom_a:
                continue
            for j in range(i + 1, m):
                name_b = self.cross_net_names[j]
                geom_b = self.nets[name_b].geom
                if not geom_b:
                    continue
                cross = _count_prepared(geom_a, geom_b)
                if cross:
                    self.crossings += cross
                    self.net_cross[name_a] += cross
                    self.net_cross[name_b] += cross
                    self.cross_matrix[i][j] = cross
                    self.cross_matrix[j][i] = cross

        self.near_values = [
            self._compute_near(term) for term in problem.near
        ]
        self.far_values = [
            self._compute_far(term) for term in problem.far
        ]
        self.near_total = math.fsum(self.near_values)
        self.far_total = math.fsum(self.far_values)
        self.near_by_ref = {ref: [] for ref in self.part_refs}
        for i, term in enumerate(problem.near):
            for ref in term.refs:
                self.near_by_ref[ref].append(i)
        self.far_by_ref = {ref: [] for ref in self.part_refs}
        for i, term in enumerate(problem.far):
            for ref in term.refs:
                self.far_by_ref[ref].append(i)

        self.single_score = {}
        for ref in self.part_refs:
            self.single_score[ref] = single_score(
                self.parts[ref], problem)
        self.pair_score = {}
        self.pair_meta = {ref: [] for ref in self.part_refs}
        for i, ref_a in enumerate(self.part_refs):
            for ref_b in self.part_refs[i + 1:]:
                key = (ref_a, ref_b)
                part_a, part_b = self.parts[ref_a], self.parts[ref_b]
                self.pair_score[key] = pair_score(part_a, part_b, problem)
                sa, sb = part_a.spec, part_b.spec
                if sa.fixed_value and sb.fixed_value:
                    continue
                if sa.loose or sb.loose:
                    needed = 0.0
                else:
                    needed = sa.gap if sa.gap >= sb.gap else sb.gap
                limit = needed - TOL
                self.pair_meta[ref_a].append(
                    (key, part_b, needed, limit))
                self.pair_meta[ref_b].append(
                    (key, part_a, needed, limit))
        self.group_score = {
            gname: group_score(problem.slots[gname],
                               self.slot_tokens[gname])
            for gname in sorted(problem.slots)
        }
        self.illegal_count = sum(v[0] for v in self.single_score.values())
        self.illegal_count += sum(v[0] for v in self.pair_score.values())
        self.illegal_count += sum(v[0] for v in self.group_score.values())
        self.penalty_score = sum(v[1] for v in self.single_score.values())
        self.penalty_score += sum(v[1] for v in self.pair_score.values())
        self.penalty_score += sum(v[1] for v in self.group_score.values())

    # -- tree, crossing and near/far helpers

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
            px, py = p
            qx, qy = q
            dx = qx - px
            dy = qy - py
            straight = math.hypot(dx, dy)
            length = straight
            for box, extra in obstacles:
                t0 = 0.0
                t1 = 1.0
                if abs(dx) <= 1e-15:
                    if px < box[0] or px > box[2]:
                        continue
                else:
                    ta = (box[0] - px) / dx
                    tb = (box[2] - px) / dx
                    if ta > tb:
                        ta, tb = tb, ta
                    if ta > t0:
                        t0 = ta
                    if tb < t1:
                        t1 = tb
                    if t0 > t1:
                        continue
                if abs(dy) <= 1e-15:
                    if py < box[1] or py > box[3]:
                        continue
                else:
                    ta = (box[1] - py) / dy
                    tb = (box[3] - py) / dy
                    if ta > tb:
                        ta, tb = tb, ta
                    if ta > t0:
                        t0 = ta
                    if tb < t1:
                        t1 = tb
                    if t0 > t1:
                        continue
                if t1 > t0:
                    length += extra * (t1 - t0) * straight
            total += length
            edges.append((px, py, qx, qy))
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

    def _refresh_net_edges(self, name):
        ns = self.nets.get(name)
        if ns is None:
            ns = NetState(name)
            self.nets[name] = ns
        old_cost = ns.cost
        edges, cost = self._compute_net(name)
        ns.edges = edges
        ns.geom = _prepare_edges(edges)
        ns.bbox = _geom_bbox(ns.geom)
        ns.cost = cost
        self.wire_total += cost - old_cost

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

    # -- crossings

    def _update_crossings(self, names, old_geom_map):
        affected = []
        for name in names:
            if name not in self.cross_net_set:
                continue
            old_geom = old_geom_map.get(name, [])
            new_geom = self.nets[name].geom
            if old_geom != new_geom:
                affected.append(name)
        if not affected:
            return []
        affected_idx = [self.cross_index[name] for name in affected]
        affected_idx_set = set(affected_idx)
        new_geom = {name: self.nets[name].geom for name in affected}
        new_bbox = {name: self.nets[name].bbox for name in affected}
        delta = 0
        matrix = self.cross_matrix
        matrix_changes = []
        for name_a, ia in zip(affected, affected_idx):
            new_a = new_geom[name_a]
            box_a = new_bbox[name_a]
            row_a = matrix[ia]
            net_count = 0
            for idx, other in self.cross_pairs:
                if idx in affected_idx_set:
                    continue
                old_c = row_a[idx]
                geom_other = self.nets[other].geom
                other_box = self.nets[other].bbox
                if (new_a and geom_other and
                        box_a[1] > other_box[0] and
                        other_box[1] > box_a[0] and
                        box_a[3] > other_box[2] and
                        other_box[3] > box_a[2]):
                    new_c = _count_prepared(new_a, geom_other)
                else:
                    new_c = 0
                if new_c != old_c:
                    diff = new_c - old_c
                    delta += diff
                    self.net_cross[other] += diff
                    matrix_changes.append((ia, idx, old_c))
                    row_a[idx] = new_c
                    matrix[idx][ia] = new_c
                net_count += new_c
            self.net_cross[name_a] = net_count
        for i, name_a in enumerate(affected):
            ia = affected_idx[i]
            new_a = new_geom[name_a]
            box_a = new_bbox[name_a]
            row_a = matrix[ia]
            for name_b in affected[i + 1:]:
                ib = self.cross_index[name_b]
                new_b = new_geom[name_b]
                old_c = row_a[ib]
                box_b = new_bbox[name_b]
                if (new_a and new_b and
                        box_a[1] > box_b[0] and box_b[1] > box_a[0] and
                        box_a[3] > box_b[2] and box_b[3] > box_a[2]):
                    new_c = _count_prepared(new_a, new_b)
                else:
                    new_c = 0
                if new_c != old_c:
                    delta += new_c - old_c
                    matrix_changes.append((ia, ib, old_c))
                    row_a[ib] = new_c
                    matrix[ib][ia] = new_c
                self.net_cross[name_a] += new_c
                self.net_cross[name_b] += new_c
        self.crossings += delta
        return matrix_changes

    def finish_crossings(self, undo):
        if not undo or "old_net_cross" in undo:
            return
        old_geom_map = {}
        names = []
        for rec in undo["changes"]:
            for name, (_edges, geom, _bbox, _cost) in rec["old_nets"].items():
                if name not in old_geom_map:
                    old_geom_map[name] = geom
                    names.append(name)
        if not names:
            return
        old_crossings = self.crossings
        old_net_cross = dict(self.net_cross)
        matrix_changes = self._update_crossings(names, old_geom_map)
        undo["old_crossings"] = old_crossings
        undo["old_net_cross"] = old_net_cross
        undo["matrix_changes"] = matrix_changes or []

    # -- mutations

    def set_part(self, ref, x, y, turn):
        part = self.parts[ref]
        x, y, turn = float(x), float(y), float(turn)
        old = (part.x, part.y, part.turn)
        if old == (x, y, turn):
            return None
        old_boxes = part.boxes
        old_pad_positions = part.pad_positions
        affected_nets = sorted({
            self.pad_net[(ref, pad.index)]
            for pad in part.spec.pads
            if self.pad_net.get((ref, pad.index)) is not None
        })
        old_nets = {}
        for name in affected_nets:
            ns = self.nets[name]
            old_nets[name] = (ns.edges, ns.geom, ns.bbox, ns.cost)
        rec = {
            "kind": "part",
            "ref": ref,
            "old_xyz": old,
            "old_boxes": old_boxes,
            "old_pad_positions": old_pad_positions,
            "old_nets": old_nets,
            "old_single": self.single_score[ref],
            "old_pairs": [],
            "old_near": [],
            "old_far": [],
            "old_totals": (
                self.wire_total, self.near_total, self.far_total,
                self.crossings, self.illegal_count, self.penalty_score),
        }
        part.x, part.y, part.turn = x, y, turn
        update_geometry(part)
        for pad in part.spec.pads:
            self.pad_pos[(ref, pad.index)] = part.pad_positions[pad.index]
        for name in affected_nets:
            self._refresh_net_edges(name)

        old_single = rec["old_single"]
        new_single = single_score(part, self.problem)
        if new_single != old_single:
            self.single_score[ref] = new_single
            self.illegal_count += new_single[0] - old_single[0]
            self.penalty_score += new_single[1] - old_single[1]

        for key, other_part, needed, limit in self.pair_meta[ref]:
            old_pair = self.pair_score[key]
            boxes_a = part.boxes
            boxes_b = other_part.boxes
            count, pen = probe_score(part, other_part)
            if len(boxes_a) == 1 and len(boxes_b) == 1:
                ax0, ay0, ax1, ay1 = boxes_a[0]
                bx0, by0, bx1, by1 = boxes_b[0]
                if ax1 <= bx0:
                    dx = bx0 - ax1
                elif bx1 <= ax0:
                    dx = ax0 - bx1
                else:
                    dx = (ax0 if ax0 > bx0 else bx0) - (
                        ax1 if ax1 < bx1 else bx1)
                if ay1 <= by0:
                    dy = by0 - ay1
                elif by1 <= ay0:
                    dy = ay0 - by1
                else:
                    dy = (ay0 if ay0 > by0 else by0) - (
                        ay1 if ay1 < by1 else by1)
                dist = dx if dx >= dy else dy
                if dist < limit:
                    count += 1
                    pen += (PENALTY_CONSTANT +
                            PENALTY_SLOPE * (needed - dist))
            else:
                for ax0, ay0, ax1, ay1 in boxes_a:
                    for bx0, by0, bx1, by1 in boxes_b:
                        if ax1 <= bx0:
                            dx = bx0 - ax1
                        elif bx1 <= ax0:
                            dx = ax0 - bx1
                        else:
                            dx = (ax0 if ax0 > bx0 else bx0) - (
                                ax1 if ax1 < bx1 else bx1)
                        if ay1 <= by0:
                            dy = by0 - ay1
                        elif by1 <= ay0:
                            dy = ay0 - by1
                        else:
                            dy = (ay0 if ay0 > by0 else by0) - (
                                ay1 if ay1 < by1 else by1)
                        dist = dx if dx >= dy else dy
                        if dist < limit:
                            count += 1
                            pen += (PENALTY_CONSTANT +
                                    PENALTY_SLOPE * (needed - dist))
            new_pair = (count, pen)
            if new_pair != old_pair:
                rec["old_pairs"].append((key, old_pair))
                self.pair_score[key] = new_pair
                self.illegal_count += new_pair[0] - old_pair[0]
                self.penalty_score += new_pair[1] - old_pair[1]

        for i in self.near_by_ref[ref]:
            term = self.problem.near[i]
            old_value = self.near_values[i]
            new_value = self._compute_near(term)
            if new_value != old_value:
                rec["old_near"].append((i, old_value))
                self.near_values[i] = new_value
                self.near_total += new_value - old_value
        for i in self.far_by_ref[ref]:
            term = self.problem.far[i]
            old_value = self.far_values[i]
            new_value = self._compute_far(term)
            if new_value != old_value:
                rec["old_far"].append((i, old_value))
                self.far_values[i] = new_value
                self.far_total += new_value - old_value
        return rec

    def set_group_slots(self, gname, new_slots):
        group = self.problem.slots[gname]
        old_slots = dict(self.slot_tokens[gname])
        if old_slots == new_slots:
            return None
        changed = sorted(set(old_slots) | set(new_slots))
        old_pad_net = {}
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
                if pk not in old_pad_net:
                    old_pad_net[pk] = self.pad_net[pk]
                affected_nets.add(self.pad_net[pk])
                affected_nets.add(old_net)
                affected_nets.add(new_net)
                affected_refs.add(pk[0])
        affected_nets.discard(None)
        affected_nets = sorted(affected_nets)
        old_nets = {}
        for name in affected_nets:
            ns = self.nets.get(name)
            if ns is None:
                ns = NetState(name)
                self.nets[name] = ns
            old_nets[name] = (ns.edges, ns.geom, ns.bbox, ns.cost)
        rec = {
            "kind": "group",
            "gname": gname,
            "old_slots": old_slots,
            "old_pad_net": old_pad_net,
            "old_nets": old_nets,
            "old_group": self.group_score[gname],
            "old_near": [],
            "old_far": [],
            "old_totals": (
                self.wire_total, self.near_total, self.far_total,
                self.crossings, self.illegal_count, self.penalty_score),
        }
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
                if new_net is not None:
                    ns = self.nets.get(new_net)
                    if ns is None:
                        ns = NetState(new_net)
                        self.nets[new_net] = ns
                    ns.pads.add(pk)
                self.pad_net[pk] = new_net
        self.slot_tokens[gname] = dict(new_slots)
        for name in affected_nets:
            self._refresh_net_edges(name)

        old_group = rec["old_group"]
        new_group = group_score(group, self.slot_tokens[gname])
        if new_group != old_group:
            self.group_score[gname] = new_group
            self.illegal_count += new_group[0] - old_group[0]
            self.penalty_score += new_group[1] - old_group[1]

        near_indices = set()
        far_indices = set()
        for ref in affected_refs:
            near_indices.update(self.near_by_ref.get(ref, ()))
            far_indices.update(self.far_by_ref.get(ref, ()))
        for i in sorted(near_indices):
            term = self.problem.near[i]
            old_value = self.near_values[i]
            new_value = self._compute_near(term)
            if new_value != old_value:
                rec["old_near"].append((i, old_value))
                self.near_values[i] = new_value
                self.near_total += new_value - old_value
        for i in sorted(far_indices):
            term = self.problem.far[i]
            old_value = self.far_values[i]
            new_value = self._compute_far(term)
            if new_value != old_value:
                rec["old_far"].append((i, old_value))
                self.far_values[i] = new_value
                self.far_total += new_value - old_value
        return rec

    def _restore_change(self, rec):
        if rec["kind"] == "part":
            ref = rec["ref"]
            part = self.parts[ref]
            part.x, part.y, part.turn = rec["old_xyz"]
            part.boxes = rec["old_boxes"]
            part.pad_positions = rec["old_pad_positions"]
            for pad in part.spec.pads:
                self.pad_pos[(ref, pad.index)] = (
                    part.pad_positions[pad.index])
            for name, (edges, geom, bbox, cost) in rec["old_nets"].items():
                ns = self.nets[name]
                ns.edges = edges
                ns.geom = geom
                ns.bbox = bbox
                ns.cost = cost
            self.single_score[ref] = rec["old_single"]
            for key, value in rec["old_pairs"]:
                self.pair_score[key] = value
            for i, value in rec["old_near"]:
                self.near_values[i] = value
            for i, value in rec["old_far"]:
                self.far_values[i] = value
        else:
            gname = rec["gname"]
            self.slot_tokens[gname] = rec["old_slots"]
            for pk, old_net in rec["old_pad_net"].items():
                current = self.pad_net.get(pk)
                if current != old_net:
                    if current is not None:
                        ns = self.nets.get(current)
                        if ns is not None:
                            ns.pads.discard(pk)
                    if old_net is not None:
                        ns = self.nets.get(old_net)
                        if ns is None:
                            ns = NetState(old_net)
                            self.nets[old_net] = ns
                        ns.pads.add(pk)
                    self.pad_net[pk] = old_net
            for name, (edges, geom, bbox, cost) in rec["old_nets"].items():
                ns = self.nets[name]
                ns.edges = edges
                ns.geom = geom
                ns.bbox = bbox
                ns.cost = cost
            self.group_score[gname] = rec["old_group"]
            for i, value in rec["old_near"]:
                self.near_values[i] = value
            for i, value in rec["old_far"]:
                self.far_values[i] = value
        (self.wire_total, self.near_total, self.far_total,
         self.crossings, self.illegal_count, self.penalty_score) = (
            rec["old_totals"])

    # -- metrics and state

    def current_total(self):
        return (self.wire_total +
                self.problem.cross_cost * self.crossings +
                self.near_total + self.far_total)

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
            probs.extend(single_problems(self.parts[ref], self.problem))
        for key in sorted(self.pair_score):
            a = self.parts[key[0]]
            b = self.parts[key[1]]
            probs.extend(pair_problems(a, b, self.problem))
        for gname in sorted(self.group_score):
            probs.extend(group_problems(
                self.problem.slots[gname], self.slot_tokens[gname]))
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
        slots[gname] = _assign_group(group, rng)
    return {"place": place, "slots": slots}


def _make_undo(changes):
    records = [change for change in changes if change is not None]
    if not records:
        return None
    return {"changes": records}


def _move_shift(ev, rng, progress):
    movable = [
        ref for ref in ev.part_refs
        if not (ev.parts[ref].spec.x_fixed and ev.parts[ref].spec.y_fixed)
    ]
    if not movable:
        return None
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
        return None
    return _make_undo([ev.set_part(ref, newx, newy, part.turn)])


def _move_random(ev, rng, progress):
    movable = [
        ref for ref in ev.part_refs
        if not (ev.parts[ref].spec.x_fixed and ev.parts[ref].spec.y_fixed)
    ]
    if not movable:
        return None
    ref = rng.choice(movable)
    part = ev.parts[ref]
    spec = part.spec
    newx = (part.x if spec.x_fixed
            else _random_grid(rng, spec.xmin, spec.xmax, part.x))
    newy = (part.y if spec.y_fixed
            else _random_grid(rng, spec.ymin, spec.ymax, part.y))
    if newx == part.x and newy == part.y:
        return None
    return _make_undo([ev.set_part(ref, newx, newy, part.turn)])


def _move_turn(ev, rng, progress):
    choices = [ref for ref in ev.part_refs
               if len(ev.parts[ref].spec.turns) > 1]
    if not choices:
        return None
    ref = rng.choice(choices)
    part = ev.parts[ref]
    spec = part.spec
    others = [t for t in spec.turns
              if abs(t - part.turn) > TOL]
    if not others:
        return None
    newturn = rng.choice(others)
    return _make_undo([ev.set_part(ref, part.x, part.y, newturn)])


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
        return None
    refs = list(ev.part_refs)
    for _ in range(30):
        a, b = rng.sample(refs, 2)
        pa, pb = ev.parts[a], ev.parts[b]
        if not (_compatible_place(pa.spec, pb.x, pb.y) and
                _compatible_place(pb.spec, pa.x, pa.y)):
            continue
        if pa.x == pb.x and pa.y == pb.y:
            continue
        ax, ay, aturn = pa.x, pa.y, pa.turn
        bx, by, bturn = pb.x, pb.y, pb.turn
        old_a = ev.set_part(a, bx, by, aturn)
        old_b = ev.set_part(b, ax, ay, bturn)
        return _make_undo([old_a, old_b])
    return None


def _move_near(ev, rng, progress):
    movable = [
        ref for ref in ev.part_refs
        if not (ev.parts[ref].spec.x_fixed and ev.parts[ref].spec.y_fixed)
    ]
    if not movable:
        return None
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
        return _make_undo([ev.set_part(a, newx, newy, pa.turn)])
    return None


def _move_token(ev, rng, progress):
    groups = [g for g in sorted(ev.problem.slots)
              if ev.problem.slots[g].slots]
    if not groups:
        return None
    gname = rng.choice(groups)
    group = ev.problem.slots[gname]
    slots_sorted = sorted(group.slots)
    current = ev.slot_tokens[gname]
    free = [s for s in slots_sorted if s not in current]
    if not free:
        return None
    all_tokens = sorted(group.tokens)
    if not all_tokens:
        return None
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
    return _make_undo([ev.set_group_slots(gname, new_slots)])


def _move_token_swap(ev, rng, progress):
    groups = [g for g in sorted(ev.problem.slots)
              if len(ev.slot_tokens[g]) >= 2]
    if not groups:
        return None
    gname = rng.choice(groups)
    occupied = sorted(ev.slot_tokens[gname])
    a, b = rng.sample(occupied, 2)
    new_slots = dict(ev.slot_tokens[gname])
    new_slots[a], new_slots[b] = new_slots[b], new_slots[a]
    return _make_undo([ev.set_group_slots(gname, new_slots)])


def apply_move(ev, kind, rng, progress, count_crossings=True):
    if kind == "shift":
        undo = _move_shift(ev, rng, progress)
    elif kind == "random":
        undo = _move_random(ev, rng, progress)
    elif kind == "turn":
        undo = _move_turn(ev, rng, progress)
    elif kind == "swap":
        undo = _move_swap(ev, rng, progress)
    elif kind == "near":
        undo = _move_near(ev, rng, progress)
    elif kind == "token_move":
        undo = _move_token(ev, rng, progress)
    elif kind == "token_swap":
        undo = _move_token_swap(ev, rng, progress)
    else:
        raise ValueError(f"unknown move kind {kind}")
    if undo and count_crossings:
        ev.finish_crossings(undo)
    return undo


def revert_move(ev, undo):
    if not undo:
        return
    for rec in reversed(undo["changes"]):
        ev._restore_change(rec)
    if "old_net_cross" in undo:
        ev.crossings = undo["old_crossings"]
        ev.net_cross = undo["old_net_cross"]
        for i, j, old_c in undo.get("matrix_changes", ()):
            ev.cross_matrix[i][j] = old_c
            ev.cross_matrix[j][i] = old_c


# ---------------------------------------------------------------------------
# Search


def _repair_start_state(problem, state, rng):
    """Fix start-plan faults no move can repair; draw no RNG if legal."""
    for ref in sorted(problem.parts):
        spec = problem.parts[ref]
        old = state["place"][ref]
        x, y, turn = old
        if spec.x_fixed and not (spec.xmin - TOL <= x <= spec.xmax + TOL):
            x = spec.xmin
        if spec.y_fixed and not (spec.ymin - TOL <= y <= spec.ymax + TOL):
            y = spec.ymin
        if not any(abs(turn - t) <= TOL for t in spec.turns):
            def circular_distance(t):
                diff = abs(turn - t) % 360.0
                return min(diff, 360.0 - diff)
            turn = min(spec.turns, key=circular_distance)
        if x != old[0] or y != old[1] or turn != old[2]:
            state["place"][ref] = [x, y, turn]
    for gname in sorted(problem.slots):
        group = problem.slots[gname]
        mapping = state["slots"].get(gname, {})
        if (len(mapping) != len(group.tokens) or
                set(mapping.values()) != set(group.tokens)):
            state["slots"][gname] = _match_group(group, rng)
    return state


def _run_seed(problem, seed_index, seed_value, use_start, start_state,
              moves, deadline, total_seconds, heat):
    rng = random.Random(seed_value)
    if use_start and start_state is not None:
        state = {
            "place": {r: list(v) for r, v in start_state["place"].items()},
            "slots": {g: dict(v) for g, v in start_state["slots"].items()},
        }
        state = _repair_start_state(problem, state, rng)
    else:
        state = random_plan(problem, rng)
    ev = Evaluator(problem, state)
    scale = abs(ev.current_total())
    t_start = max(1e-6, heat * scale)
    t_end = max(1e-9, t_start * 1e-4)
    scale_floor = max(1.0, scale)
    penalty_end = max(1e5, scale_floor * 1e4)
    penalty_base = max(1e-3, scale_floor * 1e-3)

    best_state = None
    best_total = None
    if ev.illegal_count == 0:
        best_total = ev.current_total()
        best_state = ev.snapshot_state()

    start_clock = time.monotonic()
    step = 0
    while True:
        if moves is not None:
            if step >= moves:
                break
            progress = (step / (moves - 1)) if moves > 1 else 1.0
        else:
            now = time.monotonic()
            if now >= deadline:
                break
            elapsed_all = total_seconds - max(0.0, deadline - now)
            progress = min(1.0, max(0.0, elapsed_all / total_seconds))
        temperature = t_start * ((t_end / t_start) ** progress)
        penalty_weight = penalty_base + penalty_end * (progress ** 8)
        if problem.slots:
            kind = rng.choice(MOVE_KINDS)
        else:
            kind = rng.choice(MOVE_KINDS[:5])
        old_noncross = ev.wire_total + ev.near_total + ev.far_total
        old_penalty = ev.penalty_score
        old_crossings = ev.crossings
        undo = apply_move(ev, kind, rng, progress, count_crossings=False)
        if not undo:
            step += 1
            continue
        delta_prefix = (
            ev.wire_total + ev.near_total + ev.far_total - old_noncross +
            penalty_weight * (ev.penalty_score - old_penalty))
        r = rng.random()
        if temperature > 0.0:
            threshold = -temperature * math.log(r) if r > 0.0 else math.inf
        else:
            threshold = 0.0
        if problem.cross_cost != 0.0:
            bound_cross = 0
            seen_nets = set()
            for rec in undo["changes"]:
                for name in rec["old_nets"]:
                    if name not in seen_nets:
                        seen_nets.add(name)
                        bound_cross += ev.net_cross.get(name, 0)
            lower = delta_prefix - problem.cross_cost * bound_cross
        else:
            lower = delta_prefix
        if temperature > 0.0:
            reject_early = lower >= threshold
        else:
            reject_early = lower > 0.0
        if reject_early:
            revert_move(ev, undo)
            step += 1
            continue
        if problem.cross_cost != 0.0:
            ev.finish_crossings(undo)
            delta_total = (delta_prefix +
                           problem.cross_cost *
                           (ev.crossings - old_crossings))
        else:
            delta_total = delta_prefix
        if delta_total <= 0.0 or (
                temperature > 0.0 and
                r < math.exp(-delta_total / temperature)):
            if ev.illegal_count == 0:
                total = ev.current_total()
                if best_total is None or total < best_total:
                    best_total = total
                    best_state = ev.snapshot_state()
        else:
            revert_move(ev, undo)
        step += 1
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
        "moves": step,
        "elapsed": elapsed,
        "moves_per_second": (step / elapsed if elapsed > 0 else 0.0),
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
            job["heat"],
        )
        conn.send(("ok", result))
    except BaseException as exc:  # report any failure to the parent
        conn.send(("err", str(exc) + "\n" + traceback.format_exc()))
    finally:
        conn.close()


def _plan_json(state, metrics, problems):
    place = {}
    for ref in sorted(state["place"]):
        x, y, turn = state["place"][ref]
        place[ref] = [float(x), float(y), float(turn)]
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
        for px, py in part.pad_positions:
            xs.append(px)
            ys.append(py)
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
            ready = conn.poll()
            if not ready and proc.is_alive():
                continue
            # Either data is ready, or the worker has exited. After
            # exit bytes can still be queued in the pipe: recv returns
            # them, or EOFError if nothing was sent. The write end is
            # closed, so this cannot block.
            try:
                status, payload = conn.recv()
            except EOFError:
                status, payload = "err", f"seed {jobs[idx]['index']} died"
            except (OSError, ValueError) as exc:
                status, payload = (
                    "err", f"seed {jobs[idx]['index']} died: {exc}")
            conn.close()
            proc.join()
            del running[proc]
            if status == "ok":
                results[idx] = payload
            else:
                errors.append(payload)
        if running:
            time.sleep(0.005)
    if errors:
        raise RuntimeError(errors[0])
    return results


def _clean_outputs(out_dir, protected):
    """Remove only stale generated plans, never input files or other files."""
    for old in out_dir.iterdir():
        if not GENERATED_PLAN_RE.fullmatch(old.name):
            continue
        if not (old.is_file() or old.is_symlink()):
            continue
        try:
            resolved = old.resolve()
        except OSError:
            continue
        if any(resolved == path for path in protected):
            continue
        try:
            old.unlink()
        except OSError:
            pass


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
    if args.seconds is not None:
        if not math.isfinite(args.seconds) or args.seconds <= 0:
            raise ValueError("--seconds must be a finite positive number")
    if args.moves is not None and args.moves < 0:
        raise ValueError("--moves must not be negative")
    heat_arg = getattr(args, "heat", None)
    if heat_arg is not None:
        if not math.isfinite(heat_arg) or heat_arg < 0:
            raise ValueError(
                "--heat must be a finite non-negative number")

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
        use_start = start_state is not None and index % 2 == 0
        if total_seconds is not None:
            wave = index // max_workers
            slice_start = global_start + wave * slice_seconds
            deadline = slice_start + slice_seconds
            job_seconds = slice_seconds
        else:
            deadline = None
            job_seconds = None
        if heat_arg is None:
            heat = 0.01 if use_start else 0.2
        else:
            heat = heat_arg
        job_list.append({
            "index": index,
            "seed": base_seed + index,
            "use_start": use_start,
            "start_state": start_state,
            "moves": args.moves,
            "deadline": deadline,
            "total_seconds": job_seconds,
            "heat": heat,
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
    protected = {Path(problem_path).resolve()}
    if args.start is not None:
        protected.add(Path(args.start).resolve())
    _clean_outputs(out_dir, protected)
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
    search.add_argument(
        "--heat", type=float,
        help="start temperature as a share of total "
             "(default: 0.01 with --start, 0.2 without)")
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
