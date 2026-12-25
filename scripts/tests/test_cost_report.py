# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Unit tests for cost_report.py rules that need no KiCad or network."""

import copy
import datetime
import io
import json
import sys
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cost_report  # noqa: E402

PRICING = yaml.safe_load((Path(__file__).resolve().parents[2] / "cost" / "pricing.yaml").read_text())


def make_parts():
    def part(kind):
        return {
            "mpn": "X", "class": kind, "stock": 9999, "min": 0, "loss": 5,
            "prices": {1: 2.0, 50: 1.0},
            "lcsc": {"min": 20, "step": 20, "stock": 9999, "grams": 1, "prices": {20: 2.0, 40: 1.0}},
        }  # fmt: skip

    return {"read": datetime.date(2026, 1, 1), "parts": {"C1": part("Basic"), "C2": part("Extended")}}


def pad(number, kind):
    return ["pad", number, kind, "rect"]


class CostReportTests(unittest.TestCase):
    def setUp(self):
        self.pricing = copy.deepcopy(PRICING)

    def test_joints(self):
        cases = [
            ([pad("1", "smd"), pad("2", "smd"), pad("S1", "thru_hole"), pad("S1", "thru_hole")], (4, 0)),
            ([pad("1", "thru_hole"), pad("2", "thru_hole")], (0, 2)),
            ([pad("1", "smd"), pad("1", "thru_hole"), pad("", "np_thru_hole")], (1, 0)),
        ]
        for pads, expected in cases:
            with self.subTest(pads=pads):
                self.assertEqual(cost_report.joints(["footprint", "X", *pads]), expected)

    def test_feeder_fees(self):
        pricing = self.pricing
        pricing["pcba"]["economic"]["feeder"] = 3.0
        pricing["pcba"]["standard"]["feeder"] = 1.5
        pricing["landed"]["shipping"]["up_to_g"] = {100000: 10.0}
        pricing["economic_boards"] = [
            {"layers": 4, "thickness": 1.6, "masks": ["Green"], "finishes": ["HASL"], "max_qty": 50}
        ]
        parts = make_parts()
        design = cost_report.Design(
            layers=4, width=75.5, height=75.5, thickness=1.6, finish="HASL", mask="Green", silk="White",
            bom={"R1": "C1", "U1": "C2"}, smt={"R1": 2, "U1": 8}, tht={"R1": 0, "U1": 0},
        )  # fmt: skip

        cases = [
            (design, "economic", [("feeder C2", 3.0)]),
            (replace(design, mask="Black"), "standard", [("feeder C1", 1.5), ("feeder C2", 1.5)]),
        ]
        for d, level, expected in cases:
            with self.subTest(mask=d.mask):
                self.assertEqual(cost_report.tier(d, 20, pricing, parts), level)
                items = cost_report.estimate(d, 20, pricing, parts)
                feeders = [(i.key, i.cost) for i in items if i.key.startswith("feeder")]
                self.assertEqual(feeders, expected)

    def test_shipping(self):
        pricing = self.pricing
        pricing["landed"]["shipping"]["up_to_g"] = {500: 10.0, 1000: 20.0, 1500: 15.0}
        for grams, expected in ((500, 10.0), (501, 20.0), (1001, 15.0)):
            with self.subTest(grams=grams):
                self.assertEqual(cost_report.landed([], grams, "boards", pricing)[0].cost, expected)
        with self.assertRaises(SystemExit) as caught:
            cost_report.landed([], 1501, "boards", pricing)
        self.assertEqual(str(caught.exception), "cost/pricing.yaml has no shipping price for 1501 g")

    def test_duty(self):
        pricing = self.pricing
        pricing["landed"]["duty"]["rate"] = 0.35
        pricing["landed"]["duty"]["stencil_rate"] = 0.9
        items = [
            cost_report.Item("pcb", "board", "Boards", 100.0, "", "", ""),
            cost_report.Item("pcba", "stencil", "Solder paste stencil", 10.0, "", "", ""),
        ]
        landed = cost_report.landed(items, 0, "boards and stencil", pricing)
        duty = next(i for i in landed if i.key == "duty")
        self.assertEqual(duty.cost, 44.0)

    def test_load_real_files_agree(self):
        _, findings = cost_report.load()
        self.assertEqual(findings, [])

    def test_load_reports_bom_schematic_disagreement(self):
        bom = cost_report.bom_md()
        old = bom["R1"]
        refs = sorted(r for r, c in bom.items() if c == old)
        new = "C99999"
        original_reader = cost_report.reader

        def fake_reader(ref):
            read, sheets = original_reader(ref)
            return (lambda p: read(p).replace(old, new) if p == "BOM.md" else read(p)), sheets

        with patch.object(cost_report, "reader", fake_reader):
            _, findings = cost_report.load()
        expected = [
            f"BOM.md and the schematic disagree on {r}: {new} against {old}. The cost uses BOM.md."
            for r in refs
        ]
        self.assertEqual(findings, expected)

    def test_outline_ignores_silkscreen(self):
        board = [
            ["gr_line", ["start", "0", "0"], ["end", "10", "20"], ["layer", "Edge.Cuts"]],
            ["gr_line", ["start", "-50", "-50"], ["end", "50", "50"], ["layer", "F.SilkS"]],
        ]
        self.assertEqual(cost_report.outline(board), (10.0, 20.0))

    def test_outline_requires_edge_cuts(self):
        with self.assertRaises(SystemExit) as caught:
            cost_report.outline([])
        self.assertEqual(str(caught.exception), "Board outline: nothing on Edge.Cuts")

    def test_shape(self):
        part = {
            "componentModelEn": "X", "componentSpecificationEn": "0805",
            "componentLibraryType": "base", "preferredComponentFlag": False,
            "stockCount": 1000, "leastPatchNumber": 20, "lossNumber": 10,
            "componentProductType": 0,
            "componentPrices": [
                {"startNumber": 50, "productPrice": 0.02},
                {"startNumber": 1, "productPrice": 0.03},
            ],
        }
        shop = {
            "minBuyNumber": 100, "split": 100, "stockNumber": 5000, "weight": 0.02,
            "productPriceList": [
                {"ladder": 1000, "usdPrice": 0.02},
                {"ladder": 100, "usdPrice": 0.03},
            ],
        }
        expected = {
            "mpn": "X", "package": "0805", "class": "Basic", "stock": 1000, "min": 20, "loss": 10,
            "prices": {1: 0.03, 50: 0.02},
            "lcsc": {"min": 100, "step": 100, "stock": 5000, "grams": 0.02,
                     "prices": {100: 0.03, 1000: 0.02}},
        }
        self.assertEqual(cost_report.shape(part, shop), expected)
        self.assertNotIn("standard_only", cost_report.shape(part, shop))
        part["componentProductType"] = 2
        self.assertIs(cost_report.shape(part, shop)["standard_only"], True)

    @staticmethod
    def raw_part(code, **overrides):
        part = {
            "componentCode": code, "componentModelEn": "X", "componentSpecificationEn": "0805",
            "componentLibraryType": "base", "preferredComponentFlag": False,
            "stockCount": 1000, "leastPatchNumber": 20, "lossNumber": 10,
            "componentProductType": 0,
            "componentPrices": [
                {"startNumber": 50, "productPrice": 0.02},
                {"startNumber": 1, "productPrice": 0.03},
            ],
        }  # fmt: skip
        part.update(overrides)
        return part

    @staticmethod
    def raw_shop():
        return {
            "minBuyNumber": 100, "split": 100, "stockNumber": 5000, "weight": 0.02,
            "productPriceList": [
                {"ladder": 1000, "usdPrice": 0.02},
                {"ladder": 100, "usdPrice": 0.03},
            ],
        }  # fmt: skip

    @staticmethod
    def fake_urlopen(parts, shop=None, error=None):
        def open_(request, timeout=None):
            if error is not None:
                raise error
            if request.full_url.startswith(cost_report.PARTS_API):
                data = {"data": {"componentPageInfo": {"list": parts}}}
            elif request.full_url.startswith(cost_report.LCSC_API):
                data = {"result": shop}
            else:
                raise AssertionError(request.full_url)
            return io.BytesIO(json.dumps(data).encode())
        return open_

    def test_fetch_raw_picks_exact_part_number(self):
        wanted = self.raw_part("C10", stockCount=42)
        others = self.raw_part("C100", stockCount=99)
        shop = self.raw_shop()
        fake = self.fake_urlopen([others, wanted], shop)
        with patch.object(cost_report.urllib.request, "urlopen", side_effect=fake):
            part, got_shop = cost_report.fetch_raw("C10")
        self.assertEqual(part["componentCode"], "C10")
        self.assertEqual(part["stockCount"], 42)
        self.assertEqual(got_shop, shop)

    def test_fetch_raw_no_price(self):
        fake = self.fake_urlopen([self.raw_part("C100")], self.raw_shop())
        with patch.object(cost_report.urllib.request, "urlopen", side_effect=fake):
            with self.assertRaises(SystemExit) as caught:
                cost_report.fetch_raw("C10")
        self.assertIn("lists no price", str(caught.exception))
        self.assertIn("C10", str(caught.exception))

    def test_fetch_raw_network_error(self):
        fake = self.fake_urlopen([], error=OSError("offline"))
        with patch.object(cost_report.urllib.request, "urlopen", side_effect=fake):
            with self.assertRaises(SystemExit) as caught:
                cost_report.fetch_raw("C2913201")
        self.assertIn("gave no price", str(caught.exception))
        self.assertIn("C2913201", str(caught.exception))

    def test_fetch_part_matches_shape(self):
        part = self.raw_part("C2", stockCount=77)
        shop = self.raw_shop()
        fake = self.fake_urlopen([part], shop)
        with patch.object(cost_report.urllib.request, "urlopen", side_effect=fake):
            got = cost_report.fetch_part("C2")
        self.assertEqual(got, cost_report.shape(part, shop))


if __name__ == "__main__":
    unittest.main()
