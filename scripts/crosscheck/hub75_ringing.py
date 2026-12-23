#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=2", "scipy>=1.14"]
# ///
"""HUB75 ringing at the panel input: does the clock need a series resistor?

Usage: uv run scripts/crosscheck/hub75_ringing.py        (needs: brew install ngspice)

Sweeps trace length, panel load and series resistor at 20 MHz. The driver is
TI's IBIS model of the SN74AHCT245, downloaded to build/tools/ because TI does
not allow copies. Its current tables and waveforms go into ngspice; the first
output line checks them against TI's own 50 ohm waveforms.

The panel side is a guess until a panel is measured: a capacitor and two
clamp diodes, with 74HC245 thresholds at 5 V (1.5 V and 3.5 V). The ESP32 side
is not modelled, because there is no IBIS model for it.
"""

import io
import re
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent / "routing"))
from impedance import z  # noqa: E402

IBIS = ROOT / "build" / "tools" / "sn74ahct245.ibs"
CORNER = {"typ": (1, 5.0), "strong": (3, 5.5)}  # table column, supply. strong: -40 C, 5.5 V
LENGTHS = (14.2, 24.3, 38, 60, 87)  # mm. HUB_CLK is 14.2, the longest buffer-to-J4 trace 24.3;
LOADS = (5, 10, 20, 40)  # pF.        more stands for trace inside the panel
SERIES = (0, 22, 33, 47)  # ohm
VIL, VIH = 1.5, 3.5
HALF = 25e-9  # 20 MHz
WIDTH = 0.25  # mm, HUB_CLK


def ibis():
    if not IBIS.exists():
        IBIS.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request("https://www.ti.com/lit/zip/SCLM076", headers={"User-Agent": "Mozilla/5.0"})
        z_ = zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(req, timeout=30).read()))
        IBIS.write_bytes(z_.read(next(n for n in z_.namelist() if n.lower().endswith(".ibs"))))
    text = "\n".join(l for l in IBIS.read_text(errors="replace").splitlines() if not l.startswith("|"))
    dw = text.split("AHCT245_DW")[1]
    pin = [float(v) for v in re.search(r"^16\s+A?B3\s+\S+\s+(\S+)\s+(\S+)\s+(\S+)", dw, re.M).groups()]
    model = text.split("[Model]     AHCT245_IO")[1]
    parts = [p for p in re.split(r"^\[", model, flags=re.M)]

    def table(p):
        return np.array([[float(v) for v in l.split()] for l in p.splitlines()[1:] if re.fullmatch(r"\s*(-?\d\S*\s*){4}", l)])

    named = lambda n: [p for p in parts if p.startswith(n)]
    wave = lambda n: [(float(re.search(r"V_fixture\s*=\s*(\S+)", p)[1]), table(p)) for p in named(n)]
    ccomp = [float(v) * 1e-12 for v in re.search(r"C_comp\s+(\S+)pF\s+(\S+)pF\s+(\S+)pF", model).groups()]
    return dict(
        pin=pin, ccomp=ccomp, gc=table(named("GND Clamp")[0]), pd=table(named("Pulldown")[0]),
        pu=table(named("Pullup")[0]), rise=wave("Rising"), fall=wave("Falling"),
    )  # fmt: skip


def switching(m, col, vcc, edge):
    """Pull-up and pull-down strength against time, from the two 50 ohm waveforms."""
    c = m["ccomp"][col - 1]
    t = np.linspace(0, 20e-9, 1001)
    rows, rhs = [], []
    for vfix, w in m[edge]:
        v = np.interp(t, w[:, 0], w[:, col])
        fix = vcc if vfix > 0 else 0.0
        i = (fix - v) / 50 - c * np.gradient(v, t) - np.interp(v, m["gc"][:, 0], m["gc"][:, col])
        rows.append((np.interp(vcc - v, m["pu"][:, 0], m["pu"][:, col]), np.interp(v, m["pd"][:, 0], m["pd"][:, col])))
        rhs.append(i)
    (a, b), (c_, d) = rows
    det = a * d - b * c_
    ku, kd = (rhs[0] * d - b * rhs[1]) / det, (a * rhs[1] - c_ * rhs[0]) / det
    return t, np.clip(ku, 0, 1), np.clip(kd, 0, 1)


def pwl(points):
    return " ".join(f"{a:.5g} {b:.5g}" for a, b in points)


def deck(m, corner, load, tstop):
    """Driver die to node `die`, then `load`. Two 20 MHz cycles, low first."""
    col, vcc = CORNER[corner]
    tr, ur, dr = switching(m, col, vcc, "rise")
    tf, uf, df = switching(m, col, vcc, "fall")
    ku, kd = [(0, 0)], [(0, 1)]
    for n in range(2):
        for t, u, d, at in ((tr, ur, dr, 2 * n * HALF), (tf, uf, df, (2 * n + 1) * HALF)):
            ku += [(at + a, b) for a, b in zip(t[1:], u[1:])]
            kd += [(at + a, b) for a, b in zip(t[1:], d[1:])]
    tab = lambda n: ",".join(f"{a:.5g},{b:.5g}" for a, b in m[n][:, [0, col]])
    return f"""hub75
.option reltol=1e-4
Vcc vcc 0 {vcc}
Vku ku 0 PWL({pwl(ku)})
Vkd kd 0 PWL({pwl(kd)})
Bpu die 0 I = V(ku)*pwl(V(vcc)-V(die),{tab("pu")})
Bpd die 0 I = V(kd)*pwl(V(die),{tab("pd")})
Bgc die 0 I = pwl(V(die),{tab("gc")})
Cdie die 0 {m["ccomp"][col - 1]}
{load}
.tran 20p {tstop} 0 20p
.control
run
wrdata OUT v(rx)
.endc
.end
"""


def spice(text):
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "a.cir").write_text(text.replace("OUT", "out.txt"))
        p = subprocess.run(["ngspice", "-b", "a.cir"], cwd=d, capture_output=True, text=True, timeout=60)
        out = Path(d) / "out.txt"
        if not out.exists():
            raise SystemExit(p.stdout[-2000:] + p.stderr[-2000:])
        return np.loadtxt(out).T


def validate(m):
    """Largest error against TI's waveform into 50 ohm to ground."""
    for corner, (col, vcc) in CORNER.items():
        t, v = spice(deck(m, corner, "Rfix die 0 50\nRrx die rx 1m\nCrx rx 0 1f", HALF))
        w = next(w for f, w in m["rise"] if f == 0)
        err = np.abs(v - np.interp(t, w[:, 0], w[:, col]))[t < 20e-9].max()
        print(f"Driver check, {corner}: {err * 1e3:.0f} mV worst error against TI's 50 ohm rising waveform")
        assert err < 0.1, "driver model does not match its source"


def edge_quality(w, a, b):
    """For a rising edge: (margin kept above b by the lowest dip after the first
    peak, largest step backwards on the way from a to b)."""
    if w.max() <= b:
        return -9.0, 9.0  # never arrives
    i, k = int(np.argmax(w > a)), int(np.argmax(w > b))
    falling = np.flatnonzero(np.diff(w[k:]) < 0)
    dip = w[k + falling[0] :].min() if len(falling) else w[k:].max()
    s = w[i : k + 1]
    return float(dip - b), float((np.maximum.accumulate(s) - s).max())


def self_check():
    t = np.linspace(0, 10, 2001)
    ring = lambda amp: 5 * (1 - np.exp(-t * 3)) + amp * np.sin(6 * t) * np.exp(-t / 2) * (t > 0.3)
    good, bad = edge_quality(ring(0.1), VIL, VIH), edge_quality(ring(4), VIL, VIH)
    kink = np.interp(t, [0, 1, 2, 3], [0, 2.5, 2.0, 5])
    assert good[0] > 1 and good[1] < 0.01 and bad[0] < 0, (good, bad)
    assert abs(edge_quality(kink, VIL, VIH)[1] - 0.5) < 0.02


def case(m, z0, eeff, corner, mm, pf, rs):
    r, l, c = m["pin"]
    vcc = CORNER[corner][1]
    load = f"""Lpin die a {l}
Rpin a pad {r}
Cpin pad 0 {c}
Rs pad near {max(rs, 1e-3)}
T1 near 0 rx 0 Z0={z0:.2f} TD={mm * 1e-3 * eeff**0.5 / 2.998e8:.4e}
Crx rx 0 {pf}p
Dhi rx vcc clamp
Dlo 0 rx clamp
.model clamp D(IS=1e-14 RS=20)"""
    t, v = spice(deck(m, corner, load, 4 * HALF))
    k = t >= 2 * HALF
    t, v = t[k] - 2 * HALF, v[k]
    hi, lo = (t < HALF), (t >= HALF)

    cut = lambda w: w[: int(len(w) * 0.95)]  # stop before the next edge
    high, turn_up = edge_quality(cut(v[hi]), VIL, VIH)
    low, turn_down = edge_quality(-cut(v[lo]), -VIH, -VIL)

    return dict(
        over=v.max() - vcc, under=-v.min(), high=high, low=low, turn=max(turn_up, turn_down),
    )  # fmt: skip


def main():
    self_check()
    m = ibis()
    validate(m)
    z0, eeff = z(WIDTH)
    print(f"Trace {WIDTH} mm: {z0:.0f} ohm, {eeff**0.5 / 0.2998:.1f} ps/mm")
    keys = list(product(CORNER, LENGTHS, LOADS, SERIES))
    with ThreadPoolExecutor(6) as pool:
        res = dict(zip(keys, pool.map(lambda k: case(m, z0, eeff, *k), keys)))
    print("\nWorst case over all panel loads, volts at the panel input")
    print("  over, under: beyond the 5 V rail and below ground")
    print("  high, low:   margin left to 3.5 V and 1.5 V by the ringing after an edge (below 0 = crosses again)")
    print("  turn:        largest step backwards between 1.5 and 3.5 V (above 0 = can clock twice)")
    for corner in CORNER:
        print(f"\n{corner:7}{'mm':>5}{'Rs':>4}{'over':>7}{'under':>7}{'high':>7}{'low':>7}{'turn':>7}")
        for mm, rs in product(LENGTHS, SERIES):
            r = [res[corner, mm, pf, rs] for pf in LOADS]
            print(
                f"{'':7}{mm:5.0f}{rs:4}{max(q['over'] for q in r):7.2f}{max(q['under'] for q in r):7.2f}"
                f"{min(q['high'] for q in r):7.2f}{min(q['low'] for q in r):7.2f}{max(q['turn'] for q in r):7.2f}"
            )


if __name__ == "__main__":
    main()
