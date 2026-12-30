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
NOT_ANALOG = {"U1", "U2", "U3", "U4", "U5", "U8"}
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
            out.append(f"{ref}.{pin} is on no net")
            continue
        for net in walk(nets, ref_pins, pin_net[(ref, pin)], stop_at_signal=True):
            if net in signals and net not in adc1:
                out.append(f"{net} carries the output of {ref}.{pin} but is not under adc1")
    return out


def boot(netlist):
    nets = parse_netlist(netlist)
    pin_net, ref_pins = index(nets)
    if ("U3", "27") not in pin_net:
        return ["U3.27 (GPIO0) is on no net"]
    net = pin_net[("U3", "27")]
    out = []
    pull_up = False
    for ref, pin in nets[net]:
        others = [(p, n) for p, n in ref_pins.get(ref, ()) if not (p == pin and n == net)]
        if ref == "U3" or ref.startswith("TP"):
            continue
        if ref.startswith("SW") and all(n == net or n == "GND" for p, n in others):
            continue
        if ref.startswith("D") and others and all(n == "GND" for p, n in others):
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
        if net not in nets:
            out.append(f"{net}: no such net")
            continue
        tps = [ref for ref, pin in nets[net] if ref.startswith("TP")]
        if not tps:
            out.append(f"{net}: no test pad")
            continue
        for ref in tps:
            if ref not in at:
                out.append(f"{ref}: no {label} label within 2.5 mm")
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


def remove(netlist, pin):
    """Remove pin from its net, without adding it to another net."""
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
    return "\n".join(lines) + ("\n" if netlist.endswith("\n") else "")


def add_net(netlist, name, pins):
    lines = netlist.splitlines()
    lines.append(f"{name}: {pins}")
    return "\n".join(lines) + ("\n" if netlist.endswith("\n") else "")


def gpio_net(netlist, gpio):
    """The net connected to the U3 pad of a GPIO, read from the netlist."""
    nets = parse_netlist(netlist)
    pin_net, _ = index(nets)
    for pad, number in U3_GPIO.items():
        if number == gpio:
            return pin_net.get(("U3", str(pad)))
    return None


def small_board(text="TX", dx=2.4, layer="F.SilkS", ref="TP1"):
    """A board with one test pad footprint and one silk text, dx mm to its right."""
    return (
        "(kicad_pcb\n"
        '  (footprint "Test:Point" (layer "F.Cu")\n'
        "    (at 0 0)\n"
        f'    (property "Reference" "{ref}")\n'
        "  )\n"
        f'  (gr_text "{text}" (at {dx} 0) (layer "{layer}"))\n'
        ")\n"
    )


def without_net(netlist, name):
    return "".join(line for line in netlist.splitlines(True) if line.split(":", 1)[0].strip() != name)


SMALL_NETLIST = """\
+3V3: R6.1, R4.1, U6.1, U7.5
+5V: U4.1, U4.20, U5.1, U5.20, U7.3
+5V_PANEL: R18.2, U7.4
GND: SW2.3, SW2.4
VBUS_RAW: U1.5, C1.1, F1.1
ALS_OUT: U3.4, U6.2, R20.1
ALS_RANGE: U3.6, R20.2
BOOT_IO0: U3.27, R4.2, SW2.1, SW2.2, TP13.1
EN: U3.3, TP12.1
I2C_SDA: U3.39, R6.2
PANEL_I: U3.17, R19.2
PANEL_I_AMP: U7.1, R19.1
R1_MCU: U3.9, U4.7
RGB_DATA_MCU: U3.32, U5.3
USB_DN: U3.13, U1.6
USB_DP: U3.14, U1.4
UART_RX: U3.36, TP9.1
UART_TX: U3.37, TP8.1
GPIO35: U3.28, J6.1
GPIO36: U3.29, J6.2
GPIO37: U3.30, J6.4
GPIO47: U3.24, J6.7
GPIO48: U3.25, J6.5
"""
SMALL_ADC1 = ["ALS_OUT", "PANEL_I"]
LABEL_PADS = (
    ("UART_TX", "TP8", "TX"),
    ("UART_RX", "TP9", "RX"),
    ("EN", "TP12", "EN"),
    ("BOOT_IO0", "TP13", "IO0"),
)


def label_board(**labels):
    """Small board with four test pads and labels. labels: label -> (text, dx, layer)."""
    lines = ["(kicad_pcb"]
    for i, (net, tp, label) in enumerate(LABEL_PADS):
        lines.append(f'  (footprint "Test:Point" (layer "F.Cu") (at {i * 10} 0) (property "Reference" "{tp}"))')
    for i, (net, tp, label) in enumerate(LABEL_PADS):
        text, dx, layer = labels.get(label, (label, 2.4, "F.SilkS"))
        lines.append(f'  (gr_text "{text}" (at {i * 10 + dx} 0) (layer "{layer}"))')
    lines.append(")")
    return "\n".join(lines) + "\n"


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


class ParseNetlistTests(unittest.TestCase):
    def test_skips_power_flags_and_nc(self):
        text = "SIG: U3.4, C1.1, #PWR01.1\nNC: U3.15, J1.A8\n"
        self.assertEqual(parse_netlist(text), {"SIG": [("U3", "4"), ("C1", "1")]})


class FiveVoltTests(unittest.TestCase):
    def test_no_esp32_pin_can_see_more_than_3v3(self):
        self.assertEqual(five_volt(DesignFiles.netlist), [])

    def test_finds_mistakes(self):
        n = SMALL_NETLIST
        cases = [
            (
                "R6.1 to +5V",
                move(n, "R6.1", "+5V"),
                [
                    "I2C_SDA: a resistor path reaches +5V",
                    "I2C_SDA: U4.1 can put more than 3.3 V on it",
                    "I2C_SDA: U4.20 can put more than 3.3 V on it",
                    "I2C_SDA: U5.1 can put more than 3.3 V on it",
                    "I2C_SDA: U5.20 can put more than 3.3 V on it",
                    "I2C_SDA: U7.3 can put more than 3.3 V on it",
                ],
            ),
            (
                "R6.1 to VBUS_RAW",
                move(n, "R6.1", "VBUS_RAW"),
                [
                    "I2C_SDA: a resistor path reaches VBUS_RAW",
                    "I2C_SDA: U1.5 can put more than 3.3 V on it",
                    "I2C_SDA: C1.1 can put more than 3.3 V on it",
                    "I2C_SDA: F1.1 can put more than 3.3 V on it",
                ],
            ),
            (
                "R6.1 to +5V_PANEL",
                move(n, "R6.1", "+5V_PANEL"),
                [
                    "I2C_SDA: a resistor path reaches +5V_PANEL",
                    "I2C_SDA: U7.4 can put more than 3.3 V on it",
                ],
            ),
            (
                "U6.1 to +5V",
                move(n, "U6.1", "+5V"),
                [
                    "ALS_OUT: U6.2 can put more than 3.3 V on it",
                    "ALS_RANGE: U6.2 can put more than 3.3 V on it",
                ],
            ),
            (
                "U4.1 to GND",
                move(n, "U4.1", "GND"),
                ["R1_MCU: U4.7 can put more than 3.3 V on it"],
            ),
            (
                "U5.1 to GND",
                move(n, "U5.1", "GND"),
                ["RGB_DATA_MCU: U5.3 can put more than 3.3 V on it"],
            ),
            (
                "U7.5 to +5V",
                move(n, "U7.5", "+5V"),
                ["PANEL_I: U7.1 can put more than 3.3 V on it"],
            ),
            (
                "J6.1 on UART_TX",
                move(n, "J6.1", "UART_TX"),
                [],
            ),
        ]
        for name, netlist, want in cases:
            with self.subTest(name):
                self.assertEqual(five_volt(netlist), want)
        for pin in ("U1.1", "U4.12", "U5.12", "U7.2"):
            with self.subTest(pin=pin):
                self.assertEqual(
                    five_volt(add(n, pin, "UART_TX")),
                    [f"UART_TX: {pin} can put more than 3.3 V on it"],
                )
        two_resistor = add(n, "R90.1", "UART_TX")
        two_resistor = add(two_resistor, "R91.2", "+5V")
        two_resistor = add_net(two_resistor, "MID", "R90.2, R91.1")
        self.assertEqual(
            five_volt(two_resistor),
            [
                "UART_TX: a resistor path reaches +5V",
                "UART_TX: U4.1 can put more than 3.3 V on it",
                "UART_TX: U4.20 can put more than 3.3 V on it",
                "UART_TX: U5.1 can put more than 3.3 V on it",
                "UART_TX: U5.20 can put more than 3.3 V on it",
                "UART_TX: U7.3 can put more than 3.3 V on it",
            ],
        )


class AnalogTests(unittest.TestCase):
    def test_analog_outputs_are_on_adc1(self):
        self.assertEqual(analog(DesignFiles.netlist, DesignFiles.gpio_map["adc1"]), [])

    def test_finds_mistakes(self):
        n = SMALL_NETLIST
        adc1 = SMALL_ADC1
        cases = [
            (
                "PANEL_I not under adc1",
                n,
                ["ALS_OUT"],
                ["PANEL_I carries the output of U7.1 but is not under adc1"],
            ),
            (
                "ALS_OUT not under adc1",
                n,
                ["PANEL_I"],
                ["ALS_OUT carries the output of U6.2 but is not under adc1"],
            ),
            (
                "unknown analog part",
                add(n, "U9.1", "ALS_OUT"),
                adc1,
                ["U9: say in ANALOG or NOT_ANALOG if it has an analog output"],
            ),
            (
                "U6.2 missing",
                remove(n, "U6.2"),
                adc1,
                ["U6.2 is on no net"],
            ),
            (
                "U7.1 missing",
                remove(n, "U7.1"),
                adc1,
                ["U7.1 is on no net"],
            ),
        ]
        for name, netlist, pins, want in cases:
            with self.subTest(name):
                self.assertEqual(analog(netlist, pins), want)

    def test_uses_adc1_pins_and_leaves_strapping_pins_unused(self):
        self.assertEqual(DesignFiles.gpio_map["adc1_gpios"], list(range(1, 11)))
        self.assertTrue({3, 45, 46} <= set(DesignFiles.gpio_map["unused"]))


class BootTests(unittest.TestCase):
    def test_boot_pin_is_safe(self):
        self.assertEqual(boot(DesignFiles.netlist), [])

    def test_finds_mistakes(self):
        n = SMALL_NETLIST
        cases = [
            (
                "capacitor on boot net",
                add(n, "C15.1", "BOOT_IO0"),
                ["BOOT_IO0: C15.1 is not a pull-up to +3V3, a button to GND or a test pad"],
            ),
            (
                "pull-up to GND",
                move(n, "R4.1", "GND"),
                [
                    "BOOT_IO0: R4.2 is not a pull-up to +3V3, a button to GND or a test pad",
                    "BOOT_IO0: no pull-up to +3V3",
                ],
            ),
            (
                "button to +3V3",
                move(n, "SW2.3", "+3V3"),
                [
                    "BOOT_IO0: SW2.1 is not a pull-up to +3V3, a button to GND or a test pad",
                    "BOOT_IO0: SW2.2 is not a pull-up to +3V3, a button to GND or a test pad",
                ],
            ),
            (
                "diode to GND",
                add(add(n, "D15.1", "BOOT_IO0"), "D15.2", "GND"),
                [],
            ),
            (
                "diode to +3V3",
                add(add(n, "D15.1", "BOOT_IO0"), "D15.2", "+3V3"),
                ["BOOT_IO0: D15.1 is not a pull-up to +3V3, a button to GND or a test pad"],
            ),
            (
                "diode to +5V",
                add(add(n, "D15.1", "BOOT_IO0"), "D15.2", "+5V"),
                ["BOOT_IO0: D15.1 is not a pull-up to +3V3, a button to GND or a test pad"],
            ),
            (
                "U3.27 missing",
                remove(n, "U3.27"),
                ["U3.27 (GPIO0) is on no net"],
            ),
        ]
        for name, netlist, want in cases:
            with self.subTest(name):
                self.assertEqual(boot(netlist), want)


class SparePartTests(unittest.TestCase):
    def test_real_design_allows_spare_parts_on_rails_and_boot_net(self):
        n = DesignFiles.netlist
        boot_net = gpio_net(n, 0)
        for pin, net in (
            ("C90.1", "+5V"),
            ("TP90.1", "VBUS_RAW"),
            ("TP91.1", "+5V_PANEL"),
            ("D90.1", boot_net),
            ("C90.2", "GND"),
            ("D90.2", "GND"),
        ):
            n = add(n, pin, net)
        self.assertEqual(five_volt(n), [])
        self.assertEqual(boot(n), [])


class ModuleTests(unittest.TestCase):
    def test_module_fits_the_board(self):
        self.assertEqual(module(DesignFiles.netlist, DesignFiles.mpn), [])

    def test_finds_mistakes(self):
        n = SMALL_NETLIST
        r8 = "ESP32-S3-WROOM-1-N8R8"
        reserved_cases = (
            (r8, 35),
            (r8, 36),
            (r8, 37),
            ("ESP32-S3-WROOM-1-N16R16V", 35),
            ("ESP32-S3-WROOM-1-N16R16V", 36),
            ("ESP32-S3-WROOM-1-N16R16V", 37),
            ("ESP32-S3-WROOM-1-N16R16V", 47),
            ("ESP32-S3-WROOM-1-N16R16V", 48),
            ("ESP32-S3-WROOM-1-N16R16VA", 35),
            ("ESP32-S3-WROOM-1-N16R16VA", 36),
            ("ESP32-S3-WROOM-1-N16R16VA", 37),
            ("ESP32-S3-WROOM-1-N16R16VA", 47),
            ("ESP32-S3-WROOM-1-N16R16VA", 48),
        )
        for mpn, gpio in reserved_cases:
            with self.subTest(mpn=mpn, gpio=gpio):
                net = gpio_net(n, gpio)
                self.assertEqual(
                    module(add(n, "R9.2", net), mpn),
                    [f"GPIO{gpio} ({net}) is reserved on {mpn} but goes to R9.2"],
                )
        for mpn in (r8,):
            for gpio in (47, 48):
                with self.subTest(mpn=mpn, gpio=gpio):
                    net = gpio_net(n, gpio)
                    self.assertEqual(module(add(n, "R9.2", net), mpn), [])
        for mpn in ("ESP32-S3-WROOM-1-N8R2", "ESP32-S3-WROOM-1-N8"):
            for gpio in (35, 36, 37, 47, 48):
                with self.subTest(mpn=mpn, gpio=gpio):
                    net = gpio_net(n, gpio)
                    self.assertEqual(module(add(n, "R9.2", net), mpn), [])
        for mpn in ("ESP32-S3-WROOM-1-N8", "ESP32-S3-WROOM-1-N8R8", "ESP32-S3-WROOM-1U-N8R2", "ESP32-S3-WROOM-1-H8"):
            with self.subTest(mpn=mpn):
                self.assertEqual(module(n, mpn), [])
        for mpn in ("ESP32-S3-WROOM-1-N8R2X", "XESP32-S3-WROOM-1-N8R2", "ESP32-S3-WROOM-2-N8R2", "ESP32-S3FN8"):
            with self.subTest(mpn=mpn):
                self.assertEqual(
                    module(n, mpn),
                    [f"U3 is {mpn}, not an ESP32-S3-WROOM-1 or -1U module"],
                )
        self.assertEqual(module(n, "ESP32-S3-WROOM-1-N8"), [])
        self.assertEqual(
            module(n, "ESP32-S3-WROOM-1-N7"),
            ["ESP32-S3-WROOM-1-N7: 7 MB flash, need 8 or more"],
        )
        self.assertEqual(
            module(n, "ESP32-S3-WROOM-1-N4R2"),
            ["ESP32-S3-WROOM-1-N4R2: 4 MB flash, need 8 or more"],
        )


class PadLabelTests(unittest.TestCase):
    def test_test_pads_are_labelled(self):
        self.assertEqual(pad_labels(DesignFiles.netlist, DesignFiles.board), [])

    def test_finds_mistakes(self):
        n = SMALL_NETLIST
        board = label_board()
        for label, tp in (("TX", "TP8"), ("RX", "TP9"), ("EN", "TP12"), ("IO0", "TP13")):
            with self.subTest(label=label):
                renamed = board.replace(f'(gr_text "{label}"', f'(gr_text "X"', 1)
                self.assertEqual(
                    pad_labels(n, renamed),
                    [f"{tp}: no {label} label within 2.5 mm"],
                )
        for dx, want in (
            (2.4, []),
            (2.5, []),
            (2.6, ["TP8: no TX label within 2.5 mm"]),
        ):
            with self.subTest(dx=dx):
                self.assertEqual(pad_labels(n, label_board(TX=("TX", dx, "F.SilkS"))), want)
        self.assertEqual(
            pad_labels(n, label_board(TX=("TX", 2.4, "B.SilkS"))),
            ["TP8: no TX label within 2.5 mm"],
        )
        self.assertEqual(
            pad_labels(n, label_board(TX=("TXD", 2.4, "F.SilkS"))),
            ["TP8: no TX label within 2.5 mm"],
        )
        self.assertEqual(
            pad_labels(n, label_board(TX=("TX", 10, "F.SilkS"))),
            ["TP8: no TX label within 2.5 mm"],
        )
        self.assertEqual(
            pad_labels(n, board.replace('"TP8"', '"TP1"')),
            ["TP8: no TX label within 2.5 mm"],
        )
        self.assertEqual(
            pad_labels(remove(n, "TP8.1"), board),
            ["UART_TX: no test pad"],
        )
        for name in LABELS:
            with self.subTest(missing=name):
                self.assertEqual(pad_labels(without_net(n, name), board), [f"{name}: no such net"])
        self.assertEqual(
            pad_labels("", small_board()),
            [f"{name}: no such net" for name in LABELS],
        )


if __name__ == "__main__":
    unittest.main()
