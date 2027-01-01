# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Unit tests for score/parts.py."""

import math
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

try:
    import numpy  # noqa: F401
    import scipy  # noqa: F401
    import shapely  # noqa: F401
except ImportError:
    raise unittest.SkipTest("numpy, scipy or shapely is not installed")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "score"))

import parts  # noqa: E402


def rect(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def entry(kind, net, layer, box, name="", at=None, hole=None):
    return dict(
        kind=kind,
        net=net,
        layer=layer,
        name=name,
        hole=(at is not None) if hole is None else hole,
        at=at,
        polys=[[rect(*box)]],
    )


def thick_line(net, layer, p0, p1, width=0.4):
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    length = math.hypot(dx, dy)
    nx, ny = -dy / length * width / 2, dx / length * width / 2
    corners = [
        [p0[0] + nx, p0[1] + ny],
        [p1[0] + nx, p1[1] + ny],
        [p1[0] - nx, p1[1] - ny],
        [p0[0] - nx, p0[1] - ny],
    ]
    return dict(
        kind="track",
        net=net,
        layer=layer,
        name="",
        hole=False,
        at=None,
        polys=[[corners]],
    )


def via(net, x, y, layers=("F", "B")):
    return [
        entry("via", net, layer, (x - 0.3, y - 0.3, x + 0.3, y + 0.3), at=[x, y])
        for layer in layers
    ]


def base_copper():
    return [
        entry("pad", "+5V", "F", (0, 0, 1, 1), name="C9.1"),
        entry("pad", "GND", "F", (0, 3, 1, 4), name="C9.2"),
    ]


def geometry(copper=(), layers=("F", "B"), thickness=1.6, outline=None, names=()):
    return dict(
        layers=list(layers),
        facing={"F": "B", "B": "F"},
        thickness=thickness,
        outline=rect(0, 0, 10, 10) if outline is None else outline,
        module=None,
        logo=None,
        copper=list(copper),
        tracks=[],
        names=list(names),
    )


class CapacitorPathTests(unittest.TestCase):
    def test_cap_pins(self):
        self.assertEqual(
            parts.CAP_PINS,
            (
                ("C1", "J1.A9", "J1.A12", "U1.2"),
                ("C2", "R18.1", "J2.1"),
                ("C3", "U2.1", "U2.2"),
                ("C4", "U2.3", "U2.2"),
                ("C5", "U2.3", "U2.2"),
                ("C7", "U3.2", "U3.1"),
                ("C8", "U3.2", "U3.1"),
                ("C9", "U4.20", "U4.10"),
                ("C10", "U5.20", "U5.10"),
                ("C12", "D2.1", "D2.3"),
                ("C14", "U7.5", "U7.2"),
                ("C15", "U8.2", "U8.3"),
                ("C16", "U9.9", "U9.8"),
                ("C17", "BZ1.1", "Q1.2"),
            ),
        )

    def test_every_capacitor_is_listed_or_an_exception(self):
        root = Path(__file__).resolve().parents[2]
        refs = set(re.findall(r'"Reference" "(C\d+)"', (root / "calclock.kicad_pcb").read_text()))
        listed = [cap for cap, *_ in parts.CAP_PINS]
        self.assertEqual(sorted(listed + list(parts.NOT_SUPPLY)), sorted(refs))

    def test_listed_pads_match_the_netlist(self):
        """Each capacitor sits between the net of its pin and GND, and each ground pad is on GND."""
        root = Path(__file__).resolve().parents[2]
        lines = [l.split(": ", 1) for l in (root / "netlist-check.txt").read_text().splitlines() if ": " in l]
        net = {pin.strip(): name for name, pins in lines for pin in pins.split(",")}
        for cap, pin, *grounds in parts.CAP_PINS:
            with self.subTest(cap):
                self.assertTrue(grounds)
                self.assertEqual({net[f"{cap}.1"], net[f"{cap}.2"]}, {net[pin], "GND"})
                self.assertEqual({net[g] for g in grounds}, {"GND"})

    def path(self, copper, layers=("F", "B"), thickness=1.6):
        result = parts.capacitor_paths(
            geometry(copper, layers=layers, thickness=thickness)
        )
        self.assertEqual(list(result), [cap for cap, *_ in parts.CAP_PINS])
        return result["C9"]

    def test_straight_path(self):
        got = self.path(
            base_copper()
            + [
                entry("pad", "+5V", "F", (6, 0, 7, 1), name="U4.20"),
                entry("track", "+5V", "F", (1, 0.3, 6, 0.7)),
            ]
        )
        self.assertAlmostEqual(got, 5.0, delta=0.15)

    def test_bent_path(self):
        got = self.path(
            base_copper()
            + [
                entry("pad", "+5V", "F", (6, 5, 7, 6), name="U4.20"),
                entry("track", "+5V", "F", (1, 0.3, 6.7, 0.7)),
                entry("track", "+5V", "F", (6.3, 0.3, 6.7, 5)),
            ]
        )
        self.assertAlmostEqual(got, 9.6, delta=0.15)

    def test_track_stops_short(self):
        got = self.path(
            base_copper()
            + [
                entry("pad", "+5V", "F", (6, 0, 7, 1), name="U4.20"),
                entry("track", "+5V", "F", (1, 0.3, 4, 0.7)),
            ]
        )
        self.assertIsNone(got)

    def test_track_on_other_net(self):
        got = self.path(
            base_copper()
            + [
                entry("pad", "+5V", "F", (6, 0, 7, 1), name="U4.20"),
                entry("track", "GND", "F", (1, 0.3, 6, 0.7)),
            ]
        )
        self.assertIsNone(got)

    def test_diagonal_path_down_right(self):
        got = self.path(
            base_copper()
            + [
                entry("pad", "+5V", "F", (6, 6, 7, 7), name="U4.20"),
                thick_line("+5V", "F", (0.5, 0.5), (6.5, 6.5)),
            ]
        )
        self.assertAlmostEqual(got, 50 * 0.1 * math.sqrt(2), delta=0.15)

    def test_diagonal_path_down_left(self):
        got = self.path(
            base_copper()
            + [
                entry("pad", "+5V", "F", (-6, 6, -5, 7), name="U4.20"),
                thick_line("+5V", "F", (0.5, 0.5), (-5.5, 6.5)),
            ]
        )
        self.assertAlmostEqual(got, 50 * 0.1 * math.sqrt(2), delta=0.15)

    def test_other_net_via_does_not_join_layers(self):
        copper = (
            base_copper()
            + [
                entry("pad", "+5V", "F", (6, 0, 7, 1), name="U4.20"),
                entry("track", "+5V", "F", (1, 0.3, 2.3, 0.7)),
                entry("track", "+5V", "B", (2, 0.3, 6.3, 0.7)),
                *via("OTHER", 2, 0.5),
                *via("+5V", 6, 0.5),
            ]
        )
        self.assertIsNone(self.path(copper))

    def test_at_without_hole_does_not_join_layers(self):
        copper = (
            base_copper()
            + [
                entry("pad", "+5V", "F", (6, 0, 7, 1), name="U4.20"),
                entry(
                    "track", "+5V", "F", (1, 0.3, 2.3, 0.7), at=[2, 0.5], hole=False
                ),
                entry(
                    "track", "+5V", "B", (2, 0.3, 6.3, 0.7), at=[2, 0.5], hole=False
                ),
                *via("+5V", 6, 0.5),
            ]
        )
        self.assertIsNone(self.path(copper))

    def test_cap_and_pin_with_no_common_net(self):
        copper = (
            base_copper()
            + [
                entry("pad", "+3V3", "F", (6, 0, 7, 1), name="U4.20"),
                entry("track", "+5V", "F", (1, 0.3, 3.5, 0.7)),
                entry("track", "+3V3", "F", (3.5, 0.3, 6, 0.7)),
            ]
        )
        self.assertIsNone(self.path(copper))

    def test_starts_from_power_pad_not_closer_ground_pad(self):
        got = self.path(
            base_copper()
            + [
                entry("pad", "+5V", "F", (2, 3, 3, 4), name="U4.20"),
                entry("track", "+5V", "F", (0.3, 1, 0.7, 3.7)),
                entry("track", "+5V", "F", (0.3, 3.3, 2.3, 3.7)),
            ]
        )
        self.assertIsNotNone(got)
        self.assertAlmostEqual(got, 3.6, delta=0.15)

    def test_path_is_rounded_to_one_decimal(self):
        got = self.path(
            base_copper()
            + [
                entry("pad", "+5V", "F", (7, 1, 8, 2), name="U4.20"),
                entry("track", "+5V", "F", (1, 0.3, 6.3, 0.7)),
                thick_line("+5V", "F", (6, 0.5), (7, 1.5)),
            ]
        )
        self.assertIsNotNone(got)
        self.assertEqual(got, round(got, 1))
        self.assertAlmostEqual(got, 6.2, delta=0.15)

    def test_via_between_two_layers(self):
        copper = (
            base_copper()
            + [
                entry("pad", "+5V", "F", (6, 0, 7, 1), name="U4.20"),
                entry("track", "+5V", "F", (1, 0.3, 2.3, 0.7)),
                *via("+5V", 2, 0.5),
                entry("track", "+5V", "B", (2, 0.3, 5, 0.7)),
                *via("+5V", 5, 0.5),
                entry("track", "+5V", "F", (5, 0.3, 6, 0.7)),
            ]
        )
        got = self.path(copper, layers=("F", "B"), thickness=1.6)
        self.assertAlmostEqual(got, 8.2, delta=0.15)

    def test_via_between_four_layers(self):
        layers = ("F", "1", "2", "B")
        copper = (
            base_copper()
            + [
                entry("pad", "+5V", "F", (6, 0, 7, 1), name="U4.20"),
                entry("track", "+5V", "F", (1, 0.3, 2.3, 0.7)),
                *via("+5V", 2, 0.5, layers),
                entry("track", "+5V", "B", (2, 0.3, 5, 0.7)),
                *via("+5V", 5, 0.5, layers),
                entry("track", "+5V", "F", (5, 0.3, 6, 0.7)),
            ]
        )
        got = self.path(copper, layers=layers, thickness=1.6)
        self.assertAlmostEqual(got, 8.2, delta=0.15)

    def test_layers_without_vias_do_not_join(self):
        copper = (
            base_copper()
            + [
                entry("pad", "+5V", "F", (6, 0, 7, 1), name="U4.20"),
                entry("track", "+5V", "F", (1, 0.3, 2.3, 0.7)),
                entry("track", "+5V", "B", (2, 0.3, 5, 0.7)),
                entry("track", "+5V", "F", (5, 0.3, 6, 0.7)),
            ]
        )
        got = self.path(copper)
        self.assertIsNone(got)

    def test_pour_offers_shorter_path(self):
        copper = (
            base_copper()
            + [
                entry("pad", "+5V", "F", (6, 0, 7, 1), name="U4.20"),
                entry("track", "+5V", "F", (0.3, 1, 0.7, 5)),
                entry("track", "+5V", "F", (0.3, 4.6, 6.7, 5)),
                entry("track", "+5V", "F", (6.3, 0, 6.7, 5)),
                entry("zone", "+5V", "F", (1, 0, 6, 1)),
            ]
        )
        got = self.path(copper)
        self.assertAlmostEqual(got, 5.0, delta=0.15)

    def test_no_copper_gives_all_none(self):
        result = parts.capacitor_paths(geometry([]))
        self.assertEqual(list(result), [cap for cap, *_ in parts.CAP_PINS])
        self.assertTrue(all(value is None for value in result.values()))


class TurnedCapTests(unittest.TestCase):
    def caps(self, *copper):
        return parts.turned_caps(geometry(copper))

    def test_pad_in_the_way(self):
        self.assertEqual(
            self.caps(
                entry("pad", "V", "F", (0, 0, 1, 1), name="C12.1"),
                entry("pad", "GND", "F", (2, 0, 3, 1), name="C12.2"),
                entry("pad", "V", "F", (9, 0, 10, 1), name="D2.1"),
            ),
            ["C12"],
        )

    def test_turned_180_is_free(self):
        self.assertEqual(
            self.caps(
                entry("pad", "GND", "F", (0, 0, 1, 1), name="C12.2"),
                entry("pad", "V", "F", (2, 0, 3, 1), name="C12.1"),
                entry("pad", "V", "F", (9, 0, 10, 1), name="D2.1"),
            ),
            [],
        )

    def test_pin_on_another_layer_is_no_pair(self):
        self.assertEqual(
            self.caps(
                entry("pad", "V", "F", (0, 0, 1, 1), name="C12.1"),
                entry("pad", "GND", "F", (2, 0, 3, 1), name="C12.2"),
                entry("pad", "V", "B", (9, 0, 10, 1), name="D2.1"),
            ),
            [],
        )

    def test_pads_without_a_net_are_no_pair(self):
        self.assertEqual(
            self.caps(
                entry("pad", "", "F", (0, 0, 1, 1), name="C12.1"),
                entry("pad", "GND", "F", (2, 0, 3, 1), name="C12.2"),
                entry("pad", "", "F", (9, 0, 10, 1), name="D2.1"),
            ),
            [],
        )

    def test_gap_boundary(self):
        for gap, expected in ((0.19, ["C12"]), (0.21, [])):
            with self.subTest(gap=gap):
                got = self.caps(
                    entry("pad", "V", "F", (0, 0, 1, 1), name="C12.1"),
                    entry("pad", "GND", "F", (2, 0.5 + gap, 3, 1.5 + gap), name="C12.2"),
                    entry("pad", "V", "F", (9, 0, 10, 1), name="D2.1"),
                )
                self.assertEqual(got, expected)

    def test_pad_on_another_layer_does_not_count(self):
        self.assertEqual(
            self.caps(
                entry("pad", "V", "F", (0, 0, 1, 1), name="C12.1"),
                entry("pad", "GND", "B", (2, 0, 3, 1), name="C12.2"),
                entry("pad", "V", "F", (9, 0, 10, 1), name="D2.1"),
            ),
            [],
        )

    def test_missing_pin_and_missing_capacitor(self):
        cap = [
            entry("pad", "V", "F", (0, 0, 1, 1), name="C12.1"),
            entry("pad", "GND", "F", (2, 0, 3, 1), name="C12.2"),
        ]
        pin = [entry("pad", "V", "F", (9, 0, 10, 1), name="D2.1")]
        self.assertEqual(self.caps(*cap), [])
        self.assertEqual(self.caps(*pin), [])

    def test_two_pin_pads_one_free_is_enough(self):
        cap = [
            entry("pad", "V", "F", (0, 0, 1, 1), name="C12.1"),
            entry("pad", "GND", "F", (2, 0, 3, 1), name="C12.2"),
        ]
        blocked = entry("pad", "V", "F", (9, 0, 10, 1), name="D2.1")
        free = entry("pad", "V", "F", (9, 5, 10, 6), name="D2.1")
        self.assertEqual(self.caps(*cap, blocked, free), [])
        self.assertEqual(self.caps(*cap, free, blocked), [])

    def test_order_follows_cap_pins(self):
        copper = [
            entry("pad", "V", "F", (0, 0, 1, 1), name="C12.1"),
            entry("pad", "GND", "F", (2, 0, 3, 1), name="C12.2"),
            entry("pad", "V", "F", (9, 0, 10, 1), name="D2.1"),
            entry("pad", "+3V3", "F", (0, 5, 1, 6), name="C5.1"),
            entry("pad", "GND", "F", (2, 5, 3, 6), name="C5.2"),
            entry("pad", "+3V3", "F", (9, 5, 10, 6), name="U2.3"),
        ]
        self.assertEqual(self.caps(*copper), ["C5", "C12"])


class CapacitorWayTests(unittest.TestCase):
    """C9 with its pin 5 mm to the right. The tests need no other pair."""

    pin = entry("pad", "+5V", "F", (6, 0, 7, 1), name="U4.20")

    def way(self, *copper):
        with mock.patch.object(parts, "CAP_PINS", (("C9", "U4.20", "U4.10"), ("C14", "U7.5", "U7.2"))):
            return parts.capacitor_way(geometry(copper))

    def test_straight_copper(self):
        ratio, where = self.way(*base_copper(), self.pin, entry("track", "+5V", "F", (1, 0.3, 6, 0.7)))
        self.assertAlmostEqual(ratio, 1.0, delta=0.05)
        self.assertEqual(where, "C9 to U4.20")

    def test_detour(self):
        # Up 9 mm, 5 mm to the right and down again: 23 mm and a bit less at the corners, for 5 mm.
        detour = [thick_line("+5V", "F", a, b) for a, b in (((0.8, 1), (0.8, 10)), ((0.8, 10), (6.2, 10)), ((6.2, 10), (6.2, 1)))]
        ratio, where = self.way(*base_copper(), self.pin, *detour)
        self.assertTrue(4.2 < ratio < 4.8, ratio)
        self.assertEqual(where, "C9 to U4.20")

    def test_no_way(self):
        none = None, "C9 has no way to U4.20"
        self.assertEqual(self.way(*base_copper(), self.pin), none)  # no copper between them
        self.assertEqual(self.way(*base_copper(), {**self.pin, "net": "+3V3"}), none)
        self.assertEqual(self.way(*base_copper()), none)  # the capacitor without its chip
        self.assertEqual(self.way(self.pin), none)  # the chip without its capacitor
        self.assertEqual(self.way({**self.pin, "name": "U4.1"}), none)

    def test_a_cut_pair_is_not_hidden_by_a_good_one(self):
        good = [entry("pad", "+3V3", "F", (0, 6, 1, 7), name="C14.1"), entry("pad", "+3V3", "F", (3, 6, 4, 7), name="U7.5"), entry("track", "+3V3", "F", (1, 6.3, 3, 6.7))]
        self.assertEqual(self.way(*base_copper(), self.pin, *good), (None, "C9 has no way to U4.20"))

    def test_a_pair_1_mm_apart(self):
        # Up 4 mm, over and down again, for 1 mm. Most real pairs stand this close: the straight way must not be rounded up.
        near = {**self.pin, "polys": [[rect(2, 0, 3, 1)]]}
        detour = [thick_line("+5V", "F", a, b) for a, b in (((0.8, 1), (0.8, 5)), ((0.8, 5), (2.2, 5)), ((2.2, 5), (2.2, 1)))]
        copper = [*base_copper(), near, *detour]
        way = parts.capacitor_paths(geometry(copper))["C9"]
        self.assertTrue(7.5 < way < 9.5, way)
        self.assertEqual(self.way(*copper), (way, "C9 to U4.20"))

    def test_pads_that_touch_or_overlap(self):
        for x in (1, 0.5):
            with self.subTest(x=x):
                copper = [*base_copper(), {**self.pin, "polys": [[rect(x, 0, x + 1, 1)]]}]
                ratio, where = self.way(*copper)
                self.assertTrue(0 <= ratio <= 1, ratio)
                self.assertEqual(where, "C9 to U4.20")
                with mock.patch.object(parts, "CAP_PINS", (("C9", "U4.20", "U4.10"),)):
                    self.assertEqual(parts.capacitor_way(geometry(copper), {"C9": 0.4})[0], 4.0)  # 0.4 mm over a CELL of 0.1

    def test_the_straight_way_starts_at_the_supply_pad(self):
        # The ground pad stands 2 mm from the pin, the supply pad 5 mm.
        supply = entry("pad", "+5V", "F", (0, 0, 1, 1), name="C9.1")
        ground = entry("pad", "GND", "F", (3, 0, 4, 1), name="C9.2")
        ratio, _ = self.way(supply, ground, self.pin, entry("track", "+5V", "F", (1, 0.3, 6, 0.7)))
        self.assertAlmostEqual(ratio, 1.0, delta=0.05)

    def test_the_worst_pair_counts(self):
        straight = [entry("pad", "+3V3", "F", (0, 12, 1, 13), name="C14.1"), entry("pad", "+3V3", "F", (3, 12, 4, 13), name="U7.5"), entry("track", "+3V3", "F", (1, 12.3, 3, 12.7))]
        detour = [thick_line("+5V", "F", a, b) for a, b in (((0.8, 1), (0.8, 10)), ((0.8, 10), (6.2, 10)), ((6.2, 10), (6.2, 1)))]
        ratio, where = self.way(*base_copper(), self.pin, *detour, *straight)
        self.assertGreater(ratio, 4)
        self.assertEqual(where, "C9 to U4.20")

    def test_nothing_to_measure(self):
        self.assertEqual(self.way(), (None, None))


class GroundViaTests(unittest.TestCase):
    pour = entry("zone", "GND", "F", (0.5, 3.2, 9, 3.8))  # joins the two pads and every via between them

    def far(self, *copper):
        with mock.patch.object(parts, "CAP_PINS", (("C9", "U4.20", "U4.10"),)):
            return parts.ground_via(geometry([*base_copper(), entry("pad", "GND", "F", (6, 3, 7, 4), name="U4.10"), self.pour, *copper]))

    def test_farthest_pad_from_its_edge_to_the_middle_of_the_nearest_via(self):
        self.assertEqual(self.far(*via("GND", 1.5, 3.5), *via("GND", 7.8, 3.5)), [0.8, "U4.10"])
        self.assertEqual(self.far(*via("GND", 1.9, 3.5), *via("GND", 7.8, 3.5)), [0.9, "C9.2"])

    def test_other_nets_other_layers_and_pads_without_a_hole_do_not_count(self):
        near = [entry("via", "GND", "B", (1.2, 3.2, 1.8, 3.8), at=[1.5, 3.5]), *via("+5V", 1.5, 3.5), entry("pad", "GND", "F", (1, 3, 2, 4), name="R1.2")]
        self.assertEqual(self.far(*near, *via("GND", 3, 3.5), *via("GND", 7.8, 3.5)), [2.0, "C9.2"])

    def test_skip_only_a_wholly_absent_pair(self):
        pairs = (("C9", "U4.20", "U4.10"), ("C14", "U7.5", "U7.2"))
        pads = [*base_copper(), entry("pad", "GND", "F", (6, 3, 7, 4), name="U4.10"), self.pour,
                *via("GND", 1.5, 3.5), *via("GND", 7.8, 3.5)]
        with mock.patch.object(parts, "CAP_PINS", pairs):
            self.assertEqual(parts.ground_via(geometry(pads)), [0.8, "U4.10"])
            for name in ("C14.1", "U7.5"):
                lone = entry("pad", "+5V", "F", (8, 1, 9, 2), name=name)
                self.assertIsNone(parts.ground_via(geometry([*pads, lone])))
            self.assertIsNone(parts.ground_via(geometry([])))

    def test_j2_return_on_current_and_historical_boards(self):
        with mock.patch.object(parts, "CAP_PINS", (("C2", "R18.1", "J2.1"),)):
            copper = [entry("pad", "GND", "F", (1, 3, 2, 4), name="C2.2"),
                      entry("pad", "+5V", "F", (2, 1, 3, 2), name="R18.1"), *via("GND", 1.5, 3.5), self.pour]
            def measure(*pins):
                pads = [entry("pad", "GND", "F", (6, 3, 7, 4), name=f"J2.{i}") for i in pins]
                return parts.ground_via(geometry(copper + pads))
            self.assertEqual(measure(1, 2), [4.5, "J2.1"])
            # C2 serves R18 but its return is on J2. Both ground pads survive loss of R18.
            shunt = copper.pop(1)
            self.assertIsNone(measure(1, 2))
            copper.insert(1, shunt)
            self.assertEqual(measure(3, 4), [4.5, "J2.3"])
            self.assertIsNone(measure(3))

    def test_nothing_to_measure(self):
        self.assertEqual(self.far(), [None, "C9.2 has no joined ground via"])
        for lost in ("C9.2", "U4.10"):
            copper = [*base_copper(), entry("pad", "GND", "F", (6, 3, 7, 4), name="U4.10"), *via("GND", 1.5, 3.5), self.pour]
            with mock.patch.object(parts, "CAP_PINS", (("C9", "U4.20", "U4.10"),)):
                self.assertIsNone(parts.ground_via(geometry([e for e in copper if e["name"] != lost])))


class JoinedViaTests(unittest.TestCase):
    """C2.2 is 2 x 2 mm at (4, 4). Each case adds copper and vias round it."""

    pad = entry("pad", "GND", "F", (4, 4, 6, 6), name="C2.2")
    track = entry("track", "GND", "F", (5.8, 4.8, 8, 5.2))  # from the pad to (8, 5)
    scrap = entry("zone", "GND", "F", (6.6, 1.6, 7.4, 2.4))  # round (7, 2), joined to nothing

    def count(self, *copper):
        return parts.ground_vias(geometry(copper))

    def near(self, *copper):
        with mock.patch.object(parts, "CAP_PINS", (("C2", "R18.1"),)):
            return parts.ground_via(geometry([self.pad, entry("pad", "+5V", "F", (0, 0, 1, 1), name="R18.1"), *copper]))

    def test_a_track_a_pour_or_the_pad_itself_joins(self):
        pour = entry("zone", "GND", "F", (5.5, 4, 8, 6))
        self.assertEqual(self.count(self.pad, self.track, *via("GND", 8, 5)), (1, "C2.2"))
        self.assertEqual(self.count(self.pad, pour, *via("GND", 7, 5)), (1, "C2.2"))
        self.assertEqual(self.count(self.pad, *via("GND", 6.2, 5)), (1, "C2.2"))  # half in the pad
        self.assertEqual(self.near(self.track, *via("GND", 8, 5)), [2.0, "C2.2"])

    def test_a_via_on_its_own_scrap_does_not_count(self):
        # (7, 2) is 2.24 from the pad, (9.5, 5) is 3.5: the nearer one must not hide the farther one.
        far = entry("track", "GND", "F", (5.8, 4.8, 9.5, 5.2))
        self.assertEqual(self.count(self.pad, self.scrap, *via("GND", 7, 2)), (0, "C2.2"))
        self.assertEqual(self.near(self.scrap, *via("GND", 7, 2)), [None, "C2.2 has no joined ground via"])
        self.assertEqual(self.near(self.scrap, *via("GND", 7, 2), far, *via("GND", 9.5, 5)), [3.5, "C2.2"])
        self.assertEqual(self.count(self.pad, self.scrap, *via("GND", 7, 2), far, *via("GND", 9.5, 5)), (1, "C2.2"))

    def test_a_via_joined_on_the_back_only_does_not_count(self):
        back = entry("zone", "GND", "B", (0, 0, 10, 10))
        joined = (self.track, *via("GND", 8, 5))
        self.assertEqual(self.count(self.pad, back, self.scrap, *via("GND", 7, 2)), (0, "C2.2"))
        self.assertEqual(self.count(self.pad, back, *joined, self.scrap, *via("GND", 7, 2)), (1, "C2.2"))

    def test_the_gap_of_the_board_rules_does_not_join(self):
        # 0.2 mm is our clearance.
        self.assertEqual(self.count(self.pad, *via("GND", 6.5, 5)), (0, "C2.2"))

    def test_other_nets_do_not_count(self):
        self.assertEqual(self.count(self.pad, self.track, *via("+5V", 8, 5)), (0, "C2.2"))

    def test_two_vias_in_one_hole_are_one(self):
        self.assertEqual(self.count(self.pad, self.track, *via("GND", 8, 5), *via("GND", 8, 5)), (1, "C2.2"))
        self.assertEqual(self.count(self.pad, self.track, *via("GND", 8, 5), *via("GND", 7, 5)), (2, "C2.2"))

    def test_the_pad_with_the_fewest_and_all_that_share_it(self):
        pads = [entry("pad", "GND", "F", (x, 8, x + 1, 9), name=n) for x, n in ((0, "D1.2"), (3, "U4.10"), (6, "U4.19"))]
        two = (self.track, *via("GND", 8, 5), *via("GND", 7, 5))
        one = [via("GND", x, 8.5) for x in (0.5, 3.5, 6.5)]
        self.assertEqual(self.count(self.pad, *two, *pads, *one[0], *one[1], *one[2]), (1, "D1.2, U4.10, U4.19"))
        self.assertEqual(self.count(self.pad, *two, *pads, *one[0], *one[1]), (0, "U4.19"))

    def test_a_part_that_is_missing_is_no_finding(self):
        two = (self.pad, self.track, *via("GND", 8, 5), *via("GND", 7, 5))
        self.assertEqual(self.count(*two), (2, "C2.2"))  # no D1, U4 and U5 here
        self.assertEqual(self.count(entry("pad", "GND", "F", (0, 0, 1, 1), name="R1.2")), (None, None))

    def test_a_part_that_lost_its_ground_pad_has_none(self):
        two = (self.pad, self.track, *via("GND", 8, 5), *via("GND", 7, 5))
        self.assertEqual(self.count(*two, entry("pad", "+5V", "F", (0, 0, 1, 1), name="D1.1")), (0, "D1.2"))
        self.assertEqual(self.count(*two, entry("pad", "+5V", "F", (0, 0, 1, 1), name="D1.2")), (0, "D1.2"))

    def test_the_pads(self):
        self.assertEqual(parts.VIA_PADS, ("C2.2", "C9.2", "D1.2", "U4.10", "U4.19", "U5.10", "U5.19"))
        nets = (Path(__file__).resolve().parents[2] / "netlist-check.txt").read_text()
        ground = re.search(r"(?m)^GND\b.*(?:\n[ \t]+.*)*", nets)[0]
        for name in parts.VIA_PADS:
            self.assertRegex(ground, rf"(?<![\w.]){re.escape(name)}(?![\w.])")


class NamePlaceTests(unittest.TestCase):
    def test_name_in_notch_is_off_board(self):
        outline = [[0, 0], [10, 0], [10, 4], [4, 4], [4, 10], [0, 10]]
        names = [
            {"ref": "U1", "text": [1, 1, 2, 2], "pads": [1, 1, 2, 2]},
            {"ref": "U3", "text": [5, 5, 7, 6], "pads": [5, 5, 7, 6]},
        ]
        result = parts.name_places(geometry(outline=outline, names=names))
        self.assertEqual(result["names_off"], ["U3"])

    def test_name_slightly_over_edge_is_not_off(self):
        names = [
            {"ref": "U1", "text": [-0.005, 2, 2, 3], "pads": [0, 2, 2, 3]},
            {"ref": "U2", "text": [-0.02, 5, 2, 6], "pads": [0, 5, 2, 6]},
        ]
        result = parts.name_places(geometry(names=names))
        self.assertEqual(result["names_off"], ["U2"])

    def test_name_overlapping_pads_has_zero_distance(self):
        names = [{"ref": "U1", "text": [0, 0, 2, 2], "pads": [1, 1, 3, 3]}]
        result = parts.name_places(geometry(names=names))
        self.assertEqual(result["name_far"][0], "U1")
        self.assertAlmostEqual(result["name_far"][1], 0.0, delta=0.05)

    def test_diagonal_gap_uses_straight_distance(self):
        names = [{"ref": "R1", "text": [4, 5, 5, 6], "pads": [0, 0, 1, 1]}]
        result = parts.name_places(geometry(names=names))
        self.assertEqual(result["name_far"][0], "R1")
        self.assertAlmostEqual(result["name_far"][1], 5.0, delta=0.05)

    def test_no_names(self):
        result = parts.name_places(geometry(names=[]))
        self.assertIsNone(result["name_far"])
        self.assertEqual(result["names_off"], [])

    def test_name_in_a_window_is_off_board(self):
        names = [
            {"ref": "U1", "text": [1, 1, 2, 2], "pads": [1, 1, 2, 2]},
            {"ref": "U3", "text": [5, 5, 6, 6], "pads": [5, 5, 6, 6]},  # in the window
            {"ref": "U4", "text": [7, 5, 9, 6], "pads": [7, 5, 9, 6]},  # partly in it
        ]
        result = parts.name_places(geometry(names=names) | {"holes": [rect(4, 4, 8, 8)]})
        self.assertEqual(result["names_off"], ["U3", "U4"])

    def test_tie_goes_to_first_reference(self):
        names = [
            {"ref": "U3", "text": [5, 0, 6, 1], "pads": [0, 0, 1, 1]},
            {"ref": "U1", "text": [5, 0, 6, 1], "pads": [0, 0, 1, 1]},
        ]
        result = parts.name_places(geometry(outline=rect(-10, -10, 20, 20), names=names))
        self.assertEqual(result["name_far"][0], "U1")
        self.assertAlmostEqual(result["name_far"][1], 4.0, delta=0.05)

    def test_name_side_distances(self):
        cases = (
            ("right", [2, 0, 3, 1], 1.0),
            ("left", [-3, 0, -2, 1], 2.0),
            ("below", [0, 4, 1, 5], 3.0),
            ("above", [0, -5, 1, -4], 4.0),
        )
        for side, text_box, expected in cases:
            with self.subTest(side=side):
                names = [{"ref": "U1", "text": text_box, "pads": [0, 0, 1, 1]}]
                result = parts.name_places(
                    geometry(outline=rect(-10, -10, 20, 20), names=names)
                )
                self.assertEqual(result["name_far"][0], "U1")
                self.assertAlmostEqual(result["name_far"][1], expected, delta=0.05)

    def test_farther_name_wins_in_both_orders(self):
        near = {"ref": "U1", "text": [3, 0, 4, 1], "pads": [0, 0, 1, 1]}
        far = {"ref": "U2", "text": [6, 0, 7, 1], "pads": [0, 0, 1, 1]}
        result = parts.name_places(geometry(names=[near, far]))
        self.assertEqual(result["name_far"][0], "U2")
        self.assertAlmostEqual(result["name_far"][1], 5.0, delta=0.05)
        far_first = {"ref": "U1", "text": [6, 0, 7, 1], "pads": [0, 0, 1, 1]}
        near_later = {"ref": "U2", "text": [3, 0, 4, 1], "pads": [0, 0, 1, 1]}
        result = parts.name_places(geometry(names=[far_first, near_later]))
        self.assertEqual(result["name_far"][0], "U1")
        self.assertAlmostEqual(result["name_far"][1], 5.0, delta=0.05)

    def test_name_distance_is_rounded(self):
        names = [{"ref": "U1", "text": [3.36, 0, 4.36, 1], "pads": [0, 0, 1, 1]}]
        result = parts.name_places(geometry(names=names))
        self.assertEqual(result["name_far"], ["U1", 2.4])

    def test_names_off_are_sorted(self):
        names = [
            {"ref": "U3", "text": [11, 1, 12, 2], "pads": [1, 1, 2, 2]},
            {"ref": "U1", "text": [12, 1, 13, 2], "pads": [1, 1, 2, 2]},
        ]
        result = parts.name_places(geometry(names=names))
        self.assertEqual(result["names_off"], ["U1", "U3"])


if __name__ == "__main__":
    unittest.main()
