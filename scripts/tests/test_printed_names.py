# SPDX-License-Identifier: CERN-OHL-P-2.0
"""The names printed beside pads belong to the nets of these pads. DRC does not read text. Needs no KiCad.

A wrong word here is copper that is right and a person who then connects 5 V the wrong way round. Holds the constraints
label-j2 and label-3v3-sense of docs/placement-constraints.yaml.
"""

import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from sexpr import kids, props, sexpr  # noqa: E402

# Net: what is printed at its pads. A GPIO net has its number.
PRINTED = {
    "GND": {"GND"}, "+5V": {"+5V", "5V"}, "+5V_PANEL": {"+5V", "+5V PANEL"}, "+3V3": {"3V3", "3V3 SENSE ONLY"}, "VBUS_RAW": {"VBUS"},
    "EN": {"EN"}, "BOOT_IO0": {"IO0"}, "PANEL_I": {"IO9"}, "HUB_OE_MCU": {"OE"}, "UART_TX": {"TX"}, "UART_RX": {"RX"},
}  # fmt: skip
EXACT = {"TP2": {"3V3 SENSE ONLY"}}  # never a supply input
PARTS = {"SW2": "BOOT", "SW3": "RESET"}
WARNINGS = "SOCKET FACES PANEL", "NOT WITH USB"  # J4 on the wrong side is a dead board; TP1 and USB together feed a computer
NEAR = 7.0  # mm from a test pad to the middle of its name; the long ones reach 6.9


def read(text):
    """({(ref, pad): (net, x, y)}, [(printed text, x, y)]) of the front"""
    board, pads = sexpr(text), {}
    for f in kids(board, "footprint"):
        x, y, turn = (*(float(v) for v in kids(f, "at")[0][1:]), 0)[:3]
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        for p in kids(f, "pad"):
            px, py = (float(v) for v in kids(p, "at")[0][1:3])
            net = (kids(p, "net") or [["net", ""]])[0][-1].lstrip("/")
            pads[props(f)["Reference"], p[1]] = net, x + px * c + py * s, y + py * c - px * s
    names = [(t[1], *(float(v) for v in kids(t, "at")[0][1:3])) for t in kids(board, "gr_text") if kids(t, "layer")[0][1] == "F.SilkS"]
    return pads, names


def wrong(pads, names):
    out, words = [], set().union(*PRINTED.values(), PARTS.values()) | {str(n) for n in range(35, 49)}
    signs = [n for n in names if n[0] in words]
    want = lambda ref, net: EXACT.get(ref) or PRINTED.get(net) or {net.removeprefix("GPIO")}
    nearest = lambda x, y, among: min(among, key=lambda n: math.dist((x, y), n[1:]), default=("nothing", x, y))
    for (ref, pad), (net, x, y) in pads.items():
        if ref.startswith("TP"):
            word, *at = nearest(x, y, signs)
            if word not in want(ref, net) or math.dist((x, y), at) > NEAR:
                out.append(f"{ref} is {net}, but the nearest name is {word}")
    # At a connector each name belongs to the nearest pin. J6 has one per pin. J2 has them twice: beside the leads and
    # below the plug, up to 17 mm away.
    for ref, reach, need in (("J2", 20, 4), ("J6", 4, 16)):
        pins = [(n, x, y) for (r, _), (n, x, y) in pads.items() if r == ref]
        left, right, named = min(p[1] for p in pins) - 3, max(p[1] for p in pins) + 3, 0
        for word, x, y in signs:
            net, *at = nearest(x, y, pins)
            if not left < x < right or math.dist((x, y), at) > reach or (ref == "J2" and y < at[1]):
                continue
            named += 1
            if word not in want(ref, net):
                out.append(f"{ref}: {word} is printed at a pin on {net}")
        if named < need:
            out.append(f"{ref}: {named} names, need {need}")
    for ref, word in PARTS.items():
        spots = [p[1:] for (r, _), p in pads.items() if r == ref]
        middle = [sum(v) / len(v) for v in zip(*spots)]
        if nearest(*middle, [n for n in names if n[0] in PARTS.values()])[0] != word:
            out.append(f"{ref}: the nearest button name is not {word}")
    return out + [f"{w} is not printed" for w in WARNINGS if w not in {n[0] for n in names}]


class PrintedNames(unittest.TestCase):
    text = (ROOT / "calclock.kicad_pcb").read_text()

    def test_board(self):
        self.assertEqual(wrong(*read(self.text)), [])

    def test_finds_exchanged_and_missing_names(self):
        pads, names = read(self.text)
        near = lambda word, ref, pad: min((n for n in names if n[0] == word), key=lambda n: math.dist(n[1:], pads[ref, pad][1:]))
        for label, a, b in (
            ("TP1", near("+5V", "TP1", "1"), near("GND", "TP3", "1")),
            ("J2", near("GND", "J2", "1"), near("+5V", "J2", "4")),
            ("J6", near("3V3", "J6", "12"), near("5V", "J6", "16")),
            ("TP8", near("TX", "TP8", "1"), near("RX", "TP9", "1")),
            ("SW2", near("BOOT", "SW2", "1"), near("RESET", "SW3", "1")),
        ):
            with self.subTest(label):
                swapped = [n for n in names if n not in (a, b)] + [(a[0], *b[1:]), (b[0], *a[1:])]
                self.assertTrue(any(f.startswith(label) for f in wrong(pads, swapped)), wrong(pads, swapped))
        for word, label in (("3V3 SENSE ONLY", "TP2"), ("VBUS", "TP16"), ("EN", "TP12"), ("48", "J6"), *((w, w.split()[0]) for w in WARNINGS)):
            with self.subTest(gone=word):
                found = wrong(pads, [n for n in names if n[0] != word])
                self.assertEqual([f.split(" ")[0].rstrip(":") for f in found], [label])

    def test_finds_the_right_name_too_far_away(self):
        pads, names = read(self.text)
        _, x, y = pads["TP12", "1"]
        far = [n for n in names if math.dist(n[1:], (x, y)) > 10]  # room, so that EN stays the nearest name
        for off, found in ((NEAR - 0.1, False), (NEAR + 0.1, True)):
            with self.subTest(off=off):
                self.assertEqual(any(f.startswith("TP12 ") for f in wrong(pads, [*far, ("EN", x + off, y)])), found)


if __name__ == "__main__":
    unittest.main()
