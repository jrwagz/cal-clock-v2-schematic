#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# ///
"""Write src/pins.h from calclock.kicad_pcb, or compare them with --check.

The panel lines are followed on the copper side: J4 pin -> R17 -> buffer (A side) -> U3 pad -> GPIO. Net names are not used
for them, so a swapped name cannot hide. The GPIO of each U3 pad comes from the symbol in CalClock.kicad_sym.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from sexpr import kids, props, sexpr  # noqa: E402

OUT = Path(__file__).resolve().parent / "src/pins.h"
J4 = {1: "R1", 2: "G1", 3: "B1", 5: "R2", 6: "G2", 7: "B2", 9: "A", 10: "B", 11: "C", 12: "D", 13: "CLK", 14: "LAT", 15: "OE"}
TAKEN = {  # pins that a development board or a module with other memory uses itself (ESP32-S3 datasheet; DevKitC-1 user guide)
    0: "BOOT", 3: "strapping", 45: "strapping", 46: "strapping", 19: "USB", 20: "USB", 38: "RGB LED of DevKitC-1 v1.1", 48: "RGB LED of DevKitC-1 v1.0",
    **{n: "flash and PSRAM" for n in range(26, 33)}, **{n: "octal flash and PSRAM" for n in range(33, 38)},
}  # fmt: skip
OTHER = {  # name: a pad at the far end of the line
    "LED": "U5.9", "USER": "SW1.1", "PANEL_I": "R19.2",
    "SDA": "U8.4", "SCL": "U8.1", "MOTION_INT": "U9.12", "BUZZER": "R22.1", "UART_TX": "TP8.1", "UART_RX": "TP9.1",
}  # fmt: skip


def gpio_of_pad():
    text = (ROOT / "CalClock.kicad_sym").read_text()
    symbol = next(s for s in kids(sexpr(text), "symbol") if s[1] == "ESP32-S3-WROOM-1")
    pins = [p for unit in kids(symbol, "symbol") for p in kids(unit, "pin")]
    names = {kids(p, "number")[0][1]: kids(p, "name")[0][1] for p in pins}
    return {f"U3.{pad}": int(m[1]) for pad, name in names.items() if (m := re.search(r"IO(\d+)", name))}


def nets(board):
    """Pad: net, from the text of a board file."""
    return {
        f"{props(part)['Reference']}.{pad[1]}": kids(pad, "net")[0][-1]
        for part in kids(sexpr(board), "footprint") for pad in kids(part, "pad") if kids(pad, "net")
    }  # fmt: skip


def addresses(board):
    """The I2C addresses that core.hpp must use. U9: from the wiring of SA0, pad 3 (DS11811 rev 9, p. 28: low = 0x18, high = 0x19;
    p. 4: pulled up inside, so open = high), and BOM.md must say the same. U8 has one fixed address: from BOM.md."""
    sa0 = nets(board)["U9.3"]
    assert sa0 in ("GND", "+3V3") or sa0.startswith("unconnected-"), sa0
    bom = {ref: int(re.search(rf"^\| 1 \| {ref} \|.*address (0x\w+)", (ROOT / "BOM.md").read_text(), re.M)[1], 16) for ref in ("U8", "U9")}
    wired = 0x18 if sa0 == "GND" else 0x19
    assert bom["U9"] == wired, f"BOM.md says {bom['U9']:#x} for U9, but SA0 is wired for {wired:#x}"
    return bom


def pins(board):
    """Name: GPIO, from the text of a board file."""
    net_of = nets(board)
    gpio = {net_of[pad]: n for pad, n in gpio_of_pad().items() if pad in net_of}

    def through_buffer(pad):
        net = net_of[pad]
        if net == net_of["R17.1"] or net == net_of["R17.2"]:  # R17, 0 ohm, sits between U5 and J4
            net = net_of["R17.1"] if net == net_of["R17.2"] else net_of["R17.2"]
        outs = [(u, b) for u in ("U4", "U5") for b in range(11, 19) if net_of.get(f"{u}.{b}") == net]
        assert len(outs) == 1, f"{pad}: {outs}"
        u, b = outs[0]
        return gpio[net_of[f"{u}.{20 - b}"]]  # 74HC245: B pin 18 belongs to A pin 2, 11 to 9

    out = {name: through_buffer(f"J4.{pin}") for pin, name in J4.items()}
    out |= {name: gpio[net_of[pad]] for name, pad in OTHER.items()}
    assert len(set(out.values())) == len(out), out
    assert not (bad := {name: TAKEN[n] for name, n in out.items() if n in TAKEN}), bad
    return out


def header(board):
    lines = ["// SPDX-License-Identifier: CERN-OHL-P-2.0", "// Made from calclock.kicad_pcb by gen_pins.py. Do not edit: run it again.", "#pragma once"]
    lines += [f"#define PIN_{name} {n}" for name, n in pins(board).items()]
    return "\n".join(lines) + "\n"


def main():
    text = header((ROOT / "calclock.kicad_pcb").read_text())
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text() != text:
            sys.exit("pins.h does not fit the board: run gen_pins.py")
        print(f"pins.h fits the board: {text.count('PIN_')} pins, none of them used by USB, octal PSRAM or the LED of a DevKitC-1")
    else:
        OUT.write_text(text)
        print(text, end="")


if __name__ == "__main__":
    main()
