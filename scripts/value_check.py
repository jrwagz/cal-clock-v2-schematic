#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# ///
"""Check schematic part values against their part numbers and LCSC names.

Usage:
  uv run scripts/value_check.py

Reads the schematic sheets in the repository root and cost/parts.yaml. Prints
one line per wrong or unreadable value, and one line per fitted part whose
LCSC number or MPN does not match cost/parts.yaml. Exits 1 if there is a
finding. Needs no KiCad or extra packages.
"""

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
UNIT = {
    "m": Decimal("0.001"), "": Decimal(1), "pF": Decimal(1), "k": Decimal(1000), "nF": Decimal(1000),
    "M": Decimal(1_000_000), "uF": Decimal(1_000_000),
}  # fmt: skip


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


def format_value(kind, number):
    units = (("M", 1_000_000), ("k", 1000)) if kind == "R" else (("uF", 1_000_000), ("nF", 1000))
    for suffix, scale in units:
        if number >= scale:
            return format((number / scale).normalize(), "f") + suffix
    return format(number.normalize(), "f") + ("" if kind == "R" else "pF")


def find(root):
    """(parts checked, sorted findings) for the sheets and cost/parts.yaml under root."""
    parts_yaml = (Path(root) / "cost" / "parts.yaml").read_text()
    lcsc_names = dict(re.findall(r"^  (C\d+):\n    mpn: (.+)$", parts_yaml, re.M))
    checked, findings = 0, []
    for sheet in sorted(Path(root).glob("*.kicad_sch")):
        for symbol in kids(sexpr(sheet.read_text()), "symbol"):
            p = props(symbol)
            ref = p.get("Reference", "")
            if not ref or ref.startswith(("#", "TP")):
                continue
            checked += 1
            value, mpn, lcsc = p.get("Value", ""), p.get("MPN", ""), p.get("LCSC", "")
            if re.fullmatch(r"[RC]\d+", ref):
                kind = ref[0]
                by_value, by_mpn = parse_value(kind, value), parse_mpn(kind, mpn)
                if by_value is None:
                    findings.append(f"{ref}: cannot read Value {value!r}")
                if by_mpn is None:
                    findings.append(f"{ref}: cannot read MPN {mpn!r}; add its pattern to scripts/value_check.py")
                if by_value is not None and by_mpn is not None and by_value != by_mpn:
                    findings.append(f"{ref}: the schematic says {value}, but {mpn} is {format_value(kind, by_mpn)}")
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


def report(root):
    """(failed, text) in the same shape as the other checks in check.py."""
    checked, findings = find(root)
    lines = [f"VALUES: {checked} parts, {len(findings)} wrong"]
    lines += [f"  {f}" for f in findings]
    return bool(findings), "\n".join(lines)


def main():
    failed, text = report(ROOT)
    print(text)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
