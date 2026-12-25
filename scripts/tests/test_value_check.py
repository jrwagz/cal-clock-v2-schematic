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


def symbol(ref, value="", mpn="", lcsc="", dnp="no"):
    return (
        "(symbol\n"
        f'  (property "Reference" "{ref}")\n'
        f'  (property "Value" "{value}")\n'
        f'  (property "MPN" "{mpn}")\n'
        f'  (property "LCSC" "{lcsc}")\n'
        f"  (dnp {dnp})\n"
        ")"
    )


class ValueCheckTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "cost").mkdir()

    def check(self, symbols, parts=PARTS):
        sheet = "(kicad_sch\n" + "\n".join(symbols) + "\n)\n"
        (self.root / "test.kicad_sch").write_text(sheet)
        rows = ["parts:"] + [f"  {lcsc}:\n    mpn: {mpn}" for lcsc, mpn in parts.items()]
        (self.root / "cost" / "parts.yaml").write_text("\n".join(rows) + "\n")
        return value_check.find(self.root)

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


if __name__ == "__main__":
    unittest.main()
