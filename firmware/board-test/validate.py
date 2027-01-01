#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyserial==3.5"]
# ///
"""Lead a person through the test of one board, and write one page about it.

    ./validate.py --board 1 --first --port /dev/cu.usbserial-XXXX   first board: all measurements
    ./validate.py --board 2 --second --port ...                     second board: also noise (M7) and heat (M4)
    ./validate.py --board 3 --port ...                              the others
    ./validate.py --board bench                                     supplies (M1) and box (M5), no board needed
    ./validate.py --board 3 --report                                the page again
    ./validate.py --compare                                         all boards side by side
    ./validate.py --list [--first | --second]                       all steps, and the time they take

PORT is the 3.3 V serial adapter at TP8 to TP10. Every answer is stored at once: stop with 'quit', go on with the same command.
At any question: a number with its unit (4.98 V), yes, no, ok, skip, or quit.
    --redo ID              measure a step again, for example after a repair
    --accept ID --why TEXT the owner accepts a value outside the expected range (never a STOP)
"""

import argparse
import datetime
import json
import math
import os
import random
import re
import select
import statistics
import sys
import time
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "scripts")]
OK = ("PASS", "ACCEPTED")
UNITS = {"v": ("V", 1), "mv": ("V", 1e-3), "a": ("A", 1), "ma": ("A", 1e-3), "ohm": ("ohm", 1), "kohm": ("ohm", 1e3), "k": ("ohm", 1e3), "Mohm": ("ohm", 1e6), "mohm": ("ohm", 1e-3),
         "uf": ("F", 1e-6), "mf": ("F", 1e-3), "nf": ("F", 1e-9), "c": ("C", 1), "ns": ("s", 1e-9), "us": ("s", 1e-6), "ms": ("s", 1e-3), "s": ("s", 1), "mhz": ("Hz", 1e6), "khz": ("Hz", 1e3), "g": ("g", 1), "lx": ("lx", 1),
         "%": ("%", 1), "dbm": ("dBm", 1), "db": ("dB", 1), "": ("", 1)}  # fmt: skip
POSSIBLE = {"V": (-6.5, 6.5), "A": (-0.1, 10), "ohm": (0, math.inf), "F": (0, 0.05), "C": (5, 150), "s": (-1e-6, 2), "g": (0, 2), "Hz": (0, 1e8), "lx": (0, 1e5), "%": (0, 100), "dBm": (-120, 0), "dB": (-100, 100), "": (0, 1e4)}
IDLE_MINUTES = 20  # nobody answers while the panel is lit: dark
WATCH_S = 60  # the firmware makes the panel dark after this silence, for example if this computer falls asleep
BEAT_S = 15  # a sign of life while we wait
READINGS = 50  # M12: in each direction
QUICK_S = 60  # M4: a cold board counts as cold for so long after it got power (our choice)
FEW = 5  # --redo clears so many results without a question


class Quit(Exception):
    pass


class Silent(Exception):
    """Nothing at all came back to a command: this computer may only be busy."""


class Halt(Exception):
    """The step failed in a way that ends the run."""


# ---------------------------------------------------------------- the data file


def unit_of(text):
    text = text.strip().replace("Ω", "ohm").replace("µ", "u").replace("°", "")
    return UNITS.get(text) if text in ("Mohm", "mohm") else UNITS.get({"m": "?", "M": "Mohm"}.get(text, text.lower()))


class Range:
    """'4.75 to 5.35 V', 'over 1 kohm', 'under 0.2 ohm', in base units."""

    def __init__(self, text):
        self.text = text
        if m := re.fullmatch(r"(-?[\d.]+) to (-?[\d.]+) ?(\S*)", text):
            low, high = float(m[1]), float(m[2])
        elif m := re.fullmatch(r"(over|under) (-?[\d.]+) ?(\S*)", text):
            low, high = (float(m[2]), math.inf) if m[1] == "over" else (-math.inf, float(m[2]))
        else:
            raise ValueError(f"not a range: {text}")
        self.unit = m[3]
        self.kind, factor = unit_of(self.unit)
        self.factor, self.low, self.high = factor, low * factor, high * factor

    def has(self, value, tolerance=0):
        e = 1e-9 * max(1, abs(value)) if math.isfinite(value) else 0
        return self.low - tolerance - e <= value <= self.high + tolerance + e

    def beyond(self, value):  # for a stop: 'over 5.5 V' starts just above 5.5
        return self.low < value < self.high or value == self.high == math.inf  # "open" is over every limit

    def show(self, value):
        if math.isinf(value):
            return "open"
        v = value / self.factor
        return f"{v:.0f} {self.unit}".strip() if abs(v) >= 1000 else f"{v:.3g} {self.unit}".strip()


def fill(value, words):
    if isinstance(value, str):
        whole = re.fullmatch(r"\{(\d+)\}", value)
        return words[int(whole[1])] if whole else re.sub(r"\{(\d+)\}", lambda m: str(words[int(m[1])]), value)
    return [fill(v, words) for v in value] if isinstance(value, list) else value


def load_steps(role, path=HERE / "steps.toml"):
    """Steps in order for role first, second, other or bench; None = all."""
    boards = {"first": ("all", "two", "first"), "second": ("all", "two"), "other": ("all",), "bench": ("bench",)}.get(role)
    out, data = [], tomllib.loads(path.read_text())
    word = lambda text: re.sub(r"<(\w+)>", lambda m: data["words"][m[1]], text)  # noqa: E731
    speak = lambda text: word(word(text))  # noqa: E731  a word may use another one
    for phase in data["phase"]:
        phase["setup"], steps = speak(phase["setup"]), []
        for raw in phase.pop("step"):
            for words in raw.pop("each", [None]):
                s = {k: fill(v, words) if words else v for k, v in raw.items()}
                s["phase"], s["boards"] = phase, s.get("boards", phase.get("boards", "all"))
                s["ready"], s["print"] = speak(s.get("ready", "")), data["pads"]
                s["one_meter"], s["on"] = speak("<METER>"), speak("<ON>")
                if " to " in s.get("at", ""):
                    s["at"], s["gnd"] = s["at"].split(" to ")
                s.setdefault("min", 0.1 if s["how"] == "auto" else 1)
                for key in ("needs", "after"):
                    s[key] = [n for n in s.get(key, []) if n]
                s["send"] = [c.strip() for c in s.get("send", "").split(";") if c.strip()]
                s["lit"] = bool(phase.get("panel")) and any(re.match(r"t[2356]|t8.*white", c) for c in s["send"]) or s.get("do") == "self_light" or s.get("arg") == ["clock"]
                s["expect"] = Range(s["expect"]) if "expect" in s else None
                s["close"] = Range(s["close"]) if "close" in s else None
                s["stop"] = [Range(t) for t in s["stop"].split(", ")] if "stop" in s else []
                place = next((i + 1 for i, o in enumerate(steps) if o["id"] == s.get("after_id")), len(steps))
                steps.insert(place, s)
        out += [s for s in steps if boards is None or s["boards"] in boards]
    return out


def places(steps, board):
    """{"U5.8": (x, y)} for every probe point of the steps, from the text of a board file.

    Millimetres from the left and from the top edge of the board (Edge.Cuts), parts toward you, antenna up."""
    from sexpr import kids, props, sexpr

    board, where = sexpr(board), {}
    edge = [p for kind in ("gr_line", "gr_arc", "gr_rect") for g in kids(board, kind) if kids(g, "layer")[0][1] == "Edge.Cuts" for t in ("start", "end") for p in kids(g, t)]
    left, top = min(float(p[1]) for p in edge), min(float(p[2]) for p in edge)
    for part in kids(board, "footprint"):
        ref, at = props(part)["Reference"], [float(v) for v in kids(part, "at")[0][1:]]
        turn = math.radians(at[2] if len(at) > 2 else 0)
        where[ref] = (at[0], at[1])
        for pad in kids(part, "pad"):
            x, y = (float(v) for v in kids(pad, "at")[0][1:3])
            where.setdefault(f"{ref}.{pad[1]}", (at[0] + x * math.cos(turn) + y * math.sin(turn), at[1] - x * math.sin(turn) + y * math.cos(turn)))
    need = {s[k] for s in steps for k in ("at", "gnd") if s.get(k)} | {n for s in steps for n in s.get("show", [])}
    if missing := need - set(where):
        raise ValueError(f"not on the board: {sorted(missing)}")
    return {n: (round(where[n][0] - left), round(where[n][1] - top)) for n in need}


# ---------------------------------------------------------------- the file of a board


class File:
    def __init__(self, folder, board):
        self.path = Path(folder) / f"board-{board}.json"
        self.data = json.loads(self.path.read_text()) if self.path.exists() else {"board": board, "role": None, "mac": None, "results": {}, "old": []}

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        new = self.path.with_suffix(".new")
        new.write_text(json.dumps(self.data, indent=1))
        os.replace(new, self.path)

    def put(self, step, result, value=None, note="", **extra):
        if result == "SKIPPED" and step.get("optional"):
            result = "NOT NEEDED"
        self.data["results"][step["id"]] = {"result": result, "value": value, "note": note, "time": datetime.datetime.now().isoformat(timespec="minutes"), **extra}
        self.save()

    def result(self, name):
        return self.data["results"].get(name, {}).get("result")

    def forget(self, name):
        self.data["old"].append({"id": name, **self.data["results"].pop(name)})
        self.save()


def others(folder, but=None):
    files = [File(folder, p.stem[6:]) for p in sorted(Path(folder).glob("board-*.json"))]
    return [f for f in files if f.data["board"] != but and f.data["board"] != "bench"]


def blockers(step, steps, file, bench=None):
    """The steps that must be done first. A gate protects every later step that has power."""
    out = []
    if step["phase"].get("power"):
        for s in steps:
            if s is step:
                break
            if s.get("gate") and file.result(s["id"]) not in OK:
                out.append(s["id"])
    for key, good in (("needs", OK), ("after", (*OK, "OUTSIDE", "TOO CLOSE"))):
        for name in step[key]:
            where = bench if name.startswith("bench:") else file
            if (where.result(name.removeprefix("bench:")) if where else None) not in good:
                out.append(name)
    return out


# ---------------------------------------------------------------- the person


class Terminal:
    second = 1

    def ask(self, step, kind, prompt, timeout=None, beat=None):
        """With a timeout (the panel runs): give up in the end, and call beat() while waiting."""
        print(prompt, end=" ", flush=True)
        end = time.monotonic() + (timeout or 0)
        while timeout and not select.select([sys.stdin], [], [], min(timeout, BEAT_S))[0]:
            beat()
            if time.monotonic() > end:
                raise Quit(f"nobody answered for {IDLE_MINUTES} minutes")
        line = sys.stdin.readline()
        if not line:
            raise Quit("no more input")
        return line.strip()

    def say(self, text):
        print(text, flush=True)

    def load(self, port):
        import devboard

        devboard.load(port, pins_free=True)  # do_load has asked


# ---------------------------------------------------------------- the run


class Run:
    def __init__(self, file, folder, port, person, open_board=None):
        self.file, self.folder, self.port, self.person = file, folder, port, person
        self.steps = load_steps(file.data["role"])
        self.places = places(self.steps, (ROOT / "calclock.kicad_pcb").read_text())
        self.open_board, self.b, self.now, self.settings = open_board, None, [], {}
        self.power = True  # a person has just had the power in hand: a start after power-on may still come
        self.seen, self.last_beat = 0, 0.0  # lines of the board that check() has read; time of our last sign of life

    # ---- questions

    def ask(self, step, kind, prompt):
        while True:
            answer = self.person.ask(step, kind, prompt, IDLE_MINUTES * 60 * self.person.second if self.now else None, self.beat)
            if self.now:
                self.beat()
            if answer.lower() in ("quit", "q"):
                raise Quit("stopped by you")
            if answer:
                return answer
            self.person.say("  An empty line is no answer.")

    def word(self, step, kind, prompt, words):
        while True:
            answer = self.ask(step, kind, f"{prompt} ({' / '.join(words)})").lower()
            answer = {"y": "yes", "n": "no", "s": "skip", "unsure": "not sure", "?": "not sure"}.get(answer, answer)
            if answer in words:
                return answer
            self.person.say(f"  Please type one of: {', '.join(words)}.")

    def number(self, step, kind, prompt, wanted, stops=(), signed=False, skip=True):
        """A value in base units, or None for skip. Never takes a value that cannot be right."""
        low, high = POSSIBLE[wanted.kind]
        impossible = None
        while True:
            text = self.ask(step, kind, prompt)
            if skip and text.lower() in ("skip", "s"):
                return None
            if text.lower() in ("open", "ol") and wanted.kind == "ohm":
                value = math.inf
            else:
                m = re.fullmatch(r"([+-]?\d+(?:\.\d+)?|[+-]?\.\d+)\s*([A-Za-zΩ°µ%]*)", text)
                unit = unit_of(m[2]) if m else None
                if not m or not unit or unit[0] != wanted.kind:
                    self.person.say(f"  Type a number with its unit, for example '{wanted.show(max(min(wanted.high, high), wanted.low) if math.isfinite(min(wanted.high, high)) else wanted.low)}'. Decimal point, no comma.")
                    continue
                value = float(m[1]) * unit[1]
            if value < 0 and not signed and wanted.kind == "V":
                self.person.say("  Minus: red and black lead are swapped. Measure again.")
                continue
            if not low <= value <= high:
                if impossible != value:
                    impossible = value
                    self.person.say(f"  {text} cannot be right here. Look at the range of the meter and measure again.")
                    continue
                self.person.say(f"  {text} again. That counts as STOP.")
                return value
            if any(r.beyond(value) for r in stops):
                self.person.say(f"  !! {text} means STOP. SWITCH OFF FIRST. !!")
                if self.word(step, "confirm", "  Is that what the instrument showed?", ("yes", "no")) == "no":
                    continue
            return value

    # ---- the board

    def connect(self):
        """Open the line, and look whose board it is. Ends when nothing from before is left in the line: every later start is a fault."""
        if self.b and not self.power:
            return
        if not self.port and not self.open_board:
            raise Quit("this step needs the serial line: start again with --port")
        import devboard

        self.dev = devboard
        self.b = self.b or (self.open_board() if self.open_board else devboard.Board(self.port))
        self.settings = {}
        for _ in range(2):  # the answers come in order. The first can still be from before the power went off; then its start comes before the second
            self.command("t0")
        mac = re.search(r"mac=(\S+)", self.b.info()[0][0])[1]
        if self.file.data["mac"] and mac != self.file.data["mac"]:
            self.b.send("t0")
            self.b = None
            raise Quit(f"this is not board {self.file.data['board']}: its module has {self.file.data['mac']}, this one {mac}")
        self.power = False

    def beat(self):
        """The sign of life. If this computer slept in between, the panel is dark, and the answer belongs to nothing."""
        silent = time.time() * self.b.speed - self.last_beat
        self.last_beat = time.time() * self.b.speed
        if silent > WATCH_S:
            raise Quit(f"this computer was silent for {silent:.0f} s, so the board has made the panel dark. That says nothing about the board")
        self.b.send(f"watch {WATCH_S}")

    def watch(self):
        """Before anything lights the panel."""
        self.b.ask(f"watch {WATCH_S}", "Watch on")

    def lines(self, seconds):
        """The lines of the board while the panel runs, with signs of life."""
        end = self.b.now() + seconds
        while (left := end - self.b.now()) > 0:
            yield from self.b.lines(min(left, BEAT_S))
            self.beat()

    def check(self):
        """Did the board go dark or restart since the mode began? Also in lines that nobody waited for."""
        new, self.seen = self.b.log[self.seen :], len(self.b.log)
        for line in new:
            if self.power and "Start after power-on" in line:
                continue
            if "DARK:" in line or "Start after" in line:
                self.now = []
                if "went silent" in line:
                    raise Quit("the board heard nothing from this computer for a while and made the panel dark. That says nothing about the board")
                raise Halt(f"the board went dark by itself: {line}")

    def dark(self):
        """Always safe to call."""
        self.now = []
        if self.b:
            try:
                self.b.send("t0")
                self.b.wait(r"T0\.", 3, never=None)
            except Exception:  # the line may be gone; the person is told to switch off where it matters
                pass

    def command(self, text):
        """Send one command and wait for its result. Returns the firmware's answer. Asks again once if nothing at all came back."""
        try:
            return self.command_once(text)
        except Silent:
            pass
        try:
            answer = self.command_once(text)
        except Silent as e:
            raise self.dev.Failed(str(e)) from None
        for _ in self.b.lines(1):  # the first answer may only be late: it must not look like the answer to the next command
            self.check()
        return answer

    def command_once(self, text):
        if re.match(r"t[1-9]", text):
            self.watch()
        self.seen, self.last_beat = len(self.b.log), time.time() * self.b.speed
        self.b.send(text)
        climbs, heard = re.match(r"t[1256]|t[89].*white", text), False
        for line in self.b.lines(40 if climbs else 4):
            self.check()
            if "Start after" in line:  # allowed only while we connect. What came before it is no answer
                heard = False
                continue
            if "REFUSED" in line:
                raise self.dev.Failed(line)
            if re.search(r"holds level \d+ of" if climbs else r"T\d\.|T\d with radio|Joints |Dark\.|is allowed|refused\.|Tone (of|off)", line):
                return line
            heard |= not self.dev.STATUS.search(line) and not line.lower().startswith((text.split()[0], "watch"))  # neither the echo nor the sign of life
        raise (self.dev.Failed if heard else Silent)(f"no answer to '{text.split()[0]}'")  # the rest can be a password

    def bring(self, step):
        """Bring the firmware to the commands of this step. Nothing is sent if it still runs."""
        self.connect()
        found = {c.split()[0]: c.split()[1] for c in step["send"] if c.split()[0] in ("clock", "refresh", "phase", "drive")}
        wanted = {"clock": "10", "refresh": "200", "phase": self.chosen("phase"), "drive": self.chosen("drive")} | found
        modes = [c for c in step["send"] if c.split()[0] not in found]
        if self.now == [wanted, modes]:
            return self.alive(step)
        self.now = []
        for name, value in wanted.items():
            if self.settings.get(name) != value:
                self.command(f"{name} {value}")
                self.settings[name] = value
        for c in modes:
            self.command(c)
        self.now = [wanted, modes]

    def chosen(self, name):
        """phase and drive: what the owner has set after M6 and M7, otherwise the start values of the plan."""
        path = Path(self.folder) / "chosen.json"
        return str({"phase": "false", "drive": 1, **(json.loads(path.read_text()) if path.exists() else {})}[name]).lower()

    def alive(self, step):
        """Does the mode still run? A restart or a trip shows in the newest line."""
        mode = [c for c in step["send"] if re.match(r"t\d", c) and not c.startswith("t4")]
        line = self.status(1)[-1]
        self.check()
        if mode and line["mode"] != mode[-1][1]:
            self.now = []
            raise Halt(f"the board went dark by itself, or restarted: T{line['mode']}, last start {line['reset']}")

    def status(self, count):
        for _ in self.b.lines(0.05):
            pass
        if not self.now:
            self.seen = len(self.b.log)
        out = []
        for line in self.b.lines(3 * count + 3):
            self.check()
            if m := self.dev.STATUS.search(line):
                out.append({**m.groupdict(), "line": line})
                if len(out) == count:
                    return out
        raise self.dev.Failed("no text from the board")

    def read(self, name, count=5):
        if name == "clk_MHz":
            return self.b.pins()["clk"], "MHz"
        if name == "oe_%":
            return self.b.pins()["oe"], "%"
        lines = self.status(count)
        pick = {"gpio9_mV": (r"gpio9=(-?\d+)mV", "mV"), "amps": (r"cor=(-?[\d.]+)A", "A"), "lux": (r"lux=([\d.]+)", "lx"), "rssi_dBm": (r"wifi=(-\d+)dBm", "dBm")}
        found = [re.search(pick[name][0], x["line"]) for x in lines]
        if None in found:
            raise self.dev.Failed(f"the line has no {name}: {lines[-1]['line']}")
        return statistics.mean(float(m[1]) for m in found), pick[name][1]

    def hold(self, minutes, what):
        """Watch the board for some minutes. Any trip or restart ends the run."""
        for left in range(minutes, 0, -1):
            self.person.say(f"  {what}: {left} min left. Ctrl+C: dark and stop.")
            for _ in self.lines(60 * self.person.second):
                self.check()

    # ---- the automatic steps with their own logic. Each returns (value in base units or None, note, extra)

    def do_cc(self, step):
        a = self.number(step, "cc1", "  Red R1.1, black R1.2:", step["expect"], skip=False)
        b = self.number(step, "cc2", "  Red R2.1, black R2.2:", step["expect"], skip=False)
        if min(a, b) > 0.2:
            raise self.dev_failed(f"both pins have a voltage: {a:.2f} and {b:.2f} V")
        return max(a, b), f"CC{1 if a > b else 2}, other {min(a, b):.2f} V", {}

    def dev_failed(self, text):
        import devboard

        return devboard.Failed(text)

    def do_load(self, step):
        while True:
            port = self.ask(step, "port", "  Port of the computer's USB at J1 (ls /dev/cu.usbmodem*):")
            if port != self.port and (Path(port).exists() or self.open_board):
                break
            self.person.say("  No such port, or it is the serial adapter.")
        while self.word(step, "only", "  Is this clock board the only board on this computer's USB? (On another one our program could switch a relay)", ("yes", "no")) == "no":
            self.person.say("  Unplug the others.")
        try:
            self.person.load(port)
        except (SystemExit, OSError) as e:
            raise self.dev_failed(f"not loaded: {e}") from None
        except Exception as e:
            raise self.dev_failed(f"not loaded: {type(e).__name__} {e}") from None
        return None, "loaded", {}

    def do_serial(self, step):
        line = self.status(1)[0]
        if line["mode"] != "0" or line["state"] != "dark":
            raise self.dev.Failed(f"not dark in T0: {line['line']}")
        return None, f"start after {line['reset']}", {}

    def do_identity(self, step):
        text = self.b.info()[0][0]
        got = dict(re.findall(r"(\w+)=(\S+)", text))
        if [got["flash"], got["psram"], got["u8"]] != step["arg"]:
            raise self.dev.Failed(f"flash {got['flash']}, PSRAM {got['psram']}, identity of U8 {got['u8']}, instead of {', '.join(step['arg'])}")
        for f in others(self.folder, self.file.data["board"]):
            if f.data["mac"] == got["mac"]:
                raise self.dev.Failed(f"this module is already board {f.data['board']}")
        self.command(f"board {self.file.data['board']}")
        if f"board={self.file.data['board']} " not in self.b.info()[0][0]:
            raise self.dev.Failed("the board number was not stored")
        self.file.data["mac"] = got["mac"]
        return None, f"MAC {got['mac']}, firmware {got['version']}, {got['flash']} flash, {got['psram']} PSRAM, U8 {got['u8']}", {}

    def do_joints(self, step):
        self.command("t0")
        line = self.command("joints")
        if "Joints good" not in line:
            raise self.dev_failed(line)
        return None, line, {}

    def do_quiet(self, step):
        self.command("t0")
        p = self.b.pins()
        if p["oe"] or p["clk"]:
            raise self.dev.Failed(f"OE low {p['oe']} % of the time, clock {p['clk']} MHz")
        return None, "OE high, clock still", {}

    def do_limits(self, step):
        self.command("forbid")
        self.b.ask("t2 1.1", "REFUSED")
        self.b.ask("t3", "REFUSED")
        self.command("allow")
        self.b.ask("t2 2.2", "REFUSED")
        self.command("forbid")
        return None, "4 refused", {}

    def do_sensor_guard(self, step):
        self.watch()
        self.b.send("t2 0.5")
        m = self.b.wait(r"DARK: GPIO9 does not rise.*level (\d+)", 10, never="holds|Start after")
        return None, f"dark at level {m[1]}", {}

    def do_restart(self, step):
        what, reason = step["arg"]
        self.command("t1")
        self.b.ask(f"test {what}", "must go dark")
        self.b.started()
        m, text = self.b.info()
        self.settings = {}
        if m["reset"] != reason or "Dark, mode T0" not in text:
            raise self.dev.Failed(f"start after {m['reset']}: {text}")
        if m["oe"] not in ("held", "pin-reset"):
            raise self.dev.Failed(f"OE through the restart: {m['oe']}")
        return None, f"start after {reason}, OE {m['oe']}", {}

    def do_button(self, step):
        self.command("t0")
        self.b.ask("watch 0", "Watch off")  # we only listen here, and T1 is black
        self.person.say("  Press it now.")
        for line in self.b.lines(60):
            if (m := self.dev.STATUS.search(line)) and m["mode"] == "1":
                self.command("t0")
                return None, "steps to T1", {}
        raise self.dev.Failed("no press seen in 60 s")

    def do_calibrate(self, step):
        r = self.file.data["results"]
        i1, i2, g1, g2 = r["amps_1"]["value"], r["amps_4"]["value"], r["amps_1"]["kept"], r["amps_4"]["kept"]
        scale = 500 * (i2 - i1) / (g2 - g1)
        offset = g1 - 500 * i1 / scale
        self.command(f"cal scale {scale:.4f}")
        self.command(f"cal offset {offset:.1f}")
        error = abs(self.read("amps")[0] - i2)
        return error, f"scale {scale:.4f}, offset {offset:.1f} mV", {}

    def do_radio_shift(self, step):
        self.command("t0")
        quiet = self.read("amps")[0]
        self.command("t4")
        sending = self.read("amps", 10)[0]
        self.command("t0")
        return abs(sending - quiet), f"{quiet:.3f} A, with radio {sending:.3f} A", {}

    def do_hot_shift(self, step):
        r = self.file.data["results"]["hot_amps"]
        return abs(r["kept"] - r["value"]), "", {}

    def do_delay_diff(self, step):
        r = self.file.data["results"]
        return abs(r["delay_U5"]["value"] - r["delay_U4"]["value"]), "", {}

    def do_share(self, step):
        return self.read("oe_%")[0], "", {}

    def do_peak(self, step):
        amps, share = self.read("amps")[0], self.read("oe_%")[0]
        if share < 1:
            raise self.dev.Failed("OE is never low")
        return 100 * amps / share, f"{amps:.2f} A at {share:.0f} %", {}

    def do_cable(self, step):
        amps = self.read("amps")[0]
        return math.sqrt(amps * self.do_peak(step)[0]), "", {}

    def do_self_light(self, step):
        got = []
        for mode in ("t8", "t8 led", "allow", "t8 white", "t8 white led"):
            self.now = [{}, [mode]]
            self.command(mode)
            if mode != "allow":
                got.append(self.read("lux")[0])
        self.dark()
        return max(got) - min(got), "", {}

    def do_wifi(self, step):
        """Name and password go to the board only: never into our files."""
        if step["arg"] == ["clear"]:
            self.command("wifi clear")
            return None, "erased", {}
        name, password = self.ask(step, "wifi", "  Name of the access point:"), self.ask(step, "password", "  Its password:")
        channel = self.word(step, "channel", "  Its channel", [str(n) for n in range(1, 12)])
        self.command(f"wifi name {name}")
        self.command(f"wifi pass {password}")
        return None, f"channel {channel}", {"kept": channel}

    def do_directions(self, step):
        results, clock = self.file.data["results"], step["arg"] == ["clock"]
        eight, points = [], {results["m12_bare"]["ap"]} if clock else set()
        channel = results["m12_wifi"]["kept"]
        self.command(f"t9 {channel}" + " white" * clock)
        for angle in range(0, 360, 45):
            self.word(step, "turn", f"  Direction {angle} at the access point, hands and body away?", ("ok",))
            for _ in self.b.lines(0.05):  # what came while it was turned
                pass
            got = []
            for line in self.lines(READINGS + 40):
                self.check()
                if m := re.search(r" T9 .*wifi=(-\d+)dBm ap=(\S+)", line):
                    got.append(float(m[1]))
                    points.add(m[2])
                if len(got) == READINGS + 3:
                    break
            else:
                raise self.dev.Failed(f"only {len(got)} readings: name, password, channel?")
            if len(points) > 1 or not min(points).startswith(f"{channel}/"):
                raise self.dev.Failed(f"not one access point on channel {channel}: {', '.join(sorted(points))}")
            eight.append(round(statistics.mean(got[3:]), 1))  # the first ones still remember the last direction
            self.person.say(f"  {eight[-1]} dBm")
        self.dark()
        return statistics.mean(eight), "0 to 315 degrees: " + ", ".join(f"{v:.0f}" for v in eight), {"kept": eight, "ap": min(points)}

    def do_blind(self, step):
        """M8: can a person tell 200 from 500 pictures per second? The program is the second person. Returns the right answers of 10."""
        def show(rate):
            self.command(f"refresh {rate}")
            self.command("t2 1.0")

        self.settings = {}  # what we leave behind is not the start value
        for rate in ("200", "500"):
            show(rate)
            self.word(step, "shown", f"  This is {rate}. Look at it, and past it", ("ok",))
        order, right = ["200", "500"] * 5, 0
        random.shuffle(order)
        for n, rate in enumerate(order, 1):
            show(rate)
            right += self.word(step, "which", f"  {n} of 10: which one is it?", ("200", "500")) == rate
        self.dark()
        return right, "", {}

    def do_night(self, step):
        """M8: the smallest light. The panel's current without light is part of the reading, so T1 comes first."""
        self.command("t1")
        amps = max(0.1, self.read("amps")[0] + 0.1)
        level = int(re.search(r"level (\d+)", self.command(f"t2 {amps:.2f}"))[1])
        self.hold(10, "Let your eyes get used to the dark")
        for text in ("Dark enough for a bedroom at night?", "All pixels equally bright?"):
            if self.word(step, "night", f"  {text}", ("yes", "no")) == "no":
                raise self.dev.Failed(f"level {level}: {text} No")
        self.dark()
        return level, f"at {amps:.2f} A", {}

    def do_signal(self, step):
        bare, clock = (self.file.data["results"][n]["kept"] for n in ("m12_bare", "m12_clock"))
        part = {"all": range(8), "front": (7, 0, 1), "back": (3, 4, 5)}[step["arg"][0]]
        return statistics.mean(clock[i] - bare[i] for i in part), "", {}

    def do_heat_line(self, step):
        now = {n: at_0 + slope * float(step["arg"][0]) for n, (at_0, slope) in self.line().items()}
        wrong = self.beyond(step, now)
        return len(wrong), ", ".join(f"{n} {v:.0f}" for n, v in now.items()) + " C" + (f"; outside: {', '.join(wrong)}" if wrong else ""), {"kept": now}

    def line(self):
        """M4: a straight line through the rises above the room at 0.5 and 1.0 A, for a room of 25 C: {point: (C at 0 A, C per A)}."""
        low, high = (self.file.data["results"][f"heat_closed_{a}"]["rounds"][-1] for a in ("0.5", "1.0"))
        rise = {n: (low[n] - low["room"], high[n] - high["room"]) for n in low if n != "room"}
        return {n: (25 + 2 * a - b, 2 * (b - a)) for n, (a, b) in rise.items()}

    def do_heat_cap(self, step):
        """The current at which each limit comes. With a load on J6, the air beside F1 may only reach 57 C."""
        line = self.line()
        amps = lambda n, limit: (limit - line[n][0]) / line[n][1] if line[n][1] > 0 else math.inf  # noqa: E731
        all_ = {n: amps(n, float(v)) for n, v in (t.split() for t in step["limits"])}
        first = min(all_, key=all_.get)
        return min(all_[first], 10), f"first: {first}; with a load on J6 (57 C beside F1): {min(all_[first], amps('airF1', 57)):.1f} A", {}

    def do_u2_closed(self, step):
        r = self.file.data["results"]
        return r["heat_line_2.1"]["kept"]["U2"] + r["table_U2_3V3"]["value"] - r["table_U2_none"]["value"], "", {}

    # ---- M13 and M14: the buzzer and the motion sensor

    def sounds(self):
        """What the chip counts on GPIO2 itself: (kHz, % of the time high)."""
        p = self.b.pins()
        if p["beep"] is None:
            raise self.dev_failed("this firmware knows no buzzer: load the one of this folder")
        return p["beep"], p["high"]

    def play(self, hz, seconds):
        """One tone, to its end."""
        self.command(f"tone {hz} {seconds}")
        self.b.wait("Tone ended", float(seconds) + 5)

    def still_sounds(self):
        if self.sounds() == (0, 0):  # a slow person
            raise self.dev_failed("the tone had ended before your answer. Read the instrument while it sounds")

    def do_tone_ends(self, step):
        hz, seconds = step["arg"]
        if self.sounds() != (0, 0):
            raise Halt("GPIO2 is not low although no tone was asked for: the coil gets hot")
        self.command(f"tone {hz} {seconds}")
        beep, high = self.sounds()
        for _ in self.b.lines(float(seconds) + 0.5):
            pass
        if (after := self.sounds()) != (0, 0):
            raise Halt(f"the tone does not end: {after[0]:.2f} kHz, {after[1]:.0f} % high after {seconds} s. The coil gets hot")
        if not 40 <= high <= 60:
            raise self.dev_failed(f"GPIO2 is high for {high:.0f} % of the time, not for half of it")
        return beep * 1000, f"{high:.0f} % high, then silent", {}

    def do_tone_current(self, step):
        self.command("tone off")  # the one of an earlier step
        silent = self.number(step, "silent", "  The meter in the + lead now, in silence:", Range("0 to 1 A"), skip=False)
        self.command("tone " + " ".join(step["arg"]))
        loud = self.number(step, "sounding", f"  The meter while it sounds (for {step['arg'][1]} s):", Range("0 to 1 A"), skip=False)
        self.still_sounds()
        self.command("tone off")
        return loud - silent, f"{silent * 1000:.0f} mA, with the tone {loud * 1000:.0f} mA", {}

    def do_pitch(self, step):
        while True:
            for hz in step["arg"]:
                self.person.say(f"  {hz} Hz")
                self.play(hz, 2)
            answer = self.word(step, "pitch", "  Which was the loudest?", (*step["arg"], "again", "not sure"))
            if answer != "again":
                return None, answer + (" Hz" if answer.isdigit() else ""), {}

    def do_quieter(self, step):
        """M13: how much quieter is the closed clock than the open board? The larger one of its places. Same phone, same distance."""
        first, got = self.file.data["results"][step["arg"][0]]["value"], {}
        for place in step["arg"][1:]:
            self.word(step, "placed", f"  Closed clock on {place}, the phone 1 m in front, as with the open board. The tone comes after your answer.", ("ok",))
            self.b.ask("tone 2700 60", "Tone of")
            got[place] = first - self.number(step, "loud", "  Loudness:", Range("30 to 110 dB"), skip=False)
        self.b.ask("tone off", "Tone off")
        return max(got.values()), "quieter by " + ", ".join(f"{v:g} dB on {place}" for place, v in got.items()), {}

    def do_long_tone(self, step):
        limit = float(step["limits"][0].split()[1])
        cold = self.number(step, "bz_before", "  Thermocouple on BZ1 now, in silence:", Range("5 to 150 C"), skip=False)
        hz, seconds = step["arg"]
        half = int(seconds) // 120  # minutes
        for part in (1, 2):
            self.b.ask(f"tone {hz} {seconds}", "Tone of")  # again: it must still sound at the last reading, after two waits and a slow answer
            self.hold(half, f"{hz} Hz")
            hot = self.number(step, "bz_after", f"  BZ1 after {part * half} minutes:", Range("5 to 150 C"), skip=False)
            if hot >= limit:
                self.dark()  # silent too
                return hot - cold, f"STOPPED at {hot:.0f} C after {part * half} minutes", {"result": "OUTSIDE"}
        self.b.ask("tone off", "Tone off")
        return hot - cold, f"{cold:.0f} C, then {hot:.0f} C", {}

    def motion(self):
        """(X, Y and Z in g; the axis that points up; taps; pulses that came with a tone)"""
        line = self.status(2)[-1]["line"]
        m = re.search(r" g=(-?[\d.]+)/(-?[\d.]+)/(-?[\d.]+) up=(\S+) taps=(\d+)\+(\d+)", line)
        if not m:
            raise self.dev_failed(f"U9 gives no reading: {line}")
        return [float(m[i]) for i in (1, 2, 3)], m[4], int(m[5]), int(m[6])

    def do_u9(self, step):
        got = self.b.info()[0]["u9"]
        if got == "none":
            raise self.dev_failed("U9 does not answer at 0x19")
        if got != step["arg"][0]:
            raise self.dev_failed(f"U9 has the wrong identity: {got} instead of {step['arg'][0]}. Wrong part, or a bad joint")
        return None, f"identity {got}", {}

    def do_position(self, step):
        g, up, _, _ = self.motion()
        most, *rest = sorted((abs(v) for v in g), reverse=True)
        shown = "/".join(f"{v:.2f}" for v in g)
        if not all(Range(step["others"]).has(v) for v in rest):
            raise self.dev_failed(f"not straight, or not still: X/Y/Z {shown} g. The two others must be {step['others']}")
        for name in step["arg"]:
            old = self.file.data["results"].get(name, {}).get("kept")
            if name != step["id"] and old and old[1] == up[1]:
                raise self.dev_failed(f"{up} is up, on the same axis as in {name}: turn the board")
        return most, f"{up} is up, X/Y/Z {shown} g", {"kept": up}

    def do_taps(self, step):
        before = self.motion()[2]
        self.word(step, "tapped", f"  NOW {step['arg'][0]} taps, about one per second: top, both sides, back. Done?", ("ok",))
        return self.motion()[2] - before, "", {}

    def do_tap_tone(self, step):
        count, hz, seconds = step["arg"]
        _, _, taps, during = self.motion()
        for _ in range(int(count)):
            self.play(hz, seconds)
        _, _, taps_, during_ = self.motion()
        return taps_ - taps, f"MOTION_INT fired {during_ - during} times with {count} tones", {"kept": during_ - during}

    def do_false_taps(self, step):
        before = self.motion()[2]
        self.hold(int(step["arg"][0]), "Counting false taps")
        return self.motion()[2] - before, "", {}

    # ---- one step

    def where(self, step, name):
        x, y = self.places[name]
        print_ = f"printed '{step['print'][name]}', " if name in step["print"] else ""
        return f"{name} ({print_}{x} mm from the left, {y} mm from the top)"

    def still_flows(self, step):
        """M2: a meter that is taken out of the + lead stops the current, and then no other reading means anything."""
        if "flows" not in step:
            return
        was, now = self.file.data["results"][step["flows"]]["kept"], self.read("gpio9_mV")[0]
        if abs(now - was) > 0.2 * was:
            self.b, self.power = None, True  # the next words let somebody switch the power
            raise self.dev_failed(f"the current through J2 has changed: GPIO9 shows {now:.0f} mV, before {was:.0f}. {step['one_meter']}")

    def run_step(self, step, first_of_phase, last=""):
        """`last`: what was prepared last in this part, if it had begun before a break."""
        say, phase = self.person.say, step["phase"]
        if self.now and (first_of_phase or step.get("ready")):
            self.dark()  # somebody is about to touch it
        if first_of_phase:
            say(f"\n==== {phase['title']} ====")
            say(f"You go on in the middle of this part. This is how it BEGAN, do not do it again: {phase['setup']}\nFollow only what was prepared last: {last}" if last else phase["setup"])
            if self.word(step, "setup", "Ready?", ("ok", "quit")) == "ok":
                self.b, self.power = None, True  # cables may have moved: open it again and look whose board it is
        ids = [s["id"] for s in self.steps]
        say(f"\n[{ids.index(step['id']) + 1} of {len(ids)}] {step['id']}")
        if step.get("ready"):
            if step.get("show"):
                say(f"  Places: {'; '.join(self.where(step, n) for n in step['show'])}")
            say(f"  {step['ready']}")
            if self.word(step, "ready", "  Done?", ("ok", "skip")) == "skip":
                return self.file.put(step, "SKIPPED")
            self.b, self.power = None, True
        if step["how"] == "note":
            answer = self.ask(step, "note", f"  {step['ask']}:")
            return self.file.put(step, "SKIPPED" if answer.lower() in ("skip", "s") else "PASS", note=answer)
        if step["how"] == "do":
            return self.file.put(step, "PASS", note="done")
        if step.get("at") and step["how"] != "auto":
            say(f"  {'Red / tip' if step.get('gnd') else 'At'}: {self.where(step, step['at'])}" + (f"   Black / ground: {self.where(step, step['gnd'])}" if step.get("gnd") else ""))
        if step["expect"]:
            say(f"  Expected: {step['expect'].text}" + (f" (+/-{step['tolerance']} for the supply)" if "tolerance" in step else "") + (f". STOP: {', '.join(r.text for r in step['stop'])}" if step["stop"] else ""))
        tries = 0
        while True:
            tries += 1
            try:
                if step["send"]:
                    self.bring(step)
                elif step["how"] == "auto" and step.get("do") not in ("cc", "load", "hot_shift", "delay_diff", "signal", "heat_line", "heat_cap", "u2_closed", "chip_room", "heat_chip"):
                    self.connect()
                if step.get("wait") and tries == 1:
                    self.hold(step["wait"], f"{'; '.join(step['send'])} runs")
                done = self.measure(step)
                if self.now:
                    try:
                        self.alive(step)
                    except Quit:  # dark since when? The answer does not count
                        self.file.forget(step["id"])
                        raise
                return done
            except Halt as e:
                self.file.put(step, "STOP", note=str(e))
                return None
            except Exception as e:
                if type(e).__name__ != "Failed":
                    raise
                say(f"  Not good: {e}")
                self.power = self.power or not self.now  # nothing was running: whoever looks at the cables may switch the power
                self.now, self.settings = [], {}
                answer = self.word(step, "again", "  'again' after you looked at the cables, 'no' if the board fails here", ("again", "no", "skip"))
                if answer == "skip":
                    return self.file.put(step, "SKIPPED")
                if answer == "no":
                    return self.file.put(step, "STOP" if step.get("gate") else "OUTSIDE", note=str(e), tries=tries)

    def measure(self, step):
        put, how, extra, note = self.file.put, step["how"], {}, ""
        if how == "look":
            answer = self.word(step, "look", f"  {step['ask']}", ("yes", "no", "not sure", "skip") if step.get("unsure") else ("yes", "no", "skip"))
            return put(step, {"yes": "PASS", "skip": "SKIPPED", "not sure": "UNSURE", "no": "STOP" if step.get("gate") else "OUTSIDE"}[answer])
        if how == "heat":
            return self.heat(step)
        if how == "auto":
            self.person.say(f"  {step['ask']} ...")
            if "do" in step:
                self.now = self.now if step["send"] else []
                value, note, extra = getattr(self, f"do_{step['do']}")(step)
            else:
                value, unit = self.read(step["read"])
                value *= unit_of(unit)[1]
            if value is None:
                self.person.say(f"  PASS {note}")
                return put(step, "PASS", note=note, **extra)
        else:
            value = self.number(step, "value", f"  {step['ask']}:", step["expect"], step["stop"], step.get("signed"))
            if value is None:
                return put(step, "SKIPPED")
            if step.get("known") and not step["expect"].has(value):
                raise self.dev_failed(f"{step['expect'].show(value)} at a known point. {step['bad']}")
            self.still_flows(step)
            if any(int(c.split()[2]) > 1 for c in step["send"] if c.startswith("tone")):  # one of 1 s leaves a picture on the scope
                self.still_sounds()
            if "keep" in step:
                extra["kept"] = self.read(step["keep"])[0]
        result = extra.pop("result", None) or self.judge(step, value)
        self.person.say(f"  {result} {step['expect'].show(value)} {note}")
        put(step, result, value if math.isfinite(value) else "open", note, **extra)

    def judge(self, step, value):
        low, high = POSSIBLE[step["expect"].kind]
        low = min(low, -high) if step.get("signed") else low
        if any(r.beyond(value) for r in step["stop"]) or not low <= value <= high:
            return "STOP"
        if step.get("half"):
            rest = [v for f in others(self.folder, self.file.data["board"]) if isinstance(v := f.data["results"].get(step["id"], {}).get("value"), float)]
            if rest and value < statistics.median(rest) / 2:
                return "STOP"
        if step.get("close") and step["close"].has(value):
            return "TOO CLOSE"
        return "PASS" if step["expect"].has(value, step.get("tolerance", 0)) else "OUTSIDE"

    def chip(self, count, since=0):
        """Mean of the chip's own temperature in the last `count` lines after line `since` of the log, as it is printed."""
        found = [float(m[1]) for line in self.b.log[since:] if (m := re.search(r" chip=(-?[\d.]+)C", line))][-count:]
        if not found:
            raise self.dev_failed("the lines have no chip=")
        return statistics.mean(found)

    def do_chip_room(self, step):
        """What to add to each chip= of this board. Only a board that is as cold as the room can tell."""
        self.b, self.power, wanted = None, True, Range(step["room"])
        room = self.number(step, "room", "  The thermometer beside the board, still without power:", wanted, skip=False)
        if not wanted.has(room):
            raise self.dev_failed(f"the room must have {wanted.text}")
        self.word(step, "power", f"  NOW, and be quick: {step['on']}", ("ok",))
        self.connect()
        for _ in self.b.lines(2):  # the rest of its start text
            pass
        first = len(self.b.log)
        age = int(self.status(10)[-1]["line"].split("t=")[1].split()[0])
        if age > QUICK_S:
            raise self.dev_failed(f"the board has had power for {age} s and is warm already. {step['bad']}")
        shown = self.chip(10, first)
        return room + float(step["arg"][0]) - shown, f"room {room:.1f}, chip= {shown:.1f} C", {}

    def do_heat_chip(self, step):
        """Panel's back minus corrected chip= at a settled point; with two points, the difference between them."""
        r, out, said = self.file.data["results"], [], []
        for name in step["arg"]:
            back, chip = r[name]["rounds"][-1]["back"], r[name]["chip"][-1] + r["chip_room"]["value"]
            out.append(back - chip)
            said.append(f"back {back:.0f}, chip {chip:.0f} C")
        return out[0] - sum(out[1:]), "; ".join(said), {}

    def heat(self, step):
        limits = {n: float(v) for n, v in (t.split() for t in step["limits"])}
        names = {"room": "the room", "air": "air 10 mm behind the board", "airF1": "air beside F1", "back": "panel's back", "U2": "U2, tab", "U3": "U3, can", "F1": "F1.2", "J1": "J1, shell"}
        self.person.say(f"  Expected: {', '.join(step['points'])} C. STOP at: {', '.join(step['limits'])} C.")
        last, rounds, chip = None, [], []  # chip: what the chip says of itself at each reading, not corrected
        while True:
            begin = len(self.b.log)
            self.hold(10, step["ask"])
            chip.append(self.chip(60, begin))
            now, limit = {}, None
            for n, text in names.items():
                now[n] = self.number(step, f"point:{n}", f"  {text}:", Range("5 to 150 C"), skip=False)
                if now[n] >= limits.get(n, math.inf) and not limit:
                    limit = f"{text} {now[n]:.0f} C after {10 * len(rounds) + 10} min"
                    self.dark()
                    self.person.say(f"  Limit at {text}. The panel is dark now. {step['bad']} Read the others quickly.")
            rounds.append(now)
            if limit:
                return self.file.put(step, step["at_limit"], note=f"stopped by a limit: {limit}. " + ", ".join(f"{n} {v:.0f}" for n, v in now.items()) + f", chip= {chip[-1]:.0f}", rounds=rounds, chip=chip)
            self.alive(step)
            if last and all(abs(now[n] - last[n]) <= 1 for n in now):
                break
            last = now
        wrong = self.beyond(step, now)
        note = ", ".join(f"{n} {v:.0f}" for n, v in now.items()) + f", chip= {chip[-1]:.0f} C after {10 * len(rounds)} min" + (f"; outside: {', '.join(wrong)}" if wrong else "")
        self.file.put(step, "OUTSIDE" if wrong else "PASS", note=note, rounds=rounds, chip=chip)

    def beyond(self, step, now):
        """The points outside their range."""
        ranges = [text.split(" ", 1) for text in step["points"] if " to " in text]
        return [f"{n} {now[n]:.0f}" for n, r in ranges if not Range(r + " C").has(now[n])]

    # ---- the whole run

    def go(self):
        say, bench = self.person.say, File(self.folder, "bench")
        say(f"Places and values are those of version {(ROOT / 'VERSION').read_text().strip()}. The board must show the same version, otherwise use the files of its release.")
        say("Places count from the left and the top edge of the board, not of the antenna, with the parts toward you. renders/ibom.html shows every pad.")
        phase = None
        try:
            for step in self.steps:
                had = self.file.result(step["id"])
                if had == "STOP":
                    if step.get("gate"):
                        return say(f"\nSTOPPED at {step['id']}: {step.get('bad', '')}\nAfter the repair: --redo {step['id']}")
                    continue
                if had or blockers(step, self.steps, self.file, bench):
                    continue
                ready = [s["ready"] for s in self.steps[: self.steps.index(step)] if s["phase"] is step["phase"] and s.get("ready")]
                self.run_step(step, phase is not step["phase"], ready[-1] if ready else "")
                phase = step["phase"]
                got = self.file.data["results"][step["id"]]
                if got["result"] == "STOP":
                    self.dark()
                    return say(f"\n!! STOP at {step['id']}. SWITCH OFF and unplug everything. {got['note']}\n   {step.get('bad', '')}\n   After the repair: --redo {step['id']}")
                if got["result"] == "OUTSIDE":
                    say(f"  Outside the expected range. {step.get('bad', '')}")
                if got["result"] == "TOO CLOSE":
                    say(f"  Too close to call ({step['close'].text}): this reading decides nothing. {step.get('bad', '')}")
                if got["result"] in ("OUTSIDE", "SKIPPED") and step.get("gate"):
                    say(f"  {step['id']} protects later steps: all steps with power stay blocked. --redo {step['id']}" + (f", or the owner: --accept {step['id']} --why '...'" if got["result"] == "OUTSIDE" else ""))
            waiting = [s["id"] for s in self.steps if not self.file.result(s["id"])]
            say("\nBlocked, not done: " + ", ".join(waiting) if waiting else "\nAll steps are done.")
        except (Quit, KeyboardInterrupt) as e:
            say(f"\nStopped: {e or 'Ctrl+C'}. The answers so far are stored.")
        finally:
            lit = bool(self.now)
            self.dark()
            if lit:
                say("The panel is set to dark (T0).")


# ---------------------------------------------------------------- reports


def verdict(steps, file):
    """The first line of the report. Only the word GOOD means that everything was done."""
    r = {s["id"]: file.result(s["id"]) for s in steps}
    for s in steps:  # a supply that is too weak says nothing against the board, unless the board went dark by itself
        if s.get("about") == "supply" and r[s["id"]] == "STOP" and file.data["results"][s["id"]]["value"] is not None:
            r[s["id"]] = "OUTSIDE"
    stop = [n for n, v in r.items() if v == "STOP"]
    if stop:
        return "BAD", f"stopped at {', '.join(stop)}. Do not use this board before the repair."
    hot = {n for n, v in r.items() if v in ("LIMIT", "NOT NEEDED")}  # a result: the steps that need it are not needed
    for s in steps:
        if r[s["id"]] is None and hot & set(s["needs"]):
            r[s["id"]] = "NOT NEEDED"
            hot.add(s["id"])
    open_ = [n for n, v in r.items() if v in (None, "SKIPPED")]
    outside = [n for n, v in r.items() if v in ("OUTSIDE", "TOO CLOSE", "ACCEPTED")]
    unsure = [n for n, v in r.items() if v == "UNSURE"]
    outside += unsure
    if open_:
        return "NOT FINISHED", f"{len(open_)} of {len(r)} steps are not done" + (f", {len(outside)} outside the expected range" if outside else "") + "."
    if outside:
        return "WORKS, WITH QUESTIONS", f"all {len(r)} steps done, {len(outside)} outside the expected range" + (f" or not sure: {', '.join(unsure)}" if unsure else "") + "."
    return "GOOD", f"all {len(r)} steps passed" + (f", except that heat stopped {', '.join(n for n, v in r.items() if v == 'LIMIT')}: that decides about the case, not about the board." if "LIMIT" in r.values() else ".")


def show(step, got):
    if got["value"] == "open":
        return "open"
    return step["expect"].show(got["value"]) if isinstance(got["value"], (int, float)) and step["expect"] else got["note"] or got["result"].lower()


def report(file, bench=None):
    steps, res, d = load_steps(file.data["role"]), file.data["results"], file.data
    word, why = verdict(steps, file)
    out = [f"# Board {d['board']}: {word}", "", f"{why[0].upper()}{why[1:]} Module {d['mac'] or 'not read'}, role {d['role']}, {max((r['time'] for r in res.values()), default='no date')[:10]}.", ""]
    for title, kinds in (("Failed", ("STOP",)), ("Outside the expected range", ("OUTSIDE",)), ("Too close to call: this reading decides nothing", ("TOO CLOSE",)), ("Accepted by the owner", ("ACCEPTED",)), ("Not sure: look again", ("UNSURE",)), ("Stopped by a temperature limit: a result, not a fault", ("LIMIT",))):
        rows = [s for s in steps if file.result(s["id"]) in kinds]
        if rows:
            out += [f"**{title}**", ""]
            for s in rows:
                g = res[s["id"]]
                note = f" ({g['note']})" if g["note"] and g["note"] != show(s, g) else ""
                out.append(f"- `{s['id']}`: {show(s, g)}{note}, expected {s['expect'].text if s['expect'] else ', '.join(s.get('points', ['yes']))}. {s.get('bad', '')}")
            out.append("")
    skipped = [s["id"] for s in steps if file.result(s["id"]) == "SKIPPED"]
    if skipped:
        out += [f"**Skipped:** {', '.join(skipped)}", ""]
    left = {s["id"]: blockers(s, steps, file, bench) for s in steps if file.result(s["id"]) is None}
    if left:
        why = sorted({b for v in left.values() for b in v})
        parts = [s["phase"]["title"] for s in steps if s["id"] in left]
        names = ", ".join(left) if len(left) <= 12 else "; ".join(f"{p} ({parts.count(p)})" for p in dict.fromkeys(parts))
        out += [f"**Not done ({len(left)}):** " + names + (f". Blocked by {', '.join(w for w in why if w not in left)}" if any(w not in left for w in why) else ""), ""]
    rows = []
    for s in steps:
        g = res.get(s["id"])
        if g and s["how"] not in ("look", "do") and g["result"] not in ("SKIPPED", "NOT NEEDED", "LIMIT") and not s["id"].startswith("ohm_J4.") and not (s.get("quiet") and g["result"] == "PASS"):
            rows.append((s["id"], show(s, g) + ("" if g["result"] == "PASS" else f" **{g['result']}**"), s["expect"].text if s["expect"] else ""))
    pins = [(res[s["id"]]["value"], s) for s in steps if s["id"].startswith("ohm_J4.") and s["id"] in res and res[s["id"]]["value"] is not None]
    if pins:
        value, s = min(pins, key=lambda p: math.inf if p[0] == "open" else p[0])
        rows.insert(0, (f"lowest of {len(pins)}: {s['id']}", show(s, res[s["id"]]), s["expect"].text))
    wide = [r for r in rows if len(r[1]) > 40]
    rows = [r for r in rows if len(r[1]) <= 40]
    cells = [f"{a} | {b}" + (f" ({c})" if c else "") for a, b, c in rows]
    high = (len(cells) + 2) // 3  # three pairs side by side, to stay on one page
    out += ["| Value | Measured (expected) | Value | Measured (expected) | Value | Measured (expected) |", "|---|---|---|---|---|---|"]
    out += ["| " + " | ".join(cells[k] if (k := i + j * high) < len(cells) else " | " for j in range(3)) + " |" for i in range(high)]
    out += [""] + [f"- `{a}`: {b}" + (f" (expected {c})" if c else "") for a, b, c in wide]
    looks = [s for s in steps if s["how"] == "look" and s["id"] in res]
    out += ["", f"Looks: {sum(file.result(s['id']) in OK for s in looks)} of {len(looks)} yes."]
    return "\n".join(out) + "\n"


SPREAD = {"V": 0.02, "A": 0.05, "ohm": 0.1, "C": 3, "s": 3e-9, "Hz": 1e5, "lx": 1, "%": 3, "g": 0.05, "F": 1e-4, "dBm": 5, "dB": 2, "": 1}  # less than this is the instrument


def differs(step, values):
    """Do the boards differ, although all may pass? Over a quarter of the expected range, or over 25 % where the range has one end."""
    numbers = [math.inf if v == "open" else v for v in values]
    low, high, r = min(numbers), max(numbers), step["expect"]
    if "differ" in step:  # a fixed step, as far as the boards may be apart
        return high - low >= step["differ"] - 1e-9
    if math.isinf(high):
        return not math.isinf(low)
    limit = (r.high - r.low) / 4 if math.isfinite(r.high - r.low) else abs(statistics.median(numbers)) / 4
    noise = {"mV": 0.002, "kHz": 20}.get(r.unit, SPREAD[r.kind])  # a step in mV is measured in mV; the tone in kHz
    return high - low > max(limit, noise)


def waiting(step):
    """Hours. `hours` includes the `wait` of its step."""
    return step.get("hours") or step.get("wait", 0) / 60


def listing(steps):
    names = {"auto": "automatic", "do": "action", "heat": "thermometer", "note": "write down"}
    out, phase = [], None
    for s in steps:
        if s["phase"] is not phase:
            phase = s["phase"]
            out.append(f"\n{phase['title']}")
        out.append(f"  {'P' if s.get('gate') else ' '} {s['id']:20} {names.get(s['how'], s['how']):12} {s['expect'].text if s['expect'] else 'yes' if s['how'] == 'look' else ''}")
    out.append(f"\n{len(steps)} steps, {sum(s['how'] == 'auto' for s in steps)} automatic. A person's time, estimated: {sum(s['min'] for s in steps):.0f} minutes, and {sum(map(waiting, steps)):.1f} hours of waiting.")
    return "\n".join([*out, "P = protects: every later step with power waits for it."])


def compare(folder):
    files = others(folder)
    if len(files) < 2:
        return "Nothing to compare: fewer than two boards.\n"
    steps = load_steps(None)
    names = [f.data["board"] for f in files]
    out = [f"# {len(files)} boards side by side", "", "| | " + " | ".join(f"Board {n}" for n in names) + " |", "|---|" + "---|" * len(files)]
    out.append("| Verdict | " + " | ".join(verdict(load_steps(f.data["role"]), f)[0] for f in files) + " |")
    for title, want in (("Values that differ between the boards", True), ("All other values", False)):
        rows = []
        for s in steps:
            got = [f.data["results"].get(s["id"]) for f in files]
            values = [g["value"] for g in got if g and g["value"] is not None]
            if s["expect"] and len(values) > 1 and differs(s, values) == want:
                rows.append(f"| {s['id']} ({s['expect'].text}) | " + " | ".join((show(s, g) + ("" if g["result"] == "PASS" else " **" + g["result"] + "**")) if g and g["value"] is not None else "-" for g in got) + " |")
        out += ["", f"## {title}: {len(rows) or 'none'}", ""] + (["| Step | " + " | ".join(f"{n}" for n in names) + " |", "|---|" + "---|" * len(files)] + rows if rows else [])
    said = []
    for s in steps:
        got = [f.result(s["id"]) for f in files]
        if not s["expect"] and "PASS" in got and any(g in ("STOP", "OUTSIDE", "ACCEPTED", "UNSURE") for g in got):
            said.append(f"- `{s['id']}`: " + ", ".join(f"board {n} {g.lower()}" for n, g in zip(names, got) if g))
    return "\n".join(out + (["", "## Checks that differ", ""] + said if said else [])) + "\n"


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--board", help="the number that the fab printed on it, or 'bench'")
    a.add_argument("--port", help="the serial adapter")
    a.add_argument("--first", action="store_true", help="only at the first start of a board")
    a.add_argument("--second", action="store_true", help="only at the first start of a board")
    a.add_argument("--redo", metavar="ID")
    a.add_argument("--accept", metavar="ID")
    a.add_argument("--why")
    a.add_argument("--report", action="store_true")
    a.add_argument("--compare", action="store_true")
    a.add_argument("--list", action="store_true")
    a.add_argument("--dir", default=HERE / "boards", type=Path, help="where the files of the boards are (default: boards/, not in git)")
    a = a.parse_args()
    if a.compare:
        text = compare(a.dir)
        print(text)
        if a.dir.exists():
            (a.dir / "compare.md").write_text(text)
        return
    if a.list:
        return print(listing(load_steps("bench" if a.board == "bench" else "first" if a.first else "second" if a.second else "other")))
    if not a.board or not re.fullmatch(r"bench|[1-9]\d?", a.board):
        sys.exit("--board N: the number on the board, 1 to 99, or 'bench'")
    file = File(a.dir, a.board)
    role = "bench" if a.board == "bench" else "first" if a.first else "second" if a.second else None
    if file.data["role"] and role and role != file.data["role"]:
        sys.exit(f"board {a.board} was started as '{file.data['role']}'. That cannot change. To start again: delete {file.path}, which clears its {len(file.data['results'])} results. Then type the same command.")
    file.data["role"] = file.data["role"] or role or "other"
    steps = {s["id"]: s for s in load_steps(file.data["role"])}
    for name in (a.redo, a.accept):
        if name and (name not in steps or not file.result(name)):
            sys.exit(f"'{name}' has no result for this board")
    if a.accept:
        if file.result(a.accept) not in ("OUTSIDE", "TOO CLOSE") or not a.why:
            sys.exit("Only a value outside the expected range can be accepted, never a STOP or a skipped step, and --why must say why.")
        file.data["results"][a.accept] |= {"result": "ACCEPTED", "note": f"{file.data['results'][a.accept]['note']} accepted: {a.why}".strip()}
        file.save()
    if a.redo:
        later = list(steps)[list(steps).index(a.redo) :] if steps[a.redo].get("gate") else [a.redo]
        later = [n for n in later if file.result(n)]  # a repair at a gate can change everything after it
        if len(later) > FEW:
            hours = sum(waiting(steps[n]) for n in later)
            print(f"This clears {len(later)} results" + (f", with {hours:.1f} hours of waiting" if hours else "") + f": {a.redo} protects what comes after it. Type yes:", end=" ", flush=True)
            if sys.stdin.readline().strip().lower() != "yes":
                sys.exit("\nNothing is cleared.")
        for name in later:
            file.forget(name)
    if not a.report and not a.accept:
        file.save()
        Run(file, a.dir, a.port, Terminal()).go()
    text = report(file, File(a.dir, "bench"))
    file.path.with_suffix(".md").write_text(text) if file.path.exists() else None
    print("\n" + text)


if __name__ == "__main__":
    main()
