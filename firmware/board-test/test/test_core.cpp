// SPDX-License-Identifier: CERN-OHL-P-2.0
// c++ -std=c++17 -Wall -Wextra -Werror test/test_core.cpp && ./a.out      (or: ./prove.py, which also plants faults)
#include <algorithm>
#include "../src/core.hpp"
#include "sim_pins.hpp"

using namespace core;

static int fails = 0, checks = 0;
#define CHECK(x) (checks++, (x) ? 0 : (fails++, printf("FAILED line %d: %s\n", __LINE__, #x)))

// The board without a board: a panel with an idle current and a current that grows with the brightness, the 1 ms filter
// of R19 and C13, the guard every ms and the main loop every 10 ms, wired as in main.cpp.
struct Bench {
    Control c;
    Guard g;
    float idle = 0.12f, full = 3.0f;  // A at 100 % width, white
    float sparse = 0;                 // part of the full white that "t6 clock" and "t6 three" draw
    float forced = -1;                // mV, for a broken sensor
    bool adc = true, main_runs = true;
    uint32_t now = 0xffffff00u - 5000;  // passes the wrap of the ms counter
    uint32_t beat = now;
    float mv = 0, peak = 0;
    int max_jump = 0, last_level = 0, min_gap = 1 << 30;
    uint32_t last_step = 0;
    Trip trip = Trip::NONE;
    char said[960] = "";

    Bench() { c.start(Reset::POWER, Last{}, now); }
    float amps() const {
        if (!c.want.lit) return idle;
        const float share = c.want.pic == Pic::CHECKER ? 0.5f : c.want.pic == Pic::LINES ? 0.31f : c.want.pic >= Pic::CLOCK ? sparse : c.want.pic >= Pic::RED ? 0.33f : c.want.pic == Pic::WHITE ? 1.f : 0.f;
        return idle + full * share * c.want.level / 64;
    }
    void ms() {
        now++;
        mv += (amps() * MV_PER_A - mv) * 0.63f;
        const Trip t = g.step(c.want, c.st.cal, adc, sim_mv(c.want, forced >= 0 ? forced : mv), now, beat);
        if (t != Trip::NONE && trip == Trip::NONE) {
            trip = t;
            c.want.lit = false;  // what oe_high() does at once
        }
        if (g.avg.full()) peak = std::fmax(peak, raw_a(g.avg.mean()));
        if (now % 10 == 0 && main_runs) {
            beat = now + 1;  // the other task may be a moment ahead
            if (trip != Trip::NONE && c.mode) c.tripped(trip, raw_a(g.avg.mean()), now);
            else c.tick(g.avg.mean(), g.avg.full(), now);
            if (c.want.level != last_level) {
                if (c.want.level > last_level && c.mode != 3) {
                    max_jump = std::max(max_jump, c.want.level - last_level);
                    if (last_level) min_gap = std::min(min_gap, (int)since(now, last_step));
                }
                last_step = now;
                last_level = c.want.level;
            }
            if (c.say[0]) snprintf(said, sizeof said, "%s", c.say), c.say[0] = 0;
        }
    }
    void run(int n) { while (n--) ms(); }
    void cmd(const char *s) {
        trip = Trip::NONE;
        c.command(s, now);
        snprintf(said, sizeof said, "%s", c.say);
        c.say[0] = 0;
    }
    bool says(const char *s) const { return strstr(said, s); }
};

static void climb() {
    for (float set : {0.5f, 1.0f, 1.2f, 1.5f, 2.1f}) {
        Bench b;
        char line[20];
        b.run(200);
        CHECK(!b.c.want.lit);
        if (set > 1) b.cmd("allow");
        snprintf(line, sizeof line, "t2 %.1f", set);
        b.cmd(line);
        b.run(12000);
        CHECK(b.c.holding && b.trip == Trip::NONE);
        CHECK(b.peak <= set + 0.005f && b.peak > set - 0.06f);  // under the set value, by at most one step
        CHECK(b.max_jump == 1 && b.min_gap >= WINDOW_MS + 20);
        CHECK(b.says("set current reached"));
    }
    Bench weak;  // a panel that cannot draw the set current
    weak.full = 0.8f;
    weak.cmd("t2 1.0");
    weak.run(15000);
    CHECK(weak.c.want.level == max_level(10) && weak.says("not reached") && weak.trip == Trip::NONE);
    Bench idle;  // idle current already over the set value: never bright
    idle.idle = 0.6f;
    idle.cmd("t2 0.5");
    idle.run(5000);
    CHECK(idle.c.want.level == 0);
}

static void allow() {
    Bench b;
    for (const char *s : {"t2 1.1", "t5 2.1", "t8 white", "t2 1.0001"}) {
        b.cmd(s);
        CHECK(b.says("REFUSED") && b.c.mode == 0 && !b.c.want.lit);
    }
    b.cmd("allow");
    b.cmd("t2 2.2");
    CHECK(b.says("REFUSED"));
    b.cmd("t8 white led");
    b.run(12000);
    CHECK(b.c.holding && b.peak > 1.4f && b.peak <= 1.505f && b.c.want.led);
    b.cmd("forbid");
    CHECK(!b.c.want.lit && b.c.mode == 0);
    b.cmd("t2 1.5");
    CHECK(b.says("REFUSED"));
    // without "allow" the guard itself stops at 1.15 A
    Bench x;
    x.cmd("t2 1.0");
    x.run(12000);
    x.full *= 1.3f;
    x.run(150);
    CHECK(x.trip == Trip::OVER);
}

static void too_much() {
    Bench b;
    b.cmd("allow");
    b.cmd("t2 2.1");
    b.run(14000);
    CHECK(b.trip == Trip::NONE);
    b.idle += 0.15f;  // 2.2 A: still allowed
    b.run(500);
    CHECK(b.trip == Trip::NONE);
    b.idle += 0.2f;  // 2.4 A
    b.run(120);
    CHECK(b.trip == Trip::OVER && !b.c.want.lit);
    b.run(20);
    CHECK(b.c.mode == 0 && b.says("over the limit"));
    CHECK(!b.c.want.allowed);  // and "allow" is gone, and T3 too
    b.cmd("t3");
    CHECK(b.says("REFUSED"));
    b.run(3000);
    CHECK(!b.c.want.lit);
    // a calibration can make the limit stricter, never looser
    Cal low;
    low.scale = 0.8f, low.offset_mv = 100;
    CHECK(limit_a(1200, low) >= 2.4f);
    Cal high;
    high.scale = 1.2f;
    CHECK(limit_a(1000, high) >= 2.39f);
}

static void sensor() {
    for (float mv : {0.f, 5.f, 60.f, 200.f}) {  // stuck, at any value under the target
        Bench b;
        b.forced = mv;
        b.cmd("t2 1.0");
        b.run(15000);
        CHECK(b.trip == Trip::STUCK_LOW && b.peak < 0.5f);
        CHECK(raw_a(b.mv) < 0.6f);  // true current when it was noticed
    }
    Bench f;
    f.forced = 3100;
    f.cmd("t2 0.5");
    f.run(120);
    CHECK(f.trip == Trip::STUCK_HIGH);
    Bench d;  // falls to 0 while it holds
    d.cmd("t2 0.5");
    d.run(12000);
    d.forced = 0;
    d.run(120);
    CHECK(d.trip == Trip::STUCK_LOW);
    Bench a;
    a.cmd("t2 0.5");
    a.run(6000);
    a.adc = false;
    a.run(30);
    CHECK(a.trip == Trip::NO_ADC);
    for (const char *s : {"t2 0.5 red", "t2 0.5 blue", "t6", "t6 lines", "t1"}) {  // real pictures with less current: no false alarm
        Bench b;
        b.cmd(s);
        b.run(15000);
        CHECK(b.trip == Trip::NONE && b.c.holding);
    }
}

static void hang() {
    Bench b;
    b.cmd("t2 1.0");
    b.run(12000);
    CHECK(b.c.want.lit);
    b.main_runs = false;
    b.run(HANG_MS + 20);
    CHECK(b.trip == Trip::HANG && !b.c.want.lit);
}

static void t3() {
    Bench b;
    b.cmd("t3");
    CHECK(b.says("REFUSED") && b.c.mode == 0);
    b.cmd("t2 1.0 red");
    b.run(15000);
    b.cmd("t3");
    CHECK(b.says("REFUSED"));  // red is not white
    b.cmd("t2 1.0");
    b.run(1000);
    b.cmd("t3");
    CHECK(b.says("REFUSED") && b.c.mode == 2);  // T2 has not arrived yet, and goes on
    b.run(12000);
    const int level = b.c.want.level;
    b.cmd("t4 burst");
    CHECK(b.c.mode == 2 && b.c.want.level == level && b.c.want.lit && b.c.want.tx == Tx::BURST);
    b.cmd("t3");
    CHECK(b.c.mode == 3 && !b.c.want.lit && b.c.want.tx == Tx::BURST);
    int lit = 0, edges = 0;
    bool was = false;
    for (int i = 0; i < 10000; i++) {
        b.ms();
        if (b.c.want.lit) lit++, CHECK(b.c.want.level == level);
        edges += b.c.want.lit != was;
        was = b.c.want.lit;
    }
    CHECK(b.trip == Trip::NONE && edges >= 19 && edges <= 20 && lit > 4900 && lit < 5100);
    b.forced = 0;
    b.run(1200);
    CHECK(b.trip == Trip::STUCK_LOW);
    for (const char *s : {"clock 20", "refresh 500", "phase true", "drive 3", "chip fm6126a", "cal scale 1.1"}) {
        Bench x;  // another setting, another current
        x.cmd("t2 0.5");
        x.run(12000);
        x.cmd(s);
        CHECK(!x.c.want.lit && x.c.mode == 0);
        x.cmd("t3");
        CHECK(x.says("REFUSED"));
    }
}

static void other_modes() {
    Bench b;
    b.cmd("t7");
    b.run(1000);
    CHECK(b.c.want.six && !b.c.want.lit && b.c.want.pic == Pic::NONE);
    b.cmd("t6");
    CHECK(!b.c.want.six);
    b.run(15000);
    CHECK(b.c.want.pic == Pic::CHECKER && b.peak <= 0.505f && b.c.holding);
    b.cmd("t6 lines");
    b.run(15000);
    CHECK(b.c.want.pic == Pic::LINES && b.peak <= 0.505f && b.c.holding);
    b.cmd("t1");
    b.run(5000);
    CHECK(b.c.want.pic == Pic::BLACK && b.c.want.level == T1_LEVEL);
    b.cmd("t4 full");
    CHECK(b.c.mode == 1 && b.c.want.tx == Tx::FULL);
    b.cmd("t0");
    CHECK(b.c.want.tx == Tx::OFF && !b.c.want.lit && b.c.want.pic == Pic::NONE);
    b.cmd("t4");
    CHECK(b.c.mode == 4 && !b.c.want.lit && b.c.want.tx == Tx::BURST);
    b.cmd("t5");
    b.run(12000);
    CHECK(b.c.want.net && b.c.holding && b.c.want.tx == Tx::BURST);
    b.cmd("t8 led");
    CHECK(b.c.want.led && b.c.want.pic == Pic::BLACK && b.c.want.level == 0 && b.c.want.tx == Tx::OFF);
}

static void set_up_again() {  // main.cpp builds the panel again only when want.epoch changes
    Bench b;
    b.cmd("t2 0.5");
    b.run(9000);  // T3 needs its level
    for (const char *s : {"t3", "t1", "t2 0.5", "t2 0.5 red", "t5 0.5", "t6", "t6 lines", "t7", "t8", "wifi name a", "t9 6", "t9 6 white", "t0", "clock 16", "refresh 60", "phase true", "drive 3", "chip fm6126a"}) {
        const uint32_t was = b.c.want.epoch;
        b.cmd(s);
        CHECK(!b.says("REFUSED") && b.c.want.epoch != was);
        for (const char *same : {"watch 60", "info", "allow"}) {
            const uint32_t now = b.c.want.epoch;
            b.cmd(same);
            CHECK(b.c.want.epoch == now);
        }
    }
}

static void full_radio() {  // it takes Wi-Fi channel 1 from the neighbours: 30 s, whatever runs
    for (const char *mode : {"t0", "t1", "t2 0.5", "t3", "t5 0.5"}) {
        Bench b;
        b.cmd("t2 0.5");
        b.run(9000);
        b.cmd(mode);
        b.run(9000);
        b.cmd("t4");
        b.run(60000);
        CHECK(b.c.want.tx == Tx::BURST);  // bursts stay
        b.cmd("t4 full");
        const int m = b.c.mode;
        b.run(29900);
        CHECK(b.c.want.tx == Tx::FULL);
        b.run(200);
        CHECK(b.c.want.tx == Tx::OFF && b.says("Radio off") && b.c.mode == m && b.trip == Trip::NONE);
        CHECK(b.c.want.pic == Pic::NONE || m == 3 || b.c.want.lit);  // the picture stays
        b.run(60000);
        CHECK(b.c.want.tx == Tx::OFF);
    }
    Bench b;  // another picture does not start the 30 s again
    b.cmd("t2 0.5");
    b.cmd("t4 full");
    b.run(20000);
    b.cmd("t1");
    CHECK(b.c.want.tx == Tx::FULL);
    b.run(10100);
    CHECK(b.c.want.tx == Tx::OFF);
}

static void simulated() {  // a development board: GPIO9 reads nothing
    Bench b;
    b.idle = b.full = 0;
    b.cmd("test stuck");
    CHECK(b.says("REFUSED"));
    b.cmd("allow");
    b.cmd("test panel");
    CHECK(!b.c.want.allowed && b.c.mode == 0);
    b.cmd("allow");
    CHECK(b.says("REFUSED") && !b.c.want.allowed);
    b.cmd("t2 1.1");
    CHECK(b.says("REFUSED"));
    b.cmd("t2 1.0");
    b.run(12000);
    CHECK(b.c.holding && b.trip == Trip::NONE && b.peak > 0.95f && b.peak <= 1.0f);
    b.idle = 1.3f;  // a real panel is there after all: its current counts
    b.run(150);
    CHECK(b.trip == Trip::OVER);
    b.idle = 0;
    b.run(200);
    b.cmd("test stuck");
    b.cmd("t2 0.5");
    b.run(8000);
    CHECK(b.trip == Trip::STUCK_LOW && b.c.want.sim == Sim::STUCK);
    b.c.start(Reset::POWER, Last{}, b.now);
    CHECK(b.c.want.sim == Sim::OFF);
    Bench real;
    real.c.real_board = true;
    real.cmd("test panel");
    CHECK(real.says("REFUSED") && real.c.want.sim == Sim::OFF);
    b.cmd("info");
    CHECK(b.c.ask == 'i' && !b.said[0]);
    CHECK(!strcmp(oe_text(0x500), "held") && !strcmp(oe_text(0x100), "pin-reset") && !strcmp(oe_text(140), "LEFT-WITH-DISPLAY") && !strcmp(oe_text(0), "unknown"));
}

static void watch() {
    Bench b;
    b.cmd("t2 0.5");
    b.run(700000);
    CHECK(b.c.want.lit && b.c.watch_s == 0);  // off until somebody asks for it: a person at a terminal may be silent
    for (const char *s : {"watch", "watch 601", "watch -1", "watch 1.5", "watch on", "watch 5 5"}) {
        b.cmd(s);
        CHECK(b.says("REFUSED") && b.c.watch_s == 0 && b.c.want.lit);
    }
    for (const char *mode : {"t1", "t2 0.5", "t3", "t4", "t5 0.5", "t6", "t7", "t8", "t9 6"}) {
        Bench x;
        x.cmd("wifi name a");
        x.cmd("t2 0.5");
        x.run(9000);
        if (mode[1] != '3') x.cmd("t0");  // T3 needs the level of T2
        x.cmd(mode);
        x.cmd("watch 5");
        const int m = x.c.mode;
        const bool lit = x.c.want.lit;
        CHECK(m == mode[1] - '0' && (m == 3 || m == 4 || m == 7 || lit));  // the command itself changes no picture
        for (int i = 0; i < 20; i++) x.run(4000), x.cmd(i % 2 ? "watch 5" : "nonsense");  // any line is a sign of life
        CHECK(x.c.mode == m);
        x.run(4900);
        CHECK(x.c.mode == m);
        x.run(200);
        CHECK(x.c.mode == 0 && !x.c.want.lit && !x.c.want.six && x.c.want.tx == Tx::OFF && x.says("DARK: the computer went silent"));
    }
    Bench a;
    a.cmd("allow");
    a.cmd("t2 1.5");
    a.cmd("watch 5");
    a.run(5100);
    CHECK(!a.c.want.allowed && a.c.watch_s == 5);
    a.c.button(a.now);  // a press is not the computer
    a.run(20);
    CHECK(a.c.mode == 0);
    a.cmd("t2 0.5");
    a.cmd("watch 0");
    a.run(20000);
    CHECK(a.c.want.lit);
    a.cmd("watch 5");
    a.c.start(Reset::POWER, Last{}, a.now);
    CHECK(a.c.watch_s == 0);
}

static void lines() {
    for (const char *mode : {"t0", "t2 0.5", "t5 0.5"}) {
        Bench b;
        b.cmd(mode);
        int n = 0;
        for (int i = 0; i < 30000; i++) b.ms(), n += b.c.status_due(b.now);
        CHECK(n >= 29 && n <= 30);
    }
    Control c;
    char line[300];
    const uint8_t mac[6] = {2, 0, 0, 0, 0, 1};
    info_line(line, sizeof line, c, Reset::POWER, OE_HELD, mac, 8, 2);
    CHECK(strstr(line, " u8=none ") && strstr(line, "info: version=") && strstr(line, " refresh=200 "));  // the start value
    c.command("refresh 500", 0);
    info_line(line, sizeof line, c, Reset::POWER, OE_HELD, mac, 8, 2);
    CHECK(strstr(line, " refresh=500 "));
    c.real_board = true;
    for (int id : {0xC481, 0x0012}) {
        char want[20];
        snprintf(want, sizeof want, " u8=0x%04X ", id);
        c.u8_id = (uint16_t)id;
        info_line(line, sizeof line, c, Reset::POWER, OE_HELD, mac, 8, 2);
        CHECK(strstr(line, want));
    }
}

// "t6 lines" on a 1/16 scan panel with one fault in its ten lines R1 G1 B1 R2 G2 B2 A B C D: for how many clocks is each LED lit?
// As in the library, the address of a row is there while the next row is shifted in.
struct Picture { int on[32][64][3] = {}; };
template <class F> static Picture picture(F fault) {
    static Picture p;
    p = Picture{};
    int shift[64] = {}, latched[64] = {};
    for (int i = 0; i < 32; i++) {  // the first 16 rows only fill the registers
        for (int x = 0; x < 64; x++) {
            int w = ((i + 15) % 16) << 6;
            for (int k = 0; k < 6; k++) w |= line_lit(k, i % 16, x) << k;
            w = fault(w);
            if (i >= 16)
                for (int c = 0; c < 64; c++)
                    for (int k = 0; k < 6; k++) p.on[(w >> 6) + k / 3 * 16][c][k % 3] += latched[c] >> k & 1;
            shift[x] = w;
        }
        std::copy(shift, shift + 64, latched);
    }
    return p;
}
static void ten_lines() {
    static const Picture good = picture([](int w) { return w; });
    CHECK(good.on[3][2][0] == 64 && !good.on[3][2][1] && good.on[19][33][2] == 64 && !good.on[3][33][2]);
    int least = 2048;
    auto seen = [&](auto fault) {  // an LED has changed if one colour gained or lost half of the full light
        const Picture bad = picture(fault);
        int n = 0;
        for (int y = 0; y < 32; y++)
            for (int x = 0; x < 64; x++) {
                bool other = false;
                for (int k = 0; k < 3; k++) other |= std::abs(bad.on[y][x][k] - good.on[y][x][k]) >= 32;
                n += other;
            }
        least = std::min(least, n);
        return n >= 64;  // of 2048
    };
    for (int a = 0; a < 10; a++) {
        CHECK(seen([=](int w) { return w & ~(1 << a); }) && seen([=](int w) { return w | 1 << a; }));  // open
        for (int b = 0; b < a; b++) {
            const int both = 1 << a | 1 << b;
            CHECK(seen([=](int w) { return (w >> a & 1) == (w >> b & 1) ? w : w ^ both; }));  // swapped
            CHECK(seen([=](int w) { return w & both ? w | both : w; }));                      // joined, high wins
            CHECK(seen([=](int w) { return (w & both) == both ? w : w & ~both; }));           // joined, low wins
        }
    }
    printf("t6 lines: every fault in the ten lines changes at least %d of 2048 LEDs\n", least);
}

// "t6 clock" and "t6 three". Few LEDs are lit, and "GPIO9 does not rise" stays as strict as for white.
static void clock_pictures() {
    int lit[2] = {}, rows = 0;
    for (int y = 0; y < 32; y++)
        for (int x = 0; x < 64; x++) {
            lit[0] += face_lit(Pic::CLOCK, x, y), lit[1] += face_lit(Pic::THREE, x, y);
            CHECK(x < 5 || x >= 59 ? !face_lit(Pic::THREE, x, y) : x >= 41 || face_lit(Pic::THREE, x, y) == face_lit(Pic::THREE, x + 18, y));
        }
    for (int x = 5; x < 23; x++) rows += face_lit(Pic::THREE, x, 27) && !face_lit(Pic::THREE, x, 26) && !face_lit(Pic::THREE, x, 28);
    CHECK(rows == 17);  // the thin line, one LED high
    // the crossbar and both holes of the large 8, and the same strokes in the clock's 8: 2 LEDs wide
    CHECK(face_lit(Pic::THREE, 13, 6) && face_lit(Pic::THREE, 13, 7) && !face_lit(Pic::THREE, 13, 3) && !face_lit(Pic::THREE, 13, 10));
    CHECK(face_lit(Pic::CLOCK, 55, 6) && face_lit(Pic::CLOCK, 55, 7) && !face_lit(Pic::CLOCK, 55, 3) && !face_lit(Pic::CLOCK, 55, 10));
    const float part[] = {1, 1 / 3.f, 1 / 3.f, 1 / 3.f, 0.45f};
    const char *names[] = {"", " red", " green", " blue", " amber"};
    for (int pic = 0; pic < 2; pic++)
        for (int ink = 0; ink < 5; ink++)
            for (float full : {2.0f, 2.7f, 3.5f}) {  // A, panels of different kinds
                Bench b;
                char line[20];
                b.full = full;
                b.sparse = part[ink] * lit[pic] / 2048;
                snprintf(line, sizeof line, "t6 %s%s", pic ? "three" : "clock", names[ink]);
                b.cmd(line);
                CHECK(b.c.mode == 6 && b.c.want.pic == (pic ? Pic::THREE : Pic::CLOCK) && b.c.want.ink == ink && std::fabs(b.c.want.share - b.sparse) < 0.001f);
                b.run(15000);
                CHECK(b.trip == Trip::NONE && b.c.holding && b.peak <= 0.505f);  // no false alarm, and the limit of T6
                CHECK(ink ? b.c.want.level == BRIGHT_LEVEL - 1 && b.says("coloured") : b.c.want.level > max_level(10) / 2);
                b.forced = 0;
                b.run(200);
                CHECK((b.trip == Trip::STUCK_LOW) == !ink);  // a white one still needs a sensor that works
            }
    Bench s;  // on a development board the simulated current is that of the picture
    s.idle = s.full = 0;
    s.cmd("test panel");
    s.cmd("t6 clock");
    s.run(15000);
    CHECK(s.trip == Trip::NONE && s.c.holding && std::fabs(sim_mv(s.c.want, 0) / MV_PER_A - 0.1f - 2.7f * lit[0] / 2048 * s.c.want.level / 64) < 0.001f);
    printf("lit: t6 clock %d, t6 three %d of 2048 LEDs\n", lit[0], lit[1]);
}

static void signal_mode() {
    Bench b;
    b.idle = b.full = 0;  // no panel
    b.cmd("t9 6");
    CHECK(b.says("REFUSED") && b.c.mode == 0);
    b.cmd("wifi name a");
    for (const char *s : {"t9", "t9 0", "t9 12", "t9 6.5", "t9 white", "t9 6 red", "t9 6 white 1"}) {
        b.cmd(s);
        CHECK(b.says("REFUSED") && b.c.mode == 0);
    }
    b.cmd("t9 6");
    b.run(20000);
    CHECK(b.c.mode == 9 && b.trip == Trip::NONE && b.c.want.net && b.c.want.channel == 6 && b.c.want.pic == Pic::BLACK && b.c.want.level == 0);
    b.cmd("t5 0.5");
    CHECK(b.c.want.channel == 0);
    Bench w;
    w.cmd("wifi name a");
    w.cmd("t9 11 white");
    w.run(12000);
    CHECK(w.c.holding && w.peak <= 0.505f && w.peak > 0.44f && w.c.want.channel == 11);
    w.c.button(w.now);
    CHECK(w.c.mode == 0);
    char line[300];
    Shown s;
    status_line(line, sizeof line, w.c, s, Reset::POWER);
    CHECK(strstr(line, " wifi=-dBm g=none reset="));
    s.online = true, s.rssi = -42, s.channel = 11, s.ap[0] = 0xa, s.ap[1] = 0xbc;
    status_line(line, sizeof line, w.c, s, Reset::POWER);
    CHECK(strstr(line, " wifi=-42dBm ap=11/0abc g=none reset="));
}

static void start() {
    Last last;
    last.magic = LAST_MAGIC, last.mode = 3, last.level = 40, last.amps = 2, last.trip = Trip::HANG;
    for (Reset r : {Reset::POWER, Reset::USB, Reset::SOFTWARE, Reset::CRASH, Reset::WATCHDOG, Reset::BROWNOUT, Reset::OTHER}) {
        Bench b;
        b.c.want.allowed = true;  // garbage in memory
        b.c.start(r, last, b.now);
        CHECK(b.c.mode == 0 && !b.c.want.lit && !b.c.want.allowed && b.c.want.pic == Pic::NONE && b.c.want.tx == Tx::OFF && !b.c.want.six);
        CHECK(strstr(b.c.say, reset_text(r)));
        CHECK(!!strstr(b.c.say, "Before the restart: T3, level 40, 2.00 A, protection: main loop hung") == (r >= Reset::SOFTWARE));
        b.run(5000);
        CHECK(!b.c.want.lit);
        b.cmd("t3");
        CHECK(b.says("REFUSED"));
    }
}

static void button() {
    Button k;
    int presses = 0;
    for (int i = 0; i < 500; i++) presses += k.step(true);  // stuck from the start
    CHECK(presses == 0);
    for (int i = 0; i < 10; i++) presses += k.step(false);
    for (int i = 0; i < 5; i++) presses += k.step(i % 2);  // bounce
    CHECK(presses == 0);
    for (int i = 0; i < 500; i++) presses += k.step(true);
    CHECK(presses == 1);
    Bench b;
    int modes = 0;
    for (int i = 0; i < 9; i++) {
        b.c.button(b.now);
        b.run(12000);
        modes |= 1 << b.c.mode;
        CHECK(b.trip == Trip::NONE && b.peak < 0.51f);  // the button never asks for more than 0.5 A
        if (b.c.mode == 3) CHECK(b.c.want.level > 0);
    }
    CHECK(modes == 0x1ff && b.c.mode == 0);
}

static void commands() {
    Bench b;
    for (const char *s : {"t9", "t6 line", "t6 clock pink", "t6 clock red 1", "t6 three 1", "t6 lines red", "t6 red", "t7 clock", "t7 lines", "t6 lines 1", "t2x", "t22", "t2 abc", "t2 nan", "t2 inf", "t2 -1", "t2 0x1", "t2 1e0", "t2 0.5 pink", "t2 0.5 red 3", "t0 1", "clock 15", "clock 10.5", "clock 5", "clock 9", "clock 12", "clock", "refresh", "refresh 100", "refresh 0", "refresh 200.5",
                          "drive 4", "drive -1", "tone 1999", "tone 4001", "tone 2700.5", "tone x", "tone 2700 0", "tone 2700 601", "tone 2700 1 1", "tone on", "tap", "tap 0", "tap 32", "tap 1.5", "phase 2", "chip x", "cal offset 101", "cal scale 0.79", "cal scale 1.26", "cal scale nan", "cal", "cal x 1", "board 0", "board 100",
                          "wifi", "wifi pass short", "wifi name 123456789012345678901234567890123", "allow 1", "a b c d e", "test", "t4 loud", "t8 pink"}) {
        b.cmd(s);
        if (!b.says("REFUSED")) printf("not refused: %s\n", s);
        CHECK(b.says("REFUSED") && b.c.mode == 0 && !b.c.save && !b.c.want.allowed);
    }
    b.cmd("  T2   0.5  RED ");
    CHECK(b.c.mode == 2 && b.c.want.pic == Pic::RED);
    b.cmd("cal offset -12.5");
    CHECK(b.c.save && b.c.st.cal.offset_mv == -12.5f && b.c.mode == 0);
    b.cmd("cal scale 1.05");
    b.cmd("board 3");
    b.cmd("wifi name My Net 2");
    b.cmd("wifi pass Pass Word");
    CHECK(!strcmp(b.c.st.ssid, "My Net 2") && !strcmp(b.c.st.pass, "Pass Word") && !b.says("Pass"));
    CHECK(b.c.st.board == 3 && stored_ok(b.c.st));
    CHECK(std::fabs(cor_a(0.5f * 500 / 1.05f - 12.5f, b.c.st.cal) - 0.5f) < 1e-4f);
    b.cmd("wifi clear");
    CHECK(!b.c.st.ssid[0] && !b.c.st.pass[0]);
    b.cmd("clock 20");
    b.cmd("phase true");
    b.cmd("drive 0");
    CHECK(b.c.mhz == 20 && b.c.phase && b.c.drive == 0 && max_level(20) == 48);
    b.cmd("clock 8");
    CHECK(b.says("Clock set") && b.c.mhz == 8 && b.c.mode == 0 && max_level(8) == 56);
    for (int mhz : {8, 10, 16, 20}) CHECK(divider(mhz) * mhz == 160);
    b.cmd("test hang");
    CHECK(b.c.test == 'h');
    b.cmd("help");
    CHECK(strlen(b.said) < sizeof b.c.say - 1 && b.says("without a panel"));
    Stored bad;
    bad.cal.scale = 0.1f;
    CHECK(!stored_ok(bad));
    bad = Stored{};
    bad.version = 0xffffffff;
    CHECK(!stored_ok(bad));

    LineReader r;
    auto feed = [&](const char *s) { bool done = false; while (*s) done = r.push(*s++); return done; };
    CHECK(feed("t2\b1\r") && !strcmp(r.line, "t1"));
    CHECK(!feed("\n"));
    char big[300];
    memset(big, 'a', 299), big[298] = '\n', big[299] = 0;
    CHECK(!feed(big));  // too long: thrown away, not cut
    CHECK(feed("\x01t0\n") && !strcmp(r.line, "t0"));
    feed("wifi pass 1");
    CHECK(r.secret());
}

// The pin of the buzzer, as the RMT unit drives it after each order of core.hpp
static void buzzer() {
    for (int hz = TONE_MIN_HZ; hz <= TONE_MAX_HZ; hz += 10)
        for (uint32_t ms : {0, 1, 100, 500, 1000, 4999, 5000, 5001, 600000}) {
            const Tone t = tone_of(hz, ms);
            CHECK(t.half_us >= 125 && t.half_us <= 250 && std::fabs(500000.f / t.half_us / hz - 1) < 0.005f);
            CHECK(t.repeats >= 1 && t.repeats <= 1023 && t.us() <= 5010000);  // longer would need an interrupt to end it
            if (ms >= 100 && ms <= 5000) CHECK(std::abs((int)t.us() - (int)ms * 1000) <= 10000);
        }
    CHECK(tone_of(0, 1000).half_us == 250 && tone_of(1, 1000).half_us == 250 && tone_of(100000, 1000).half_us == 125);
    struct Played {
        int sounding = 0, pieces = 0, last = 0;
    };
    auto play = [](Bench &b, int ms) {  // how long the pin really moves
        Played p;
        uint32_t id = b.c.want.tone_id - (b.c.want.tone_hz != 0), left = 0;
        for (int i = 0; i < ms; i++) {
            if (!b.c.want.tone_hz) left = 0;
            else if (b.c.want.tone_id != id) id = b.c.want.tone_id, left = tone_of(b.c.want.tone_hz, b.c.want.tone_ms).us() / 1000, p.pieces++;
            if (left) left--, p.sounding++, p.last = i;
            b.ms();
        }
        return p;
    };
    Bench b;
    b.run(100);
    CHECK(!b.c.want.tone_hz && play(b, 5000).sounding == 0);  // silent from the start
    b.cmd("tone");
    CHECK(b.says("Tone of 2700 Hz for 1.0 s") && b.says("no buzzer on this board"));
    Played p = play(b, 5000);
    CHECK(p.pieces == 1 && std::abs(p.sounding - 1000) < 20 && !b.c.want.tone_hz && b.says("Tone ended"));
    b.cmd("tone 3000 12");
    p = play(b, 20000);
    CHECK(p.pieces == 3 && std::abs(p.sounding - 12000) < 60 && p.last < 12100 && !b.c.want.tone_hz);
    b.cmd("tone 2000 600");
    b.run(3000);
    b.main_runs = false;  // the main loop hangs: the piece that plays is the last one
    CHECK(play(b, 60000).last < 5100);
    Bench t;  // the picture stays, and each new mode, a trip and a restart are silent
    t.cmd("t2 0.5");
    t.run(12000);
    const int level = t.c.want.level;
    for (const char *s : {"t2 0.5", "t0", "clock 10", "forbid", "tone off"}) {
        t.cmd("tone 2700 600");
        t.run(6000);
        CHECK(t.c.want.tone_hz == 2700);
        const uint32_t id = t.c.want.tone_id;
        t.cmd(s);
        CHECK(!t.c.want.tone_hz);
        t.cmd("tone");
        CHECK(t.c.want.tone_id > id);  // the hardware side sees a new order
    }
    t.cmd("t2 0.5");
    t.run(12000);
    t.cmd("tone 2700 600");
    t.run(500);
    CHECK(t.c.want.lit && t.c.want.level == level && t.c.mode == 2);
    t.forced = 0;
    t.run(200);
    CHECK(t.trip != Trip::NONE && !t.c.want.tone_hz);
    t.cmd("tone 2700 600");
    t.c.start(Reset::CRASH, Last{}, t.now);
    CHECK(!t.c.want.tone_hz);
}

static void motion() {
    CHECK(U8_ADDRESS == WIRED_U8 && U9_ADDRESS == WIRED_U9);  // from the board and BOM.md, by prove.py
    CHECK(U9_WHO_AM_I == 0x0F && U9_OUT_X_L == 0x28);  // data sheet p. 35 and 43; the first also in M14
    uint8_t r[64] = {};  // U9 as its data sheet describes it
    Reg setup[U9_REGS];
    u9_setup(9, setup);
    CHECK(setup[0].reg == 0x20 && setup[0].value == 0);
    for (const Reg &s : setup) r[s.reg] = s.value;
    for (const Reg &s : U9_GO) r[s.reg] = s.value;
    CHECK(U9_GO[1].reg == 0x20);                             // starts last
    CHECK(r[0x20] >> 4 == 7 && (r[0x20] >> 2 & 3) == 1);     // ODR 400 Hz, MODE high performance
    CHECK((r[0x21] & 0x08) && (r[0x21] & 0x04) && !(r[0x21] & 0x02) && !(r[0x21] & 0x80));  // BDU, IF_ADD_INC, I2C stays on, no BOOT
    CHECK(!(r[0x22] & 0x20) && !(r[0x22] & 0x10) && !(r[0x22] & 0x08) && !(r[0x22] & 0xC0));  // push-pull, pulsed, active high, no self-test
    CHECK(r[0x23] == 0x40 && (r[0x25] & 0x30) == 0);         // INT1_SINGLE_TAP alone; +/-2 g
    CHECK((r[0x30] & 31) == 9 && (r[0x31] & 31) == 9 && (r[0x32] & 31) == 9 && r[0x32] >> 5 == 7 && !(r[0x30] & 0x80));
    CHECK((r[0x3F] & 0x20) && !(r[0x34] & 0x80));            // INTERRUPTS_ENABLE, single taps
    float g[3];
    const uint8_t six[6] = {0x00, 0x40, 0x00, 0xC0, 0x9C, 0xFF};  // 16384, -16384, -100
    u9_g(six, g);
    CHECK(std::fabs(g[0] - 1) < 0.001f && std::fabs(g[1] + 1) < 0.001f && std::fabs(g[2] + 0.0061f) < 0.0001f);
    const struct { float g[3]; const char *up; } ways[] = {{{1, 0, 0}, "+X"}, {{-1, 0, 0}, "-X"}, {{0, 1, 0}, "+Y"}, {{0, -1, 0}, "-Y"}, {{0.05f, 0, 0.95f}, "+Z"}, {{0, 0.1f, -1.05f}, "-Z"},
                                                           {{0.7f, 0.7f, 0}, "?"}, {{0, 0, 0}, "?"}, {{0, 0, 2}, "?"}};
    for (auto &w : ways) CHECK(!strcmp(up_of(w.g), w.up));

    Ear e;
    e.pulse(5);
    CHECK(e.taps == 1 && e.during == 0);  // right after the start: a tap, there was no tone
    e.tone(true, 1000), e.pulse(1001), e.pulse(5000);
    e.tone(true, 5500), e.pulse(5600);    // the next piece of the same tone
    e.tone(false, 6000), e.pulse(6001), e.pulse(6299);
    e.tone(false, 6290);                  // said again and again by the main loop
    CHECK(e.taps == 1 && e.during == 5);
    e.pulse(6300);
    CHECK(e.taps == 2 && e.during == 5);

    Bench b;
    b.cmd("tap 5");
    CHECK(b.says("REFUSED") && b.says("does not answer") && b.c.tap == TAP_START);
    b.c.u9_id = 0x33;
    b.cmd("tap 5");
    CHECK(b.says("REFUSED"));
    b.c.u9_id = U9_ID;
    b.cmd("tap 6");
    CHECK(b.c.tap == 6 && b.c.tap_id == 1 && b.says("0.38 g"));  // 6 x 62.5 mg
    char line[400];
    Shown s;
    status_line(line, sizeof line, b.c, s, Reset::POWER);
    CHECK(strstr(line, " g=none reset="));
    s.motion = true, s.g[1] = -1, s.taps = 3, s.during = 2;
    b.c.want.tone_hz = 2700;
    status_line(line, sizeof line, b.c, s, Reset::POWER);
    CHECK(strstr(line, " g=0.00/-1.00/0.00 up=-Y taps=3+2 TONE reset="));
    const uint8_t mac[6] = {};
    for (int id : {-1, 0x33, 0x44}) {
        b.c.u9_id = id;
        info_line(line, sizeof line, b.c, Reset::POWER, 0, mac, 8, 2);
        CHECK(strstr(line, id < 0 ? " u9=none" : id == 0x33 ? " u9=0x33" : " u9=0x44"));
    }
    CHECK(strstr(u9_text(-1), "does not answer") && strstr(u9_text(-1), "Normal on a board without it") && strstr(u9_text(0x33), "WRONG IDENTITY") && !*u9_text(0x44));
    CHECK(strstr(u9_text(0), "WRONG IDENTITY"));
}

static void joint_test() {
    char line[700];
    auto run = [&](SimPins &p, int psram = 2) { return joints(p, psram, line, sizeof line), !strncmp(line, "Joints good", 11); };
    {
        SimPins p;
        CHECK(run(p) && !p.undefined && strstr(line, "29 pins") && strstr(line, "Not judged: USB, GPIO9, R22"));
        for (int g : {2, 9, 19, 20, 21, 43, 44}) CHECK(!p.pulled.count(g));  // buzzer, guard, USB, OE, serial line
        for (int g : {0, 1, 4, 5, 41}) CHECK(!p.driven.count(g));             // what a button or another chip can drive
        for (int g = 26; g < 35; g++) CHECK(!p.pulled.count(g));              // flash and PSRAM
        CHECK(p.driven.size() == 24);
    }
    for (int mb : {8, 16, -1}) {
        SimPins p;
        CHECK(run(p, mb) && strstr(line, "GPIO35 to 37 (PSRAM)"));
        for (int g : {35, 36, 37}) CHECK(!p.pulled.count(g));
    }
    for (const Joint &j : JOINTS) {
        if (!j.part) continue;
        SimPins p;  // the resistor, or the pin of U3, is loose
        p.outside.erase(j.gpio);
        CHECK(!run(p) && !p.undefined && strstr(line, j.part));
    }
    // every pair of neighbours at U3 that this test promises: all but those with USB_DM, GPIO9 beside nothing else, and those that an earlier step finds
    const int order[] = {4, 5, 6, 7, 15, 16, 17, 18, 8, 19, 20, 3, 46, 9, 10, 11, 12, 13, 14, 21, 47, 48, 45, 0, 35, 36, 37, 38, 39, 40, 41, 42, 44, 43, 2, 1};
    int seen = 0, named = 0;
    for (size_t i = 0; i + 1 < sizeof order / sizeof *order; i++) {
        const int a = order[i], b = order[i + 1];
        SimPins p;
        p.bridges.insert({a, b});
        const bool good = run(p);
        const bool other_step = a == 19 || b == 19 || (a == 41 && b == 42) || a == 44 || a == 43 || a == 4;
        CHECK(other_step || (!good && !p.undefined));
        seen += !good;
        const Joint *two[2];
        int free_lines = 0;
        for (const Joint &j : JOINTS)
            if (!j.part && (j.gpio == a || j.gpio == b)) two[free_lines++] = &j;
        if (free_lines < 2) continue;
        char want[100];  // these two pins, and no other pair
        snprintf(want, sizeof want, "Joints BAD: GPIO%d and GPIO%d (U3.%d, U3.%d) are joined. Not judged", two[0]->gpio, two[1]->gpio, two[0]->pad, two[1]->pad);
        CHECK(!strncmp(line, want, strlen(want)));
        named++;
    }
    CHECK(seen >= 29 && named == 18);
    {
        SimPins p;  // not only neighbours at U3: CLK and the data of D2 at U5
        p.bridges.insert({6, 5});
        CHECK(!run(p) && strstr(line, "GPIO6 (U3.6) stays low"));
        SimPins many;
        for (int g : {6, 7, 15, 16, 17, 18}) many.bridges.insert({g, 2});
        CHECK(!run(many) && strstr(line, "GPIO16 (U3.9) stays") && strstr(line, "And 2 more") && strlen(line) < sizeof line - 100);
        SimPins letter;
        letter.typing = true;
        CHECK(run(letter));  // somebody types while it runs
        SimPins without;
        without.u9 = false, without.outside.erase(1);
        CHECK(run(without) && !strstr(line, "MOTION_INT"));
        SimPins deaf;
        deaf.obeys = false;
        CHECK(run(deaf) && strstr(line, "MOTION_INT (U9 does not obey)"));
    }
    CHECK(U9_RELEASED.reg == 0x22 && U9_RELEASED.value == 0x28);  // PP_OD and H_LACTIVE
    Bench b;
    b.cmd("joints");
    CHECK(b.says("REFUSED") && b.says("development board") && b.says("no pin touched") && !b.c.ask);
    b.c.real_board = true;
    b.cmd("joints");
    CHECK(b.c.ask == 'j' && !b.c.want.lit);
    b.c.ask = 0;
    for (const char *mode : {"t1", "t7", "t4"}) {
        b.cmd(mode), b.cmd("joints");
        CHECK(b.says("REFUSED") && !b.c.ask);
        b.cmd("t0");
    }
    b.cmd("tone 2700 5"), b.cmd("joints");
    CHECK(b.says("REFUSED") && !b.c.ask);
}

static void small() {
    for (int mhz : {8, 10, 16, 20})
        for (int l = 0; l <= max_level(mhz); l++) CHECK(max_level(mhz) * brightness(l, max_level(mhz)) / 255 == l);  // as in the library
    CHECK(since(5, 10) == 0 && since(5, 0xfffffff0u) == 21);
    Average a;
    for (int i = 0; i < 1000; i++) a.add(i);
    CHECK(a.full() && std::fabs(a.mean() - 949.5f) < 0.01f);
    CHECK(std::fabs(lux(5, 10000) - 42) < 0.01f && std::fabs(lux(3, 1000) - 33.6f) < 0.01f);
    CHECK(LUX[4].conf == 0x0880 && LUX[0].conf == 0x1000);
    for (float light : {0.f, 1.f, 10.f, 100.f, 400.f, 1000.f, 5000.f}) {  // the range settles, without swinging
        int range = 0, same = 0;
        for (int i = 0; i < 20; i++) {
            const int next = next_range(range, (uint16_t)std::fmin(65535.f, light / LUX[range].lx));
            same = next == range ? same + 1 : 0;
            range = next;
        }
        CHECK(same > 10);
    }
}

int main() {
    climb(), allow(), too_much(), sensor(), hang(), t3(), other_modes(), set_up_again(), full_radio(), simulated(), watch(), lines(), ten_lines(), clock_pictures(), signal_mode(), start(), button(), commands(), buzzer(), motion(), joint_test(), small();
    printf("%d checks, %d failed\n", checks, fails);
    return fails != 0;
}
