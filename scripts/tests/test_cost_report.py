# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Unit tests for cost_report.py rules that need no KiCad or network."""

import copy
import datetime
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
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

    def test_smt_order(self):
        pricing = self.pricing
        parts = make_parts()
        design = cost_report.Design(
            layers=4, width=75.5, height=75.5, thickness=1.6, finish="HASL", mask="Green", silk="White",
            bom={"R1": "C1", "U1": "C2"}, smt={"R1": 2, "U1": 8}, tht={"R1": 0, "U1": 0},
        )  # fmt: skip
        joints = sum(design.smt[r] for r in design.assembled()) * 20 * pricing["pcba"]["joints"]["smt_joint"]

        def smt(d):
            return next(i for i in cost_report.estimate(d, 20, pricing, parts) if i.key == "smt")

        economic = design
        standard = replace(design, mask="Black")
        self.assertEqual(cost_report.tier(economic, 20, pricing, parts), "economic")
        self.assertEqual(cost_report.tier(standard, 20, pricing, parts), "standard")
        self.assertNotIn("smt_order", pricing["pcba"]["economic"])
        joint_source = pricing["sources"][pricing["pcba"]["joints"]["source"]]["url"]
        order_source = pricing["sources"][pricing["pcba"]["standard"]["smt_order_source"]]["url"]
        economic_smt = smt(economic)
        standard_smt = smt(standard)
        self.assertAlmostEqual(economic_smt.cost, joints, places=2)
        self.assertEqual(economic_smt.source, joint_source)
        self.assertAlmostEqual(standard_smt.cost, joints + pricing["pcba"]["standard"]["smt_order"], places=2)
        self.assertEqual(standard_smt.source, order_source)
        del pricing["pcba"]["standard"]["smt_order"]
        standard_smt = smt(standard)
        self.assertAlmostEqual(standard_smt.cost, joints, places=2)
        self.assertEqual(standard_smt.source, joint_source)

    def test_baking(self):
        pricing, parts = self.pricing, make_parts()
        part = {**parts["parts"]["C2"], "class": "Extended"}
        parts["parts"]["C22461793"] = part
        design = cost_report.Design(
            layers=4, width=75.5, height=75.5, thickness=1.6, finish="HASL", mask="Black", silk="White",
            bom={"R1": "C1", "D2": "C22461793"}, smt={"R1": 2, "D2": 4}, tht={"R1": 0, "D2": 0},
        )  # fmt: skip

        for qty in (5, 20):
            with self.subTest(qty=qty):
                baking = [i for i in cost_report.estimate(design, qty, pricing, parts) if i.key == "baking"]
                self.assertEqual(len(baking), 1)
                self.assertEqual((baking[0].name, baking[0].cost, baking[0].note), ("Baking", 7.94, "D2"))

        no_part = replace(design, bom={"R1": "C1"}, smt={"R1": 2}, tht={"R1": 0})
        self.assertFalse(any(i.key == "baking" for i in cost_report.estimate(no_part, 20, pricing, parts)))

        with patch.object(cost_report, "BY_HAND", {"D2"}):
            self.assertFalse(any(i.key == "baking" for i in cost_report.estimate(design, 20, pricing, parts)))

        self.assertFalse(any(i.key == "baking" for i in cost_report.estimate(design, 20, pricing, parts, option="self")))

    def test_xray(self):
        pricing, parts = self.pricing, make_parts()
        parts["parts"]["C189624"] = {**parts["parts"]["C2"], "class": "Extended"}
        design = cost_report.Design(
            layers=2, width=75.5, height=75.5, thickness=1.6, finish="HASL", mask="Black", silk="White",
            bom={"R1": "C1", "U9": "C189624"}, smt={"R1": 2, "U9": 12}, tht={"R1": 0, "U9": 0},
        )  # fmt: skip
        cost = lambda d, qty, **more: [round(i.cost, 2) for i in cost_report.estimate(d, qty, pricing, parts, **more) if i.key == "xray"]
        for qty, want in ((5, 8.20), (10, 16.40), (15, 12.30), (50, 41.00)):  # JLCPCB's fee table: 11 pieces cost less than 10
            with self.subTest(qty=qty):
                self.assertEqual(cost(design, qty), [want])
        self.assertEqual(cost(replace(design, bom={"R1": "C1"}, smt={"R1": 2}, tht={"R1": 0}), 20), [])
        self.assertEqual(cost(design, 15, build=11), [9.02])
        self.assertEqual(cost(design, 20, option="self"), [])

    def test_shipping_step_at_nineteen_assembled_boards(self):
        pricing, parts = self.pricing, make_parts()
        pricing["landed"]["shipping"]["up_to_g"] = {2050: 10.0, 5000: 20.0}
        design = cost_report.Design(
            layers=2, width=75.5, height=75.5, thickness=1.6, finish="HASL", mask="Black", silk="White",
            bom={"R1": "C1", "U1": "C2"}, smt={"R1": 2, "U1": 8}, tht={"R1": 0, "U1": 0},
        )  # fmt: skip

        def shipping(build):
            items = cost_report.estimate(design, 20, pricing, parts, build=build)
            return next(i.cost for i in items if i.key == "shipping")

        self.assertEqual(shipping(19), 20.0)
        self.assertEqual(shipping(20), 10.0)

    def test_shipping(self):
        pricing = self.pricing
        pricing["landed"]["shipping"]["up_to_g"] = {500: 10.0, 1000: 20.0, 1500: 15.0}
        for grams, expected in ((500, 10.0), (501, 20.0), (1001, 15.0)):
            with self.subTest(grams=grams):
                self.assertEqual(cost_report.landed([], grams, "boards", pricing)[0].cost, expected)
        with self.assertRaises(SystemExit) as caught:
            cost_report.landed([], 1501, "boards", pricing)
        self.assertEqual(str(caught.exception), "cost/pricing.yaml has no shipping price for 1501 g")

    def test_shipping_weight_of_larger_board(self):
        parts = make_parts()

        def shipping(width, height, qty):
            design = cost_report.Design(
                layers=2, width=width, height=height, thickness=1.6, finish="ENIG", mask="Black", silk="White",
                bom={"R1": "C1", "U1": "C2"}, smt={"R1": 2, "U1": 8}, tht={"R1": 0, "U1": 0},
            )  # fmt: skip
            self.assertEqual(cost_report.tier(design, qty, self.pricing, parts), "standard")
            items = cost_report.estimate(design, qty, self.pricing, parts)
            return next(i.cost for i in items if i.key == "shipping")

        cases = [
            (75.5, {5: 30.43, 20: 38.20, 50: 69.19}),
            (100, {5: 30.43, 20: 43.86, 50: 79.64}),
        ]
        for width, expected in cases:
            for qty, cost in expected.items():
                with self.subTest(width=width, qty=qty):
                    self.assertEqual(shipping(width, 75.5, qty), cost)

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

    def test_bare_matches_quote_100_totals(self):
        rows = {
            (75.5, "HASL"): {10: 5.00, 15: 14.90, 20: 18.60, 25: 22.20, 30: 25.80, 50: 58.00, 75: 73.70, 100: 89.30},
            (85.5, "HASL"): {10: 5.00, 15: 16.40, 20: 20.50, 25: 24.60, 30: 28.70, 50: 62.40, 75: 80.20, 100: 97.90},
            (85.5, "ENIG"): {10: 23.60, 20: 41.10, 50: 88.90, 75: 111.60, 100: 134.30},
        }
        for (width, finish), quantities in rows.items():
            for qty, expected in quantities.items():
                with self.subTest(width=width, finish=finish, qty=qty):
                    got = sum(row[2] for row in cost_report.bare(self.pricing["pcb"], 2, width, 100, qty, finish, "Black"))
                    self.assertLess(abs(got / expected - 1), 0.005, (got, expected))

    def test_can_price(self):
        def design(layers, width=75.5, height=75.5):
            return cost_report.Design(layers, width, height, 1.6, "HASL", "Black", "White", {}, {}, {})

        cases = [
            (design(2), 5, True),
            (design(2), 10, True),
            (design(2), 75, True),
            (design(2), 100, True),
            (design(2), 12, False),
            (design(2), 125, False),
            (design(4), 10, True),
            (design(4), 50, True),
            (design(4), 75, False),
            (design(6), 10, False),
            (design(6, 100, 95), 10, False),
            (design(6, 110, 100), 10, True),
            (design(8), 20, True),
        ]
        for d, qty, expected in cases:
            with self.subTest(layers=d.layers, width=d.width, qty=qty):
                self.assertEqual(cost_report.can_price(d, qty, self.pricing), expected)

    def test_estimate_rejects_quantity_not_sold(self):
        design = cost_report.Design(2, 75.5, 75.5, 1.6, "HASL", "Black", "White", {}, {}, {})
        with self.assertRaises(SystemExit) as caught:
            cost_report.estimate(design, 60, self.pricing, make_parts())
        self.assertIn("60", str(caught.exception))

    def test_markdown_table(self):
        def one(cost, old):
            item = cost_report.Item("pcb", "x", "Boards", cost, "", "", "")
            return {"items": [item], "old": [replace(item, cost=old)], "why": [], "prices": 0}

        runs = {
            5: {"pcba": one(50, 60), "self": one(25, 35)},
            20: {"pcba": one(200, 180), "self": one(100, 80)},
        }
        same = cost_report.markdown(True, runs, [])
        self.assertEqual(
            "\n".join(same.splitlines()[:6]),
            "### Fabrication cost: no design change\n"
            "\n"
            "| Boards | JLCPCB assembles | Self-assembled |\n"
            "|--:|--:|--:|\n"
            "| 5 | $10.00 | $5.00 |\n"
            "| 20 | **$10.00** | $5.00 |",
        )
        changed = cost_report.markdown(False, runs, [])
        self.assertEqual(
            "\n".join(changed.splitlines()[:6]),
            "### Fabrication cost: +$1.00 per board at 20\n"
            "\n"
            "| Boards | JLCPCB assembles | Self-assembled |\n"
            "|--:|--:|--:|\n"
            "| 5 | $10.00 (-$2.00) | $5.00 (-$2.00) |\n"
            "| 20 | **$10.00 (+$1.00)** | $5.00 (+$1.00) |",
        )

    def test_findings_names_only_smallest_shortage(self):
        pricing, parts = self.pricing, make_parts()
        parts["parts"]["C1"]["stock"] = 54
        design = cost_report.Design(
            2, 75.5, 75.5, 1.6, "HASL", "Black", "White",
            {"R1": "C1"}, {"R1": 2}, {"R1": 0},
        )  # fmt: skip
        text = "\n".join(cost_report.findings(design, [20, 50, 100], pricing, parts, {"C1": "Basic"}))
        self.assertIn("but 50 boards need 55.", text)
        self.assertNotIn("100 boards need", text)

    def test_findings_names_only_smallest_lcsc_shortage(self):
        pricing, parts = self.pricing, make_parts()
        parts["parts"]["C1"]["lcsc"]["stock"] = 54
        design = cost_report.Design(
            2, 75.5, 75.5, 1.6, "HASL", "Black", "White",
            {"R1": "C1"}, {"R1": 2}, {"R1": 0},
        )  # fmt: skip
        text = "\n".join(cost_report.findings(design, [20, 50, 100], pricing, parts, {"C1": "Basic"}))
        self.assertIn("Self-assembled:", text)
        self.assertIn("but 50 boards need 60.", text)
        self.assertNotIn("100 boards need", text)

    @staticmethod
    def load_with_layers(new=None, old=None):
        real_load = cost_report.load

        def fake(ref=None):
            design, notes = real_load(ref)
            layers = old if ref is not None else new
            if layers is not None:
                design = replace(design, layers=layers)
            return design, notes

        return fake

    def run_main(self, tmp, argv, new=None, old=None):
        with patch.object(cost_report, "OUT", Path(tmp)), patch.object(sys, "argv", argv), patch.object(
            cost_report, "load", side_effect=self.load_with_layers(new, old)
        ):
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                cost_report.main()

    @staticmethod
    def release_rows(release):
        return [
            line.split("|")[1].strip()
            for line in release.splitlines()
            if line.startswith("| ") and line.split("|")[1].strip().isdigit()
        ]

    def test_main_writes_all_quantities_and_release_all(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.run_main(tmp, ["cost_report.py", "--base", "HEAD"])
            out = Path(tmp)
            release = (out / "release.md").read_text()
            expected = [str(q) for q in self.pricing["quantity"]["order_sizes"]]
            self.assertEqual(self.release_rows(release), expected)
            quantities = json.loads((out / "cost.json").read_text())["quantities"]
            self.assertEqual(list(quantities), expected)

    def test_main_drops_unpriced_quantities_for_old_four_layer_design(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.run_main(tmp, ["cost_report.py", "--base", "HEAD"], old=4)
            out = Path(tmp)
            quantities = list(json.loads((out / "cost.json").read_text())["quantities"])
            self.assertNotIn("75", quantities)
            self.assertNotIn("100", quantities)
            findings = json.loads((out / "cost.json").read_text())["findings"]
            self.assertIn("No price for 75, 100 boards with 4 layers.", findings)

    def test_main_names_each_unpriced_quantity_once_for_both_four_layer_designs(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.run_main(tmp, ["cost_report.py", "--base", "HEAD"], new=4, old=4)
            findings = json.loads((Path(tmp) / "cost.json").read_text())["findings"]
            note = "No price for 75, 100 boards with 4 layers."
            self.assertEqual(findings.count(note), 1)

    def test_main_stops_when_no_requested_quantity_can_be_priced(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit):
                self.run_main(tmp, ["cost_report.py", "--base", "HEAD", "--qty", "75", "100"], new=4, old=4)

    def test_main_keeps_priced_quantity_in_release_when_another_is_dropped(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.run_main(tmp, ["cost_report.py", "--base", "HEAD", "--qty", "5", "100"], new=4, old=4)
            release = (Path(tmp) / "release.md").read_text()
            self.assertEqual(self.release_rows(release), ["5"])
            quantities = list(json.loads((Path(tmp) / "cost.json").read_text())["quantities"])
            self.assertEqual(quantities, ["5"])


def six_coupons():
    return [
        {"name": "Assembly coupon", "covers": "pcba", "saves": 20, "minimum": 100, "app": False, "until": None, "confirmed": True, "source": "https://example.test/coupons"},
        {"name": "JLCONE assembly coupon", "covers": "pcba", "saves": 15, "minimum": 1, "app": True, "until": datetime.date(2027, 1, 24), "confirmed": True, "source": "https://example.test/coupons"},
        {"name": "Assembly special offer", "covers": "pcba", "saves": 9, "minimum": 1, "app": False, "until": datetime.date(2026, 12, 30), "confirmed": True, "source": "https://example.test/coupons"},
        {"name": "JLCONE board coupon", "covers": "pcb", "saves": 7, "minimum": 1, "app": True, "until": datetime.date(2027, 1, 24), "confirmed": True, "source": "https://example.test/coupons"},
        {"name": "Batch assembly coupon", "covers": "pcba", "saves": 30, "minimum": 1000, "app": False, "until": None, "confirmed": True, "source": "https://example.test/coupons"},
        {"name": "Code JLCPCB9SKY", "covers": "pcba", "saves": 9, "minimum": 1, "app": False, "until": None, "confirmed": False, "source": "https://example.test/codes"},
    ]  # fmt: skip


def sample_coupons(coupons=None, read=None, stale_days=7, app_discount=True):
    data = {
        "read": read or datetime.date(2026, 12, 26),
        "stale_days": stale_days,
        "coupons": six_coupons() if coupons is None else coupons,
    }
    if app_discount is True:
        data["app_discount"] = {"least": 1, "most": 20, "until": datetime.date(2026, 12, 31), "source": "https://example.test/app"}
    elif app_discount is not False:
        data["app_discount"] = app_discount
    return data


def sample_runs(rows):
    runs = {}
    for q, r in rows.items():
        items = [
            cost_report.Item("pcb", "pcb", "Boards", r.get("pcb", 0), "", "", ""),
            cost_report.Item("pcba", "pcba", "Parts", r.get("pcba", 0), "", "", ""),
            cost_report.Item("landed", "landed", "Shipping", r.get("landed", 0), "", "", ""),
        ]
        if r.get("baking"):
            items.append(cost_report.Item("pcba", "baking", "Baking", r["baking"], "D2", "", ""))
        if r.get("hand"):
            items.append(cost_report.Item("pcba", "j4", "Hand-solder part, not assembled: J4", r["hand"], "", "", ""))
        runs[q] = {"pcba": {"items": items}, "self": {"items": items}}
    return runs


class ReleaseSummaryTests(unittest.TestCase):
    def test_best_coupon_vectors(self):
        coupons = sample_coupons()
        cases = [
            (17.55, 238.45, (2026, 12, 26), "Assembly coupon", 20),
            (17.55, 100, (2026, 12, 26), "Assembly coupon", 20),
            (17.55, 99.99, (2026, 12, 26), "JLCONE assembly coupon", 15),
            (17.55, 99.99, (2027, 1, 24), "JLCONE assembly coupon", 15),
            (17.55, 99.99, (2027, 1, 25), None, 0),
            (17.55, 1000, (2027, 2, 1), "Batch assembly coupon", 30),
            (3.05, 0, (2026, 12, 26), "JLCONE board coupon", 3.05),
        ]
        for pcb, pcba, date, name, saving in cases:
            with self.subTest(pcb=pcb, pcba=pcba, date=date):
                got, value = cost_report.best_coupon(coupons, pcb, pcba, datetime.date(*date))
                self.assertEqual((got or {}).get("name"), name)
                self.assertAlmostEqual(value, saving)

    def test_best_coupon_ties(self):
        def coupon(name, app):
            return {"name": name, "covers": "pcba", "saves": 5, "minimum": 1, "app": app, "until": None, "confirmed": True, "source": "x"}
        day = datetime.date(2026, 12, 26)
        no_app_later = sample_coupons([coupon("app first", True), coupon("plain second", False)])
        self.assertEqual(cost_report.best_coupon(no_app_later, 0, 10, day)[0]["name"], "plain second")
        same_app = sample_coupons([coupon("first", False), coupon("second", False)])
        self.assertEqual(cost_report.best_coupon(same_app, 0, 10, day)[0]["name"], "first")
        plain_first = sample_coupons([coupon("plain first", False), coupon("app second", True)])
        self.assertEqual(cost_report.best_coupon(plain_first, 0, 10, day)[0]["name"], "plain first")

    def test_best_coupon_skips_unconfirmed_and_caps_saving(self):
        coupons = sample_coupons()
        # Only the unconfirmed code would beat the confirmed coupons at this price, so it must not count.
        self.assertEqual(cost_report.best_coupon(sample_coupons([six_coupons()[-1]]), 0, 99.99, datetime.date(2026, 12, 26)), (None, 0))
        board = next(c for c in coupons["coupons"] if c["covers"] == "pcb")
        got, saving = cost_report.best_coupon(coupons, 3.05, 0, datetime.date(2026, 12, 26))
        self.assertEqual(got, board)
        self.assertAlmostEqual(saving, 3.05)

    def test_release_summary_quoted(self):
        quote = {"version": "9", "read": datetime.date(2026, 12, 24), "boards": {20: {"pcb": 17.55, "pcba": 238.45}}}
        runs = sample_runs({20: {"pcb": 1, "pcba": 1, "landed": 127.86}})
        got = cost_report.release_summary(runs, quote, sample_coupons(), "9", datetime.date(2026, 12, 26))
        expected = """## What an order costs

| Boards | Boards and assembly | Best coupon | Shipping and duty, estimate | Total | Per board |
|--:|--:|--:|--:|--:|--:|
| 20 | $256.00 | -$20.00 | $127.86 | $363.86 | $18.19 |

- Boards and assembly: JLCPCB's order page on 2026-12-24, with the files of this version.
- Coupon: Assembly coupon ($20 from $100). One coupon per order; claim it just before the order. Coupons read on 2026-12-26.
- An order in the JLCONE app takes off another $1 to $20, by chance, until 2026-12-31. Not counted above.
- Not included: J4 (hand-soldered, bought apart), sales tax and card fees. Duty is on the price before the coupon.
"""
        self.assertEqual(got, expected)
        self.assertNotIn("baking", got)

    def test_release_summary_estimated(self):
        quote = {"version": "9", "read": datetime.date(2026, 12, 24), "boards": {20: {"pcb": 17.55, "pcba": 238.45}}}
        runs = sample_runs({20: {"pcb": 1, "pcba": 1, "landed": 127.86}})
        got = cost_report.release_summary(runs, quote, sample_coupons(), "8", datetime.date(2026, 12, 26))
        self.assertIn("| 20 | $2.00 (estimate) |", got)
        self.assertIn(
            "- **No test order at JLCPCB with the files of this version for 20 boards:** the price is our estimate.",
            got,
        )
        self.assertNotIn("order page on", got)
        self.assertNotIn("baking", got)

    def test_release_summary_baking_quoted(self):
        quote = {"version": "9", "read": datetime.date(2026, 12, 26), "baking": 7.94, "boards": {20: {"pcb": 17.55, "pcba": 238.45}}}
        runs = sample_runs({20: {"pcb": 1, "pcba": 1, "landed": 127.86}})
        got = cost_report.release_summary(runs, quote, sample_coupons(), "9", datetime.date(2026, 12, 26))
        self.assertIn("| 20 | $263.94 | -$20.00 | $127.86 | $371.80 | $18.59 |", got)
        self.assertIn(
            "- Boards and assembly: JLCPCB's order page on 2026-12-26, with the files of this version.\n"
            "- The price includes $7.94 for baking D2, which JLCPCB adds when the order is saved to the cart.",
            got,
        )

    def test_release_summary_baking_estimated(self):
        quote = {"version": "9", "read": datetime.date(2026, 12, 26), "baking": 7.94, "boards": {20: {"pcb": 17.55, "pcba": 238.45}}}
        runs = sample_runs({20: {"pcb": 1, "pcba": 2, "landed": 1}})
        got = cost_report.release_summary(runs, quote, sample_coupons(), "8", datetime.date(2026, 12, 26))
        self.assertIn("| 20 | $10.94 (estimate) |", got)
        self.assertIn(
            "- **No test order at JLCPCB with the files of this version for 20 boards:** the price is our estimate.\n"
            "- The price includes $7.94 for baking D2, which JLCPCB adds when the order is saved to the cart.",
            got,
        )
        self.assertNotIn("order page on", got)

    def test_release_summary_baking_not_counted_for_coupon_minimum(self):
        coupons = sample_coupons([
            {"name": "Just above", "covers": "pcba", "saves": 20, "minimum": 101, "app": False, "until": None, "confirmed": True, "source": "x"},
        ])
        quote = {"version": "9", "read": datetime.date(2026, 12, 26), "baking": 7.94, "boards": {20: {"pcb": 1, "pcba": 100}}}
        runs = sample_runs({20: {"pcb": 1, "pcba": 1, "landed": 1}})
        got = cost_report.release_summary(runs, quote, coupons, "9", datetime.date(2026, 12, 26))
        self.assertIn("| 20 | $108.94 | none | $1.00 | $109.94 | $5.50 |", got)
        self.assertIn("- Coupon: none that fits. Coupons read on 2026-12-26.", got)
        estimated = sample_runs({20: {"pcb": 1, "pcba": 100, "baking": 7.94, "landed": 1}})
        quoted = {"version": "8", "read": datetime.date(2026, 12, 26), "baking": 7.94, "boards": {}}
        got = cost_report.release_summary(estimated, quoted, coupons, "8", datetime.date(2026, 12, 26))
        self.assertIn("| 20 | $108.94 (estimate) | none | $1.00 | $109.94 | $5.50 |", got)
        self.assertIn("- Coupon: none that fits. Coupons read on 2026-12-26.", got)

    def test_release_summary_baking_item_counts_once(self):
        quote = {"version": "9", "read": datetime.date(2026, 12, 26), "baking": 7.94, "boards": {20: {"pcb": 17.55, "pcba": 238.45}}}
        runs = sample_runs({20: {"pcb": 1, "pcba": 1, "baking": 7.94, "landed": 127.86}})
        quoted = cost_report.release_summary(runs, quote, sample_coupons(), "9", datetime.date(2026, 12, 26))
        self.assertIn("| 20 | $263.94 | -$20.00 | $127.86 | $371.80 | $18.59 |", quoted)
        self.assertNotIn("271.88", quoted)
        estimated = cost_report.release_summary(runs, quote, sample_coupons(), "8", datetime.date(2026, 12, 26))
        self.assertIn("| 20 | $9.94 (estimate) |", estimated)
        self.assertNotIn("$17.88", estimated)

    def test_release_summary_mixed_and_dedupes_coupons(self):
        coupons = sample_coupons([
            {"name": "Small coupon", "covers": "pcba", "saves": 3, "minimum": 1, "app": False, "until": None, "confirmed": True, "source": "x"},
            {"name": "Big coupon", "covers": "pcba", "saves": 20, "minimum": 100, "app": True, "until": None, "confirmed": True, "source": "x"},
        ])
        quote = {"version": "9", "read": datetime.date(2026, 12, 26), "boards": {20: {"pcb": 20, "pcba": 100}}}
        rows = {
            5: {"pcb": 1, "pcba": 10, "landed": 1},
            20: {"pcb": 1, "pcba": 1, "landed": 1},
            50: {"pcb": 1, "pcba": 10, "landed": 1},
        }
        got = cost_report.release_summary(sample_runs(rows), quote, coupons, "9", datetime.date(2026, 12, 26))
        self.assertIn("for 5, 50 boards:** the price is our estimate.", got)
        self.assertIn("- Boards and assembly: JLCPCB's order page on 2026-12-26, with the files of this version.", got)
        self.assertLess(got.index("No test order"), got.index("order page on"))
        self.assertIn("| 5 | $11.00 (estimate) | -$3.00 |", got)
        self.assertIn("| 20 | $120.00 | -$20.00 |", got)
        self.assertIn(
            "- Coupon: Small coupon ($3 from $1); Big coupon ($20 from $100, only in the JLCONE app).",
            got,
        )

    def test_release_summary_no_coupon_and_app_line(self):
        coupons = sample_coupons([], app_discount=False)
        quote = {"version": "9", "read": datetime.date(2026, 12, 26), "boards": {20: {"pcb": 1, "pcba": 1}}}
        runs = sample_runs({20: {"pcb": 1, "pcba": 1, "landed": 2}})
        got = cost_report.release_summary(runs, quote, coupons, "9", datetime.date(2026, 12, 26))
        self.assertIn("| 20 | $2.00 | none | $2.00 | $4.00 | $0.20 |", got)
        self.assertIn("- Coupon: none that fits. Coupons read on 2026-12-26.", got)
        self.assertNotIn("JLCONE app", got)

        expired = sample_coupons([], app_discount={"least": 1, "most": 20, "until": datetime.date(2026, 12, 31), "source": "x"})
        run = cost_report.release_summary(runs, quote, expired, "9", datetime.date(2027, 1, 1))
        self.assertNotIn("JLCONE app", run)
        until_day = cost_report.release_summary(runs, quote, expired, "9", datetime.date(2026, 12, 31))
        self.assertIn("takes off another $1 to $20, by chance, until 2026-12-31.", until_day)

    def test_release_summary_stale_and_fractional_dollars(self):
        coupons = sample_coupons([
            {"name": "Odd coupon", "covers": "pcba", "saves": 2.5, "minimum": 1.25, "app": False, "until": None, "confirmed": True, "source": "x"},
        ], stale_days=3)
        quote = {"version": "9", "read": datetime.date(2026, 12, 26), "boards": {20: {"pcb": 1, "pcba": 2}}}
        runs = sample_runs({20: {"pcb": 1, "pcba": 2, "landed": 1}})
        fresh = cost_report.release_summary(runs, quote, coupons, "9", datetime.date(2026, 12, 29))
        self.assertIn("- Coupon: Odd coupon ($2.50 from $1.25).", fresh)
        self.assertNotIn("Older than", fresh)
        stale = cost_report.release_summary(runs, quote, coupons, "9", datetime.date(2026, 12, 30))
        self.assertIn("Coupons read on 2026-12-26. **Older than 3 days: read them again.**", stale)
        none = sample_coupons([], stale_days=3)
        no_coupon = cost_report.release_summary(runs, quote, none, "9", datetime.date(2026, 12, 30))
        self.assertIn("- Coupon: none that fits. Coupons read on 2026-12-26. **Older than 3 days: read them again.**", no_coupon)

    def test_release_summary_estimate_without_j4_and_quote_fallback(self):
        # J4 is in the pcba bucket but not in JLCPCB's price, so the estimate leaves it out before choosing a coupon.
        runs = sample_runs({
            5: {"pcb": 1, "pcba": 99.99, "hand": 50, "landed": 1},
            20: {"pcb": 1, "pcba": 1, "landed": 1},
        })
        quote = {"version": "9", "read": datetime.date(2026, 12, 26), "boards": {20: {"pcb": 17.55, "pcba": 238.45}}}
        got = cost_report.release_summary(runs, quote, sample_coupons(), "9", datetime.date(2026, 12, 26))
        self.assertIn("| 5 | $100.99 (estimate) | -$15.00 |", got)
        self.assertNotIn("for 5, 20 boards", got)
        self.assertIn("for 5 boards:**", got)

    def test_real_cost_files(self):
        root = Path(__file__).resolve().parents[2]
        coupons = yaml.safe_load((root / "cost" / "coupons.yaml").read_text())
        quote = yaml.safe_load((root / "cost" / "quote.yaml").read_text())
        keys = {"name", "covers", "saves", "minimum", "app", "until", "confirmed", "source"}
        for c in coupons["coupons"]:
            self.assertTrue(keys <= set(c), c)
            self.assertIn(c["covers"], ("pcb", "pcba"))
        runs = sample_runs({q: {"pcb": 1, "pcba": 1, "landed": 1} for q in (5, 20, 50)})
        got = cost_report.release_summary(runs, quote, coupons, "9", datetime.date(2026, 12, 26))
        self.assertIn("## What an order costs", got)


if __name__ == "__main__":
    unittest.main()
