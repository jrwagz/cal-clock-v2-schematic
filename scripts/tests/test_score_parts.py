# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Unit tests for score/parts.py."""

import sys
import unittest
from pathlib import Path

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


def entry(kind, net, layer, box, name="", at=None):
    return dict(
        kind=kind,
        net=net,
        layer=layer,
        name=name,
        hole=at is not None,
        at=at,
        polys=[[rect(*box)]],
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
                ("C3", "U2.1"),
                ("C4", "U2.3"),
                ("C5", "U2.3"),
                ("C7", "U3.2"),
                ("C8", "U3.2"),
                ("C9", "U4.20"),
                ("C10", "U5.20"),
                ("C12", "D2.1"),
            ),
        )

    def path(self, copper, layers=("F", "B"), thickness=1.6):
        result = parts.capacitor_paths(
            geometry(copper, layers=layers, thickness=thickness)
        )
        self.assertEqual(list(result), [cap for cap, _ in parts.CAP_PINS])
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
        self.assertEqual(list(result), [cap for cap, _ in parts.CAP_PINS])
        self.assertTrue(all(value is None for value in result.values()))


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

    def test_tie_goes_to_first_reference(self):
        names = [
            {"ref": "U3", "text": [5, 0, 6, 1], "pads": [0, 0, 1, 1]},
            {"ref": "U1", "text": [5, 0, 6, 1], "pads": [0, 0, 1, 1]},
        ]
        result = parts.name_places(geometry(outline=rect(-10, -10, 20, 20), names=names))
        self.assertEqual(result["name_far"][0], "U1")
        self.assertAlmostEqual(result["name_far"][1], 4.0, delta=0.05)


if __name__ == "__main__":
    unittest.main()
