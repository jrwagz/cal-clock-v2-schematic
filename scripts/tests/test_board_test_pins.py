# SPDX-License-Identifier: CERN-OHL-P-2.0
"""The pins of the board test firmware against the board file. No KiCad and no compiler needed."""

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "firmware/board-test"))
import gen_pins  # noqa: E402

BOARD = (ROOT / "calclock.kicad_pcb").read_text()


class Pins(unittest.TestCase):
    def test_pins_h_fits_the_board(self):
        self.assertEqual(gen_pins.header(BOARD), gen_pins.OUT.read_text(), "run firmware/board-test/gen_pins.py")

    def test_two_lines_swapped_at_the_module_are_seen(self):
        start = BOARD.index('(property "Reference" "U3"')
        end = BOARD.index("\n\t(footprint ", start)
        module = BOARD[start:end]
        net = lambda pad: re.search(rf'\(pad "{pad}" (?:(?!\(pad ).)*?\(net "([^"]+)"\)', module, re.S)[1]  # noqa: E731
        numbers = {n: f"U3.{pad}" for pad, n in ((p[3:], g) for p, g in gen_pins.gpio_of_pad().items())}
        for a, b in ((8, 10), (4, 5)):  # R1 and G1, which go through a buffer; USER and D2, which do not
            one, two = (net(numbers[n][3:]) for n in (a, b))
            moved = module.replace(f'"{one}"', "\0").replace(f'"{two}"', f'"{one}"').replace("\0", f'"{two}"')
            self.assertNotEqual(moved, module)
            text = gen_pins.header(BOARD[:start] + moved + BOARD[end:])
            self.assertNotEqual(text, gen_pins.OUT.read_text())
            self.assertEqual(len(set(text.splitlines()) - set(gen_pins.OUT.read_text().splitlines())), 2)

    def test_i2c_addresses_fit_the_board(self):
        core = (gen_pins.OUT.parent / "core.hpp").read_text()
        used = {part: int(n, 16) for part, n in re.findall(r"(U\d)_ADDRESS = (0x\w+);", core)}
        self.assertEqual(used, gen_pins.addresses(BOARD))
        for net in ("GND", "I2C_SDA"):  # SA0 to ground is another address, and to a signal line no address at all
            moved = BOARD.replace('"unconnected-(U9-SA0-Pad3)"', f'"{net}"')
            self.assertNotEqual(moved, BOARD)
            with self.assertRaises(AssertionError):
                gen_pins.addresses(moved)


if __name__ == "__main__":
    unittest.main()
