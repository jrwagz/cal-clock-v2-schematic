# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Unit tests for bom_watch.py that need no network or KiCad."""

import contextlib
import copy
import datetime
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import bom_watch  # noqa: E402

RAW_PART = {
    "componentCode": "C2",
    "componentModelEn": "M",
    "componentSpecificationEn": "0805",
    "componentLibraryType": "base",
    "preferredComponentFlag": False,
    "stockCount": 100,
    "leastPatchNumber": 20,
    "lossNumber": 10,
    "componentProductType": 0,
    "noBuyReason": None,
    "componentPrices": [
        {"startNumber": 50, "productPrice": 0.02},
        {"startNumber": 1, "productPrice": 0.03},
    ],
}
RAW_SHOP = {
    "stockNumber": 500,
    "minBuyNumber": 100,
    "split": 100,
    "weight": 0.02,
    "productCycle": "normal",
    "productPriceList": [{"ladder": 100, "usdPrice": 0.03}],
}


class BomWatchTests(unittest.TestCase):
    def test_wanted_fitted_and_substitutes(self):
        bom = {"R1": "C2", "R2": "C10", "U1": "C1"}
        requirements = {
            "lines": [
                {"part": "C2", "substitutes": [{"part": "C100"}, {"part": "C1"}]},
                {"part": "C3"},
                {"part": "C10", "substitutes": []},
            ]
        }
        self.assertEqual(bom_watch.wanted(bom, requirements), ["C1", "C2", "C10", "C100"])
        self.assertEqual(bom_watch.wanted(bom, None), ["C1", "C2", "C10"])
        self.assertEqual(bom_watch.wanted(bom, {"lines": [{"part": "C2"}]}), ["C1", "C2", "C10"])

    def test_row(self):
        got = bom_watch.row(datetime.date(2026, 12, 25), "C2", RAW_PART, RAW_SHOP)
        self.assertEqual(
            got,
            {
                "date": "2026-12-25",
                "part": "C2",
                "mpn": "M",
                "jlc_stock": 100,
                "lcsc_stock": 500,
                "class": "Basic",
                "cycle": "normal",
                "no_buy": None,
                "prices": {"1": 0.03, "50": 0.02},
            },
        )
        part = copy.deepcopy(RAW_PART)
        part["noBuyReason"] = "do not buy"
        part["preferredComponentFlag"] = True
        got = bom_watch.row("2026-12-25", "C2", part, RAW_SHOP)
        self.assertEqual(got["class"], "Preferred Extended")
        self.assertEqual(got["no_buy"], "do not buy")

    def test_row_error(self):
        self.assertEqual(
            bom_watch.row(datetime.date(2026, 12, 25), "C2", None, None, error="boom"),
            {"date": "2026-12-25", "part": "C2", "error": "boom"},
        )
        self.assertEqual(
            bom_watch.row(datetime.date(2026, 12, 25), "C2", RuntimeError("offline"), None),
            {"date": "2026-12-25", "part": "C2", "error": "offline"},
        )

    def test_merge(self):
        old = [
            {"date": "2026-12-24", "part": "C10", "mpn": "old"},
            {"date": "2026-12-25", "part": "C2", "mpn": "good"},
            {"date": "2026-12-25", "part": "C10", "error": "old error"},
            {"date": "2026-12-24", "part": "C2", "mpn": "older"},
        ]
        new = [
            {"date": "2026-12-25", "part": "C2", "error": "new error"},
            {"date": "2026-12-25", "part": "C10", "mpn": "fixed"},
            {"date": "2026-12-25", "part": "C1", "mpn": "new"},
            {"date": "2026-12-24", "part": "C2", "mpn": "updated"},
        ]
        got = bom_watch.merge(old, new)
        self.assertEqual(
            [(r["date"], r["part"]) for r in got],
            [
                ("2026-12-24", "C2"),
                ("2026-12-24", "C10"),
                ("2026-12-25", "C1"),
                ("2026-12-25", "C2"),
                ("2026-12-25", "C10"),
            ],
        )
        by_key = {(r["date"], r["part"]): r for r in got}
        self.assertEqual(by_key[("2026-12-25", "C2")]["mpn"], "good")
        self.assertEqual(by_key[("2026-12-25", "C10")]["mpn"], "fixed")
        self.assertEqual(by_key[("2026-12-24", "C2")]["mpn"], "updated")

    def test_read_and_write_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested" / "history.jsonl"
            self.assertEqual(bom_watch.read_history(path), [])
            rows = [
                {"date": "2026-12-24", "part": "C1", "mpn": "A"},
                {"date": "2026-12-25", "part": "C2", "error": "boom"},
            ]
            bom_watch.write_history(path, rows)
            self.assertEqual(bom_watch.read_history(path), rows)
            self.assertEqual(json.loads(path.read_text().splitlines()[0]), rows[0])
            self.assertEqual(sorted(p.name for p in path.parent.iterdir()), ["history.jsonl"])
            bom_watch.write_history(path, rows[:1])
            self.assertEqual(bom_watch.read_history(path), rows[:1])

    def test_one_part_fails(self):
        def fake(lcsc):
            if lcsc == "C1":
                raise SystemExit("JLCPCB lists no price for C1")
            return RAW_PART, RAW_SHOP

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.jsonl"
            out = io.StringIO()
            with patch.object(bom_watch.cr, "fetch_raw", side_effect=fake), contextlib.redirect_stdout(out):
                code = bom_watch.main(["--history", str(path), "--parts", "C1", "C2"])
            self.assertEqual(code, 0)
            self.assertEqual(out.getvalue().strip(), "Read 1 parts, 1 failed: C1")
            rows = bom_watch.read_history(path)
            self.assertEqual([r["part"] for r in rows], ["C1", "C2"])
            self.assertEqual(rows[0]["error"], "JLCPCB lists no price for C1")
            self.assertEqual(rows[1]["mpn"], "M")

    def test_all_parts_fail(self):
        def fake(lcsc):
            raise RuntimeError(f"offline {lcsc}")

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.jsonl"
            out = io.StringIO()
            with patch.object(bom_watch.cr, "fetch_raw", side_effect=fake), contextlib.redirect_stdout(out):
                code = bom_watch.main(["--history", str(path), "--parts", "C1", "C2"])
            self.assertEqual(code, 1)
            self.assertEqual(out.getvalue().strip(), "Read 0 parts, 2 failed: C1, C2")
            rows = bom_watch.read_history(path)
            self.assertEqual([r["part"] for r in rows], ["C1", "C2"])
            self.assertTrue(all("error" in r for r in rows))


if __name__ == "__main__":
    unittest.main()
