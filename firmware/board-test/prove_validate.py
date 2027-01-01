#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyserial==3.5"]
# ///
"""Prove validate.py without hardware, in about seven minutes. Needs a C++ compiler. (steps.toml against the documents: scripts/tests/.)

1. A good board (role first) and one that is stopped again and again (role other) end as GOOD.
2. One planted fault at EVERY step that protects something: the run must end there, with the right verdict, and the panel must stay dark.
3. Answers that cannot be right, an empty line, a wrong unit, another board, nobody there.
4. The person is slow, or the computer falls silent while the panel is lit. The slips of a stranger: no contact, one meter, a break, --redo, no --first.
5. The report and the comparison. 6. Faults planted in validate.py itself: a test must fail.

    ./prove_validate.py --page      also print the page of the simulated good board
"""

import contextlib
import io
import math
import os
import pty
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import tty
import types
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import devboard  # noqa: E402
import validate as V  # noqa: E402

SPEED = 12.0  # times real time: at 20 a short pause of a busy computer looked like a silent board, or hid a tone of 1 s
V.READINGS = 2  # in each direction, instead of 50
AP, PASSWORD = "Test net", "secret-word"
CORE = (HERE / "src/core.hpp").read_text()


# ---------------------------------------------------------------- the simulated board and person


class Patient(devboard.Board):
    """A busy computer is not a faulty board: 3 s of the board are only 0.15 s here."""

    def wait(self, pattern, seconds, **more):
        return super().wait(pattern, 10 * seconds, **more)

    def info(self):
        m, text = super().info()
        if "Type help" not in text:  # it comes later, and must not look like a restart
            text += self.wait(".*Type help.*", 3, never=None)[0]
        return m, text


class Script:
    """A person who answers from the simulated world; `bad` replaces answers: {(step, kind): [answers]}."""

    second = 0.05 / 60  # nobody waits here

    def __init__(self, folder, fake, bad=(), world=None, quit_at=()):
        self.folder, self.fake, self.bad, self.quit_at = Path(folder), fake, {k: list(v) for k, v in dict(bad).items()}, set(quit_at)
        self.always, self.world, self.said, self.asked, self.master = dict(world or {}), {}, [], [], None
        self.process = self.last = None
        (self.folder / "lit").write_text("")
        self.set()

    def set(self, **world):
        self.world |= world
        new = self.folder / "world.new"
        new.write_text(" ".join(f"{k}={v}" for k, v in (self.world | self.always).items()) or "none=0")
        os.replace(new, self.folder / "world")

    def open_board(self):
        if not self.process:
            self.master, self.port = pty.openpty()
            tty.setraw(self.port)
            self.process = subprocess.Popen([self.fake, str(SPEED), self.folder / "world", self.folder / "lit"], stdin=self.master, stdout=self.master)
            b = Patient(os.ttyname(self.port), self.process, SPEED)
            b.wait("^t=", 6, never=None)  # it is running
        self.last = Patient(os.ttyname(self.port), self.process, SPEED)
        return self.last

    def power_cycle(self):
        if self.process:
            self.process.send_signal(signal.SIGUSR1)

    def close(self):
        if self.process:
            self.process.kill()
            self.process.wait()
            os.close(self.master), os.close(self.port)

    def say(self, text):
        self.said.append(text)
        if "Press it now" in text:
            self.set(button=self.world.get("button", 0) + 1)

    def load(self, port):
        if ("load", "load") in self.bad:
            raise SystemExit("esptool cannot talk to the chip")

    def ask(self, step, kind, prompt, timeout=None, beat=None):
        name = step["id"]
        self.asked.append((name, kind, timeout, step["lit"]))
        if kind == "again" and [a[:2] for a in self.asked].count((name, kind)) < 3:
            return "again"
        if (name, kind) in self.quit_at:
            self.quit_at.remove((name, kind))
            raise KeyboardInterrupt
        if kind == "power":  # after an hour without power; only now it gets some
            self.set(chip=27)
            self.power_cycle()
        if kind == "tapped":
            self.set(knock=self.world.get("knock", 0) + int(step["arg"][0]))
        if self.bad.get((name, kind)):
            return self.bad[name, kind].pop(0)
        if kind in ("ready", "setup"):
            self.prepare(step, kind)
            return "ok"
        if kind == "value":
            return self.good(step)
        if kind.startswith("point:"):
            if kind == "point:room" and name == "heat_T2":
                self.set(chip=32)  # no "ready" before it. 30 - 32 + 2 = 0: 3 more than with Wi-Fi
            return "25 C" if kind == "point:room" else f"{self.point(step, kind[6:]):g} C"
        return {"look": "yes", "confirm": "yes", "again": "no", "port": "/dev/fake", "only": "yes", "cc1": "1.7 V", "cc2": "0.02 V", "note": "FM6124, 74HC245", "turn": "ok", "shown": "ok", "which": "200", "night": "yes", "room": "24 C", "power": "ok", "tapped": "ok", "silent": "100 mA", "sounding": "162 mA", "bz_before": "45 C", "bz_after": "52 C", "pitch": "2700", "placed": "ok", "loud": "67.5 dB", "wifi": AP, "password": PASSWORD, "channel": "6"}[kind]

    @staticmethod
    def point(step, name):
        """The middle of the expected range of one thermometer."""
        wide = {t.split()[0]: t.split()[1:] for t in step["points"]}.get(name, ["30"])
        return (float(wide[0]) + float(wide[-1])) / 2

    def prepare(self, step, kind):
        name, phase = step["id"], step["phase"]["id"]
        self.set(load={"amps_1": 0.5, "amps_4": 1.9}.get(name, self.world.get("load", 0) if phase == "current" else 2.05 if phase == "table" else 0))
        self.set(panel=2.9 if step["phase"].get("panel") and name != "polarity" and phase != "dark" or name == "fit" else 2.9 if phase == "dark" and name in ("dark_look", "idle_T0", "idle_T1", "black_look") else 0)
        lux = {"lux_dark": 0, "lux_lamp": 100, "warm_light": 0, "self_light": 0}.get(name)
        lux = float(name[3:]) if name.startswith("lx_") else lux
        if lux is not None:
            self.set(lux=lux)
        if step["how"] == "heat":  # the correction is 24 + 1 - 27 = -2; the panel's back is so much hotter than the corrected chip:
            hotter = {"heat_open_0.5": -3, "heat_open_1.5": 8, "heat_open_2.1": 13, "heat_closed_0.5": -3, "heat_closed_1.0": 3}.get(name, 10)
            self.set(chip=round(self.point(step, "back") - hotter) + 2)
        if name in (ways := {"m14_flat": (0.02, -0.03, 0.99), "m14_standing": (0.01, -1.01, 0.04), "m14_side": (0.98, 0.02, 0.05)}):
            self.set(**dict(zip(("gx", "gy", "gz"), ways[name], strict=True)))
        if name == "hot_amps":
            self.set(load=1.9, panel=0)
        if name in ("serial", "OE_pin", "hot_amps", "amps_1", "amps_4", "fit", "polarity", "m12_bare", "m12_clock") or kind == "setup" and phase == "table":
            self.power_cycle()

    def good(self, step):
        r = step["expect"]
        if step["id"] in ("amps_1", "amps_4", "hot_amps"):
            return f"{self.world['load']} A"
        low, high = max(r.low, V.POSSIBLE[r.kind][0]), r.high
        value = low * 1.02 + 1 * (r.kind == "ohm") * r.factor if math.isinf(high) else (low + high) / 2
        return f"{value / r.factor:.4f} {r.unit}"


def session(work, fake, role, number="1", bad=(), world=None, quit_at=(), before=None, runs=1, mac=1, who=Script, M=V):
    """Run validate.py's Run with a scripted person. `before` = a file whose results up to a step are taken over."""
    folder = Path(tempfile.mkdtemp(dir=work))
    b = V.File(folder, "bench")
    for s in V.load_steps("bench"):
        b.put(s, "PASS", 5.0)
    file = V.File(folder, number)
    file.data["role"] = role
    if before:
        done, until = before
        ids = [s["id"] for s in V.load_steps(role)]
        file.data |= {"mac": done.data["mac"], "results": {n: done.data["results"][n] for n in ids[: ids.index(until)] if n in done.data["results"]}}
        if ids.index(until) <= ids.index("identity"):
            file.data["mac"] = None
    file.save()
    who = who(folder, fake, bad, {"mac": mac} | (world or {}), quit_at)
    try:
        for _ in range(runs):
            M.Run(M.File(folder, number), folder, "/dev/adapter", who, who.open_board).go()
            who.power_cycle()
    finally:
        who.close()
    return V.File(folder, number), who, (folder / "lit").read_text().split(), folder


def compile_fake(work, name, core=CORE):
    d = Path(work) / name
    (d / "src").mkdir(parents=True), (d / "test").mkdir()
    (d / "src/core.hpp").write_text(core)
    shutil.copy(HERE / "test/fake_board.cpp", d / "test")
    subprocess.run(["c++", "-std=c++17", "-w", "-O1", "-I", HERE / "test", "-o", d / "fake", d / "test/fake_board.cpp"], check=True)
    return d / "fake"


CORE_FAULTS = {"not_deaf": ("if (sounds || (sounded", "if ((false && sounded"), "no_limit": ("if (amps > FREE_A && !want.allowed)", "if (false)"), "no_guard": ("m < w.base_mv + RISE_MV", "false")}
AUTO_FAULTS = {  # step: (world, which program, answers)
    "CC": ({}, "good", {("CC", "cc1"): ["0 V"]}),
    "load": ({}, "good", {("load", "load"): ["x"]}),
    "serial": ({"mute": 1}, "good", {}),
    "identity": ({"other_u8": 1}, "good", {}),
    "gpio9_zero": ({"offset": 120}, "good", {}),
    "quiet": ({"leak": 10}, "good", {}),
    "limits": ({}, "no_limit", {}),
    "sensor_guard": ({}, "no_guard", {}),
    "hang": ({"route": 140}, "good", {}),
    "crash": ({"route": 140}, "good", {}),
    "gpio9_1": ({"gain": 1.4}, "good", {}),
    "gpio9_4": ({"gain": 0.8}, "good", {}),
    "calibrate": ({"load": 1.5}, "good", {}),
    "idle_T0": ({"idle": 0.6}, "good", {}),
    "idle_T1": ({"black": 0.6}, "good", {}),
    "peak_1.0": ({"panel": 4.6}, "good", {}),
    "white_2.1": ({"surge": 1.0}, "good", {}),
}


def fault_for(step):
    n = step["id"]
    if step["how"] == "auto":
        return AUTO_FAULTS[n]
    if step["how"] == "look":
        return {}, "good", {(n, "look"): ["no"]}
    if step["how"] == "do":
        return {}, "good", {(n, "ready"): ["skip"]}
    if step.get("known"):  # the lead touches nothing
        return {}, "good", {(n, "value"): [dead(step)] * 3}
    r = step["stop"][0]
    value = r.low * 1.05 if math.isinf(r.high) else r.high * 0.95 if r.high else -5
    return {}, "good", {(n, "value"): [f"{value / r.factor:.4f} {r.unit}"]}


def protects(step, good, fakes, work, role):
    world, fake, bad = fault_for(step)
    file, who, lit, _ = session(work, fakes[fake], role, bad=bad, world=world, before=(good, step["id"]))
    steps = V.load_steps(role)
    later = [s for s in steps[steps.index(next(s for s in steps if s["id"] == step["id"])) + 1 :] if s["phase"].get("power")]
    result, word = file.result(step["id"]), V.verdict(steps, file)[0]
    want = ("SKIPPED", "NOT FINISHED") if step["how"] == "do" else ("OUTSIDE", "NOT FINISHED") if not step["stop"] and step["id"] in ("gpio9_1", "gpio9_4", "calibrate", "CC") else ("STOP", "BAD")
    allowed_light = step["lit"] or step["phase"]["id"] == "lit"
    problems = [f"{s['id']} was done after it" for s in later if file.result(s["id"])]
    problems += ["the panel was lit"] if lit and not allowed_light else []
    problems += [f"{result}, {word} instead of {want}"] if (result, word) not in (want, ("STOP", "BAD")) else []
    problems += ["does not say to switch off"] if result == "STOP" and not any("SWITCH OFF and unplug" in t for t in who.said) else []
    return step["id"], problems


# ---------------------------------------------------------------- the tests


DEAD = {"ohm": math.inf, "V": 0.0, "A": 0.0}  # what a meter shows when a lead touches nothing


def dead(step):
    return "open" if step["expect"].kind == "ohm" else f"0 {step['expect'].unit}"


def gates(M=V):
    """Pure logic: for every gate and every later step with power, only PASS or ACCEPTED opens it. And everything about supply and current is a gate."""
    bad, serial = [], False
    text = (HERE / "steps.toml").read_text()
    for part in re.findall(r'^(?:id|setup|ready) = .*|^each = \[(?:.|\n)*?\]\]$', text, re.M):  # rule 5: the adapter never on a board without power
        serial = serial or part == 'id = "serial"'
        if serial and re.search(r"power (off|on)\b(?! and on)|power-off", re.sub(r"adapter off, power off|adapter still off", "", part), re.I) and "<" not in part and "hile" not in part and "adapter" not in part.lower():
            bad.append(f"switches the power without a word about the adapter: {part[:90]}")
    for role in ("first", "second", "other"):
        steps = M.load_steps(role)
        with tempfile.TemporaryDirectory() as d:
            file, bench = M.File(d, "1"), M.File(d, "bench")
            bench.data["results"] = {s["id"]: {"result": "PASS"} for s in M.load_steps("bench")}
            file.data["results"] = {s["id"]: {"result": "PASS"} for s in steps}
            bad += [f"{s['id']} blocked on a good board" for s in steps if M.blockers(s, steps, file, bench)]
            for i, g in enumerate(steps):
                if not g.get("gate"):
                    continue
                for result in (None, "SKIPPED", "OUTSIDE", "STOP"):
                    file.data["results"][g["id"]] = {"result": result}
                    bad += [f"{role}: {g['id']} is {result} and {s['id']} is open" for s in steps[i + 1 :] if s["phase"].get("power") and g["id"] not in M.blockers(s, steps, file, bench)]
                file.data["results"][g["id"]] = {"result": "PASS"}
        fails = lambda s: not s["expect"].has(DEAD.get(s["expect"].kind, 0))  # noqa: E731
        known = {s["id"] for s in steps if s["how"] == "meter" and s.get("gate") and s["expect"] and fails(s)}
        bad += [f"{s['id']} passes with a lead in the air, and needs no known point" for s in steps
                if s.get("gate") and s["how"] == "meter" and not fails(s) and not known & set(s["needs"])]  # fmt: skip
        first_lit = next(i for i, s in enumerate(steps) if s["lit"])
        free = [s["id"] for s in steps[:first_lit] if s["stop"] and not s.get("gate")]
        bad += [f"{n} can stop, but protects nothing" for n in free]
        bad += [f"{s['id']}: a panel step without panel" for s in steps if s["lit"] and not s["phase"].get("panel")]
    return bad


def answers(M=V):
    """What a person types against the +3V3 step (3.25 to 3.35 V)."""
    steps = {s["id"]: s for s in M.load_steps("other")}
    bad = []
    for typed, result, value in (
        (["", "", "no"], "STOP", None),
        (["maybe", "ok", "", "yes"], "PASS", None),
        (["", "12", "3.3", "12 V", "3.3 ohm", "3,3 V", "3.3 A", "-3.3 V", "V", "abc", "3.31 V"], "PASS", 3.31),
        (["3300 mV"], "PASS", 3.3),
        (["12 V", "12 V"], "STOP", 12),
        (["5.0 V", "no", "3.3 V"], "PASS", 3.3),
        (["5.0 V", "yes"], "STOP", 5.0),
        (["3.22 V"], "OUTSIDE", 3.22),
        (["skip"], "SKIPPED", None),
        (["open", "yes"], "STOP", "ohm_F1"),
        (["open", "yes"], "STOP", "ohm_TP4"),
        (["open", "yes"], "STOP", "leg_U4.1"),
        (["open"], "PASS", "ohm_TP1"),  # its STOP is "under 100 ohm"
    ):
        with tempfile.TemporaryDirectory() as d:
            queue = list(typed)

            class Person:
                second = 1
                say = staticmethod(lambda text: None)
                ask = staticmethod(lambda *a: queue.pop(0))

            file = M.File(d, "1")
            file.data["role"] = "other"
            run = M.Run(file, d, None, Person)
            step = steps[value] if isinstance(value, str) else steps["way_C2" if value is None and "skip" not in typed else "3V3"]
            try:
                run.run_step(step, False)
                got = file.data["results"][step["id"]]
                if queue or got["result"] != result or (value and (got["value"] != "open" if isinstance(value, str) else abs(got["value"] - value) > 1e-6)):
                    bad.append(f"{typed}: {got}, left {queue}")
            except IndexError:
                bad.append(f"{typed}: asked for more")
    r = M.Range("over 1 kohm")
    bad += ["ranges"] if not (r.has(math.inf) and r.has(1000) and not r.has(999) and M.unit_of("Mohm")[1] == 1e6 and M.unit_of("mohm")[1] == 1e-3 and M.unit_of("Ω")[0] == "ohm" and not M.unit_of("bar")) else []
    return bad


def reports(good, M=V):
    bad = []
    steps = M.load_steps("first")
    text = M.report(good)
    bad += ["a good board is not GOOD"] if not text.startswith("# Board 1: GOOD") else []
    bad += ["a passed quiet step is on the page"] if "`bridge_R1.1`" in text or "| bridge_R1.1 |" in text else []
    with tempfile.TemporaryDirectory() as d:
        f = M.File(d, "1")
        f.data |= {"role": "first", "results": {**good.data["results"], "bridge_R1.1": {**good.data["results"]["bridge_R1.1"], "result": "STOP", "value": 4.9}}}
        bad += ["a failed quiet step is not on the page"] if "- `bridge_R1.1`: 4.9 V" not in M.report(f) else []
    bad += [f"{len(text.splitlines())} lines: more than a page"] if len(text.splitlines()) > 75 else []
    with tempfile.TemporaryDirectory() as d:
        for n, value in (("1", 5.0), ("2", 5.02), ("3", 4.8)):
            f = M.File(d, n)
            f.data |= {"role": "first", "results": {**good.data["results"], "VBUS_RAW": {**good.data["results"]["VBUS_RAW"], "value": value}}}
            f.save()
        differ, same = M.compare(d).split("## All other values")
        bad += ["compare does not show 4.8 V beside 5.0 V"] if "VBUS_RAW" not in differ else []
        bad += ["compare shows equal values as different"] if "| 3V3 " in differ or "| 3V3 " not in same else []
        f = M.File(d, "3")
        for result, word in (("SKIPPED", "NOT FINISHED"), ("OUTSIDE", "WORKS, WITH QUESTIONS"), ("ACCEPTED", "WORKS, WITH QUESTIONS"), ("STOP", "BAD")):
            f.data["results"]["warm_1.0"] = {**good.data["results"]["warm_1.0"], "result": result}
            page = M.report(f)
            if M.verdict(steps, f)[0] != word or page.splitlines()[0] != f"# Board 3: {word}" or "warm_1.0" not in page.split("| Value")[0]:
                bad.append(f"report with {result}: {page.splitlines()[0]}")
    return bad


def loose_joints(work, fake, good, M=V):
    """The steps for one bad joint that protect nothing: a wrong reading does not pass, and the test goes on. (Those that protect: a planted fault at every one.)"""
    steps = M.load_steps("other")
    ids, bad = [s["id"] for s in steps], []
    for name, said, want in (("mag_small", "no", "OUTSIDE"), ("data_gnd", "5.1 kohm", "OUTSIDE"), ("ohm_R22", "40 kohm", "OUTSIDE"), ("ohm_R22", "skip", "NOT NEEDED"), ("uF_5V", "20 uF", "OUTSIDE"),
                             ("uF_3V3", "20 uF", "OUTSIDE"), ("uF_3V3", "skip", "NOT NEEDED"), ("turned", "no", "OUTSIDE"), ("load_turned", "no", "OUTSIDE")):  # fmt: skip
        kind, after = "look" if said == "no" else "value", ids[ids.index(name) + 1]
        f, _, _, _ = session(work, fake, "other", before=(good, name), bad={(name, kind): [said]}, quit_at=[(after, k) for k in ("setup", "ready", "look", "value")], M=M)
        f.data["results"] = {**good.data["results"], name: f.data["results"].get(name, {"result": None})}
        got = f.result(name), M.verdict(steps, f)[0]
        bad += [f"{name}, {said}: {got}"] if got != (want, "GOOD" if want == "NOT NEEDED" else "WORKS, WITH QUESTIONS") else []
    for world, words in (({}, None), ({"loose_R": 42}, "does not feel R6"), ({"bridge": 605}, "GPIO6 (U3.6) stays low"), ({"bridge": 201}, "MOTION_INT) stays low")):
        after = ids[ids.index("joints") + 1]
        f, _, _, _ = session(work, fake, "other", before=(good, "joints"), world=world, quit_at=[(after, k) for k in ("setup", "ready", "look", "value")], M=M)
        note = f.data["results"].get("joints", {}).get("note", "")
        bad += [f"joints {world}: {f.result('joints')}, {note}"] if f.result("joints") != ("OUTSIDE" if words else "PASS") or (words or "Joints good") not in note else []
    return bad


def arithmetic(M=V):
    """M12: which directions are the front and the back. M4: the straight line. By hand."""
    bad, steps = [], {s["id"]: s for s in M.load_steps("first")}
    with tempfile.TemporaryDirectory() as d:
        file = M.File(d, "1")
        file.data["role"] = "first"
        run = M.Run(file, d, None, None)
        file.data["results"] = {"m12_bare": {"kept": [-20] * 8}, "m12_clock": {"kept": [-23, -24, -20, -18, -17, -19, -20, -25]}}
        for part, want in (("all", -0.75), ("front", -4), ("back", 2)):
            got = run.do_signal(steps[f"m12_{part}"])[0]
            bad += [f"{part}: {got}, not {want}"] if abs(got - want) > 1e-9 else []
        cold = {"room": 20, "airF1": 36, "air": 37, "back": 44, "U2": 47, "U3": 46, "F1": 41, "J1": 41}  # the middle values of the plan, in a room of 20 C ...
        hot = {"room": 30, "airF1": 59, "air": 56, "back": 70, "U2": 69, "U3": 68, "F1": 64, "J1": 63}  # ... and in one of 30 C
        file.data["results"] = {"heat_closed_0.5": {"rounds": [cold]}, "heat_closed_1.0": {"rounds": [{}, hot]}}
        for amps, want in (("1.5", "airF1 67, air 60, back 81, U2 76, U3 75, F1 72, J1 70 C"), ("2.1", "airF1 83, air 71, back 100, U2 90, U3 89, F1 88, J1 84 C")):
            got = run.do_heat_line(steps[f"heat_line_{amps}"])
            bad += [f"{amps} A: {got}"] if got[:2] != (0, want) else []
        file.data["results"] |= {"heat_line_2.1": {"kept": {"U2": 90}}, "table_U2_none": {"value": 41}, "table_U2_3V3": {"value": 49}}
        cap, sum_ = run.do_heat_cap(steps["heat_cap"]), run.do_u2_closed(steps["U2_closed"])[0]
        bad += [f"cap {cap}, sum {sum_}"] if abs(cap[0] - (1 + 5 / 32)) > 1e-9 or not cap[1].startswith("first: back") or not cap[1].endswith("1.1 A") or sum_ != 98 else []
        file.data["results"]["heat_closed_1.0"]["rounds"][1] = hot | {"back": 80}
        bad += ["a hot panel is not seen"] if run.do_heat_line(steps["heat_line_1.5"])[0] != 1 else []
    return bad


def new_parts(work, fakes, good, M=V):
    """M13 and M14: every fault of the buzzer and of U9 is seen, a board without them can be GOOD, and 'not sure' is no yes."""
    role, steps = "other", V.load_steps("other")
    ids = [s["id"] for s in steps]
    base = {"shake": 1}

    def play(begin, end, world=None, bad=(), fake="good"):
        f, who, _, _ = session(work, fakes[fake], role, bad=bad, world=base | (world or {}), before=(good, begin), quit_at=[(n, k) for n in ids[ids.index(end) + 1 :][:1] for k in ("setup", "ready", "look")], M=M)
        return f, " ".join(who.said), {n: f.result(n) for n in ids[ids.index(begin) : ids.index(end) + 1]}

    def whole(f):
        """The verdict, if all that was not played here is as on the good board."""
        for n, r in good.data["results"].items():
            f.data["results"].setdefault(n, r)
        return M.verdict(M.load_steps(role), f)

    def missing():
        f, said, got = play("motion_fitted", "m14_taps", {"no_u9": 1})
        ok = got["m14_id"] == "OUTSIDE" and "U9 does not answer at 0x19" in said and got["m14_taps"] is None and M.verdict(steps, f)[0] == "NOT FINISHED"
        return [] if ok else [f"U9 missing: {got}"]

    def wrong():
        f, said, got = play("motion_fitted", "m14_id", {"other_u9": 1})
        return [] if got["m14_id"] == "OUTSIDE" and "wrong identity: 0x33 instead of 0x44" in said else [f"wrong identity: {got}"]

    def endless():
        f, said, got = play("m13_ends", "m13_sound", {"endless": 1})
        ok = got == {"m13_ends": "STOP", "m13_sound": None} and "the tone does not end" in said and "SWITCH OFF and unplug" in said and M.verdict(steps, f)[0] == "BAD"
        return [] if ok else [f"endless tone: {got}, {said[-300:]}"]

    def shaken():
        """Every tone shakes U9: the firmware must not take that for taps. Without the rule in core.hpp it does."""
        f, _, got = play("m14_with_buzzer", "m14_with_buzzer")
        g, _, not_deaf = play("m14_with_buzzer", "m14_with_buzzer", fake="not_deaf")
        kept = f.data["results"]["m14_with_buzzer"]
        return ([] if got["m14_with_buzzer"] == "PASS" and kept["kept"] >= 10 and kept["value"] == 0 else [f"tap during the tone: {kept}"]) + (
            [] if not_deaf["m14_with_buzzer"] == "OUTSIDE" else [f"a tap during the tone counts, and nobody sees it: {g.data['results']['m14_with_buzzer']}"])  # fmt: skip

    def left_out():
        f, _, got = play("buzzer_fitted", "m14_taps", {"no_u9": 1}, {("buzzer_fitted", "look"): ["skip"], ("motion_fitted", "look"): ["skip"]})
        f.data["results"] = {n: r for n, r in f.data["results"].items() if r["result"] == "NOT NEEDED" or not n.startswith(("m13", "m14"))}
        for n, r in good.data["results"].items():
            if not n.startswith(("m13", "m14")):
                f.data["results"].setdefault(n, r)
        verdict = M.verdict(M.load_steps(role), f)
        return [] if got["buzzer_fitted"] == got["motion_fitted"] == "NOT NEEDED" and got["m13_ends"] is got["m14_id"] is None and verdict[0] == "GOOD" else [f"without the parts: {got} {verdict}"]

    def unsure():
        f, _, got = play("m13_sound", "m13_sound", bad={("m13_sound", "look"): ["maybe", "not sure"]})
        word, why = whole(f)
        page = M.report(f)
        return [] if got["m13_sound"] == "UNSURE" and word == "WORKS, WITH QUESTIONS" and "not sure: m13_sound" in why and "**Not sure: look again**" in page else [f"not sure: {got} {word} {why}"]

    def turned():
        """The same axis twice, then a board that is not straight."""
        f, said, got = play("m14_standing", "m14_standing", {"gx": 0.02, "gy": -0.03, "gz": 0.99})
        g, tilted, got2 = play("m14_flat", "m14_flat", {"gx": 0.3, "gz": 0.95})
        return [] if got["m14_standing"] == got2["m14_flat"] == "OUTSIDE" and "on the same axis as in m14_flat" in said and "not straight" in tilted else [f"position: {got}, {got2}"]

    def few():
        f, _, got = play("m14_taps", "m14_taps", {"knock": 0})
        return [] if got["m14_taps"] == "OUTSIDE" else [f"no tap is felt: {got}"]

    with ThreadPoolExecutor(4) as pool:
        return sum((job.result() for job in [pool.submit(f) for f in (missing, wrong, endless, shaken, left_out, unsure, turned, few)]), [])


def long_tone(M=V):
    """M13: the 10 minutes end at the limit of BZ1, and the panel is dark and silent then. That is never a PASS. Without a board."""
    bad, step = [], next(s for s in M.load_steps("first") if s["id"] == "m13_long")
    tone = "tone 2700 600"
    for cold, hot, want, sent in (("45 C", ["48 C", "52 C"], ("PASS", 7), [tone, tone, "tone off"]), ("45 C", ["47 C", "48 C"], ("PASS", 3), [tone, tone, "tone off"]),
                                  ("70 C", ["80 C"], ("OUTSIDE", 10), [tone, "dark"]), ("45 C", ["70 C", "81 C"], ("OUTSIDE", 36), [tone, tone, "dark"])):  # fmt: skip
        did, answers, got = [], [cold, *hot], []
        run = M.Run(types.SimpleNamespace(data={"role": "first"}, put=lambda step, result, value, *a, got=got, **k: got.append((result, value))), None, None, types.SimpleNamespace(second=1, say=lambda text: None, ask=lambda *a: answers.pop(0) if answers else "20 C"))
        run.b = types.SimpleNamespace(ask=lambda text, pattern: did.append(text))
        run.dark, run.hold = lambda: did.append("dark"), lambda minutes, what: did.append(minutes)
        run.measure(step)
        times, orders = [d for d in did if isinstance(d, int)], [d for d in did if isinstance(d, str)]
        bad += [f"{hot}: {got}, {did}"] if got != [want] or orders != sent or times != [5] * len(hot) or answers else []
    return bad


def tones(M=V):
    """M13: silence is measured in silence, and a tone while it sounds, also with a slow person. Without a board."""
    bad, steps = [], {s["id"]: s for s in M.load_steps("first")}
    for name, slow, want in (("m13_current", False, "PASS"), ("m13_current", True, None), ("m13_1m", False, "PASS"), ("m13_1m", True, None), ("m13_Q1_low", True, None), ("m13_Q1_top", True, "PASS")):
        sound, got = [True], []  # a tone of the step before

        def ask(step, kind, *a, sound=sound, slow=slow):
            if slow and kind in ("value", "sounding"):
                sound[0] = False
            return {"m13_1m": "66 dB", "m13_Q1_low": "0.1 V", "m13_Q1_top": "4.1 V"}.get(step["id"]) or ("162 mA" if sound[0] or kind == "sounding" else "100 mA")

        run = M.Run(types.SimpleNamespace(data={"role": "first"}, put=lambda step, result, *a, got=got, **k: got.append(result)), None, None, types.SimpleNamespace(say=lambda text: None, ask=ask))
        run.command = lambda text, sound=sound: sound.__setitem__(0, text != "tone off")
        run.sounds = lambda sound=sound: (2.7, 50) if sound[0] else (0, 0)
        try:
            run.measure(steps[name])
        except Exception as e:
            got += [None] if "had ended" in str(e) else [repr(e)]
        bad += [f"{name}, slow {slow}: {got}"] if got != [want] else []
    return bad


def asked_again(M=V):
    """No answer at all: the command goes out once more. A wrong answer, or a refusal, counts at once. Without a board."""
    bad, status, good = [], "t=5 board=1 T0 dark level=0/56 gpio9=0mV raw=0A lux=1 reset=crash", "Dark. Refresh rate set"
    for name, answers, sent, ok in (
        ("at once", [[good]], 1, True), ("lost", [["refresh 200", status, "Watch on: 60 s"], [good]], 2, True), ("late", [[], [good, good]], 2, True),
        ("silent", [[], []], 2, False), ("wrong", [["Hello"], [good]], 1, False), ("refused", [["REFUSED: no"], [good]], 1, False),
        ("wrong, then a sign of life", [["Hello", status], [good]], 1, False),
    ):  # fmt: skip
        out, queue, log = [], [], []

        def lines(seconds, queue=queue, log=log):
            while queue:
                log.append(queue.pop(0))
                yield log[-1]

        run = M.Run(types.SimpleNamespace(data={"role": "first"}), None, None, None)
        run.dev, run.b = devboard, types.SimpleNamespace(log=log, speed=1, lines=lines, send=lambda text, out=out, queue=queue, answers=answers: (out.append(text), queue.extend(answers.pop(0))))
        try:
            got = run.command("refresh 200") == good
        except devboard.Failed:
            got = False
        except Exception as e:  # Silent must not come out
            got = repr(e)
        bad += [f"{name}: {got}, sent {len(out)} times, left {queue}"] if got is not ok or len(out) != sent or ok and queue else []
    said, loaded, words = [], [], ["no", "yes"]
    run = M.Run(types.SimpleNamespace(data={"role": "first"}), None, "/dev/adapter", types.SimpleNamespace(say=said.append, load=loaded.append, ask=lambda step, kind, *a: words.pop(0) if kind == "only" else "/dev/null"))
    run.do_load({"id": "load", "lit": False})
    return bad + ([] if not words and said == ["  Unplug the others."] and loaded == ["/dev/null"] else [f"loading: {said} {loaded}"])


def power_in_hand(M=V):
    """The start text after a person switched the power, wherever it comes. After that, and for any other reason, a start is a STOP. Without a board."""
    bad, t0, on, crash = [], "T0. Dark.", "Start after power-on-or-RESET. Dark, mode T0. Type help.", "Start after crash. Dark, mode T0. Type help."
    info = "info: mac=02"
    for name, answers, ok in (
        ("was there before", [[t0], [t0]], True), ("before the first answer", [[info, on, t0], [t0]], True), ("after the first answer", [[t0], [info, on, t0]], True),
        ("took the first command with it", [[info, on], [t0], [t0]], True), ("crash", [[t0], [info, crash, t0]], False), ("later", [[t0], [t0], [on, "Dark. Clock set"]], False),
    ):  # fmt: skip
        queue, log, left = [], [], [*answers, ["Dark. Clock set"]] if name != "later" else list(answers)

        def lines(seconds, queue=queue, log=log):
            while queue:
                log.append(queue.pop(0))
                yield log[-1]

        board = types.SimpleNamespace(log=log, speed=1, lines=lines, send=lambda text, queue=queue, left=left: queue.extend(left.pop(0)), info=lambda: (["mac=02"], ""))
        run = M.Run(types.SimpleNamespace(data={"role": "first", "mac": None}), None, "/dev/adapter", None, lambda board=board: board)
        try:
            run.connect()
            got = run.command("clock 10") == "Dark. Clock set" and not left
        except M.Halt:
            got = False
        except Exception as e:
            got = repr(e)
        bad += [f"start text, {name}: {got}"] if got is not ok else []
    return bad


class Replugs(Script):
    """The clock does not stand still in T0. Before 'again' the person switches the power off and on."""

    def ask(self, step, kind, prompt, timeout=None, beat=None):
        if kind == "again":
            self.asked.append((step["id"], kind, timeout, step["lit"]))
            self.always.pop("leak", None)
            self.set()
            self.power_cycle()
            return "again" if sum(a[1] == kind for a in self.asked) < 3 else "no"
        return super().ask(step, kind, prompt, timeout, beat)


class Resets(Script):
    """The board starts again by itself while the person reads the meter."""

    def ask(self, step, kind, prompt, timeout=None, beat=None):
        answer = super().ask(step, kind, prompt, timeout, beat)
        if kind == "value":
            self.power_cycle()
        return answer


def starts(work, fake, good, M=V):
    """The power goes off and on before 'again': no fault, also if the start comes late. A start while a meter is read: STOP."""
    steps = [s["id"] for s in V.load_steps("other")]
    (late, who), (alone, _) = [
        ((s := session(work, fake, "other", before=(good, name), quit_at=[(steps[steps.index(name) + 1], k) for k in ("setup", "ready", "look", "value")], who=who, world=world, M=M))[0].data["results"].get(name), s[1])
        for name, who, world in (("quiet", Replugs, {"late": 1000, "leak": 10}), ("amps_4", Resets, {}))]  # fmt: skip
    return ([] if late and late["result"] == "PASS" and sum(a[1] == "again" for a in who.asked) == 1 else [f"power off and on before 'again': {late}"]) + ([] if alone and alone["result"] == "STOP" and "Start after power-on" in alone["note"] else [f"a start by itself: {alone}"])


class Turns(Script):
    """The board runs already. The power goes off and on at the steps that turn the plug over or feel the cable at J2, and nowhere else."""

    def power_cycle(self):
        pass

    def ask(self, step, kind, prompt, timeout=None, beat=None):
        if kind == "ready" and step["id"] in ("turned", "load_turned", "J2_inner"):
            if not self.process:
                self.open_board()
            super().power_cycle()
        return super().ask(step, kind, prompt, timeout, beat)


def turns(work, fake, good, M=V):
    """The start text after `turned`, `load_turned` and `J2_inner` is no fault, also if it comes late."""
    bad = []
    for since, until, wanted in (("turned", "d2", ("turned", "load_turned", "serial", "identity", "joints")), ("J2_inner", "black_look", ("J2_inner", "idle_T0", "idle_T1"))):
        for late in (0, 1000):
            f, who, _, _ = session(work, fake, "other", before=(good, since), world={"late": late}, quit_at=[(until, "look")], who=Turns, M=M)
            bad += [f"{n}, start {late} ms late: {f.result(n)}, {who.said[-3:]}" for n in wanted if f.result(n) != "PASS"]
    return bad


def quieter(M=V):
    """M13: the worse place of the closed clock counts. And the minutes that a step makes a person wait are in the list. Without a board."""
    bad, step = [], next(s for s in M.load_steps("first") if s["id"] == "m13_closed")
    for loud, want in ((["66 dB", "61 dB"], 9), (["72 dB", "65 dB"], 5), (["75 dB", "74 dB"], -4)):
        sent = []
        run = M.Run(types.SimpleNamespace(data={"role": "first", "results": {"m13_1m": {"value": 70.0}}}), None, None, types.SimpleNamespace(say=lambda text: None, ask=lambda step, kind, *a, loud=loud: "ok" if kind == "placed" else loud.pop(0)))
        run.b = types.SimpleNamespace(ask=lambda text, pattern, sent=sent: sent.append(text))
        got = run.do_quieter(step)[0]
        bad += [f"{want}: {got}, {sent}"] if abs(got - want) > 1e-9 or sent != ["tone 2700 60", "tone 2700 60", "tone off"] or step["expect"].has(got) != (want <= 6) else []
    text = M.listing(M.load_steps("other"))
    return bad + ([] if " 0.8 hours of waiting" in text else [text.splitlines()[-2]])


def chip_sensor(M=V):
    """M4: the correction of the chip's sensor, and the mean of its last 60 lines. By hand, without a board."""
    bad, steps = [], {s["id"]: s for s in M.load_steps("first")}

    def one(room, ages, shown):
        """(result or what was wrong, the questions in their order)"""
        run, asked = M.Run(types.SimpleNamespace(data={"role": "first", "results": {}}), None, None, None), []
        run.b = "from before: not used"

        def power():
            run.b = types.SimpleNamespace(log=["t=9999 chip=60C"], lines=lambda seconds: [])

        def status(count):
            run.b.log += [f"t={t} T0 dark lux=1.00 chip={c}C wifi=-dBm" for t, c in zip(ages, shown, strict=True)]
            return [{"line": line} for line in run.b.log[-count:]]

        run.person = types.SimpleNamespace(second=1, say=lambda text: None, ask=lambda step, kind, *a: asked.append((kind, run.b)) or {"room": f"{room} C", "power": "ok"}[kind])
        run.connect, run.status = power, status
        try:
            return run.do_chip_room(steps["chip_room"])[0], asked
        except devboard.Failed as e:
            return str(e), asked

    fresh = range(3, 13)
    got, asked = one(24, fresh, [27] * 5 + [28] * 5)
    bad += [f"correction {got}, asked {asked}"] if got != 24 + 1 - 27.5 or asked != [("room", None), ("power", None)] else []
    for room, ages, words in ((24, range(300, 310), "warm already"), (24, range(52, 62), "warm already"), (17, fresh, "the room must have"), (31, fresh, "the room must have")):
        got = one(room, ages, [27] * 10)[0]
        bad += [f"room {room}, power for {ages[-1]} s: {got}"] if words not in str(got) else []
    run = M.Run(types.SimpleNamespace(data={"role": "first", "results": {"chip_room": {"value": -2.5}, "heat_closed_1.0": {"rounds": [{"back": 50}, {"back": 65}], "chip": [40, 63.5]},
                                                                          "heat_open_0.5": {"rounds": [{"back": 30}], "chip": [35.5]}, "heat_T2": {"rounds": [{"back": 30}], "chip": [32.5]}}}), None, None, None)  # fmt: skip
    for name, want in (("closed_1.0", 4), ("open_0.5", -3), ("T2", 3)):
        got = run.do_heat_chip(steps[f"heat_chip_{name}"])[0]
        bad += [f"heat_chip_{name}: {got}, not {want}"] if got != want else []
    run.b = types.SimpleNamespace(log=["t=1 chip=90C"] * 5 + ["t=2 chip=50C"] * 40 + ["T5 holds", "t=3 chip=-4C", "t=4 chip=44C"] * 30)
    bad += ["mean of 60 lines"] if (run.chip(60), run.chip(500, 5)) != (20, (50 * 40 + 40 * 30) / 100) else []
    low = steps["heat_chip_open_0.5"]
    run.folder = Path("nowhere")
    bad += ["-3 C is not taken"] if (run.judge(low, -3), run.judge(low, 8), run.judge(low, -11)) != ("PASS", "OUTSIDE", "OUTSIDE") else []
    return bad


class Roams(Script):
    """The board finds another access point while it is turned."""

    def ask(self, step, kind, prompt, timeout=None, beat=None):
        if kind == "turn" and sum(a[1] == "turn" for a in self.asked) == 3:
            self.set(ap=2)
        return super().ask(step, kind, prompt, timeout, beat)


def signal_faults(work, fake, good):
    """M12: another access point, or a wrong channel, never gives a value."""
    def one(who, world):
        f, who, lit, _ = session(work, fake, "first", before=(good, "m12_wifi"), quit_at=[("m12_clock", "ready")], who=who, world=world)
        return f, who, any("not one access point on channel 6" in t for t in who.said)

    with ThreadPoolExecutor(2) as pool:
        roams, channel = pool.submit(one, Roams, {}), pool.submit(one, Script, {"other_channel": 1})
    f, who, said = roams.result()
    bad = [] if said and f.data["results"]["m12_bare"]["ap"] == "6/0002" else [f"roams: {who.said[-4:]}"]
    f, who, said = channel.result()
    return bad + ([] if said and f.result("m12_bare") == "OUTSIDE" and not f.result("m12_clock") else [f"channel: {who.said[-4:]}"])


class Sees(Script):
    """Tells 200 from 500 pictures per second every time, and finds the night too bright."""

    def ask(self, step, kind, prompt, timeout=None, beat=None):
        answer = super().ask(step, kind, prompt, timeout, beat)
        if kind == "which":
            return (self.folder / "lit").read_text().split()[-1].split("@")[1]
        return "no" if kind == "night" else answer


def blind_order(M=V):
    """M8: five pictures of each rate, in an order that nobody can know: 20 runs, not all alike. Without a board."""
    bad, orders = [], set()
    run = M.Run(types.SimpleNamespace(data={"role": "first"}), None, None, None)
    for _ in range(20):
        rate, asked = [], []

        class Person:
            second = 1
            say = staticmethod(lambda text: None)
            ask = staticmethod(lambda step, kind, *a: "ok" if kind == "shown" else asked.append(rate[-1]) or "200")

        run.person, run.command = Person, lambda text: rate.append(text.split()[1]) if text.startswith("refresh") else None
        right = run.do_blind(None)[0]
        bad += [f"{asked}, right {right}"] if sorted(asked) != ["200"] * 5 + ["500"] * 5 or right != 5 else []
        orders.add(tuple(asked))
    return bad + (["the same order in every run"] if len(orders) < 2 else [])


class Leaves(Script):
    """Stops the program right after the blind test and starts it again. The board keeps its power."""

    left = False

    def power_cycle(self):
        pass

    def say(self, text):
        super().say(text)
        if text.endswith("] flicker") and not self.left:
            self.left = True
            raise KeyboardInterrupt


def after_blind(work, fake, good, who=Script, fault=("nothing", "def main():", "def main():")):
    """M8: the blind test ends with 500; the step after it must light the panel at 200 again. For this the step `flicker` comes after it, in the same part."""
    M, load = broken(fault), V.load_steps
    M.random = types.SimpleNamespace(shuffle=lambda order: order.sort())

    def moved(role):
        steps = load(role)
        i = next(i for i, s in enumerate(steps) if s["id"] == "flicker")
        assert steps[i + 1]["id"] == "flicker_blind"
        steps[i], steps[i + 1] = steps[i + 1], steps[i]
        return steps

    M.load_steps = moved
    after = next(s["id"] for s, before in zip(load("first")[1:], load("first")) if before["id"] == "flicker_blind")
    f, who_, lit, _ = session(work, fake, "first", before=(good, "flicker"), quit_at=[(after, "setup")], who=who, runs=1 + (who is Leaves), M=M)
    blind = [t for t in lit if t.startswith("T2@")]
    ok = f.result("flicker") == "PASS" and blind[-2:] == ["T2@500", "T2@200"] and blind == lit and getattr(who_, "left", True)
    return [] if ok else [f"{who.__name__}: {lit}, {who_.said[-3:]}"]


class Waits(Script):
    """Dark-adapted eyes: a minute is 2 s of the board. Notes how long the picture was lit before the question."""

    second = 2 / 60
    seen = None

    def ask(self, step, kind, prompt, timeout=None, beat=None):
        if kind == "night" and self.seen is None:
            log = self.last.log
            held = max(i for i, line in enumerate(log) if "T2 holds level " in line)
            self.seen = sum(m["mode"] == "2" and int(m["level"]) > 0 for m in map(devboard.STATUS.search, log[held:]) if m)
        return super().ask(step, kind, prompt, timeout, beat)


def night(work, fake, good, M=V):
    """M8: the panel takes 0.15 A without light, so only the reading of T1 plus 0.1 A gives light. And 10 minutes of it before the questions."""
    steps = [s["id"] for s in V.load_steps("first")]
    f, who, _, _ = session(work, fake, "first", before=(good, "night"), quit_at=[(steps[steps.index("night") + 1], "setup")], who=Waits, M=M)
    got = f.data["results"].get("night", {})
    return [] if got.get("result") == "PASS" and got["value"] in (1, 2) and who.seen >= 19 else [f"night: {got}, lit for {who.seen} of 20 s"]


def eyes(work, fake, good):
    """M8: who always says 200 is right 5 times of 10; who sees the difference is right 10 times, and that is outside."""
    def one(name, after):
        return session(work, fake, "first", before=(good, name), quit_at=[after], who=Sees)[0].data["results"].get(name, {})

    steps = [s["id"] for s in V.load_steps("first")]
    with ThreadPoolExecutor(2) as pool:
        blind, night = (pool.submit(one, n, (steps[steps.index(n) + 1], "setup")) for n in ("flicker_blind", "night"))
    blind, night, guess, dark = blind.result(), night.result(), good.data["results"]["flicker_blind"], good.data["results"]["night"]
    bad = [] if (blind["result"], blind["value"], guess["result"], guess["value"]) == ("OUTSIDE", 10, "PASS", 5) else [f"blind: {blind}, {guess}"]
    return bad + ([] if night["result"] == "OUTSIDE" and "Dark enough" in night["note"] and dark["value"] in (1, 2) else [f"night: {night}, {dark}"])


def nobody():
    """The real Terminal gives up when nobody answers."""
    r, w = os.pipe()
    beats = []
    old, sys.stdin = sys.stdin, os.fdopen(r)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            V.Terminal().ask(None, "value", "", 0.1, lambda: beats.append(1))
        return ["waited for ever"]
    except V.Quit:
        return [] if beats else ["no sign of life while waiting"]
    finally:
        sys.stdin = old
        os.close(w)


def commands():
    """--accept takes no STOP and no skipped step; --redo of a gate opens nothing behind it."""
    bad = []
    with tempfile.TemporaryDirectory() as d:
        call = lambda *a: subprocess.run([sys.executable, HERE / "validate.py", "--dir", d, "--board", "4", *a], capture_output=True, text=True, stdin=subprocess.DEVNULL)  # noqa: E731
        f = V.File(d, "4")
        f.data["role"] = "other"
        steps = {s["id"]: s for s in V.load_steps("other")}
        f.put(steps["way_C2"], "STOP"), f.put(steps["way_D1"], "SKIPPED"), f.put(steps["warm_0.5"], "OUTSIDE", 4.7), f.put(steps["warm_1.0"], "PASS", 4.9)
        for name, ok in (("way_C2", False), ("way_D1", False), ("warm_1.0", False), ("warm_0.5", True)):
            r = call("--accept", name, "--why", "test")
            if (r.returncode == 0) != ok or (V.File(d, "4").result(name) == "ACCEPTED") != ok:
                bad.append(f"--accept {name}: {r.stdout[-200:]}{r.stderr[-200:]}")
        if call("--accept", "warm_1.0").returncode == 0 or call("--first").returncode == 0:
            bad.append("accept without a reason, or a changed role")
        r = call("--redo", "way_C2")
        if V.File(d, "4").data["results"] or len(V.File(d, "4").data["old"]) != 4 or "Stopped" not in r.stdout:
            bad.append(f"--redo of a gate keeps later results: {r.stdout[-300:]}{r.stderr[-300:]}")
    return bad


class Air(Script):
    """The leads touch nothing until the program says so. Does not read the first words."""

    def ask(self, step, kind, prompt, timeout=None, beat=None):
        if kind == "value" and step["how"] == "meter" and not any("The leads touch nothing" in t for t in self.said):
            self.asked.append((step["id"], kind, timeout, step["lit"]))
            return dead(step)
        return super().ask(step, kind, prompt, timeout, beat)


class OneMeter(Script):
    """Takes the only meter out of the + lead for each voltage: the current stops. Joins the ends after the program has said so."""

    def ask(self, step, kind, prompt, timeout=None, beat=None):
        if step["id"] in ("TP15_1", "TP15_4", "R18_4") and kind == "value":
            again = any(a[:2] == (step["id"], kind) for a in self.asked)
            self.set(load=0.5 if step["id"] == "TP15_1" else 1.9) if again and "join the two ends" in "".join(self.said[-3:]) else self.set(load=0)
            if not self.world["load"]:
                self.asked.append((step["id"], kind, timeout, step["lit"]))
                return "0 V"
        return super().ask(step, kind, prompt, timeout, beat)


def strangers(work, fake, good, M=V):
    """Run 51: slips of a person who reads quickly. All of them must end well."""
    bad, steps = [], [s["id"] for s in V.load_steps("other")]

    def play(who, begin, end, quit_at=(), runs=1):
        f, person, _, _ = session(work, fake, "other", before=(good, begin), quit_at=[*quit_at, (steps[steps.index(end) + 1], "setup")], who=who, runs=runs, M=M)
        part = steps[steps.index(begin) : steps.index(end) + 1]
        return person, [f"{who.__name__} from {begin}: {n} {f.result(n)}" for n in part if f.result(n) != "PASS"]

    for begin, end in (("known_ohm", "cable"), ("known_5V", "BOOT"), ("known_F1", "BOOT_pressed"), ("known_J4", "OE_pin")):  # each group, first without contact
        person, wrong = play(Air, begin, end)
        bad += wrong + ([] if [a[:2] for a in person.asked].count((begin, "value")) == 2 else [f"{begin}: not asked again"])
    person, wrong = play(OneMeter, "amps_1", "radio_shift")
    bad += wrong + [f"{n}: the lost current was not seen" for n in ("TP15_1", "TP15_4", "R18_4") if [a[:2] for a in person.asked].count((n, "value")) != 2]
    for name, last in (("3V3", "Solder three short wires"), ("OE_pin", "The J4 socket is NOT"), ("idle_T0", "Board onto the panel")):  # a break in the middle of a part
        kind = "ready" if name == "OE_pin" else "value" if name == "3V3" else "setup"
        person, _ = play(Script, name, {"3V3": "BOOT", "OE_pin": "OE_pin", "idle_T0": "black_look"}[name], quit_at=[(name, kind)], runs=2)
        words = [t for t in person.said if "how it BEGAN" in t]
        bad += [] if words and all(last in t and "Follow only what was prepared last" in t and "do not do it again" in t for t in words) else [f"going on at {name}: {words or person.said[:3]}"]
    return bad


def main_of(M, folder, typed, *args):
    """The command line of M, with `typed` as input: (what it printed, the board file)."""
    out, old = io.StringIO(), (sys.argv, sys.stdin)
    sys.argv, sys.stdin = ["validate.py", "--dir", str(folder), "--board", "4", *args], io.StringIO(typed)
    try:
        with contextlib.redirect_stdout(out):
            M.main()
    except SystemExit as e:
        out.write(str(e))
    finally:
        sys.argv, sys.stdin = old
    return out.getvalue(), V.File(folder, "4")


def clears(M=V):
    """--redo asks before it clears more than a few results. A wrong role: the way out is named."""
    bad, steps = [], V.load_steps("other")
    for typed, left in (("", 40), ("no\n", 40), ("yes\n", 1)):
        with tempfile.TemporaryDirectory() as d:
            f = V.File(d, "4")
            f.data |= {"role": "other", "results": {s["id"]: {"result": "PASS", "value": None, "note": "", "time": "2026-12-30T10:00"} for s in steps[:40]}}
            f.save()
            said, f = main_of(M, d, typed, "--redo", steps[1]["id"])
            if len(f.data["results"]) != left or "This clears 39 results" not in said:
                bad.append(f"--redo with {typed!r}: {len(f.data['results'])} left, {said[-200:]}")
            if left == 40:
                said, _ = main_of(M, d, "", "--first")
                bad += [] if f"delete {f.path}" in said and "clears its 40 results" in said else [f"--first forgotten: {said[-200:]}"]
    return bad


def names(M=V):
    """Where to measure: with the name that the board prints."""
    run = M.Run(types.SimpleNamespace(data={"role": "first"}), None, None, None)
    step = next(s for s in run.steps if s["id"] == "amps_reset")
    said = [run.where(step, n) for n in ("TP1", "C1.2")]
    return [] if said == ["TP1 (printed '+5V', 22 mm from the left, 56 mm from the top)", "C1.2 (14 mm from the left, 68 mm from the top)"] else said


def needless(M=V):
    """Run 55: a panel with a known buffer needs no step 7e, and the board can still be GOOD. No contact at the known point: no second reading."""
    steps, bad = M.load_steps("first"), []
    level = next(s for s in steps if s["id"] == "clk_level")
    for result, word, open_ in (("SKIPPED", "GOOD", False), ("OUTSIDE", "NOT FINISHED", False), ("PASS", "NOT FINISHED", True)):
        with tempfile.TemporaryDirectory() as d:
            f = M.File(d, "1")
            f.data |= {"role": "first", "results": {s["id"]: {"result": "PASS", "value": None, "note": "", "time": "2026-12-30T10:00"} for s in steps if s is not level}}
            f.put(next(s for s in steps if s["id"] == "clk_known"), result)
            got = M.verdict(steps, f), "clk_known" not in M.blockers(level, steps, f)
            if (got[0][0], got[1]) != (word, open_) or "heat" in got[0][1]:
                bad.append(f"clk_known {result}: {got}")
    return bad


def close_calls(M=V):
    """A reading near its limit is TOO CLOSE, neither PASS nor OUTSIDE: no GOOD board, its own place on the page, what comes `after` stays open. The black current: 0.05 A between two boards shows."""
    steps, bad = M.load_steps("first"), []
    by = {s["id"]: s for s in steps}
    run = types.SimpleNamespace(folder=None, file=None)
    for name, readings in (
        ("m3_ship", ((3.99, "STOP"), (4.54, "OUTSIDE"), (4.56, "TOO CLOSE"), (4.64, "TOO CLOSE"), (4.66, "PASS"))),
        ("m7_worst", ((0.79, "PASS"), (0.81, "TOO CLOSE"), (1.39, "TOO CLOSE"), (1.41, "OUTSIDE"))),
        ("m13_closed", ((3.9, "PASS"), (4.1, "TOO CLOSE"), (7.9, "TOO CLOSE"), (8.1, "OUTSIDE"))),
        ("flicker_blind", ((6, "PASS"), (7, "TOO CLOSE"), (8, "TOO CLOSE"), (9, "OUTSIDE"))),
    ):
        bad += [f"{name} {v}: {got}, not {want}" for v, want in readings if (got := M.Run.judge(run, by[name], v)) != want]
    with tempfile.TemporaryDirectory() as d:
        f = M.File(d, "4")
        f.data |= {"role": "first", "results": {s["id"]: {"result": "PASS", "value": None, "note": "", "time": "2026-12-30T10:00"} for s in steps}}
        f.put(by["flicker_blind"], "TOO CLOSE", 8)
        bad += [] if M.verdict(steps, f)[0] == "WORKS, WITH QUESTIONS" and "**Too close to call" in M.report(f) else ["too close, and the page does not say so"]
        bad += ["the second person is not asked"] if "flicker_blind" in M.blockers(by["flicker_second_8"], steps, f) else []
        said, _ = main_of(M, d, "", "--accept", "flicker_blind", "--why", "test")
        bad += [] if V.File(d, "4").result("flicker_blind") == "ACCEPTED" else [f"cannot be accepted: {said[-200:]}"]
    for name in ("black_supply_cold", "black_panel_cold", "black_supply_warm", "black_panel_warm"):
        bad += [f"{name}: {values}" for values, want in (((0.23, 0.27), False), ((0.23, 0.25, 0.28), True), ((0.23, 0.35), True)) if M.differs(by[name], values) != want]
    return bad


class Slow(Script):
    """Thinks for 70 s (of the board) at the first question while the panel runs."""

    thought = heard = False

    def ask(self, step, kind, prompt, timeout=None, beat=None):
        if timeout and not self.thought:
            self.thought = True
            self.wait(beat)
        return super().ask(step, kind, prompt, timeout, beat)

    def wait(self, beat):
        for _ in range(10):
            time.sleep(7 / SPEED)
            beat()


class Asleep(Slow):
    """The computer sleeps meanwhile, and what the board says is lost."""

    def wait(self, beat):
        time.sleep(70 / SPEED)
        self.heard = any("went silent" in line for line in self.last.lines(1))
        self.last.log.clear()


class Cut(Slow):
    """The wire to the board breaks, the one from the board does not."""

    def wait(self, beat):
        self.last.send = lambda text: None
        super().wait(beat)
        for _ in self.last.lines(3):  # 70 s of text are more than the wire of the simulation holds: an old line would look like a sign of life
            pass


def silence(work, fake, good, M=V):
    """A slow person changes nothing. A silent computer: dark, the step stays open, and the board is not called BAD."""
    bad, steps = [], V.load_steps("other")
    after = steps[next(i for i, s in enumerate(steps) if s["id"] == "black_look") + 1]["id"]

    def one(kind):
        f, who, _, _ = session(work, fake, "other", before=(good, "black_look"), quit_at=[(after, "setup")], who=kind, M=M)
        got = (f.result("black_look"), who.heard or any("went silent" in line for line in who.last.log), V.verdict(steps, f)[0])
        return [] if who.thought and got == (("PASS", False, "NOT FINISHED") if kind is Slow else (None, True, "NOT FINISHED")) else [f"{kind.__name__}: {got}, {who.said[-3:]}"]

    with ThreadPoolExecutor(3) as pool:
        for problems in pool.map(one, (Slow, Asleep, Cut)):
            bad += problems
    return bad


TOOL_FAULTS = [
    ("a skipped gate opens the next step", 'if s.get("gate") and file.result(s["id"]) not in OK:', 'if s.get("gate") and file.result(s["id"]) is None:'),
    ("a value outside opens the next step", 'OK = ("PASS", "ACCEPTED")', 'OK = ("PASS", "ACCEPTED", "OUTSIDE")'),
    ("gates protect nothing", 'if step["phase"].get("power"):', "if False:"),
    ("12 V is taken for 3.3 V", "if not low <= value <= high:\n                if impossible", "if False:\n                if impossible"),
    ("any unit is taken", "if not m or not unit or unit[0] != wanted.kind:", "if not m or not unit:"),
    ("an empty line means yes", "            if answer:\n                return answer", "            return answer or 'yes'"),
    ("a stop value passes", 'if any(r.beyond(value) for r in step["stop"]) or', "if"),
    ("skipped steps do not show in the verdict", 'if v in (None, "SKIPPED")]\n    outside', "if v is None]\n    outside"),
    ("BAD is not said", '    if stop:\n        return "BAD"', '    if False:\n        return "BAD"'),
    ("front and back are swapped", '"front": (7, 0, 1), "back": (3, 4, 5)', '"back": (7, 0, 1), "front": (3, 4, 5)'),
    ("the line forgets the room", 'high[n] - high["room"]', "high[n] - 25"),
    ("the chip's sensor is not corrected", '["chip"][-1] + r["chip_room"]["value"]', '["chip"][-1]'),
    ("the correction has the wrong sign", 'float(step["arg"][0]) - shown,', 'float(step["arg"][0]) - 2 * room + shown,'),
    ("the chip warms itself: forgotten", 'return room + float(step["arg"][0]) - shown', "return room - shown"),
    ("a warm board is taken as cold", "if age > QUICK_S:", "if False:"),
    ("any room is taken", "if not wanted.has(room):", "if False:"),
    ("the chip of the first reading counts", 'r[name]["chip"][-1]', 'r[name]["chip"][0]'),
    ("the mean of all lines, not of the last 60", "line))][-count:]", "line))]"),
    ("lines from before count", "self.b.log[since:]", "self.b.log"),
    ("less than nothing is a STOP", 'low = min(low, -high) if step.get("signed") else low', "pass"),
    ("the long tone goes on over the limit of BZ1", "if hot >= limit:", "if False:"),
    ("a tone that was cut off can pass", '{"result": "OUTSIDE"}', "{}"),
    ("the last reading comes after the tone", 'for part in (1, 2):\n            self.b.ask(f"tone {hz} {seconds}", "Tone of")', 'self.b.ask(f"tone {hz} {seconds}", "Tone of")\n        for part in (1, 2):\n            pass'),
    ("silence is measured during an old tone", 'self.command("tone off")  # the one', "pass  # the one"),
    ("a reading after the end of the tone counts", "if self.sounds() == (0, 0):  # a slow", "if False:  # a slow"),
    ("nobody looks if a tone still sounds at the scope", "if any(int(c.split()[2]) > 1 for", "if any(False for"),
    ("a tone of 1 s must still sound", "if any(int(c.split()[2]) > 1 for", "if any(True for"),
    ("an answer that is only lost counts as a fault", "        except Silent:\n            pass", "        except Silent as e:\n            raise self.dev.Failed(str(e)) from None"),
    ("a wrong answer gets a second try", "(self.dev.Failed if heard else Silent)", "Silent"),
    ("one wrong answer is forgotten with the next line", "heard |= not", "heard = not"),
    ("'open' is no STOP", " or value == self.high == math.inf", ""),
    ("the start after power-on is a fault", 'if self.power and "Start after power-on" in line:', "if False:"),
    ("any start is allowed while we connect", 'if self.power and "Start after power-on" in line:', 'if self.power and "Start after" in line:'),
    ("a start is allowed for ever", "        self.power = False\n", ""),
    ("the first answer is believed", "for _ in range(2):  # the answers", "for _ in range(1):  # the answers"),
    ("the start text is the answer", "                heard = False\n                continue\n", "                heard = False\n"),
    ("the start text is a wrong answer", "                heard = False\n", "                heard = True\n"),
    ("the late answer stays in the line", "for _ in self.b.lines(1):  # the first", "for _ in ():  # the first"),
    ("loads onto any board", 'yes", "no")) == "no":\n            self.person.say("  Unplug', 'yes", "no")) == "":\n            self.person.say("  Unplug'),
    ("the wall is not looked at", "return max(got.values()),", "return min(got.values()),"),
    ("minutes of waiting are not counted", 'step.get("hours") or step.get("wait", 0) / 60', 'step.get("hours", 0)'),
    ("boards that differ are not shown", "return high - low > max(limit, noise)", "return False"),
    ("no step needs its known point", "if n]\n                s[\"send\"]", "if n and not n.startswith('known')]\n                s[\"send\"]"),
    ("--redo clears everything without a question", "if len(later) > FEW:", "if False:"),
    ("--first forgotten: no way out", "To start again: delete", "Not"),
    ("a step that is not needed keeps the board open", 'if result == "SKIPPED" and step.get("optional"):', "if False:"),
    ("what needs it stays open", 'if v in ("LIMIT", "NOT NEEDED")}', 'if v == "LIMIT"}'),
    ("too close is a PASS", 'return "TOO CLOSE"', 'return "PASS"'),
    ("too close is not looked at", 'if step.get("close") and', "if False and"),
    ("too close still makes a GOOD board", 'if v in ("OUTSIDE", "TOO CLOSE", "ACCEPTED")]', 'if v in ("OUTSIDE", "ACCEPTED")]'),
    ("too close is not on the page", '("Too close to call: this reading decides nothing", ("TOO CLOSE",)), ', ""),
    ("too close closes what comes after it", '(*OK, "OUTSIDE", "TOO CLOSE")', '(*OK, "OUTSIDE")'),
    ("too close cannot be accepted", 'not in ("OUTSIDE", "TOO CLOSE") or', '!= "OUTSIDE" or'),
    ("a black current 0.05 A apart is not shown", 'if "differ" in step:', "if False:"),
    ("the printed names are missing", 'if name in step["print"] else ""', 'if False else ""'),
]


STRANGER_FAULTS = [
    ("a known point may read anything", 'if step.get("known") and not', "if False and not"),
    ("a lost current is not seen", "if abs(now - was) > 0.2 * was:", "if False:"),
    ("after a break the part begins again", 'prepared last: {last}" if last else', 'prepared last: {last}" if False else'),
]


WATCH_FAULTS = [
    ("no sign of life", '        self.b.send(f"watch {WATCH_S}")', "        pass"),
    ("watch is never switched on", 'self.b.ask(f"watch {WATCH_S}", "Watch on")', "pass"),
    ("its own sleep is not noticed", "if silent > WATCH_S:", "if False:"),
    ("a silent computer makes a BAD board", 'if "went silent" in line:', "if False:"),
]


TURN_FAULTS = [("the start after a turned plug is a fault", 'if self.power and "Start after power-on" in line:', "if False:")]
START_FAULTS = [("power off and on before 'again' is a fault", "self.power = self.power or not self.now", "pass")]
ORDER_FAULTS = [("the order of the blind test is known", "random.shuffle(order)", "order.sort()")]
PART_FAULTS = [
    ("a tone that never ends passes", "if (after := self.sounds()) != (0, 0):", "if (after := self.sounds()) is None:"),
    ("a wrong U9 passes", 'if got != step["arg"][0]:', "if False:"),
    ("'not sure' is a yes", '"not sure": "UNSURE"', '"not sure": "PASS"'),
    ("the axis may be the same twice", "if name != step[\"id\"] and old and old[1] == up[1]:", "if False:"),
    ("a tilted board passes", 'if not all(Range(step["others"]).has(v) for v in rest):', "if False:"),
]
BLIND_FAULTS = [
    ("the blind test leaves its rate to the next step", "        self.settings = {}  # what we leave behind is not the start value\n", ""),
    ("no step asks for 200", '"refresh": "200", ', ""),
]
NIGHT_FAULTS = [
    ("the night test forgets the current without light", 'max(0.1, self.read("amps")[0] + 0.1)', "0.1"),
    ("the eyes get no time for the dark", 'self.hold(10, "Let your eyes', 'self.hold(0, "Let your eyes'),
]


def broken(fault):
    text, (name, old, new) = (HERE / "validate.py").read_text(), fault
    assert text.count(old) == 1, f"{name}: {text.count(old)}"
    M = types.ModuleType("broken")
    M.__file__ = str(HERE / "validate.py")
    exec(compile(text.replace(old, new), "broken", "exec"), M.__dict__)
    return M


def main():
    failed = 0

    def tell(name, problems, detail=""):
        nonlocal failed
        failed += bool(problems)
        print(f"{'FAILED' if problems else 'ok    '}  {name}{detail}", *problems[:60], sep="\n        " if problems else "", flush=True)

    tell("gates", gates()), tell("answers", answers()), tell("arithmetic", arithmetic()), tell("the chip's own sensor", chip_sensor()), tell("ten minutes of tone", long_tone()), tell("silence and tones with a slow person", tones()), tell("a command without an answer", asked_again()), tell("the start text after a power switch", power_in_hand()), tell("the closed clock against the open board", quieter()), tell("the order of the blind test", blind_order()), tell("nobody there", nobody()), tell("--accept, --redo", commands()), tell("--redo and --first ask or explain", clears()), tell("printed names", names()), tell("a step that this panel does not need", needless()), tell("too close to call, and the black current", close_calls())
    work = tempfile.mkdtemp()
    try:
        fakes = {"good": compile_fake(work, "good")}
        for name, (old, new) in CORE_FAULTS.items():
            assert CORE.count(old) == 1
            fakes[name] = compile_fake(work, name, CORE.replace(old, new))
        with ThreadPoolExecutor(8) as pool:  # they mostly wait: together about one core
            one = pool.submit(session, work, fakes["good"], "first")
            breaks = [("way_U1", "look"), ("ohm_F1", "value"), ("3V3", "value"), ("d2", "look"), ("TP15_4", "value"), ("black_look", "look"), ("warm_1.0", "value"), ("pixels_16", "look")]
            two = pool.submit(session, work, fakes["good"], "other", quit_at=breaks, runs=len(breaks) + 1)
            other, who2, _, _ = two.result()
            todo = [s for s in V.load_steps("other") if s.get("gate")]
            guards = [pool.submit(protects, s, other, fakes, work, "other") for s in todo if other.result(s["id"])]
            quiet = [pool.submit(silence, work, fakes["good"], other, M) for M in (V, *map(broken, WATCH_FAULTS))]
            slips = [pool.submit(strangers, work, fakes["good"], other, M) for M in (V, *map(broken, STRANGER_FAULTS))]
            begun = [pool.submit(starts, work, fakes["good"], other, M) for M in (V, *map(broken, START_FAULTS))]
            turned = [pool.submit(turns, work, fakes["good"], other, M) for M in (V, *map(broken, TURN_FAULTS))]
            late = pool.submit(session, work, fakes["good"], "first", world={"late": 1000})
            parts = [pool.submit(new_parts, work, fakes, other, M) for M in (V, *map(broken, PART_FAULTS))]
            stranger = pool.submit(session, work, fakes["good"], "other", before=(other, "idle_T0"), mac=9)
            got = [g.result() for g in guards]
            tell("a planted fault at every step that protects", [f"{n}: {p}" for n, p in got if p] or ["not all"] * (len(got) != len(todo)), f": {len(got)}")
            good, who, lit, folder = one.result()
            weak = pool.submit(session, work, fakes["good"], "first", before=(good, "m3_C_1.0"), bad={("m3_C_1.0", "value"): ["3.8 V"]})
            hot = pool.submit(session, work, fakes["good"], "second", before=(good, "heat_closed_0.5"), bad={("heat_closed_0.5", "point:back"): ["71 C"]})
            roam = pool.submit(signal_faults, work, fakes["good"], good)
            look = pool.submit(eyes, work, fakes["good"], good)
            blind = [pool.submit(after_blind, work, fakes["good"], good, *a) for a in ((Script,), (Leaves,), (Script, BLIND_FAULTS[0]), (Leaves, BLIND_FAULTS[1]))]
            dark = [pool.submit(night, work, fakes["good"], good, M) for M in (V, *map(broken, NIGHT_FAULTS))]
            state = {n: r["result"] for n, r in good.data["results"].items() if r["result"] != "PASS"}  # closed at 1.5 A: the plan expects the first limit
            tell("good board, all measurements", ([] if V.verdict(V.load_steps("first"), good)[0] == "GOOD" else [V.report(good)[:1500], *who.said[-6:]]) + (["never lit"] if not lit else []), f": {len(good.data['results'])} steps {state or ''}")
            tell("good board, stopped 8 times", [] if V.verdict(V.load_steps("other"), other)[0] == "GOOD" and not who2.quit_at else [V.report(other)[:1500], *who2.said[-6:]], f": {len(other.data['results'])} steps")
            free = [a[0] for a in who.asked + who2.asked if a[3] and a[1] in ("value", "look") and a[2] is None]
            stored = {n: (len(r["rounds"]), r.get("chip")) for n, r in good.data["results"].items() if "rounds" in r}
            t2 = good.data["results"]["heat_chip_T2"]["value"]
            tell("the chip's temperature with every heat reading", [f"{n}: {v}" for n, v in stored.items() if not v[1] or len(v[1]) != v[0] or not 15 <= v[1][-1] <= 80] + ["not all"] * (len(stored) != 7)
                 + [f"T2: {t2}"] * (abs(t2 - 3) > 0.01))  # fmt: skip
            tell("a time limit for every answer while the panel is lit", free)
            tell("reports", reports(good))
            tell("one bad joint", loose_joints(work, fakes["good"], other))
            tell("no Wi-Fi name or password in our files", [p.name for p in folder.iterdir() if AP in (t := p.read_text()) or PASSWORD in t] + [] if any(a[1] == "password" for a in who.asked) else ["never asked"])
            tell("one access point, one channel", roam.result())
            tell("200 or 500 pictures per second, and the night", look.result())
            here, again, *blind = [b.result() for b in blind]
            tell("200 again after the blind test, also after a new start of the program", here + again)
            adapted, *dark = [d.result() for d in dark]
            tell("the night: above the current without light, after 10 minutes", adapted)
            silent, *mutants = [q.result() for q in quiet]
            tell("a slow person, a computer that sleeps, a cut wire", silent)
            begun, *starters = [b.result() for b in begun]
            tell("power off and on before 'again', a start by itself", begun)
            turned, *turners = [t.result() for t in turned]
            tell("power off and on at turned, load_turned and J2_inner", turned)
            f, w, _, _ = late.result()
            tell("good board, every start text comes late", [] if V.verdict(V.load_steps("first"), f)[0] == "GOOD" else [V.report(f)[:1500], *w.said[-6:]])
            fitted, *parts = [p.result() for p in parts]
            tell("buzzer and U9: missing, wrong identity, a tone that never ends, a tap during the tone", fitted)
            slipped, *slips = [s.result() for s in slips]
            tell("no contact, one meter, a break in the middle of a part", slipped)
            missed = [f[0] for f in TOOL_FAULTS if not (arithmetic(M := broken(f)) or chip_sensor(M) or long_tone(M) or tones(M) or asked_again(M) or power_in_hand(M) or quieter(M) or names(M) or needless(M) or close_calls(M) or answers(M) or clears(M) or reports(good, M) or gates(M))]  # the slow one last
            slow = list(zip(PART_FAULTS + WATCH_FAULTS + STRANGER_FAULTS + BLIND_FAULTS + NIGHT_FAULTS + START_FAULTS + TURN_FAULTS, parts + mutants + slips + blind + dark + starters + turners, strict=True)) + [(f, blind_order(broken(f))) for f in ORDER_FAULTS]
            missed += [f[0] for f, problems in slow if not problems]
            if "-v" in sys.argv:
                print(*(f"{f[0]}: {p}" for f, p in slow), sep="\n")
            tell("faults in validate.py itself", [f"MISSED: {m}" for m in missed], f": {len(TOOL_FAULTS) + len(slow)}")
            f, w, light, _ = stranger.result()
            tell("another board at the same port", [] if not light and any("this is not board 1" in t for t in w.said) and not f.result("idle_T0") else w.said[-3:])
            f, w, _, _ = weak.result()
            tell("a weak supply is not a bad board", [] if f.result("m3_C_1.0") == "STOP" and V.verdict(V.load_steps("first"), f)[0] != "BAD" and f.result("m3_C_1.2") is None else [str(V.verdict(V.load_steps("first"), f))])
            f, w, _, _ = hot.result()
            note = f.data["results"].get("heat_closed_0.5", {}).get("note", "")
            tell("heat stops at the first limit", [] if "stopped by a limit" in note and f.result("heat_closed_1.0") is None and f.result("heat_closed_0.5") == "LIMIT" and V.verdict(V.load_steps("second"), f)[0] == "GOOD" else [note, V.report(f)[:1500]])
        if "--page" in sys.argv:
            print("\n" + V.report(good))
    finally:
        shutil.rmtree(work)
    print("\nNOT PROVED" if failed else "\nALL PROVED")
    return failed


if __name__ == "__main__":
    sys.exit(bool(main()))
