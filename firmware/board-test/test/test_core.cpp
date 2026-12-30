// SPDX-License-Identifier: CERN-OHL-P-2.0
// c++ -std=c++17 -Wall -Wextra -Werror test/test_core.cpp && ./a.out      (or: ./prove.py, which also plants faults)
#include <algorithm>
#include "../src/core.hpp"

using namespace core;

static int fails = 0, checks = 0;
#define CHECK(x) (checks++, (x) ? 0 : (fails++, printf("FAILED line %d: %s\n", __LINE__, #x)))

// The board without a board: a panel with an idle current and a current that grows with the brightness, the 1 ms filter
// of R19 and C13, the guard every ms and the main loop every 10 ms, wired as in main.cpp.
struct Bench {
    Control c;
    Guard g;
    float idle = 0.12f, full = 3.0f;  // A at 100 % width, white
    float forced = -1;                // mV, for a broken sensor
    bool adc = true, main_runs = true;
    uint32_t now = 0xffffff00u - 5000;  // passes the wrap of the ms counter
    uint32_t beat = now;
    float mv = 0, peak = 0;
    int max_jump = 0, last_level = 0, min_gap = 1 << 30;
    uint32_t last_step = 0;
    Trip trip = Trip::NONE;
    char said[900] = "";

    Bench() { c.start(Reset::POWER, Last{}, now); }
    float amps() const {
        if (!c.want.lit) return idle;
        const float share = c.want.pic == Pic::CHECKER ? 0.5f : c.want.pic == Pic::LINES ? 0.31f : c.want.pic >= Pic::RED ? 0.33f : c.want.pic == Pic::WHITE ? 1.f : 0.f;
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
    CHECK(strstr(line, " wifi=-dBm reset="));
    s.online = true, s.rssi = -42, s.channel = 11, s.ap[0] = 0xa, s.ap[1] = 0xbc;
    status_line(line, sizeof line, w.c, s, Reset::POWER);
    CHECK(strstr(line, " wifi=-42dBm ap=11/0abc reset="));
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
    for (const char *s : {"t9", "t6 line", "t7 lines", "t6 lines 1", "t2x", "t22", "t2 abc", "t2 nan", "t2 inf", "t2 -1", "t2 0x1", "t2 1e0", "t2 0.5 pink", "t2 0.5 red 3", "t0 1", "clock 15", "clock 10.5", "clock", "refresh", "refresh 100", "refresh 0", "refresh 200.5",
                          "drive 4", "drive -1", "phase 2", "chip x", "cal offset 101", "cal scale 0.79", "cal scale 1.26", "cal scale nan", "cal", "cal x 1", "board 0", "board 100",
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

// U6, a 1 ms filter (C11 with only 10 k; R16 = 47 k smooths more) and an ADC with two ranges, in a lamp that goes fully dark `hz` times per second.
struct Lamp {
    LightMean l;
    float mean = 0, hz = 100, phase = 0, error = 0, out = 0;  // error: of the 12 dB range, mV
    int wave = 0, changes = 0;                                // 0 sine, 1 half waves, 2 steady
    uint32_t t = 0;
    void run(int n) {
        static const float full[2] = {950, 3100};
        while (n--) {
            for (int i = 0; i < 10; i++) {
                const float x = std::fmod(hz * (t + i / 10.f) / 1000 + phase, 1.f) * 3.14159265f;
                out += (mean * (wave == 0 ? 1 + std::sin(2 * x) : wave == 1 ? 1.5707963f * std::sin(x) : 1) - out) * 0.0952f;
            }
            const int before = l.range;
            l.step(t++, [&](int r, int &raw) { return raw = (int)(std::fmin(std::fmax(out + (r ? error : 0), 0.f), full[r]) / full[r] * 4095 + 0.5f), true; },
                   [&](int r, int raw) { return raw * full[r] / 4095; });
            changes += l.range != before;
        }
    }
};
static void lamp() {
    for (float hz : {100.f, 120.f})
        for (int wave : {0, 1})
            for (float mean : {20.f, 100.f, 400.f, 700.f, 1500.f})  // 400: only the peaks pass 0 dB
                for (int k = 0; k < 20; k++) {
                    Lamp a;
                    a.hz = hz, a.wave = wave, a.mean = mean, a.phase = k / 20.f;
                    a.run(600);
                    CHECK(std::fabs(a.l.mv / mean - 1) <= 0.02f);
                }
    for (float error : {-50.f, 0.f, 50.f})
        for (int mv = 500; mv <= 1000; mv += 10)
            for (int wave : {0, 2}) {  // the mains drifts, so the 25 readings hit other peaks each time
                Lamp a;
                a.wave = wave, a.hz = 99.9f, a.error = error, a.mean = wave ? mv : mv / 1.85f;
                a.run(6000);
                CHECK(a.changes <= 1 && (mv > 790 || a.l.range == 0) && (mv < 900 || a.l.range == 1));
                a.mean = 200, a.wave = 2;  // darker: back to the good range, and by its calibration
                a.run(400);
                CHECK(a.l.range == 0 && std::fabs(a.l.mv - 200) < 2);
            }
    LightMean dead;  // no reading: no value, and no mean of what is left
    for (int i = 0; i < 1000; i++) dead.step(i, [&](int, int &raw) { return raw = 1000, i % 40 != 0; }, [](int, int raw) { return (float)raw; });
    CHECK(dead.mv == 0);
}

static void small() {
    for (int mhz : {10, 16, 20})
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
    climb(), allow(), too_much(), sensor(), hang(), t3(), other_modes(), set_up_again(), full_radio(), simulated(), watch(), lines(), ten_lines(), signal_mode(), start(), button(), commands(), lamp(), small();
    printf("%d checks, %d failed\n", checks, fails);
    return fails != 0;
}
