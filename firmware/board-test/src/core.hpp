// SPDX-License-Identifier: CERN-OHL-P-2.0
// Everything that decides something: limits, modes, commands. No hardware here, so test/test_core.cpp runs it on a computer.
#pragma once
#include <cctype>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>

namespace core {

constexpr const char *VERSION = "1.3";  // of this firmware, not of the board

// ---- Numbers. "Plan" = docs/prototype-test-plan.md, section 4. The others are our choice.
constexpr float MV_PER_A = 500;       // U7 and R18: 0.5 V per ampere
constexpr float SET_MAX_A = 2.1f;     // cap of the design
constexpr float FREE_A = 1.0f;        // plan: more only after "allow"
constexpr float TRIP_A = 2.3f;        // plan: dark above this average
constexpr float TRIP_LOCKED_A = 1.15f;  // the same without "allow"
constexpr float T6_MAX_A = 0.5f;      // plan
constexpr float T8_A = 1.5f;          // plan
constexpr float T9_A = 0.5f;          // plan
constexpr int WINDOW_MS = 100;        // "average" for the limit: 100 readings, 1 ms apart
constexpr int STEP_MS = 150;          // one brightness step; longer than WINDOW_MS, so each step is seen
constexpr int BASE_MS = 300;          // black picture before the first step
constexpr int HALF_MS = 500;          // T3, plan
constexpr int HANG_MS = 500;          // main loop silent for this long: dark
constexpr int FULL_MS = 30000;        // "t4 full" fills Wi-Fi channel 1 for the neighbours, so it ends by itself
constexpr int STATUS_MS = 1000;       // one status line, in every mode
constexpr int WATCH_MAX_S = 600;
constexpr int T1_LEVEL = 8;
constexpr int BRIGHT_LEVEL = 8;       // of 48 to 56: from here GPIO9 must have risen ...
constexpr float RISE_MV = 20;         // ... by 40 mA over black
constexpr float FULL_SCALE_MV = 3000;  // 6 A: impossible

enum class Trip : uint8_t { NONE, OVER, STUCK_HIGH, STUCK_LOW, HANG, NO_ADC, CRASH, SILENT };
inline const char *trip_text(Trip t) {
    switch (t) {
        case Trip::NONE: return "none";
        case Trip::OVER: return "panel current over the limit";
        case Trip::STUCK_HIGH: return "GPIO9 stuck at full scale";
        case Trip::STUCK_LOW: return "GPIO9 does not rise with the brightness (panel cable, U7, R18, R19?)";
        case Trip::HANG: return "main loop hung";
        case Trip::NO_ADC: return "GPIO9 cannot be read";
        case Trip::CRASH: return "crash";
        case Trip::SILENT: return "the computer went silent (watch)";
    }
    return "?";
}

// The ESP32 counts ms in 32 bits, and two tasks read the clock at slightly different times: never negative, safe at the wrap.
inline int32_t since(uint32_t now, uint32_t then) {
    int32_t d = (int32_t)(now - then);
    return d < 0 ? 0 : d;
}

// ---- Panel current
struct Cal {
    float offset_mv = 0;  // reading of GPIO9 at 0 A
    float scale = 1;      // true amperes / shown amperes
};
inline bool cal_ok(const Cal &c) { return std::fabs(c.offset_mv) <= 100 && c.scale >= 0.8f && c.scale <= 1.25f; }  // also false for NaN
inline float raw_a(float mv) { return mv / MV_PER_A; }
inline float cor_a(float mv, const Cal &c) { return (mv - c.offset_mv) * c.scale / MV_PER_A; }
// For limits: the larger one, so that a wrong calibration can never allow more current
inline float limit_a(float mv, const Cal &c) { return std::fmax(raw_a(mv), cor_a(mv, c)); }

struct Average {
    float ring[WINDOW_MS] = {}, sum = 0;
    int n = 0, at = 0;
    void add(float v) {
        sum += v - ring[at];
        ring[at] = v;
        at = (at + 1) % WINDOW_MS;
        if (n < WINDOW_MS) n++;
        if (at == 0) {  // remove rounding errors
            sum = 0;
            for (float x : ring) sum += x;
        }
    }
    bool full() const { return n == WINDOW_MS; }
    float mean() const { return n ? sum / n : 0; }
};

// ---- What the main loop wants from the hardware
enum class Tx : uint8_t { OFF, BURST, FULL };
enum class Sim : uint8_t { OFF, PANEL, STUCK };  // "test panel", "test stuck"
enum class Pic : uint8_t { NONE, BLACK, WHITE, RED, GREEN, BLUE, CHECKER, LINES };
// "t6 lines": each data line (R1 G1 B1 R2 G2 B2 = 0 to 5) has its own box, and each address line (A to D) its own white stripes,
// so that any open, joined or swapped line changes the picture. row = 0 to 15, in both halves.
inline bool line_lit(int line, int row, int x) { return x < 36 ? x / 6 == line : row >> (x - 36) / 7 & 1; }

struct Want {
    uint32_t epoch = 0;   // changes when the panel must be stopped and set up again
    Pic pic = Pic::NONE;  // NONE: panel lines still
    bool lit = false;     // OE belongs to the display. false: OE high
    bool six = false;     // T7
    bool led = false;     // D2
    bool net = false;     // T5 and T9 traffic
    int channel = 0;      // T9: only an access point on this Wi-Fi channel; 0 = any
    Tx tx = Tx::OFF;
    Sim sim = Sim::OFF;
    int level = 0;        // width of the OE pulse in clocks
    bool allowed = false;
    float base_mv = 0;    // GPIO9 with a black picture
    uint32_t changed = 0;  // time of the last change of lit or level
};

// ---- A development board has no panel: "test panel" lets GPIO9 follow the brightness, like a panel of 2.7 A.
// The real reading still counts if it is higher, and "allow" is refused, so even on a real board white stays under 1.0 A.
inline float sim_mv(const Want &w, float real) {
    if (w.sim == Sim::OFF) return real;
    if (w.sim == Sim::STUCK) return 0;
    const float share = !w.lit || w.pic <= Pic::BLACK ? 0 : w.pic == Pic::WHITE ? 1 : w.pic == Pic::CHECKER ? 0.5f : 0.33f;
    return std::fmax(real, (0.1f + 2.7f * share * w.level / 64) * MV_PER_A);
}

// ---- The guard. Runs every ms in its own task, not in the main loop.
struct Guard {
    Average avg;
    int bad = 0;
    Trip step(const Want &w, const Cal &cal, bool adc_ok, float mv, uint32_t now, uint32_t main_beat) {
        if (adc_ok) avg.add(mv);
        bad = adc_ok ? 0 : bad + 1;
        if (!w.lit) return Trip::NONE;
        if (since(now, main_beat) > HANG_MS) return Trip::HANG;
        if (bad > 20) return Trip::NO_ADC;
        if (!avg.full()) return Trip::NONE;
        const float m = avg.mean();
        if (m >= FULL_SCALE_MV) return Trip::STUCK_HIGH;
        if (limit_a(m, cal) > (w.allowed ? TRIP_A : TRIP_LOCKED_A)) return Trip::OVER;
        const bool bright = w.pic > Pic::BLACK && w.level >= BRIGHT_LEVEL;
        if (bright && since(now, w.changed) > WINDOW_MS + 20 && m < w.base_mv + RISE_MV) return Trip::STUCK_LOW;
        return Trip::NONE;
    }
};

// ---- Settings that survive a restart. No mode, no "allow" and no brightness among them.
enum Chip { SHIFTREG, FM6124, FM6126A, ICN2038S, MBI5124, DP3246, CHIPS };
constexpr const char *CHIP_NAMES[CHIPS] = {"shiftreg", "fm6124", "fm6126a", "icn2038s", "mbi5124", "dp3246"};
struct Stored {
    uint32_t version = 1;
    Cal cal;
    int board = 0;
    int chip = SHIFTREG;
    char ssid[33] = "", pass[65] = "";
};
inline bool stored_ok(const Stored &s) {
    return s.version == 1 && cal_ok(s.cal) && s.board >= 0 && s.board <= 99 && s.chip >= 0 && s.chip < CHIPS && !s.ssid[32] && !s.pass[64];
}

inline int max_level(int mhz) { return 64 - 2 * (mhz > 10 ? 8 : 4); }  // 64 columns less the pause at the latch (library defaults)
// setBrightness8() turns 0..255 back into clocks with (max * b) / 255. This is the smallest b that gives `level`.
inline uint8_t brightness(int level, int max) { return (uint8_t)((level * 255 + max - 1) / max); }

// ---- Start
enum class Reset : uint8_t { POWER, USB, SOFTWARE, CRASH, WATCHDOG, BROWNOUT, OTHER };
inline const char *reset_text(Reset r) {
    static const char *t[] = {"power-on-or-RESET", "USB", "software", "crash", "WATCHDOG", "BROWN-OUT", "other"};
    return t[(int)r];
}
struct Last {  // kept in RTC memory across a reset; only to say what happened
    uint32_t magic = 0;
    int mode = 0, level = 0;
    float amps = 0;
    Trip trip = Trip::NONE;
};
constexpr uint32_t LAST_MAGIC = 0x7e57c10c;

// ---- Modes
class Control {
  public:
    Want want;
    Stored st;
    bool save = false;  // the main loop writes `st` to flash and clears this
    char test = 0;      // 'h' hang, 'c' crash: to try the watchdog on purpose
    int mode = 0, mhz = 10, drive = 1;
    int refresh = 200;  // pictures per second, at least: asked of the display library
    bool phase = false, holding = false;
    bool real_board = false;  // U8 answers: this is our clock board
    uint16_t u8_id = 0;       // its register 7: 0xC481 for the VEML7700 at address 0x10
    int watch_s = 0;          // "watch": dark after this silence; 0 = off
    char ask = 0;             // 'i' info, 'p' pins: the main loop measures and answers
    float target = 0;
    char say[900] = "";

    // Always dark in T0, whatever the reason and whatever ran before
    void start(Reset why, const Last &last, uint32_t now) {
        enter(0, now);
        want.allowed = false;
        want.sim = Sim::OFF;
        watch_s = 0;
        shown = heard = now;
        int n = snprintf(say, sizeof say, "Start after %s. Dark, mode T0. Type help.", reset_text(why));
        if (why >= Reset::SOFTWARE && last.magic == LAST_MAGIC)
            snprintf(say + n, sizeof say - n, "\r\nBefore the restart: T%d, level %d, %.2f A, protection: %s.", last.mode, last.level, last.amps, trip_text(last.trip));
    }

    void tripped(Trip why, float amps, uint32_t now) {
        const int was = mode, lvl = want.level;
        enter(0, now);
        want.allowed = false;
        reached = 0;
        snprintf(say, sizeof say, "DARK: %s. Was T%d, level %d, %.2f A. \"allow\" is off again.", trip_text(why), was, lvl, amps);
    }

    // Called every 10 ms. `mv` is the average of the guard, `fresh` is false while there is none.
    void tick(float mv, bool fresh, uint32_t now) {
        if (watch_s && mode && since(now, heard) >= watch_s * 1000) return tripped(Trip::SILENT, raw_a(mv), now);
        if (want.tx == Tx::FULL && since(now, tx_since) >= FULL_MS) {
            want.tx = Tx::OFF;
            snprintf(say, sizeof say, "Radio off: \"full\" ends after 30 s.");
            return;
        }
        if (mode == 3) {
            if (since(now, want.changed) >= HALF_MS) {
                want.lit = !want.lit;
                want.changed = now;
            }
            return;
        }
        if (!climbing || !fresh) return;
        const float a = limit_a(mv, st.cal);
        if (want.level == 0) {
            if (since(now, want.changed) < BASE_MS) return;
            want.base_mv = mv;
        } else {
            if (since(now, want.changed) < STEP_MS) return;
            biggest = std::fmax(biggest, a - before);
        }
        before = a;
        const char *why = nullptr;
        if (a + biggest > target) why = "set current reached";  // one more step would pass it
        else if (want.level >= top) why = mode == 1 ? "black picture, open as far as T1 goes" : "FULL BRIGHTNESS, set current not reached";
        if (!why) {
            want.level++;
            want.changed = now;
            return;
        }
        climbing = false;
        holding = true;
        if (mode == 2 && want.pic == Pic::WHITE) reached = want.level;
        snprintf(say, sizeof say, "T%d holds level %d of %d at %.3f A: %s.", mode, want.level, max_level(mhz), a, why);
    }

    bool status_due(uint32_t now) {
        if (since(now, shown) < STATUS_MS) return false;
        shown = now;
        return true;
    }

    void button(uint32_t now) {
        const uint32_t h = heard;  // the button is not the computer
        char line[4];
        snprintf(line, sizeof line, "t%d", mode >= 8 ? 0 : mode + 1);  // T9 needs a channel
        if (mode == 3) enter(0, now);  // or t4 would only add the radio to T3, and the next press would do the same
        command(line, now);
        heard = h;
    }

    void command(const char *line, uint32_t now) {
        say[0] = 0;
        heard = now;  // any line, also a wrong one
        while (*line == ' ') line++;
        if (!strncasecmp(line, "wifi name ", 10)) return text(line + 10, st.ssid, 32, 1, now);
        if (!strncasecmp(line, "wifi pass ", 10)) return text(line + 10, st.pass, 64, 8, now);

        char buf[101], *w[5] = {}, *rest = nullptr;
        snprintf(buf, sizeof buf, "%s", line);
        for (char *p = buf; *p; p++) *p = (char)tolower((unsigned char)*p);
        int n = 0;
        for (char *p = strtok_r(buf, " ", &rest); p; p = strtok_r(nullptr, " ", &rest)) {
            if (n == 4) return no("too many words");
            w[n++] = p;
        }
        if (!n) return;
        auto is = [&](int i, const char *s) { return i < n && !strcmp(w[i], s); };

        if (is(0, "off") && n == 1) return go(0, now);
        if (w[0][0] == 't' && w[0][1] >= '0' && w[0][1] <= '9' && !w[0][2]) return start_mode(w[0][1] - '0', n, w, now);
        if (is(0, "help") && n == 1) return help();
        if ((is(0, "info") || is(0, "pins")) && n == 1) {
            ask = w[0][0];
            return;
        }
        if (is(0, "allow") && n == 1) {
            if (want.sim != Sim::OFF) return no("no allow with the simulated panel: restart first");
            want.allowed = true;
            return ok("White over 1.0 A is allowed until the next restart, \"forbid\" or protection");
        }
        float v = 0;
        const bool num = n == 2 && number(w[1], v), whole = num && v == std::floor(v);
        if (is(0, "watch")) {  // changes no picture, so it can be sent again and again as the sign of life
            if (!whole || v < 0 || v > WATCH_MAX_S) return no("watch 1 to 600 (seconds), or watch 0");
            watch_s = (int)v;
            return ok(watch_s ? "Watch on: dark if the computer sends no line for this long" : "Watch off");
        }
        // All that follows makes the panel dark first
        if (is(0, "forbid") && n == 1) {
            settings(now);
            want.allowed = false;
            return ok("Dark. White over 1.0 A is refused");
        }
        if (is(0, "clock")) {
            if (!whole || (v != 10 && v != 16 && v != 20)) return no("clock 10, 16 or 20");
            settings(now);
            mhz = (int)v;
            return ok("Dark. Clock set");
        }
        if (is(0, "refresh")) {
            if (!whole || (v != 60 && v != 200 && v != 500)) return no("refresh 60, 200 or 500");
            settings(now);
            refresh = (int)v;
            return ok("Dark. Refresh rate set");
        }
        if (is(0, "phase")) {
            if (n != 2 || (!is(1, "true") && !is(1, "false"))) return no("phase true or false");
            settings(now);
            phase = is(1, "true");
            return ok("Dark. clkphase set");
        }
        if (is(0, "drive")) {
            if (!whole || v < 0 || v > 3) return no("drive 0, 1, 2 or 3");
            settings(now);
            drive = (int)v;
            return ok("Dark. Drive strength set");
        }
        if (is(0, "chip") && n == 2) {
            for (int i = 0; i < CHIPS; i++)
                if (is(1, CHIP_NAMES[i])) {
                    settings(now);
                    st.chip = i;
                    return keep("Dark. Panel chip stored");
                }
            return no("chip shiftreg, fm6124, fm6126a, icn2038s, mbi5124 or dp3246");
        }
        if (is(0, "board")) {
            if (!whole || v < 1 || v > 99) return no("board 1 to 99");
            settings(now);
            st.board = (int)v;
            return keep("Dark. Board number stored");
        }
        if (is(0, "cal") && n == 3) {
            Cal c = st.cal;
            const bool off = is(1, "offset");
            if ((!off && !is(1, "scale")) || !number(w[2], off ? c.offset_mv : c.scale) || !cal_ok(c)) return no("cal offset -100 to 100 (mV), or cal scale 0.8 to 1.25");
            settings(now);
            st.cal = c;
            return keep("Dark. Calibration stored");
        }
        if (is(0, "wifi") && is(1, "clear") && n == 2) {
            settings(now);
            memset(st.ssid, 0, sizeof st.ssid);
            memset(st.pass, 0, sizeof st.pass);
            return keep("Dark. Wi-Fi name and password erased");
        }
        if (is(0, "test") && n == 2 && (is(1, "hang") || is(1, "crash"))) {
            test = w[1][0];
            return ok("Now the panel must go dark, and the board must restart in T0");
        }
        if (is(0, "test") && is(1, "panel") && n == 2) {
            if (real_board) return no("U8 answers, so this is a clock board: no simulated panel here");
            settings(now);
            want.allowed = false;
            want.sim = Sim::PANEL;
            return ok("Dark. SIMULATED PANEL until the next restart: gpio9 follows the brightness");
        }
        if (is(0, "test") && is(1, "stuck") && n == 2) {
            if (want.sim == Sim::OFF) return no("only after test panel");
            want.sim = Sim::STUCK;
            return ok("Simulated reading stuck at 0: a lit panel must go dark");
        }
        no("unknown command, type help");
    }

  private:
    bool climbing = false;
    int top = 0;
    int reached = 0;  // level that T2 held for white with these settings; 0 = none
    float before = 0, biggest = 0, reached_base = 0;
    uint32_t tx_since = 0, heard = 0, shown = 0;

    void enter(int m, uint32_t now) {
        const bool radio_stays = m >= 1 && m <= 5 && mode >= 1 && mode <= 5;
        Want w;
        w.epoch = want.epoch + 1;
        w.allowed = want.allowed;
        w.sim = want.sim;
        w.changed = now;
        if (radio_stays) w.tx = want.tx;
        if (mode == 2 && reached) reached_base = want.base_mv;
        want = w;
        mode = m;
        climbing = holding = false;
        before = biggest = target = 0;
    }
    void climb(Pic p, float amps) {
        want.pic = p;
        want.lit = true;
        climbing = true;
        target = amps;
        top = mode == 1 ? T1_LEVEL : max_level(mhz);
    }
    void settings(uint32_t now) {  // other settings, other current: T2 must search again
        enter(0, now);
        reached = 0;
    }
    void go(int m, uint32_t now) {
        enter(m, now);
        snprintf(say, sizeof say, "T%d.", m);
    }
    static bool number(const char *s, float &v) {
        if (!isdigit((unsigned char)*s) && *s != '-' && *s != '.') return false;
        char *end;
        const float x = strtof(s, &end);
        if (*end || !std::isfinite(x) || strpbrk(s, "xXeE")) return false;
        v = x;
        return true;
    }

    void start_mode(int m, int n, char **w, uint32_t now) {
        float amps = 0.5f;
        Pic color = Pic::WHITE;
        auto is = [&](int i, const char *s) { return i < n && !strcmp(w[i], s); };
        if (m == 2 || m == 5) {
            if (n > 1 && (!number(w[1], amps) || amps < 0.1f)) return no("the current: 0.1 to 2.1 (A)");
            if (amps > SET_MAX_A) return no("more than 2.1 A is not possible");
            if (amps > FREE_A && !want.allowed) return no("over 1.0 A only after the command allow");
            if (n > 2) {
                if (is(2, "red")) color = Pic::RED;
                else if (is(2, "green")) color = Pic::GREEN;
                else if (is(2, "blue")) color = Pic::BLUE;
                else if (!is(2, "white")) return no("white, red, green or blue");
            }
            if (n > 3) return no("too many words");
            go(m, now);
            if (m == 2) reached = 0;
            want.net = m == 5;
            climb(color, amps);
            if (m == 5 && !st.ssid[0]) snprintf(say, sizeof say, "T5. No Wi-Fi name stored, so without traffic.");
            return;
        }
        if (m == 3) {
            if (n > 1) return no("t3 takes no current: it uses the level that T2 found");
            if (!reached) return no("T3 needs a level that T2 has reached: first t2 with white, and wait for \"holds\"");
            const int level = reached;
            go(3, now);
            want.pic = Pic::WHITE;
            want.level = level;
            want.base_mv = reached_base;
            return;
        }
        if (m == 4) {
            Tx tx = Tx::BURST;
            if (is(1, "full")) tx = Tx::FULL;
            else if (is(1, "off")) tx = Tx::OFF;
            else if (n > 1 && !is(1, "burst")) return no("t4 burst, full or off");
            if (n > 2) return no("too many words");
            if (mode < 1 || mode > 5) enter(4, now);  // otherwise the picture stays, and only the radio changes
            want.tx = tx;
            tx_since = now;
            snprintf(say, sizeof say, "T%d with radio %s.", mode, tx == Tx::OFF ? "off" : tx == Tx::BURST ? "bursts of 1 ms" : "without pauses (ends after 30 s)");
            return;
        }
        if (m == 8) {
            bool white = false, led = false;
            for (int i = 1; i < n; i++) {
                if (is(i, "white")) white = true;
                else if (is(i, "led")) led = true;
                else if (!is(i, "black")) return no("t8 black or white, then led for D2");
            }
            if (white && !want.allowed) return no("white in T8 is 1.5 A: first the command allow");
            go(8, now);
            want.led = led;
            if (white) climb(Pic::WHITE, T8_A);
            else want.pic = Pic::BLACK, want.lit = true;
            return;
        }
        if (m == 9) {
            float ch = 0;
            if (n < 2 || !number(w[1], ch) || ch != std::floor(ch) || ch < 1 || ch > 11) return no("t9 and the channel of the access point (1 to 11), then black or white");
            if (n > 3 || (n == 3 && !is(2, "black") && !is(2, "white"))) return no("black or white");
            if (!st.ssid[0]) return no("T9 needs an access point: first wifi name and wifi pass");
            const bool white = is(2, "white");
            go(9, now);
            want.net = true;
            want.channel = (int)ch;
            if (white) climb(Pic::WHITE, T9_A);
            else want.pic = Pic::BLACK, want.lit = true;  // black never asks GPIO9 for a rise, so no panel is needed
            return;
        }
        const bool lines = m == 6 && is(1, "lines");
        if (n > 1 + lines) return no("this mode takes no such words");
        go(m, now);
        if (m == 1) climb(Pic::BLACK, 0.5f);
        if (m == 6) climb(lines ? Pic::LINES : Pic::CHECKER, T6_MAX_A);
        if (m == 7) want.six = true;  // lit stays false: OE high
    }

    void text(const char *s, char *to, size_t max, size_t min, uint32_t now) {
        const size_t n = strlen(s);
        if (n < min || n > max) return no("wrong length");
        settings(now);
        memset(to, 0, max + 1);
        memcpy(to, s, n);
        keep("Dark. Stored");
    }
    void ok(const char *s) { snprintf(say, sizeof say, "%s.", s); }
    void no(const char *s) { snprintf(say, sizeof say, "REFUSED: %s.", s); }
    void keep(const char *s) {
        save = true;
        ok(s);
    }
    void help() {
        snprintf(say, sizeof say,
                 "t0 or off: dark | t1 black | t2 [A] [white|red|green|blue] | t3 black/white at the level of t2\r\n"
                 "t4 [burst|full|off] radio, full for 30 s, also with t1 t2 t3 t5 | t5 [A] long run | t6 checkerboard, t6 lines | t7 six lines, dark\r\n"
                 "t8 [black|white] [led] light sensors | t9 CHANNEL [black|white] Wi-Fi signal | allow, forbid: white over 1.0 A\r\n"
                 "clock 10|16|20 | refresh 60|200|500 | phase false|true | drive 0-3 | chip NAME\r\n"
                 "stored: cal offset MV | cal scale X | board N | wifi name NAME | wifi pass PASSWORD | wifi clear\r\n"
                 "watch SECONDS: dark if the computer sends no line for so long; watch 0: off, as after each start\r\n"
                 "info | pins | test hang | test crash: the panel must go dark\r\n"
                 "test panel, test stuck: only for a development board without a panel");
    }
};

// ---- USER button: a press counts after 30 ms, and only after the button was seen open. A button stuck at the start does nothing.
struct Button {
    bool armed = false;
    int same = 0;
    bool last = false;
    bool step(bool down) {  // every 10 ms; true once for each press
        same = down == last ? same + 1 : 0;
        last = down;
        if (same < 3) return false;
        if (!down) armed = true;
        const bool press = down && armed;
        if (down) armed = false;
        return press;
    }
};

// ---- Serial line
struct LineReader {
    char line[101] = "";
    int n = 0;
    bool too_long = false;
    bool push(char c) {  // true when `line` is complete
        if (c == '\r' || c == '\n') {
            const bool ok = n > 0 && !too_long;
            line[too_long ? 0 : n] = 0;
            n = 0;
            too_long = false;
            return ok;
        }
        if (c == 8 || c == 127) {
            if (n) n--;
        } else if ((unsigned char)c >= 32) {
            if (n < 100) line[n++] = c;
            else too_long = true;
        }
        line[n] = 0;
        return false;
    }
    bool secret() const { return n > 10 && !strncasecmp(line, "wifi pass ", 10); }  // do not echo
};

// ---- U8, VEML7700. Vishay 84286 rev 1.8: 0.0042 lx per count at gain 2 and 800 ms; twice that for half the gain or time.
// U6 at GPIO2. One value = the mean of 25 readings, 4 ms apart: ten periods of a lamp's flicker at 100 Hz, twelve at 120 Hz.
// Range 0 = 0 dB (small error, to about 0.95 V), range 1 = 12 dB. The highest reading decides, not the mean: the peaks of the flicker must fit too.
constexpr int ALS_N = 25;
constexpr int ALS_EVERY_MS = 4;
constexpr float ALS_UP_MV = 800;
constexpr float ALS_DOWN_MV = 600;  // the gap: more than the 50 mV error of 12 dB, and than the peaks that 25 readings can miss
struct LightMean {
    int range = 0, n = 0;
    float sum = 0, top = 0, mv = 0;  // mv: the last whole value
    // Every ms. `read(range, raw)` reads the pin in this range, false if it failed; `volts(range, raw)` gives mV by the calibration of this range
    template <class Read, class Volts>
    void step(uint32_t tick, Read read, Volts volts) {
        if (tick % ALS_EVERY_MS) return;
        int raw = 0;
        if (!read(range, raw)) return again(range);
        const float v = volts(range, raw);
        if (range == 0 && v >= ALS_UP_MV) return again(1);
        sum += v;
        top = std::fmax(top, v);
        if (++n < ALS_N) return;
        mv = sum / n;
        again(range == 1 && top < ALS_DOWN_MV ? 0 : range);
    }

  private:
    void again(int r) { range = r, n = 0, sum = top = 0; }
};

struct LuxRange {
    uint16_t conf;  // ALS_GAIN bits 12:11, ALS_IT bits 9:6
    float lx;
};
constexpr int LUX_RANGES = 6;
constexpr LuxRange LUX[LUX_RANGES] = {
    {2 << 11, 0.0042f * 128},           // gain 1/8, 100 ms: to 35,000 lx
    {3 << 11, 0.0042f * 64},            // gain 1/4, 100 ms
    {0 << 11, 0.0042f * 16},            // gain 1, 100 ms
    {1 << 11, 0.0042f * 8},             // gain 2, 100 ms
    {1 << 11 | 2 << 6, 0.0042f * 2},    // gain 2, 400 ms
    {1 << 11 | 3 << 6, 0.0042f},        // gain 2, 800 ms: to 275 lx
};
inline int next_range(int r, uint16_t counts) {
    if (counts > 10000 && r > 0) return r - 1;
    if (counts < 1000 && r < LUX_RANGES - 1) return r + 1;
    return r;
}
inline float lux(int r, uint16_t counts) {
    const float x = counts * LUX[r].lx;
    // Vishay's application note 84323: correction above 1000 lx
    return x <= 1000 ? x : (((6.0135e-13f * x - 9.3924e-9f) * x + 8.1488e-5f) * x + 1.0023f) * x;
}

// ---- The lines that devboard.py reads. Here, so that test/fake_board.cpp prints the same.
struct Shown {  // measured by the hardware side
    uint32_t t = 0;
    float mv = 0, als = 0, lux = -1, chip = 0;
    bool online = false;
    int rssi = 0, channel = 0;
    uint8_t ap[2] = {};  // the end of the access point's address: is it still the same one?
};
inline void status_line(char *to, size_t size, const Control &c, const Shown &s, Reset why) {
    char light[16] = "none", signal[16] = "-", ap[24] = "";
    if (s.lux >= 0) snprintf(light, sizeof light, "%.2f", s.lux);
    if (s.online) snprintf(signal, sizeof signal, "%d", s.rssi), snprintf(ap, sizeof ap, " ap=%d/%02x%02x", s.channel, s.ap[0], s.ap[1]);
    static const char *tx[] = {"", "+burst", "+full"};
    snprintf(to, size, "t=%lu board=%d T%d%s %s level=%d/%d gpio9=%.0fmV raw=%.3fA cor=%.3fA%s als=%.0fmV lux=%s chip=%.0fC wifi=%sdBm%s reset=%s\r\n", (unsigned long)(s.t / 1000), c.st.board,
             c.mode, tx[(int)c.want.tx], !c.want.lit ? "dark" : c.holding ? "holds" : c.mode == 3 || c.mode >= 8 ? "lit" : "climbs", c.want.level, max_level(c.mhz), s.mv, raw_a(s.mv),
             cor_a(s.mv, c.st.cal), c.want.sim != Sim::OFF ? " SIMULATED" : "", s.als, light, s.chip, signal, ap, reset_text(why));
}
struct Pins {
    float clk_mhz = 0, r1_mhz = 0, oe_low = 0;  // oe_low: % of the time
    bool inverted = false;
    int drive = 0;
};
inline void pins_line(char *to, size_t size, const Pins &p) {
    snprintf(to, size, "pins: clk=%.2fMHz r1=%.2fMHz oe_low=%.1f%% phase=%s drive=%d\r\n", p.clk_mhz, p.r1_mhz, p.oe_low, p.inverted ? "true" : "false", p.drive);
}
// What the bootloader found in the OE pin's routing register before it wrote it: did OE stay high through the restart?
constexpr uint32_t OE_HELD = 0x500, OE_RESET = 0x100, OE_LCD = 140;
inline const char *oe_text(uint32_t route) {
    if (route == OE_HELD) return "held";       // still ours: never left the high level
    if (route == OE_RESET) return "pin-reset";  // the chip released the pin: R5 held it
    if ((route & 0x1ff) == OE_LCD) return "LEFT-WITH-DISPLAY";
    return "unknown";
}
inline void info_line(char *to, size_t size, const Control &c, Reset why, uint32_t route, const uint8_t *mac, unsigned flash_mb, int psram_mb) {
    char u8[8] = "none";
    if (c.real_board) snprintf(u8, sizeof u8, "0x%04X", c.u8_id);
    snprintf(to, size, "info: version=%s board=%d mac=%02x:%02x:%02x:%02x:%02x:%02x flash=%uMB psram=%dMB chip=%s refresh=%d cal=%.3fmV*%.3f u8=%s reset=%s oe_restart=%s\r\n", VERSION, c.st.board, mac[0], mac[1], mac[2],
             mac[3], mac[4], mac[5], flash_mb, psram_mb, CHIP_NAMES[c.st.chip], c.refresh, c.st.cal.offset_mv, c.st.cal.scale, u8, reset_text(why), oe_text(route));
}

}  // namespace core
