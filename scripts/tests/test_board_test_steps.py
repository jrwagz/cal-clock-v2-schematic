# SPDX-License-Identifier: CERN-OHL-P-2.0
"""The steps of the guided board test against the documents and the board file. No KiCad, no compiler and no serial port needed.

Every step of firmware/board-test/steps.toml quotes the line it comes from, with its numbers. Every line of the test plan and of
the checks in panel-verification.md that asks for something is a step, or stands in the list of what is left out.
"""

import functools
import math
import re
import sys
import tomllib
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "firmware/board-test"))
import validate  # noqa: E402

DOCS = {"plan": "docs/prototype-test-plan.md", "panel": "panel-verification.md", "time": "hub75-timing.md", "bom": "BOM.md", "firmware": "firmware/board-test/README.md"}
STEPS = validate.load_steps(None)
LISTS = tomllib.loads((ROOT / "firmware/board-test/steps.toml").read_text())["documents"]
# What the steps of the parts with power touch or look at, besides test pads (Jan 1, 2027). U4.16: only while the power is off
POWERED = """BZ1 C1.1 C1.2 C2.1 C2.2 C3.2 C7.1 C7.2 D2 D3 D4.1 F1 J1 J2.2 J4 J4.1 J4.4 J4.6 J4.8 J4.13 J4.15 J4.16 J6.11 J6.13 J6.15 Q1.3
    R1.1 R1.2 R2.1 R17.1 R18.1 R18.2 R19.1 R22.1 R22.2 SW1 SW2.4 SW3.3 U2.2 U3.13 U3.14 U3.39 U3.40 U4.8 U4.10 U4.16
    U5.8 U5.10 U5.11 U8 U8.1 U8.3 U8.4 U9""".split()
WHOLE = {"M2": "gpio9_", "M4": "heat_", "M8": "steady_", "M11": "lx_"}  # the steps of a measurement; the others start with its name


@functools.cache
def doc(name):
    return re.sub(r"\n +(?![-\d]+[. ])(?=\S)", " ", (ROOT / DOCS[name]).read_text())  # a wrapped line belongs to the one before


def items(name, text):
    """(heading, line) of all that asks for something: tick boxes, numbered steps, table rows with values, instructions of M1 to M12."""
    out, head, chapter = [], "", ""
    for line in text.splitlines():
        if line.startswith("#"):
            head = line
            chapter = line if line.startswith("## ") else chapter
        elif re.match(r"\s*- \[.\]|\| \[.\]|\d+\. ", line):
            out.append((chapter, head, line))
        elif name == "panel" and head.startswith("### Which way round") and re.match(r"\| [A-Z]+\d", line):
            out.append((chapter, head, line))
        elif name == "plan" and chapter[:4] in ("## 1", "## 2", "## 3", "## 5"):
            if re.match(r"   - |- \*\*(?!Probe|Firmware|Range|Outside|Decides|Limit|Ship|Build|Expect to stop|The hot case)", line) or (
                line.startswith("| ") and not re.match(r"\|( \|)? ?(---|From|Step|White at|Volts|Lowest|Closed box|Middle|Where|Steady data|Wish|Supply|Box with|Closed clock|Expected|\| )", line)
            ):
                out.append((chapter, head, line))
    return out


VALUE = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?) (ohm|V|mV|A|mm|m|minute)s?\b")  # in a step without `expect`, the text itself says what to see


def numbers(text):
    return {round(float(n), 6) for n in re.findall(r"\d+(?:\.\d+)?", text)}


def sources(texts):
    """What is wrong between the steps and the documents."""
    wrong, ids = [], {s["id"] for s in STEPS}
    wrong += [f"unknown step {n}" for _, _, steps in LISTS["same"] for n in steps if n not in ids]
    wrong += [f"not in {name}: {words}" for name, words, _ in LISTS["left"] + LISTS["same"] if words not in texts[name]]
    lines = {name: text.splitlines() for name, text in texts.items()}  # a number that a step only derives from (`own`) stands in its quote
    quotes = [(s["id"], *q.split(": ", 1)) for s in STEPS for q in s["src"]]
    for s in STEPS:
        found = []
        for name, words in (q.split(": ", 1) for q in s["src"]):
            here = [line for line in lines[name] if words in line]
            wrong += [] if here else [f"{s['id']}: not in {name}: {words}"]
            found += here
        if not s["src"] and not s.get("own"):
            wrong.append(f"{s['id']}: no source")
        if (s.get("gate") or s["stop"]) and not s.get("bad") and s["how"] != "do":
            wrong.append(f"{s['id']}: does not say what to do")
        known, quoted = numbers(" ".join(found)), " ".join(s["src"])
        same = lambda n: {n, round(n / 1000, 6), round(n * 1000, 6)}  # noqa: E731  mV and V
        want = set().union(*(numbers(r.text) for r in filter(None, [s["expect"], *s["stop"]])), *(numbers(t.split(" ", 1)[1]) for t in s.get("points", []) + s.get("limits", [])))
        silent = {n for n in want - {0} if same(n) & known and not same(n) & numbers(quoted)}  # 0: only the lower end of a range
        if not want:
            silent = set(VALUE.findall(" ".join([s.get("ask", ""), s["ready"]]))) & set(VALUE.findall(" ".join(found))) - set(VALUE.findall(quoted))
        elif known and not re.search(r"\d", re.sub(r"`[^`]*`|\b[A-Z]+\d\S*", "", " ".join(q.split(": ", 1)[1] for q in s["src"]))):
            silent = {"no number at all"}
        wrong += [f"{s['id']}: its source has {n}, but the quote ends before it: a change there would not be seen" for n in sorted(silent, key=str)]
        for text in s.get("points", []) + s.get("limits", []):
            wrong += [f"{s['id']}: {n:g} of '{text}' is not in its source" for n in numbers(text.split(" ", 1)[1]) - known]
        wrong += [f"{s['id']}: {a} is not in its source" for a in s.get("arg", []) if a.startswith("0x") and a not in " ".join(found)]
        for r in filter(None, [s["expect"], *s["stop"]]):
            for n in numbers(r.text):
                if not s.get("own") and not {n, round(n / 1000, 6), round(n * 1000, 6)} & known:
                    wrong.append(f"{s['id']}: {n:g} of '{r.text}' is not in its source")
    for name in ("panel", "plan"):
        for chapter, head, line in items(name, texts[name]):
            by = [i for i, n, words in quotes if n == name and words in line] + [w for n, w, _ in LISTS["same"] if n == name and w in line]
            by += [w for n, w, _ in LISTS["left"] if n == name and (w in (chapter, head) or w in line)]
            m = re.match(r"### (M\d+)", head) or re.match(r"\| (M\d+) \|", line)
            if m and (line.startswith("| M") or re.search(r"\*\*(Do|Expect|Pass|Then|Expect at)", line)):  # a whole measurement
                by += [i for i in ids if i.startswith(WHOLE.get(m[1], m[1].lower() + "_"))]
            if not by:
                wrong.append(f"{name}: left out silently: {line[:110]}")
    return wrong


class Steps(unittest.TestCase):
    def test_every_step_quotes_the_documents(self):
        self.assertEqual(sources({n: doc(n) for n in DOCS}), [])
        self.assertGreater(len(items("plan", doc("plan"))) + len(items("panel", doc("panel"))), 250)  # items() still finds them

    def test_changes_in_the_documents_are_seen(self):
        for name, old, new, step in (
            ("plan", "`D4.1` | 3.25 to 3.35 V |", "`D4.1` | 3.20 to 3.35 V |", "3V3"),  # a value that a step uses as it is
            ("plan", "The supply's own tolerance adds up to 5 % (0.25 V)", "The supply's own tolerance adds up to 5 % (0.3 V)", "m1_A_0.5A"),  # one that a step derives its own from
            ("plan", "| 2.1 A | 1.05 V | 55 to 81 %", "| 2.1 A | 1.05 V | 55 to 85 %", "share_2.1"),
            ("plan", "Expect 0.3 to 0.8 V", "Expect 0.3 to 0.9 V", "diode_panel"),
            ("plan", "| Under 0.1 V; under 3.6 V;", "| Under 0.2 V; under 3.6 V;", "bridge_R1.1"),
            ("plan", "**one 10 ohm resistor** to its 5 V connector", "**one 5 ohm resistor** to its 5 V connector", "panel_alone"),
            ("panel", "0xC481", "0xC482", "identity"),
            ("plan", "\n## 2. First power", "\n7. Smell the board.\n## 2. First power", "left out silently: 7. Smell"),  # a new instruction
        ):
            texts = {n: doc(n) for n in DOCS}
            self.assertEqual(texts[name].count(old), 1, old)
            texts[name] = texts[name].replace(old, new)
            self.assertIn(step, "\n".join(sources(texts)), f"{old} changed to {new}")

    def test_a_quote_that_ends_before_the_number_is_seen(self):
        steps = {s["id"]: s for s in STEPS}
        for step, src in (
            ("diode_panel", ["plan: The panel alone, unplugged: diode test at its 5 V connector"]),  # `own` is no excuse
            ("panel_alone", ["plan: | 7d | The panel alone, its data header free"]),  # a step without `expect`
            ("amps_1", ["plan: **First half, board off the panel:**"]),  # derived from numbers that nobody quotes
        ):
            with unittest.mock.patch.dict(steps[step], src=src):
                self.assertRegex("\n".join(sources({n: doc(n) for n in DOCS})), f"{step}: .*the quote ends before it")

    def test_bridges_that_do_damage_are_found_before_power(self):
        """5 V on a pin of U3, or two outputs of U4 and U5 joined: the steps that find it are gates, stand before the first power, and name every pair of neighbours."""
        ids, steps = [s["id"] for s in STEPS if s["boards"] == "all"], {s["id"]: s for s in STEPS}
        order = [ids.index(n) for n in ("pairs", "near_5V", "ohm_5V_3V3", "ohm_TP4", "amps_reset", "J4_look", "J4_pairs", "OE_pin")]
        self.assertLess(max(order[:4]), order[4])  # the first current
        self.assertTrue(order[5] < order[6] < order[7])  # the first one after J4 is soldered
        self.assertFalse([n for n in ("pairs", "near_5V", "ohm_5V_3V3", "ohm_TP4", "J4_pairs") if not steps[n]["gate"]])
        nets = {pin: net for net, pins in re.findall(r"^(\S+): (.*)", (ROOT / "netlist-check.txt").read_text(), re.M) for pin in pins.split(", ")}
        at_j4 = {net: int(pin[3:]) for pin, net in nets.items() if pin.startswith("J4.")} | {"HUB_CLK_BUF": 13, "RGB_DATA": "R12.1"}
        chips = {frozenset(at_j4[n] for n in pair) for u in ("U4", "U5") for k in range(11, 18) if (pair := {nets[f"{u}.{k}"], nets[f"{u}.{k + 1}"]}) <= set(at_j4)}
        socket = {frozenset((a, b)) for a in range(1, 17) for b in ((a + 1, a + 2) if a % 2 else (a + 2,)) if b <= 16 and "GND" not in (nets[f"J4.{a}"], nets[f"J4.{b}"])}
        named = lambda step: {frozenset(map(int, p)) for p in re.findall(r"\b(\d+)-(\d+)\b", steps[step]["ask"])}  # noqa: E731
        self.assertEqual(named("pairs") | {frozenset((13, "R12.1"))}, chips)
        self.assertIn("R12.1 to R17.1", steps["pairs"]["ask"])
        unused = {(u, k) for u in ("U4", "U5") for k in range(11, 19) if nets[f"{u}.{k}"] == "NC" and nets[f"{u}.{20 - k}"] == "GND"}  # its input is on ground: it drives low
        fights = {f"{u}.{k}" for u, k in unused for n in (k - 1, k + 1) if (u, n) not in unused and nets[f"{u}.{n}"] != "GND"}
        self.assertEqual((unused, fights), ({("U4", 17), ("U4", 18)}, {"U4.17"}))
        self.assertIn("U4.16 to U4.17", steps["pairs"]["ask"])
        self.assertEqual(named("J4_pairs"), socket)
        self.assertEqual({nets["U3.12"], nets["U5.1"]}, {nets["U5.2"], "+5V"})  # 5 V beside a line to U3 ...
        every_time, after_work = steps["near_5V"]["ask"].split("(Only after")
        named = set(re.findall(r"\b(?:[UR]\d+\.\d+|TP\d+)\b", every_time.split("black on ")[1]))
        self.assertEqual(named, {"U5.2", "U3.13", "U3.14", "U3.16", "R8.2", "TP15"})  # ... the two data lines at U1, the vias at U3's corner, and the USER line at U2
        self.assertEqual((nets["R8.2"], nets["TP15.1"]), (nets["U3.4"], nets["U3.17"]))  # the same copper as the pin of U3
        self.assertIn("U5.3 to U5.9", after_work)
        plan = next(line for line in doc("plan").splitlines() if "**5 V beside a pin of U3:**" in line)
        self.assertEqual(set(re.findall(r"`([^`]+)`", plan.split("against")[1].split(". ")[0])), named)

    def test_power_is_on_only_at_known_places(self):
        """With power on, a step touches a test pad, which `probe-off-5v` keeps away from 5 V, or one of these places. No new ones: use a test pad."""
        places = {p for s in STEPS if s["phase"].get("power") for p in (s.get("at"), s.get("gnd"), *s.get("show", [])) if p and not p.startswith("TP")}
        self.assertEqual(places - set(POWERED), set(), "a new place that is no test pad")
        self.assertEqual(set(POWERED) - places, set(), "no step touches it any more: take it out of POWERED")

    def test_ground_pad_on_one_via_is_tested(self):
        """U1.2 reaches ground through one via. The step must ask for it, and a 'no' must not pass."""
        step = next(s for s in STEPS if s["id"] == "mag_small")
        self.assertEqual((step["how"], step["at"], step["gnd"], step["boards"]), ("look", "U1.2", "TP3", "all"))
        self.assertRegex(step["ask"], r"U1\.2 .* does it beep\?$")

    def test_limits_let_a_good_board_pass_and_stop_a_bad_one(self):
        steps = {s["id"]: s for s in STEPS}
        judge = lambda step, value: validate.Run.judge(None, steps[step], value)  # noqa: E731
        for ohm in (5100 * 0.985, 5100, 5100 * 1.015):  # a part of 1 %, and the meter
            self.assertEqual([judge("ohm_R1", ohm), judge("ohm_R2", ohm)], ["PASS", "PASS"])
        for name in (n for n in steps if re.match(r"m3_[ABC]_", n)):  # U4 and U5 need 4.5 V. Less is a fault of the supply
            self.assertEqual([judge(name, v) for v in (4.6, 4.49, 4.01, 3.99)], ["PASS", "OUTSIDE", "OUTSIDE", "STOP"], name)
        for load, reads in (("amps_1", ("gpio9_1", "TP15_1")), ("amps_4", ("gpio9_4", "TP15_4"))):  # what the load may be, its reading may be
            for name in reads:
                for amps in (steps[load]["expect"].low, steps[load]["expect"].high):
                    self.assertEqual([judge(name, amps * 0.5 * (1 + e) + e) for e in (-0.015, 0, 0.015)], ["PASS"] * 3, name)
        self.assertEqual([judge("ohm_5V_3V3", v) for v in (5000, 999, 99, 16)], ["PASS", "OUTSIDE", "STOP", "STOP"])
        self.assertEqual([judge("ohm_R21", v) for v in (330 * 0.985, 330 * 1.015, 10000)], ["PASS", "PASS", "OUTSIDE"])
        self.assertEqual([judge("m13_long", v) for v in (3, 12, 13)], ["PASS", "PASS", "OUTSIDE"])
        self.assertEqual([judge("m13_Q1_top", v) for v in (4.1, 6.1, 40)], ["PASS", "STOP", "STOP"])

    def test_a_rejected_supply_is_not_used(self):
        for supply, uses in (("A", ("amps_reset", "m3_A_1.0", "m10_time", "3V3_rise_A")), ("B", ("m3_B_1.0", "3V3_rise_B")), ("C", ("m3_C_1.0", "3V3_rise_C"))):
            for test in (s["id"] for s in STEPS if s["id"].startswith(f"m1_{supply}_") and s["stop"] and s["id"] != "m1_C_fast"):  # that one is with the data wires
                for step in (s for s in STEPS if s["id"] in uses):
                    self.assertIn(f"bench:{test}", step["after"], step["id"])
            for step in (s for s in STEPS if s["id"] in uses and s["id"] != "m10_time"):  # the hour: OUTSIDE rejects a supply too. amps_reset protects m10_time
                self.assertEqual(step["needs"], [f"bench:m1_{supply}_drift"], step["id"])

    def test_loose_joints_of_J2_and_J4_stop_the_test(self):
        """One contact of J2 alone would carry 1.9 A, and an open OE can light the panel."""
        steps = {s["id"]: (s.get("gate"), s["expect"].text) for s in STEPS if s["id"] in ("J2_wires", "J4_OE")}
        self.assertEqual(steps, dict.fromkeys(("J2_wires", "J4_OE"), (True, "under 0.5 ohm")))

    def test_the_first_tone_of_board_1_is_watched(self):
        """An open D7 lets the coil hurt Q1 at every pulse."""
        steps = validate.load_steps("first")
        first = next(s for s in steps if any("tone" in c for c in s["send"] + [s.get("do", "")]))
        self.assertEqual((first["id"], first["gate"], first["send"]), ("m13_Q1_top", True, ["tone 2700 1"]))

    def test_heat_runs_have_radio_traffic_and_a_watched_limit(self):
        """T5 without a stored Wi-Fi name sends nothing. At 1.5 A in the closed box the limit can come long before the program asks."""
        for role in ("first", "second"):
            ids = [s["id"] for s in validate.load_steps(role)]
            steps = {s["id"]: s for s in validate.load_steps(role)}
            order = ("heat_wifi", "heat_radio", "heat_open_0.5", "heat_closed_0.5", "heat_closed_1.0", "heat_radio_end", "heat_closed_1.5", "heat_limit", "warm_pixels", "heat_wifi_clear")
            places = [ids.index(n) for n in order]
            self.assertEqual(places, sorted(places))
            self.assertEqual(ids.index("heat_radio_end"), ids.index("heat_closed_1.0") + 1)  # before anything switches the panel dark
            self.assertEqual([steps[n]["needs"] for n in order[1:8]], [["heat_wifi"], ["heat_radio"], ["box_not_pla", "heat_radio"], ["heat_closed_0.5"], *[["heat_closed_1.0"]] * 3])
            self.assertEqual([(steps[n]["do"], steps[n]["arg"]) for n in ("heat_wifi", "heat_wifi_clear")], [("wifi", ["set"]), ("wifi", ["clear"])])
            self.assertEqual([(steps[n]["read"], steps[n]["send"]) for n in ("heat_radio", "heat_radio_end")], [("rssi_dBm", ["t5 0.5"]), ("rssi_dBm", ["t5 1.0"])])
            self.assertEqual(steps["heat_radio"]["wait"], 1)  # minutes, to find the access point
            for name in (n for n in ids if steps[n]["how"] == "heat"):  # only this one may end by hand, and then heat_limit keeps the numbers
                by_hand = name == "heat_closed_1.5"
                self.assertEqual((bool(steps[name].get("optional")), "WITHOUT A PAUSE" in steps[name].get("ready", ""), "Ctrl+C" in steps[name].get("ready", "")), (by_hand,) * 3, name)
            self.assertFalse(steps["heat_limit"].get("optional"))
            for name in ("warm_pixels", "m9_warm") if role == "first" else ("warm_pixels",):  # an hour by hand, without the program
                self.assertIn("(M4 stopped at 1.0 A: 't5 0.5')", steps[name]["ready"])

    def test_the_switch_is_tried_before_it_feeds_the_board(self):
        steps = {s["id"]: s for s in STEPS}
        self.assertEqual([steps[n]["needs"] for n in ("gaps", "gaps_edge")], [["gap_switch"]] * 2)
        self.assertRegex(steps["gap_switch"]["ready"], "ALONE, not on the board.*limit 3 A.*3 A fuse")
        self.assertRegex(steps["gaps"]["ready"], r"J1 EMPTY, serial adapter OFF.*TP8 \(TX\).*silent for 5 s = the chip hangs")

    def test_comparisons_are_asked(self):
        steps = {s["id"]: s for s in STEPS}
        self.assertEqual((steps["m5_gain"]["how"], steps["m5_gain"]["boards"]), ("look", "bench"))
        self.assertRegex(steps["m5_gain"]["ask"], "minus room, at the same volts.* at least 5 C less")
        self.assertIn("less than twice this is the probe", steps["m7_zero"]["ask"])
        self.assertIn("Both tips on J4.13 first", steps["steady_G2_10"]["phase"]["setup"])

    def test_probe_points_are_on_the_board(self):
        board = (ROOT / "calclock.kicad_pcb").read_text()
        self.assertGreater(len(validate.places(STEPS, board)), 70)
        with self.assertRaisesRegex(ValueError, "TP15"):
            validate.places(STEPS, board.replace('"TP15"', '"TP99"'))

    def test_pads_have_their_printed_names(self):
        """The board prints no TP number. The list in the plan has the same names and places as the program, and each name stands on the board beside its pad."""
        board = (ROOT / "calclock.kicad_pcb").read_text()
        texts = re.findall(r'\(gr_text "([^"]*)"\s*\(at ([-\d.]+) ([-\d.]+)[^)]*\)\s*\(layer "F.SilkS"', board)
        edge = re.findall(r'\(gr_line\s*\(start ([-\d.]+) ([-\d.]+)\)[^"]*"Edge.Cuts"', board)
        left, top = min(float(x) for x, _ in edge), min(float(y) for _, y in edge)
        table = {n: (words, int(x), int(y)) for n, words, x, y in re.findall(r"\| `([A-Z]+[\d.]+)` \| ([^|]+) \| (\d+), (\d+) (?=\|)", doc("plan"))}
        pads = STEPS[0]["print"]
        self.assertLessEqual(set(pads) | {"C1.1", "C1.2", "C2.1", "C2.2"}, set(table))
        places = validate.places([{"at": name} for name in table], board)
        for name, (words, x, y) in table.items():
            self.assertEqual((x, y), places[name], name)
            if name in pads:
                self.assertRegex(words, rf"^{re.escape(pads[name])}( \(|$)")
                near = min(math.dist((float(a) - left, float(b) - top), (x, y)) for text, a, b in texts if text == pads[name])
                self.assertLess(near, 8, f"{name}: '{pads[name]}' is not printed beside it")

    def test_rows_say_when(self):
        """Every row of the first two tables of panel-verification.md says when it counts, and the text above them has the right numbers."""
        text = doc("panel")
        when = {}
        for name in ("Panel fit", "Case fit"):
            for line in re.findall(r"^\| \[.\] .*", text.split(f"\n## {name}\n")[1].split("\n## ")[0], re.M):
                self.assertRegex(line, r"\| (Before the order|With the first board) \|$")
                when.setdefault(line.rsplit(" | ", 1)[1].removesuffix(" |"), []).append(name)
        self.assertIn(f"Those are {len(when['Before the order'])} rows", text)
        self.assertIn(f"The other {len(when['With the first board'])}", re.sub(r"\s+", " ", text))


if __name__ == "__main__":
    unittest.main()
