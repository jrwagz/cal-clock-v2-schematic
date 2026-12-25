# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Unit tests for score/metrics.py."""

import sys
import unittest
from pathlib import Path

try:
    import shapely  # noqa: F401
except ImportError:
    raise unittest.SkipTest("shapely is not installed")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from score import metrics  # noqa: E402


def rect(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def entry(kind, net, layer, box, at=None, name="", holes=()):
    return dict(kind=kind, net=net, layer=layer, name=name, hole=at is not None, at=at, polys=[[rect(*box), *[rect(*h) for h in holes]]])


def via(net, x, y):
    return [entry("via", net, l, (x - 0.3, y - 0.3, x + 0.3, y + 0.3), at=[x, y]) for l in "FB"]


def track(net, layer, x0, y0, x1, y1, w=0.2):
    return dict(net=net, layer=layer, w=w, pts=[[x0, y0], [x1, y1]])


def board(back=(), front=(), items=(), tracks=()):
    """40 x 30 mm, 2 layers, ground on both. back and front are holes in those pours."""
    copper = [entry("zone", "GND", "F", (0.5, 0.5, 39.5, 29.5), holes=front), entry("zone", "GND", "B", (0.5, 0.5, 39.5, 29.5), holes=back)]
    copper += [*via("GND", 35, 5), *items]
    for t in tracks:
        (x0, y0), (x1, y1), h = *t["pts"], t["w"] / 2
        copper.append(entry("track", t["net"], t["layer"], (min(x0, x1) - h, min(y0, y1) - h, max(x0, x1) + h, max(y0, y1) + h)))
    return dict(layers=["F", "B"], facing={"F": "B", "B": "F"}, thickness=1.6, outline=rect(0, 0, 40, 30), module=[20, -3, 30, 10],
                logo=[1, 2, 11, 7], copper=copper, tracks=list(tracks))


S = track("SIG", "F", 5, 10, 25, 10)


def pins_board(extra_back=(), tracks=()):
    back = [(9.3 + 2 * i, 14.3, 10.7 + 2 * i, 15.7) for i in range(3)]
    back += list(extra_back)
    items = [
        entry(
            "pad",
            f"P{i}",
            layer,
            (9.5 + 2 * i, 14.5, 10.5 + 2 * i, 15.5),
            at=[10 + 2 * i, 15],
        )
        for i in range(3)
        for layer in "FB"
    ]
    return board(back=back, items=items, tracks=tracks)


class MetricsTests(unittest.TestCase):
    def assertNear(self, actual, expected, tol=0.05):
        if expected is None:
            self.assertIsNone(actual)
        elif isinstance(expected, dict):
            self.assertIsInstance(actual, dict)
            self.assertEqual(set(actual), set(expected))
            for key in expected:
                self.assertNear(actual[key], expected[key], tol)
        elif isinstance(expected, list):
            self.assertIsInstance(actual, list)
            self.assertEqual(len(actual), len(expected), (actual, expected))
            for got, want in zip(actual, expected):
                self.assertNear(got, want, tol)
        elif isinstance(expected, (int, float)) and not isinstance(expected, bool):
            self.assertIsInstance(actual, (int, float))
            self.assertAlmostEqual(actual, expected, delta=tol, msg=f"{actual} != {expected}")
        else:
            self.assertEqual(actual, expected)

    def test_basic_board(self):
        result = metrics.measure(board(tracks=[S]))
        self.assertNear(result["signal_mm"], 20)
        self.assertNear(result["bare_pct"], 0)
        self.assertNear(result["bare_mm"], {})
        self.assertNear(result["cut_mm"], 0)
        self.assertNear(result["cut_at"], None)
        self.assertNear(result["plane_pct"], 94.26)
        self.assertNear(result["module_pct"], 95.01)
        self.assertNear(result["ground_pieces"], 1)
        self.assertNear(result["vias"], 1)
        self.assertNear(result["top_y"], 0.5)
        self.assertNear(result["board_mm"], [40, 30])
        self.assertNear(result["logo_mm"], [10, 5])
        self.assertNear(result["layers"], 2)
        self.assertNear(result["back_mm"], 0)
        self.assertNear(result["tight_mm"], 0)
        self.assertNear(result["tight_nets"], None)
        for key in ("usb_bare_mm", "usb_vias", "clk_bare_mm", "clk_vias"):
            self.assertNear(result[key], None)

    def test_hole_under_track(self):
        result = metrics.measure(board(back=[(10, 8, 14, 12)], tracks=[S]))
        self.assertNear(result["bare_mm"], {"SIG": 4.0})
        self.assertNear(result["bare_pct"], 20)
        self.assertNear(result["cut_mm"], 5.61)
        self.assertNear(result["cut_nets"], [])
        self.assertNear(result["cut_at"], [12, 10])
        self.assertNear(result["plane_pct"], 92.93)

    def test_own_via_is_not_a_gap(self):
        result = metrics.measure(
            board(back=[(14.4, 9.4, 15.6, 10.6)], items=via("SIG", 15, 10), tracks=[S])
        )
        self.assertNear(result["bare_mm"], {})
        self.assertNear(result["cut_mm"], 1.65)
        self.assertNear(result["cut_nets"], ["SIG"])
        self.assertNear(result["vias"], 2)

    def test_other_via_is_a_gap(self):
        result = metrics.measure(
            board(
                back=[(14.4, 9.4, 15.6, 10.6)],
                items=via("OTHER", 15, 10),
                tracks=[S],
            )
        )
        self.assertNear(result["bare_mm"], {"SIG": 1.2})

    def test_back_track_opening(self):
        result = metrics.measure(
            board(
                back=[(9.7, 19.7, 18.3, 20.3)],
                tracks=[S, track("LANE", "B", 10, 20, 18, 20)],
            )
        )
        self.assertNear(result["back_mm"], 8)
        self.assertNear(result["signal_mm"], 28)
        self.assertNear(result["bare_mm"], {})
        self.assertNear(result["cut_mm"], 8.61)
        self.assertNear(result["cut_nets"], ["LANE"])

    def test_connector_pins(self):
        result = metrics.measure(pins_board())
        self.assertNear(result["cut_mm"], 1.94)

    def test_pins_joined_by_track_opening(self):
        result = metrics.measure(
            pins_board(
                extra_back=[(9.7, 16.4, 14.3, 17.3)],
                tracks=[track("X", "B", 10, 17, 14, 17)],
            )
        )
        self.assertNear(result["cut_mm"], 5.79)
        self.assertNear(result["cut_nets"], ["P0", "P1", "P2", "X"])

    def test_module_hole(self):
        result = metrics.measure(board(back=[(20, 0.5, 30, 4)]))
        self.assertNear(result["module_pct"], 60.02)
        self.assertNear(result["cut_mm"], 10.55)
        self.assertNear(result["bare_pct"], None)

    def test_island_without_pad_or_via(self):
        result = metrics.measure(
            board(front=[(9, 19, 15, 25)], items=[entry("zone", "GND", "F", (10, 20, 14, 24))])
        )
        self.assertNear(result["ground_pieces"], 1)

    def test_island_with_pad(self):
        result = metrics.measure(
            board(
                front=[(9, 19, 15, 25)],
                items=[
                    entry("zone", "GND", "F", (10, 20, 14, 24)),
                    entry("pad", "GND", "F", (11, 21, 12, 22), name="C1.1"),
                ],
            )
        )
        self.assertNear(result["ground_pieces"], 2)

    def test_island_with_pad_and_via(self):
        result = metrics.measure(
            board(
                front=[(9, 19, 15, 25)],
                items=[
                    entry("zone", "GND", "F", (10, 20, 14, 24)),
                    entry("pad", "GND", "F", (11, 21, 12, 22), name="C1.1"),
                    *via("GND", 13, 23),
                ],
            )
        )
        self.assertNear(result["ground_pieces"], 1)

    def test_tight_runs(self):
        A = track("A", "F", 10, 20, 20, 20)
        cases = [
            ([A, track("C", "F", 14, 20.4, 30, 20.4)], 6.2, ["A", "C"]),
            (
                [
                    track("A", "F", 10, 20, 15, 20),
                    track("A", "F", 15, 20, 20, 20),
                    track("C", "F", 14, 20.4, 30, 20.4),
                ],
                6.2,
                ["A", "C"],
            ),
            ([A, track("C", "F", 14, 20.45, 30, 20.45)], 0, None),
            ([A, track("C", "B", 14, 20.4, 30, 20.4)], 0, None),
            ([A, track("GND", "F", 14, 20.4, 30, 20.4)], 0, None),
            (
                [A, track("+5V", "F", 14, 20.5, 30, 20.5, w=0.4)],
                6.23,
                ["+5V", "A"],
            ),
            (
                [
                    track("USB_DP", "F", 10, 20, 20, 20),
                    track("USB_DN", "F", 14, 20.4, 30, 20.4),
                ],
                0,
                None,
            ),
            (
                [
                    track("A", "F", 10, 20, 30, 20),
                    track("C", "F", 11, 20.4, 14, 20.4),
                    track("C", "F", 20, 20.4, 25, 20.4),
                ],
                5.41,
                ["A", "C"],
            ),
        ]
        for tracks, tight_mm, tight_nets in cases:
            with self.subTest(tracks=tracks):
                result = metrics.measure(board(tracks=tracks))
                self.assertNear(result["tight_mm"], tight_mm)
                self.assertNear(result["tight_nets"], tight_nets)

    def test_4_layer_board(self):
        layers = ["F", "1", "2", "B"]
        tracks = [
            track("SIG", "F", 5, 10, 25, 10),
            track("LANE", "B", 5, 20, 25, 20),
        ]
        copper = [
            entry(
                "zone",
                "GND",
                layer,
                (0.5, 0.5, 39.5, 29.5),
                holes=(
                    [(10, 8, 14, 12)]
                    if layer == "1"
                    else [(10, 18, 14, 22)]
                    if layer == "2"
                    else ()
                ),
            )
            for layer in layers
        ]
        copper += [
            entry(
                "via",
                "GND",
                layer,
                (34.7, 4.7, 35.3, 5.3),
                at=[35, 5],
            )
            for layer in layers
        ]
        for t in tracks:
            (x0, y0), (x1, y1), h = *t["pts"], t["w"] / 2
            copper.append(
                entry(
                    "track",
                    t["net"],
                    t["layer"],
                    (
                        min(x0, x1) - h,
                        min(y0, y1) - h,
                        max(x0, x1) + h,
                        max(y0, y1) + h,
                    ),
                )
            )
        data = dict(
            layers=layers,
            facing={"F": "1", "B": "2"},
            thickness=1.6,
            outline=rect(0, 0, 40, 30),
            module=[20, -3, 30, 10],
            logo=None,
            copper=copper,
            tracks=tracks,
        )
        result = metrics.measure(data)
        self.assertNear(result["layers"], 4)
        self.assertNear(result["vias"], 1)
        self.assertNear(result["ground_pieces"], 1)
        self.assertNear(result["plane_pct"], 92.93)
        self.assertNear(result["module_pct"], 95.01)
        self.assertNear(result["cut_mm"], 5.61)
        self.assertNear(result["signal_mm"], 40)
        self.assertNear(result["back_mm"], 20)
        self.assertNear(result["bare_mm"], {"SIG": 4.0, "LANE": 4.0})

    def test_usb_and_clock_keys(self):
        tracks = [
            track("USB_DP", "F", 5, 5, 25, 5),
            track("USB_DN", "F", 5, 10, 25, 10),
            track("USB_DP_CONN", "F", 5, 4, 8, 4),
            track("USB_DN_CONN", "F", 5, 3, 8, 3),
            track("HUB_CLK", "F", 5, 18, 25, 18),
            track("HUB_CLK_MCU", "F", 5, 24, 25, 24),
        ]
        items = [
            *via("USB_DP_CONN", 30, 4),
            *via("HUB_CLK_MCU", 30, 24),
            *via("HUB_CLK_MCU", 32, 24),
            *via("HUB_CLK", 30, 18),
        ]
        result = metrics.measure(
            board(back=[(10, 8, 14, 12), (10, 16, 14, 20)], items=items, tracks=tracks)
        )
        self.assertNear(result["usb_bare_mm"], 4.0)
        self.assertNear(result["usb_vias"], 1)
        self.assertNear(result["clk_bare_mm"], 4.0)
        self.assertNear(result["clk_vias"], 2)

    def test_missing_usb_conn_track(self):
        tracks = [
            track("USB_DP", "F", 5, 5, 25, 5),
            track("USB_DN", "F", 5, 10, 25, 10),
            track("USB_DN_CONN", "F", 5, 3, 8, 3),
            track("HUB_CLK", "F", 5, 18, 25, 18),
            track("HUB_CLK_MCU", "F", 5, 24, 25, 24),
        ]
        items = [*via("USB_DP_CONN", 30, 4)]
        result = metrics.measure(
            board(back=[(10, 8, 14, 12), (10, 16, 14, 20)], items=items, tracks=tracks)
        )
        self.assertNear(result["usb_bare_mm"], 4.0)
        self.assertNear(result["usb_vias"], None)

    def test_missing_usb_dp_track(self):
        tracks = [
            track("USB_DN", "F", 5, 10, 25, 10),
            track("USB_DN_CONN", "F", 5, 3, 8, 3),
            track("HUB_CLK", "F", 5, 18, 25, 18),
            track("HUB_CLK_MCU", "F", 5, 24, 25, 24),
        ]
        result = metrics.measure(
            board(back=[(10, 8, 14, 12), (10, 16, 14, 20)], tracks=tracks)
        )
        self.assertNear(result["usb_bare_mm"], None)
        self.assertNear(result["usb_vias"], None)


if __name__ == "__main__":
    unittest.main()
