#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# ///
"""Everything that can be proved without a board, in about 3 minutes. Run build.sh first, for all three programs: it fetches the library and makes them.

1. The tests of src/core.hpp, then again with one safety rule broken at a time: each time a test must fail.
2. The library's own drawing code, with a simulated panel behind it.
3. The pins in pins.h against the board file. In 1 also the I2C addresses, from the wiring of U9 and BOM.md.
4. The finished program: OE goes high first in the bootloader, in a crash and in a software restart; it fits every quad-flash module.
5. devboard.py against a simulated development board: it must pass a good one and fail faulty ones.
6. The same for the two programs for the Adafruit Matrix Portal S3, if build.sh has made them, and that no script takes one program for another.
"""

import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import gen_pins

FW = Path(__file__).resolve().parent
BUILD = FW.parents[1] / "build"
LIBRARY = BUILD / "libdeps/board/ESP32 HUB75 LED MATRIX PANEL DMA Display/src"
STUBS = ["driver/gpio.h", "esp_err.h", "esp_log.h", "esp_attr.h", "esp_heap_caps.h", "esp_rom_sys.h"]  # empty: test_library.cpp has what is needed
WIRED = gen_pins.addresses((gen_pins.ROOT / "calclock.kicad_pcb").read_text())
CORE = (FW / "src/core.hpp").read_text()
TEST = (FW / "test/test_core.cpp").read_text()

FAULTS = [  # what is broken, the text, its replacement
    ("no limit of 2.3 A", "constexpr float TRIP_A = 2.3f", "constexpr float TRIP_A = 9"),
    ("limit without allow is 2.3 A too", "constexpr float TRIP_LOCKED_A = 1.15f", "constexpr float TRIP_LOCKED_A = 2.3f"),
    ("limit uses the corrected value only", "return std::fmax(raw_a(mv), cor_a(mv, c))", "return cor_a(mv, c)"),
    ("limit uses the raw value only", "return std::fmax(raw_a(mv), cor_a(mv, c))", "(void)c; return raw_a(mv)"),
    ("any calibration is accepted", "c.scale >= 0.8f && c.scale <= 1.25f", "true"),
    ("any offset is accepted", "std::fabs(c.offset_mv) <= 100", "true"),
    ("stuck at 0 is not seen", "m < w.base_mv + RISE_MV", "false"),
    ("stuck above 0 is not seen", "m < w.base_mv + RISE_MV", "m < RISE_MV"),
    ("full scale is not seen", "if (m >= FULL_SCALE_MV)", "if (false)"),
    ("a dead ADC is not seen", "if (bad > 20)", "if (false)"),
    ("a hung main loop is not seen", "if (since(now, main_beat) > HANG_MS)", "if (false)"),
    ("time difference can be negative", "return d < 0 ? 0 : d;", "return d < 0 ? 0x7fffffff : d;"),
    ("average over old values never moves", "sum += v - ring[at];", "sum += v;"),
    ("T2 needs no allow", "if (amps > FREE_A && !want.allowed)", "if (false)"),
    ("T8 needs no allow", "if (white && !want.allowed)", "if (false)"),
    ("more than 2.1 A can be set", "if (amps > SET_MAX_A)", "if (false)"),
    ("steps of 4", "want.level++;", "want.level += 4;"),
    ("steps too fast for the average", "constexpr int STEP_MS = 150", "constexpr int STEP_MS = 20"),
    ("climbs one step too far", "if (a + biggest > target)", "if (a > target)"),
    ("climbs without a reading", "if (!climbing || !fresh) return;", "if (!climbing) return; (void)fresh; mv = 0;"),
    ("T3 without T2", "if (!reached) return no(", "if (false) return no("),
    ("T3 one level brighter than T2", "const int level = reached;", "const int level = reached + 1;"),
    ("T3 accepts a red T2", "if (mode == 2 && want.pic == Pic::WHITE) reached", "if (mode == 2) reached"),
    ("T3 keeps the level after new settings", "enter(0, now);\n        reached = 0;\n    }\n    void go", "enter(0, now);\n    }\n    void go"),
    ("T3 keeps the level after a trip", "want.allowed = false;\n        reached = 0;\n        snprintf", "want.allowed = false;\n        snprintf"),
    ("allow stays after a trip", "enter(0, now);\n        want.allowed = false;\n        reached = 0;", "enter(0, now);\n        reached = 0;"),
    ("allow stays after a restart", "enter(0, now);\n        want.allowed = false;\n        want.sim", "enter(0, now);\n        want.sim"),
    ("goes on in the old mode after a restart", "enter(0, now);\n        want.allowed = false;\n        want.sim", "enter(last.mode, now);\n        want.allowed = false;\n        want.sim"),
    ("forbid does not forbid", 'settings(now);\n            want.allowed = false;\n            return ok("Dark. White', 'settings(now);\n            return ok("Dark. White'),
    ("settings do not make it dark", "void settings(uint32_t now) {  // other settings, other current: T2 must search again\n        enter(0, now);", "void settings(uint32_t now) {\n        (void)now;"),
    ("T6 at full brightness", "constexpr float T6_MAX_A = 0.5f", "constexpr float T6_MAX_A = 2.1f"),
    ("T7 lit", "if (m == 7) want.six = true;", "if (m == 7) want.six = want.lit = true;"),
    ("a stuck button counts", "const bool press = down && armed;", "const bool press = down;"),
    ("a line too long is cut, not refused", "else too_long = true;", "else {}"),
    ("password shown", "return n > 10 && !strncasecmp", "return false && !strncasecmp"),
    ("radio stays on in T0", "m >= 1 && m <= 5 && mode >= 1", "m <= 5 && mode >= 1"),
    ("t4 full never ends", "if (want.tx == Tx::FULL && since(now, tx_since) >= FULL_MS)", "if (false)"),
    ("t4 full ends after 10 minutes", "constexpr int FULL_MS = 30000", "constexpr int FULL_MS = 600000"),
    ("t4 full takes the picture away", "want.tx = Tx::OFF;\n            snprintf", "enter(0, now);\n            snprintf"),
    ("t4 bursts end too", "if (want.tx == Tx::FULL && since", "if (want.tx != Tx::OFF && since"),
    ("allow with the simulated panel", 'if (want.sim != Sim::OFF) return no("no allow', 'if (false) return no("no allow'),
    ("allow stays when the simulation starts", "want.allowed = false;\n            want.sim = Sim::PANEL;", "want.sim = Sim::PANEL;"),
    ("simulated panel on a clock board", "if (real_board) return no(", "if (false) return no("),
    ("simulated panel hides a real one", "return std::fmax(real, (0.1f", "return std::fmin(9999, (0.1f"),
    ("watch does nothing", "if (watch_s && mode &&", "if (false &&"),
    ("watch acts only while OE is open", "if (watch_s && mode &&", "if (watch_s && want.lit &&"),
    ("watch is on after a start", "        watch_s = 0;\n        shown", "        watch_s = 60;\n        shown"),
    ("no command is a sign of life", "heard = now;  // any line, also a wrong one", ""),
    ("the button is a sign of life", "        heard = h;\n", "        (void)h;\n"),
    ("allow stays after the silence", "return tripped(Trip::SILENT, raw_a(mv), now);", "return enter(0, now), (void)snprintf(say, sizeof say, \"DARK: the computer went silent\");"),
    ("info always shows the right U8", '"0x%04X", c.u8_id', '"0x%04X", 0xC481'),
    ("T5 has a line every 10 s", "since(now, shown) < STATUS_MS", "since(now, shown) < (mode == 5 ? 10000 : STATUS_MS)"),
    ("the refresh rate starts at 60", "int refresh = 200;", "int refresh = 60;"),
    ("any refresh rate is taken", "if (!whole || (v != 60 && v != 200 && v != 500))", "if (!whole)"),
    ("8 MHz is refused", "v != 8 && ", ""),
    ("any clock is taken", "(v != 8 && v != 10 && v != 16 && v != 20)", "false"),
    ("8 MHz gets the divider of 10", "return 160 / mhz;", "return 160 / (mhz < 10 ? 10 : mhz);"),
    ("8 MHz gets the long pause at the latch", "(mhz > 10 ? 8 : 4)", "(mhz != 10 ? 8 : 4)"),
    ("the refresh rate does not change", "refresh = (int)v;", ""),
    ("a new refresh rate keeps the level of T2", "settings(now);\n            refresh", "enter(0, now);\n            refresh"),
    ("a new refresh rate leaves the panel as it was", "settings(now);\n            refresh", "refresh"),
    ("the panel is not set up again", "w.epoch = want.epoch + 1", "w.epoch = want.epoch"),
    ("t6 lines: R1 and G2 light the same box", "x / 6 == line", "x / 6 % 4 == line % 4"),
    ("t6 lines: the same stripes for A to D", "row >> (x - 36) / 7 & 1", "row >> 3 & 1"),
    ("t6 lines shows the checkerboard", "climb(lines ? Pic::LINES : Pic::CHECKER", "climb(false ? Pic::LINES : Pic::CHECKER"),
    ("t6 clock at 2.1 A", "climb(pic, T6_MAX_A)", "climb(pic, 2.1f)"),
    ("t6 clock and t6 three are the same", 'is(1, "clock") ? Pic::CLOCK : Pic::THREE', 'is(1, "clock") ? Pic::CLOCK : Pic::CLOCK'),
    ("t6 three: the blocks are not the same", "x = (x - 5) % 18", "x = (x - 5) % 17"),
    ("t6 three: no thin line", "|| (y == 27 && x < 17)", ""),
    ("t6 clock: every colour is white", "want.ink = ink;", ""),
    ("t6 clock: any word is a colour", "if (n > 3 || ink < 0)", "if (ink < 0) ink = 0; if (n > 3)"),
    ("t6 clock: a coloured one goes dark by itself", "if (ink) top = BRIGHT_LEVEL - 1;", ""),
    ("t6 clock: the sensor is never checked", "if (ink) top = BRIGHT_LEVEL - 1;", "top = BRIGHT_LEVEL - 1;"),
    ("the simulated panel draws a wrong current for t6 clock", "w.pic >= Pic::CLOCK ? w.share : 0.33f", "0.33f"),
    ("T9 on any channel", "want.channel = (int)ch;", ""),
    ("T9 without an access point", 'if (!st.ssid[0]) return no("T9', 'if (false) return no("T9'),
    ("T9 white at 2.1 A", "constexpr float T9_A = 0.5f", "constexpr float T9_A = 2.1f"),
    ("a tone never ends", "if (want.tone_hz && since(now, tone_since)", "if (false && since(now, tone_since)"),
    ("a long tone is one piece", "constexpr uint32_t TONE_PIECE_MS = 5000", "constexpr uint32_t TONE_PIECE_MS = 600000"),
    ("a long tone ends after its first piece", "if (tone_left) {", "if (false) {"),
    ("the pin is high for 1 ms", "hz = hz < TONE_MIN_HZ ? TONE_MIN_HZ :", "hz = hz < TONE_MIN_HZ ? 500 :"),
    ("any pitch is taken", "|| hz < TONE_MIN_HZ || hz > TONE_MAX_HZ ||", "||"),
    ("a new mode leaves the tone on", "w.tone_id = want.tone_id;", "w.tone_id = want.tone_id, w.tone_hz = want.tone_hz, w.tone_ms = want.tone_ms;"),
    ("a new tone after a new mode has an old number", "        w.tone_id = want.tone_id;\n", ""),
    ("U9 at the wrong full scale", "{0x25, 0x04}", "{0x25, 0x14}"),
    ("INT1 is open-drain", "{0x22, 0}", "{0x22, 0x20}"),
    ("no taps on X", "0xE0 | t", "0x60 | t"),
    ("interrupts stay off", "{0x3F, 0x20}", "{0x3F, 0}"),
    ("g is four times too large", "0.000244f / 4", "0.000244f"),
    ("up and down are swapped", "names[2 * i + (g[i] < 0)]", "names[2 * i + (g[i] > 0)]"),
    ("a pulse during the tone is a tap", "if (sounds || (sounded", "if ((sounded"),
    ("the echo of the tone is a tap", "since(now, ended) < (int)DEAF_MS", "false"),
    ("deaf for ever after a tone", "since(now, ended) < (int)DEAF_MS", "true"),
    ("a missing U9 is not said", "    return id < 0 ? ", "    return id < 0 ? \"\" : false ? "),
    ("a wrong U9 is taken", "if (id == U9_ID) return \"\";", "if (id >= 0) return \"\";"),
    ("tap without U9", "if (u9_id != U9_ID) return no", "if (false) return no"),
    ("U9 at the address for SA0 low", "U9_ADDRESS = 0x19", "U9_ADDRESS = 0x18"),
    ("U8 at a wrong address", "U8_ADDRESS = 0x10", "U8_ADDRESS = 0x11"),
    ("U9 read at a wrong place", "U9_OUT_X_L = 0x28", "U9_OUT_X_L = 0x26"),
    ("joints on a development board", 'if (!real_board) return no("U8', 'if (false) return no("U8'),
    ("joints while the panel is lit", "if (mode || want.lit || want.tone_hz) return no", "if (want.tone_hz) return no"),
    ("joints during a tone", "if (mode || want.lit || want.tone_hz) return no", "if (mode || want.lit) return no"),
    ("a loose pull resistor is not seen", "ok[i] = h.read(j.gpio) == j.up;", "h.read(j.gpio);"),
    ("the chip pulls with the resistor, not against it", "h.pull(j.gpio, !j.up);", "h.pull(j.gpio, j.up);"),
    ("a line held high is not seen", "for (bool up : {false, true}) {", "for (bool up : {true}) {"),
    ("a line held low is not seen", "for (bool up : {false, true}) {", "for (bool up : {false}) {"),
    ("two joined lines are not seen", "if (ok[k] && !JOINTS[k].part && !h.read(JOINTS[k].gpio))", "if (false)"),
    ("SDA and RX joined: not seen", "if (with_rx == 3)", "if (false)"),
    ("a letter on RX is a bridge", "if (with_rx == 3)", "if (with_rx)"),
    ("a line stays low after its turn", "            h.pull(a.gpio, true);\n", ""),
    ("only one of many faults is named", "if (found++ < 4 &&", "if (found++ < 1 &&"),
    ("the pins of octal PSRAM are pulled", "psram_mb == 0 || psram_mb == 2 ? ALL_JOINTS : ALL_JOINTS - 3", "psram_mb ? ALL_JOINTS : ALL_JOINTS"),
    ("BOOT is driven", "if (!ok[i] || (a.part && a.gpio != SDA)) continue;", "if (!ok[i]) continue;"),
    ("MOTION_INT is not judged", "if (!h.read(MOTION))", "if (false)"),
    ("U9 does not let go of its line", "U9_RELEASED = {0x22, 0x28}", "U9_RELEASED = {0x22, 0x08}"),
    ("simulated panel after a restart", "want.allowed = false;\n        want.sim = Sim::OFF;", "want.allowed = false;"),
]  # fmt: skip

BOARD_FAULTS = [  # a faulty development board, and the check of devboard.py that must fail
    ("t4 full never ends", "T4 full", "constexpr int FULL_MS = 30000", "constexpr int FULL_MS = 600000"),
    ("stuck at 0 is not seen", "sensor stuck at 0", "m < w.base_mv + RISE_MV", "false"),
    ("the clock does not change", "T6", "mhz = (int)v;", ""),
    ("the refresh rate does not change", "T6", "refresh = (int)v;", ""),
    ("OE is left to the display in a restart", "test hang", "route == OE_HELD", "false"),
    ("over 1.0 A without allow", "refusals", "if (amps > FREE_A && !want.allowed)", "if (false)"),
    ("watch does nothing", "watch", "if (watch_s && mode &&", "if (false &&"),
    ("T5 has a line every 10 s", "T5", "since(now, shown) < STATUS_MS", "since(now, shown) < (mode == 5 ? 10000 : STATUS_MS)"),
    ("info shows a U8 that is not there", "start is dark", "if (c.real_board) snprintf(u8", "if (true) snprintf(u8"),
    ("the tone never ends", "tone", "if (want.tone_hz && since(now, tone_since)", "if (false && since(now, tone_since)"),
    ("a new mode leaves the tone on", "tone", "w.tone_id = want.tone_id;", "w.tone_id = want.tone_id, w.tone_hz = want.tone_hz, w.tone_ms = want.tone_ms;"),
    ("a long tone ends after its first piece", "tone", "if (tone_left) {", "if (false) {"),
    ("hardly any stack left", "stack", "never used\\r\\n\", free);", "never used\\r\\n\", free / 20);"),
    ("a restart that nobody asked for", "watch", "watch_s = (int)v;", "watch_s = (int)v, test = 'c';"),
    ("lit in T7", "T7", "if (m == 7) want.six = true;", "if (m == 7) want.six = want.lit = true, want.level = 9;"),
]  # fmt: skip

PORTAL_TEST = (FW / "test/test_portal.cpp").read_text()
PORTAL_FAULTS = [  # one fault in the rules for the Matrix Portal S3; test_portal.cpp must fail
    ("the start text does not say that nothing measures", '"\\r\\n" NO_SENSOR ". Level 1', '"\\r\\nLevel 1'),
    ("the line per second does not say it", 'level=%d/%d " NO_SENSOR " lux', 'level=%d/%d lux'),
    ("level 6 without allow", "FREE_LEVEL = 5, MOST", "FREE_LEVEL = 6, MOST"),
    ("more than level 5 is not asked about", "if (v > FREE_LEVEL && !want.allowed)", "if (false)"),
    ("level 40 after allow", "MOST_LEVEL = 32;", "MOST_LEVEL = 40;"),
    ("the climb does not stop at the level", "want.level >= std::min<int>(level_set, max_level(mhz))", "want.level >= max_level(mhz)"),
    ("level 32 stays after a trip", 'level_set = FREE_LEVEL;\n            snprintf(say, sizeof say, "DARK', 'snprintf(say, sizeof say, "DARK'),
    ("level 32 stays after forbid", 'level_set = FREE_LEVEL;\n            want.allowed = false;', 'want.allowed = false;'),
    ("t3 at the level from before", "level_set = (uint8_t)v;\n        reached = 0;", "level_set = (uint8_t)v;"),
    ("a hang is not seen", "if (since(now, main_beat) > HANG_MS) return Trip::HANG;", ""),
    ("the guard of GPIO9 acts on a sensor that is not there", "if (PORTAL) return Trip::NONE;  // nothing to measure", "if (PORTAL && !w.lit) return Trip::NONE;"),
    ("amperes are taken, and nothing keeps them", "if (n > 2 || ink < 0) return no", "if (false) return no"),
    ("a simulated panel", 'is(0, "cal") || is(1, "panel")', 'is(0, "cal")'),
    ("the factor for the peak is upside down", "100 / p.oe_low", "p.oe_low"),
]  # fmt: skip
PORTAL_BOARD_FAULTS = [  # and devboard.py --program matrixportal
    ("no level over 5 is refused", "refusals", "if (v > FREE_LEVEL && !want.allowed)", "if (false)"),
    ("forbid leaves level 6", "allow", 'level_set = FREE_LEVEL;\n            want.allowed = false;', 'want.allowed = false;'),
    ("OE is left to the display in a restart", "test crash", "route == OE_HELD", "false"),
]  # fmt: skip


def run(core, test=None, defines=()):
    """(built, passed, last lines)"""
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "src").mkdir(), (d / "test").mkdir()
        (d / "src/core.hpp").write_text(core)
        (d / "test/t.cpp").write_text(test or TEST)
        for name in ("board.h", "pins.h", "pins_matrixportal.h", "pins_matrixportal_bench.h"):
            (d / "src" / name).write_text((FW / "src" / name).read_text())
        cc = subprocess.run(["c++", "-std=c++17", "-Wall", "-Wextra", "-I", FW / "test", *defines, *(f"-DWIRED_{part}={n}" for part, n in WIRED.items()), "-o", d / "t", d / "test/t.cpp"], capture_output=True, text=True)
        if cc.returncode:
            return False, False, cc.stderr[-6000:]
        try:
            r = subprocess.run([d / "t"], capture_output=True, text=True, timeout=30)
        except subprocess.TimeoutExpired:
            return True, False, "no end within 30 s"
        return True, r.returncode == 0, r.stdout.strip()


def broken_portal(fault):
    return broken(fault, PORTAL_TEST, ["-DMATRIXPORTAL"])


def broken(fault, test=None, defines=()):
    name, old, new = fault
    assert CORE.count(old) == 1, f"{name}: text found {CORE.count(old)} times"
    built, passed, out = run(CORE.replace(old, new), test, defines)
    first = next((line for line in out.splitlines() if "FAILED" in line), out[-200:])
    if not built and "static assertion failed" in out:  # the sum in core.hpp itself refuses it
        return name, True, "static_assert"
    return name, built and not passed, first if built else "DOES NOT COMPILE " + out


def library():
    with tempfile.TemporaryDirectory() as d:
        for name in STUBS:
            (Path(d) / name).parent.mkdir(exist_ok=True)
            (Path(d) / name).touch()
        driver = (LIBRARY / "platforms/esp32s3/gdma_lcd_parallel16.cpp").read_text()
        (Path(d) / "divider.inc").write_text("auto freq = " + driver.split("auto freq = ")[1].split("LCD_CAM.lcd_clock.lcd_clkm_div_num = _div_num;")[0])
        cmd = ["c++", "-std=c++17", "-O1", "-w", "-DNO_GFX", "-I", d, "-I", LIBRARY, "-o", f"{d}/t", FW / "test/test_library.cpp"]
        subprocess.run(cmd, check=True)
        r = subprocess.run([f"{d}/t"], capture_output=True, text=True, timeout=60)
    return r.returncode == 0, r.stdout.strip()


def devboard(core, must_fail=None, program="board"):
    """Run devboard.py against test/fake_board.cpp made with this core.hpp. It has its own clock, 10 times faster."""
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "src").mkdir(), (d / "test").mkdir()
        (d / "src/core.hpp").write_text(core)
        (d / "test/f.cpp").write_text((FW / "test/fake_board.cpp").read_text())
        subprocess.run(["c++", "-std=c++17", "-w", *macros(program), "-I", FW / "test", "-o", d / "fake", d / "test/f.cpp"], check=True)
        r = subprocess.run([FW / "devboard.py", "--fake", d / "fake", "--program", program], capture_output=True, text=True, timeout=120)
    if must_fail:
        return r.returncode != 0 and f"FAIL  {must_fail}:" in r.stdout, r.stdout
    return r.returncode == 0 and "FAIL" not in r.stdout, r.stdout + r.stderr


def macros(program):
    return [] if program == "board" else ["-D" + program.upper()]


def other_programs():
    """Each script takes its own program only. validate.py takes only ours."""
    look = """
import os, pty, subprocess, sys, tempfile, tty
from pathlib import Path
import devboard, validate
ours, theirs = pty.openpty()
tty.setraw(theirs)
p = subprocess.Popen([sys.argv[1], "10"], stdin=ours, stdout=ours)
with tempfile.TemporaryDirectory() as d:
    try:
        validate.Run(validate.File(Path(d), "1"), Path(d), os.ttyname(theirs), validate.Terminal()).connect()
        print("taken")
    except devboard.Failed as e:
        print(e)
    finally:
        p.kill()
"""
    said = {}
    with tempfile.TemporaryDirectory() as d:
        for program in PROGRAMS:
            subprocess.run(["c++", "-std=c++17", "-w", *macros(program), "-o", f"{d}/{program}", FW / "test/fake_board.cpp"], check=True)
            for asked in PROGRAMS:
                if asked != program:
                    r = subprocess.run([FW / "devboard.py", "--fake", f"{d}/{program}", "--program", asked], capture_output=True, text=True, timeout=60)
                    said[f"devboard.py for {asked} on {program}"] = r.returncode == 1 and "WRONG PROGRAM" in r.stdout and "PASS" not in r.stdout
            r = subprocess.run(["uv", "run", "-q", "--with", "pyserial==3.5", "python", "-c", look, f"{d}/{program}"], cwd=FW, capture_output=True, text=True, timeout=60)
            said[f"validate.py on {program}"] = r.stdout.strip() == "taken" if program == "board" else "WRONG PROGRAM" in r.stdout
        (Path(d) / "wrong").write_text("#!/bin/sh\nwhile :; do echo 'WRONG BOARD: this is an Adafruit Matrix Portal S3'; sleep 0.1; done\n")
        (Path(d) / "wrong").chmod(0o755)
        r = subprocess.run([FW / "devboard.py", "--fake", f"{d}/wrong"], capture_output=True, text=True, timeout=60)
        said["a program that says WRONG BOARD"] = r.returncode == 1 and "FAIL  WRONG BOARD" in r.stdout
    return all(said.values()), "\n".join(f"{'refused' if 'on board' not in k or 'devboard' in k else 'taken  '} {k}" if v else f"WRONG   {k}" for k, v in said.items())


def broken_portal_board(fault):
    return broken_board(fault, "matrixportal")


def broken_board(fault, program="board"):
    name, check, old, new = fault
    assert CORE.count(old) == 1, f"{name}: text found {CORE.count(old)} times"
    good, text = devboard(CORE.replace(old, new), check, program)
    if "nobody asked for" in name:
        good = good and text.count("FAIL") == 1 and "the board restarted by itself: crash" in text
    return good, f"{'caught' if good else 'MISSED'}  devboard.py{'' if program == 'board' else ' --program ' + program}: {name}"


def clock_board():
    """devboard.py on a clock board, by mistake: U8 answers. It must stop there, before anything can light the panel."""
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "world").write_text("panel=2.9")
        subprocess.run(["c++", "-std=c++17", "-w", "-o", d / "fake", FW / "test/fake_board.cpp"], check=True)
        (d / "clock").write_text(f'#!/bin/sh\nexec "{d}/fake" "$1" "{d}/world" "{d}/lit"\n')
        (d / "clock").chmod(0o755)
        r = subprocess.run([FW / "devboard.py", "--fake", d / "clock"], capture_output=True, text=True, timeout=120)
        lit = (d / "lit").exists()
    good = r.returncode == 1 and not lit and [line[:5] for line in r.stdout.splitlines()] == ["FAIL ", "Stopp"] and "U8 answers: this is a clock board" in r.stdout
    return good, f"{'ok    ' if good else 'WRONG '} devboard.py stops on a clock board, and runs no later check" + ("" if good else f": {r.stdout}{r.stderr}")


def variants():
    """devboard.py --load must refuse what cannot run (the words are those of esptool 5.3)."""
    text = "import devboard, sys; print([devboard.unsuitable(t) for t in sys.stdin.read().split('|')])"
    good = "Chip type:          ESP32-S3 (QFN56) (revision v0.2)\nFeatures: Embedded PSRAM 8MB (AP_3v3)\nFlash type set in eFuse: quad (4 data lines)\nDetected flash size: 16MB\n"
    cases = [good, good.replace("16MB", "4MB"), good.replace("16MB", "2MB"), good.replace("quad (4", "octal (8"), good.replace("ESP32-S3", "ESP32-C3"), good.replace("16MB", "Unknown")]
    r = subprocess.run(["uv", "run", "--with", "pyserial==3.5", "python", "-c", text], cwd=FW, input="|".join(cases), capture_output=True, text=True, check=True)
    answers = eval(r.stdout)
    return [a is None for a in answers] == [True, True, False, False, False, False], f"variants: {answers}"


def question():
    """--load on a board that nobody has looked at. The port does not exist, so nothing can be loaded."""
    said = {}
    for name, answer, more in (("nobody", "", []), ("no", "no\n", []), ("yes", "yes\n", []), ("flag", "", ["--pins-free"])):
        r = subprocess.run([FW / "devboard.py", "--port", "/dev/none", "--load", *more], input=answer, capture_output=True, text=True)
        said[name] = "asked" if "look at the pin picture" in r.stderr else "went on" if "esptool cannot talk" in r.stderr else r.stderr
        said[name] += "" if r.returncode else ", ended with 0"
    return said == {"nobody": "asked", "no": "asked", "yes": "went on", "flag": "went on"}, f"--load asks first: {said}"


PROGRAMS = {"board": (21, 2, 1 << 21), "matrixportal": (14, None, 1 << 14), "matrixportal_bench": (11, 9, 1 << 11 | 1 << 14)}  # OE, buzzer, and the bits that go high: on the bench also the OE of the panel


def upload_port():
    """build.sh upload: never picks between two ports. A stand-in for uvx shows what would run; nothing is built or loaded."""
    said = {}
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "uvx").write_text('#!/bin/sh\necho "RUNS $*"\n')
        (d / "uvx").chmod(0o755)
        for folder in ("dev", "build/pio", "firmware/board-test"):  # a copy, so that the real uvx beside the real tools is not found
            (d / folder).mkdir(parents=True)
        (d / "firmware/board-test/build.sh").write_text((FW / "build.sh").read_text())
        (d / "firmware/board-test/build.sh").chmod(0o755)
        env = {k: v for k, v in os.environ.items() if k != "PLATFORMIO_UPLOAD_PORT"} | {"PATH": f"{d}:{os.environ['PATH']}", "BOARD_TEST_DEV": str(d / "dev")}

        def port(*words):
            r = subprocess.run([d / "firmware/board-test/build.sh", *words], env=env, capture_output=True, text=True)
            if m := re.search(r"RUNS .* -e (\w+) .*-t upload --upload-port (\S+)$", r.stdout.strip()):
                return f"{m[1]} on {Path(m[2]).name}"
            return "refused" if r.returncode == 2 and "NOT LOADED" in r.stderr and "RUNS" not in r.stdout else r.stdout + r.stderr

        said["no port"] = port("upload") == "refused"
        (d / "dev/cu.usbmodem1").touch()
        said["one port"] = port("upload") == "board on cu.usbmodem1"
        said["the Matrix Portal without a name"] = port("matrixportal", "upload") == "refused"
        (d / "dev/ttyACM0").touch()
        said["two ports"] = port("upload") == "refused"
        said["two ports, one named"] = port("upload", "/dev/x") == "board on x" and port("matrixportal", "upload", "/dev/x") == "matrixportal on x"
    return all(said.values()), f"build.sh upload: {said}"


def program(env="board"):
    """Read the compiled code: what runs first?"""
    oe, beep, bits = PROGRAMS[env]
    fw = BUILD / "fw" / env
    if not (fw / "firmware.bin").exists():
        return False, f"WRONG  build/fw/{env} is missing: run ./build.sh{'' if env == 'board' else ' ' + env}"
    tool = str(BUILD / "pio/packages/toolchain-xtensa-esp-elf/bin/xtensa-esp32s3-elf-objdump")

    def code(elf, name):
        out = subprocess.run([tool, "-d", f"--disassemble={name}", fw / elf], capture_output=True, text=True, check=True).stdout
        return out[out.index(f"<{name}>:") :]

    def calls(text):
        return re.findall(r"call\d+\s+\w+ <(\w+)>", text)

    def oe_first(text):
        """Before any call: GPIO_OUT_W1TS, GPIO_ENABLE_W1TS and the GPIO_FUNC_OUT_SEL of OE, then the buzzer low: GPIO_OUT_W1TC, GPIO_ENABLE_W1TS and its GPIO_FUNC_OUT_SEL."""
        head = re.split(r"\bcallx?\d+\b", text)[0]
        base, stores, value, written = {}, [], {}, []
        for op, reg, rest in re.findall(r"\t(\S+)\s+(a\d+), (.*)", head):
            if op in ("movi", "movi.n"):
                value[reg] = int(rest, 0)
            elif op == "slli" and value.get(rest.split(", ")[0]) is not None:
                value[reg] = value[rest.split(", ")[0]] << int(rest.split(", ")[1])
            elif not op.startswith(("s32i", "memw")):
                value.pop(reg, None)
            if op == "l32r":
                base[reg] = value[reg] = int(m[1], 16) if (m := re.search(r"\((\w+) <", rest)) else None
            elif op.startswith("s32i"):
                to, offset = rest.split(", ")
                if base.get(to):
                    stores.append(base[to] + int(offset, 0))
                    written.append(value.get(reg))
            elif not op.startswith(("s", "b", "memw")) or op.startswith(("sl", "sr", "sub", "sext")):
                base.pop(reg, None)
        buzzer = [s for s in stores[3:] if 0x60004000 <= s < 0x60005000]
        sel = lambda pin: 0x60004554 + 4 * pin  # noqa: E731
        return stores[:3] == [0x60004008, 0x60004024, sel(oe)] and written[:2] == [bits, bits] and buzzer[:3] == ([] if beep is None else [0x6000400C, 0x60004024, sel(beep)])

    def reads_e():
        """Bootloader of the Matrix Portal: the pull-down of GPIO21, and no other write to that pin."""
        return ("60009058" in code("bootloader.elf", "bootloader_before_init")) and "600045a8" not in code("bootloader.elf", "bootloader_before_init")

    everything = subprocess.run([tool, "-d", fw / "firmware.elf"], capture_output=True, text=True, check=True).stdout
    others = set()
    function = ""
    for line in everything.splitlines():
        if m := re.match(r"\w+ <(.+)>:", line):
            function = m[1]
        elif re.search(r"[( <](esp_restart_noos|esp_panic_handler)>", line) and function != "":
            others.add(function)
    results = {
        "the bootloader calls our hook before its own start": calls(code("bootloader.elf", "call_start_cpu0"))[:2] == ["bootloader_before_init", "bootloader_init"],
        "the hook writes OE high": oe_first(code("bootloader.elf", "bootloader_before_init")),
        "a crash writes OE high first": oe_first(code("firmware.elf", "__wrap_esp_panic_handler")),
        "a software restart writes OE high first": oe_first(code("firmware.elf", "__wrap_esp_restart_noos")),
        "the task watchdog writes OE high first": oe_first(code("firmware.elf", "esp_task_wdt_isr_user_handler")),
        "a brown-out writes OE high first": oe_first(code("firmware.elf", "_ZL11on_brownoutv")),
        f"nobody goes round them ({', '.join(sorted(others))})": others == {"__wrap_esp_panic_handler", "__wrap_esp_restart_noos"},
    }
    if env != "board":
        results["the bootloader leaves GPIO21 (E there, OE on our board) to a weak pull-down"] = reads_e()
    for name in ("bootloader.bin", "firmware.bin"):  # ESP-IDF refuses to start if the flash is smaller than the size in this header
        head = (fw / name).read_bytes()[:4]
        results[f"{name}: for 4 MB flash or more, not octal"] = head[0] == 0xE9 and head[2] <= 3 and head[3] >> 4 == 2
    main_text = (FW / "src/main.cpp").read_text()
    results["U8 and U9 are opened at the addresses of core.hpp, at 100 kHz"] = re.findall(r"scl_speed_hz = (\w+)", main_text) == ["100000"] * 2 and re.findall(r"device_address = (\w+);(?:(?!device_address).)*?&(\w+)\)\);", main_text, re.S)[:2] == [("U8_ADDRESS", "veml"), ("U9_ADDRESS", "u9")]
    begin = main_text[main_text.index("void app_main(void)") :]
    order = [begin.index(s) for s in ("lis3dh() == ON_PORTAL", "if (ON_PORTAL && right) {\n        gpio_set_level(GPIO_NUM_21, 0)", "} else if (!right) {\n        gpio_set_level((gpio_num_t)PIN_OE, 0);", "if (right) lines_low(", "if (!right) wrong_board();", "nvs_flash_init", "xTaskCreate")]
    results["it looks for the motion sensor of the Matrix Portal before it drives a line, and starts nothing on the wrong board"] = order == sorted(order) and begin.count("lines_low(") == 1 and "return" not in main_text[main_text.index("void wrong_board()") :].split("\n}\n")[0]
    first = re.findall(r"call\d+\s+\w+ <(\w+)>", code("firmware.elf", "app_main"))
    results["so it is in the finished program too"] = "_ZL6lis3dhv" in first and first.index("_ZL6lis3dhv") < min(first.index(n) for n in first if "gpio_set" in n or "lines_low" in n)
    results["the display library gets the clock that was asked for, and the chip its divider"] = "lcd_div_num = divider(c.mhz);" in main_text and "speed = (HUB75_I2S_CFG::clk_speed)(c.mhz * 1000000);" in main_text
    results["the display library gets the refresh rate that was asked for"] = "speed, 0, c.phase, c.refresh, 8);" in (FW / "src/main.cpp").read_text()
    made = (fw / "config/sdkconfig.h").read_text()
    results["the main task has 8192 bytes of stack"] = "#define CONFIG_ESP_MAIN_TASK_STACK_SIZE 8192\n" in made
    results["a crash also writes to USB, the log does not"] = "#define CONFIG_ESP_CONSOLE_SECONDARY_USB_SERIAL_JTAG 1\n" in made and "esp_log_set_vprintf" in code("firmware.elf", "app_main")
    config = int(re.search(r"l32r\s+a\d+, .*\((\w+) <", code("firmware.elf", "esp_brownout_init"))[1], 16)  # its brownout_hal_config_t: threshold, enabled, ...
    data = subprocess.run([tool, "-s", f"--start-address={config}", f"--stop-address={config + 2}", fw / "firmware.elf"], capture_output=True, text=True, check=True).stdout
    results["brown-out reset on, at level 4 = 2.84 V"] = re.search(rf"^ {config:x} (\w+)", data, re.M)[1] == "0401"
    results["the program leaves the PSRAM alone"] = not re.search(r"<esp_psram_(init|chip_init|impl_enable)>:", everything)
    return all(results.values()), f"The program for {env}:\n" + "\n".join(f"{'ok    ' if good else 'WRONG '} {what}" for what, good in results.items())


def pins():
    r = subprocess.run([sys.executable, FW / "gen_pins.py", "--check"], capture_output=True, text=True)
    return r.returncode == 0, (r.stdout + r.stderr).strip()


built, passed, out = run(CORE)
print("rules as written:", out)
built, good, out = run(CORE, PORTAL_TEST, ["-DMATRIXPORTAL"])
passed &= good
print("rules for the Matrix Portal S3:", out)
with ThreadPoolExecutor(3) as pool:
    others = [pool.submit(f) for f in (library, pins, variants, question, upload_port, other_programs)] + [pool.submit(program, env) for env in PROGRAMS]
    results = list(pool.map(broken, FAULTS)) + list(pool.map(broken_portal, PORTAL_FAULTS))
with ThreadPoolExecutor(3) as pool:  # after the others: it measures time
    good_board, clock = pool.submit(devboard, CORE), pool.submit(clock_board)
    portals = [pool.submit(devboard, CORE, None, program) for program in PROGRAMS if program != "board"]
    boards = list(pool.map(broken_board, BOARD_FAULTS)) + list(pool.map(broken_portal_board, PORTAL_BOARD_FAULTS))
for name, caught, first in results:
    print(f"{'caught' if caught else 'MISSED'}  {name}: {first}")
missed = [name for name, caught, _ in results if not caught]
print(f"{len(results) - len(missed)} of {len(results)} planted faults caught")
for job in [*others, clock]:
    good, text = job.result()
    passed &= good
    print("\n" + text)
good, text = good_board.result()
passed &= good and all(caught for caught, _ in boards)
print("\ndevboard.py against a simulated board:\n" + text + "\n".join(line for _, line in boards))
for job in portals:
    good, text = job.result()
    passed &= good
    print("\ndevboard.py against a simulated Matrix Portal S3:\n" + text)
print("\nALL PROVED" if passed and not missed else "\nNOT PROVED")
sys.exit(bool(missed) or not passed)
