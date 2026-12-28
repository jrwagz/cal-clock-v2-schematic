# SPDX-License-Identifier: CERN-OHL-P-2.0
"""ESP32-S3 design rules. No KiCad needed: check.py proves that netlist-check.txt matches the board.

Each function takes the text of netlist-check.txt (or calclock.kicad_pcb for pad_labels) and returns the rules it
breaks. The pin map, ADC1 nets and unused GPIOs come from the design files, not from a copy in this test.
"""

import math
import re
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from constraints import U3_GPIO  # noqa: E402
from sexpr import kids, props, sexpr  # noqa: E402

ANALOG = {"U6": "2", "U7": "1"}
NOT_ANALOG = {"U1", "U2", "U3", "U4", "U5"}
MODULE = re.compile(r"ESP32-S3-WROOM-1U?-(?:N|H)(\d+)(R2|R8|R16V|R16VA)?")
RESERVED = {"R8": {35, 36, 37}, "R16V": {35, 36, 37, 47, 48}, "R16VA": {35, 36, 37, 47, 48}}
LABELS = {"UART_TX": "TX", "UART_RX": "RX", "EN": "EN", "BOOT_IO0": "IO0"}


def parse_netlist(text):
    """Net name -> [(reference, pin)], without power flags and NC."""
    nets = {}
    for line in text.splitlines():
        if ":" not in line or line.startswith("NC:"):
            continue
        name, rest = line.split(":", 1)
        name = name.strip()
        if name == "NC":
            continue
        pins = []
        for item in rest.split(","):
            item = item.strip()
            if not item or item.startswith("#"):
                continue
            ref, pin = item.rsplit(".", 1)
            pins.append((ref, pin))
        nets[name] = pins
    return nets


def index(nets):
    pin_net = {}
    ref_pins = {}
    for net, pins in nets.items():
        for ref, pin in pins:
            pin_net[(ref, pin)] = net
            ref_pins.setdefault(ref, []).append((pin, net))
    return pin_net, ref_pins


def is_high(net):
    return net == "VBUS_RAW" or (net.startswith("+") and net != "+3V3")


def u3_signal_nets(nets):
    return [
        net
        for net, pins in nets.items()
        if net not in ("GND", "+3V3")
        and any(ref == "U3" and pin.isdigit() and int(pin) in U3_GPIO for ref, pin in pins)
    ]


def walk(nets, ref_pins, start, stop_at_signal=False):
    """Starting at start, also visit nets reached through resistors, in order."""
    signals = set(u3_signal_nets(nets))
    seen, todo = [], [start]
    seen_set = set()
    while todo:
        net = todo.pop(0)
        if net in seen_set:
            continue
        seen_set.add(net)
        seen.append(net)
        if net in ("GND", "+3V3") or is_high(net):
            continue
        if stop_at_signal and net in signals:
            continue
        for ref, pin in nets.get(net, ()):
            if ref.startswith("R"):
                for other_pin, other_net in ref_pins.get(ref, ()):
                    if other_pin != pin and other_net not in seen_set:
                        todo.append(other_net)
    return seen


def five_volt(netlist):
    nets = parse_netlist(netlist)
    pin_net, ref_pins = index(nets)
    high_nets = {net for net in nets if is_high(net)}
    high_parts = {ref for net in high_nets for ref, pin in nets[net]}

    def allowed(ref, pin):
        if ref == "U1":
            return pin in ("4", "6")
        if ref in ("U4", "U5"):
            return pin.isdigit() and 2 <= int(pin) <= 9 and pin_net.get((ref, "1")) == "+5V"
        if ref == "U7":
            return pin == "1" and pin_net.get(("U7", "5")) == "+3V3"
        return False

    out = []
    for signal in u3_signal_nets(nets):
        for net in walk(nets, ref_pins, signal):
            if is_high(net):
                msg = f"{signal}: a resistor path reaches {net}"
                if msg not in out:
                    out.append(msg)
            if net in ("GND", "+3V3"):
                continue
            for ref, pin in nets.get(net, ()):
                if ref.startswith("R") or ref == "J6" or ref not in high_parts:
                    continue
                if allowed(ref, pin):
                    continue
                msg = f"{signal}: {ref}.{pin} can put more than 3.3 V on it"
                if msg not in out:
                    out.append(msg)
    return out


def analog(netlist, adc1):
    nets = parse_netlist(netlist)
    pin_net, ref_pins = index(nets)
    out = []
    for ref in sorted({ref for pins in nets.values() for ref, pin in pins}):
        if ref.startswith("U") and ref not in ANALOG and ref not in NOT_ANALOG:
            out.append(f"{ref}: say in ANALOG or NOT_ANALOG if it has an analog output")
    signals = set(u3_signal_nets(nets))
    adc1 = set(adc1)
    for ref, pin in ANALOG.items():
        if (ref, pin) not in pin_net:
            continue
        for net in walk(nets, ref_pins, pin_net[(ref, pin)], stop_at_signal=True):
            if net in signals and net not in adc1:
                out.append(f"{net} carries the output of {ref}.{pin} but is not under adc1")
    return out


def boot(netlist):
    nets = parse_netlist(netlist)
    pin_net, ref_pins = index(nets)
    if ("U3", "27") not in pin_net:
        return []
    net = pin_net[("U3", "27")]
    out = []
    pull_up = False
    for ref, pin in nets[net]:
        others = [(p, n) for p, n in ref_pins.get(ref, ()) if not (p == pin and n == net)]
        if ref == "U3" or ref.startswith("TP"):
            continue
        if ref.startswith("SW") and all(n == net or n == "GND" for p, n in others):
            continue
        if ref.startswith("R") and others and all(n == "+3V3" for p, n in others):
            pull_up = True
            continue
        out.append(f"{net}: {ref}.{pin} is not a pull-up to +3V3, a button to GND or a test pad")
    if not pull_up:
        out.append(f"{net}: no pull-up to +3V3")
    return out


def module(netlist, mpn):
    found = MODULE.fullmatch(mpn)
    if not found:
        return [f"U3 is {mpn}, not an ESP32-S3-WROOM-1 or -1U module"]
    out = []
    flash = int(found[1])
    if flash < 8:
        out.append(f"{mpn}: {flash} MB flash, need 8 or more")
    reserved = RESERVED.get(found[2], set())
    if not reserved:
        return out
    nets = parse_netlist(netlist)
    for net in u3_signal_nets(nets):
        gpios = {
            U3_GPIO[int(pin)]
            for ref, pin in nets[net]
            if ref == "U3" and pin.isdigit() and int(pin) in U3_GPIO
        }
        for gpio in sorted(gpios & reserved):
            pins = sorted(f"{ref}.{pin}" for ref, pin in nets[net] if ref not in ("U3", "J6"))
            if pins:
                out.append(f"GPIO{gpio} ({net}) is reserved on {mpn} but goes to {', '.join(pins)}")
    return out


def pad_labels(netlist, board_text):
    nets = parse_netlist(netlist)
    board = sexpr(board_text)
    at = {}
    for footprint in kids(board, "footprint"):
        ref = props(footprint).get("Reference")
        pos = kids(footprint, "at")
        if ref and pos:
            at[ref] = (float(pos[0][1]), float(pos[0][2]))
    texts = []
    for text in kids(board, "gr_text"):
        pos = kids(text, "at")
        layer = kids(text, "layer")
        if len(text) > 1 and pos and layer and layer[0][1] == "F.SilkS":
            texts.append((text[1], float(pos[0][1]), float(pos[0][2])))
    out = []
    for net, label in LABELS.items():
        for ref, pin in nets.get(net, ()):
            if not ref.startswith("TP") or ref not in at:
                continue
            x, y = at[ref]
            if not any(t == label and math.dist((x, y), (tx, ty)) <= 2.5 for t, tx, ty in texts):
                out.append(f"{ref}: no {label} label within 2.5 mm")
    return out


def move(netlist, pin, target):
    """Remove pin from its net and add it to target."""
    lines = netlist.splitlines()
    for i, line in enumerate(lines):
        if ":" not in line or line.startswith("NC:"):
            continue
        name, rest = line.split(":", 1)
        items = [item.strip() for item in rest.split(",") if item.strip()]
        if pin in items:
            items.remove(pin)
            lines[i] = f"{name}: " + ", ".join(items)
            break
    for i, line in enumerate(lines):
        if line.split(":", 1)[0].strip() == target:
            lines[i] = line.rstrip() + ", " + pin
            break
    return "\n".join(lines) + ("\n" if netlist.endswith("\n") else "")


def add(netlist, pin, net):
    lines = netlist.splitlines()
    for i, line in enumerate(lines):
        if line.split(":", 1)[0].strip() == net:
            lines[i] = line.rstrip() + ", " + pin
            break
    return "\n".join(lines) + ("\n" if netlist.endswith("\n") else "")


class DesignFiles:
    netlist = (ROOT / "netlist-check.txt").read_text()
    board = (ROOT / "calclock.kicad_pcb").read_text()
    doc = yaml.safe_load((ROOT / "docs" / "placement-constraints.yaml").read_text())
    gpio_map = next(
        entry
        for group in doc["constraints"].values()
        for entry in group
        if entry["id"] == "gpio-map"
    )["values"]
    schematic = sexpr((ROOT / "mcu.kicad_sch").read_text())
    mpn = next(props(sym)["MPN"] for sym in kids(schematic, "symbol") if props(sym).get("Reference") == "U3")


class FiveVoltTests(unittest.TestCase):
    def test_no_esp32_pin_can_see_more_than_3v3(self):
        self.assertEqual(five_volt(DesignFiles.netlist), [])

    def test_finds_mistakes(self):
        self.assertIn(
            "I2C_SDA: a resistor path reaches +5V",
            five_volt(move(DesignFiles.netlist, "R6.1", "+5V")),
        )
        self.assertIn(
            "ALS_OUT: U6.2 can put more than 3.3 V on it",
            five_volt(move(DesignFiles.netlist, "U6.1", "+5V")),
        )
        self.assertIn(
            "R1_MCU: U4.7 can put more than 3.3 V on it",
            five_volt(move(DesignFiles.netlist, "U4.1", "GND")),
        )
        self.assertIn(
            "PANEL_I: U7.1 can put more than 3.3 V on it",
            five_volt(move(DesignFiles.netlist, "U7.5", "+5V")),
        )


class AnalogTests(unittest.TestCase):
    def test_analog_outputs_are_on_adc1(self):
        self.assertEqual(analog(DesignFiles.netlist, DesignFiles.gpio_map["adc1"]), [])

    def test_finds_mistakes(self):
        self.assertIn(
            "PANEL_I carries the output of U7.1 but is not under adc1",
            analog(DesignFiles.netlist, ["ALS_OUT"]),
        )
        self.assertIn(
            "U8: say in ANALOG or NOT_ANALOG if it has an analog output",
            analog(add(DesignFiles.netlist, "U8.1", "ALS_OUT"), DesignFiles.gpio_map["adc1"]),
        )

    def test_uses_adc1_pins_and_leaves_strapping_pins_unused(self):
        self.assertEqual(DesignFiles.gpio_map["adc1_gpios"], list(range(1, 11)))
        self.assertTrue({3, 45, 46} <= set(DesignFiles.gpio_map["unused"]))


class BootTests(unittest.TestCase):
    def test_boot_pin_is_safe(self):
        self.assertEqual(boot(DesignFiles.netlist), [])

    def test_finds_mistakes(self):
        self.assertIn(
            "BOOT_IO0: C15.1 is not a pull-up to +3V3, a button to GND or a test pad",
            boot(add(DesignFiles.netlist, "C15.1", "BOOT_IO0")),
        )
        self.assertIn(
            "BOOT_IO0: no pull-up to +3V3",
            boot(move(DesignFiles.netlist, "R4.1", "GND")),
        )


class ModuleTests(unittest.TestCase):
    def test_module_fits_the_board(self):
        self.assertEqual(module(DesignFiles.netlist, DesignFiles.mpn), [])

    def test_finds_mistakes(self):
        r8 = "ESP32-S3-WROOM-1-N8R8"
        self.assertIn(
            "GPIO35 (GPIO35) is reserved on ESP32-S3-WROOM-1-N8R8 but goes to R9.2",
            module(add(DesignFiles.netlist, "R9.2", "GPIO35"), r8),
        )
        self.assertEqual(module(DesignFiles.netlist, r8), [])
        self.assertIn(
            "ESP32-S3-WROOM-1-N4R2: 4 MB flash, need 8 or more",
            module(DesignFiles.netlist, "ESP32-S3-WROOM-1-N4R2"),
        )
        self.assertIn(
            "U3 is ESP32-S3FN8, not an ESP32-S3-WROOM-1 or -1U module",
            module(DesignFiles.netlist, "ESP32-S3FN8"),
        )
        self.assertIn(
            "GPIO47 (GPIO47) is reserved on ESP32-S3-WROOM-1-N16R16VA but goes to R9.2",
            module(add(DesignFiles.netlist, "R9.2", "GPIO47"), "ESP32-S3-WROOM-1-N16R16VA"),
        )


class PadLabelTests(unittest.TestCase):
    def test_test_pads_are_labelled(self):
        self.assertEqual(pad_labels(DesignFiles.netlist, DesignFiles.board), [])

    def test_finds_mistakes(self):
        board = DesignFiles.board.replace('(gr_text "EN"', '(gr_text "X"', 1)
        self.assertIn("TP12: no EN label within 2.5 mm", pad_labels(DesignFiles.netlist, board))


if __name__ == "__main__":
    unittest.main()
