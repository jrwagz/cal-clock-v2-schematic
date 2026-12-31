# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Ten decisions held by the text of calclock.kicad_pcb and calclock.kicad_pro. Needs no KiCad.

Each function takes the parsed board, or the parsed project dict for usb_class, and returns the rules it breaks.
"""

import copy
import fnmatch
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from sexpr import kids, props, sexpr  # noqa: E402

THROUGH_HOLE = {"J2": "panel current", "J4": "hand-soldered on the back"}

# Parts that have a twin with the same pads and another pin order, gain, memory, speed or limit. A change needs the owner's
# yes. After the fitted part: its substitutes without any other change, read from datasheets (cost/requirements.yaml).
DECIDED = {
    "U1": {"C7519", "C2969755"},
    "D1": {"C193402", "C151296"},  # 5 V standoff: one for 3.3 V conducts all the time
    "F1": {"C136349", "C163127", "C187596", "C2937379"},  # 4 A
    "U2": {"C460314", "C500795"},  # AP2114HA: the plain AP2114H puts 5 V on GND
    "U3": {"C2913204", "C2913205"},  # 2 MB quad PSRAM: with 8 MB, GPIO35 to 37 are lost
    # 28 ns at most: the TI part is slower. AHCT has faster edges, and so may C55073441 (MDD): 6 ns at most, the fitted part 15.
    # Nobody has calculated its noise on this board, so it is not in the list, although its delay is shorter.
    "U4": {"C5979", "C7582"},
    "U5": {"C5979", "C7582"},
    "U7": {"C2059691", "C192764"},  # 50 V/V, pinout A: A1 has another gain, B2 another pin order
    "R18": {"C188070"},  # 10 mohm: the current limit is calculated from it
}
# Smallest drill, mm: the size in use. The pins of a connector with a footprint of our own must still go in.
DRILL = {"J2": 1.7, "J4": 1.0}
# What the release notes tell us to order. Decided: HASL with lead, black mask (docs/design-decisions.md, Board, fab, and parts standards).
FINISH = "HAL SnPb"
MASK = {"F.Mask": "Black", "B.Mask": "Black"}


def board_name(board):
    count = 0
    for text in kids(board, "gr_text"):
        layer = kids(text, "layer")
        if (
            len(text) > 1
            and text[1] == "CalClock V2"
            and layer
            and len(layer[0]) > 1
            and layer[0][1] == "F.SilkS"
        ):
            count += 1
    if count == 1:
        return []
    return [f'{count} texts "CalClock V2" on F.SilkS, need 1']


def part_names(board):
    out = []
    for footprint in kids(board, "footprint"):
        ref = props(footprint).get("Reference", "missing")
        if re.fullmatch(r"(?:TP|H|FID)\d+", ref):
            continue
        prop = next(
            (p for p in kids(footprint, "property") if len(p) > 1 and p[1] == "Reference"),
            None,
        )
        hidden = bool(prop) and any(
            len(h) > 1 and h[1] == "yes" for h in kids(prop, "hide")
        )
        layer = kids(prop, "layer") if prop else []
        visible = (
            bool(layer)
            and len(layer[0]) > 1
            and layer[0][1] in ("F.SilkS", "B.SilkS")
            and not hidden
        )
        if not visible:
            out.append(f"{ref}: name is not printed")
    return sorted(out)


def through_hole(board):
    out = []
    for footprint in kids(board, "footprint"):
        tokens = [token for attr in kids(footprint, "attr") for token in attr[1:]]
        if "through_hole" in tokens and "dnp" not in tokens:
            ref = props(footprint).get("Reference", "missing")
            if ref not in THROUGH_HOLE:
                out.append(f"{ref}: through-hole part, add the reason to THROUGH_HOLE")
    return sorted(out)


def decided_parts(board):
    have = {props(f).get("Reference"): props(f).get("LCSC") for f in kids(board, "footprint")}
    return [
        f"{ref}: {have[ref]} is not the decided part, {' or '.join(sorted(want))}. Another part needs the owner's yes, and its data sheet "
        "read for pin order, gain and limits. A new line in DECIDED alone is no check"
        for ref, want in DECIDED.items()
        if ref in have and have[ref] not in want
    ]


def drills(board):
    out = []
    for f in kids(board, "footprint"):
        ref = props(f).get("Reference")
        sizes = {float(kids(p, "drill")[0][1]) for p in kids(f, "pad")} if ref in DRILL else ()
        out += [f"{ref}: drill of {d:g} mm, needs {DRILL[ref]:g}" for d in sorted(sizes) if d < DRILL[ref]]
    return out


def heat_paste(board):
    """The paste under the module is nine windows without a pad number, so no net check sees them go."""
    n = sum(p[1] == "" and "F.Paste" in kids(p, "layers")[0] for f in kids(board, "footprint") if props(f).get("Reference") == "U3" for p in kids(f, "pad"))
    return [] if n >= 9 else [f"U3: {n} windows of solder paste under the module, need 9"]


def heat_holes(board):
    u3 = next(
        (f for f in kids(board, "footprint") if props(f).get("Reference") == "U3"),
        None,
    )
    if u3 is None:
        return ["U3: not on the board"]
    drills = []
    for pad in kids(u3, "pad"):
        if len(pad) > 2 and pad[1] == "41" and pad[2] == "thru_hole":
            drill = kids(pad, "drill")
            drills.append(
                drill[0][1] if drill and len(drill[0]) > 1 else "missing"
            )
    if not drills:
        return ["U3: no heat hole in pad 41"]
    bad = {}
    for raw in drills:
        if raw == "missing":
            bad[("missing", None)] = "missing"
            continue
        try:
            value = float(raw)
        except (TypeError, ValueError):
            bad[("bad", raw)] = raw
            continue
        if not 0.2 <= value <= 0.3:
            bad[("value", value)] = f"{value:g}"
    return sorted(
        f"U3: heat hole of {diameter} mm, need 0.2 to 0.3"
        for diameter in bad.values()
    )


def usb_class(project):
    net_settings = project.get("net_settings") if isinstance(project, dict) else None
    if not isinstance(net_settings, dict):
        return ["USB: no net class"]
    classes = net_settings.get("classes")
    usb = None
    if isinstance(classes, list):
        usb = next(
            (
                c
                for c in classes
                if isinstance(c, dict) and c.get("name") == "USB"
            ),
            None,
        )
    if usb is None:
        return ["USB: no net class"]
    out = []
    for key in ("track_width", "diff_pair_width"):
        value = usb.get(key, "missing")
        ok = (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and abs(value - 0.3) < 1e-9
        )
        if not ok:
            out.append(f"USB: {key} is {value}, need 0.3")
    patterns = []
    raw_patterns = net_settings.get("netclass_patterns")
    if isinstance(raw_patterns, list):
        for entry in raw_patterns:
            if isinstance(entry, dict) and entry.get("netclass") == "USB":
                pattern = entry.get("pattern")
                if isinstance(pattern, str):
                    patterns.append(pattern)
    for net in ("USB_DP", "USB_DN"):
        if not any(fnmatch.fnmatchcase(net, pattern) for pattern in patterns):
            out.append(f"{net}: not in net class USB")
    return sorted(out)


def core(board):
    setups = kids(board, "setup")
    stackups = kids(setups[0], "stackup") if setups else []
    layers = kids(stackups[0], "layer") if stackups else []
    cores = [
        layer
        for layer in layers
        if any(len(t) > 1 and t[1] == "core" for t in kids(layer, "type"))
    ]
    if len(cores) != 1:
        return [f"core: {len(cores)} core layers, need 1"]
    layer = cores[0]
    out = []
    for key, want, text in (
        ("thickness", 1.51, "1.51"),
        ("epsilon_r", 4.4, "4.4"),
    ):
        prop = kids(layer, key)
        value = prop[0][1] if prop and len(prop[0]) > 1 else "missing"
        ok = False
        if value != "missing":
            try:
                ok = abs(float(value) - want) < 1e-9
            except (TypeError, ValueError):
                ok = False
        if not ok:
            out.append(f"core: {key} is {value}, need {text}")
    return sorted(out)


def finish(board):
    """The surface finish and the colour of the solder mask in the stackup."""
    stackup = [s for setup in kids(board, "setup") for s in kids(setup, "stackup")]
    value = lambda node, key: next((k[1] for k in kids(node, key) if len(k) > 1), "missing")
    found = [value(s, "copper_finish") for s in stackup] or ["missing"]
    out = [f"finish: {f}, need {FINISH}" for f in found if f != FINISH]
    colours = {layer[1]: value(layer, "color") for s in stackup for layer in kids(s, "layer") if len(layer) > 1}
    return out + [f"{name}: {colours.get(name, 'missing')}, need {want}" for name, want in MASK.items() if colours.get(name) != want]


MISSING = object()


def small_board(*nodes):
    return sexpr("(kicad_pcb\n" + "\n".join(nodes) + "\n)\n")


def ref_footprint(ref, layer="F.SilkS", hidden=False, attr=(), board_layer="F.Cu"):
    hide = " (hide yes)" if hidden else ""
    attr_node = f" (attr {' '.join(attr)})" if attr else ""
    return (
        f'  (footprint "Test:Part" (layer "{board_layer}"){attr_node}\n'
        f'    (property "Reference" "{ref}" (layer "{layer}"){hide})\n'
        "  )"
    )


def heat_board(*pads, ref="U3"):
    pad_nodes = "\n".join(f"    {pad}" for pad in pads)
    return small_board(
        f'  (footprint "Test:Part"\n'
        f'    (property "Reference" "{ref}" (layer "F.SilkS"))\n'
        f"{pad_nodes}\n"
        "  )"
    )


def small_project(
    track_width=0.3,
    diff_pair_width=0.3,
    pattern="USB_D?",
    usb=True,
):
    classes = [{"name": "Default", "track_width": 0.25, "diff_pair_width": 0.2}]
    if usb:
        usb_data = {"name": "USB"}
        if track_width is not MISSING:
            usb_data["track_width"] = track_width
        if diff_pair_width is not MISSING:
            usb_data["diff_pair_width"] = diff_pair_width
        classes.append(usb_data)
    patterns = []
    if pattern is not None:
        patterns.append({"netclass": "USB", "pattern": pattern})
    return {
        "net_settings": {
            "classes": classes,
            "netclass_patterns": patterns,
        }
    }


def stackup_board(
    thickness="1.51",
    epsilon_r="4.4",
    core_type="core",
    layers=None,
):
    if layers is None:
        fields = f'(layer "dielectric 1" (type "{core_type}")'
        if thickness is not MISSING:
            fields += f" (thickness {thickness})"
        if epsilon_r is not MISSING:
            fields += f" (epsilon_r {epsilon_r})"
        fields += ")"
        layers = [fields]
    stackup = "(stackup " + " ".join(layers) + ")" if layers else "(stackup)"
    return small_board(f"  (setup {stackup})")


class DesignFiles:
    board = sexpr((ROOT / "calclock.kicad_pcb").read_text())
    project = json.loads((ROOT / "calclock.kicad_pro").read_text())


class BoardFileTests(unittest.TestCase):
    def test_real_files_follow_all_ten_rules(self):
        self.assertEqual(board_name(DesignFiles.board), [])
        self.assertEqual(part_names(DesignFiles.board), [])
        self.assertEqual(through_hole(DesignFiles.board), [])
        self.assertEqual(decided_parts(DesignFiles.board), [])
        self.assertEqual(drills(DesignFiles.board), [])
        self.assertEqual(heat_paste(DesignFiles.board), [])
        self.assertEqual(heat_holes(DesignFiles.board), [])
        self.assertEqual(usb_class(DesignFiles.project), [])
        self.assertEqual(core(DesignFiles.board), [])
        self.assertEqual(finish(DesignFiles.board), [])


class PlantedPartTests(unittest.TestCase):
    text = (ROOT / "calclock.kicad_pcb").read_text()

    def test_finds_a_twin_part(self):
        for ref, want in DECIDED.items():
            lcsc = next(props(f)["LCSC"] for f in kids(DesignFiles.board, "footprint") if props(f).get("Reference") == ref)
            found = decided_parts(sexpr(self.text.replace(f'"LCSC" "{lcsc}"', '"LCSC" "C1"')))
            mine = [f for f in found if f.startswith(f"{ref}: C1 is not the decided part, {' or '.join(sorted(want))}.")]
            self.assertEqual(len(mine), 1, found)
            self.assertIn("needs the owner's yes, and its data sheet", mine[0])

    def test_finds_the_buffer_without_a_noise_calculation(self):
        found = decided_parts(sexpr(self.text.replace('"LCSC" "C5979"', '"LCSC" "C55073441"')))
        self.assertEqual([f.split(" is not")[0] for f in found], ["U4: C55073441", "U5: C55073441"])

    def test_finds_another_finish_or_mask(self):
        plant = lambda old, new: finish(sexpr(self.text.replace(old, new)))
        self.assertEqual(plant('(copper_finish "HAL SnPb")', '(copper_finish "ENIG")'), ["finish: ENIG, need HAL SnPb"])
        self.assertEqual(plant('(copper_finish "HAL SnPb")', ""), ["finish: missing, need HAL SnPb"])
        self.assertEqual(plant('(color "Black")', '(color "Green")'), ["F.Mask: Green, need Black", "B.Mask: Green, need Black"])
        front, back = self.text.split('(layer "B.Mask"', 1)
        one_side = front + '(layer "B.Mask"' + back.replace('(color "Black")', '(color "Green")', 1)
        self.assertEqual(finish(sexpr(one_side)), ["B.Mask: Green, need Black"])
        self.assertEqual(len(finish(small_board())), 3)

    def test_finds_lost_paste(self):
        self.assertEqual(heat_paste(sexpr(self.text.replace('"F.Paste"', '"F.Mask"'))), ["U3: 0 windows of solder paste under the module, need 9"])

    def test_finds_a_small_drill(self):
        self.assertEqual(drills(sexpr(self.text.replace("(drill 1.7)", "(drill 1.4)"))), ["J2: drill of 1.4 mm, needs 1.7"])
        self.assertIn("J4: drill of 0.8 mm, needs 1", drills(sexpr(self.text.replace("(drill 1)", "(drill 0.8)"))))


class BoardNameTests(unittest.TestCase):
    def test_small_board_is_clean(self):
        self.assertEqual(
            board_name(small_board('  (gr_text "CalClock V2" (layer "F.SilkS"))')),
            [],
        )

    def test_finds_mistakes(self):
        cases = [
            ("zero", small_board(), ['0 texts "CalClock V2" on F.SilkS, need 1']),
            (
                "two",
                small_board(
                    '  (gr_text "CalClock V2" (layer "F.SilkS"))',
                    '  (gr_text "CalClock V2" (layer "F.SilkS"))',
                ),
                ['2 texts "CalClock V2" on F.SilkS, need 1'],
            ),
            (
                "back silk",
                small_board('  (gr_text "CalClock V2" (layer "B.SilkS"))'),
                ['0 texts "CalClock V2" on F.SilkS, need 1'],
            ),
            (
                "contains the name",
                small_board('  (gr_text "CalClock V2!" (layer "F.SilkS"))'),
                ['0 texts "CalClock V2" on F.SilkS, need 1'],
            ),
        ]
        for name, board, want in cases:
            with self.subTest(name):
                self.assertEqual(board_name(board), want)


class PartNameTests(unittest.TestCase):
    def test_small_board_is_clean(self):
        board = small_board(
            ref_footprint("R1"),
            ref_footprint("U1", "B.SilkS", board_layer="B.Cu"),
            ref_footprint("TP1", hidden=True),
            ref_footprint("H1", hidden=True),
            ref_footprint("FID1", hidden=True),
        )
        self.assertEqual(part_names(board), [])

    def test_finds_mistakes(self):
        for ref in ("R1", "J1", "FIDO1"):
            with self.subTest(hidden=ref):
                board = small_board(ref_footprint(ref, hidden=True))
                self.assertEqual(part_names(board), [f"{ref}: name is not printed"])
        for ref in ("TP1", "H1", "FID1"):
            with self.subTest(hidden=ref):
                board = small_board(ref_footprint(ref, hidden=True))
                self.assertEqual(part_names(board), [])
        self.assertEqual(
            part_names(
                small_board(
                    ref_footprint("R2", hidden=True),
                    ref_footprint("R1", hidden=True),
                )
            ),
            ["R1: name is not printed", "R2: name is not printed"],
        )
        self.assertEqual(
            part_names(small_board(ref_footprint("TP1A", hidden=True))),
            ["TP1A: name is not printed"],
        )
        self.assertEqual(
            part_names(small_board(ref_footprint("R1", layer="F.Fab"))),
            ["R1: name is not printed"],
        )
        self.assertEqual(
            part_names(small_board(ref_footprint("R1", layer="B.SilkS", board_layer="B.Cu"))),
            [],
        )


class ThroughHoleTests(unittest.TestCase):
    def test_small_board_is_clean(self):
        board = small_board(
            ref_footprint("J2", attr=("through_hole",)),
            ref_footprint(
                "J4",
                layer="B.SilkS",
                attr=("through_hole", "exclude_from_pos_files"),
                board_layer="B.Cu",
            ),
            ref_footprint("J6", attr=("through_hole", "dnp")),
            ref_footprint("R1", attr=("smd",)),
        )
        self.assertEqual(through_hole(board), [])

    def test_finds_mistakes(self):
        board = small_board(ref_footprint("J5", attr=("through_hole",)))
        self.assertEqual(
            through_hole(board),
            ["J5: through-hole part, add the reason to THROUGH_HOLE"],
        )
        self.assertEqual(
            through_hole(
                small_board(
                    ref_footprint("J9", attr=("through_hole",)),
                    ref_footprint("J5", attr=("through_hole",)),
                )
            ),
            [
                "J5: through-hole part, add the reason to THROUGH_HOLE",
                "J9: through-hole part, add the reason to THROUGH_HOLE",
            ],
        )
        self.assertEqual(
            through_hole(small_board(ref_footprint("J5", attr=("through_hole", "dnp")))),
            [],
        )
        self.assertEqual(through_hole(small_board(ref_footprint("R1", attr=("smd",)))), [])


class HeatHoleTests(unittest.TestCase):
    def test_small_board_is_clean(self):
        for drill in ("0.2", "0.3"):
            with self.subTest(drill=drill):
                board = heat_board(
                    f'(pad "41" thru_hole circle (drill {drill}))',
                    '(pad "41" smd rect)',
                    '(pad "1" thru_hole circle (drill 1.0))',
                )
                self.assertEqual(heat_holes(board), [])

    def test_finds_mistakes(self):
        for drill in ("0.19", "0.31"):
            with self.subTest(drill=drill):
                board = heat_board(
                    f'(pad "41" thru_hole circle (drill {drill}))',
                    '(pad "41" smd rect)',
                )
                self.assertEqual(
                    heat_holes(board),
                    [f"U3: heat hole of {drill} mm, need 0.2 to 0.3"],
                )
        board = heat_board(
            '(pad "41" thru_hole circle (drill 0.31))',
            '(pad "41" thru_hole circle (drill 0.19))',
            '(pad "41" thru_hole circle (drill 0.19))',
        )
        self.assertEqual(
            heat_holes(board),
            [
                "U3: heat hole of 0.19 mm, need 0.2 to 0.3",
                "U3: heat hole of 0.31 mm, need 0.2 to 0.3",
            ],
        )
        self.assertEqual(
            heat_holes(heat_board('(pad "41" smd rect)')),
            ["U3: no heat hole in pad 41"],
        )
        self.assertEqual(
            heat_holes(heat_board('(pad "41" thru_hole circle)')),
            ["U3: heat hole of missing mm, need 0.2 to 0.3"],
        )
        self.assertEqual(
            heat_holes(small_board(ref_footprint("R1"))),
            ["U3: not on the board"],
        )
        other = small_board(
            ref_footprint("U3"),
            ref_footprint("U1"),
        )
        self.assertEqual(heat_holes(other), ["U3: no heat hole in pad 41"])
        board = small_board(
            f'  (footprint "Test:Part" (property "Reference" "U3")\n'
            '    (pad "41" thru_hole circle (drill 0.3))\n'
            '    (pad "42" thru_hole circle (drill 0.19))\n'
            "  )",
            f'  (footprint "Test:Part" (property "Reference" "U1")\n'
            '    (pad "41" thru_hole circle (drill 0.19))\n'
            "  )",
        )
        self.assertEqual(heat_holes(board), [])


class UsbClassTests(unittest.TestCase):
    def test_small_project_is_clean(self):
        self.assertEqual(usb_class(small_project()), [])

    def test_finds_mistakes(self):
        project = small_project(pattern=None)
        self.assertEqual(
            usb_class(project),
            [
                "USB_DN: not in net class USB",
                "USB_DP: not in net class USB",
            ],
        )
        for pattern, missing in (("USB_DN", "USB_DP"), ("USB_DP", "USB_DN")):
            with self.subTest(pattern=pattern):
                self.assertEqual(
                    usb_class(small_project(pattern=pattern)),
                    [f"{missing}: not in net class USB"],
                )
        default_only = small_project(pattern=None)
        default_only["net_settings"]["netclass_patterns"] = [
            {"netclass": "Default", "pattern": "USB_D?"}
        ]
        self.assertEqual(
            usb_class(default_only),
            [
                "USB_DN: not in net class USB",
                "USB_DP: not in net class USB",
            ],
        )
        self.assertEqual(
            usb_class(small_project(track_width=0.25)),
            ["USB: track_width is 0.25, need 0.3"],
        )
        self.assertEqual(
            usb_class(small_project(track_width=0.35)),
            ["USB: track_width is 0.35, need 0.3"],
        )
        self.assertEqual(
            usb_class(small_project(diff_pair_width=0.2)),
            ["USB: diff_pair_width is 0.2, need 0.3"],
        )
        self.assertEqual(
            usb_class(small_project(diff_pair_width=0.35)),
            ["USB: diff_pair_width is 0.35, need 0.3"],
        )
        self.assertEqual(
            usb_class(small_project(track_width=MISSING)),
            ["USB: track_width is missing, need 0.3"],
        )
        self.assertEqual(
            usb_class(small_project(diff_pair_width=MISSING)),
            ["USB: diff_pair_width is missing, need 0.3"],
        )
        no_usb = small_project(usb=False)
        self.assertEqual(usb_class(no_usb), ["USB: no net class"])
        self.assertEqual(usb_class({}), ["USB: no net class"])
        missing_settings = copy.deepcopy(small_project())
        del missing_settings["net_settings"]
        self.assertEqual(usb_class(missing_settings), ["USB: no net class"])


class CoreTests(unittest.TestCase):
    def test_small_board_is_clean(self):
        self.assertEqual(core(stackup_board()), [])

    def test_finds_mistakes(self):
        self.assertEqual(
            core(stackup_board(core_type="prepreg")),
            ["core: 0 core layers, need 1"],
        )
        self.assertEqual(
            core(small_board()),
            ["core: 0 core layers, need 1"],
        )
        self.assertEqual(
            core(
                stackup_board(
                    layers=[
                        '(layer "dielectric 1" (type "core") (thickness 1.51) (epsilon_r 4.4))',
                        '(layer "dielectric 2" (type "core") (thickness 1.51) (epsilon_r 4.4))',
                    ]
                )
            ),
            ["core: 2 core layers, need 1"],
        )
        self.assertEqual(
            core(stackup_board(thickness="1.6")),
            ["core: thickness is 1.6, need 1.51"],
        )
        self.assertEqual(
            core(stackup_board(epsilon_r="4.2")),
            ["core: epsilon_r is 4.2, need 4.4"],
        )
        self.assertEqual(
            core(stackup_board(thickness=MISSING)),
            ["core: thickness is missing, need 1.51"],
        )
        self.assertEqual(
            core(stackup_board(epsilon_r=MISSING)),
            ["core: epsilon_r is missing, need 4.4"],
        )


if __name__ == "__main__":
    unittest.main()
