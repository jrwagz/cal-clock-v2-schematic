#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# ///
"""Run every design check. Exits 1 if anything is new, missing or broken.

Usage:
  uv run scripts/check.py          all checks, as in CI
  uv run scripts/check.py --list   the same, and print every finding

  ERC, DRC   KiCad's own checks, errors and warnings, with schematic parity
  SAVED      DRC again, on the copper pours as saved in the board file: a refill must not remove any finding,
             and no pour may be empty
  PANEL      panel_check.py: panel zones and board-edge gaps
  PADS       no part of the rule "power path solid" has its own zone connection other than solid
  COPPER     pad_copper.py: the pads in its list are solid, every other pad in a pour has a thermal relief,
             no pour touches the inputs of the current sensor, and no via has its hole beside a pad with solder paste
  PATHS      copper_paths.py: no leftover copper, and each 5 V and 3.3 V path is wide enough without one via alone
  LAYOUT     score/gate.py: ground, vias and paths to discharge clamps
  VERSION    the version on the silkscreen against the VERSION file
  NETLIST    schematic and board against netlist-check.txt
  VALUES     resistor and capacitor values against their part numbers
  CIRCUIT    pull resistors, I2C pull-ups, buffers, supply capacitors and test pads
  DRAWING    wires drawn through a symbol; reports only, never fails
  DESIGN RULES  rule_check.py: rules, severities, net classes, pours and pad overrides against design-rules.txt
  RULES      breaks a copy of the design on purpose; each rule must fire

Accepted findings are in known-violations.txt. A finding that is not there
fails, and so does a line there that no longer occurs. Needs KiCad 10.0.9 or
later; set KICAD_CLI and KICAD_PYTHON if they are not in the macOS default place.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import circuit_check
import drawing_check
import rule_check
import value_check
from sexpr import kids, props, sexpr

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
APP = Path("/Applications/KiCad/KiCad.app/Contents")
CLI = os.environ.get("KICAD_CLI") or shutil.which("kicad-cli") or str(APP / "MacOS/kicad-cli")
# The Python that can import pcbnew. On Linux it is usually the system python3.
KPY = os.environ.get("KICAD_PYTHON") or str(APP / "Frameworks/Python.framework/Versions/Current/bin/python3")
NOISE = ("Fontconfig", "wxApp")
KNOWN = ROOT / "known-violations.txt"
# Version line on the board: an F.SilkS text that is only "v" and a semantic version.
SILK_VERSION = re.compile(r'(\(gr_text ")(v\d+\.\d+\.\d+[^"]*)("\s*\(at [^)]*\)\s*\(layer "F\.SilkS"\))')
FILL = re.compile(r"\n\t\t\(filled_polygon\n.*?\n\t\t\)(?=\n)", re.S)  # the saved copper of a pour
MIN_VERSION = (10, 0, 9)  # 10.0.9 made kicad-cli and the GUI agree on DRC


def run(*cmd, check=True):
    p = subprocess.run([str(c) for c in cmd], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    text = "\n".join(l for l in p.stdout.splitlines() if not any(n in l for n in NOISE))
    if check and p.returncode:
        raise SystemExit(f"{text}\nFAILED: {' '.join(map(str, cmd))}")
    return p.returncode, text


def report(source, *args):
    """Run a kicad-cli check and return its findings, one line each."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "report.json"
        code, text = run(
            CLI, *args, "--format", "json", "--severity-error", "--severity-warning",
            "--exit-code-violations", "-o", out, source, check=False,
        )  # fmt: skip
        if not out.exists():
            raise SystemExit(f"{text}\nFAILED: kicad-cli wrote no report for {source}")
        d = json.loads(out.read_text())
    version = tuple(map(int, re.findall(r"\d+", d["kicad_version"])[:3]))
    if version < MIN_VERSION or d["source"] != Path(source).name:
        raise SystemExit(f"Report is for {d['source']} from KiCad {d['kicad_version']}; need 10.0.9 or later")
    found = [v for s in d.get("sheets", []) for v in s["violations"]]
    for key in ("violations", "unconnected_items", "schematic_parity"):
        found += d.get(key, [])
    if bool(found) != bool(code):
        raise SystemExit(f"{text}\nFAILED: kicad-cli exit code {code} with {len(found)} findings")
    # Sorted, because KiCad lists the two items of a pair in either order.
    return [
        f"{v['severity']} {v['type']}: {v['description']} | " + " / ".join(sorted(i["description"] for i in v["items"]))
        for v in found
    ]


def erc(sch):
    return report(sch, "sch", "erc")


def drc(board, parity=True, refill=True):
    return report(board, "pcb", "drc", *(["--refill-zones"] if refill else []), *(["--schematic-parity"] if parity else []))


def saved(board, fresh):
    """Empty pours in the file, and DRC findings on the pours as saved that are not in `fresh`, the findings after a refill.

    The other checks refill the pours in memory, so they do not see this. DRC alone can miss an empty pour whose pads
    are also joined by tracks.
    """
    pours = [z for z in kids(sexpr(board.read_text()), "zone") if not kids(z, "keepout")]
    empty = [f"error pour_empty: {(kids(z, 'name') or [[0, 'no name']])[0][1]}" for z in pours if not kids(z, "filled_polygon")]
    return Counter(empty) + (Counter(drc(board, parity=False, refill=False)) - Counter(fresh))


def drc_twice(board, show=False):
    fresh = drc(board)
    failed, text = compare("DRC", fresh, show)
    stale = saved(board, fresh)
    kinds = Counter(l.split(":")[0] for l in stale.elements())
    text += f"\nSAVED: {stale.total()} findings that a refill removes {dict(sorted(kinds.items())) or ''}"
    if stale:
        text += "\n  The pours in the board file are empty or stale. Refill the zones in KiCad and save the board."
    return failed or bool(stale), text


def panel(board):
    return [f"panel: {l}" for l in run(KPY, HERE / "panel_check.py", board)[1].splitlines() if l]


def copper(board):
    return [f"copper: {l}" for l in run(KPY, HERE / "pad_copper.py", board)[1].splitlines() if l]


def paths(board):
    return [f"paths: {l}" for l in run(KPY, HERE / "copper_paths.py", board)[1].splitlines() if l]


def layout(board):
    """Run the layout score gate and keep only its finding lines."""
    _, text = run("uv", "run", "-q", HERE / "score" / "gate.py", board)
    return [l for l in text.splitlines() if l.startswith("layout: ")]


def pads(board):
    """Own zone connections, other than solid, of the parts in the rule "power path solid".

    A setting on a pad wins over the rule. One on the footprint does not (KiCad 10.0.9), but it is a finding too.
    """
    dru = re.sub(r"(?m)^\s*#.*$", "", board.with_suffix(".kicad_dru").read_text())
    rule = re.search(r'\(rule "power path solid"\s*\(condition "([^"]*)"', dru)
    refs = re.findall(r"memberOfFootprint\('([^']+)'\)", rule[1]) if rule else []
    if not refs:
        return ["pads: found no parts in the rule 'power path solid'"]

    def settings(node):
        """Every zone_connect below the node. One pad can have a setting per layer."""
        for n in node:
            if isinstance(n, list) and n:
                yield from [n[1]] if n[0] == "zone_connect" else settings(n)

    parts = [(props(f)["Reference"], f) for f in kids(sexpr(board.read_text()), "footprint")]
    out = [f"pads: {ref} is in the rule 'power path solid' but not on the board" for ref in refs if ref not in dict(parts)]
    for ref, f in parts:
        if ref in refs:
            own = [(ref, n[1]) for n in kids(f, "zone_connect")]
            own += [(f"{ref} pad {p[1]}", s) for p in kids(f, "pad") for s in settings(p)]
            out += [f"pads: {who} has its own zone connection {s}, need 2 (solid) or none" for who, s in own if s != "2"]
    return out


def compare(kind, found, show=False):
    """Compare findings with known-violations.txt. Returns (failed, text)."""
    lines = [l.strip() for l in KNOWN.read_text().splitlines()]
    known = Counter(l[len(kind) + 1 :] for l in lines if l.startswith(kind + " "))
    found = Counter(found)
    new, gone = found - known, known - found
    kinds = Counter(l.split(":")[0] for l in found.elements())
    text = [f"{kind}: {found.total()} findings, {new.total()} not accepted {dict(sorted(kinds.items())) or ''}"]
    text += [f"  NEW    {kind} {l}" for l in sorted(new.elements())]
    text += [f"  GONE   {kind} {l}  (delete it from {KNOWN.name})" for l in sorted(gone.elements())]
    if show:
        text += [f"  known  {l}" for l in sorted((found & known).elements())]
    return bool(new or gone), "\n".join(text)


def read_version():
    """The tag name, for example v0.1.0-alpha.1. VERSION holds it without the v."""
    text = (ROOT / "VERSION").read_text().strip()
    n = r"(0|[1-9]\d*)"
    if not re.fullmatch(rf"{n}\.{n}\.{n}(-(alpha|beta|rc)\.{n})?", text):
        raise SystemExit(f"VERSION is {text!r}; need MAJOR.MINOR.PATCH, or that with -alpha.N, -beta.N or -rc.N")
    return "v" + text


def silk_matches(board_text, tag):
    return [m[1] for m in SILK_VERSION.findall(board_text)] == [tag]


def version():
    tag, board = read_version(), (ROOT / "calclock.kicad_pcb").read_text()
    # Self-test: a stale or missing silkscreen version must fail.
    assert not silk_matches(board, tag + "x") and not silk_matches("", tag)
    if silk_matches(board, tag):
        return False, f"VERSION: {tag}, same on the silkscreen"
    found = [m[1] for m in SILK_VERSION.findall(board)]
    return True, f"VERSION: file says {tag}, silkscreen says {found}. Run: uv run scripts/release.py --stamp"


def netlist():
    with tempfile.TemporaryDirectory() as tmp:
        net = Path(tmp) / "calclock.net"
        run(CLI, "sch", "export", "netlist", "-o", net, ROOT / "calclock.kicad_sch")
        args = (ROOT / "netlist-check.txt", net, ROOT / "calclock.kicad_pcb")
        code, text = run(KPY, HERE / "routing" / "netcheck.py", *args, check=False)
    return bool(code), "NETLIST:\n  " + text.replace("\n", "\n  ")


def values():
    return value_check.report(ROOT)


def circuit():
    return circuit_check.report(ROOT)


def drawing():
    return drawing_check.report(ROOT)


def approved():
    return rule_check.report(ROOT)


def rules():
    """Break a copy of the design and check that every rule reports it."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for f in ROOT.iterdir():
            if f.name.startswith("calclock.kicad_") or f.name.endswith(("-lib-table", ".kicad_sch", ".kicad_sym")):
                shutil.copy(f, tmp)
        shutil.copytree(ROOT / "CalClock.pretty", tmp / "CalClock.pretty")

        board = tmp / "calclock.kicad_pcb"
        whole = board.read_text()
        board.write_text(FILL.sub("", whole))  # all pours empty
        empty = "".join(f"\nsaved {l}" for l in saved(board, []))
        board.write_text(whole)
        solid = run(KPY, HERE / "break_board.py", board)[1]
        # pcbnew rewrites the project file when it saves the board.
        shutil.copy(ROOT / "calclock.kicad_pro", tmp)
        text = "\n".join([solid + empty] + drc(board, parity=False) + panel(board) + pads(board) + copper(board) + paths(board) + layout(board))

        for l in re.findall(r"rule 'screw head'.*?Track \[\+3V3\] on (\S+),", text):  # one break on each layer
            text += f"\nscrew head {l}"

        # An untyped pin, as in many imported symbols.
        sheet = tmp / "hub75.kicad_sch"
        s = sheet.read_text()
        assert "(pin input line" in s
        sheet.write_text(s.replace("(pin input line", "(pin unspecified line", 1))
        text += "\n" + "\n".join(erc(tmp / "calclock.kicad_sch"))

    # Every rule in the file, except pour settings, which report nothing themselves.
    # break_board.py measures the one for R18.
    dru = re.sub(r"(?m)^\s*#.*$", "", (ROOT / "calclock.kicad_dru").read_text())
    names = [
        n
        for n, body in re.findall(r'\(rule "([^"]+)"(.*?)(?=\(rule "|\Z)', dru, re.S)
        if not re.search(r"constraint (zone_connection|min_resolved_spokes)", body)
    ]
    # KiCad writes (rule 'name' ... or, for pair gaps, (name maximum ...
    dead = [n for n in names if f"rule '{n}'" not in text and f"({n} m" not in text]
    others = [
        "saved error unconnected_items",
        "saved error pour_empty: 5V_W",
        "power path solid: R18 pad 1",
        "power path solid: R18 pad 2",
        "pads: R18 pad 1 has its own zone connection 1",
        "copper: R18.1 has a thermal relief in 5V on F.Cu",
        "copper: F1.2 touches no pour",
        "copper: D1.1 is not on the board",
        "copper: J4.4 is solid in GND_B on B.Cu",
        "copper: C5 has one solid pad",
        "copper: U7.3 touches the pour 5V on F.Cu",
        "copper: U7.4 touches the pour 5V_PANEL on F.Cu",
        "is 0.050 mm from C14.2 on F.Cu, needs 0.10 mm",
        "warning track_dangling",
        "warning via_dangling",
        "layout: D6 at (69.95, 16.50): branch 3.00 mm",
        "paths: HUB_CLK_BUF: track F.Cu (24.95, 34.40) to (24.95, 46.20) is there 2 times",
        "paths: HUB_LAT_MCU: track F.Cu (51.40, 23.00) to (51.40, 26.00) is not needed",
        "paths: GND: track F.Cu (5.00, 13.00) to (8.00, 13.00) ends in nothing at (8.00, 13.00)",
        "paths: +3V3, U2.3 to J6.11: only 0.3 wide, need 0.5",
        "+5V, F1.2 to U2.1: all current goes through one via (42.50, 24.45)",
        "keepout area 'LOGO_RESERVE'",
        "keepout area 'SERIAL_RESERVE'",
        "Items not allowed | Track [GND] on F.Cu, length 7.0000 mm",  # antenna
        "error missing_courtyard",
        "screw head F.Cu",
        "screw head B.Cu",
        "error skew_out_of_range",
        "error diff_pair_uncoupled_length_too_long",
        "error pin_to_pin: Pins of type Unspecified",
        "panel: J4 pin 1",
        "panel: H1 is",
        "panel: R8 is on the panel side",
        "panel: R12 body",
        "panel: C1: 2.22 mm to the board edge",
        "panel: C8: end-on",
        "panel: SW1 is",
        "pin tail is over",
        "layout: Fewest joined ground vias at C2, C9, D1, U4 and U5: 1 (C2.2), need at least 2",
    ]
    dead += [w for w in others if w not in text]
    summary = f"RULES: {len(names) + len(others)} tested, {len(dead)} dead"
    return bool(dead), "\n".join([summary] + [f"  DEAD   {w}" for w in dead])


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--list", action="store_true", help="also print the accepted findings")
    show = a.parse_args().list
    board = ROOT / "calclock.kicad_pcb"
    jobs = (
        lambda: compare("ERC", erc(ROOT / "calclock.kicad_sch"), show),
        lambda: drc_twice(board, show),
        lambda: compare("PANEL", panel(board), show),
        lambda: compare("PADS", pads(board), show),
        lambda: compare("COPPER", copper(board), show),
        lambda: compare("PATHS", paths(board), show),
        lambda: compare("LAYOUT", layout(board), show),
        version,
        netlist,
        values,
        circuit,
        drawing,
        approved,
        rules,
    )
    failed = False
    with ThreadPoolExecutor(3) as pool:
        for bad, text in pool.map(lambda job: job(), jobs):
            print(text, flush=True)
            failed |= bad
    if failed:
        sys.exit("\nCHECKS FAILED")
    print("\nAll checks pass.")


if __name__ == "__main__":
    main()
