#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyserial==3.5"]
# ///
"""Try the test firmware on a bare ESP32-S3 development board: only the USB cable, nothing wired. About 3 minutes, and 1 more to load.

    ./devboard.py --port /dev/cu.usbserial-XXXX --load     ask, read the variant, load, then all checks
    ./devboard.py --port /dev/cu.usbserial-XXXX            all checks

    ./devboard.py --port PORT --program matrixportal [--load]          the Adafruit Matrix Portal S3, before a panel is on it
    ./devboard.py --port PORT --program matrixportal_bench [--load]    the same board with the rules of ours: see README.md

It never searches for a board. It sends each command, reads the answer and prints PASS or FAIL. Ends with 0 if all passed.
GPIO9 has no panel to measure, so the firmware simulates one ("test panel"); the real ADC reading is part (b) of the README.
Fills Wi-Fi channel 1 for 30 s.
"""

import argparse
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

import serial

HERE = Path(__file__).resolve().parent
PENV = HERE.parents[1] / "build/pio/penv/bin"
STATUS = re.compile(
    r"t=(?P<t>\d+) (?P<where>PORTAL |PORTAL-BENCH, no panel: )?board=\d+ T(?P<mode>\d)(?P<tx>\+burst|\+full)? (?P<state>dark|holds|climbs|lit) level=(?P<level>\d+)/(?P<top>\d+) "
    r"(?:NO CURRENT SENSOR|gpio9=(?P<mv>-?\d+)mV) ?.*?(?P<sim> SIMULATED)? lux=.* reset=(?P<reset>\S+)"
)
PINS = re.compile(r"pins: clk=(?P<clk>[\d.]+)MHz r1=(?P<r1>[\d.]+)MHz oe_low=(?P<oe>[\d.]+)% phase=(?P<phase>\w+) drive=(?P<drive>\d)(?: buzzer=(?P<beep>[\d.]+)kHz/(?P<high>\d+)%)?")
INFO = re.compile(r"info: version=\S+ board=\d+ mac=\S+ flash=(?P<flash>\d+)MB psram=(?P<psram>-?\d+)MB chip=\S+ refresh=(?P<refresh>\d+) cal=(?P<cal>-?[\d.]+)mV\S+ u8=(?P<u8>none|0x[0-9A-F]{4}) reset=(?P<reset>\S+) oe_restart=(?P<oe>\S+) u9=(?P<u9>none|0x[0-9A-F]{2})")


PROGRAM = re.compile(r"info: version=[\d.]+(?:-(?P<name>\w+))? ")
WHERE = {None: "board", "PORTAL ": "matrixportal", "PORTAL-BENCH, no panel: ": "matrixportal_bench"}

STACK_MIN = 500


class Failed(Exception):
    pass


def need(ok, what):
    if not ok:
        raise Failed(what)


class Board:
    program = "board"  # the only one that validate.py takes

    def __init__(self, port, fake=None, speed=1.0):
        self.port, self.fake, self.speed = port, fake, speed
        self.s, self.rest, self.log, self.queue = None, b"", [], []
        self.t, self.restarts = 0, []  # the clock of the board; the reason of each new start
        self.open()

    def now(self):
        return time.monotonic() * self.speed

    def sleep(self, seconds):
        time.sleep(seconds / self.speed)

    def open(self):
        end = self.now() + 15  # a chip on its own USB connector can leave for a moment when it restarts
        while True:
            try:
                s = serial.Serial(None, 115200, timeout=0.02)
                s.port, s.dtr, s.rts = self.port, False, False  # both off: neither RESET nor BOOT is pressed
                s.open()
                self.s = s
                return
            except (serial.SerialException, OSError) as e:
                if self.now() > end:
                    raise Failed(f"cannot open {self.port}: {e}") from None
                self.sleep(0.3)

    def refuse(self, line):
        """Another program, or the program says that it is on the wrong board."""
        need("WRONG BOARD:" not in line, line)
        name = WHERE[m["where"]] if (m := STATUS.search(line)) else m["name"] or "board" if (m := PROGRAM.search(line)) else self.program
        need(name == self.program, f"WRONG PROGRAM: the chip runs '{name}', not '{self.program}'. Nothing was tested. {line}")

    def lines(self, seconds):
        """Every line that comes in this time."""
        end = self.now() + seconds
        while self.now() < end:
            while self.queue:  # the caller may stop at any line: the others stay here
                self.log.append(self.queue.pop(0))
                self.refuse(self.log[-1])
                if m := STATUS.search(self.log[-1]):
                    if int(m["t"]) < self.t:
                        self.restarts.append(m["reset"])
                    self.t = int(m["t"])
                yield self.log[-1]
            try:
                self.rest += self.s.read(self.s.in_waiting or 1)
            except (serial.SerialException, OSError):
                self.s.close()
                self.open()
            *done, self.rest = self.rest.split(b"\n")
            for raw in done:
                if line := raw.decode(errors="replace").strip():
                    self.queue.append(line)

    def wait(self, pattern, seconds, never="DARK:|Start after|Guru|assert"):
        pattern = re.compile(pattern)
        for line in self.lines(seconds):
            if m := pattern.search(line):
                return m
            need(not (never and re.search(never, line)), f"unexpected: {line}")
        raise Failed(f"no answer like '{pattern.pattern[:60]}' in {seconds} s; last line: {self.log[-1] if self.log else 'none'}")

    def send(self, text):
        for _ in self.lines(0.05):  # what came before is not the answer
            pass
        try:
            self.s.write(text.encode() + b"\r")
        except (serial.SerialException, OSError):
            self.s.close()
            self.open()
            self.s.write(text.encode() + b"\r")

    def ask(self, text, pattern, seconds=3):
        self.send(text)
        return self.wait(pattern, seconds)

    def reset(self):
        if self.fake:
            self.fake.send_signal(signal.SIGUSR1)
        else:
            try:
                self.s.rts = True  # EN low
                self.sleep(0.1)
                self.s.rts = False
            except (serial.SerialException, OSError):
                self.s.close()
                self.open()
        self.started()

    def started(self, seconds=15):
        """Wait for the new start by its clock, then ask: the first text can be lost while USB comes back."""
        for line in self.lines(seconds):
            if (m := STATUS.search(line)) and int(m["t"]) <= 4:
                need(m["mode"] == "0" and m["state"] == "dark", f"not dark after the start: {line}")
                self.restarts.clear()  # this one was asked for
                return
        raise Failed("no new start seen")

    def info(self):
        """The info line and the two lines of text about the start."""
        self.send("info")
        m = self.wait(INFO.pattern, 3)
        text = ""
        for line in self.lines(0.5):
            if not STATUS.search(line):
                text += line + "\n"
        return m, text

    def pins(self):
        m = self.ask("pins", PINS.pattern)
        return {"clk": float(m["clk"]), "r1": float(m["r1"]), "oe": float(m["oe"]), "phase": m["phase"], "drive": int(m["drive"]), "beep": m["beep"] and float(m["beep"]), "high": m["high"] and float(m["high"])}

    def climb(self, command, mode):
        """Start a mode and wait until it holds. The level may only rise."""
        self.send(command)
        last = 0
        for line in self.lines(20):
            need(not re.search("DARK:|REFUSED|Start after", line), f"unexpected: {line}")
            if m := re.search(rf"T{mode} holds level (\d+) of", line):
                return int(m[1])
            if (m := STATUS.search(line)) and m["mode"] == str(mode):
                need(int(m["level"]) >= last, "the level fell while climbing")
                last = int(m["level"])
        raise Failed("never holds")

    def white(self):
        """T2 as dim as it goes: 0.5 A, or level 5 where the program cannot measure the current."""
        return self.climb("t2" if self.program == "matrixportal" else "t2 0.5", 2)


def near(value, want, part):
    return abs(value - want) <= want * part


def check_start(b):
    b.reset()
    m, text = b.info()
    need(m["u8"] == "none", "U8 answers: this is a clock board")
    need("Dark, mode T0" in text, f"start text: {text}")
    need(m["oe"] in ("held", "pin-reset"), f"OE through the restart: {m['oe']}")
    p = b.pins()
    need(p["oe"] == 0 and p["clk"] == 0, f"T0 is not still: {p}")
    return f"flash {m['flash']} MB, PSRAM {m['psram']} MB, start after {m['reset']}, OE {m['oe']}"


def check_refusals(b):
    if b.program == "matrixportal":
        wrong = ("t2 0.5", "t5 0.5", "t3", "level 6", "level 33", "level 0", "clock 15", "refresh 100", "test panel", "test stuck", "watch 601", "t9 12", "tone", "tap 9", "cal offset 1", "joints", "t8 led", "nonsense")
        for command in wrong:
            b.ask(command, "REFUSED")
        return f"{len(wrong)} wrong commands refused"
    for command in ("t2 1.1", "t2 2.2", "t3", "t8 white", "clock 15", "refresh 100", "test stuck", "watch 601", "t9 12", "tone 1000", "tone 2700 601", "tap 9", "nonsense"):
        b.ask(command, "REFUSED")
    return "13 wrong commands refused"


def check_panel(b):
    b.ask("test panel", "SIMULATED PANEL")
    b.ask("allow", "REFUSED")
    b.wait(" SIMULATED lux", 3)
    return "simulated panel on, allow refused with it"


def check_t2(b):
    level, want = b.white(), 5 if b.program == "matrixportal" else 9
    need(level == want, f"holds level {level}, not {want}")
    p = b.pins()
    need(near(p["clk"], 10, 0.02), f"CLK {p['clk']} MHz")
    need(near(p["oe"], 100 * level / 64, 0.25), f"OE low {p['oe']} % of the time, not about {100 * level / 64:.0f} %")
    return f"holds level {level}, OE low {p['oe']} % of the time, CLK {p['clk']} MHz"


def check_t3(b):
    b.ask("t3", r"T3\.")
    seen = [b.pins()["oe"] for _ in range(12) if b.sleep(0.13) is None]
    need(min(seen) == 0 and max(seen) > 5, f"OE low: {seen}")
    return "OE opens and closes"


def check_t4(b):
    b.white()
    b.ask("t4", "T2 with radio bursts", 5)
    m = b.wait(r"T2\+burst holds", 5)
    for _ in range(4):
        b.wait(r"T2\+burst holds", 3)
    return "the picture stays lit through the radio start: " + m[0]


def check_full(b):
    b.ask("t4 full", r"T2 with radio without pauses \(ends after 30 s\)")
    start = b.now()
    b.wait('Radio off: "full" ends', 36)
    took = b.now() - start
    need(28 < took < 33, f"ended after {took:.0f} s")
    b.wait("T2 holds level", 3)
    return f"ended by itself after {took:.0f} s, picture still lit"


def check_t5(b):
    b.ask("t5" if b.program == "matrixportal" else "t5 0.5", r"T5\.")
    b.wait(r"^t=\d+ .* T5 ", 3)
    start = b.now()
    for _ in range(5):
        b.wait(r"^t=\d+ .* T5 ", 3)
    took = b.now() - start
    need(4 < took < 6.5, f"5 lines took {took:.1f} s")
    return "one line per second"


def check_watch(b):
    b.white()
    b.ask("watch 3", "Watch on")
    for _ in range(3):
        b.sleep(2)
        b.ask("watch 3", "Watch on")
    need(b.pins()["oe"] > 5, "dark, although the computer was not silent")
    start = b.now()
    b.wait("DARK: the computer went silent", 6, never="Start after")
    took = b.now() - start
    need(2 < took < 4.5, f"dark after {took:.1f} s")
    need(b.pins()["oe"] == 0, "OE still opens")
    b.white()
    b.ask("watch 0", "Watch off")
    b.sleep(5)
    need(b.pins()["oe"] > 5, "dark, although watch is off")
    return f"dark {took:.1f} s after the last line, lit while the computer talks"


def check_t6(b):
    text = []
    for mhz, phase, drive in ((8, "false", 1), (10, "false", 0), (16, "true", 2), (20, "false", 3), (10, "true", 1)):
        b.ask(f"clock {mhz}", "Clock set")
        b.ask(f"phase {phase}", "clkphase set")
        b.ask(f"drive {drive}", "strength set")
        b.climb("t6", 6)
        p = b.pins()
        need(near(p["clk"], mhz, 0.02), f"clock {mhz}: CLK {p['clk']} MHz")
        need(near(p["r1"], mhz / 2, 0.1), f"clock {mhz}: R1 {p['r1']} MHz, not half of CLK")
        need(p["phase"] == phase and p["drive"] == drive, f"phase {phase}, drive {drive}: {p}")
        text.append(f"{p['clk']}")
    b.ask("phase false", "clkphase set")
    b.climb("t6 lines", 6)
    for rate in ("60", "500", "200"):  # 200 stays: the start value
        b.ask(f"refresh {rate}", "Refresh rate set")
        b.climb("t6", 6)
        need(near(b.pins()["clk"], 10, 0.02) and b.info()[0]["refresh"] == rate, f"refresh {rate}: not taken")
    return f"CLK {', '.join(text)} MHz, R1 half of it, phase and drive as asked"


def check_tone(b):
    """GPIO2, read back by the chip. No buzzer needed."""
    quiet = lambda: (p := b.pins())["beep"] == 0 and p["high"] == 0  # noqa: E731
    need(quiet(), "GPIO2 is not low before the tone")
    b.white()
    b.ask("tone 2700 1", "Tone of 2700 Hz for 1.0 s")
    p = b.pins()
    need(near(p["beep"], 2.7, 0.04) and 40 <= p["high"] <= 60, f"GPIO2: {p['beep']} kHz, {p['high']} % high")
    need(p["oe"] > 5, "the tone took the picture away")
    b.sleep(1.5)
    need(quiet(), "the tone does not end")
    b.ask("tone 2700 12", "Tone of")  # a chain of three pieces
    b.sleep(9)
    need(not quiet(), "a long tone ends after its first piece")
    b.ask("t0", r"T0\.")
    need(quiet(), "a new mode leaves the tone on")
    b.ask("tone 2700 5", "Tone of")
    b.ask("test crash", "must go dark")
    b.started()
    need(quiet(), "the tone goes on after a crash")
    b.ask("test panel", "SIMULATED PANEL")  # the restart ended it
    return f"{p['beep']} kHz, {p['high']:.0f} % high, ends by itself, with a new mode and in a crash"


def check_stack(b):
    """After Wi-Fi and all pictures, before the first restart."""
    m = re.search(r"stack: (\d+) bytes never used", b.info()[1])
    need(m, "info does not say how much stack is left")
    need(int(m[1]) >= STACK_MIN, f"only {m[1]} bytes of the main task's stack were never used: under {STACK_MIN}")
    return f"{m[1]} bytes of the main task's stack never used"


def check_t7(b):
    b.ask("t7", r"T7\.")
    b.sleep(0.3)
    p = b.pins()
    need(0.8 < p["r1"] < 1.02 and p["clk"] == 0 and p["oe"] == 0, f"{p}")
    return f"R1 {p['r1']} MHz, CLK still, OE high"


def check_stuck(b):
    b.ask("test stuck", "stuck at 0")
    b.send("t2 0.5")
    m = b.wait(r"DARK: GPIO9 does not rise.*level (\d+)", 8, never="holds|Start after")
    need(b.pins()["oe"] == 0, "OE still opens")
    b.ask("test panel", "SIMULATED PANEL")
    return f"dark at level {m[1]}"


def check_allow(b):
    """Only without a current sensor: the brightness is the limit. Level 6 is enough to see it, if a panel is there by mistake."""
    b.ask("allow", "Level 6 to 32 is allowed")
    b.ask("level 6", "Level 6")
    need(b.white() == 6, "does not hold level 6")
    b.ask("forbid", "Level 5 at most")
    need(b.pins()["oe"] == 0, "OE still opens")
    b.ask("level 6", "REFUSED")
    need(b.white() == 5, "the level is not back at 5")
    return "level 6 only after allow, back to 5 with forbid"


def check_stored_board(b):
    old = re.search(r" board=(\d+) ", b.wait(r"^t=\d+ .*", 3)[0])[1]
    try:
        b.ask("board 77", "Board number stored")
        b.climb("t1", 1)
        b.reset()  # RESET while the panel runs
        m, text = b.info()
        need(" board=77 " in m[0], f"after RESET: {m[0]}")
        need(m["oe"] in ("held", "pin-reset"), f"OE through RESET: {m['oe']}")
        need("Dark, mode T0" in text, text)
    finally:
        b.ask(f"board {max(1, int(old))}", "Board number stored")
    return f"board number still there after RESET, OE {m['oe']}"


def check_stored(b):
    if b.program == "matrixportal":
        return check_stored_board(b)
    old = b.info()[0]["cal"]
    try:
        b.ask("cal offset 12.5", "Calibration stored")
        b.climb("t1", 1)
        b.reset()  # RESET while the panel runs
        m, text = b.info()
        need(m["cal"] == "12.500", f"offset {m['cal']} after RESET")
        need(m["oe"] in ("held", "pin-reset"), f"OE through RESET: {m['oe']}")
        need("Dark, mode T0" in text, text)
    finally:
        b.ask(f"cal offset {old}", "Calibration stored")
    return f"calibration still there after RESET, OE {m['oe']}"


def restart(b, what, reason, protection):
    if b.program != "matrixportal":
        b.ask("test panel", "SIMULATED PANEL")
    level = b.white()
    b.ask(f"test {what}", "must go dark")
    b.started()
    m, text = b.info()
    need(m["reset"] == reason and f"Start after {reason}" in text, f"start after {m['reset']}, not {reason}")
    need(re.search(rf"Before the restart: T2, level {level}, .*{protection}", text), f"text about the restart: {text}")
    need(m["oe"] in ("held", "pin-reset"), f"OE through the restart: {m['oe']}")
    need(b.pins()["oe"] == 0, "OE opens after the restart")
    return f"start after {reason}, dark, OE {m['oe']}"


def check_hang(b):
    return restart(b, "hang", "WATCHDOG", "main loop hung")


def check_crash(b):
    return restart(b, "crash", "crash", "protection: ")


CHECKS = [
    ("start is dark", check_start), ("refusals", check_refusals), ("simulated panel", check_panel), ("T2", check_t2), ("T3", check_t3), ("T4 during T2", check_t4),
    ("T4 full", check_full), ("T5", check_t5), ("watch", check_watch), ("T6", check_t6), ("T7", check_t7), ("stack", check_stack), ("tone", check_tone), ("sensor stuck at 0", check_stuck), ("stored through RESET", check_stored),
    ("test hang", check_hang), ("test crash", check_crash),
]  # fmt: skip
NEED_SENSOR = {"simulated panel", "tone", "sensor stuck at 0"}  # not on the Matrix Portal with a panel: its program has no sensor and no buzzer


def checks_for(program):
    if program != "matrixportal":
        return CHECKS
    return [c for c in CHECKS if c[0] not in NEED_SENSOR] + [("allow", check_allow)]


QUESTION_PORTAL = """Is this the Adafruit Matrix Portal S3, with NO panel on it and nothing at its two screw terminals? (yes) """
QUESTION = """Our program drives GPIO 1, 2, 4 to 18, 21, 41 and 42. On some boards they switch relays or work against another part.
Relay, motor, screen, camera, radio or battery on this board: no. Its pin picture shows these pins free, or only a LED or a button: yes.
Are they free? (yes) """


def load(port, pins_free=False, program="board"):
    """Ask, read the variant, and load only if this program can run on it."""
    if not pins_free:  # all S3 chips look alike over USB: only a person knows the board
        try:
            answer = input(QUESTION if program == "board" else QUESTION_PORTAL)
        except EOFError:
            answer = ""
        if answer.strip().lower() != "yes":
            sys.exit("NOT LOADED: look at the pin picture of the board first. A program that has done so gives --pins-free.")
    if not (PENV / "esptool").exists():
        sys.exit("Run ./build.sh once: it fetches esptool.")
    r = subprocess.run([PENV / "esptool", "--port", port, "flash-id"], capture_output=True, text=True)
    print(r.stdout.strip())
    if r.returncode:
        sys.exit(f"esptool cannot talk to the chip: {r.stderr.strip()}\nHold BOOT, press RESET, release BOOT, and try again.")
    if why := unsuitable(r.stdout, program):
        sys.exit(f"NOT LOADED: {why}")
    if program != "board":
        subprocess.run([HERE / "build.sh", program, "upload", port], check=True)
        return
    subprocess.run([HERE / "build.sh", "upload"], check=True, env=os.environ | {"PLATFORMIO_UPLOAD_PORT": port})


def unsuitable(text, program="board"):
    if not re.search(r"ESP32-S3(?!\w)", text):
        return "this is not an ESP32-S3"
    if re.search(r"flash type set in efuse: octal", text, re.I):
        return "octal flash; the program is made for quad flash"
    size = re.search(r"Detected flash size: (\d+)(MB|KB)", text)
    if not size or size[2] == "KB" or int(size[1]) < 4:
        return "it needs 4 MB flash or more"
    if program != "board" and not (size[1] == "8" and re.search(r"Embedded PSRAM 2MB", text)):
        return "the Matrix Portal S3 has 8 MB flash and 2 MB PSRAM, this chip has not"
    return None


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--port", help="the port of the board: compare `ls /dev/cu.*` before and after you plug it in")
    a.add_argument("--load", action="store_true", help="read the variant and load the firmware first")
    a.add_argument("--pins-free", action="store_true", help="with --load: somebody has looked at the pin picture of this board; no question")
    a.add_argument("--program", choices=sorted(WHERE.values()), default="board", help="which program is on the chip, or is to be loaded; another one is refused")
    a.add_argument("--fake", metavar="PROGRAM", help="for prove.py: talk to this program (test/fake_board.cpp), not to a board")
    a = a.parse_args()
    if bool(a.port) == bool(a.fake):
        sys.exit("Give --port. This script does not search for a board.")
    fake, speed, port = None, 1.0, a.port
    if a.fake:
        import pty
        import tty

        speed = 10.0
        ours, theirs = pty.openpty()
        tty.setraw(theirs)
        port = os.ttyname(theirs)
        fake = subprocess.Popen([a.fake, str(speed)], stdin=ours, stdout=ours)
    elif a.load:
        load(port, a.pins_free, a.program)
    failed = 0
    try:
        b = Board(port, fake, speed)
        b.program = a.program
        if fake:
            b.wait("info:", 50, never=None)  # it is running
        checks = checks_for(a.program)
        for name, check in checks:
            try:
                result = f"PASS  {name}: {check(b)}"
            except Failed as e:
                result = f"FAIL  {name}: {e}"
                for _ in b.lines(0 if b.restarts else 6):  # did it restart? The watchdog needs 3 s, the next line 2 more
                    if b.restarts:
                        break
            if b.restarts:  # it ends the simulated panel, so every later check would fail too
                print(f"FAIL  {name}: the board restarted by itself: {b.restarts[0]}. This is the one fault; the later checks are not run.")
                return 1
            print(result, flush=True)
            if result.startswith("FAIL"):
                failed += 1
                if name == checks[0][0]:  # no answer, or a clock board: go no further
                    print("Stopped. See README.md, 'No text from the board'.")
                    return 1
        b.send("t0")
    except Failed as e:
        print(f"FAIL  {e}")
        return 1
    finally:
        if fake:
            fake.kill()
    print(f"\n{len(checks) - failed} of {len(checks)} passed")
    return failed != 0


if __name__ == "__main__":
    sys.exit(main())
