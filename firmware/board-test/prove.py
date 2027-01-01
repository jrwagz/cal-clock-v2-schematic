#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# ///
"""Everything that can be proved without a board, in about 40 seconds. Run build.sh first: it fetches the library and makes the program.

1. The tests of src/core.hpp, then again with one safety rule broken at a time: each time a test must fail.
2. The library's own drawing code, with a simulated panel behind it.
3. The pins in pins.h against the board file. In 1 also the I2C addresses, from the wiring of U9 and BOM.md.
4. The finished program: OE goes high first in the bootloader, in a crash and in a software restart; it fits every quad-flash module.
5. devboard.py against a simulated development board: it must pass a good one and fail faulty ones.
"""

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


def run(core):
    """(built, passed, last lines)"""
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "src").mkdir(), (d / "test").mkdir()
        (d / "src/core.hpp").write_text(core)
        (d / "test/t.cpp").write_text(TEST)
        cc = subprocess.run(["c++", "-std=c++17", "-Wall", "-Wextra", "-I", FW / "test", *(f"-DWIRED_{part}={n}" for part, n in WIRED.items()), "-o", d / "t", d / "test/t.cpp"], capture_output=True, text=True)
        if cc.returncode:
            return False, False, cc.stderr[-600:]
        try:
            r = subprocess.run([d / "t"], capture_output=True, text=True, timeout=30)
        except subprocess.TimeoutExpired:
            return True, False, "no end within 30 s"
        return True, r.returncode == 0, r.stdout.strip()


def broken(fault):
    name, old, new = fault
    assert CORE.count(old) == 1, f"{name}: text found {CORE.count(old)} times"
    built, passed, out = run(CORE.replace(old, new))
    first = next((line for line in out.splitlines() if "FAILED" in line), out[-200:])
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


def devboard(core, must_fail=None):
    """Run devboard.py against test/fake_board.cpp made with this core.hpp. It has its own clock, 10 times faster."""
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "src").mkdir(), (d / "test").mkdir()
        (d / "src/core.hpp").write_text(core)
        (d / "test/f.cpp").write_text((FW / "test/fake_board.cpp").read_text())
        subprocess.run(["c++", "-std=c++17", "-w", "-I", FW / "test", "-o", d / "fake", d / "test/f.cpp"], check=True)
        r = subprocess.run([FW / "devboard.py", "--fake", d / "fake"], capture_output=True, text=True, timeout=120)
    if must_fail:
        return r.returncode != 0 and f"FAIL  {must_fail}:" in r.stdout, r.stdout
    return r.returncode == 0 and "FAIL" not in r.stdout, r.stdout + r.stderr


def broken_board(fault):
    name, check, old, new = fault
    assert CORE.count(old) == 1, f"{name}: text found {CORE.count(old)} times"
    good, text = devboard(CORE.replace(old, new), check)
    if "nobody asked for" in name:
        good = good and text.count("FAIL") == 1 and "the board restarted by itself: crash" in text
    return good, f"{'caught' if good else 'MISSED'}  devboard.py: {name}"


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


def program():
    """Read the compiled code: what runs first?"""
    tool = str(BUILD / "pio/packages/toolchain-xtensa-esp-elf/bin/xtensa-esp32s3-elf-objdump")

    def code(elf, name):
        out = subprocess.run([tool, "-d", f"--disassemble={name}", BUILD / "fw/board" / elf], capture_output=True, text=True, check=True).stdout
        return out[out.index(f"<{name}>:") :]

    def calls(text):
        return re.findall(r"call\d+\s+\w+ <(\w+)>", text)

    def oe_first(text):
        """Before any call: GPIO_OUT_W1TS, GPIO_ENABLE_W1TS and GPIO_FUNC21_OUT_SEL, then the buzzer low: GPIO_OUT_W1TC, GPIO_ENABLE_W1TS and GPIO_FUNC2_OUT_SEL."""
        head = re.split(r"\bcallx?\d+\b", text)[0]
        base, stores = {}, []
        for op, reg, rest in re.findall(r"\t(\S+)\s+(a\d+), (.*)", head):
            if op == "l32r":
                base[reg] = int(m[1], 16) if (m := re.search(r"\((\w+) <", rest)) else None
            elif op.startswith("s32i"):
                to, offset = rest.split(", ")
                if base.get(to):
                    stores.append(base[to] + int(offset, 0))
            elif not op.startswith(("s", "b", "memw")) or op.startswith(("sl", "sr", "sub", "sext")):
                base.pop(reg, None)
        buzzer = [s for s in stores[3:] if 0x60004000 <= s < 0x60005000]
        return stores[:3] == [0x60004008, 0x60004024, 0x600045A8] and buzzer[:3] == [0x6000400C, 0x60004024, 0x6000455C]

    everything = subprocess.run([tool, "-d", BUILD / "fw/board/firmware.elf"], capture_output=True, text=True, check=True).stdout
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
    for name in ("bootloader.bin", "firmware.bin"):  # ESP-IDF refuses to start if the flash is smaller than the size in this header
        head = (BUILD / "fw/board" / name).read_bytes()[:4]
        results[f"{name}: for 4 MB flash or more, not octal"] = head[0] == 0xE9 and head[2] <= 3 and head[3] >> 4 == 2
    main_text = (FW / "src/main.cpp").read_text()
    results["U8 and U9 are opened at the addresses of core.hpp, at 100 kHz"] = re.findall(r"scl_speed_hz = (\w+)", main_text) == ["100000"] and re.findall(r"device_address = (\w+);(?:(?!device_address).)*?&(\w+)\)\);", main_text, re.S) == [("U8_ADDRESS", "veml"), ("U9_ADDRESS", "u9")]
    results["the display library gets the clock that was asked for, and the chip its divider"] = "lcd_div_num = divider(c.mhz);" in main_text and "speed = (HUB75_I2S_CFG::clk_speed)(c.mhz * 1000000);" in main_text
    results["the display library gets the refresh rate that was asked for"] = "speed, 0, c.phase, c.refresh, 8);" in (FW / "src/main.cpp").read_text()
    made = (BUILD / "fw/board/config/sdkconfig.h").read_text()
    results["the main task has 8192 bytes of stack"] = "#define CONFIG_ESP_MAIN_TASK_STACK_SIZE 8192\n" in made
    results["a crash also writes to USB, the log does not"] = "#define CONFIG_ESP_CONSOLE_SECONDARY_USB_SERIAL_JTAG 1\n" in made and "esp_log_set_vprintf" in code("firmware.elf", "app_main")
    config = int(re.search(r"l32r\s+a\d+, .*\((\w+) <", code("firmware.elf", "esp_brownout_init"))[1], 16)  # its brownout_hal_config_t: threshold, enabled, ...
    data = subprocess.run([tool, "-s", f"--start-address={config}", f"--stop-address={config + 2}", BUILD / "fw/board/firmware.elf"], capture_output=True, text=True, check=True).stdout
    results["brown-out reset on, at level 4 = 2.84 V"] = re.search(rf"^ {config:x} (\w+)", data, re.M)[1] == "0401"
    results["the program leaves the PSRAM alone"] = not re.search(r"<esp_psram_(init|chip_init|impl_enable)>:", everything)
    return all(results.values()), "\n".join(f"{'ok    ' if good else 'WRONG '} {what}" for what, good in results.items())


def pins():
    r = subprocess.run([sys.executable, FW / "gen_pins.py", "--check"], capture_output=True, text=True)
    return r.returncode == 0, (r.stdout + r.stderr).strip()


built, passed, out = run(CORE)
print("rules as written:", out)
with ThreadPoolExecutor(3) as pool:
    others = [pool.submit(f) for f in (library, program, pins, variants, question)]
    results = list(pool.map(broken, FAULTS))
with ThreadPoolExecutor(3) as pool:  # after the others: it measures time
    good_board, clock = pool.submit(devboard, CORE), pool.submit(clock_board)
    boards = list(pool.map(broken_board, BOARD_FAULTS))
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
print("\nALL PROVED" if passed and not missed else "\nNOT PROVED")
sys.exit(bool(missed) or not passed)
