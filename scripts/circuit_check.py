#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# ///
"""Check pulls, I2C, buffers, supply capacitors, ADC filters, point-to-point routes, programming lines, connector returns, test pads and net names.

Usage:
  uv run scripts/circuit_check.py

Reads the schematic sheets in the repository root and netlist-check.txt. Prints
one line per finding. Exits 1 if there is a finding. Needs no KiCad or extra
packages.
"""

import re
import sys
from decimal import Decimal
from pathlib import Path

from sexpr import kids, props, sexpr
from value_check import parse_value

ROOT = Path(__file__).resolve().parent.parent

# Pull resistors: net -> rail. A fitted resistor from net to rail must be 1k to 47k.
PULLS = {
    "HUB_OE_MCU": "+3V3",
    "RGB_DATA_MCU": "GND",
    "EN": "+3V3",
    "BTN_USER": "+3V3",
    "BOOT_IO0": "+3V3",
}
PULL_RANGE = (Decimal(1000), Decimal(47000))  # ohms
EN_CAP_RANGE = (Decimal(100_000), Decimal(10_000_000))  # picofarads

# ADC nets: net -> source part. A fitted source needs a fitted capacitor to GND of at least 10nF.
ADC_FILTERS = {"PANEL_I": "U7"}
ADC_CAP_MIN = Decimal(10_000)  # picofarads

# Point-to-point nets: exactly two pins each, ignoring power flags.
POINT_TO_POINT = ("HUB_CLK_MCU", "HUB_CLK_BUF", "HUB_CLK", "HUB_LAT_MCU", "HUB_LAT")

# Programming and USB lines: no capacitor may sit on these nets.
NO_CAPACITOR = (
    "UART_TX",
    "UART_RX",
    "USB_DP",
    "USB_DN",
    "USB_DP_CONN",
    "USB_DN_CONN",
    "BOOT_IO0",
)

# I2C pull-ups: exactly one resistor from each net to I2C_RAIL, 2.2k to 10k.
I2C_NETS = ("I2C_SDA", "I2C_SCL")
I2C_RAIL = "+3V3"
I2C_RANGE = (Decimal("2200"), Decimal(10000))  # ohms

# Level-shifter buffers: the value must contain HCT, and these pins have fixed nets.
BUFFERS = ("U4", "U5")
BUFFER_INPUT_PINS = (2, 3, 4, 5, 6, 7, 8, 9)
BUFFER_POWER_PINS = (("+5V", (1, 20)), ("GND", (10, 19)))

# Supply pins: pin -> (capacitor reference, minimum value). Each capacitor must go from the pin's net to GND.
SUPPLY = {
    "U1.5": (("C1", "100nF"),),
    "U2.1": (("C3", "10uF"),),
    "U2.3": (("C4", "22uF"), ("C5", "100nF")),
    "U3.2": (("C7", "100nF"), ("C8", "10uF")),
    "U4.20": (("C9", "100nF"),),
    "U5.20": (("C10", "100nF"),),
    "D2.1": (("C12", "100nF"),),
    "U7.5": (("C14", "100nF"),),
    "U8.2": (("C15", "100nF"),),
    "U9.9": (("C16", "100nF"),),
    "U9.10": (("C16", "100nF"),),
}
# Pins on a supply net that the SUPPLY table does not cover, and why.
SUPPLY_EXEMPT = {
    "U9.2": "CS strap: I2C",
    "U4.1": "DIR strap",
    "U5.1": "DIR strap",
    "U7.3": "sense input",
    "U7.4": "sense input",
}
SUPPLY_EXTRA_NETS = ("VBUS_RAW",)

# Legs that are one contact inside a button. On two nets, they join these nets for ever: EN to GND is a chip that never starts.
JOINED = (("SW2.1", "SW2.2"), ("SW2.3", "SW2.4"), ("SW3.1", "SW3.2"), ("SW3.3", "SW3.4"))

# Parts with a plus or a band: pin 1 and its net. DRC and the netlist accept a turned part if the schematic is turned too.
POLARITY = {"C2.1": "+5V", "D1.1": "+5V", "D3.1": "GND", "D4.1": "GND", "D7.1": "+3V3", "BZ1.1": "+3V3"}

# Nets that must have a test pad. No USB_ net may have one.
TESTPAD_NETS = ("+5V", "+3V3", "GND", "EN", "BOOT_IO0", "UART_TX", "UART_RX", "HUB_OE_MCU", "VBUS_RAW", "+5V_PANEL")
TESTPAD_USB_PREFIX = "USB_"


def _value(info):
    if isinstance(info, dict):
        if "value" in info:
            return info["value"]
        return info.get("Value", "")
    if isinstance(info, (tuple, list)):
        return info[0] if info else ""
    if isinstance(info, str):
        return info
    return getattr(info, "value", "")


def _fitted(info):
    if isinstance(info, dict):
        if "fitted" in info and not info["fitted"]:
            return False
        if "dnp" in info and (info["dnp"] is True or info["dnp"] in ("yes", "true", 1)):
            return False
        if "fitted" in info:
            return bool(info["fitted"])
        return True
    if isinstance(info, (tuple, list)):
        return bool(info[1]) if len(info) > 1 else True
    return bool(info)


def _pin_ref(pin):
    return pin.rpartition(".")[0]


def load(root):
    """(parts, nets) from the schematic sheets and netlist-check.txt under root."""
    root = Path(root)
    parts = {}
    for sheet in sorted(root.glob("*.kicad_sch")):
        for symbol in kids(sexpr(sheet.read_text()), "symbol"):
            p = props(symbol)
            ref = p.get("Reference", "")
            if not ref or ref.startswith("#"):
                continue
            dnp = kids(symbol, "dnp")
            not_fitted = bool(dnp and dnp[0][1] == "yes")
            parts[ref] = {
                "value": p.get("Value", ""),
                "dnp": not_fitted,
                "fitted": not not_fitted,
            }

    nets = {}
    for line in (root / "netlist-check.txt").read_text().splitlines():
        if ": " not in line:
            continue
        name, rest = line.split(": ", 1)
        name = name.strip()
        if name == "NC":
            continue
        nets[name] = {pin.strip() for pin in rest.split(",") if pin.strip()}
    return parts, nets


def find(parts, nets):
    """Sorted findings for the loaded parts and nets."""
    pin_nets = {}
    ref_pins = {}
    for net, pins in (nets or {}).items():
        for pin in pins:
            pin_nets.setdefault(pin, set()).add(net)
            ref, sep, num = pin.rpartition(".")
            if sep:
                ref_pins.setdefault(ref, {}).setdefault(num, set()).add(net)

    def between(ref, a, b):
        pins = ref_pins.get(ref, {})
        if len(pins) != 2:
            return False
        first, second = list(pins.values())
        return (a in first and b in second) or (a in second and b in first)

    def part(ref, kind):
        info = (parts or {}).get(ref)
        if info is None or not _fitted(info):
            return None
        if not re.fullmatch(kind + r"\d+", ref):
            return None
        value = parse_value(kind, _value(info))
        if value is None:
            return None
        return value

    findings = []

    # Pull resistors.
    for net, rail in PULLS.items():
        low, high = PULL_RANGE
        ok = False
        for ref in parts or {}:
            value = part(ref, "R")
            if value is not None and low <= value <= high and between(ref, net, rail):
                ok = True
                break
        if not ok:
            findings.append(f"pull: {net} has no 1k to 47k resistor to {rail}")

    # EN power-on reset capacitor.
    low, high = EN_CAP_RANGE
    ok = False
    for ref in parts or {}:
        value = part(ref, "C")
        if value is not None and low <= value <= high and between(ref, "EN", "GND"):
            ok = True
            break
    if not ok:
        findings.append("pull: EN has no 100nF to 10uF capacitor to GND")

    # I2C pull-ups.
    for net in I2C_NETS:
        refs = sorted(
            ref
            for ref in (parts or {})
            if part(ref, "R") is not None and between(ref, net, I2C_RAIL)
        )
        low, high = I2C_RANGE
        valid = len(refs) == 1 and low <= part(refs[0], "R") <= high
        if not valid:
            findings.append(f"i2c: {net} needs exactly one 2.2k to 10k pull-up, found {refs}")

    # HCT buffers.
    for ref in BUFFERS:
        info = (parts or {}).get(ref)
        if info is None or "HCT" not in _value(info):
            findings.append(f"buffer: {ref} is not an HCT part")
        for num in BUFFER_INPUT_PINS:
            pin = f"{ref}.{num}"
            if not pin_nets.get(pin):
                findings.append(f"buffer: {pin} is not on a net")
        for rail, numbers in BUFFER_POWER_PINS:
            for num in numbers:
                pin = f"{ref}.{num}"
                if rail not in pin_nets.get(pin, set()):
                    findings.append(f"buffer: {pin} is not on {rail}")

    # Supply capacitors.
    for pin, requirements in SUPPLY.items():
        pin_net_names = pin_nets.get(pin, set())
        for cap_ref, text in requirements:
            minimum = parse_value("C", text)
            good = minimum is not None and any(
                part(cap_ref, "C") is not None
                and part(cap_ref, "C") >= minimum
                and between(cap_ref, net, "GND")
                for net in pin_net_names
            )
            if not good:
                findings.append(f"supply: {pin} needs {cap_ref} of at least {text}")

    # Every U* or D2 pin on a supply net must be covered by the table or the exempt list.
    for net in sorted(supply_nets := (nets or {})):
        if not (net.startswith("+") or net in SUPPLY_EXTRA_NETS):
            continue
        for pin in supply_nets[net]:
            ref = _pin_ref(pin)
            if not (ref.startswith("U") or ref == "D2"):
                continue
            if pin not in SUPPLY and pin not in SUPPLY_EXEMPT:
                findings.append(f"supply: {pin} is on a supply net and in neither table")

    # Legs of a button that are one contact.
    for a, b in JOINED:
        if pin_nets.get(a) != pin_nets.get(b):
            findings.append(f"button: {a} and {b} are one contact, but not on one net")

    # Parts with a plus or a band.
    for pin, net in POLARITY.items():
        if pin_nets.get(pin, {net}) != {net}:
            findings.append(f"polarity: {pin} is not on {net}")

    # ADC filters: a fitted source needs a fitted 10nF or larger capacitor to GND.
    for net, source in ADC_FILTERS.items():
        info = (parts or {}).get(source)
        if info is None:
            findings.append(f"adc: {source}, the source of {net}, is missing")
            continue
        if not _fitted(info):
            continue
        good = any(
            part(ref, "C") is not None
            and part(ref, "C") >= ADC_CAP_MIN
            and between(ref, net, "GND")
            for ref in (parts or {})
        )
        if not good:
            findings.append(f"adc: {net} has no capacitor of at least 10nF to GND")

    # Point-to-point nets have exactly two pins, not counting power flags.
    for net in POINT_TO_POINT:
        pins = [
            pin
            for pin in (nets or {}).get(net, set())
            if not _pin_ref(pin).startswith("#")
        ]
        if len(pins) != 2:
            findings.append(f"route: {net} has {len(pins)} pins, need exactly 2")

    # Programming and USB lines must not carry a capacitor.
    for net in NO_CAPACITOR:
        if net not in (nets or {}):
            findings.append(f"program: {net} is missing")
            continue
        for pin in (nets or {})[net]:
            ref = _pin_ref(pin)
            if re.fullmatch(r"C\d+", ref):
                findings.append(f"program: {ref} is a capacitor on {net}")

    # Connectors that carry signal nets must also have a GND pin.
    gnd_refs = {_pin_ref(pin) for pin in (nets or {}).get("GND", set())}
    signal_connectors = set()
    for net, pins in (nets or {}).items():
        if net == "GND" or net.startswith("+") or net in SUPPLY_EXTRA_NETS:
            continue
        for pin in pins:
            ref = _pin_ref(pin)
            if re.fullmatch(r"J\d+", ref):
                signal_connectors.add(ref)
    for ref in sorted(signal_connectors):
        if ref not in gnd_refs:
            findings.append(f"return: {ref} carries signals and has no GND pin")

    # No net may have a tool-made name.
    for net in sorted(nets or {}):
        if net.startswith(("Net-(", "unconnected-(")):
            findings.append(f"name: {net} has no name of its own")

    # Test pads on bring-up nets, and none on high-speed USB nets.
    for net in TESTPAD_NETS:
        if not any(_pin_ref(pin).startswith("TP") for pin in (nets or {}).get(net, set())):
            findings.append(f"testpad: {net} has no test pad")
    for net in sorted(nets or {}):
        if net.startswith(TESTPAD_USB_PREFIX) and any(
            _pin_ref(pin).startswith("TP") for pin in nets[net]
        ):
            findings.append(f"testpad: {net} is a high-speed line and has a test pad")

    return sorted(set(findings))


def report(root):
    """(failed, text) in the same shape as the other checks in check.py."""
    parts, nets = load(root)
    findings = find(parts, nets)
    lines = [f"CIRCUIT: {len(findings)} findings"]
    lines += [f"  {f}" for f in findings]
    return bool(findings), "\n".join(lines)


def main():
    failed, text = report(ROOT)
    print(text)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
