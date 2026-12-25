#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=2", "scipy>=1.14"]
# ///
"""HUB75 ringing at the panel input: does the clock need a series resistor?

Usage: uv run scripts/crosscheck/hub75_ringing.py        (needs: brew install ngspice)

Sweeps trace length, panel load and series resistor at 20 MHz, for the fitted
74HCT245 and for the 74AHCT245, the faster part for the same pads. The drivers
are TI's IBIS models, downloaded to build/tools/ because TI does not allow
copies. We fit Nexperia's 74HCT245D, and Nexperia's site refuses scripted
downloads, so TI's SN74HCT245 stands in for it. The first output lines check each
driver against its own waveforms, and the stand-in against Nexperia's datasheet.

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

TOOLS = ROOT / "build" / "tools"
# name: TI document, component (DW package), model, True if its pull-up and pull-down tables are only good between the rails
DRIVERS = {
    "74HCT245": ("ibs/SCLM097", "HCT245_DW", "HCT245_IO", True),
    "74AHCT245": ("zip/SCLM076", "AHCT245_DW", "AHCT245_IO", False),
}
# table column, supply. weak: 85 C (AHCT: 100 C), 4.5 V. strong: -40 C, 5.5 V
CORNER = {"typ": (1, 5.0), "weak": (2, 4.5), "strong": (3, 5.5)}
# Nexperia 74HCT245D datasheet, typical, 4.5 V: transition time into 50 pF; drop at 6 mA low and high
NEXPERIA = dict(tt=5e-9, low=0.15, high=0.18)
LENGTHS = (10.6, 15.7, 38, 60, 87)  # mm. HUB_CLK is 10.6, the longest buffer-to-J4 trace 15.7;
LOADS = (5, 10, 20, 40)  # pF.        more stands for trace inside the panel
SERIES = (0, 10, 22, 33, 47)  # ohm, at the buffer: R17 for HUB_CLK
VIL, VIH = 1.5, 3.5
HALF = 25e-9  # 20 MHz
WIDTH = 0.2  # mm, HUB_CLK
HEIGHT = 1.51  # mm to the ground on the back; no pour beside the trace is counted, which is the worse case


def ibis(name):
    url, component, model, rails_only = DRIVERS[name]
    path = TOOLS / f"sn{name.lower()}.ibs"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(f"https://www.ti.com/lit/{url}", headers={"User-Agent": "Mozilla/5.0"})
        data = urllib.request.urlopen(req, timeout=30).read()
        if url.startswith("zip"):
            z_ = zipfile.ZipFile(io.BytesIO(data))
            data = z_.read(next(n for n in z_.namelist() if n.lower().endswith(".ibs")))
        path.write_bytes(data)
    text = "\n".join(l for l in path.read_text(errors="replace").splitlines() if not l.startswith("|"))
    row = re.search(r"^16\s+A?B3\s+\S+\s+(\S+)\s+(\S+)\s+(\S+)", text.split(component)[1], re.M).groups()
    pin = [number(v) for v in row]
    parts = re.split(r"^\[", re.search(rf"\[Model\]\s+{model}\n(.*)", text, re.S)[1], flags=re.M)

    def table(p):
        rows = [[number(v) for v in l.split()] for l in p.splitlines()[1:] if re.fullmatch(r"\s*(-?\d\S*\s*){4}", l)]
        return np.array(sorted(rows))  # the pull-up table can run backwards

    named = lambda n: [table(p) for p in parts if p.startswith(n)]
    field = lambda p, n: number(re.search(rf"^{n}\s*=\s*(\S+)", p, re.M)[1])
    wave = lambda n: [(field(p, "R_fixture"), field(p, "V_fixture"), table(p)) for p in parts if p.startswith(n)]
    ccomp = [number(v) if v != "NA" else None for v in re.search(r"C_comp\s+(\S+)\s+(\S+)\s+(\S+)", "[".join(parts)).groups()]
    m = dict(
        pin=pin, ccomp=[c or ccomp[0] for c in ccomp], gc=named("GND Clamp")[0], pc=named("POWER Clamp")[0],
        pd=named("Pulldown")[0], pu=named("Pullup")[0], rise=wave("Rising"), fall=wave("Falling"),
    )  # fmt: skip
    if rails_only:
        # Past the rails TI measured the clamps again, or filled in zeros. A MOS transistor that is on conducts
        # both ways, so mirror the table, as TI's 74AHCT245 table does within 17% up to 0.6 V.
        for n in ("pd", "pu"):
            inside = m[n][(m[n][:, 0] > 0) & (m[n][:, 0] <= 4.5)]
            m[n] = np.vstack([-inside[::-1], np.zeros((1, 4)), inside])
    return m


def number(text):
    """IBIS numbers carry units: 4.0pF, 2.317nH, 1.6E-08s."""
    value, prefix = re.match(r"([-+]?[\d.]+(?:[eE][-+]?\d+)?)([pnum]?)", text).groups()
    return float(value) * {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "": 1}[prefix]


def clamp(m, v, col, vcc):
    return np.interp(v, m["gc"][:, 0], m["gc"][:, col]) + np.interp(vcc - v, m["pc"][:, 0], m["pc"][:, col])


def switching(m, col, vcc, edge):
    """Pull-up and pull-down strength against time: least squares over both waveforms, plus a weak
    pull towards a sum of 1. TI's 50 ohm waveforms fix both strengths; its 1000 ohm ones need the pull."""
    waves = m[edge]
    moving = [w[np.abs(w[:, col] - w[0, col]) > 0.05, 0][0] for _, _, w in waves]
    t0 = max(min(moving) - 0.5e-9, 0)
    t = np.linspace(0, 20e-9, 1001)
    pull = 3e-3**2  # A^2, small beside the currents into 50 ohm
    aa = bb = ab = ay = by = pull
    for r, vfix, w in waves:
        v = np.interp(t + t0, w[:, 0], w[:, col])
        up = np.interp(vcc - v, m["pu"][:, 0], m["pu"][:, col])
        down = np.interp(v, m["pd"][:, 0], m["pd"][:, col])
        need = ((vcc if vfix > 0 else 0) - v) / r - m["ccomp"][col - 1] * np.gradient(v, t) - clamp(m, v, col, vcc)
        aa, bb, ab, ay, by = aa + up**2, bb + down**2, ab + up * down, ay + up * need, by + down * need
    det = aa * bb - ab**2
    ku, kd = np.clip((ay * bb - ab * by) / det, 0, 1), np.clip((aa * by - ab * ay) / det, 0, 1)
    # The gates charge once, so strength moves one way. Without this, the 1000 ohm fit of the 74HCT245 turns
    # the pull-up off for 2 ns while its waveform is just above the rail, where it says nothing about strength.
    up, down = (ku, kd) if edge == "rise" else (kd, ku)
    up[:], down[:] = np.maximum.accumulate(up), np.minimum.accumulate(down)
    ku[[0, -1]] = (0, 1) if edge == "rise" else (1, 0)
    kd[[0, -1]] = 1 - ku[[0, -1]]
    return t, ku, kd, t0


def pwl(points):
    return " ".join(f"{a:.5g} {b:.5g}" for a, b in points)


def deck(m, corner, load, tstop):
    """Driver die to node `die`, then `load`. Two 20 MHz cycles, low first."""
    col, vcc = CORNER[corner]
    tr, ur, dr, _ = switching(m, col, vcc, "rise")
    tf, uf, df, _ = switching(m, col, vcc, "fall")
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
Bpc die 0 I = pwl(V(vcc)-V(die),{tab("pc")})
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


def crossing(t, v, level):
    return t[np.argmax(v > level)]


def validate(name, m):
    """The driver against the rising waveforms it was made from."""
    for corner, (col, vcc) in CORNER.items():
        for r, vfix, w in m["rise"]:
            fix = vcc if vfix > 0 else 0
            t, v = spice(deck(m, corner, f"Vfix fix 0 {fix}\nRfix die fix {r}\nRrx die rx 1m\nCrx rx 0 1f", HALF))
            want = np.interp(t + switching(m, col, vcc, "rise")[3], w[:, 0], w[:, col])
            a, b = want.min() + 0.2 * np.ptp(want), want.min() + 0.8 * np.ptp(want)
            late = [crossing(t, v, x) - crossing(t, want, x) for x in (a, b)]
            end = abs((v - want)[np.argmax(t >= 20e-9)])  # settled, before the next edge
            print(
                f"Driver check, {name} {corner:6} {r:4.0f} ohm to {fix:.1f} V: 20% and 80% points "
                f"{late[0] * 1e9:+.2f} and {late[1] * 1e9:+.2f} ns off, end {end * 1e3:.0f} mV off"
            )
            assert max(map(abs, late)) < 0.3e-9 and end < 0.1, "driver model does not match its source"


def against_nexperia(m):
    """TI's part against the datasheet of the part we fit."""
    t, v = spice(deck(m, "typ", "Rrx die rx 1m\nCrx rx 0 50p\nRload rx 0 1k", HALF))
    tt = crossing(t, v, 0.9 * v.max()) - crossing(t, v, 0.1 * v.max())
    drop = lambda n: np.interp(6e-3, *np.abs(m[n][(m[n][:, 0] >= 0) & (m[n][:, 0] <= 1)][:, [1, 0]]).T)
    print(
        f"TI SN74HCT245 against Nexperia 74HCT245D, typical: rise into 50 pF {tt * 1e9:.1f} against {NEXPERIA['tt'] * 1e9:.0f} ns; "
        f"drop at 6 mA low {drop('pd'):.2f} against {NEXPERIA['low']} V, high {drop('pu'):.2f} against {NEXPERIA['high']} V"
    )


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
    models = {name: ibis(name) for name in DRIVERS}
    for name, m in models.items():
        validate(name, m)
    against_nexperia(models["74HCT245"])
    z0, eeff = z(WIDTH, h=HEIGHT, W=8.0, H=6.0, d=0.025)
    print(f"Trace {WIDTH} mm: {z0:.0f} ohm, {eeff**0.5 / 0.2998:.1f} ps/mm")
    keys = list(product(DRIVERS, CORNER, LENGTHS, LOADS, SERIES))
    with ThreadPoolExecutor(6) as pool:
        res = dict(zip(keys, pool.map(lambda k: case(models[k[0]], z0, eeff, *k[1:]), keys)))
    print("\nWorst case over all panel loads, volts at the panel input")
    print("  over, under: beyond the board's 5 V rail and below ground")
    print("  high, low:   margin left to 3.5 V and 1.5 V by the ringing after an edge (below 0 = crosses again)")
    print("  turn:        largest step backwards between 1.5 and 3.5 V (above 0 = can clock twice)")
    for name, corner in product(DRIVERS, CORNER):
        print(f"\n{name} {corner}\n{'':7}{'mm':>5}{'Rs':>4}{'over':>7}{'under':>7}{'high':>7}{'low':>7}{'turn':>7}")
        for mm, rs in product(LENGTHS, SERIES):
            r = [res[name, corner, mm, pf, rs] for pf in LOADS]
            print(
                f"{'':7}{mm:5.0f}{rs:4}{max(q['over'] for q in r):7.2f}{max(q['under'] for q in r):7.2f}"
                f"{min(q['high'] for q in r):7.2f}{min(q['low'] for q in r):7.2f}{max(q['turn'] for q in r):7.2f}"
            )
    for name in DRIVERS:
        bad = [k for k in keys if k[0] == name and (min(res[k]["high"], res[k]["low"]) < 0 or res[k]["turn"] > 0.01)]
        print(f"\n{name}: {len(bad)} of {sum(k[0] == name for k in keys)} cases turn back or cross a threshold again {bad}")


if __name__ == "__main__":
    main()
