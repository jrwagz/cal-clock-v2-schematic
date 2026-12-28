# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Unit tests for value_check.py."""

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import value_check  # noqa: E402

PARTS = {
    "C27834": "0805W8F5101T5E",
    "C49678": "CC0805KRX7R9BB104",
    "C28323": "CL21B105KBFNNNE",
    "C5246507": "HV0J687M0607PZ",
}


def symbol(ref, value="", mpn="", lcsc="", dnp="no", footprint=None):
    lines = [
        "(symbol",
        f'  (property "Reference" "{ref}")',
        f'  (property "Value" "{value}")',
        f'  (property "MPN" "{mpn}")',
        f'  (property "LCSC" "{lcsc}")',
    ]
    if footprint is not None:
        lines.append(f'  (property "Footprint" "{footprint}")')
    lines += [f"  (dnp {dnp})", ")"]
    return "\n".join(lines)


class ValueCheckTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "cost").mkdir()

    def write(self, symbols, parts=PARTS, packages=None):
        sheet = "(kicad_sch\n" + "\n".join(symbols) + "\n)\n"
        (self.root / "test.kicad_sch").write_text(sheet)
        rows = ["parts:"]
        for lcsc, mpn in parts.items():
            rows.append(f"  {lcsc}:\n    mpn: {mpn}")
            if packages and lcsc in packages:
                rows.append(f"    package: {packages[lcsc]}")
        (self.root / "cost" / "parts.yaml").write_text("\n".join(rows) + "\n")

    def check(self, symbols, parts=PARTS, packages=None):
        self.write(symbols, parts, packages)
        return value_check.find(self.root)

    def footprint_findings(self, symbols, parts=PARTS, packages=None):
        self.write(symbols, parts, packages)
        return value_check.footprint_findings(self.root)

    def test_right_values_have_no_finding(self):
        symbols = [
            symbol("R1", "5.1k", "0805W8F5101T5E", "C27834"),
            symbol("C1", "100nF", "CC0805KRX7R9BB104", "C49678"),
            symbol("C2", "1uF", "CL21B105KBFNNNE", "C28323"),
            symbol("C3", "680uF 6.3V polymer", "HV0J687M0607PZ", "C5246507"),
        ]
        checked, findings = self.check(symbols)
        self.assertEqual(checked, 4)
        self.assertEqual(findings, [])

    def test_wrong_value_for_each_pattern(self):
        cases = [
            ("R1", "10k", "0805W8F5101T5E", "C27834"),
            ("C1", "1uF", "CC0805KRX7R9BB104", "C49678"),
            ("C2", "10uF", "CL21B105KBFNNNE", "C28323"),
            ("C3", "68uF", "HV0J687M0607PZ", "C5246507"),
        ]
        for ref, value, mpn, lcsc in cases:
            with self.subTest(ref=ref):
                _, findings = self.check([symbol(ref, value, mpn, lcsc)])
                self.assertEqual(len(findings), 1)
                self.assertTrue(findings[0].startswith(ref + ":"))

    def test_megaohm_resistor_is_parsed_as_millions(self):
        parts = {"C100": "0805W8F1004T5E"}
        symbols = [symbol("R1", "1M", "0805W8F1004T5E", "C100")]
        _, findings = self.check(symbols, parts)
        self.assertEqual(findings, [])

    def test_megaohm_resistor_wrong_value_is_a_finding(self):
        parts = {"C100": "0805W8F1004T5E"}
        symbols = [symbol("R1", "1k", "0805W8F1004T5E", "C100")]
        _, findings = self.check(symbols, parts)
        self.assertEqual(len(findings), 1)
        self.assertTrue(findings[0].startswith("R1:"))

    def test_picofarad_capacitor_is_parsed_as_one(self):
        parts = {"C101": "CC0805KRX7R9BB101"}
        symbols = [symbol("C1", "100pF", "CC0805KRX7R9BB101", "C101")]
        _, findings = self.check(symbols, parts)
        self.assertEqual(findings, [])

    def test_picofarad_capacitor_wrong_value_is_a_finding(self):
        parts = {"C101": "CC0805KRX7R9BB101"}
        symbols = [symbol("C1", "10pF", "CC0805KRX7R9BB101", "C101")]
        _, findings = self.check(symbols, parts)
        self.assertEqual(len(findings), 1)
        self.assertTrue(findings[0].startswith("C1:"))

    def test_milliohm_shunt(self):
        parts = {"C102": "RLM12FTCMR010"}
        for value, wrong in (("10m", 0), ("10", 1), ("100m", 1), ("10M", 1)):
            with self.subTest(value=value):
                self.assertEqual(len(self.check([symbol("R1", value, "RLM12FTCMR010", "C102")], parts)[1]), wrong)

    def test_value_ten_times_too_large_or_small(self):
        for value in ("51k", "510", "1uF", "10nF"):
            with self.subTest(value=value):
                if value.endswith("F"):
                    ref, mpn, lcsc = "C1", "CC0805KRX7R9BB104", "C49678"
                else:
                    ref, mpn, lcsc = "R1", "0805W8F5101T5E", "C27834"
                _, findings = self.check([symbol(ref, value, mpn, lcsc)])
                self.assertEqual(len(findings), 1)
                self.assertTrue(findings[0].startswith(ref + ":"))

    def test_decimal_values_compare_exactly(self):
        _, findings = self.check([symbol("C1", "0.1uF", "CC0805KRX7R9BB104", "C49678")])
        self.assertEqual(findings, [])

    def test_unreadable_value_is_a_finding(self):
        cases = [
            ("R1", "5.1 ohm", "0805W8F5101T5E", "C27834"),
            ("C1", "100", "CC0805KRX7R9BB104", "C49678"),
        ]
        for ref, value, mpn, lcsc in cases:
            with self.subTest(ref=ref):
                _, findings = self.check([symbol(ref, value, mpn, lcsc)])
                self.assertEqual(len(findings), 1)
                self.assertTrue(findings[0].startswith(ref + ":"))
                self.assertIn("Value", findings[0])

    def test_empty_values_are_findings(self):
        cases = [
            ("R1", "0805W8F5101T5E", "C27834", "no"),
            ("C1", "CC0805KRX7R9BB104", "C49678", "no"),
            ("D1", "", "", "yes"),
            ("U1", "", "", "yes"),
            ("J1", "", "", "yes"),
            ("SW1", "", "", "yes"),
            ("F1", "", "", "yes"),
        ]
        for ref, mpn, lcsc, dnp in cases:
            with self.subTest(ref=ref):
                _, findings = self.check([symbol(ref, "", mpn, lcsc, dnp)])
                self.assertEqual(findings, [f"{ref}: Value is empty"])

    def test_value_of_spaces_is_empty(self):
        cases = [
            ("R1", "   ", "0805W8F5101T5E", "C27834", "no"),
            ("D1", "   ", "", "", "yes"),
        ]
        for ref, value, mpn, lcsc, dnp in cases:
            with self.subTest(ref=ref):
                _, findings = self.check([symbol(ref, value, mpn, lcsc, dnp)])
                self.assertEqual(findings, [f"{ref}: Value is empty"])

    def test_mounting_hole_and_test_pad_without_value_have_no_finding(self):
        symbols = [
            symbol("H1", "", dnp="yes"),
            symbol("TP1", "", dnp="yes"),
        ]
        _, findings = self.check(symbols, {})
        self.assertEqual(findings, [])

    def test_dielectric(self):
        cases = [
            ("CC0805KRX7R9BB104", "X7R"),
            ("CC0805KRX5R9BB104", "X5R"),
            ("CC0805KRNPO9BB104", "C0G"),
            ("CC0805KRY5V9BB104", "Y5V"),
            ("CL21A105KBFNNNE", "X5R"),
            ("CL21B105KBFNNNE", "X7R"),
            ("CL21C105KBFNNNE", "C0G"),
            ("CL21F105KBFNNNE", "Y5V"),
            ("CL21Z105KBFNNNE", None),
            ("CC0805KRX8R9BB104", None),
            ("HV0J687M0607PZ", "polymer"),
            ("0805W8F5101T5E", None),
            ("", None),
        ]
        for mpn, expected in cases:
            with self.subTest(mpn=mpn):
                self.assertEqual(value_check.dielectric(mpn), expected)

    def test_y5v_capacitor_is_a_finding(self):
        cases = [
            ("C1", "100nF", "CC0805KRY5V9BB104", "no"),
            ("C2", "1uF", "CL21F105KBFNNNE", "yes"),
        ]
        for ref, value, mpn, dnp in cases:
            with self.subTest(mpn=mpn):
                _, findings = self.check(
                    [symbol(ref, value, mpn, "C1", dnp)],
                    {"C1": mpn},
                )
                self.assertEqual(
                    findings,
                    [f"{ref}: {mpn} is Y5V; use X7R, X5R or C0G"],
                )

    def test_unknown_capacitor_dielectric_is_a_finding(self):
        mpn = "CC0805KRX8R9BB104"
        _, findings = self.check(
            [symbol("C1", "100nF", mpn, "C1")],
            {"C1": mpn},
        )
        self.assertEqual(
            findings,
            [
                f"C1: cannot read the dielectric of {mpn}; "
                "add it to dielectric() in scripts/value_check.py"
            ],
        )

    def test_unreadable_capacitor_mpn_has_no_dielectric_finding(self):
        mpn = "OTHER-CAPACITOR"
        _, findings = self.check(
            [symbol("C1", "100nF", mpn, "C1")],
            {"C1": mpn},
        )
        self.assertEqual(
            findings,
            [f"C1: cannot read MPN {mpn!r}; add its pattern to scripts/value_check.py"],
        )

    def test_unreadable_mpn_is_a_finding(self):
        cases = [
            ("R1", "5.1k", "OTHER-RESISTOR", "C1"),
            ("C1", "100nF", "OTHER-CAPACITOR", "C2"),
        ]
        parts = {"C1": "OTHER-RESISTOR", "C2": "OTHER-CAPACITOR"}
        for ref, value, mpn, lcsc in cases:
            with self.subTest(ref=ref):
                _, findings = self.check([symbol(ref, value, mpn, lcsc)], parts)
                self.assertEqual(len(findings), 1)
                self.assertTrue(findings[0].startswith(ref + ":"))
                self.assertIn("scripts/value_check.py", findings[0])

    def test_fitted_part_lcsc_must_be_in_parts_yaml(self):
        _, findings = self.check([symbol("J1", "USB-C", "TYPE-C-31-M-12", "C99999")])
        self.assertEqual(len(findings), 1)
        self.assertTrue(findings[0].startswith("J1:"))

    def test_fitted_part_mpn_must_not_be_empty(self):
        _, findings = self.check([symbol("J1", "USB-C", "", "C1")], {"C1": "TYPE-C-31-M-12"})
        self.assertEqual(len(findings), 1)
        self.assertTrue(findings[0].startswith("J1:"))
        self.assertIn("MPN", findings[0])

    def test_jlcpcb_name_must_start_with_mpn(self):
        _, findings = self.check([symbol("J1", "USB-C", "OTHER", "C1")], {"C1": "TYPE-C-31-M-12"})
        self.assertEqual(len(findings), 1)
        self.assertTrue(findings[0].startswith("J1:"))

    def test_candidate_suffix_is_removed_before_matching(self):
        symbols = [symbol("J4", "HUB75", "2.54-2*8P (candidate)", "C30734")]
        _, findings = self.check(symbols, {"C30734": "2.54-2*8PFemale"})
        self.assertEqual(findings, [])

    def test_unfitted_part_without_parts_entry_has_no_finding(self):
        _, findings = self.check([symbol("J5", "STEMMA QT", "SM04B-SRSS-TB", "C99999", "yes")], {})
        self.assertEqual(findings, [])

    def test_wrong_value_on_unfitted_part_is_a_finding(self):
        symbols = [symbol("R9", "10k", "0805W8F5101T5E", "C99999", "yes")]
        _, findings = self.check(symbols, {})
        self.assertEqual(len(findings), 1)
        self.assertTrue(findings[0].startswith("R9:"))

    def test_findings_are_sorted_by_reference(self):
        symbols = [
            symbol("R2", "10k", "0805W8F5101T5E", "C27834"),
            symbol("C1", "1uF", "CC0805KRX7R9BB104", "C49678"),
            symbol("R1", "10k", "0805W8F5101T5E", "C27834"),
        ]
        _, findings = self.check(symbols)
        self.assertEqual([f.split(":")[0] for f in findings], ["C1", "R1", "R2"])

    def test_report_fails_on_wrong_value(self):
        self.check([symbol("R1", "10k", "0805W8F5101T5E", "C27834")])
        failed, text = value_check.report(self.root)
        self.assertTrue(failed)
        lines = text.splitlines()
        self.assertEqual(lines[0], "VALUES: 1 parts, 1 wrong")
        self.assertTrue(lines[1].startswith("  R1:"))

    def test_report_passes_without_fault(self):
        self.check([symbol("R1", "5.1k", "0805W8F5101T5E", "C27834")])
        failed, text = value_check.report(self.root)
        self.assertEqual((failed, text), (False, "VALUES: 1 parts, 0 wrong"))

    def run_main(self):
        out = io.StringIO()
        with mock.patch.object(value_check, "ROOT", self.root), contextlib.redirect_stdout(out):
            code = value_check.main()
        return code, out.getvalue()

    def test_main_fails_on_wrong_value(self):
        self.check([symbol("R1", "10k", "0805W8F5101T5E", "C27834")])
        code, out = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("VALUES: 1 parts, 1 wrong", out)

    def test_main_passes_without_fault(self):
        self.check([symbol("R1", "5.1k", "0805W8F5101T5E", "C27834")])
        code, out = self.run_main()
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "VALUES: 1 parts, 0 wrong")

    def test_repository_has_no_finding(self):
        checked, findings = value_check.find(Path(__file__).resolve().parents[2])
        self.assertGreater(checked, 0)
        self.assertEqual(findings, [])

    def test_repository_has_no_footprint_finding(self):
        self.assertEqual(value_check.footprint_findings(Path(__file__).resolve().parents[2]), [])

    def test_repository_report_passes(self):
        failed, _ = value_check.report(Path(__file__).resolve().parents[2])
        self.assertFalse(failed)

    def test_each_approved_footprint_passes(self):
        cases = [
            ("C2913204", "CalClock:ESP32-S3-WROOM-1_Via0.3mm"),
            ("C5979", "Package_SO:SOIC-20W_7.5x12.8mm_P1.27mm"),
            ("C146233", "CalClock:Everlight_ALS-PT19-315C"),
            ("C460314", "Package_TO_SOT_SMD:SOT-223-3_TabPin2"),
            ("C165948", "CalClock:USB_C_Receptacle_HRO_TYPE-C-31-M-12_EdgeSilk"),
            ("C7519", "Package_TO_SOT_SMD:SOT-23-6"),
            ("C193402", "Diode_SMD:D_SMF"),
            ("C19224", "Diode_SMD:D_SOD-323_HandSoldering"),
            ("C5246507", "Capacitor_SMD:CP_Elec_6.3x7.7"),
            ("C30734", "Connector_PinSocket_2.54mm:PinSocket_2x08_P2.54mm_Vertical"),
            ("C157996", "Connector_JST:JST_VH_B4PS-VH_1x04_P3.96mm_Horizontal"),
            ("C160390", "Connector_JST:JST_SH_BM04B-SRSS-TB_1x04-1MP_P1.00mm_Vertical"),
            ("C110293", "CalClock:SW_Alps_SKRTLAE010_4Pad"),
            ("C318884", "CalClock:SW_XKB_TS-1187A_4Pad"),
            ("C22461793", "LED_SMD:LED_WS2812B_PLCC4_5.0x5.0mm_P3.2mm"),
            ("C2059691", "Package_TO_SOT_SMD:SOT-23-5"),
        ]
        for lcsc, footprint in cases:
            with self.subTest(lcsc=lcsc):
                findings = self.footprint_findings(
                    [symbol("U1", "x", "ANY", lcsc, footprint=footprint)],
                    {lcsc: "ANY"},
                )
                self.assertEqual(findings, [])

    def test_each_approved_footprint_rejects_another_footprint(self):
        cases = [
            ("C2913204", "CalClock:ESP32-S3-WROOM-1_Via0.3mm"),
            ("C5979", "Package_SO:SOIC-20W_7.5x12.8mm_P1.27mm"),
            ("C146233", "CalClock:Everlight_ALS-PT19-315C"),
            ("C460314", "Package_TO_SOT_SMD:SOT-223-3_TabPin2"),
            ("C165948", "CalClock:USB_C_Receptacle_HRO_TYPE-C-31-M-12_EdgeSilk"),
            ("C7519", "Package_TO_SOT_SMD:SOT-23-6"),
            ("C193402", "Diode_SMD:D_SMF"),
            ("C19224", "Diode_SMD:D_SOD-323_HandSoldering"),
            ("C5246507", "Capacitor_SMD:CP_Elec_6.3x7.7"),
            ("C30734", "Connector_PinSocket_2.54mm:PinSocket_2x08_P2.54mm_Vertical"),
            ("C157996", "Connector_JST:JST_VH_B4PS-VH_1x04_P3.96mm_Horizontal"),
            ("C160390", "Connector_JST:JST_SH_BM04B-SRSS-TB_1x04-1MP_P1.00mm_Vertical"),
            ("C110293", "CalClock:SW_Alps_SKRTLAE010_4Pad"),
            ("C318884", "CalClock:SW_XKB_TS-1187A_4Pad"),
            ("C22461793", "LED_SMD:LED_WS2812B_PLCC4_5.0x5.0mm_P3.2mm"),
            ("C2059691", "Package_TO_SOT_SMD:SOT-23-5"),
        ]
        for lcsc, approved in cases:
            with self.subTest(lcsc=lcsc):
                findings = self.footprint_findings(
                    [symbol("U1", "x", "ANY", lcsc, footprint="Wrong:FP")],
                    {lcsc: "ANY"},
                )
                self.assertEqual(
                    findings,
                    [f"U1: footprint Wrong:FP is not the approved {approved} for {lcsc}"],
                )

    def test_each_numeric_package_has_matching_and_wrong_cases(self):
        cases = [
            ("C4310", "0805", "Resistor_SMD:R_0805_2012Metric_Pad1.20x1.40mm_HandSolder"),
            ("C12891", "1206", "Capacitor_SMD:C_1206_3216Metric_Pad1.33x1.80mm_HandSolder"),
            ("C13585", "1206", "Capacitor_SMD:C_1206_3216Metric_Pad1.33x1.80mm_HandSolder"),
            ("C17414", "0805", "Resistor_SMD:R_0805_2012Metric_Pad1.20x1.40mm_HandSolder"),
            ("C17477", "0805", "Resistor_SMD:R_0805_2012Metric_Pad1.20x1.40mm_HandSolder"),
            ("C17630", "0805", "Resistor_SMD:R_0805_2012Metric_Pad1.20x1.40mm_HandSolder"),
            ("C17713", "0805", "Resistor_SMD:R_0805_2012Metric_Pad1.20x1.40mm_HandSolder"),
            ("C27834", "0805", "Resistor_SMD:R_0805_2012Metric_Pad1.20x1.40mm_HandSolder"),
            ("C28323", "0805", "Capacitor_SMD:C_0805_2012Metric_Pad1.18x1.45mm_HandSolder"),
            ("C49678", "0805", "Capacitor_SMD:C_0805_2012Metric_Pad1.18x1.45mm_HandSolder"),
            ("C84256", "0805", "LED_SMD:LED_0805_2012Metric_Pad1.15x1.40mm_HandSolder"),
            ("C136349", "1206", "Fuse:Fuse_1206_3216Metric_Pad1.42x1.75mm_HandSolder"),
            ("C188070", "1206", "Resistor_SMD:R_1206_3216Metric_Pad1.30x1.75mm_HandSolder"),
            ("C999", "0603", "Resistor_SMD:R_0603_1608Metric_Pad0.98x0.95mm_HandSolder"),
        ]
        for lcsc, package, footprint in cases:
            with self.subTest(lcsc=lcsc):
                raw_package = f"'{package}'" if package == "1206" else package
                parts = {lcsc: "ANY"}
                packages = {lcsc: raw_package}
                findings = self.footprint_findings(
                    [symbol("R1", "x", "ANY", lcsc, footprint=footprint)],
                    parts,
                    packages,
                )
                expected = (
                    ["R1: a 0603 part is smaller than 0805, the smallest size of this project"]
                    if package == "0603"
                    else []
                )
                self.assertEqual(findings, expected)
                wrong = footprint.replace(f"_{package}_", "_9999_")
                findings = self.footprint_findings(
                    [symbol("R1", "x", "ANY", lcsc, footprint=wrong)],
                    parts,
                    packages,
                )
                self.assertEqual(
                    findings,
                    [f"R1: footprint {wrong} is not a {package} package ({lcsc})"],
                )

    def test_numeric_package_needs_underscores_on_both_sides(self):
        cases = [
            ("C1", "0805", "X_0805_Y", []),
            ("C1", "0805", "X_0805Y", ["R1: footprint X_0805Y is not a 0805 package (C1)"]),
            ("C2", "1206", "X_1206_Y", []),
            ("C2", "1206", "X1206_Y", ["R1: footprint X1206_Y is not a 1206 package (C2)"]),
            ("C3", "0603", "X_0603_Y", []),
            ("C3", "0603", "X_0603", ["R1: footprint X_0603 is not a 0603 package (C3)"]),
        ]
        for lcsc, package, footprint, expected in cases:
            with self.subTest(lcsc=lcsc, footprint=footprint):
                findings = self.footprint_findings(
                    [symbol("R1", "x", "ANY", lcsc, footprint=footprint)],
                    {lcsc: "ANY"},
                    {lcsc: package},
                )
                self.assertEqual(findings, expected)

    def test_small_chip_sizes_are_findings(self):
        cases = [
            ("R1", "01005", "Resistor_SMD:R_01005_0402Metric_Pad0.50x0.45mm_HandSolder"),
            ("C1", "01005", "Capacitor_SMD:C_01005_0402Metric_Pad0.50x0.45mm_HandSolder"),
            ("D1", "01005", "LED_SMD:LED_01005_0402Metric_Pad0.50x0.45mm_HandSolder"),
            ("R2", "0201", "Resistor_SMD:R_0201_0603Metric_Pad0.70x0.55mm_HandSolder"),
            ("C2", "0201", "Capacitor_SMD:C_0201_0603Metric_Pad0.70x0.55mm_HandSolder"),
            ("D2", "0201", "LED_SMD:LED_0201_0603Metric_Pad0.70x0.55mm_HandSolder"),
            ("R3", "0402", "Resistor_SMD:R_0402_1005Metric_Pad0.70x0.65mm_HandSolder"),
            ("C3", "0402", "Capacitor_SMD:C_0402_1005Metric_Pad0.70x0.65mm_HandSolder"),
            ("D3", "0402", "LED_SMD:LED_0402_1005Metric_Pad0.70x0.65mm_HandSolder"),
            ("R4", "0603", "Resistor_SMD:R_0603_1608Metric_Pad0.98x0.95mm_HandSolder"),
            ("C4", "0603", "Capacitor_SMD:C_0603_1608Metric_Pad0.98x0.95mm_HandSolder"),
            ("D4", "0603", "LED_SMD:LED_0603_1608Metric_Pad0.98x0.95mm_HandSolder"),
        ]
        for ref, size, footprint in cases:
            with self.subTest(ref=ref, size=size):
                findings = self.footprint_findings(
                    [symbol(ref, "x", "ANY", "C1", footprint=footprint)],
                    {"C1": "ANY"},
                    {"C1": size},
                )
                self.assertEqual(
                    findings,
                    [f"{ref}: a {size} part is smaller than 0805, the smallest size of this project"],
                )

    def test_chip_sizes_0805_1206_and_2512_pass(self):
        cases = [
            ("0805", "Resistor_SMD:R_0805_2012Metric_Pad1.20x1.40mm_HandSolder"),
            ("1206", "Capacitor_SMD:C_1206_3216Metric_Pad1.33x1.80mm_HandSolder"),
            ("2512", "Resistor_SMD:R_2512_6332Metric_Pad3.20x2.80mm_HandSolder"),
        ]
        for size, footprint in cases:
            with self.subTest(size=size):
                findings = self.footprint_findings(
                    [symbol("R1", "x", "ANY", "C1", footprint=footprint)],
                    {"C1": "ANY"},
                    {"C1": size},
                )
                self.assertEqual(findings, [])

    def test_footprint_with_0603_without_metric_passes(self):
        findings = self.footprint_findings(
            [symbol("R1", "x", "ANY", "C1", footprint="Resistor_SMD:R_0603_1608_Pad0.98x0.95mm_HandSolder")],
            {"C1": "ANY"},
            {"C1": "0603"},
        )
        self.assertEqual(findings, [])

    def test_unfitted_small_chip_has_no_finding(self):
        findings = self.footprint_findings(
            [
                symbol(
                    "R1", "x", "ANY", "C1", dnp="yes",
                    footprint="Resistor_SMD:R_0402_1005Metric_Pad0.70x0.65mm_HandSolder",
                ),
            ],
            {"C1": "ANY"},
            {"C1": "0402"},
        )
        self.assertEqual(findings, [])

    def test_non_numeric_package_without_approved_footprint_is_a_finding(self):
        cases = ["SO-20", "SMD", "0805-X"]
        for package in cases:
            with self.subTest(package=package):
                findings = self.footprint_findings(
                    [symbol("U1", "x", "ANY", "C1", footprint="Some:Footprint")],
                    {"C1": "ANY"},
                    {"C1": package},
                )
                self.assertEqual(
                    findings,
                    ["U1: C1 has no approved footprint; check the datasheet and add it to FOOTPRINTS"],
                )

    def test_unknown_lcsc_is_a_finding(self):
        findings = self.footprint_findings(
            [symbol("U1", "x", "ANY", "C99999", footprint="Package_TO_SOT_SMD:SOT-23-6")],
            {},
        )
        self.assertEqual(
            findings,
            ["U1: C99999 has no approved footprint; check the datasheet and add it to FOOTPRINTS"],
        )

    def test_parts_entry_without_package_is_a_finding(self):
        findings = self.footprint_findings(
            [symbol("U1", "x", "ANY", "C1", footprint="Some:Footprint")],
            {"C1": "ANY"},
        )
        self.assertEqual(
            findings,
            ["U1: C1 has no approved footprint; check the datasheet and add it to FOOTPRINTS"],
        )

    def test_symbol_without_lcsc_is_a_finding(self):
        findings = self.footprint_findings(
            [symbol("U1", "x", "ANY", "", footprint="Some:Footprint")],
            {},
        )
        self.assertEqual(
            findings,
            ["U1:  has no approved footprint; check the datasheet and add it to FOOTPRINTS"],
        )

    def test_empty_footprint_property_is_a_finding(self):
        findings = self.footprint_findings(
            [symbol("U4", "x", "74HCT245D,653", "C5979", footprint="")],
            {"C5979": "74HCT245D,653"},
        )
        self.assertEqual(
            findings,
            [
                "U4: footprint  is not the approved Package_SO:SOIC-20W_7.5x12.8mm_P1.27mm for C5979",
            ],
        )

    def test_planted_wrong_footprints_give_their_messages(self):
        cases = [
            (
                symbol(
                    "U4", "x", "74HCT245D,653", "C5979",
                    footprint="Package_SO:SOIC-20W_7.5x15.4mm_P1.27mm",
                ),
                {"C5979": "74HCT245D,653"},
                None,
                "U4: footprint Package_SO:SOIC-20W_7.5x15.4mm_P1.27mm is not the approved "
                "Package_SO:SOIC-20W_7.5x12.8mm_P1.27mm for C5979",
            ),
            (
                symbol(
                    "R12", "330", "0805W8F3300T5E", "C17630",
                    footprint="Resistor_SMD:R_0603_1608Metric_Pad1.00x1.40mm_HandSolder",
                ),
                {"C17630": "0805W8F3300T5E"},
                {"C17630": "0805"},
                [
                    "R12: a 0603 part is smaller than 0805, the smallest size of this project",
                    "R12: footprint Resistor_SMD:R_0603_1608Metric_Pad1.00x1.40mm_HandSolder "
                    "is not a 0805 package (C17630)",
                ],
            ),
            (
                symbol(
                    "U1", "x", "ANY", "C99999",
                    footprint="Package_TO_SOT_SMD:SOT-23-6",
                ),
                {},
                None,
                "U1: C99999 has no approved footprint; check the datasheet and add it to FOOTPRINTS",
            ),
        ]
        for i, (sym, parts, packages, expected) in enumerate(cases):
            with self.subTest(case=i):
                findings = self.footprint_findings([sym], parts, packages)
                self.assertEqual(findings, expected if isinstance(expected, list) else [expected])

    def test_excluded_reference_prefixes_are_ignored(self):
        cases = ["#1", "TP1", "H1"]
        for ref in cases:
            with self.subTest(ref=ref):
                findings = self.footprint_findings(
                    [symbol(ref, "x", "ANY", "C99999", footprint="Wrong:FP")],
                    {},
                )
                self.assertEqual(findings, [])

    def test_dnp_symbol_footprint_is_ignored(self):
        findings = self.footprint_findings(
            [symbol("R20", "10k", "0805W8F1002T5E", "C17414", dnp="yes", footprint="Wrong:FP")],
            {"C17414": "0805W8F1002T5E"},
            {"C17414": "0805"},
        )
        self.assertEqual(findings, [])

    def test_symbol_without_footprint_property_is_ignored(self):
        findings = self.footprint_findings([symbol("U1", "x", "ANY", "C99999")], {})
        self.assertEqual(findings, [])

    def test_footprint_findings_are_sorted_by_reference(self):
        symbols = [
            symbol("U2", "x", "ANY", "C5979", footprint="Wrong:FP"),
            symbol("U1", "x", "ANY", "C5979", footprint="Wrong:FP"),
        ]
        findings = self.footprint_findings(symbols, {"C5979": "ANY"})
        self.assertEqual([f.split(":")[0] for f in findings], ["U1", "U2"])

    def test_find_does_not_check_footprint(self):
        symbols = [symbol("U4", "x", "74HCT245D,653", "C5979", footprint="Wrong:FP")]
        checked, findings = self.check(symbols, {"C5979": "74HCT245D,653"})
        self.assertEqual((checked, findings), (1, []))

    def test_report_fails_on_wrong_footprint(self):
        self.write(
            [
                symbol(
                    "U4", "x", "74HCT245D,653", "C5979",
                    footprint="Package_SO:SOIC-20W_7.5x15.4mm_P1.27mm",
                ),
            ],
            {"C5979": "74HCT245D,653"},
        )
        failed, text = value_check.report(self.root)
        self.assertTrue(failed)
        self.assertEqual(
            text.splitlines(),
            [
                "VALUES: 1 parts, 1 wrong",
                "  U4: footprint Package_SO:SOIC-20W_7.5x15.4mm_P1.27mm is not the approved "
                "Package_SO:SOIC-20W_7.5x12.8mm_P1.27mm for C5979",
            ],
        )


if __name__ == "__main__":
    unittest.main()
