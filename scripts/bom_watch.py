#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml==6.0.3"]
# ///
"""Record today's stock and price of every part we fit or could fit.

Usage:
  uv run scripts/bom_watch.py --history FILE [--parts C1 C2 ...]

Reads BOM.md and, when it exists, cost/requirements.yaml. Each part is read once
from JLCPCB and LCSC, and added to FILE as one JSON object per line. --parts
limits the run to the named LCSC numbers. Exits 1 only if every part failed.
"""

import argparse
import datetime
import json
import os
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

import cost_report as cr
from fab_outputs import bom_md

REQUIREMENTS = cr.ROOT / "cost" / "requirements.yaml"


def part_key(code):
    return int(code[1:])


def wanted(bom, requirements):
    """Sorted LCSC numbers of the fitted parts and all their substitutes."""
    codes = set(bom.values())
    for line in (requirements or {}).get("lines") or []:
        for sub in line.get("substitutes") or []:
            codes.add(sub["part"] if isinstance(sub, dict) else sub)
    return sorted(codes, key=part_key)


def row(day, lcsc, part, shop, error=None):
    """One history row from raw JLCPCB and LCSC replies, or an error row."""
    date = day.isoformat() if hasattr(day, "isoformat") else str(day)
    if error is None and (isinstance(part, BaseException) or (isinstance(part, str) and shop is None)):
        error, part = str(part), None
    if error is None and (not part or not shop):
        error = f"no price for {lcsc}"
    if error is not None:
        return {"date": date, "part": lcsc, "error": str(error)}
    kind = "Preferred Extended" if part["preferredComponentFlag"] else cr.CLASSES[part["componentLibraryType"]]
    return {
        "date": date,
        "part": lcsc,
        "mpn": part["componentModelEn"],
        "jlc_stock": part["stockCount"],
        "lcsc_stock": shop["stockNumber"],
        "class": kind,
        "cycle": shop.get("productCycle"),
        "no_buy": part.get("noBuyReason"),
        "prices": {
            str(p["startNumber"]): p["productPrice"]
            for p in sorted(part["componentPrices"], key=lambda p: p["startNumber"])
        },
    }


def merge(old_rows, new_rows):
    """All rows, new ones replacing the same date and part, unless a new error would hide a good row."""
    rows = {(r["date"], r["part"]): r for r in old_rows}
    for r in new_rows:
        key = (r["date"], r["part"])
        old = rows.get(key)
        if old is not None and "error" not in old and "error" in r:
            continue
        rows[key] = r
    return sorted(rows.values(), key=lambda r: (r["date"], part_key(r["part"])))


def read_history(path):
    path = Path(path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_history(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise


def read_part(day, lcsc):
    try:
        part, shop = cr.fetch_raw(lcsc)
        if not part or not part.get("componentPrices"):
            raise SystemExit(f"JLCPCB lists no price for {lcsc}")
        return row(day, lcsc, part, shop)
    except (Exception, SystemExit) as e:
        return row(day, lcsc, None, None, error=str(e))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--history", required=True, help="JSON lines history file to add today's reading to")
    ap.add_argument("--parts", nargs="+", help="only read these LCSC numbers")
    args = ap.parse_args(argv)
    if args.parts:
        numbers = sorted(set(args.parts), key=part_key)
    else:
        requirements = yaml.safe_load(REQUIREMENTS.read_text()) if REQUIREMENTS.exists() else None
        numbers = wanted(bom_md(), requirements)
    day = datetime.date.today()
    with ThreadPoolExecutor(2) as pool:  # few at a time: the site answers 429 to too many
        new_rows = list(pool.map(lambda c: read_part(day, c), numbers))
    history = Path(args.history)
    write_history(history, merge(read_history(history), new_rows))
    failed = [r["part"] for r in new_rows if "error" in r]
    print(f"Read {len(new_rows) - len(failed)} parts, {len(failed)} failed" + (f": {', '.join(failed)}" if failed else ""))
    return 1 if numbers and len(failed) == len(numbers) else 0


if __name__ == "__main__":
    sys.exit(main())
