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

    def test_row_cycle(self):
        shop = copy.deepcopy(RAW_SHOP)
        shop["productCycle"] = "nrnd"
        self.assertEqual(bom_watch.row(datetime.date(2026, 12, 25), "C2", RAW_PART, shop)["cycle"], "nrnd")
        shop = copy.deepcopy(RAW_SHOP)
        del shop["productCycle"]
        self.assertIsNone(bom_watch.row(datetime.date(2026, 12, 25), "C2", RAW_PART, shop)["cycle"])

    def test_row_error(self):
        self.assertEqual(
            bom_watch.row(datetime.date(2026, 12, 25), "C2", None, None, error="boom"),
            {"date": "2026-12-25", "part": "C2", "error": "boom"},
        )
        self.assertEqual(
            bom_watch.row(datetime.date(2026, 12, 25), "C2", RuntimeError("offline"), None),
            {"date": "2026-12-25", "part": "C2", "error": "offline"},
        )

    def test_row_without_lcsc_shop(self):
        expected = {
            "date": "2026-12-25",
            "part": "C2",
            "mpn": "M",
            "jlc_stock": 100,
            "lcsc_stock": None,
            "class": "Basic",
            "cycle": None,
            "no_buy": None,
            "prices": {"1": 0.03, "50": 0.02},
        }
        self.assertEqual(bom_watch.row("2026-12-25", "C2", RAW_PART, None), expected)
        self.assertEqual(bom_watch.row("2026-12-25", "C2", RAW_PART, {}), expected)

    def test_row_without_part(self):
        self.assertEqual(
            bom_watch.row("2026-12-25", "C2", None, RAW_SHOP),
            {"date": "2026-12-25", "part": "C2", "error": "no price for C2"},
        )

    def test_read_part_without_lcsc_shop(self):
        part = dict(RAW_PART, stockCount=0)
        with patch.object(bom_watch.cr, "fetch_raw", return_value=(part, None)):
            got = bom_watch.read_part("2026-12-28", "C2")
        self.assertNotIn("error", got)
        self.assertEqual(got["jlc_stock"], 0)
        self.assertIsNone(got["lcsc_stock"])
        self.assertIsNone(got["cycle"])

    def test_state_out_when_lcsc_shop_missing(self):
        yesterday = {
            "date": "2026-12-27",
            "part": "C2",
            "mpn": "M",
            "jlc_stock": 1000,
            "lcsc_stock": 1000,
            "class": "Basic",
            "cycle": "normal",
            "no_buy": None,
            "prices": {"1": 0.03, "50": 0.02},
        }
        part = dict(RAW_PART, stockCount=0)
        with patch.object(bom_watch.cr, "fetch_raw", return_value=(part, None)):
            today = bom_watch.read_part("2026-12-28", "C2")
        watch = {"low_cover": 10, "low_stock": 0, "lead_days": 60}
        rows = [yesterday, today]
        self.assertEqual(
            bom_watch.assess(rows, 50, watch, "2026-12-28", False),
            {"state": "out", "stock": 0, "days_left": None},
        )
        self.assertEqual(
            bom_watch.assess(rows, 50, watch, "2026-12-28", True),
            {"state": "unknown", "stock": None, "days_left": None},
        )

    def test_main_part_without_lcsc_shop(self):
        part = dict(RAW_PART, stockCount=0)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.jsonl"
            out = io.StringIO()
            with patch.object(bom_watch.cr, "fetch_raw", return_value=(part, None)), \
                    contextlib.redirect_stdout(out):
                code = bom_watch.main(["--history", str(path), "--parts", "C2"])
            self.assertEqual(code, 0)
            self.assertEqual(out.getvalue().strip(), "Read 1 parts, 0 failed")
            rows = bom_watch.read_history(path)
            self.assertEqual(len(rows), 1)
            self.assertNotIn("error", rows[0])
            self.assertEqual(rows[0]["jlc_stock"], 0)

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

    def test_merge_error_replaces_error(self):
        old = [{"date": "2026-12-25", "part": "C2", "error": "old error"}]
        new = [{"date": "2026-12-25", "part": "C2", "error": "new error"}]
        self.assertEqual(
            bom_watch.merge(old, new),
            [{"date": "2026-12-25", "part": "C2", "error": "new error"}],
        )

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

    def test_main_keeps_existing_rows(self):
        earlier = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
        today = datetime.date.today().isoformat()

        def fake(lcsc):
            return RAW_PART, RAW_SHOP

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.jsonl"
            old_rows = [
                {"date": earlier, "part": "C2", "mpn": "yesterday"},
                {"date": today, "part": "C3", "mpn": "other"},
            ]
            bom_watch.write_history(path, old_rows)
            with patch.object(bom_watch.cr, "fetch_raw", side_effect=fake), contextlib.redirect_stdout(io.StringIO()):
                code = bom_watch.main(["--history", str(path), "--parts", "C2"])
            self.assertEqual(code, 0)
            rows = bom_watch.read_history(path)
            by_key = {(r["date"], r["part"]): r for r in rows}
            self.assertEqual(
                [(r["date"], r["part"]) for r in rows],
                [(earlier, "C2"), (today, "C2"), (today, "C3")],
            )
            self.assertEqual(by_key[(earlier, "C2")]["mpn"], "yesterday")
            self.assertEqual(by_key[(today, "C2")]["mpn"], "M")
            self.assertEqual(by_key[(today, "C3")]["mpn"], "other")

    def test_main_without_parts_reads_fitted_and_substitutes(self):
        calls = []

        def fake(lcsc):
            calls.append(lcsc)
            return RAW_PART, RAW_SHOP

        with tempfile.TemporaryDirectory() as tmp:
            requirements = Path(tmp) / "requirements.yaml"
            requirements.write_text(
                "lines:\n"
                "  - id: bulk-cap\n"
                "    refs: [C2]\n"
                "    part: C2\n"
                "    substitutes:\n"
                "      - {part: C4, mpn: X, change: none, checked: datasheet, misses: [], note: Y}\n"
            )
            history = Path(tmp) / "history.jsonl"
            with patch.object(bom_watch.cr, "fetch_raw", side_effect=fake), \
                    patch.object(bom_watch, "bom_md", return_value={"R1": "C2", "R2": "C1"}), \
                    patch.object(bom_watch, "REQUIREMENTS", requirements), \
                    contextlib.redirect_stdout(io.StringIO()):
                code = bom_watch.main(["--history", str(history)])
            self.assertEqual(code, 0)
            self.assertEqual(sorted(calls, key=bom_watch.part_key), ["C1", "C2", "C4"])
            self.assertEqual([r["part"] for r in bom_watch.read_history(history)], ["C1", "C2", "C4"])

            calls.clear()
            missing = Path(tmp) / "missing.yaml"
            history = Path(tmp) / "history2.jsonl"
            with patch.object(bom_watch.cr, "fetch_raw", side_effect=fake), \
                    patch.object(bom_watch, "bom_md", return_value={"R1": "C2", "R2": "C1"}), \
                    patch.object(bom_watch, "REQUIREMENTS", missing), \
                    contextlib.redirect_stdout(io.StringIO()):
                code = bom_watch.main(["--history", str(history)])
            self.assertEqual(code, 0)
            self.assertEqual(sorted(calls, key=bom_watch.part_key), ["C1", "C2"])
            self.assertEqual([r["part"] for r in bom_watch.read_history(history)], ["C1", "C2"])

    def test_main_parts_read_once(self):
        calls = []

        def fake(lcsc):
            calls.append(lcsc)
            return RAW_PART, RAW_SHOP

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.jsonl"
            with patch.object(bom_watch.cr, "fetch_raw", side_effect=fake), contextlib.redirect_stdout(io.StringIO()):
                code = bom_watch.main(["--history", str(path), "--parts", "C10", "C2", "C2"])
            self.assertEqual(code, 0)
            self.assertEqual(len(calls), 2)
            self.assertEqual(sorted(calls, key=bom_watch.part_key), ["C2", "C10"])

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

    # --- Watch rules --------------------------------------------------------

    def test_need_and_unfitted_line(self):
        bom = {"D2": "C2843785", "C2": "C5246507"}
        line = {"id": "leds", "refs": ["D2", "D3"], "part": "C2843785"}
        self.assertEqual(bom_watch.need(line, bom, 50), 50)
        requirements = {
            "build": {"boards": 50},
            "watch": {"low_cover": 10, "low_stock": 2000, "lead_days": 60},
            "lines": [
                {"id": "leds", "refs": ["D2"], "part": "C2843785"},
                {"id": "absent", "refs": ["R99"], "part": "C1"},
            ],
        }
        got = bom_watch.line_data([], requirements, bom, requirements["watch"], "2026-12-25")
        self.assertEqual([l["id"] for l in got], ["leds"])
        self.assertEqual(got[0]["need"], 50)

    def test_line_data_need_and_fitted_refs(self):
        bom = {"D2": "C2843785", "D3": "C2843785"}
        requirements = {
            "build": {"boards": 50},
            "watch": {"low_cover": 10, "low_stock": 2000, "lead_days": 60},
            "lines": [{"id": "leds", "refs": ["D2", "D3", "D4"], "part": "C2843785"}],
        }
        got = bom_watch.line_data([], requirements, bom, requirements["watch"], "2026-12-25")
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["need"], 100)
        self.assertEqual(got[0]["refs"], ["D2", "D3"])

    def test_line_data_approved_substitute_is_backup(self):
        today = datetime.date(2026, 12, 25)
        watch = {"low_cover": 1, "low_stock": 0, "lead_days": 60}
        bom = {"C2": "C2"}
        rows = [self._reading("2026-12-25", "C2", 0), self._reading("2026-12-25", "C9", 1000)]
        for extra, expected in (({"approved": "owner"}, "medium"), ({}, "high")):
            with self.subTest(expected=expected):
                sub = {"part": "C9", "change": "value", "checked": "datasheet", **extra}
                requirements = {
                    "build": {"boards": 1},
                    "watch": watch,
                    "lines": [{"id": "L", "refs": ["C2"], "part": "C2", "substitutes": [sub]}],
                }
                got = bom_watch.line_data(rows, requirements, bom, watch, today)
                self.assertEqual(got[0]["risk"], expected)

    def test_state_freshness_gaps(self):
        today = datetime.date(2026, 12, 25)
        watch = {"low_cover": 10, "low_stock": 0, "lead_days": 60}
        make = lambda day: [{"date": day, "part": "C2", "jlc_stock": 1000, "lcsc_stock": 1000,
                             "cycle": "normal", "no_buy": None, "prices": {"1": 1.0}}]  # fmt: skip
        for day, expected in (("2026-12-23", "good"), ("2026-12-22", "unknown"), ("2026-12-21", "unknown")):
            with self.subTest(day=day):
                self.assertEqual(bom_watch.state(make(day), 10, watch, today, False), expected)
        self.assertEqual(bom_watch.state([], 10, watch, today, False), "unknown")
        self.assertEqual(bom_watch.state(make("2026-12-25") + [{"date": "2026-12-25", "part": "C2", "error": "x"}],
                                          10, watch, today, False), "good")
        self.assertEqual(bom_watch.state(make("2026-12-26"), 10, watch, today, False), "unknown")

    def test_state_unknown_when_applicable_stock_missing(self):
        today = datetime.date(2026, 12, 25)
        watch = {"low_cover": 10, "low_stock": 0, "lead_days": 60}
        rows = [{"date": "2026-12-25", "part": "C2", "jlc_stock": None, "lcsc_stock": 1000,
                 "cycle": "normal", "no_buy": None, "prices": {"1": 1.0}}]  # fmt: skip
        got = bom_watch.assess(rows, 10, watch, today, False)
        self.assertEqual(got, {"state": "unknown", "stock": None, "days_left": None})
        rows[0]["jlc_stock"], rows[0]["lcsc_stock"] = 1000, None
        got = bom_watch.assess(rows, 10, watch, today, True)
        self.assertEqual(got, {"state": "unknown", "stock": None, "days_left": None})
        self.assertEqual(bom_watch.assess(rows, 10, watch, today, False)["state"], "good")

    def test_state_thresholds_and_order(self):
        today = datetime.date(2026, 12, 25)

        def row(stock, cycle="normal", no_buy=None, lcsc=None):
            return [{"date": "2026-12-25", "part": "C2", "jlc_stock": stock,
                     "lcsc_stock": stock if lcsc is None else lcsc, "cycle": cycle,
                     "no_buy": no_buy, "prices": {"1": 1.0}}]  # fmt: skip

        watch = {"low_cover": 1, "low_stock": 0, "lead_days": 60}
        self.assertEqual(bom_watch.state(row(50), 50, watch, today, False), "good")
        self.assertEqual(bom_watch.state(row(49), 50, watch, today, False), "out")
        watch = {"low_cover": 10, "low_stock": 0, "lead_days": 60}
        self.assertEqual(bom_watch.state(row(100), 10, watch, today, False), "good")
        self.assertEqual(bom_watch.state(row(99), 10, watch, today, False), "low")
        watch = {"low_cover": 1, "low_stock": 100, "lead_days": 60}
        self.assertEqual(bom_watch.state(row(100), 10, watch, today, False), "good")
        self.assertEqual(bom_watch.state(row(99), 10, watch, today, False), "low")
        watch = {"low_cover": 1, "low_stock": 0, "lead_days": 60}
        self.assertEqual(bom_watch.state(row(1000, cycle=None), 10, watch, today, False), "good")
        self.assertEqual(bom_watch.state(row(1000, cycle="nrnd"), 10, watch, today, False), "ending")
        self.assertEqual(bom_watch.state(row(1000, no_buy="do not buy"), 10, watch, today, False), "ending")
        watch = {"low_cover": 1, "low_stock": 1000, "lead_days": 60}
        self.assertEqual(bom_watch.state(row(50, cycle="nrnd"), 10, watch, today, False), "ending")
        self.assertEqual(bom_watch.state(row(5, cycle="nrnd"), 10, watch, today, False), "out")

    def test_state_falling_limits(self):
        today = datetime.date(2026, 12, 25)
        watch = {"low_cover": 1, "low_stock": 0, "lead_days": 60}

        def readings(*pairs):
            return [{"date": d, "part": "C2", "jlc_stock": s, "lcsc_stock": s,
                     "cycle": "normal", "no_buy": None, "prices": {"1": 1.0}} for d, s in pairs]  # fmt: skip

        two = readings(("2026-12-15", 100), ("2026-12-25", 50))
        self.assertEqual(bom_watch.state(two, 10, watch, today, False), "good")
        self.assertIsNone(bom_watch.assess(two, 10, watch, today, False)["days_left"])
        six = readings(("2026-12-19", 100), ("2026-12-22", 80), ("2026-12-25", 60))
        self.assertEqual(bom_watch.state(six, 10, watch, today, False), "good")
        seven = readings(("2026-12-18", 100), ("2026-12-21", 80), ("2026-12-25", 60))
        got = bom_watch.assess(seven, 10, watch, today, False)
        self.assertEqual(got["state"], "falling")
        self.assertAlmostEqual(got["days_left"], 50 / (40 / 7))
        restock = readings(("2026-12-18", 100), ("2026-12-21", 50), ("2026-12-24", 200), ("2026-12-25", 190))
        got = bom_watch.assess(restock, 10, watch, today, False)
        self.assertEqual(got["state"], "falling")
        self.assertAlmostEqual(got["days_left"], 180 / (60 / 7))

    def test_state_window_30_days(self):
        today = datetime.date(2026, 12, 25)
        watch = {"low_cover": 1, "low_stock": 0, "lead_days": 60}

        def readings(*pairs):
            return [{"date": d, "part": "C2", "jlc_stock": s, "lcsc_stock": s,
                     "cycle": "normal", "no_buy": None, "prices": {"1": 1.0}} for d, s in pairs]  # fmt: skip

        old_drop = readings(("2026-11-24", 100000), ("2026-12-10", 1000), ("2026-12-20", 1000), ("2026-12-25", 1000))
        got = bom_watch.assess(old_drop, 10, watch, today, False)
        self.assertEqual(got["state"], "good")
        self.assertIsNone(got["days_left"])
        exact = readings(("2026-11-25", 100000), ("2026-12-10", 1000), ("2026-12-25", 1000))
        self.assertEqual(bom_watch.assess(exact, 10, watch, today, False)["state"], "falling")

    def test_state_days_left_limit_is_strict(self):
        today = datetime.date(2026, 12, 25)
        watch = {"low_cover": 1, "low_stock": 0, "lead_days": 60}
        rows = [
            {"date": d, "part": "C2", "jlc_stock": s, "lcsc_stock": s,
             "cycle": "normal", "no_buy": None, "prices": {"1": 1.0}}
            for d, s in (("2026-12-15", 750), ("2026-12-20", 700), ("2026-12-25", 650))
        ]  # fmt: skip
        got = bom_watch.assess(rows, 50, watch, today, False)
        self.assertAlmostEqual(got["days_left"], 60.0)
        self.assertEqual(got["state"], "good")

    def test_state_by_hand(self):
        today = datetime.date(2026, 12, 25)
        watch = {"low_cover": 1, "low_stock": 0, "lead_days": 60}
        rows = [{"date": "2026-12-25", "part": "C30734", "jlc_stock": 0, "lcsc_stock": 1000,
                 "cycle": "normal", "no_buy": None, "prices": {"1": 1.0}}]  # fmt: skip
        self.assertEqual(bom_watch.state(rows, 10, watch, today, False), "out")
        self.assertEqual(bom_watch.state(rows, 10, watch, today, True), "good")
        rows[0]["jlc_stock"], rows[0]["lcsc_stock"] = 1000, 0
        self.assertEqual(bom_watch.state(rows, 10, watch, today, False), "good")
        self.assertEqual(bom_watch.state(rows, 10, watch, today, True), "out")

    def test_by_hand_needs_all_references(self):
        today = datetime.date(2026, 12, 25)
        watch = {"low_cover": 1, "low_stock": 0, "lead_days": 60}
        bom = {"J4": "C30734", "C2": "C30734"}
        rows = [{"date": "2026-12-25", "part": "C30734", "jlc_stock": 0, "lcsc_stock": 1000,
                 "cycle": "normal", "no_buy": None, "prices": {"1": 1.0}}]  # fmt: skip
        requirements = {
            "build": {"boards": 1},
            "watch": watch,
            "lines": [{"id": "mixed", "refs": ["J4", "C2"], "part": "C30734"}],
        }
        got = bom_watch.line_data(rows, requirements, bom, watch, today)
        self.assertEqual(got[0]["state"], "out")
        self.assertEqual(got[0]["stock"], 0)
        requirements["lines"].append({"id": "hand", "refs": ["J4"], "part": "C30734"})
        got = bom_watch.line_data(rows, requirements, bom, watch, today)
        self.assertEqual(got[1]["state"], "good")
        self.assertEqual(got[1]["stock"], 1000)

    def test_risk(self):
        def sub(state="good", change="none", checked="datasheet", **extra):
            return {"part": "C9", "state": state, "change": change, "checked": checked, **extra}

        self.assertEqual(bom_watch.risk("out", [sub()]), "medium")
        self.assertEqual(bom_watch.risk("out", [sub(checked="fitted before")]), "medium")
        self.assertEqual(bom_watch.risk("out", [sub(checked="listing")]), "high")
        self.assertEqual(bom_watch.risk("out", [sub(change="value")]), "high")
        self.assertEqual(bom_watch.risk("out", [sub(state="low")]), "high")
        self.assertEqual(bom_watch.risk("out", []), "high")
        self.assertEqual(bom_watch.risk("good", [sub()]), "low")
        self.assertEqual(bom_watch.risk("good", []), "medium")
        self.assertEqual(bom_watch.risk("good", [sub(checked="listing")]), "medium")
        self.assertEqual(bom_watch.risk("out", [sub(change="value", approved="owner")]), "medium")
        self.assertEqual(bom_watch.risk("good", [sub(change="value", approved="owner")]), "low")
        self.assertEqual(
            bom_watch.risk("out", [sub(change="value", approved="owner", checked="listing")]), "high"
        )
        self.assertEqual(bom_watch.risk("out", [sub(change="value", approved="owner", state="low")]), "high")
        self.assertEqual(bom_watch.risk("out", [sub(change="value", approved="")]), "high")

    def _reading(self, day, part, stock, price=1.0, lcsc=None):
        return {"date": day, "part": part, "mpn": part + "X", "jlc_stock": stock,
                "lcsc_stock": stock if lcsc is None else lcsc, "class": "Extended",
                "cycle": "normal", "no_buy": None, "prices": {"1": price}}  # fmt: skip

    def test_news_state_and_risk_changed(self):
        watch = {"low_cover": 1, "low_stock": 0, "lead_days": 60}
        requirements = {
            "build": {"boards": 1},
            "watch": watch,
            "lines": [{"id": "L", "refs": ["C2"], "part": "C2",
                       "substitutes": [{"part": "C9", "change": "none", "checked": "datasheet"}]}],
        }  # fmt: skip
        bom = {"C2": "C2"}
        rows = [
            self._reading("2026-12-24", "C2", 1000), self._reading("2026-12-24", "C9", 1000, 0.5),
            self._reading("2026-12-25", "C2", 0), self._reading("2026-12-25", "C9", 1000, 0.5),
        ]  # fmt: skip
        got = bom_watch.news(rows, requirements, bom, watch, "2026-12-24", "2026-12-25")
        self.assertEqual(len(got), 1)
        self.assertIn("risk low -> medium", got[0])
        self.assertIn("state good -> out", got[0])

    def test_news_stock_halves_exactly(self):
        watch = {"low_cover": 1, "low_stock": 0, "lead_days": 60}
        requirements = {"build": {"boards": 1}, "watch": watch,
                        "lines": [{"id": "L", "refs": ["C2"], "part": "C2"}]}  # fmt: skip
        bom = {"C2": "C2"}
        for new_stock, expected in ((500, 1), (501, 0)):
            with self.subTest(new_stock=new_stock):
                rows = [self._reading("2026-12-24", "C2", 1000), self._reading("2026-12-25", "C2", new_stock)]
                got = bom_watch.news(rows, requirements, bom, watch, "2026-12-24", "2026-12-25")
                self.assertEqual(len(got), expected)
                if expected:
                    self.assertIn("stock 1000 -> 500", got[0])

    def test_news_price_moves_20_percent(self):
        watch = {"low_cover": 1, "low_stock": 0, "lead_days": 60}
        requirements = {"build": {"boards": 10}, "watch": watch,
                        "lines": [{"id": "L", "refs": ["C2"], "part": "C2"}]}  # fmt: skip
        bom = {"C2": "C2"}
        for new_price, expected in ((1.2, 1), (1.199, 0)):
            with self.subTest(new_price=new_price):
                rows = [self._reading("2026-12-24", "C2", 1000, 1.0),
                        self._reading("2026-12-25", "C2", 1000, new_price)]  # fmt: skip
                got = bom_watch.news(rows, requirements, bom, watch, "2026-12-24", "2026-12-25")
                self.assertEqual(len(got), expected)
                if expected:
                    self.assertIn("price at 10", got[0])

    def test_news_price_falls_20_percent(self):
        watch = {"low_cover": 1, "low_stock": 0, "lead_days": 60}
        requirements = {"build": {"boards": 10}, "watch": watch,
                        "lines": [{"id": "L", "refs": ["C2"], "part": "C2"}]}  # fmt: skip
        bom = {"C2": "C2"}
        for new_price, expected in ((0.8, 1), (0.801, 0)):
            with self.subTest(new_price=new_price):
                rows = [self._reading("2026-12-24", "C2", 1000, 1.0),
                        self._reading("2026-12-25", "C2", 1000, new_price)]  # fmt: skip
                got = bom_watch.news(rows, requirements, bom, watch, "2026-12-24", "2026-12-25")
                self.assertEqual(len(got), expected)
                if expected:
                    self.assertIn("price at 10", got[0])

    def test_news_prices_at_need_step(self):
        watch = {"low_cover": 1, "low_stock": 0, "lead_days": 60}
        requirements = {"build": {"boards": 10}, "watch": watch,
                        "lines": [{"id": "L", "refs": ["C2"], "part": "C2"}]}  # fmt: skip
        bom = {"C2": "C2"}

        def row(day, prices):
            reading = self._reading(day, "C2", 1000)
            reading["prices"] = dict(prices)
            return reading

        # The "10" step rises by 20 % while the "1" step stays put.
        rows = [row("2026-12-24", {"1": 0.5, "10": 1.0}),
                row("2026-12-25", {"1": 0.5, "10": 1.2})]  # fmt: skip
        got = bom_watch.news(rows, requirements, bom, watch, "2026-12-24", "2026-12-25")
        self.assertEqual(len(got), 1)
        self.assertIn("price at 10", got[0])
        self.assertIn("$1 -> $1.2", got[0])

        # Only the "1" step rises by 20 %, which is not the price at need.
        rows = [row("2026-12-24", {"1": 0.5, "10": 1.0}),
                row("2026-12-25", {"1": 0.6, "10": 1.0})]  # fmt: skip
        got = bom_watch.news(rows, requirements, bom, watch, "2026-12-24", "2026-12-25")
        self.assertEqual(got, [])

    def test_news_risk_change_without_fitted_state_change(self):
        watch = {"low_cover": 1, "low_stock": 0, "lead_days": 60}
        requirements = {
            "build": {"boards": 1},
            "watch": watch,
            "lines": [{"id": "L", "refs": ["C2"], "part": "C2",
                       "substitutes": [{"part": "C9", "change": "none", "checked": "datasheet"}]}],
        }  # fmt: skip
        bom = {"C2": "C2"}
        rows = [
            self._reading("2026-12-24", "C2", 1000), self._reading("2026-12-24", "C9", 1000),
            self._reading("2026-12-25", "C2", 1000), self._reading("2026-12-25", "C9", 0),
        ]  # fmt: skip
        got = bom_watch.news(rows, requirements, bom, watch, "2026-12-24", "2026-12-25")
        self.assertEqual(len(got), 1)
        self.assertIn("risk low -> medium", got[0])
        self.assertNotIn("state", got[0])

    def test_news_ignores_unknown_other_substitutes_for_risk(self):
        watch = {"low_cover": 1, "low_stock": 0, "lead_days": 60}
        requirements = {
            "build": {"boards": 1},
            "watch": watch,
            "lines": [{"id": "L", "refs": ["C2"], "part": "C2",
                       "substitutes": [
                           {"part": "C9", "change": "none", "checked": "datasheet"},
                           {"part": "C10", "change": "value", "checked": "datasheet"},
                           {"part": "C11", "change": "none", "checked": "listing"},
                       ]}],
        }  # fmt: skip
        bom = {"C2": "C2"}
        rows = [
            self._reading("2026-12-24", "C2", 1000), self._reading("2026-12-24", "C9", 1000),
            self._reading("2026-12-25", "C2", 1000), self._reading("2026-12-25", "C9", 0),
        ]  # fmt: skip
        got = bom_watch.news(rows, requirements, bom, watch, "2026-12-24", "2026-12-25")
        self.assertEqual(len(got), 1)
        self.assertIn("risk low -> medium", got[0])
        self.assertNotIn("state", got[0])

    def test_news_skips_risk_when_fitted_part_unknown(self):
        watch = {"low_cover": 1, "low_stock": 0, "lead_days": 60}
        requirements = {"build": {"boards": 1}, "watch": watch,
                        "lines": [{"id": "L", "refs": ["C2"], "part": "C2"}]}  # fmt: skip
        bom = {"C2": "C2"}
        cases = [
            ("older", [self._reading("2026-12-25", "C2", 1000)],
             "2026-12-24", "2026-12-25", "state unknown -> good"),  # fmt: skip
            ("newer", [self._reading("2026-12-22", "C2", 1000)],
             "2026-12-22", "2026-12-25", "state good -> unknown"),  # fmt: skip
        ]
        for name, rows, older, newer, state_text in cases:
            with self.subTest(name):
                got = bom_watch.news(rows, requirements, bom, watch, older, newer)
                self.assertEqual(len(got), 1)
                self.assertIn(state_text, got[0])
                self.assertNotIn("risk", got[0])

    def test_news_skips_risk_when_substitute_unknown(self):
        watch = {"low_cover": 1, "low_stock": 0, "lead_days": 60}
        requirements = {
            "build": {"boards": 1},
            "watch": watch,
            "lines": [{"id": "L", "refs": ["C2"], "part": "C2",
                       "substitutes": [{"part": "C9", "change": "none", "checked": "datasheet"}]}],
        }  # fmt: skip
        bom = {"C2": "C2"}
        cases = [
            (
                "older",
                [self._reading("2026-12-22", "C2", 0),
                 self._reading("2026-12-25", "C2", 1000), self._reading("2026-12-25", "C9", 1000)],
                "state out -> good",
            ),
            (
                "newer",
                [self._reading("2026-12-22", "C2", 200), self._reading("2026-12-22", "C9", 1000),
                 self._reading("2026-12-25", "C2", 100)],
                "stock 200 -> 100",
            ),
        ]
        for name, rows, other_text in cases:
            with self.subTest(name):
                got = bom_watch.news(rows, requirements, bom, watch, "2026-12-22", "2026-12-25")
                self.assertEqual(len(got), 1)
                self.assertIn(other_text, got[0])
                self.assertNotIn("risk", got[0])

    def test_news_ignores_unknown_approved_backup(self):
        watch = {"low_cover": 1, "low_stock": 0, "lead_days": 60}
        requirements = {
            "build": {"boards": 1},
            "watch": watch,
            "lines": [{"id": "L", "refs": ["C2"], "part": "C2",
                       "substitutes": [
                           {"part": "C9", "change": "value", "checked": "datasheet",
                            "approved": "owner, Dec 25, 2026"},
                       ]}],
        }  # fmt: skip
        bom = {"C2": "C2"}
        rows = [
            self._reading("2026-12-22", "C2", 0), self._reading("2026-12-22", "C9", 1000),
            self._reading("2026-12-25", "C2", 0),
        ]  # fmt: skip
        got = bom_watch.news(rows, requirements, bom, watch, "2026-12-24", "2026-12-25")
        self.assertFalse(any("risk" in item for item in got), got)

    def test_news_reports_risk_change_with_good_unapproved_substitute(self):
        watch = {"low_cover": 1, "low_stock": 0, "lead_days": 60}
        requirements = {
            "build": {"boards": 1},
            "watch": watch,
            "lines": [{"id": "L", "refs": ["C2"], "part": "C2",
                       "substitutes": [
                           {"part": "C9", "change": "value", "checked": "datasheet"},
                           {"part": "C10", "change": "none", "checked": "datasheet"},
                       ]}],
        }  # fmt: skip
        bom = {"C2": "C2"}
        rows = [
            self._reading("2026-12-22", "C2", 1000), self._reading("2026-12-22", "C9", 1000),
            self._reading("2026-12-22", "C10", 1000), self._reading("2026-12-25", "C2", 0),
            self._reading("2026-12-25", "C10", 1000),
        ]  # fmt: skip
        got = bom_watch.news(rows, requirements, bom, watch, "2026-12-24", "2026-12-25")
        self.assertEqual(len(got), 1)
        self.assertIn("risk low -> medium", got[0])
        self.assertIn("state good -> out", got[0])

    def test_savings_and_duty(self):
        today = datetime.date(2026, 12, 25)
        watch = {"low_cover": 1, "low_stock": 0, "lead_days": 60}
        requirements = {
            "build": {"boards": 10},
            "watch": watch,
            "lines": [
                {"id": "L1", "refs": ["C2", "C3"], "part": "C2",
                 "substitutes": [
                     {"part": "C4", "change": "value", "checked": "datasheet"},
                     {"part": "C5", "change": "none", "checked": "listing"},
                     {"part": "C6", "change": "none", "checked": "datasheet"},
                     {"part": "C9", "change": "none", "checked": "datasheet"},
                 ]},
                {"id": "L2", "refs": ["C7"], "part": "C7",
                 "substitutes": [{"part": "C8", "change": "none", "checked": "fitted before"}]},
            ],
        }
        bom = {"C2": "C2", "C3": "C2", "C7": "C7"}
        rows = [
            self._reading("2026-12-25", "C2", 1000, 1.0),
            self._reading("2026-12-25", "C4", 1000, 0.5),
            self._reading("2026-12-25", "C5", 1000, 0.4),
            self._reading("2026-12-25", "C6", 1000, 0.6),
            self._reading("2026-12-25", "C7", 1000, 1.0),
            self._reading("2026-12-25", "C8", 1000, 0.3),
        ]
        lines = bom_watch.line_data(rows, requirements, bom, watch, today, set())
        got = bom_watch.savings(rows, lines, today, 0.35)
        self.assertEqual([s["substitute"] for s in got], ["C5", "C4", "C6", "C8"])
        # Sorted by saving: 0.6, 0.5, 0.4, 0.7 x references x 1.35.
        self.assertAlmostEqual(got[0]["saving"], 0.6 * 2 * 1.35)
        self.assertAlmostEqual(got[1]["saving"], 0.5 * 2 * 1.35)
        self.assertAlmostEqual(got[2]["saving"], 0.4 * 2 * 1.35)
        self.assertAlmostEqual(got[3]["saving"], 0.7 * 1 * 1.35)
        self.assertEqual(got[0]["change"], "none")
        self.assertEqual(got[0]["checked"], "listing")
        self.assertEqual(got[1]["change"], "value")
        self.assertEqual(got[1]["checked"], "datasheet")
        # Threshold exactly $0.01 with no duty; $0.0099 is left out.
        req = {"build": {"boards": 1}, "watch": watch,
               "lines": [{"id": "L", "refs": ["C2"], "part": "C2",
                          "substitutes": [{"part": "C4", "change": "none", "checked": "datasheet"},
                                          {"part": "C5", "change": "none", "checked": "datasheet"}]}]}  # fmt: skip
        rows = [self._reading("2026-12-25", "C2", 1000, 1.0), self._reading("2026-12-25", "C4", 1000, 0.99),
                self._reading("2026-12-25", "C5", 1000, 0.9901)]  # fmt: skip
        lines = bom_watch.line_data(rows, req, {"C2": "C2"}, watch, today, set())
        got = bom_watch.savings(rows, lines, today, 0.0)
        self.assertEqual([s["substitute"] for s in got], ["C4"])
        self.assertAlmostEqual(got[0]["saving"], 0.01)

    def test_savings_skips_unavailable_substitutes(self):
        today = datetime.date(2026, 12, 25)
        watch = {"low_cover": 1, "low_stock": 100, "lead_days": 60}
        requirements = {
            "build": {"boards": 1},
            "watch": watch,
            "lines": [{"id": "L", "refs": ["C2"], "part": "C2",
                       "substitutes": [
                           {"part": "C4", "change": "none", "checked": "datasheet"},
                           {"part": "C5", "change": "none", "checked": "datasheet"},
                       ]}],
        }  # fmt: skip
        bom = {"C2": "C2"}
        rows = [
            self._reading("2026-12-25", "C2", 1000, 1.0),
            self._reading("2026-12-25", "C4", 50, 0.1),
            self._reading("2026-12-25", "C5", 0, 0.1),
        ]
        lines = bom_watch.line_data(rows, requirements, bom, watch, today, set())
        self.assertEqual([s["state"] for s in lines[0]["substitutes"]], ["low", "out"])
        self.assertEqual(bom_watch.savings(rows, lines, today, 0.35), [])

    def test_savings_threshold_after_duty(self):
        today = datetime.date(2026, 12, 25)
        watch = {"low_cover": 1, "low_stock": 0, "lead_days": 60}
        requirements = {
            "build": {"boards": 1},
            "watch": watch,
            "lines": [{"id": "L", "refs": ["C2"], "part": "C2",
                       "substitutes": [{"part": "C4", "change": "none", "checked": "datasheet"}]}],
        }  # fmt: skip
        bom = {"C2": "C2"}
        rows = [self._reading("2026-12-25", "C2", 1000, 1.0),
                self._reading("2026-12-25", "C4", 1000, 0.992)]  # fmt: skip
        lines = bom_watch.line_data(rows, requirements, bom, watch, today, set())
        got = bom_watch.savings(rows, lines, today, 0.35)
        self.assertEqual(len(got), 1)
        self.assertAlmostEqual(got[0]["saving"], 0.008 * 1.35)

    def test_savings_prices_at_need(self):
        today = datetime.date(2026, 12, 25)
        watch = {"low_cover": 1, "low_stock": 0, "lead_days": 60}
        requirements = {
            "build": {"boards": 100},
            "watch": watch,
            "lines": [{"id": "L", "refs": ["C2"], "part": "C2",
                       "substitutes": [{"part": "C4", "change": "none", "checked": "datasheet"}]}],
        }  # fmt: skip
        bom = {"C2": "C2"}
        fitted = self._reading("2026-12-25", "C2", 1000)
        fitted["prices"] = {"1": 0.10, "100": 0.05}
        sub = self._reading("2026-12-25", "C4", 1000)
        sub["prices"] = {"1": 0.04, "100": 0.03}
        rows = [fitted, sub]
        lines = bom_watch.line_data(rows, requirements, bom, watch, today, set())
        self.assertEqual(lines[0]["need"], 100)
        got = bom_watch.savings(rows, lines, today, 0.0)
        self.assertEqual(len(got), 1)
        self.assertAlmostEqual(got[0]["saving"], 0.02)

    def test_best_substitute_order(self):
        subs = [
            {"part": "C1", "state": "low", "change": "none", "stock": 999},
            {"part": "C2", "state": "good", "change": "value", "stock": 500},
            {"part": "C3", "state": "good", "change": "none", "stock": 10},
            {"part": "C4", "state": "good", "change": "none", "stock": 20},
        ]
        self.assertEqual(bom_watch.best_substitute(subs)["part"], "C4")
        self.assertIsNone(bom_watch.best_substitute([]))

    def test_cli_report_no_fetch(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            history = tmp / "history.jsonl"
            rows = [
                self._reading("2026-12-24", "C2843785", 128805, 0.04),
                self._reading("2026-12-24", "C22461793", 900000, 0.02),
                self._reading("2026-12-24", "C5246507", 792, 0.04),
                self._reading("2026-12-25", "C2843785", 0, 0.04),
                self._reading("2026-12-25", "C22461793", 882938, 0.02),
                self._reading("2026-12-25", "C5246507", 792, 0.04),
            ]
            bom_watch.write_history(history, rows)
            before = history.read_text()
            requirements = tmp / "requirements.yaml"
            requirements.write_text(
                "build: {boards: 50}\n"
                "watch: {low_cover: 10, low_stock: 2000, lead_days: 60}\n"
                "lines:\n"
                "- {id: rgb-led, refs: [D2], part: C2843785, substitutes: "
                "[{part: C22461793, mpn: Y, change: none, checked: datasheet, misses: [], note: Z}]}\n"
                "- {id: bulk-cap, refs: [C2], part: C5246507}\n"
            )
            out = tmp / "bw"
            with patch.object(bom_watch, "bom_md", return_value={"D2": "C2843785", "C2": "C5246507"}), \
                    patch.object(bom_watch.cr, "fetch_raw", side_effect=AssertionError("network")):  # fmt: skip
                code = bom_watch.main(["--history", str(history), "--requirements", str(requirements),
                                       "--no-fetch", "--today", "2026-12-25", "--report", str(out)])  # fmt: skip
            self.assertEqual(code, 0)
            self.assertEqual(history.read_text(), before)
            data = json.loads((out / "report.json").read_text())
            self.assertEqual(data["today"], "2026-12-25")
            self.assertEqual(data["since"], "2026-12-24")
            self.assertEqual(data["risk"], {"high": 1, "medium": 1, "low": 0})
            by_id = {l["id"]: l for l in data["lines"]}
            for key in ("risk", "state", "stock", "need", "days_left", "substitutes"):
                self.assertIn(key, by_id["rgb-led"])
                self.assertIn(key, by_id["bulk-cap"])
            self.assertEqual(by_id["rgb-led"]["state"], "out")
            self.assertEqual(by_id["rgb-led"]["risk"], "medium")
            self.assertEqual(by_id["bulk-cap"]["state"], "low")
            self.assertEqual(by_id["bulk-cap"]["risk"], "high")
            self.assertEqual(data["savings"][0]["substitute"], "C22461793")
            md = (out / "report.md").read_text()
            for text in ("D2", "C2", "C22461793", "$0.03", "What changed since 2026-12-24"):
                self.assertIn(text, md)

    def test_default_since_newest_good_day_before_today(self):
        rows = [
            {"date": "2026-12-20", "part": "C2", "jlc_stock": 1000},
            {"date": "2026-12-23", "part": "C2", "jlc_stock": 1000},
            {"date": "2026-12-24", "part": "C2", "error": "boom"},
            {"date": "2026-12-25", "part": "C2", "jlc_stock": 1000},
        ]
        self.assertEqual(bom_watch.default_since(rows, "2026-12-25"), datetime.date(2026, 12, 23))
        self.assertIsNone(bom_watch.default_since([], "2026-12-25"))

    def test_cli_since_uses_named_day(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            history = tmp / "history.jsonl"
            bom_watch.write_history(history, [
                self._reading("2026-12-23", "C2", 1000),
                self._reading("2026-12-24", "C2", 0),
                self._reading("2026-12-25", "C2", 0),
            ])
            requirements = tmp / "requirements.yaml"
            requirements.write_text(
                "build: {boards: 1}\n"
                "watch: {low_cover: 1, low_stock: 0, lead_days: 60}\n"
                "lines:\n"
                "- {id: L, refs: [C2], part: C2}\n"
            )
            out = tmp / "out"
            with patch.object(bom_watch, "bom_md", return_value={"C2": "C2"}):
                code = bom_watch.main(["--history", str(history), "--requirements", str(requirements),
                                       "--no-fetch", "--today", "2026-12-25", "--since", "2026-12-23",
                                       "--report", str(out)])  # fmt: skip
            self.assertEqual(code, 0)
            data = json.loads((out / "report.json").read_text())
            self.assertEqual(data["since"], "2026-12-23")
            self.assertEqual(len(data["news"]), 1)
            self.assertIn("state good -> out", data["news"][0])

    def test_render_markdown_tables(self):
        def line(lid, refs, part, risk, state, stock):
            return {"id": lid, "refs": refs, "part": part, "state": state, "stock": stock,
                    "need": 10, "days_left": None, "risk": risk, "substitutes": []}  # fmt: skip

        def data(lines):
            risk = {k: sum(1 for l in lines if l["risk"] == k) for k in ("high", "medium", "low")}
            return {"today": "2026-12-25", "boards": 10, "risk": risk, "since": None,
                    "news": [], "lines": lines, "savings": []}  # fmt: skip

        unknown_sub = line("V", ["V1"], "C4", "high", "unknown", None)
        unknown_sub["substitutes"] = [{"part": "C9", "change": "none", "checked": "datasheet",
                                       "state": "good", "stock": 100}]  # fmt: skip
        md = bom_watch.render_markdown(data([
            line("H", ["H1", "H2"], "C1", "high", "low", 100),
            line("M", ["M1"], "C2", "medium", "low", 50),
            line("U", ["U1"], "C3", "high", "unknown", None),
            unknown_sub,
        ]))
        rows = {r.split("|")[1].strip(): [c.strip() for c in r.strip("|").split("|")]
                for r in md.splitlines() if r.startswith("| ")}  # fmt: skip
        self.assertEqual(rows["H1, H2"][3], "100")
        self.assertEqual(rows["H1, H2"][4], "50")
        self.assertEqual(rows["U1"][3], "-")
        self.assertEqual(rows["U1"][4], "-")
        self.assertEqual(rows["V1"][4], "-")
        self.assertLess(md.index("| H1, H2 |"), md.index("| M1 |"))
        self.assertEqual(md.strip().splitlines()[-1], "Low risk: none.")

    def test_render_markdown_swap_options(self):
        def sub(part, change, state, stock, days_left, misses, **extra):
            return {"part": part, "mpn": "T" + part, "change": change, "checked": "datasheet",
                    "misses": misses, "state": state, "stock": stock, "days_left": days_left, **extra}  # fmt: skip

        def line(lid, refs, part, risk, substitutes):
            return {"id": lid, "refs": refs, "part": part, "state": "out", "stock": 0,
                    "need": 10, "days_left": None, "risk": risk, "substitutes": substitutes}  # fmt: skip

        missing = {"part": "C10", "change": None, "state": "unknown", "stock": None,
                   "days_left": None, "misses": []}  # fmt: skip
        lines = [
            line("module", ["U3"], "C1", "high", [
                sub("C7", "firmware", "good", 9, None, ["PSRAM", "Antenna"]),
                sub("C8", "none", "good", 8, 12.9, []),
                sub("C11", "none", "low", 10, 0.0, []),
                missing,
            ]),
            line("j5", ["J5"], "C2", "high", []),
            line("other", ["R1"], "C3", "medium", [sub("C9", "none", "good", 9, None, [])]),
            line("low", ["C4"], "C4", "low", []),
        ]
        risk = {k: sum(1 for l in lines if l["risk"] == k) for k in ("high", "medium", "low")}
        data = {"today": "2026-12-30", "boards": 20, "risk": risk, "since": None,
                "news": [], "savings": [], "lines": lines}  # fmt: skip
        md = bom_watch.render_markdown(data)
        self.assertIn("## Swap options", md)
        a = md.index("## Swap options")
        self.assertLess(a, md.index("## Savings"))
        section = md[a:md.index("## Savings")]
        self.assertIn("### U3 (module), fitted C1", section)
        self.assertNotIn("J5", section)
        self.assertNotIn("C9", section)
        self.assertIn("| C8 | TC8 | none | - | good | 8 | 12 |", section)
        self.assertIn("| C7 | TC7 | firmware | PSRAM, Antenna | good | 9 | - |", section)
        self.assertIn("| C11 | TC11 | none | - | low | 10 | 0 |", section)
        self.assertIn("| C10 | - | - | - | unknown | - | - |", section)
        self.assertLess(section.index("| C8 |"), section.index("| C7 |"))
        self.assertLess(section.index("| C7 |"), section.index("| C10 |"))
        self.assertEqual(md.strip().splitlines()[-1], "Low risk: C4 (low).")

    def test_render_markdown_no_swap_options_section(self):
        def line(lid, risk, substitutes):
            return {"id": lid, "refs": [lid], "part": "C1", "state": "low", "stock": 10,
                    "need": 10, "days_left": None, "risk": risk, "substitutes": substitutes}  # fmt: skip

        lines = [
            line("M", "medium", [{"part": "C9", "mpn": "T9", "change": "none", "state": "good",
                                  "stock": 10, "days_left": None, "misses": []}]),
            line("H", "high", []),
            line("L", "low", []),
        ]
        risk = {k: sum(1 for l in lines if l["risk"] == k) for k in ("high", "medium", "low")}
        data = {"today": "2026-12-30", "boards": 20, "risk": risk, "since": None,
                "news": [], "savings": [], "lines": lines}  # fmt: skip
        md = bom_watch.render_markdown(data)
        self.assertNotIn("## Swap options", md)
        self.assertEqual(md.strip().splitlines()[-1], "Low risk: L (L).")

    def test_render_markdown_low_line(self):
        line = {"id": "L", "refs": ["C2"], "part": "C5", "state": "good", "stock": 100,
                "need": 10, "days_left": None, "risk": "low", "substitutes": []}  # fmt: skip
        data = {"today": "2026-12-25", "boards": 10, "risk": {"high": 0, "medium": 0, "low": 1},
                "since": None, "news": [], "lines": [line], "savings": []}  # fmt: skip
        md = bom_watch.render_markdown(data)
        self.assertEqual(md.strip().splitlines()[-1], "Low risk: C2 (L).")

    def test_cli_report_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            history = tmp / "history.jsonl"
            with self.assertRaises(SystemExit) as cm:
                bom_watch.main(["--history", str(history), "--today", "2026-12-25"])
            self.assertIn("--no-fetch", str(cm.exception))
            with self.assertRaises(SystemExit) as cm:
                bom_watch.main(["--history", str(history), "--requirements", str(tmp / "missing.yaml"),
                                "--no-fetch", "--report", str(tmp / "out")])  # fmt: skip
            self.assertIn("requirements", str(cm.exception))

    def test_cli_requirements_for_fetch_and_report(self):
        calls = []

        def fake(lcsc):
            calls.append(lcsc)
            return RAW_PART, RAW_SHOP

        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            requirements = tmp / "requirements.yaml"
            requirements.write_text(
                "build: {boards: 50}\n"
                "watch: {low_cover: 10, low_stock: 2000, lead_days: 60}\n"
                "lines:\n"
                "- {id: bulk-cap, refs: [C2], part: C2, substitutes: "
                "[{part: C4, mpn: X, change: none, checked: datasheet, misses: [], note: Y}]}\n"
            )
            history = tmp / "history.jsonl"
            out = tmp / "out"
            with patch.object(bom_watch.cr, "fetch_raw", side_effect=fake), \
                    patch.object(bom_watch, "bom_md", return_value={"R1": "C2"}), \
                    contextlib.redirect_stdout(io.StringIO()):  # fmt: skip
                code = bom_watch.main(["--history", str(history), "--requirements", str(requirements),
                                       "--report", str(out)])  # fmt: skip
            self.assertEqual(code, 0)
            self.assertEqual(sorted(calls, key=bom_watch.part_key), ["C2", "C4"])
            self.assertTrue((out / "report.md").exists() and (out / "report.json").exists())


if __name__ == "__main__":
    unittest.main()
