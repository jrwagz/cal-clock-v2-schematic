#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# ///
"""DC voltage drop with FYPA, a finite-element solver, to check pi_report.py.

Usage: uv run scripts/crosscheck/pdn_fypa.py

The first run downloads FYPA (AGPL, about 1 GB with its packages) into
build/tools/. It puts the loads in PDN_* fields on copies of the board; the
real board is not touched. No pass limits: read the numbers.
"""

import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent))
from check import KPY, run  # noqa: E402

OUT = ROOT / "build" / "pdn"
FYPA = ROOT / "build" / "tools" / "FYPA"
COMMIT = "51f1b85"
# MKL has no arm64 macOS build. FYPA then uses SciPy's solver.
NO_MKL = ("mkl", "onemkl-license", "pypardiso", "intel-openmp", "intel-cmplr-lib-ur", "tbb", "tcmlib", "umf")
RHO = (1.72e-5 * 1.1) / 1.6807e-5  # pi_report.py's 45 C copper over FYPA's 20 C copper

# F1 datasheet, typical values only: 0.035 ohm cold, and a drop of 173 mV, which
# is 0.043 ohm if it is at the rated 4 A. 0.050 adds 15% for spread: an assumption.
FUSE_WARM = 0.050
USB_GND = "A1,A12,B1,B12"  # pi_report.py leaves out the shield tabs
# case: loads in amps, and extra fields. "match" copies pi_report.py's terminals.
CASES = {
    "match": ({"J2": 2.5}, {"J1": {"N_PINS": USB_GND}, "J2": {"PIN_R": "0.00001"}}),
    "default": ({"J2": 2.5}, {}),
    "cap": ({"J2": 2.1, "U3": 0.35, "D2": 0.044}, {}),  # panel at the firmware cap
    "max": ({"J2": 2.5, "U3": 0.35, "D2": 0.044}, {}),  # panel with no cap
}
ANNOTATE = """
import json, sys, pcbnew
b = pcbnew.LoadBoard(sys.argv[1]) or sys.exit(f"KiCad cannot load {sys.argv[1]}")
for ref, d in json.loads(sys.argv[3]).items():
    f = b.FindFootprintByReference(ref)
    for k, v in d.items():
        f.SetField("PDN_" + k, v)
pcbnew.SaveBoard(sys.argv[2], b)
"""


def install():
    if (FYPA / ".venv" / "ok").exists():
        return
    if not FYPA.exists():
        run("git", "clone", "-q", "https://github.com/anarthrous-eda/FYPA", FYPA)
    run("git", "-C", FYPA, "checkout", "-q", COMMIT)
    skip = [a for p in NO_MKL for a in ("--no-install-package", p)] if sys.platform == "darwin" else []
    subprocess.run(["uv", "sync", "-q", "--frozen", "--no-default-groups", *skip], cwd=FYPA, check=True)
    (FYPA / ".venv" / "ok").touch()


def solve(name):
    loads, extra = CASES[name]
    fields = {
        "J1": dict(ROLE="SOURCE", V="5", P_NET="VBUS_RAW", N_NET="GND"),
        "F1": dict(ROLE="SERIES", R=str(FUSE_WARM), P_NET="VBUS_RAW", N_NET="+5V"),
        "R18": dict(ROLE="SERIES", R="0.01", P_NET="+5V", N_NET="+5V_PANEL"),  # current shunt
    }
    for ref, amps in loads.items():
        rail = {"U3": "+3V3", "J2": "+5V_PANEL"}.get(ref, "+5V")
        fields[ref] = dict(ROLE="SINK", I=str(amps), P_NET=rail, N_NET="GND")
    if "U3" in loads:
        fields["U2"] = dict(
            ROLE="REGULATOR", V="3.3", REGULATOR_TYPE="LDO",
            OUT_P_NET="+3V3", OUT_N_NET="GND", IN_P_NET="+5V", IN_N_NET="GND",
        )  # fmt: skip
    for ref, d in extra.items():
        fields[ref].update(d)
    d = OUT / name
    d.mkdir(parents=True, exist_ok=True)
    board, report = d / "calclock.kicad_pcb", d / "report.json"
    report.unlink(missing_ok=True)
    run(KPY, "-c", ANNOTATE, ROOT / "calclock.kicad_pcb", board, json.dumps(fields))
    run(
        FYPA / ".venv/bin/python", FYPA / "FYPA.py", "check", board, "--quality", "accurate",
        "--no-cache", "--detail", "all", "--fail-on", "never", "-o", report,
    )  # fmt: skip
    r = json.loads(report.read_text())
    assert r["self_check"]["status"] == "ok", r["self_check"]
    return {x["name"]: x for x in r["rails"]}


def main():
    install()
    with ThreadPoolExecutor(2) as pool:
        res = dict(zip(CASES, pool.map(solve, CASES)))

    print("Compare, 2.5 A J1 to J2, copper only, 45 C, mV")
    pi = pi_report()
    print(f"{'':22}{'5 V side':>10}{'GND':>8}{'total':>8}")
    print(f"{'pi_report.py':22}{pi[0]:10.2f}{pi[1]:8.2f}{sum(pi):8.2f}")
    for name in ("match", "default"):
        r = res[name]["VBUS_RAW"]
        load = r["loads"][0]
        gnd = load["return_drop_v"] * 1e3 * RHO
        parts = sum(q["delta_v"] for q in r["series"])  # F1 and the shunt R18, both in the path to J2
        up = (load["drop_v"] - load["return_drop_v"] - parts) * 1e3 * RHO
        print(f"{'FYPA ' + name:22}{up:10.2f}{gnd:8.2f}{up + gnd:8.2f}  ({(up + gnd) / sum(pi) - 1:+.0%})")

    for name in ("cap", "max"):
        rails = res[name]
        v = rails["VBUS_RAW"]
        print(f"\nCase {name}: {CASES[name][0]} A, 5.000 V at J1, F1 {FUSE_WARM} ohm, 20 C copper")
        print(f"  F1 {v['series'][0]['current_a']:.2f} A, {v['series'][0]['delta_v'] * 1e3:.0f} mV")
        for rail in ("VBUS_RAW", "+3V3"):
            for load in rails[rail]["loads"]:
                print(f"  {load['label']:12} {load['v_load']:.3f} V across the load")
        for rail in ("VBUS_RAW", "+3V3", "GND"):
            r = rails[rail]
            peak = max(r["layers"], key=lambda q: q["peak_j_a_per_mm2"])
            via = f"{r['max_via_a']:.2f} A at sheet ({r['vias'][0]['x_mm']:.1f}, {-r['vias'][0]['y_mm']:.1f})" if r["vias"] else "none"
            print(
                f"  {rail:9} busiest via {via}, "
                f"peak {peak['peak_j_a_per_mm2']:.0f} A/mm2 on {peak['layer']}"
            )


def pi_report():
    """(5 V side, GND) in mV at 2.5 A, from the existing solver."""
    copper = OUT / "copper.json"
    run(KPY, HERE.parent / "routing/si_report.py", ROOT / "calclock.kicad_pcb", copper)
    text = run("uv", "run", "-q", HERE.parent / "routing/pi_report.py", copper)[1]
    mohm = {l.split(" | ")[0]: float(l.split("R_eff ")[1].split()[0]) for l in text.splitlines() if "R_eff" in l}
    return 2.5 * (mohm["VBUS J1 to F1"] + mohm["+5V F1 to J2"]), 2.5 * mohm["GND J2 to J1"]


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    main()
