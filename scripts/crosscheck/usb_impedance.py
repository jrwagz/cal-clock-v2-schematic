#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=2", "scipy>=1.14"]
# ///
"""USB pair impedance by a second field solver and by formula.

Usage: uv run scripts/crosscheck/usb_impedance.py

Reads the stackup and track width from the board and the gap from the net
class, so it follows any change to them. Exits 1 if field and atlc differ by
more than 5 ohm.

  field     routing/impedance.py, a finite-difference solve on grid nodes
  atlc      atlc 4.6.0, a separate finite-difference program on grid cells;
            the first run downloads and builds it in build/tools/ (needs a C
            compiler)
  analytic  Hammerstad-Jensen and Kirschning-Jansen formulas, which KiCad's
            calculator also uses. They have no solder mask and undercount the
            facing sides of thick copper, so they read high on this pair.
            The thin-copper rows, where they are valid, show the formula is
            right. Do not use KiCad's calculator for this pair.
"""

import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from math import exp, log, pi, sqrt
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent / "routing"))
from impedance import z  # noqa: E402

TOOLS = ROOT / "build" / "tools"
ATLC = TOOLS / "atlc-4.6.0"
URL = "https://downloads.sourceforge.net/project/atlc/atlc/atlc-4.6.0/atlc-4.6.0.tar.gz"
SHA256 = "3dc1c3b40ac61a9221568a52261c2f9dbbc3765524156e28a421d8ea0255380d"
MASK_ER = 3.5
SPREAD = 0.3  # +/- on the er of the board material
LIMIT = 5.0
# Grounded walls around the field, mm: half width and height. They must be far away compared with the height of the
# pair over its plane, or they add capacitance: 2 mm is enough for 0.21 mm, not for the 1.51 mm of a 2-layer board.
BOX = lambda h: (2.0, 2.0) if h < 0.5 else (5.0, 5.0)


def board():
    pcb = (ROOT / "calclock.kicad_pcb").read_text()
    layer = lambda name: re.search(rf'\(layer "{name}"\s*\(type.*?\n\t\t\t\)', pcb, re.S).group(0)
    num = lambda text, key: float(re.search(rf"\({key} ([\d.]+)\)", text).group(1))
    widths = Counter(
        float(re.search(r"\(width ([\d.]+)\)", s).group(1))
        for s in re.findall(r"\n\t\(segment\n.*?\n\t\)", pcb, re.S)
        if re.search(r'\(net "USB_D[PN]"\)', s)
    )
    assert len(widths) == 1, f"USB pair has more than one width: {widths}"
    classes = json.loads((ROOT / "calclock.kicad_pro").read_text())["net_settings"]["classes"]
    usb = next(c for c in classes if "USB" in c["name"].upper())
    pre = layer("dielectric 1")
    return dict(
        w=next(iter(widths)), s=usb["diff_pair_gap"], h=num(pre, "thickness"), er=num(pre, "epsilon_r"),
        t=num(layer("F.Cu"), "thickness"), m=num(layer("F.Mask"), "thickness"),
    )  # fmt: skip


def field(g, er, mask=True):
    # The mask is one grid cell; er 1 in its place would need a new option, so
    # a very thin one stands in for none.
    m = g["m"] if mask else 1e-9
    return 2 * z(g["w"], g["s"], h=g["h"], t=g["t"], m=m, d=0.01, W=BOX(g["h"])[0], H=BOX(g["h"])[1], ers=er)[0]


def build_atlc():
    exe = ATLC / "src" / "non_gui" / "atlc"
    if exe.exists():
        return exe
    TOOLS.mkdir(parents=True, exist_ok=True)
    tgz = TOOLS / "atlc.tar.gz"
    urllib.request.urlretrieve(URL, tgz)
    assert hashlib.sha256(tgz.read_bytes()).hexdigest() == SHA256, "atlc download changed"
    subprocess.run(["tar", "xzf", tgz], cwd=TOOLS, check=True)
    # Old C, and a configure script that fails if ls prints colours.
    flags = "-O2 -std=gnu89 -Wno-implicit-function-declaration -Wno-implicit-int -Wno-int-conversion -Wno-return-type"
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLICOLOR")}
    with open(TOOLS / "atlc-build.log", "w") as out:
        for cmd in (["./configure", f"CFLAGS={flags}"], ["make", "-C", "src/non_gui", "atlc"]):
            subprocess.run(cmd, cwd=ATLC, env=env, stdout=out, stderr=out, check=True)
    return exe


def atlc(exe, g, er, mask=True, px=0.01):
    """Draw the cross-section as a bitmap, one pixel per 10 um, and solve it."""
    n = lambda v: max(1, round(v / px))
    half, high = BOX(g["h"])
    W, H, h, t, w, s = n(1.5 * half), n(high), n(g["h"]), n(g["t"]), n(g["w"]), n(g["s"])
    m = n(g["m"]) if mask else 0
    rows = []
    for y in range(H):
        row = bytearray()
        up = y - 1 - h  # above the prepreg
        for x in range(W):
            d = abs(x + 0.5 - W / 2) - s / 2  # from the inner edge of a trace
            if y < 1 or y >= H - 1 or x < 1 or x >= W - 1:
                rgb = (0, 255, 0)  # ground
            elif up < 0:
                rgb = (0x80, 0x40, 0x20)  # prepreg
            elif up < t and 0 < d < w:
                rgb = (255, 0, 0) if x < W / 2 else (0, 0, 255)  # +1 V, -1 V
            elif up < m or (up < t + m and -m < d < w + m):
                rgb = (0x20, 0x40, 0x80)  # solder mask
            else:
                rgb = (255, 255, 255)
            row += bytes(rgb[::-1])
        rows.append(bytes(row) + b"\0" * (-len(row) % 4))
    data = b"".join(rows)
    bmp = TOOLS / f"usb-{er}-{mask}.bmp"
    head = struct.pack("<IHHI", 54 + len(data), 0, 0, 54) + struct.pack("<IiiHHIIiiII", 40, W, H, 1, 24, 0, len(data), 0, 0, 0, 0)
    bmp.write_bytes(b"BM" + head + data)
    cmd = [exe, "-s", "-S", "-d", f"804020={er}", "-d", f"204080={MASK_ER}", bmp.name]
    out = subprocess.run(cmd, cwd=TOOLS, capture_output=True, text=True).stdout
    return float(re.search(r"Zdiff=\s*([\d.]+)", out).group(1))


def analytic(g, er):
    """Static odd-mode impedance x 2, no cover and no solder mask."""
    u, gap, t = g["w"] / g["h"], g["s"] / g["h"], g["t"] / g["h"]
    eta = 376.73

    def fill(v, ab_er):
        a = 1 + log((v**4 + v * v / 2704) / (v**4 + 0.432)) / 49 + log(1 + v**3 / 5929.741) / 18.7
        return (1 + 10 / v) ** (-a * 0.564 * ((ab_er - 0.9) / (ab_er + 3)) ** 0.053)

    # single line, zero thickness
    f = 6 + (2 * pi - 6) * exp(-((30.666 / u) ** 0.7528))
    e1 = (er + 1) / 2 + (er - 1) / 2 * fill(u, er)
    z1 = eta / (2 * pi) * log(f / u + sqrt(1 + 4 / u**2)) / sqrt(e1)
    # widths corrected for copper thickness
    du = 1.25 * t / pi * (1 + log((2 + (4 * pi * u - 2) / (1 + exp(-100 * (u - 1 / (2 * pi))))) / t))
    dt = t / (gap * er)
    ue = u + du * (1 - 0.5 * exp(-0.69 * du / dt))
    uo = ue + dt
    # odd-mode effective er
    b = 0.747 * er / (0.15 + er)
    c = b - (b - 0.207) * exp(-0.414 * uo)
    q = exp(-c * gap ** (0.593 + 0.694 * exp(-0.562 * uo))) - 2 * log(2) / pi * t / sqrt(uo)
    a = 0.7287 * (e1 - (er + 1) / 2) * (1 - exp(-0.179 * uo))
    eo = ((er + 1) / 2 + a - e1) * q + e1
    # odd-mode impedance
    q1 = 0.8695 * ue**0.194
    q2 = 1 + 0.7519 * gap + 0.189 * gap**2.31
    q3 = 0.1975 + (16.6 + (8.4 / gap) ** 6) ** -0.387 + log(gap**10 / (1 + (gap / 3.4) ** 10)) / 241
    q4 = 2 * q1 / (q2 * (exp(-gap) * ue**q3 + (2 - exp(-gap)) * ue**-q3))
    q5 = 1.794 + 1.14 * log(1 + 0.638 / (gap + 0.517 * gap**2.43))
    q6 = 0.2305 + log(gap**10 / (1 + (gap / 5.8) ** 10)) / 281.3 + log(1 + 0.598 * gap**1.154) / 5.1
    q7 = (10 + 190 * gap**2) / (1 + 82.3 * gap**3)
    q8 = exp(-6.5 - 0.95 * log(gap) - (gap / 0.15) ** 5)
    q9 = log(q7) * (q8 + 1 / 16.5)
    q10 = (q2 * q4 - q5 * exp(log(uo) * q6 * uo**-q9)) / q2
    return 2 * z1 * sqrt(e1 / eo) / (1 - sqrt(e1) * q10 * z1 / eta)


def main():
    g = board()
    print("USB pair, mm:", " ".join(f"{k}={v}" for k, v in g.items()))
    exe = build_atlc()
    ers = [round(g["er"] + d, 2) for d in (-SPREAD, 0, SPREAD)]
    with ThreadPoolExecutor(4) as pool:
        runs = {
            "field": pool.map(lambda er: field(g, er), ers),
            "atlc": pool.map(lambda er: atlc(exe, g, er), ers),
            "field, no mask": pool.map(lambda er: field(g, er, False), ers),
            "field, no mask, thin": pool.map(lambda er: field(dict(g, t=0.01), er, False), ers),
        }
        r = {k: list(v) for k, v in runs.items()}
    r["formula, no mask"] = [analytic(g, er) for er in ers]
    r["formula, no mask, thin"] = [analytic(dict(g, t=0.01), er) for er in ers]
    print(f"{'Zdiff, ohm':26}" + "".join(f"er {er:<6}" for er in ers))
    for k, v in r.items():
        print(f"{k:26}" + "".join(f"{x:<9.1f}" for x in v))
    worst = max(abs(p - q) for p, q in zip(r["field"], r["atlc"]))
    print(f"field against atlc: {worst:.1f} ohm apart at most, limit {LIMIT}")
    sys.exit(int(worst > LIMIT))


if __name__ == "__main__":
    main()
