#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# ///
"""Check schematic part values, dielectrics and chip sizes against their part numbers and LCSC names.

Usage:
  uv run scripts/value_check.py

Reads the schematic sheets in the repository root and cost/parts.yaml. Prints
one line per wrong, unreadable or empty value, capacitor with a Y5V or unknown
dielectric, fitted chip smaller than 0805, and fitted part whose LCSC number,
MPN or footprint does not match cost/parts.yaml. Exits 1 if there is a finding.
Needs no KiCad or extra packages.
"""

import json
import re
import sys
from decimal import Decimal
from pathlib import Path

from sexpr import kids, props, sexpr

ROOT = Path(__file__).resolve().parent.parent
RES_MPN = re.compile(r"0805W8F(\d{4})T5E")
SHUNT_MPN = re.compile(r"RLM12FTCMR(\d{3})")  # R010 is 0.010 ohm
CAP_MPNS = (
    re.compile(r"CC\d{4}[A-Za-z0-9]+?BB(\d{3})"),
    re.compile(r"CL\d{2}[A-Za-z](\d{3})[A-Za-z]{7}"),
    re.compile(r"HV0J(\d{3})M[A-Za-z0-9]+"),
)
VALUE_C = re.compile(r"(\d+(?:\.\d+)?)(pF|nF|uF)(?: .+)?")
VALUE_R = re.compile(r"(\d+(?:\.\d+)?)([mkM]?)")
SMALL_CHIPS = ("01005", "0201", "0402", "0603")
SMALL_CHIP_FP = re.compile(r"_(" + "|".join(SMALL_CHIPS) + r")_\d+Metric")
YAGEO_DIELECTRIC = re.compile(r"CC\d{4}[A-Za-z]{2}(X7R|X5R|NPO|Y5V)")
SAMSUNG_DIELECTRIC = re.compile(r"CL\d{2}([ABCF])")
SAMSUNG_CLASSES = {"A": "X5R", "B": "X7R", "C": "C0G", "F": "Y5V"}
UNIT = {
    "m": Decimal("0.001"), "": Decimal(1), "pF": Decimal(1), "k": Decimal(1000), "nF": Decimal(1000),
    "M": Decimal(1_000_000), "uF": Decimal(1_000_000),
}  # fmt: skip
FOOTPRINTS = {
    "C2913204": "CalClock:ESP32-S3-WROOM-1_Via0.3mm",
    "C5979": "Package_SO:SOIC-20W_7.5x12.8mm_P1.27mm",
    "C1850416": "CalClock:Vishay_VEML7700-TT_TopView",
    "C460314": "Package_TO_SOT_SMD:SOT-223-3_TabPin2",
    "C165948": "CalClock:USB_C_Receptacle_HRO_TYPE-C-31-M-12_EdgeSilk",
    "C7519": "Package_TO_SOT_SMD:SOT-23-6",
    "C193402": "Diode_SMD:D_SMF",
    "C5246507": "Capacitor_SMD:CP_Elec_6.3x7.7",
    "C30734": "Connector_PinSocket_2.54mm:PinSocket_2x08_P2.54mm_Vertical",
    "C157996": "Connector_JST:JST_VH_B4PS-VH_1x04_P3.96mm_Horizontal",
    "C160390": "Connector_JST:JST_SH_BM04B-SRSS-TB_1x04-1MP_P1.00mm_Vertical",
    "C110293": "CalClock:SW_Alps_SKRTLAE010_4Pad",
    "C318884": "CalClock:SW_XKB_TS-1187A_4Pad",
    "C22461793": "LED_SMD:LED_WS2812B_PLCC4_5.0x5.0mm_P3.2mm",
    "C19224": "Diode_SMD:D_SOD-323_HandSoldering",
    "C49246948": "CalClock:Buzzer_SMD8530-16",
    "C189624": "CalClock:LGA-12_2x2mm_P0.5mm_Narrow",
    "C2150": "Package_TO_SOT_SMD:SOT-23_Handsoldering",
    "C81598": "Diode_SMD:D_SOD-123",
    "C2059691": "Package_TO_SOT_SMD:SOT-23-5",
}


def parse_value(kind, text):
    """Value in ohms or picofarads, or None if it does not follow the rules."""
    if kind == "R":
        m = VALUE_R.fullmatch(text)
        return Decimal(m[1]) * UNIT[m[2]] if m else None
    m = VALUE_C.fullmatch(text)
    return Decimal(m[1]) * UNIT[m[2]] if m else None


def parse_mpn(kind, mpn):
    """Part number to ohms or picofarads, or None if its pattern is unknown."""
    if kind == "R":
        if m := SHUNT_MPN.fullmatch(mpn):
            return Decimal(m[1]) / 1000
        m = RES_MPN.fullmatch(mpn)
        if not m:
            return None
        d = m[1]
        return Decimal(int(d[:3])) * Decimal(10) ** int(d[3])
    for pattern in CAP_MPNS:
        m = pattern.fullmatch(mpn)
        if m:
            d = m[1]
            return Decimal(int(d[:2])) * Decimal(10) ** int(d[2])
    return None


def dielectric(mpn):
    """Capacitor dielectric class, or None if the part number is not known."""
    if mpn.startswith("HV0J"):
        return "polymer"
    if m := YAGEO_DIELECTRIC.match(mpn):
        return "C0G" if m[1] == "NPO" else m[1]
    if m := SAMSUNG_DIELECTRIC.match(mpn):
        return SAMSUNG_CLASSES[m[1]]
    return None


def format_value(kind, number):
    units = (("M", 1_000_000), ("k", 1000)) if kind == "R" else (("uF", 1_000_000), ("nF", 1000))
    for suffix, scale in units:
        if number >= scale:
            return format((number / scale).normalize(), "f") + suffix
    return format(number.normalize(), "f") + ("" if kind == "R" else "pF")


def find(root):
    """(parts checked, sorted findings) for the sheets and cost/parts.yaml under root."""
    parts_yaml = (Path(root) / "cost" / "parts.yaml").read_text()
    lcsc_names = {c: json.loads(n) if n.startswith('"') else n for c, n in re.findall(r"^  (C\d+):\n    mpn: (.+)$", parts_yaml, re.M)}  # YAML escapes a name outside ASCII as JSON does
    checked, findings = 0, []
    for sheet in sorted(Path(root).glob("*.kicad_sch")):
        for symbol in kids(sexpr(sheet.read_text()), "symbol"):
            p = props(symbol)
            ref = p.get("Reference", "")
            if not ref or ref.startswith(("#", "TP")):
                continue
            checked += 1
            value, mpn, lcsc = p.get("Value", ""), p.get("MPN", ""), p.get("LCSC", "")
            if not value.strip() and not re.fullmatch(r"H\d+", ref):
                findings.append(f"{ref}: Value is empty")
            if re.fullmatch(r"[RC]\d+", ref):
                kind = ref[0]
                by_value, by_mpn = parse_value(kind, value), parse_mpn(kind, mpn)
                if by_value is None and value.strip():
                    findings.append(f"{ref}: cannot read Value {value!r}")
                if by_mpn is None:
                    findings.append(f"{ref}: cannot read MPN {mpn!r}; add its pattern to scripts/value_check.py")
                if by_value is not None and by_mpn is not None and by_value != by_mpn:
                    findings.append(f"{ref}: the schematic says {value}, but {mpn} is {format_value(kind, by_mpn)}")
                if kind == "C" and by_mpn is not None:
                    cls = dielectric(mpn)
                    if cls == "Y5V":
                        findings.append(f"{ref}: {mpn} is Y5V; use X7R, X5R or C0G")
                    elif cls is None:
                        findings.append(
                            f"{ref}: cannot read the dielectric of {mpn}; "
                            "add it to dielectric() in scripts/value_check.py"
                        )
            dnp = kids(symbol, "dnp")
            if dnp and dnp[0][1] == "no":
                known = lcsc_names.get(lcsc)
                if known is None:
                    findings.append(f"{ref}: LCSC {lcsc!r} is not in cost/parts.yaml")
                name = mpn.removesuffix(" (candidate)")
                if not name:
                    findings.append(f"{ref}: MPN is empty")
                elif known is not None and not known.startswith(name):
                    findings.append(f"{ref}: JLCPCB calls {lcsc} {known}, which does not start with {name}")
    return checked, sorted(findings)


def footprint_findings(root):
    """Sorted findings for fitted symbols whose footprint does not match their LCSC part."""
    parts_yaml = (Path(root) / "cost" / "parts.yaml").read_text()
    packages, current = {}, None
    for line in parts_yaml.splitlines():
        if m := re.fullmatch(r"  (C\d+):", line):
            current = m[1]
        elif current and (m := re.fullmatch(r"    package: (.+)", line)):
            packages[current] = m[1].strip().strip("'\"")
    findings = []
    for sheet in sorted(Path(root).glob("*.kicad_sch")):
        for symbol in kids(sexpr(sheet.read_text()), "symbol"):
            p = props(symbol)
            ref = p.get("Reference", "")
            if not ref or ref.startswith(("#", "TP", "H")):
                continue
            dnp = kids(symbol, "dnp")
            if not (dnp and dnp[0][1] == "no") or "Footprint" not in p:
                continue
            fp, lcsc = p["Footprint"], p.get("LCSC", "")
            if lcsc in FOOTPRINTS:
                approved = FOOTPRINTS[lcsc]
                if fp != approved:
                    findings.append(f"{ref}: footprint {fp} is not the approved {approved} for {lcsc}")
            elif (package := packages.get(lcsc, "")).isdigit():
                if f"_{package}_" not in fp:
                    findings.append(f"{ref}: footprint {fp} is not a {package} package ({lcsc})")
            else:
                findings.append(f"{ref}: {lcsc} has no approved footprint; check the datasheet and add it to FOOTPRINTS")
            if m := SMALL_CHIP_FP.search(fp):
                findings.append(f"{ref}: a {m[1]} part is smaller than 0805, the smallest size of this project")
    return sorted(findings)


def report(root):
    """(failed, text) in the same shape as the other checks in check.py."""
    checked, findings = find(root)
    findings = sorted(findings + footprint_findings(root))
    lines = [f"VALUES: {checked} parts, {len(findings)} wrong"]
    lines += [f"  {f}" for f in findings]
    return bool(findings), "\n".join(lines)


def main():
    failed, text = report(ROOT)
    print(text)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
