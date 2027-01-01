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

// PORTAL: the Adafruit Matrix Portal S3 drives a real panel. No current sensor, no buzzer, no U9, no D2.
// Its bench program (pins_matrixportal_bench.h) never lights a panel, so there every rule is the one of our own board.
#if defined(MATRIXPORTAL_BENCH)
constexpr bool PORTAL = false;
#define PROGRAM "matrixportal_bench"
#define WHERE "PORTAL-BENCH, no panel: "
#elif defined(MATRIXPORTAL)
constexpr bool PORTAL = true;
#define PROGRAM "matrixportal"
#define WHERE "PORTAL "
#else
constexpr bool PORTAL = false;
#define WHERE ""
#endif

constexpr const char *VERSION = "1.6";  // of this firmware, not of the board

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
// Without a current sensor only the brightness limits the current. The OE pulse is level / 64 of the time at most, so the panel takes at most
// WORST_IDLE_A + WORST_PEAK_A x level / 64: 0.45 A at level 5, and after "allow" 2.05 A at level 32.
constexpr float WORST_PEAK_A = 3.8f;  // plan, M2
constexpr float WORST_IDLE_A = 0.15f;  // assumed: "black" on the meter must not be more
constexpr int FREE_LEVEL = 5, MOST_LEVEL = 32;
static_assert(WORST_IDLE_A + WORST_PEAK_A * FREE_LEVEL / 64 < 0.5f && WORST_IDLE_A + WORST_PEAK_A * MOST_LEVEL / 64 < SET_MAX_A);
#define NO_SENSOR "NO CURRENT SENSOR: only your meter protects the panel"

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

// ---- Buzzer BZ1 on GPIO2, through Q1. Its coil takes 0.2 A while the pin is high, so the pin never belongs to the program:
// the chip's RMT unit plays 40 waves from its own memory, counts the repeats, and stops low when the count is reached.
// Nobody has to stop it. A longer tone is a chain of such pieces; if the main loop hangs, the next one does not come.
constexpr int TONE_HZ = 2700, TONE_MIN_HZ = 2000, TONE_MAX_HZ = 4000;
constexpr float TONE_MAX_S = 600;      // M13: 10 minutes
constexpr uint32_t TONE_PIECE_MS = 5000;
constexpr uint32_t TONE_WAVES = 40;    // the memory holds 48 with the end mark
struct Tone {
    uint32_t half_us, repeats;
    uint32_t us() const { return repeats * TONE_WAVES * 2 * half_us; }
};
inline Tone tone_of(int hz, uint32_t ms) {
    hz = hz < TONE_MIN_HZ ? TONE_MIN_HZ : hz > TONE_MAX_HZ ? TONE_MAX_HZ : hz;
    const uint32_t half = (500000 + hz / 2) / hz, block = TONE_WAVES * 2 * half;
    const uint32_t n = (std::min(ms, TONE_PIECE_MS) * 1000 + block / 2) / block;
    return {half, n < 1 ? 1 : n};
}

// ---- Motion sensor U9, ST LIS2DW12. Pages: data sheet DS11811 rev 9.
constexpr uint8_t U8_ADDRESS = 0x10;
constexpr uint8_t U9_ADDRESS = 0x19;  // p. 28: SA0 high. It is open, and pulled up inside (p. 4)
constexpr uint8_t U9_WHO_AM_I = 0x0F, U9_ID = 0x44;  // p. 35
constexpr uint8_t U9_OUT_X_L = 0x28;  // p. 43: X, Y, Z, low byte first
constexpr float U9_G = 0.000244f / 4;  // p. 6: 0.244 mg per step at +/-2 g; p. 43: 14 bits, at the left of 16
struct Reg {
    uint8_t reg, value;
};
constexpr int U9_REGS = 9, TAP_START = 9;
// tap: 1 to 31, in steps of 2 g / 32 = 62.5 mg (5 bits at a full scale of 2 g, p. 45; the step itself is not in the data sheet)
inline void u9_setup(int tap, Reg *to) {
    const uint8_t t = (uint8_t)(tap & 31);
    const Reg all[U9_REGS] = {
        {0x20, 0},             // CTRL1, p. 36: stopped while we change it
        {0x21, 0x0C},          // CTRL2, p. 37: both bytes of a reading belong together (BDU); the address counts up
        {0x22, 0},             // CTRL3, p. 38: INT1 push-pull, a pulse, active high
        {0x23, 0x40},          // CTRL4, p. 39: a single tap goes to INT1, nothing else
        {0x25, 0x04},          // CTRL6, p. 41: +/-2 g, low noise
        {0x30, t},             // TAP_THS_X, p. 45
        {0x31, t},             // TAP_THS_Y, p. 46
        {0x32, (uint8_t)(0xE0 | t)},  // TAP_THS_Z, p. 46: taps on X, Y and Z
        {0x33, 0x0E},          // INT_DUR, p. 47, at 400 Hz: a shock of at most 40 ms, then 30 ms of quiet
    };
    for (int i = 0; i < U9_REGS; i++) to[i] = all[i];
}
constexpr Reg U9_GO[2] = {
    {0x3F, 0x20},  // CTRL7, p. 55: interrupts on
    {0x20, 0x74},  // CTRL1, p. 36: 400 Hz, high performance
};
inline void u9_g(const uint8_t *six, float *g) {
    for (int i = 0; i < 3; i++) g[i] = (int16_t)(six[2 * i] | six[2 * i + 1] << 8) * U9_G;
}
constexpr Reg U9_RELEASED = {0x22, 0x28};  // CTRL3, p. 38: INT1 open-drain and active low, so at rest U9 lets go of the line. For "joints"
// The axis of U9 that points up: at rest it shows +1 g or -1 g. "?" while it is tilted or shaken.
inline const char *up_of(const float *g) {
    static const char *names[] = {"+X", "-X", "+Y", "-Y", "+Z", "-Z"};
    for (int i = 0; i < 3; i++)
        if (std::fabs(g[i]) >= 0.8f && std::fabs(g[i]) <= 1.2f) return names[2 * i + (g[i] < 0)];
    return "?";
}
inline const char *u9_text(int id) {  // id: register 0x0F, -1 = no answer
    if (id == U9_ID) return "";
    return id < 0 ? "U9 (motion sensor) does not answer: no position and no taps, all else works. Normal on a board without it."
                  : "U9 has the WRONG IDENTITY (not 0x44): not used, so no position and no taps, all else works. Wrong part, or a bad joint.";
}
// Pulses on MOTION_INT. The buzzer shakes the board: while it sounds, and shortly after, a pulse is no tap.
constexpr uint32_t DEAF_MS = 300;  // our choice
struct Ear {
    volatile uint32_t taps = 0, during = 0, ended = 0;
    volatile bool sounds = false, sounded = false;
    void tone(bool on, uint32_t now) {
        if (sounds && !on) {
            ended = now;
            sounded = true;
        }
        sounds = on;
    }
    void pulse(uint32_t now) {
        if (sounds || (sounded && since(now, ended) < (int)DEAF_MS)) during = during + 1;
        else taps = taps + 1;
    }
};

// ---- What the main loop wants from the hardware
enum class Tx : uint8_t { OFF, BURST, FULL };
enum class Sim : uint8_t { OFF, PANEL, STUCK };  // "test panel", "test stuck"
enum class Pic : uint8_t { NONE, BLACK, WHITE, RED, GREEN, BLUE, CHECKER, LINES, CLOCK, THREE };
// "t6 lines": each data line (R1 G1 B1 R2 G2 B2 = 0 to 5) has its own box, and each address line (A to D) its own white stripes,
// so that any open, joined or swapped line changes the picture. row = 0 to 15, in both halves.
inline bool line_lit(int line, int row, int x) { return x < 36 ? x / 6 == line : row >> (x - 36) / 7 & 1; }

// "t6 clock": a fixed clock face. "t6 three": a large digit, small letters and a thin line, three times side by side, 18 LEDs (45 mm) apart.
struct Glyph {
    char c;
    uint8_t row[7];  // 5 wide, bit 4 = left
};
constexpr Glyph FONT[] = {
    {'0', {14, 17, 17, 17, 17, 17, 14}}, {'1', {4, 12, 4, 4, 4, 4, 14}},      {'2', {14, 17, 1, 2, 4, 8, 31}},     {'3', {14, 17, 1, 6, 1, 17, 14}},
    {'8', {14, 17, 17, 14, 17, 17, 14}}, {':', {0, 4, 4, 0, 4, 4, 0}},        {'A', {14, 17, 17, 31, 17, 17, 17}}, {'D', {30, 17, 17, 17, 17, 17, 30}},
    {'E', {31, 16, 16, 30, 16, 16, 31}}, {'N', {17, 25, 21, 19, 17, 17, 17}}, {'P', {30, 17, 17, 30, 16, 16, 16}}, {'S', {15, 16, 16, 14, 1, 1, 30}},
    {'W', {17, 17, 17, 21, 21, 21, 10}}, {'Y', {17, 17, 10, 4, 4, 4, 4}},
};
inline bool text_lit(const char *s, int size, int x, int y) {  // x, y from the left top corner of the text; size 2: strokes 2 LEDs wide
    if (x < 0 || y < 0 || y >= 7 * size || x >= (int)strlen(s) * 6 * size) return false;
    const int column = x / size % 6;  // the sixth is the gap
    for (const Glyph &g : FONT)
        if (g.c == s[x / size / 6]) return column < 5 && g.row[y / size] >> (4 - column) & 1;
    return false;
}
inline bool face_lit(Pic pic, int x, int y) {
    if (pic == Pic::CLOCK) return text_lit("10:28", 2, x - 3, y) || text_lit("WEDNESDAY", 1, x - 5, y - 16) || text_lit("SEP 30", 1, x - 14, y - 24);
    if (x < 5 || x >= 59) return false;
    x = (x - 5) % 18;
    return text_lit("8", 2, x - 4, y) || text_lit("WED", 1, x, y - 16) || (y == 27 && x < 17);
}
struct Ink {
    const char *name;
    uint8_t rgb[3];
    float share;  // of the current of white
};
// Amber: chosen by calculation, never seen on a panel. The library makes 36 % of the full green from 170.
constexpr Ink INKS[] = {{"white", {255, 255, 255}, 1}, {"red", {255, 0, 0}, 1 / 3.f}, {"green", {0, 255, 0}, 1 / 3.f}, {"blue", {0, 0, 255}, 1 / 3.f}, {"amber", {255, 170, 0}, 0.45f}};
inline float face_share(Pic pic, const Ink &ink) {  // of the current of a white panel
    int lit = 0;
    for (int i = 0; i < 2048; i++) lit += face_lit(pic, i % 64, i / 64);
    return ink.share * lit / 2048;
}
template <class P> void draw_face(P &panel, Pic pic, const Ink &ink) {
    for (int y = 0; y < 32; y++)
        for (int x = 0; x < 64; x++)
            if (face_lit(pic, x, y)) panel.drawPixelRGB888(x, y, ink.rgb[0], ink.rgb[1], ink.rgb[2]);
}

struct Want {
    uint32_t epoch = 0;   // changes when the panel must be stopped and set up again
    Pic pic = Pic::NONE;  // NONE: panel lines still
    int ink = 0;          // colour of CLOCK and THREE: place in INKS
    float share = 0;      // their part of the current of a white panel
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
    int tone_hz = 0;       // buzzer; 0 = silent
    uint32_t tone_ms = 0, tone_id = 0;  // this piece, and its number: a new number is a new order to the hardware
};

// ---- A development board has no panel: "test panel" lets GPIO9 follow the brightness, like a panel of 2.7 A.
// The real reading still counts if it is higher, and "allow" is refused, so even on a real board white stays under 1.0 A.
inline float sim_mv(const Want &w, float real) {
    if (w.sim == Sim::OFF) return real;
    if (w.sim == Sim::STUCK) return 0;
    const float share = !w.lit || w.pic <= Pic::BLACK ? 0 : w.pic == Pic::WHITE ? 1 : w.pic == Pic::CHECKER ? 0.5f : w.pic >= Pic::CLOCK ? w.share : 0.33f;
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
        if (PORTAL) return Trip::NONE;  // nothing to measure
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

inline int divider(int mhz) { return 160 / mhz; }  // of the 160 MHz in the chip: 20, 16, 10 or 8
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
    int u9_id = -1;           // register 0x0F of U9, -1 = no answer
    int tap = TAP_START;      // threshold of a tap
    uint32_t tap_id = 0;      // changes when U9 must be set up again and the count starts at 0
    int watch_s = 0;          // "watch": dark after this silence; 0 = off
    char ask = 0;             // 'i' info, 'p' pins, 'j' joints: the main loop measures and answers
    uint8_t level_set = 0;    // PORTAL: the brightness of every picture, "level"
    float target = 0;
    char say[960] = "";

    // Always dark in T0, whatever the reason and whatever ran before
    void start(Reset why, const Last &last, uint32_t now) {
        enter(0, now);
        want.allowed = false;
        want.sim = Sim::OFF;
        watch_s = 0;
        shown = heard = now;
        int n = snprintf(say, sizeof say, "Start after %s. Dark, mode T0. Type help.", reset_text(why));
        if (PORTAL) {
            level_set = FREE_LEVEL;
            n += snprintf(say + n, sizeof say - n, "\r\n" NO_SENSOR ". Level 1 to %d; up to %d after \"allow\".", FREE_LEVEL, MOST_LEVEL);
            if (why >= Reset::SOFTWARE && last.magic == LAST_MAGIC) snprintf(say + n, sizeof say - n, "\r\nBefore the restart: T%d, level %d, protection: %s.", last.mode, last.level, trip_text(last.trip));
            return;
        }
        if (why >= Reset::SOFTWARE && last.magic == LAST_MAGIC)
            snprintf(say + n, sizeof say - n, "\r\nBefore the restart: T%d, level %d, %.2f A, protection: %s.", last.mode, last.level, last.amps, trip_text(last.trip));
    }

    void tripped(Trip why, float amps, uint32_t now) {
        const int was = mode, lvl = want.level;
        enter(0, now);
        want.allowed = false;
        reached = 0;
        if (PORTAL) {
            level_set = FREE_LEVEL;
            return (void)snprintf(say, sizeof say, "DARK: %s. Was T%d, level %d. \"allow\" is off again.", trip_text(why), was, lvl);
        }
        snprintf(say, sizeof say, "DARK: %s. Was T%d, level %d, %.2f A. \"allow\" is off again.", trip_text(why), was, lvl, amps);
    }

    // Called every 10 ms. `mv` is the average of the guard, `fresh` is false while there is none.
    void tick(float mv, bool fresh, uint32_t now) {
        if (watch_s && mode && since(now, heard) >= watch_s * 1000) return tripped(Trip::SILENT, raw_a(mv), now);
        if (want.tone_hz && since(now, tone_since) >= (int)want.tone_ms) {
            if (tone_left) {
                piece(now);
            } else {
                want.tone_hz = 0;
                snprintf(say, sizeof say, "Tone ended.");
            }
        }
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
        if (PORTAL) return rise(now);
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
        else if (want.level >= top) why = mode == 1 ? "black picture, open as far as T1 goes" : top < max_level(mhz) ? "a coloured clock picture goes no further" : "FULL BRIGHTNESS, set current not reached";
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
        if (PORTAL && (is(0, "joints") || is(0, "tone") || is(0, "tap") || is(0, "cal") || is(1, "panel") || is(1, "stuck"))) return no("not on this board");
        if (PORTAL && is(0, "level")) return set_level(n, w, now);
        if (is(0, "joints") && n == 1) {
            if (!real_board) return no("U8 does not answer, so this may be a development board: it has none of our resistors, and nobody knows what hangs on its pins. Nothing judged, no pin touched");
            if (mode || want.lit || want.tone_hz) return no("joints only in T0 and without a tone: type t0 first");
            ask = 'j';
            return;
        }
        if (is(0, "allow") && n == 1) {
            if (want.sim != Sim::OFF) return no("no allow with the simulated panel: restart first");
            want.allowed = true;
            if (PORTAL) return ok("Level 6 to 32 is allowed until the next restart or \"forbid\". Watch the meter");
            return ok("White over 1.0 A is allowed until the next restart, \"forbid\" or protection");
        }
        float v = 0;
        const bool num = n == 2 && number(w[1], v), whole = num && v == std::floor(v);
        if (is(0, "watch")) {  // changes no picture, so it can be sent again and again as the sign of life
            if (!whole || v < 0 || v > WATCH_MAX_S) return no("watch 1 to 600 (seconds), or watch 0");
            watch_s = (int)v;
            return ok(watch_s ? "Watch on: dark if the computer sends no line for this long" : "Watch off");
        }
        if (is(0, "tone")) {  // the picture stays; the next mode ends the tone
            float hz = TONE_HZ, s = 1;
            if (n == 2 && is(1, "off")) {
                want.tone_hz = 0;
                return ok("Tone off");
            }
            if (n > 3 || (n > 1 && !number(w[1], hz)) || (n > 2 && !number(w[2], s)) || hz != std::floor(hz) || hz < TONE_MIN_HZ || hz > TONE_MAX_HZ || s < 0.1f || s > TONE_MAX_S)
                return no("tone 2000 to 4000 (Hz) 0.1 to 600 (seconds), or tone off");
            want.tone_hz = (int)hz;
            tone_left = (uint32_t)(s * 1000 + 0.5f);
            piece(now);
            snprintf(say, sizeof say, "Tone of %d Hz for %.1f s. If you hear nothing: no buzzer on this board, or a fault at BZ1, Q1 or D7.", want.tone_hz, s);
            return;
        }
        if (is(0, "tap")) {
            if (!whole || v < 1 || v > 31) return no("tap 1 (light) to 31 (hard)");
            if (u9_id != U9_ID) return no("U9 (motion sensor) does not answer");
            tap = (int)v;
            tap_id++;
            snprintf(say, sizeof say, "Tap threshold %.2f g, count 0.", tap / 16.f);
            return;
        }
        // All that follows makes the panel dark first
        if (is(0, "forbid") && n == 1) {
            settings(now);
            want.allowed = false;
            if (PORTAL) {
                level_set = FREE_LEVEL;
                return ok("Dark. Level 5 at most");
            }
            return ok("Dark. White over 1.0 A is refused");
        }
        if (is(0, "clock")) {
            if (!whole || (v != 8 && v != 10 && v != 16 && v != 20)) return no("clock 8, 10, 16 or 20");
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
    uint32_t tone_left = 0, tone_since = 0;  // ms after this piece
    uint32_t tx_since = 0, heard = 0, shown = 0;

    // PORTAL: climb to the level that was set, not to a current
    void rise(uint32_t now) {
        if (!climbing || since(now, want.changed) < (want.level ? STEP_MS : BASE_MS)) return;
        if (want.level < std::min<int>(level_set, max_level(mhz))) {
            want.level++;
            want.changed = now;
            return;
        }
        climbing = false;
        holding = true;
        if (mode == 2 && want.pic == Pic::WHITE) reached = want.level;
        snprintf(say, sizeof say, "T%d holds level %d of %d. Read the meter.", mode, want.level, max_level(mhz));
    }
    void set_level(int n, char **w, uint32_t now) {
        float v = 0;
        if (n != 2 || !number(w[1], v) || v != std::floor(v) || v < 1 || v > MOST_LEVEL) return no("level 1 to 32");
        if (v > FREE_LEVEL && !want.allowed) return no("over level 5 only after the command allow");
        level_set = (uint8_t)v;
        reached = 0;
        if (mode == 3) settings(now);  // it blinks at the old level
        else if (climbing || holding) {
            if (want.level > level_set) want.level = level_set, want.changed = now;
            climbing = true;
            holding = false;
        }
        snprintf(say, sizeof say, "Level %d.", level_set);
    }
    void piece(uint32_t now) {
        want.tone_ms = std::min(tone_left, TONE_PIECE_MS);
        tone_left -= want.tone_ms;
        want.tone_id++;
        tone_since = now;
    }
    void enter(int m, uint32_t now) {  // also silent: w has no tone
        const bool radio_stays = m >= 1 && m <= 5 && mode >= 1 && mode <= 5;
        Want w;
        w.epoch = want.epoch + 1;
        w.allowed = want.allowed;
        w.sim = want.sim;
        w.tone_id = want.tone_id;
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
        if (PORTAL && (m == 2 || m == 5)) {
            int ink = 0;
            if (n > 1)
                for (ink = 3; ink >= 0 && !is(1, INKS[ink].name);) ink--;
            if (n > 2 || ink < 0) return no("no amperes on this board, because it cannot measure them: first level, then t2 or t5, then white, red, green or blue");
            go(m, now);
            reached = 0;
            want.net = m == 5;
            climb((Pic)((int)Pic::WHITE + ink), 0);
            return;
        }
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
            if (PORTAL && led) return no("D2 is not on this board");
            if (!PORTAL && white && !want.allowed) return no("white in T8 is 1.5 A: first the command allow");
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
        if (m == 6 && (is(1, "clock") || is(1, "three"))) {
            int ink = 0;
            if (n > 2)
                for (ink = 4; ink >= 0 && !is(2, INKS[ink].name);) ink--;
            if (n > 3 || ink < 0) return no("t6 clock or t6 three, then white, red, green, blue or amber");
            const Pic pic = is(1, "clock") ? Pic::CLOCK : Pic::THREE;
            go(6, now);
            climb(pic, T6_MAX_A);
            want.ink = ink;
            want.share = face_share(pic, INKS[ink]);
            // So few LEDs in one colour do not draw the 40 mA that the guard wants to see from BRIGHT_LEVEL on
            if (ink) top = BRIGHT_LEVEL - 1;  // not on PORTAL: rise() has its own limit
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
        if (PORTAL)
            return (void)snprintf(say, sizeof say,
                 NO_SENSOR "\r\n"
                 "t0 or off: dark | level 1-5, with allow 1-32: brightness, also of the picture that is on | t1 black | t2 [white|red|green|blue] | t3 black/white\r\n"
                 "t4 [burst|full|off] radio | t5 long run | t6 checkerboard, t6 lines|clock|three [COLOUR] | t7 six lines, dark\r\n"
                 "t8 [black|white] light sensor VEML7700 | t9 CHANNEL [black|white] Wi-Fi signal | allow, forbid: over level 5\r\n"
                 "clock 8|10|16|20 | refresh 60|200|500 | phase false|true | drive 0-3 | chip NAME | pins: lit share of OE, for the peak current\r\n"
                 "stored: board N | wifi name NAME | wifi pass PASSWORD | wifi clear\r\n"
                 "watch SECONDS: dark if the computer sends no line for so long; watch 0: off, as after each start\r\n"
                 "info | test hang | test crash: the panel must go dark");
        snprintf(say, sizeof say,
                 "t0 or off: dark | t1 black | t2 [A] [white|red|green|blue] | t3 black/white at the level of t2\r\n"
                 "t4 [burst|full|off] radio, full for 30 s, also with t1 t2 t3 t5 | t5 [A] long run | t6 checkerboard, t6 lines|clock|three [COLOUR] | t7 six lines, dark\r\n"
                 "t8 [black|white] [led] light sensor | t9 CHANNEL [black|white] Wi-Fi signal | allow, forbid: white over 1.0 A\r\n"
                 "clock 10|16|20 | refresh 60|200|500 | phase false|true | drive 0-3 | chip NAME\r\n"
                 "stored: cal offset MV | cal scale X | board N | wifi name NAME | wifi pass PASSWORD | wifi clear\r\n"
                 "watch SECONDS: dark if the computer sends no line for so long; watch 0: off, as after each start\r\n"
                 "tone [HZ] [SECONDS], tone off: buzzer, 2700 Hz for 1 s | tap 1-31: threshold of a tap, count 0\r\n"
                 "joints: pull resistors and bridges at U3, in T0\r\n"
                 "info | pins | test hang | test crash: the panel must go dark\r\n"
                 "test panel, test stuck: only for a development board without a panel");
    }
};

// ---- "joints": pull resistors and bridges at U3, felt with the chip's own pull resistors (about 45 kohm).
// No pin is ever driven high: a tested pin is only pulled, or drives low at the lowest strength for about 0.1 ms. So nothing can happen at a hang or a restart in the middle.
// Never touched: OE (21, stays high), buzzer (2, stays low), USB (19, 20), serial line (43; 44 is only read), GPIO9 (the guard reads it), flash and PSRAM.
struct Joint {
    uint8_t pad, gpio;  // pad of U3
    const char *part;   // the resistor that holds the line, or nullptr
    bool up;            // it holds the line high
};
constexpr uint8_t RX = 44, MOTION = 1, SDA = 42;
constexpr Joint JOINTS[] = {
    {4, 4, "R8", true}, {5, 5, "R13", false}, {27, 0, "R4", true}, {34, 41, "R7", true}, {35, SDA, "R6", true},
    {6, 6, nullptr, 0}, {7, 7, nullptr, 0}, {8, 15, nullptr, 0}, {9, 16, nullptr, 0}, {10, 17, nullptr, 0}, {11, 18, nullptr, 0}, {12, 8, nullptr, 0}, {15, 3, nullptr, 0}, {16, 46, nullptr, 0},
    {18, 10, nullptr, 0}, {19, 11, nullptr, 0}, {20, 12, nullptr, 0}, {21, 13, nullptr, 0}, {22, 14, nullptr, 0}, {24, 47, nullptr, 0}, {25, 48, nullptr, 0}, {26, 45, nullptr, 0},
    {31, 38, nullptr, 0}, {32, 39, nullptr, 0}, {33, 40, nullptr, 0}, {28, 35, nullptr, 0}, {29, 36, nullptr, 0}, {30, 37, nullptr, 0},  // the last three: octal PSRAM uses them
};
constexpr int ALL_JOINTS = sizeof JOINTS / sizeof *JOINTS;
// H: pull(gpio, up), low(gpio), read(gpio) after the line has settled, u9_release() = false if U9 is there and does not obey.
// H saves each pin before it touches it, and puts it back when it goes out of scope.
template <class H> void joints(H &h, int psram_mb, char *to, size_t size) {
    const int count = psram_mb == 0 || psram_mb == 2 ? ALL_JOINTS : ALL_JOINTS - 3;
    int n = snprintf(to, size, "Joints BAD:"), found = 0;
    bool ok[ALL_JOINTS];
    auto bad = [&](const char *format, auto... v) {
        if (found++ < 4 && n < (int)size) n += snprintf(to + n, size - n, format, v...);
    };
    for (int i = 0; i < count; i++) {
        const Joint &j = JOINTS[i];
        ok[i] = true;
        if (!j.part) continue;
        h.pull(j.gpio, !j.up);  // against its resistor
        ok[i] = h.read(j.gpio) == j.up;
        h.pull(j.gpio, j.up);
        if (!ok[i]) bad(" GPIO%d (U3.%d) does not feel %s: loose, or a bridge.", j.gpio, j.pad, j.part);
    }
    for (bool up : {false, true}) {  // the free lines all down, then all up
        for (int i = 0; i < count; i++)
            if (!JOINTS[i].part) h.pull(JOINTS[i].gpio, up);
        for (int i = 0; i < count; i++) {
            const Joint &j = JOINTS[i];
            if (j.part || !ok[i] || h.read(j.gpio) == up) continue;
            ok[i] = false;
            bad(up ? " GPIO%d (U3.%d) stays low: a bridge to ground or to a line that is low." : " GPIO%d (U3.%d) stays high: a bridge to 3.3 V, to OE or to a line that is high.", j.gpio, j.pad);
        }
    }
    const bool rx = h.read(RX);
    for (int i = 0; i < count; i++) {  // one line low: all others must stay high
        const Joint &a = JOINTS[i];
        if (!ok[i] || (a.part && a.gpio != SDA)) continue;
        int with_rx = 0;
        for (int turn = 0; turn < (a.gpio == SDA && rx ? 3 : 1); turn++) {  // three times: a letter on its way also makes RX low
            h.low(a.gpio);
            with_rx += !h.read(RX);
            for (int k = i + 1; k < count && !turn; k++)
                if (ok[k] && !JOINTS[k].part && !h.read(JOINTS[k].gpio)) bad(" GPIO%d and GPIO%d (U3.%d, U3.%d) are joined.", a.gpio, JOINTS[k].gpio, a.pad, JOINTS[k].pad);
            h.pull(a.gpio, true);
            h.read(a.gpio);  // high again before the next one
        }
        if (with_rx == 3) bad("%s", " SDA and RX (U3.35, U3.36) are joined.");
    }
    const bool u9 = h.u9_release();  // over I2C, which has its lines back
    if (u9) {
        h.pull(MOTION, true);
        if (!h.read(MOTION)) bad("%s", " GPIO1 (U3.39, MOTION_INT) stays low: a bridge to the buzzer line or to ground.");
    }
    if (found > 4 && n < (int)size) n += snprintf(to + n, size - n, " And %d more.", found - 4);
    if (!found) n = snprintf(to, size, "Joints good: R4, R6, R7, R8, R13, no bridge at %d pins of U3.", count + u9);
    if (n < (int)size)
        snprintf(to + n, size - n, " Not judged: USB, GPIO9, R22, loose pins of free lines%s%s.\r\n", count < ALL_JOINTS ? ", GPIO35 to 37 (PSRAM)" : "", u9 ? "" : ", MOTION_INT (U9 does not obey)");
}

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
    float mv = 0, lux = -1, chip = 0;
    bool online = false;
    int rssi = 0, channel = 0;
    bool motion = false;  // U9 answered
    float g[3] = {};
    uint32_t taps = 0, during = 0;  // "during": pulses that came with a tone, not counted
    uint8_t ap[2] = {};  // the end of the access point's address: is it still the same one?
};
inline void status_line(char *to, size_t size, const Control &c, const Shown &s, Reset why) {
    char light[16] = "none", signal[16] = "-", ap[24] = "", motion[64] = "none";
    if (s.motion) snprintf(motion, sizeof motion, "%.2f/%.2f/%.2f up=%s taps=%lu+%lu", s.g[0], s.g[1], s.g[2], up_of(s.g), (unsigned long)s.taps, (unsigned long)s.during);
    if (s.lux >= 0) snprintf(light, sizeof light, "%.2f", s.lux);
    if (s.online) snprintf(signal, sizeof signal, "%d", s.rssi), snprintf(ap, sizeof ap, " ap=%d/%02x%02x", s.channel, s.ap[0], s.ap[1]);
    static const char *tx[] = {"", "+burst", "+full"};
    if (PORTAL)
        return (void)snprintf(to, size, "t=%lu " WHERE "board=%d T%d%s %s level=%d/%d " NO_SENSOR " lux=%s chip=%.0fC wifi=%sdBm%s reset=%s\r\n", (unsigned long)(s.t / 1000), c.st.board, c.mode,
                              tx[(int)c.want.tx], !c.want.lit ? "dark" : c.holding ? "holds" : c.mode == 3 || c.mode >= 8 ? "lit" : "climbs", c.want.level, max_level(c.mhz), light, s.chip, signal, ap, reset_text(why));
    snprintf(to, size, "t=%lu " WHERE "board=%d T%d%s %s level=%d/%d gpio9=%.0fmV raw=%.3fA cor=%.3fA%s lux=%s chip=%.0fC wifi=%sdBm%s g=%s%s reset=%s\r\n", (unsigned long)(s.t / 1000), c.st.board,
             c.mode, tx[(int)c.want.tx], !c.want.lit ? "dark" : c.holding ? "holds" : c.mode == 3 || c.mode >= 8 ? "lit" : "climbs", c.want.level, max_level(c.mhz), s.mv, raw_a(s.mv),
             cor_a(s.mv, c.st.cal), c.want.sim != Sim::OFF ? " SIMULATED" : "", light, s.chip, signal, ap, motion, c.want.tone_hz ? " TONE" : "", reset_text(why));
}
struct Pins {
    float clk_mhz = 0, r1_mhz = 0, oe_low = 0;  // oe_low: % of the time
    bool inverted = false;
    int drive = 0;
    float tone_khz = 0, tone_high = 0;  // GPIO2 itself; tone_high: % of the time
};
inline void pins_line(char *to, size_t size, const Pins &p) {
    if (PORTAL) {
        const int n = snprintf(to, size, "pins: clk=%.2fMHz r1=%.2fMHz oe_low=%.1f%% phase=%s drive=%d", p.clk_mhz, p.r1_mhz, p.oe_low, p.inverted ? "true" : "false", p.drive);
        return (void)(p.oe_low > 0 ? snprintf(to + n, size - n, ". Peak = meter x %.1f\r\n", 100 / p.oe_low) : snprintf(to + n, size - n, ". Dark\r\n"));
    }
    snprintf(to, size, "pins: clk=%.2fMHz r1=%.2fMHz oe_low=%.1f%% phase=%s drive=%d buzzer=%.2fkHz/%.0f%%\r\n", p.clk_mhz, p.r1_mhz, p.oe_low, p.inverted ? "true" : "false", p.drive, p.tone_khz, p.tone_high);
}
// What the bootloader found in the OE pin's routing register before it wrote it: did OE stay high through the restart?
constexpr uint32_t OE_HELD = 0x500, OE_RESET = 0x100, OE_LCD = 140;
inline const char *oe_text(uint32_t route) {
    if (route == OE_HELD) return "held";       // still ours: never left the high level
    if (route == OE_RESET) return "pin-reset";  // the chip released the pin: R5 held it
    if ((route & 0x1ff) == OE_LCD) return "LEFT-WITH-DISPLAY";
    return "unknown";
}
#ifdef PROGRAM
#define VERSION_OF "-" PROGRAM
#else
#define VERSION_OF ""
#endif
inline void info_line(char *to, size_t size, const Control &c, Reset why, uint32_t route, const uint8_t *mac, unsigned flash_mb, int psram_mb) {
    char u8[8] = "none", u9[8] = "none";
    if (c.u9_id >= 0) snprintf(u9, sizeof u9, "0x%02X", c.u9_id);
    if (c.real_board) snprintf(u8, sizeof u8, "0x%04X", c.u8_id);
    snprintf(to, size, "info: version=%s" VERSION_OF " board=%d mac=%02x:%02x:%02x:%02x:%02x:%02x flash=%uMB psram=%dMB chip=%s refresh=%d cal=%.3fmV*%.3f u8=%s reset=%s oe_restart=%s u9=%s\r\n", VERSION, c.st.board, mac[0], mac[1], mac[2],
             mac[3], mac[4], mac[5], flash_mb, psram_mb, CHIP_NAMES[c.st.chip], c.refresh, c.st.cal.offset_mv, c.st.cal.scale, u8, reset_text(why), oe_text(route), u9);
}
// The main task's stack since the start. devboard.py fails under 500
inline void stack_line(char *to, size_t size, unsigned free) { snprintf(to, size, "stack: %u bytes never used\r\n", free); }

}  // namespace core
