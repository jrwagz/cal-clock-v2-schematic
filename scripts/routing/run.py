#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# ///
"""Route the board and check the result. See scripts/routing/README.md.

Usage:
  uv run scripts/routing/run.py            route into build/routing/, then check
  uv run scripts/routing/run.py --install  the same, then replace calclock.kicad_pcb
  uv run scripts/routing/run.py --check    only check calclock.kicad_pcb

Needs KiCad 10 and Node.js. Routing discards ALL tracks, vias and pours on the
board, including any drawn by hand in KiCad.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
OUT = ROOT / "build" / "routing"
APP = Path("/Applications/KiCad/KiCad.app/Contents")
CLI = os.environ.get("KICAD_CLI") or shutil.which("kicad-cli") or str(APP / "MacOS/kicad-cli")
# The Python that can import pcbnew. On Linux it is usually the system python3.
KPY = os.environ.get("KICAD_PYTHON") or str(APP / "Frameworks/Python.framework/Versions/Current/bin/python3")
NOISE = ("Fontconfig", "wxApp")


def run(*cmd, check=True):
    p = subprocess.run([str(c) for c in cmd], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    text = "\n".join(l for l in p.stdout.splitlines() if not any(n in l for n in NOISE))
    if check and p.returncode:
        raise SystemExit(f"{text}\nFAILED: {' '.join(map(str, cmd))}")
    return p.returncode, text


def kipy(script, *args, check=True):
    return run(KPY, HERE / script, *args, check=check)


def route():
    # The project files must sit beside the board for net classes and DRC rules.
    for name in ("calclock.kicad_pro", "calclock.kicad_dru", "fp-lib-table"):
        shutil.copy(ROOT / name, OUT)
    shutil.copytree(ROOT / "CalClock.pretty", OUT / "CalClock.pretty", dirs_exist_ok=True)
    board, tmp = OUT / "calclock.kicad_pcb", OUT / "stage.kicad_pcb"
    # KiCad finds rules by file name. Without them, stage.kicad_pcb fills wrongly.
    for ext in ("kicad_pro", "kicad_dru"):
        shutil.copy(OUT / f"calclock.{ext}", OUT / f"stage.{ext}")
    for step in (
        lambda: kipy("critical.py", ROOT / "calclock.kicad_pcb", tmp),
        lambda: kipy("grid_export.py", tmp, OUT / "items.json"),
        lambda: run("node", HERE / "route.js", OUT / "items.json", OUT / "tracks.json"),
        lambda: kipy("grid_import.py", tmp, OUT / "tracks.json", tmp),
        lambda: kipy("stitch.py", tmp, board),
    ):
        text = step()[1]
        if text:
            print(text)
    return board


def check(board):
    def drc():
        out = OUT / "drc.json"
        args = ["pcb", "drc", "--severity-all", "--format", "json", "-o", out]
        # Parity needs the schematic, which is only next to the real board.
        run(CLI, *args, *(["--schematic-parity"] if board.parent == ROOT else []), board)
        d = json.loads(out.read_text())
        found = d["violations"] + d["unconnected_items"] + d.get("schematic_parity", [])
        lines = [f"DRC: {len(found)} problems {dict(Counter(v['type'] for v in found)) or ''}"]
        for v in found[:20]:
            where = ", ".join(
                f"{i['description']} at {i['pos']['x']:.2f},{i['pos']['y']:.2f}" for i in v["items"] if "pos" in i
            )
            lines.append(f"  {v['type']}: {where}")
        return len(found), "\n".join(lines)

    def nets():
        run(CLI, "sch", "export", "netlist", "-o", OUT / "calclock.net", ROOT / "calclock.kicad_sch")
        code, text = kipy("netcheck.py", ROOT / "netlist-check.txt", OUT / "calclock.net", board, check=False)
        return code, "Netlist against netlist-check.txt:\n" + text

    def analysis():
        si = kipy("si_report.py", board, OUT / "copper.json")[1]
        return 0, f"{si}\n\n" + run("uv", "run", "-q", HERE / "pi_report.py", OUT / "copper.json")[1]

    with ThreadPoolExecutor() as pool:
        results = [j.result() for j in [pool.submit(f) for f in (analysis, nets, drc)]]
    print("\n" + "\n\n".join(text for _, text in results))
    return not any(code for code, _ in results)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = a.add_mutually_exclusive_group()
    g.add_argument("--install", action="store_true", help="replace calclock.kicad_pcb if every check passes")
    g.add_argument("--check", action="store_true", help="check the board as it is; change nothing")
    a = a.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    board = ROOT / "calclock.kicad_pcb" if a.check else route()
    if not check(board):
        sys.exit("\nCHECKS FAILED" + (": board not installed" if a.install else ""))
    print("\nDRC and netlist pass. Read the report above; it has no pass limits.")
    if a.install:
        shutil.copy(board, ROOT / "calclock.kicad_pcb")
        print("Installed. Now run: uv run scripts/render-3d.py")
    elif not a.check:
        print(f"Result: {board}")


if __name__ == "__main__":
    main()
