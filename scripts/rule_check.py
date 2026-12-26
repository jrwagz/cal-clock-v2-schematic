#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# ///
"""Compare every design rule of the project with design-rules.txt. Needs no KiCad.

Usage:
  uv run scripts/rule_check.py [ROOT]            print each difference; exits 1 if there is one
  uv run scripts/rule_check.py [ROOT] --write    write design-rules.txt again

DRC proves only that the board meets the rules in the files. This proves that the rules are the
approved ones. A changed line in design-rules.txt needs the owner's yes, like netlist-check.txt.
"""

import difflib
import fnmatch
import json
import re
import sys
from pathlib import Path

from sexpr import kids, props, sexpr

NAME = "design-rules.txt"
HEAD = "# Approved design rules, written by scripts/rule_check.py --write. A changed line needs the owner's yes.\n"
# What a pad, a footprint or the board setup can say to go around the rules.
OWN = {
    "clearance", "zone_connect", "thermal_gap", "thermal_bridge_width", "thermal_width", "solder_mask_margin",
    "solder_paste_margin", "solder_paste_margin_ratio", "net_tie_pad_groups", "allow_soldermask_bridges",
}
SETUP = {"pad_to_mask_clearance", "solder_mask_min_width", "allow_soldermask_bridges_in_footprints", "tenting"}


def flat(node):
    return " ".join(f"({flat(n)})" if isinstance(n, list) else str(n) for n in node)


def get(node, key, default="-"):
    return next((flat(n[1:]) for n in kids(node, key)), default)


def zone(owner, z, place=True):
    keepout, connect = kids(z, "keepout"), (kids(z, "connect_pads") or [["connect_pads"]])[0]
    text = f"{owner} {get(z, 'name')} on {get(z, 'layer', '') or get(z, 'layers')}:"
    if keepout:
        points = [[float(v) for v in p[1:3]] for g in kids(z, "polygon") for pts in kids(g, "pts") for p in kids(pts, "xy")]
        box = [round(f(p[i] for p in points), 2) for f in (min, max) for i in (0, 1)]
        size = sorted(round(box[i + 2] - box[i], 2) for i in (0, 1))
        area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))) / 2
        return f"{text} keepout {flat(keepout[0][1:])} " + (f"box {box}" if place else f"size {size}") + f" area {area:.1f}"
    fill = (kids(z, "fill") or [["fill"]])[0]
    mode = flat(n for n in connect[1:] if not isinstance(n, list)) or "thermal"
    return (
        f"{text} net {get(z, 'net_name', '') or get(z, 'net')} clearance {get(connect, 'clearance')} "
        f"pads {mode} spoke {get(fill, 'thermal_bridge_width')} gap {get(fill, 'thermal_gap')} "
        f"min width {get(z, 'min_thickness')} priority {get(z, 'priority', '0')}"
    )


def rules(root):
    """One line for each rule, setting, exception and net class."""
    pro = json.loads((root / "calclock.kicad_pro").read_text())
    board = sexpr((root / "calclock.kicad_pcb").read_text())
    setup, erc, nets = pro["board"]["design_settings"], pro["erc"], pro["net_settings"]
    out = [f"board setup {k} {v}" for k, v in sorted(setup["rules"].items())]
    out += [f"board setup {n[0]} {flat(n[1:])}" for s in kids(board, "setup") for n in s[1:] if n[0] in SETUP]
    for kind, d, exclusions in (("DRC", setup, "drc_exclusions"), ("ERC", erc, "erc_exclusions")):
        out += [f"{kind} severity {k} {v}" for k, v in sorted(d["rule_severities"].items())]
        out += [f"{kind} EXCLUSION {json.dumps(x)}" for x in d[exclusions]]
    out += [f"ERC pin map row {i} {row}" for i, row in enumerate(erc["pin_map"])]

    # Net classes, their nets, and the narrowest track: DRC does not compare a track with its class width.
    names = {n[1]: n[2] for n in kids(board, "net") if len(n) > 2}
    narrow = {}
    for t in kids(board, "segment") + kids(board, "arc"):
        net = get(t, "net").strip()
        net = names.get(net, net).lstrip("/")
        narrow[net] = min(narrow.get(net, 99), float(get(t, "width")))
    used = {names.get(get(p, "net"), get(p, "net")).lstrip("/") for f in kids(board, "footprint") for p in kids(f, "pad")}
    used = {n for n in used if n != "-" and not n.startswith("unconnected-")}
    patterns = [(p["netclass"], p["pattern"]) for p in nets["netclass_patterns"]]
    member = lambda net: {c for c, p in patterns if fnmatch.fnmatchcase(net, p)} or {"Default"}
    for c in nets["classes"]:
        n = c["name"]
        keys = ("clearance", "track_width", "via_diameter", "via_drill", "diff_pair_width", "diff_pair_gap", "priority")
        out.append(f"net class {n}: " + " ".join(f"{k} {c.get(k)}" for k in keys))
        mine = sorted(x for x in used if n in member(x))
        out.append(f"net class {n}: narrowest track on the board {min((narrow[x] for x in mine if x in narrow), default='-')}")
        out += [f"net class {n}: net {x}" for x in mine if n != "Default"]
    out += [f"net class pattern {p} {c}" for c, p in patterns]
    out += [f"net class assignment {k} {v}" for k, v in (nets.get("netclass_assignments") or {}).items()]
    for sheet in sorted(root.glob("*.kicad_sch")):
        out += [f"net class flag in {sheet.name}: {x}" for x in re.findall(r'\(netclass_flag "([^"]*)"', sheet.read_text())]

    dru = re.sub(r"(?m)^\s*#.*$", "", (root / "calclock.kicad_dru").read_text())
    out += [f"custom {flat(r)}" for r in sexpr(f"(x {dru})")[1:]]  # in file order: the last match wins

    exceptions = [zone("zone", z) for z in kids(board, "zone")]
    for f in kids(board, "footprint"):
        ref = props(f)["Reference"]
        exceptions += [zone(f"zone in {ref}", z, place=False) for z in kids(f, "zone")]
        exceptions += [f"override {ref} {flat(n)}" for n in f[1:] if isinstance(n, list) and n[0] in OWN]
        exceptions += [f"override {ref} attr {a}" for a in get(f, "attr", "").split() if a.startswith("allow_")]
        for p in kids(f, "pad"):
            for q in [p] + [layer for stack in kids(p, "padstack") for layer in kids(stack, "layer")]:  # also per layer
                exceptions += [f"override {ref} pad {p[1]} {flat(n)}" for n in q if isinstance(n, list) and n[0] in OWN]
    # KiCad saves in any order, and U3 has 13 equal pads: sort, and name each one once.
    return out + sorted(set(exceptions))


def report(root):
    """(failed, text) for check.py."""
    want = [l for l in (root / NAME).read_text().splitlines() if l and not l.startswith("#")]
    have = rules(root)
    diff = [l for l in difflib.unified_diff(want, have, lineterm="", n=0) if l[0] in "+-" and l[:3] not in ("+++", "---")]
    text = [f"DESIGN RULES: {len(have)} lines, {len(diff)} differ from {NAME}"]
    text += [f"  {'NOW ' if l[0] == '+' else 'WAS '} {l[1:]}" for l in diff]
    if diff:
        text.append("  A rule changed. With the owner's yes, run: uv run scripts/rule_check.py --write")
    return bool(diff), "\n".join(text)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--write"]
    root = Path(args[0]).resolve() if args else Path(__file__).resolve().parents[1]
    if "--write" in sys.argv:
        (root / NAME).write_text(HEAD + "\n".join(rules(root)) + "\n")
    failed, text = report(root)
    print(text)
    sys.exit(failed)
