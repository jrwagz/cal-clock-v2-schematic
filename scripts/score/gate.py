#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10,<3.15"
# dependencies = [
#   "shapely==2.1.2",
#   "numpy==2.2.6; python_version < '3.11'", "numpy==2.3.5; python_version >= '3.11'",
#   "scipy==1.15.3; python_version < '3.11'", "scipy==1.17.1; python_version >= '3.11'",
# ]
# ///
"""Report long discharge paths and missed ground or via limits.

Usage:
  uv run scripts/score/gate.py BOARD

Prints one line per missed limit, all starting with "layout: ". Prints nothing
and exits 0 when all limits are met. Exits not 0 only when the board cannot be
measured. Needs KiCad 10.0.9 or later.
"""

import argparse
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCRIPTS = HERE.parent
sys.path.insert(0, str(SCRIPTS))

import report  # noqa: E402
from check import KPY, run  # noqa: E402

BLOCKING = (
    "bare_pct",
    "cut_mm",
    "plane_pct",
    "ground_pieces",
    "module_pct",
    "cap_gnd_mm",
    "cap_gnd_vias",
    "cap_way",
    "usb_bare_mm",
    "usb_vias",
    "clk_bare_mm",
    "clk_vias",
)


def limit_findings(values):
    """One message for each blocking check that is missing, unmeasured or over its limit."""
    out = []
    for key in BLOCKING:
        spec = next((c for c in report.CHECKS if c["key"] == key), None)
        if spec is None:
            out.append(f"layout: {key}: not in report.CHECKS")
            continue
        label = spec["label"]
        limit = spec.get("limit")
        if limit is None:
            out.append(f"layout: {label}: no limit in report.CHECKS")
            continue
        value = values.get(key)
        at = values.get(f"{key}_at")
        if value is None:
            out.append(f"layout: {label}: {at or 'not measured'}")
            continue
        if not report.met(value, limit):
            kind, bound = limit
            out.append(f"layout: {label}: {value:g}{f' ({at})' if at else ''}, need {kind} {bound:g}")
    return out


def measure(geometry, measure_fn=None, ground_via=None, capacitor_way=None, ground_vias=None):
    """The score values gate.py needs, from the board geometry."""
    if measure_fn is None:
        import metrics

        measure_fn = metrics.measure
    if ground_via is None:
        import parts

        ground_via = parts.ground_via
    if capacitor_way is None:
        import parts

        capacitor_way = parts.capacitor_way
    if ground_vias is None:
        import parts

        ground_vias = parts.ground_vias
    values = measure_fn(geometry)
    values["cap_gnd_mm"], values["cap_gnd_mm_at"] = ground_via(geometry) or (None, None)
    values["cap_gnd_vias"], values["cap_gnd_vias_at"] = ground_vias(geometry)
    values["cap_way"], values["cap_way_at"] = capacitor_way(geometry)
    return values


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("board", help="board file, for example calclock.kicad_pcb")
    args = ap.parse_args(argv)

    board = Path(args.board)
    for src in (board, board.with_suffix(".kicad_pro"), board.with_suffix(".kicad_dru")):
        if not src.is_file():
            raise SystemExit(f"Cannot measure board: missing {src}")

    with tempfile.TemporaryDirectory(prefix="score-gate-") as tmp:
        work = Path(tmp)
        run(KPY, HERE / "geometry.py", board, work)
        with open(work / "geometry.json") as f:
            geometry = json.load(f)
        values = measure(geometry)

    import clamps

    for line in [*limit_findings(values), *clamps.findings(geometry)]:
        print(line)


if __name__ == "__main__":
    main()
