# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Unit tests for score/distances.py."""

import copy
import math
import sys
import unittest
from pathlib import Path
from unittest import mock

try:
    import numpy  # noqa: F401
    import scipy  # noqa: F401
    import shapely  # noqa: F401
    from shapely.geometry import box as sbox
    from shapely.ops import unary_union
except ImportError:
    raise unittest.SkipTest("numpy, scipy or shapely is not installed")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "score"))

import distances  # noqa: E402
import parts  # noqa: E402


def rect(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def entry(kind, net, layer, box, at=None, name="", holes=(), hole=None):
    return dict(
        kind=kind,
        net=net,
        layer=layer,
        name=name,
        hole=(at is not None) if hole is None else hole,
        at=at,
        polys=[[rect(*box), *[rect(*h) for h in holes]]],
    )


def via(net, x, y, layers=("F", "B")):
    return [
        entry("via", net, layer, (x - 0.3, y - 0.3, x + 0.3, y + 0.3), at=[x, y])
        for layer in layers
    ]


def pad(net, name, box, layer="F"):
    return entry("pad", net, layer, box, name=name)


def track(net, layer, x0, y0, x1, y1, w=0.2):
    return dict(net=net, layer=layer, w=w, pts=[[x0, y0], [x1, y1]])


def track_pts(net, layer, pts, w=0.2):
    return dict(net=net, layer=layer, w=w, pts=[list(p) for p in pts])


def track_entry(item):
    xs = [p[0] for p in item["pts"]]
    ys = [p[1] for p in item["pts"]]
    half = item["w"] / 2.0
    return entry(
        "track",
        item["net"],
        item["layer"],
        (min(xs) - half, min(ys) - half, max(xs) + half, max(ys) + half),
    )


def board(
    items=(),
    tracks=(),
    outline=None,
    holes=(),
    module=(20, -3, 30, 10),
    gnd=((0.5, 0.5, 39.5, 29.5), (0.5, 0.5, 39.5, 29.5)),
):
    copper = []
    if gnd is not None:
        for layer, bounds in zip("FB", gnd):
            if bounds is not None:
                copper.append(entry("zone", "GND", layer, bounds))
    copper.extend(items)
    copper.extend(track_entry(item) for item in tracks)
    return dict(
        layers=["F", "B"],
        facing={"F": "B", "B": "F"},
        thickness=1.6,
        outline=rect(0, 0, 40, 30) if outline is None else outline,
        holes=list(holes),
        module=None if module is None else list(module),
        logo=None,
        copper=copper,
        tracks=list(tracks),
    )


def zone_entry(shape, net="GND", layer="F"):
    parts_ = [shape] if shape.geom_type == "Polygon" else list(shape.geoms)
    polys = []
    for part in parts_:
        rings = [[[float(x), float(y)] for x, y in part.exterior.coords]]
        for interior in part.interiors:
            rings.append([[float(x), float(y)] for x, y in interior.coords])
        polys.append(rings)
    return dict(
        kind="zone",
        net=net,
        layer=layer,
        name="",
        hole=False,
        at=None,
        polys=polys,
    )


# Every row written out by hand, independent of distances.ROWS:
# (label, guide, unit).
EXPECTED_ROWS = (
    ("Signal via to the nearest ground via", ("at most", 2.4), "mm"),
    ("Ground to the nearest ground via", ("at most", 10), "mm"),
    ("Fast track to the board edge", ("at least", 6), "mm"),
    ("Other signal track to the board edge", ("at least", 1), "mm"),
    ("Track beside the board edge", ("at most", 20), "mm"),
    ("Screw to the antenna", ("at least", 18.15), "mm"),
    ("Buffer or cable connector to the antenna", ("at least", 15), "mm"),
    ("Panel track to the antenna", ("at least", 5), "mm"),
    ("Panel clock, whole length", ("at most", 60), "mm"),
    ("Panel driver to the connector", ("at most", 20), "mm"),
    ("USB track with another width", ("at most", 1), "mm"),
    ("Bulk capacitor to the fuse", ("at most", 15), "mm"),
    ("Ground pieces without necks below 0.3 mm", ("exactly", 1), ""),
    ("Small capacitor farther than the big one", ("at most", 0), ""),
    ("Supply capacitors that share a ground via", ("at most", 0), ""),
    ("Signal length on the back", ("at most", 5), "%"),
)


class DistanceTests(unittest.TestCase):
    def test_rows(self):
        self.assertEqual(len(distances.ROWS), 16)
        self.assertEqual(
            [(label, guide, unit) for label, _, guide, unit in distances.ROWS],
            list(EXPECTED_ROWS),
        )
        for _, function, _, _ in distances.ROWS:
            self.assertTrue(callable(function))

    def test_measure_all_keys_and_rounding(self):
        rows = distances.measure_all(
            board(tracks=[track("SIG", "F", 5, 10, 15, 10)])
        )
        self.assertEqual(
            [row["label"] for row in rows], [label for label, _, _ in EXPECTED_ROWS]
        )
        for row in rows:
            self.assertEqual(
                set(row), {"label", "value", "where", "guide", "unit"}
            )
            if row["value"] is not None:
                self.assertEqual(row["value"], round(row["value"], 2))

    def test_signal_via_to_ground(self):
        plated = entry(
            "pad", "GND", "F", (4.9, 6.9, 5.1, 7.1), at=[5, 7], name="J1.1"
        )
        data = board(
            items=[*via("SIG", 5, 5), *via("+5V", 5, 5.5), plated, *via("GND", 20, 20)]
        )
        value, where = distances.signal_via_to_ground(data)
        self.assertAlmostEqual(value, 2.0, places=2)
        self.assertEqual(where, "SIG")

        moved = board(
            items=[
                *via("SIG", 5, 5),
                entry("pad", "GND", "F", (4.9, 7.9, 5.1, 8.1), at=[5, 8], name="J1.1"),
                *via("GND", 20, 20),
            ]
        )
        value, where = distances.signal_via_to_ground(moved)
        self.assertAlmostEqual(value, 3.0, places=2)
        self.assertEqual(where, "SIG")

        no_hole = board(
            items=[
                *via("SIG", 5, 5),
                entry(
                    "pad",
                    "GND",
                    "F",
                    (4.9, 5.9, 5.1, 6.1),
                    at=[5, 6],
                    name="J1.1",
                    hole=False,
                ),
                *via("GND", 5, 8),
            ]
        )
        value, where = distances.signal_via_to_ground(no_hole)
        self.assertAlmostEqual(value, 3.0, places=2)
        self.assertEqual(where, "SIG")

        self.assertEqual(
            distances.signal_via_to_ground(board(items=[*via("SIG", 5, 5)])),
            (None, ""),
        )
        self.assertEqual(
            distances.signal_via_to_ground(board(items=[*via("GND", 10, 10)])),
            (0, ""),
        )

    def test_ground_to_ground_via(self):
        zones = ((0.5, 0.5, 10, 10), (0.5, 0.5, 10, 10))
        data = board(gnd=zones, items=[*via("GND", 1, 1)])
        value, where = distances.ground_to_ground_via(data)
        self.assertAlmostEqual(value, math.sqrt(9 * 9 + 9 * 9), places=2)
        self.assertEqual(where, "10, 10")

        moved = board(gnd=zones, items=[*via("GND", 2, 2)])
        value, where = distances.ground_to_ground_via(moved)
        self.assertAlmostEqual(value, math.sqrt(8 * 8 + 8 * 8), places=2)
        self.assertEqual(where, "10, 10")

        fine = board(
            gnd=((0.5, 0.5, 10.5, 10.5), (0.5, 0.5, 10.5, 10.5)),
            items=[*via("GND", 1, 1)],
        )
        value, where = distances.ground_to_ground_via(fine)
        self.assertAlmostEqual(value, math.sqrt(9.5 * 9.5 + 9.5 * 9.5), places=2)
        self.assertEqual(where, "10.5, 10.5")

        for front, back in (
            ((0.5, 0.5, 20, 20), (0.5, 0.5, 10, 10)),
            ((0.5, 0.5, 10, 10), (0.5, 0.5, 20, 20)),
        ):
            with self.subTest(front=front[2], back=back[2]):
                layered = board(gnd=(front, back), items=[*via("GND", 1, 1)])
                value, where = distances.ground_to_ground_via(layered)
                self.assertAlmostEqual(value, math.sqrt(9 * 9 + 9 * 9), places=2)
                self.assertEqual(where, "10, 10")

        self.assertEqual(
            distances.ground_to_ground_via(board(gnd=zones)),
            (None, ""),
        )
        plated = entry(
            "pad", "GND", "F", (0.9, 0.9, 1.1, 1.1), at=[1, 1], name="J1.1"
        )
        self.assertEqual(
            distances.ground_to_ground_via(
                board(gnd=((0.5, 0.5, 10, 10), None), items=[plated])
            ),
            (None, ""),
        )

    def test_fast_track_to_board_edge(self):
        data = board(tracks=[track("USB_DP", "F", 5, 2, 20, 2, w=0.4)])
        value, where = distances.fast_track_to_edge(data)
        self.assertAlmostEqual(value, 1.8, places=2)
        self.assertEqual(where, "USB_DP")

        moved = board(tracks=[track("USB_DP", "F", 5, 3, 20, 3, w=0.4)])
        value, where = distances.fast_track_to_edge(moved)
        self.assertAlmostEqual(value, 2.8, places=2)
        self.assertEqual(where, "USB_DP")

        hole = [rect(10, 10, 20, 20)]
        cutout = board(
            holes=hole, tracks=[track("HUB_CLK", "F", 5, 15, 8, 15, w=0.4)]
        )
        value, where = distances.fast_track_to_edge(cutout)
        self.assertAlmostEqual(value, 1.8, places=2)
        self.assertEqual(where, "HUB_CLK")
        wide = board(
            holes=hole, tracks=[track("HUB_CLK", "F", 5, 15, 8, 15, w=1.0)]
        )
        value, where = distances.fast_track_to_edge(wide)
        self.assertAlmostEqual(value, 1.5, places=2)
        self.assertEqual(where, "HUB_CLK")

        self.assertEqual(
            distances.fast_track_to_edge(
                board(tracks=[track("SIG", "F", 5, 10, 20, 10)])
            ),
            (None, ""),
        )

    def test_other_signal_track_to_board_edge(self):
        data = board(
            tracks=[
                track("EN", "F", 5, 2, 20, 2, w=0.4),
                track("USB_DP", "F", 5, 0.5, 20, 0.5, w=0.4),
                track("+5V", "F", 5, 0.6, 20, 0.6, w=0.4),
                track("GND", "F", 5, 0.7, 20, 0.7, w=0.4),
            ]
        )
        value, where = distances.other_signal_track_to_edge(data)
        self.assertAlmostEqual(value, 1.8, places=2)
        self.assertEqual(where, "EN")

        moved = board(
            tracks=[
                track("EN", "F", 5, 3, 20, 3, w=0.4),
                track("USB_DP", "F", 5, 0.5, 20, 0.5, w=0.4),
            ]
        )
        value, where = distances.other_signal_track_to_edge(moved)
        self.assertAlmostEqual(value, 2.8, places=2)
        self.assertEqual(where, "EN")

        hole = [rect(10, 10, 20, 20)]
        cutout = board(
            holes=hole, tracks=[track("EN", "F", 5, 15, 8, 15, w=0.4)]
        )
        value, where = distances.other_signal_track_to_edge(cutout)
        self.assertAlmostEqual(value, 1.8, places=2)
        self.assertEqual(where, "EN")
        wide = board(
            holes=hole, tracks=[track("EN", "F", 5, 15, 8, 15, w=1.0)]
        )
        value, where = distances.other_signal_track_to_edge(wide)
        self.assertAlmostEqual(value, 1.5, places=2)
        self.assertEqual(where, "EN")

        self.assertEqual(
            distances.other_signal_track_to_edge(
                board(
                    tracks=[
                        track("USB_DP", "F", 5, 10, 20, 10),
                        track("+5V", "F", 5, 12, 20, 12),
                    ]
                )
            ),
            (None, ""),
        )

    def test_track_beside_board_edge(self):
        data = board(
            tracks=[
                track("GND", "F", 5, 0.5, 25, 0.5, w=0.2),
                track_pts("SIG", "F", [(5, 1.05), (15, 1.05), (15, 10)], w=0.2),
            ]
        )
        value, where = distances.track_beside_edge(data)
        self.assertAlmostEqual(value, 10.05, places=2)
        self.assertEqual(where, "SIG")

        cutout = board(
            holes=[rect(10, 10, 20, 20)],
            tracks=[track("CUT", "F", 8.95, 12, 8.95, 18, w=0.2)],
        )
        value, where = distances.track_beside_edge(cutout)
        self.assertAlmostEqual(value, 6.0, places=2)
        self.assertEqual(where, "CUT")

        moved = board(tracks=[track("A", "F", 5, 1.05, 15, 1.05, w=0.2)])
        self.assertEqual(distances.track_beside_edge(moved)[0], 10.0)
        moved = board(tracks=[track("A", "F", 5, 2.05, 15, 2.05, w=0.2)])
        value, where = distances.track_beside_edge(moved)
        self.assertEqual(value, 0.0)
        self.assertEqual(where, "")

        self.assertEqual(
            distances.track_beside_edge(
                board(tracks=[track("GND", "F", 5, 1.05, 15, 1.05)])
            ),
            (None, ""),
        )

    def test_screw_to_antenna(self):
        def screw(name, x, y):
            return entry(
                "pad", "", "F", (x - 0.5, y - 0.5, x + 0.5, y + 0.5), at=[x, y], name=name
            )

        data = board(
            items=[
                screw("H1.", 5, 5),
                screw("H2.", 35, 14),
                screw("H3.", 5, 25),
                screw("H4.", 25, 8),
                screw("H5.", 25, 0.5),
            ]
        )
        value, where = distances.screw_to_antenna(data)
        self.assertAlmostEqual(value, 8.0, places=2)
        self.assertEqual(where, "H4")

        moved = board(
            items=[
                screw("H1.", 5, 5),
                screw("H2.", 35, 14),
                screw("H3.", 5, 25),
                screw("H4.", 25, 12),
                screw("H5.", 25, 0.5),
            ]
        )
        value, where = distances.screw_to_antenna(moved)
        self.assertAlmostEqual(value, 12.0, places=2)
        self.assertEqual(where, "H4")

        h5_near = board(
            items=[
                screw("H1.", 5, 5),
                screw("H2.", 35, 14),
                screw("H3.", 5, 25),
                screw("H4.", 25, 8),
                screw("H5.", 25, -1),
            ]
        )
        value, where = distances.screw_to_antenna(h5_near)
        self.assertAlmostEqual(value, 8.0, places=2)
        self.assertEqual(where, "H4")

        missing = board(
            items=[
                screw("H1.", 5, 5),
                screw("H2.", 35, 14),
                screw("H4.", 25, 8),
            ]
        )
        self.assertEqual(distances.screw_to_antenna(missing), (None, ""))

    def test_part_to_antenna(self):
        def pads(u4, u5=(35, 20, 36, 21)):
            return [
                pad("", "U4.1", u4),
                pad("", "U5.1", u5),
                pad("", "J4.1", (5, 20, 6, 21)),
                pad("", "J2.1", (5, 25, 6, 26)),
            ]

        data = board(items=pads((10, 1, 11, 2)))
        value, where = distances.part_to_antenna(data)
        self.assertAlmostEqual(value, math.sqrt(82), places=2)
        self.assertEqual(where, "U4.1")

        moved = board(items=pads((10, 1, 11, 2), u5=(25, 5, 26, 6)))
        value, where = distances.part_to_antenna(moved)
        self.assertAlmostEqual(value, 5.0, places=2)
        self.assertEqual(where, "U5.1")

        missing = board(items=pads((10, 1, 11, 2))[:-1])
        self.assertEqual(distances.part_to_antenna(missing), (None, ""))

    def test_panel_track_to_antenna(self):
        data = board(
            tracks=[
                track("HUB_DATA", "F", 25, 5, 35, 5, w=0.4),
                track("RGB_CLK", "F", 25, 8, 35, 8, w=0.4),
                track("B2_MCU", "F", 25, 10, 35, 10, w=0.4),
                track("SIG", "F", 25, 1, 35, 1, w=0.4),
            ]
        )
        value, where = distances.panel_track_to_antenna(data)
        self.assertAlmostEqual(value, 4.8, places=2)
        self.assertEqual(where, "HUB_DATA")

        moved = board(
            tracks=[
                track("HUB_DATA", "F", 25, 12, 35, 12, w=0.4),
                track("RGB_CLK", "F", 25, 8, 35, 8, w=0.4),
                track("B2_MCU", "F", 25, 10, 35, 10, w=0.4),
            ]
        )
        value, where = distances.panel_track_to_antenna(moved)
        self.assertAlmostEqual(value, 7.8, places=2)
        self.assertEqual(where, "RGB_CLK")

        for net in ("HUB_X", "RGB_X", "X_MCU"):
            with self.subTest(net=net):
                one = board(tracks=[track(net, "F", 20, 5, 25, 5, w=0.2)])
                value, where = distances.panel_track_to_antenna(one)
                self.assertAlmostEqual(value, 4.9, places=2)
                self.assertEqual(where, net)

        self.assertEqual(
            distances.panel_track_to_antenna(
                board(tracks=[track("SIG", "F", 25, 5, 35, 5)])
            ),
            (None, ""),
        )

    def test_panel_clock_length(self):
        clock = [
            track("HUB_CLK_MCU", "F", 5, 5, 10, 5),
            track("HUB_CLK_BUF", "F", 5, 10, 8, 10),
            track("HUB_CLK", "F", 5, 15, 9, 15),
        ]
        data = board(
            tracks=clock + [track("OTHER", "F", 5, 20, 25, 20)]
        )
        value, where = distances.panel_clock_length(data)
        self.assertAlmostEqual(value, 12.0, places=2)
        self.assertEqual(where, "")

        moved = board(
            tracks=[
                clock[0],
                clock[1],
                track("HUB_CLK", "F", 5, 15, 12, 15),
            ]
        )
        value, where = distances.panel_clock_length(moved)
        self.assertAlmostEqual(value, 15.0, places=2)
        self.assertEqual(where, "")

        for missing in ("HUB_CLK_MCU", "HUB_CLK_BUF", "HUB_CLK"):
            with self.subTest(missing=missing):
                data = board(tracks=[t for t in clock if t["net"] != missing])
                self.assertEqual(distances.panel_clock_length(data), (None, ""))

    def test_panel_driver_to_connector(self):
        def items(u4_box, r17_box=(5, 15, 6, 16)):
            return [
                pad("HUB_B2", "J4.1", (5, 5, 6, 6)),
                pad("HUB_B2", "U4.1", u4_box),
                pad("HUB_C", "J4.2", (5, 10, 6, 11)),
                pad("HUB_C", "R17.1", r17_box),
                pad("OTHER", "J4.3", (5, 20, 6, 21)),
                pad("+3V3", "J4.4", (5, 25, 6, 26)),
                pad("+3V3", "U4.2", (30, 25, 31, 26)),
            ]

        data = board(items=items((8, 5, 9, 6)))
        value, where = distances.panel_driver_to_connector(data)
        self.assertAlmostEqual(value, 4.0, places=2)
        self.assertEqual(where, "HUB_C")

        moved = board(items=items((12, 5, 13, 6)))
        value, where = distances.panel_driver_to_connector(moved)
        self.assertAlmostEqual(value, 6.0, places=2)
        self.assertEqual(where, "HUB_B2")

        u5_only = board(
            items=[
                pad("HUB_B2", "J4.1", (5, 5, 6, 6)),
                pad("HUB_B2", "U4.1", (8, 5, 9, 6)),
                pad("HUB_C", "J4.2", (5, 10, 6, 11)),
                pad("HUB_C", "R17.1", (5, 15, 6, 16)),
                pad("HUB_U5", "J4.3", (5, 20, 6, 21)),
                pad("HUB_U5", "U5.1", (35, 20, 36, 21)),
            ]
        )
        value, where = distances.panel_driver_to_connector(u5_only)
        self.assertAlmostEqual(value, 29.0, places=2)
        self.assertEqual(where, "HUB_U5")

        two_j4 = board(
            items=[
                pad("HUB_T", "J4.1", (5, 5, 6, 6)),
                pad("HUB_T", "J4.2", (30, 5, 31, 6)),
                pad("HUB_T", "U4.1", (8, 5, 9, 6)),
            ]
        )
        value, where = distances.panel_driver_to_connector(two_j4)
        self.assertAlmostEqual(value, 2.0, places=2)
        self.assertEqual(where, "HUB_T")

        missing = board(
            items=[pad("HUB_B2", "U4.1", (8, 5, 9, 6))]
        )
        self.assertEqual(distances.panel_driver_to_connector(missing), (None, ""))

    def test_usb_track_width(self):
        data = board(
            items=[pad("USB_DP", "U4.1", (0, 0, 1, 1))],
            tracks=[
                track("USB_DP", "F", 0, 0.5, 11, 0.5, w=0.4),
                track("USB_DN", "F", 0, 20, 20, 20, w=0.3),
            ],
        )
        value, where = distances.usb_track_width(data)
        self.assertAlmostEqual(value, 9.0, places=2)
        self.assertEqual(where, "USB_DP")

        moved = board(
            items=[pad("USB_DP", "U4.1", (0, 0, 1, 1))],
            tracks=[
                track("USB_DP", "F", 0, 0.5, 15, 0.5, w=0.4),
                track("USB_DN", "F", 0, 20, 20, 20, w=0.3),
            ],
        )
        value, where = distances.usb_track_width(moved)
        self.assertAlmostEqual(value, 13.0, places=2)
        self.assertEqual(where, "USB_DP")

        near = board(
            items=[pad("USB_DN", "U4.2", (20, 19, 21, 20))],
            tracks=[track("USB_DN", "F", 19.5, 19.5, 21.5, 19.5, w=0.2)],
        )
        value, where = distances.usb_track_width(near)
        self.assertEqual(value, 0.0)
        self.assertEqual(where, "")

        narrow_ok = board(tracks=[track("USB_DP", "F", 0, 5, 10, 5, w=0.27)])
        value, where = distances.usb_track_width(narrow_ok)
        self.assertAlmostEqual(value, 10.0, places=2)
        self.assertEqual(where, "USB_DP")

        self.assertEqual(
            distances.usb_track_width(
                board(tracks=[track("SIG", "F", 0, 5, 10, 5, w=0.4)])
            ),
            (None, ""),
        )

    def test_bulk_cap_to_fuse(self):
        c2 = [
            pad("", "C2.1", (9, 10, 11, 12)),
            pad("", "C2.2", (9, 13, 11, 15)),
        ]
        f1 = [
            pad("", "F1.1", (15, 10, 17, 12)),
            pad("", "F1.2", (15, 13, 17, 15)),
        ]
        data = board(items=c2 + f1)
        value, where = distances.bulk_cap_to_fuse(data)
        self.assertAlmostEqual(value, 6.0, places=2)
        self.assertEqual(where, "")

        moved = board(
            items=[
                c2[0],
                pad("", "C2.2", (14, 13, 16, 15)),
                *f1,
            ]
        )
        value, where = distances.bulk_cap_to_fuse(moved)
        self.assertAlmostEqual(value, 3.5, places=2)
        self.assertEqual(where, "")

        self.assertEqual(
            distances.bulk_cap_to_fuse(board(items=c2)),
            (None, ""),
        )

    def test_ground_neck_pieces(self):
        def neck_board(width):
            shape = unary_union(
                [
                    sbox(2, 2, 8, 8),
                    sbox(12, 2, 18, 8),
                    sbox(8, 5 - width / 2, 12, 5 + width / 2),
                ]
            )
            return board(
                gnd=None,
                items=[
                    zone_entry(shape),
                    pad("GND", "C1.2", (4, 4, 6, 6)),
                    pad("GND", "C2.2", (14, 4, 16, 6)),
                ],
            )

        narrow = neck_board(0.2)
        before = copy.deepcopy(narrow)
        self.assertEqual(distances.ground_neck_pieces(narrow), (2, ""))
        self.assertEqual(narrow, before)

        wide = neck_board(0.4)
        before = copy.deepcopy(wide)
        self.assertEqual(distances.ground_neck_pieces(wide), (1, ""))
        self.assertEqual(wide, before)

        self.assertEqual(
            distances.ground_neck_pieces(board(gnd=None)),
            (None, ""),
        )

    def test_small_cap_farther(self):
        bands = {"C7": 4, "C8": 9, "C5": 14, "C4": 19}
        nets = {"C7": "N7", "C8": "N8", "C5": "N5", "C4": "N4"}
        pins = {"C7": "U3.2", "C8": "U3.2", "C5": "U2.3", "C4": "U2.3"}

        def cap_board(pin_x, drop=()):
            items = []
            tracks = []
            for cap in ("C7", "C8", "C5", "C4"):
                if cap in drop:
                    continue
                y = bands[cap]
                net = nets[cap]
                x = pin_x[cap]
                items.append(
                    pad(net, f"{cap}.1", (2, y - 0.5, 3, y + 0.5))
                )
                items.append(
                    pad(net, pins[cap], (x - 0.5, y - 0.5, x + 0.5, y + 0.5))
                )
                tracks.append(track(net, "F", 2.5, y, 22.5, y, w=0.4))
            return board(items=items, tracks=tracks, gnd=None, module=None)

        pin_x = {"C7": 6, "C8": 16, "C5": 16, "C4": 6}
        data = cap_board(pin_x)
        self.assertEqual(distances.small_cap_farther(data), (1, "C5"))

        moved = cap_board(dict(pin_x, C4=20))
        self.assertEqual(distances.small_cap_farther(moved), (0, ""))

        both = cap_board(dict(pin_x, C7=20))
        self.assertEqual(distances.small_cap_farther(both), (2, "C7, C5"))

        missing = cap_board(pin_x, drop=("C7",))
        self.assertEqual(distances.small_cap_farther(missing), (None, ""))

    def test_small_cap_farther_equal_paths(self):
        paths = {"C7": 5.0, "C8": 5.0, "C5": 4.0, "C4": 4.0}
        original = parts.capacitor_paths
        with mock.patch.object(parts, "capacitor_paths", return_value=paths):
            value, where = distances.small_cap_farther(board())
        self.assertEqual((value, where), (2, "C7, C5"))
        self.assertIs(parts.capacitor_paths, original)

    def test_shared_ground_via(self):
        base_x = {
            "C1": 8,
            "C2": 9,
            "C3": 11,
            "C4": 38,
            "C5": 58,
            "C7": 59,
            "C8": 61,
            "C9": 15,
            "C10": 20,
            "C12": 12,
            "C14": 55,
            "C15": 65,
            "C16": 66,
            "C17": 67,
        }

        def cap_board(positions=None, drop=()):
            pos = dict(base_x)
            pos.update(positions or {})
            items = []
            for cap, *_ in parts.CAP_PINS:
                if cap in drop:
                    continue
                x = pos[cap]
                items.append(
                    pad("GND", f"{cap}.2", (x - 0.5, 9.5, x + 0.5, 10.5))
                )
            items.extend(via("GND", 10, 10))
            items.append(
                entry(
                    "pad",
                    "GND",
                    "F",
                    (39.5, 9.5, 40.5, 10.5),
                    at=[40, 10],
                    name="J1.1",
                )
            )
            items.extend(via("GND", 60, 10))
            items.extend(via("+5V", 7.5, 10))
            return board(
                items=items,
                outline=rect(0, 0, 70, 20),
                gnd=None,
                module=None,
            )

        shared_without_c4 = "C1, C2, C3, C5, C7, C8, C9, C10, C12, C14, C15, C16, C17"
        data = cap_board()
        value, where = distances.shared_ground_via(data)
        self.assertEqual(value, 13)
        self.assertEqual(where, shared_without_c4)

        moved = cap_board({"C4": 56})
        value, where = distances.shared_ground_via(moved)
        self.assertEqual(value, 14)
        self.assertEqual(
            where, "C1, C2, C3, C4, C5, C7, C8, C9, C10, C12, C14, C15, C16, C17"
        )

        self.assertEqual(
            distances.shared_ground_via(cap_board(drop=("C10",))),
            (None, ""),
        )

    def test_shared_ground_via_two_caps(self):
        xs = {
            "C1": 10,
            "C2": 20,
            "C3": 30,
            "C4": 40,
            "C5": 50,
            "C7": 60,
            "C8": 70,
            "C9": 80,
            "C10": 90,
            "C12": 100,
            "C14": 110,
            "C15": 120,
            "C16": 130,
            "C17": 140,
        }
        items = [
            pad("GND", f"{cap}.2", (xs[cap] - 0.5, 9.5, xs[cap] + 0.5, 10.5))
            for cap, *_ in parts.CAP_PINS
        ]
        items.extend(via("GND", 15, 10))
        for cap in ("C3", "C5", "C7", "C8", "C9", "C10", "C12", "C14", "C15", "C16", "C17"):
            items.extend(via("GND", xs[cap], 10))
        items.append(
            entry(
                "pad",
                "GND",
                "F",
                (39.8, 9.8, 40.2, 10.2),
                at=[40, 10],
                name="J1.1",
            )
        )
        items.append(
            entry(
                "pad",
                "GND",
                "F",
                (9.8, 9.8, 10.2, 10.2),
                at=[10, 10],
                name="J1.2",
                hole=False,
            )
        )
        items.extend(via("+5V", 20, 10))
        data = board(
            items=items,
            outline=rect(0, 0, 140, 20),
            gnd=None,
            module=None,
        )
        self.assertEqual(distances.shared_ground_via(data), (2, "C1, C2"))

    def test_signal_back_pct(self):
        data = board(
            tracks=[
                track("SIG", "F", 5, 10, 15, 10, w=0.2),
                track("SIG", "B", 5, 20, 10, 20, w=0.2),
            ]
        )
        value, where = distances.signal_back_pct(data)
        self.assertAlmostEqual(value, 100 * 5 / 15, places=2)
        self.assertEqual(where, "")

        moved = board(
            tracks=[
                track("SIG", "F", 5, 10, 15, 10, w=0.2),
                track("SIG", "B", 5, 20, 15, 20, w=0.2),
            ]
        )
        value, where = distances.signal_back_pct(moved)
        self.assertAlmostEqual(value, 50.0, places=2)
        self.assertEqual(where, "")

        self.assertEqual(
            distances.signal_back_pct(board(tracks=[])),
            (None, ""),
        )


if __name__ == "__main__":
    unittest.main()
