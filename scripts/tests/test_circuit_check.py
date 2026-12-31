# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Unit tests for circuit_check.py."""

import contextlib
import copy
import io
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import circuit_check  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


_BASE = None


def loaded():
    global _BASE
    if _BASE is None:
        _BASE = circuit_check.load(ROOT)
    return copy.deepcopy(_BASE)


def pin_on(net, *refs):
    """The one pin of these parts on the net, from the netlist, so that a new pin map does not break the tests."""
    (pin,) = [pin for pin in loaded()[1][net] if pin.split(".")[0] in refs]
    return pin


def remove_pin(nets, pin):
    for pins in nets.values():
        pins.discard(pin)


def remove_ref_pins(nets, ref):
    prefix = ref + "."
    for pins in nets.values():
        for pin in list(pins):
            if pin.startswith(prefix):
                pins.remove(pin)


class CircuitCheckTests(unittest.TestCase):
    maxDiff = None

    def test_load_reads_values_fit_and_nets(self):
        parts, nets = loaded()
        self.assertEqual(parts["R5"]["value"], "10k")
        self.assertTrue(parts["R5"]["fitted"])
        self.assertFalse(parts["J6"]["fitted"])
        self.assertTrue(parts["J6"]["dnp"])
        self.assertIn("R5.2", nets["HUB_OE_MCU"])
        self.assertIn("#FLG01.1", nets["+5V"])
        self.assertNotIn("NC", nets)

    def test_repository_has_no_finding(self):
        parts, nets = loaded()
        self.assertGreater(len(parts), 0)
        self.assertGreater(len(nets), 0)
        self.assertEqual(circuit_check.find(parts, nets), [])

    def test_repository_report_passes(self):
        failed, text = circuit_check.report(ROOT)
        self.assertEqual((failed, text), (False, "CIRCUIT: 0 findings"))

    def test_planted_faults(self):
        def unfit(parts, nets):
            parts["R5"]["dnp"] = True

        def value(ref, text):
            return lambda parts, nets: parts[ref].update(value=text)

        def remove_part(ref):
            return lambda parts, nets: parts.pop(ref)

        def add_pin(net, pin):
            return lambda parts, nets: nets[net].add(pin)

        def drop_pin(pin):
            return lambda parts, nets: remove_pin(nets, pin)

        def move_pin(pin, net):
            return lambda parts, nets: (remove_pin(nets, pin), nets[net].add(pin))

        cases = (
            ("R5 marked not fitted", "pull: HUB_OE_MCU", unfit),
            ("R6 value 47k", "i2c: I2C_SDA", value("R6", "47k")),
            ("U5 value 74HC245D", "buffer: U5", value("U5", "74HC245D")),
            ("C7 removed", "supply: U3.2", remove_part("C7")),
            ("new pin U9.1 on +3V3", "supply: U9.1", add_pin("+3V3", "U9.1")),
            ("TP12 removed from EN", "testpad: EN", drop_pin("TP12.1")),
            ("TP99.1 added to USB_DP", "testpad: USB_DP", add_pin("USB_DP", "TP99.1")),
            ("SW3.2 on GND, not on EN", "button: SW3.1", move_pin("SW3.2", "GND")),
            ("D7 turned", "polarity: D7.1", move_pin("D7.1", "BUZZER_COIL")),
            ("SW2.4 left open", "button: SW2.3", drop_pin("SW2.4")),
        )
        for label, prefix, mutate in cases:
            with self.subTest(label=label):
                parts, nets = loaded()
                mutate(parts, nets)
                findings = circuit_check.find(parts, nets)
                self.assertTrue(findings, label)
                self.assertTrue(findings[0].startswith(prefix), findings)

    def test_report_fails_with_finding(self):
        parts, nets = loaded()
        parts["R5"]["fitted"] = False
        with mock.patch.object(circuit_check, "load", return_value=(parts, nets)):
            failed, text = circuit_check.report(ROOT)
        self.assertTrue(failed)
        lines = text.splitlines()
        self.assertEqual(lines[0], "CIRCUIT: 1 findings")
        self.assertEqual(lines[1], "  pull: HUB_OE_MCU has no 1k to 47k resistor to +3V3")

    def test_main_fails_and_passes(self):
        good = loaded()
        bad_parts, bad_nets = loaded()
        bad_parts["R5"]["fitted"] = False
        for data, expected_code in (((good), 0), ((bad_parts, bad_nets), 1)):
            out = io.StringIO()
            with mock.patch.object(circuit_check, "load", return_value=data), contextlib.redirect_stdout(out):
                code = circuit_check.main()
            self.assertEqual(code, expected_code)
            self.assertTrue(out.getvalue().startswith("CIRCUIT: "))

    # Pulls and EN capacitor.
    def test_each_pull_has_its_finding_when_missing(self):
        cases = (
            ("HUB_OE_MCU", "+3V3", "R5"),
            ("RGB_DATA_MCU", "GND", "R13"),
            ("EN", "+3V3", "R3"),
            ("BTN_USER", "+3V3", "R8"),
            ("BOOT_IO0", "+3V3", "R4"),
        )
        extra_missing_net = {
            "HUB_OE_MCU": [
                f"buffer: {pin_on('HUB_OE_MCU', 'U4', 'U5')} is not on a net",
                "testpad: HUB_OE_MCU has no test pad",
            ],
            "RGB_DATA_MCU": [f"buffer: {pin_on('RGB_DATA_MCU', 'U4', 'U5')} is not on a net"],
            "EN": [
                "pull: EN has no 100nF to 10uF capacitor to GND",
                "testpad: EN has no test pad",
            ],
            "BTN_USER": [],
            "BOOT_IO0": [
                "program: BOOT_IO0 is missing",
                "testpad: BOOT_IO0 has no test pad",
            ],
        }
        for net, rail, ref in cases:
            expected = f"pull: {net} has no 1k to 47k resistor to {rail}"
            for fault in ("unfitted-dnp", "unfitted-flag", "missing-part", "missing-pin", "missing-net"):
                with self.subTest(net=net, fault=fault):
                    parts, nets = loaded()
                    if fault == "unfitted-dnp":
                        parts[ref]["dnp"] = True
                    elif fault == "unfitted-flag":
                        parts[ref]["fitted"] = False
                    elif fault == "missing-part":
                        del parts[ref]
                    elif fault == "missing-pin":
                        remove_ref_pins(nets, ref)
                    else:
                        del nets[net]
                    messages = [expected]
                    if fault == "missing-net":
                        messages += extra_missing_net[net]
                    self.assertEqual(circuit_check.find(parts, nets), sorted(messages))

    def test_pull_value_limits(self):
        expected = "pull: HUB_OE_MCU has no 1k to 47k resistor to +3V3"
        for value, bad in (
            ("1k", False),
            ("1.001k", False),
            ("0.999k", True),
            ("47k", False),
            ("46.999k", False),
            ("47.001k", True),
        ):
            with self.subTest(value=value):
                parts, nets = loaded()
                parts["R5"]["value"] = value
                findings = circuit_check.find(parts, nets)
                self.assertEqual(findings, [expected] if bad else [])

    def test_en_capacitor_is_required_and_fails_on_missing_data(self):
        expected = "pull: EN has no 100nF to 10uF capacitor to GND"
        for fault in ("unfitted-dnp", "unfitted-flag", "missing-part", "missing-pin-1", "missing-pin-2"):
            with self.subTest(fault=fault):
                parts, nets = loaded()
                if fault == "unfitted-dnp":
                    parts["C6"]["dnp"] = True
                elif fault == "unfitted-flag":
                    parts["C6"]["fitted"] = False
                elif fault == "missing-part":
                    del parts["C6"]
                elif fault == "missing-pin-1":
                    remove_pin(nets, "C6.1")
                else:
                    remove_pin(nets, "C6.2")
                self.assertEqual(circuit_check.find(parts, nets), [expected])
        parts, nets = loaded()
        del nets["EN"]
        self.assertIn(expected, circuit_check.find(parts, nets))

    def test_en_capacitor_value_limits(self):
        expected = "pull: EN has no 100nF to 10uF capacitor to GND"
        for value, bad in (
            ("100nF", False),
            ("100.1nF", False),
            ("99.9nF", True),
            ("10uF", False),
            ("9.9uF", False),
            ("10.1uF", True),
        ):
            with self.subTest(value=value):
                parts, nets = loaded()
                parts["C6"]["value"] = value
                findings = circuit_check.find(parts, nets)
                self.assertEqual(findings, [expected] if bad else [])

    # I2C pull-ups.
    def test_each_i2c_net_needs_exactly_one_pull_up(self):
        cases = (("I2C_SDA", "R6"), ("I2C_SCL", "R7"))
        for net, ref in cases:
            for fault in ("unfitted-dnp", "unfitted-flag", "missing-part", "missing-pin", "missing-net", "wrong-value"):
                with self.subTest(net=net, fault=fault):
                    parts, nets = loaded()
                    if fault == "unfitted-dnp":
                        parts[ref]["dnp"] = True
                        expected = f"i2c: {net} needs exactly one 2.2k to 10k pull-up, found []"
                    elif fault == "unfitted-flag":
                        parts[ref]["fitted"] = False
                        expected = f"i2c: {net} needs exactly one 2.2k to 10k pull-up, found []"
                    elif fault == "missing-part":
                        del parts[ref]
                        expected = f"i2c: {net} needs exactly one 2.2k to 10k pull-up, found []"
                    elif fault == "missing-pin":
                        remove_ref_pins(nets, ref)
                        expected = f"i2c: {net} needs exactly one 2.2k to 10k pull-up, found []"
                    elif fault == "missing-net":
                        del nets[net]
                        expected = f"i2c: {net} needs exactly one 2.2k to 10k pull-up, found []"
                    else:
                        parts[ref]["value"] = "47k"
                        expected = f"i2c: {net} needs exactly one 2.2k to 10k pull-up, found ['{ref}']"
                    self.assertEqual(circuit_check.find(parts, nets), [expected])

    def test_i2c_rejects_two_pull_ups(self):
        parts, nets = loaded()
        parts["R9"] = {"value": "10k", "dnp": False, "fitted": True}
        nets["+3V3"].add("R9.1")
        nets["I2C_SDA"].add("R9.2")
        self.assertEqual(
            circuit_check.find(parts, nets),
            ["i2c: I2C_SDA needs exactly one 2.2k to 10k pull-up, found ['R6', 'R9']"],
        )

    def test_i2c_value_limits(self):
        expected = "i2c: I2C_SDA needs exactly one 2.2k to 10k pull-up, found ['R6']"
        for value, bad in (
            ("2.2k", False),
            ("2.201k", False),
            ("2.199k", True),
            ("10k", False),
            ("9.999k", False),
            ("10.001k", True),
        ):
            with self.subTest(value=value):
                parts, nets = loaded()
                parts["R6"]["value"] = value
                findings = circuit_check.find(parts, nets)
                self.assertEqual(findings, [expected] if bad else [])

    # Buffers.
    def test_each_buffer_must_be_hct(self):
        for ref in ("U4", "U5"):
            for fault in ("wrong-value", "lowercase", "missing-part"):
                with self.subTest(ref=ref, fault=fault):
                    parts, nets = loaded()
                    if fault == "wrong-value":
                        parts[ref]["value"] = "74HC245D"
                    elif fault == "lowercase":
                        parts[ref]["value"] = "74hct245d"
                    else:
                        del parts[ref]
                    self.assertEqual(
                        circuit_check.find(parts, nets),
                        [f"buffer: {ref} is not an HCT part"],
                    )

    def test_each_buffer_input_pin_must_be_on_a_net(self):
        route_extras = {
            pin_on(net, "U4", "U5"): [f"route: {net} has 1 pins, need exactly 2"]
            for net in ("HUB_CLK_MCU", "HUB_LAT_MCU")
        }
        for ref in ("U4", "U5"):
            for num in (2, 3, 4, 5, 6, 7, 8, 9):
                with self.subTest(ref=ref, pin=num):
                    parts, nets = loaded()
                    remove_pin(nets, f"{ref}.{num}")
                    expected = [f"buffer: {ref}.{num} is not on a net"]
                    expected += route_extras.get(f"{ref}.{num}", [])
                    self.assertEqual(circuit_check.find(parts, nets), sorted(expected))

    def test_each_buffer_power_pin_must_be_on_its_rail(self):
        cases = (
            ("U4", 1, "+5V", None),
            ("U4", 20, "+5V", "C9"),
            ("U4", 10, "GND", None),
            ("U4", 19, "GND", None),
            ("U5", 1, "+5V", None),
            ("U5", 20, "+5V", "C10"),
            ("U5", 10, "GND", None),
            ("U5", 19, "GND", None),
        )
        for ref, pin, rail, cap in cases:
            with self.subTest(ref=ref, pin=pin, rail=rail):
                parts, nets = loaded()
                remove_pin(nets, f"{ref}.{pin}")
                expected = [f"buffer: {ref}.{pin} is not on {rail}"]
                if cap:
                    expected.append(f"supply: {ref}.{pin} needs {cap} of at least 100nF")
                self.assertEqual(circuit_check.find(parts, nets), sorted(expected))

    # Supply capacitors.
    def test_each_supply_capacitor_is_required(self):
        cases = (
            ("U1.5", "C1", "100nF"),
            ("U2.1", "C3", "10uF"),
            ("U2.3", "C4", "22uF"),
            ("U2.3", "C5", "100nF"),
            ("U3.2", "C7", "100nF"),
            ("U3.2", "C8", "10uF"),
            ("U4.20", "C9", "100nF"),
            ("U5.20", "C10", "100nF"),
            ("D2.1", "C12", "100nF"),
            ("U7.5", "C14", "100nF"),
        )
        for pin, cap, value in cases:
            expected = f"supply: {pin} needs {cap} of at least {value}"
            for fault in ("unfitted-dnp", "unfitted-flag", "missing-part", "missing-pin-1", "missing-pin-2"):
                with self.subTest(pin=pin, cap=cap, fault=fault):
                    parts, nets = loaded()
                    if fault == "unfitted-dnp":
                        parts[cap]["dnp"] = True
                    elif fault == "unfitted-flag":
                        parts[cap]["fitted"] = False
                    elif fault == "missing-part":
                        del parts[cap]
                    elif fault == "missing-pin-1":
                        remove_pin(nets, f"{cap}.1")
                    else:
                        remove_pin(nets, f"{cap}.2")
                    self.assertEqual(circuit_check.find(parts, nets), [expected])

    def test_supply_pin_or_net_missing_is_a_finding(self):
        cases = (
            ("U1.5", "C1", "100nF"),
            ("U2.1", "C3", "10uF"),
            ("U2.3", "C4", "22uF"),
            ("U2.3", "C5", "100nF"),
            ("U3.2", "C7", "100nF"),
            ("U3.2", "C8", "10uF"),
            ("U4.20", "C9", "100nF"),
            ("U5.20", "C10", "100nF"),
            ("D2.1", "C12", "100nF"),
            ("U7.5", "C14", "100nF"),
        )
        for pin, cap, value in cases:
            expected = f"supply: {pin} needs {cap} of at least {value}"
            with self.subTest(pin=pin, missing="pin"):
                parts, nets = loaded()
                remove_pin(nets, pin)
                self.assertIn(expected, circuit_check.find(parts, nets))
            with self.subTest(pin=pin, missing="net"):
                parts, nets = loaded()
                net = next(name for name, pins in nets.items() if pin in pins)
                del nets[net]
                self.assertIn(expected, circuit_check.find(parts, nets))

    def test_supply_capacitor_value_limits(self):
        cases = (
            ("U1.5", "C1", "100nF", "100.1nF", "99.9nF"),
            ("U2.1", "C3", "10uF", "10.1uF", "9.9uF"),
            ("U2.3", "C4", "22uF", "22.1uF", "21.9uF"),
            ("U2.3", "C5", "100nF", "100.1nF", "99.9nF"),
            ("U3.2", "C7", "100nF", "100.1nF", "99.9nF"),
            ("U3.2", "C8", "10uF", "10.1uF", "9.9uF"),
            ("U4.20", "C9", "100nF", "100.1nF", "99.9nF"),
            ("U5.20", "C10", "100nF", "100.1nF", "99.9nF"),
            ("D2.1", "C12", "100nF", "100.1nF", "99.9nF"),
            ("U7.5", "C14", "100nF", "100.1nF", "99.9nF"),
        )
        for pin, cap, value, inside, outside in cases:
            expected = f"supply: {pin} needs {cap} of at least {value}"
            for text, bad in ((value, False), (inside, False), (outside, True)):
                with self.subTest(pin=pin, cap=cap, value=text):
                    parts, nets = loaded()
                    parts[cap]["value"] = text
                    findings = circuit_check.find(parts, nets)
                    self.assertEqual(findings, [expected] if bad else [])

    def test_each_exempt_supply_pin_is_exempt(self):
        for pin in ("U4.1", "U5.1", "U7.3", "U7.4"):
            with self.subTest(pin=pin):
                self.assertIn(pin, circuit_check.SUPPLY_EXEMPT)
                self.assertTrue(circuit_check.SUPPLY_EXEMPT[pin])
                parts, nets = loaded()
                self.assertFalse(
                    any(
                        f.startswith(f"supply: {pin} is on a supply net")
                        for f in circuit_check.find(parts, nets)
                    )
                )

    def test_every_unlisted_supply_pin_is_a_finding(self):
        for net in ("+3V3", "+5V", "+5V_PANEL", "VBUS_RAW"):
            with self.subTest(net=net):
                parts, nets = loaded()
                nets[net].add("U9.1")
                self.assertEqual(
                    circuit_check.find(parts, nets),
                    ["supply: U9.1 is on a supply net and in neither table"],
                )
        for ref in ("U9", "D2"):
            with self.subTest(ref=ref):
                parts, nets = loaded()
                nets["+1V8"] = {f"{ref}.3"}
                self.assertEqual(
                    circuit_check.find(parts, nets),
                    [f"supply: {ref}.3 is on a supply net and in neither table"],
                )

    # ADC filters.
    def test_adc_filters_require_a_capacitor(self):
        cases = (
            ("PANEL_I", "U7", "C13"),
        )
        for net, source, cap in cases:
            expected = f"adc: {net} has no capacitor of at least 10nF to GND"
            with self.subTest(net=net, case="10nF"):
                parts, nets = loaded()
                parts[cap]["value"] = "10nF"
                self.assertEqual(circuit_check.find(parts, nets), [])
            with self.subTest(net=net, case="9.9nF"):
                parts, nets = loaded()
                parts[cap]["value"] = "9.9nF"
                self.assertEqual(circuit_check.find(parts, nets), [expected])
            with self.subTest(net=net, case="unfitted-dnp"):
                parts, nets = loaded()
                parts[cap]["dnp"] = True
                self.assertEqual(circuit_check.find(parts, nets), [expected])
            with self.subTest(net=net, case="unfitted-flag"):
                parts, nets = loaded()
                parts[cap]["fitted"] = False
                self.assertEqual(circuit_check.find(parts, nets), [expected])
            with self.subTest(net=net, case="missing"):
                parts, nets = loaded()
                del parts[cap]
                self.assertEqual(circuit_check.find(parts, nets), [expected])
            with self.subTest(net=net, case="to +3V3"):
                parts, nets = loaded()
                remove_pin(nets, f"{cap}.2")
                nets["+3V3"].add(f"{cap}.2")
                self.assertEqual(circuit_check.find(parts, nets), [expected])
            for source_fault in (
                "unfitted-dnp",
                "unfitted-flag",
                "unfitted-dnp-no-cap",
                "unfitted-flag-no-cap",
            ):
                with self.subTest(net=net, case=source_fault):
                    parts, nets = loaded()
                    if source_fault.endswith("-no-cap"):
                        del parts[cap]
                    if source_fault.startswith("unfitted-dnp"):
                        parts[source]["dnp"] = True
                    else:
                        parts[source]["fitted"] = False
                    self.assertEqual(circuit_check.find(parts, nets), [])
            with self.subTest(net=net, case="source missing"):
                parts, nets = loaded()
                del parts[source]
                self.assertEqual(
                    circuit_check.find(parts, nets),
                    [f"adc: {source}, the source of {net}, is missing"],
                )

    # Point-to-point routes.
    def test_point_to_point_nets_have_exactly_two_pins(self):
        cases = (
            ("HUB_CLK_MCU", pin_on("HUB_CLK_MCU", "U3")),
            ("HUB_CLK_BUF", "R17.1"),
            ("HUB_CLK", "J4.13"),
            ("HUB_LAT_MCU", pin_on("HUB_LAT_MCU", "U3")),
            ("HUB_LAT", "J4.14"),
        )
        extra_missing_net = {
            net: [f"buffer: {pin_on(net, 'U4', 'U5')} is not on a net"]
            for net in ("HUB_CLK_MCU", "HUB_LAT_MCU")
        }
        for net, pin in cases:
            with self.subTest(net=net, case="one pin"):
                parts, nets = loaded()
                remove_pin(nets, pin)
                self.assertEqual(
                    circuit_check.find(parts, nets),
                    [f"route: {net} has 1 pins, need exactly 2"],
                )
            with self.subTest(net=net, case="three pins"):
                parts, nets = loaded()
                nets[net].add("R99.1")
                self.assertEqual(
                    circuit_check.find(parts, nets),
                    [f"route: {net} has 3 pins, need exactly 2"],
                )
            with self.subTest(net=net, case="missing net"):
                parts, nets = loaded()
                del nets[net]
                expected = [f"route: {net} has 0 pins, need exactly 2"]
                expected += extra_missing_net.get(net, [])
                self.assertEqual(circuit_check.find(parts, nets), sorted(expected))
            with self.subTest(net=net, case="power flag third pin"):
                parts, nets = loaded()
                nets[net].add("#FLG99.1")
                self.assertEqual(circuit_check.find(parts, nets), [])
            with self.subTest(net=net, case="test pad third pin"):
                parts, nets = loaded()
                nets[net].add("TP99.1")
                self.assertEqual(
                    circuit_check.find(parts, nets),
                    [f"route: {net} has 3 pins, need exactly 2"],
                )

    # Programming and USB lines.
    def test_no_capacitor_nets(self):
        net_names = (
            "UART_TX",
            "UART_RX",
            "USB_DP",
            "USB_DN",
            "USB_DP_CONN",
            "USB_DN_CONN",
            "BOOT_IO0",
        )
        missing_extra = {
            "UART_TX": ["testpad: UART_TX has no test pad"],
            "UART_RX": ["testpad: UART_RX has no test pad"],
            "BOOT_IO0": [
                "pull: BOOT_IO0 has no 1k to 47k resistor to +3V3",
                "testpad: BOOT_IO0 has no test pad",
            ],
        }
        for net in net_names:
            expected = f"program: C99 is a capacitor on {net}"
            for fitted in (True, False):
                with self.subTest(net=net, fitted=fitted):
                    parts, nets = loaded()
                    parts["C99"] = {
                        "value": "100nF",
                        "dnp": not fitted,
                        "fitted": fitted,
                    }
                    nets[net].add("C99.1")
                    nets["GND"].add("C99.2")
                    self.assertEqual(circuit_check.find(parts, nets), [expected])
            with self.subTest(net=net, case="missing"):
                parts, nets = loaded()
                del nets[net]
                messages = [f"program: {net} is missing"]
                messages += missing_extra.get(net, [])
                self.assertEqual(circuit_check.find(parts, nets), sorted(messages))
            with self.subTest(net=net, case="resistor and test pad"):
                parts, nets = loaded()
                parts["R99"] = {"value": "10k", "dnp": False, "fitted": True}
                nets[net].add("R99.1")
                nets[net].add("TP99.1")
                messages = []
                if net.startswith("USB_"):
                    messages.append(f"testpad: {net} is a high-speed line and has a test pad")
                self.assertEqual(circuit_check.find(parts, nets), sorted(messages))
            with self.subTest(net=net, case="CN1 is not a capacitor"):
                parts, nets = loaded()
                parts["CN1"] = {"value": "Conn", "dnp": False, "fitted": True}
                nets[net].add("CN1.1")
                self.assertEqual(circuit_check.find(parts, nets), [])

    # Connector returns.
    def test_connectors_carrying_signals_need_a_gnd_pin(self):
        for ref in ("J1", "J2", "J4", "J5", "J6"):
            with self.subTest(ref=ref):
                parts, nets = loaded()
                nets["GND"] = {
                    pin for pin in nets["GND"] if not pin.startswith(ref + ".")
                }
                expected = []
                if ref != "J2":
                    expected = [f"return: {ref} carries signals and has no GND pin"]
                self.assertEqual(circuit_check.find(parts, nets), expected)
        with self.subTest(ref="J99", case="supply only"):
            parts, nets = loaded()
            parts["J99"] = {"value": "Power", "dnp": False, "fitted": True}
            nets["+3V3"].add("J99.1")
            self.assertEqual(circuit_check.find(parts, nets), [])
        with self.subTest(ref="J9", case="VBUS_RAW only"):
            parts, nets = loaded()
            parts["J9"] = {"value": "Power", "dnp": False, "fitted": True}
            nets["VBUS_RAW"].add("J9.1")
            self.assertEqual(circuit_check.find(parts, nets), [])

    # Net names.
    def test_nets_must_have_their_own_names(self):
        for prefix in ("Net-(", "unconnected-("):
            name = f"{prefix}TP99-Pad1)"
            with self.subTest(prefix=prefix):
                parts, nets = loaded()
                nets[name] = {"TP99.1"}
                self.assertEqual(
                    circuit_check.find(parts, nets),
                    [f"name: {name} has no name of its own"],
                )
        for name in ("MY_Net-(TP99-Pad1)", "MY_unconnected-(TP99-Pad1)"):
            with self.subTest(name=name):
                parts, nets = loaded()
                nets[name] = {"TP99.1"}
                self.assertEqual(circuit_check.find(parts, nets), [])

    # Harmless new parts.
    def test_harmless_new_parts_give_no_finding(self):
        def add_cap(parts, nets):
            parts["C99"] = {"value": "100nF", "dnp": False, "fitted": True}
            nets["+3V3"].add("C99.1")
            nets["GND"].add("C99.2")

        def add_pad(parts, nets):
            parts["TP99"] = {"value": "TestPoint", "dnp": False, "fitted": True}
            nets["GND"].add("TP99.1")

        def add_resistor(parts, nets):
            parts["R99"] = {"value": "10k", "dnp": False, "fitted": True}
            nets["+3V3"].add("R99.1")
            nets["GND"].add("R99.2")

        for label, mutate in (
            ("capacitor on +3V3", add_cap),
            ("test pad on GND", add_pad),
            ("new resistor", add_resistor),
        ):
            with self.subTest(label=label):
                parts, nets = loaded()
                mutate(parts, nets)
                self.assertEqual(circuit_check.find(parts, nets), [])

    # Test pads.
    def test_each_required_net_has_a_test_pad(self):
        for net in ("+5V", "+3V3", "GND", "EN", "BOOT_IO0", "UART_TX", "UART_RX", "HUB_OE_MCU", "VBUS_RAW", "+5V_PANEL"):
            expected = f"testpad: {net} has no test pad"
            with self.subTest(net=net, fault="removed"):
                parts, nets = loaded()
                for pin in list(nets[net]):
                    if pin.startswith("TP"):
                        nets[net].remove(pin)
                self.assertEqual(circuit_check.find(parts, nets), [expected])
            with self.subTest(net=net, fault="missing-net"):
                parts, nets = loaded()
                del nets[net]
                self.assertIn(expected, circuit_check.find(parts, nets))

    def test_usb_nets_must_not_have_a_test_pad(self):
        for net in ("USB_DN", "USB_DP", "USB_DN_CONN", "USB_DP_CONN"):
            with self.subTest(net=net):
                parts, nets = loaded()
                nets[net].add("TP99.1")
                self.assertEqual(
                    circuit_check.find(parts, nets),
                    [f"testpad: {net} is a high-speed line and has a test pad"],
                )
        parts, nets = loaded()
        nets["USB_NEW"] = {"U9.1", "TP99.1"}
        self.assertIn(
            "testpad: USB_NEW is a high-speed line and has a test pad",
            circuit_check.find(parts, nets),
        )


if __name__ == "__main__":
    unittest.main()
