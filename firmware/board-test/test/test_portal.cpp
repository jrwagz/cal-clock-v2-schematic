// SPDX-License-Identifier: CERN-OHL-P-2.0
// The rules of the program for the Adafruit Matrix Portal S3, which has no current sensor: c++ -std=c++17 -DMATRIXPORTAL test/test_portal.cpp && ./a.out
// prove.py runs this, and plants faults.
#include <random>
#include <set>
#include "../src/core.hpp"
#include "../src/board.h"

using namespace core;
static_assert(PORTAL);

static int fails = 0, checks = 0;
#define CHECK(x) (checks++, (x) ? 0 : (fails++, printf("FAILED line %d: %s\n", __LINE__, #x)))

struct Bench {
    Control c;
    Guard g;
    uint32_t now = 1000, beat = 1000;
    bool main_runs = true;
    Trip trip = Trip::NONE;
    float most = 0;         // A, the worst panel
    std::string said;

    Bench() { c.start(Reset::POWER, Last{}, now); said = c.say; c.say[0] = 0; }
    float amps() const { return WORST_IDLE_A + (c.want.lit && c.want.pic != Pic::BLACK ? WORST_PEAK_A * c.want.level / 64 : 0); }
    void run(int n) {
        while (n--) {
            now++;
            const Trip t = g.step(c.want, c.st.cal, true, 0, now, beat);
            if (t != Trip::NONE && trip == Trip::NONE) trip = t, c.want.lit = false;
            most = std::fmax(most, amps());
            if (now % 10 || !main_runs) continue;
            beat = now;
            if (trip != Trip::NONE) c.tripped(trip, 0, now), trip = Trip::NONE;
            c.tick(0, true, now);
            hear();
        }
    }
    void hear() { if (c.say[0]) said = c.say, c.say[0] = 0; }
    void cmd(const char *s) {
        char b[100];
        snprintf(b, sizeof b, "%s", s);
        c.command(b, now), hear();
    }
    bool no(const char *s) { const Want w = c.want; cmd(s); return has("REFUSED") && w.epoch == c.want.epoch && w.level == c.want.level; }
    bool has(const char *s) const { return said.find(s) != std::string::npos; }
    bool holds(const char *s, int level) { cmd(s), run(8000); return c.holding && c.want.lit && c.want.level == level; }
};

int main() {
    // It says at the start and in each line that nothing measures
    Bench b;
    CHECK(b.has("Dark, mode T0") && b.has("NO CURRENT SENSOR: only your meter protects the panel"));
    char line[300];
    status_line(line, sizeof line, b.c, Shown{}, Reset::POWER);
    CHECK(strstr(line, " PORTAL ") && strstr(line, "NO CURRENT SENSOR") && !strstr(line, "gpio9") && !strstr(line, "cor=") && strlen(line) < 250);
    b.cmd("help");
    CHECK(b.has("NO CURRENT SENSOR") && b.has("crash: the panel must go dark"));  // the end is not cut off
    const uint8_t mac[6] = {};
    info_line(line, sizeof line, b.c, Reset::POWER, OE_HELD, mac, 8, 2);
    CHECK(strstr(line, "-matrixportal "));

    // Level 5 is the most without "allow", for every picture
    for (const char *s : {"t1", "t2", "t2 red", "t2 green", "t2 blue", "t5", "t6", "t6 lines", "t6 clock", "t6 clock red", "t6 three amber", "t8 white"}) CHECK(Bench().holds(s, 5));
    CHECK(Bench().no("level 6") && Bench().no("level 0") && Bench().no("level 2.5") && Bench().no("level") && Bench().no("t2 0.5") && Bench().no("t2 red 1") && Bench().no("t5 1.5") && Bench().no("t3"));
    Bench d;
    const struct { const char *s; Pic p; } inks[] = {{"t2", Pic::WHITE}, {"t2 white", Pic::WHITE}, {"t2 red", Pic::RED}, {"t2 green", Pic::GREEN}, {"t2 blue", Pic::BLUE}};
    for (auto &i : inks) CHECK(d.holds(i.s, 5) && d.c.want.pic == i.p);

    // The level follows the command, one step at a time, also in the picture that is on
    Bench e;
    CHECK(e.holds("t2", 5) && e.holds("level 2", 2) && e.holds("level 4", 4));
    e.cmd("t3"), e.run(700);
    CHECK(e.c.mode == 3 && e.c.want.level == 4);
    e.cmd("level 1");  // T3 blinks at the level that t2 found: it has to look again
    CHECK(!e.c.want.lit && e.no("t3"));
    e.cmd("allow");
    CHECK(e.no("level 33") && e.holds("t2", 1) && e.holds("level 32", 32));
    e.cmd("level 3");
    CHECK(e.c.want.level == 3);  // down at once
    CHECK(e.holds("t2", 3) && e.holds("level 32", 32));
    e.cmd("t0"), e.cmd("level 3");
    CHECK(e.no("t3"));  // not at the 32 that t2 held before
    CHECK(e.holds("t2", 3));
    CHECK(e.holds("level 20", 20));
    e.cmd("forbid");
    CHECK(!e.c.want.lit && e.no("level 6") && e.no("t3") && e.holds("t2", 5));

    // After a restart nothing is allowed, and the text says what ran
    e.cmd("allow"), e.cmd("level 30");
    Last last;
    last.magic = LAST_MAGIC, last.mode = 2, last.level = 30, last.trip = Trip::CRASH;
    e.c.start(Reset::CRASH, last, e.now), e.hear();
    CHECK(e.has("Before the restart: T2, level 30, protection:") && e.has("NO CURRENT SENSOR") && !e.c.want.allowed && e.holds("t2", 5));

    // A hang: dark after half a second, and "allow" is gone
    Bench h;
    h.cmd("allow"), h.cmd("level 32");
    CHECK(h.holds("t2", 32));
    h.main_runs = false, h.run(HANG_MS + 20);
    CHECK(!h.c.want.lit && h.trip == Trip::HANG);
    h.main_runs = true, h.beat = h.now, h.run(20);
    CHECK(h.has("DARK: main loop hung") && !h.has(" A.") && h.no("level 6") && h.c.mode == 0 && h.holds("t2", 5));

    // "watch" works as on our board
    Bench w;
    w.cmd("t2"), w.cmd("watch 3"), w.run(2900);
    CHECK(w.c.want.lit);
    w.run(200);
    CHECK(!w.c.want.lit && w.has("the computer went silent"));

    // What the board has not got
    for (const char *s : {"joints", "tone", "tone 2700 1", "tone off", "tap 9", "cal offset 1", "cal scale 1", "test panel", "test stuck", "t8 led", "t8 white led"}) {
        Bench n;
        CHECK(n.no(s) && n.has("not on this board") && !n.c.want.tone_hz && n.c.want.sim == Sim::OFF);
    }

    // The share of light, and the factor from the meter to the peak
    Pins p;
    p.clk_mhz = 10, p.oe_low = 7.3f;
    pins_line(line, sizeof line, p);
    CHECK(strstr(line, "oe_low=7.3%") && strstr(line, "Peak = meter x 13.7"));
    p.oe_low = 0;
    pins_line(line, sizeof line, p);
    CHECK(!strstr(line, "inf") && strstr(line, "Dark"));

    // Any commands in any order, with the worst panel of the plan
    const char *words[] = {"t0", "t1", "t2", "t2 red", "t2 blue", "t3", "t4", "t4 full", "t5", "t6", "t6 lines", "t6 clock", "t6 three green", "t7", "t8", "t8 white", "t9 6 white", "level 1", "level 3", "level 5", "level 6", "level 20", "level 32",
                           "forbid", "clock 8", "clock 10", "clock 16", "clock 20", "refresh 60", "refresh 500", "phase true", "drive 3", "chip fm6126a", "watch 5", "wifi name a", "wifi pass abcdefgh", "t2 2.1", "help", "info", "pins"};
    for (const bool allow : {false, true}) {
        std::mt19937 dice(217);
        Bench r;
        bool lit = false;
        for (int i = 0; i < 4000; i++) {
            if (allow && i % 7 == 0) r.cmd("allow");
            if (dice() % 20 == 0) r.c.button(r.now), r.hear();
            r.cmd(words[dice() % (sizeof words / sizeof *words)]);
            r.run(1 + dice() % (dice() % 8 ? 1500 : 9000));
            lit |= r.c.want.lit;
            CHECK(r.c.want.level <= (r.c.want.allowed ? 32 : 5));
        }
        CHECK(lit && r.most > (allow ? 1.9f : 0.4f) && r.most < (allow ? 2.1f : 0.5f));
        printf("%s: the worst panel takes %.2f A at most\n", allow ? "with allow   " : "without allow", r.most);
    }

    // Its pins: each one once; GPIO21 is never a line; none belongs to USB, to the flash, or to the LIS3DH
    const std::set<int> lines = {PIN_R1, PIN_G1, PIN_B1, PIN_R2, PIN_G2, PIN_B2, PIN_A, PIN_B, PIN_C, PIN_D, PIN_LAT, PIN_CLK, PIN_OE, PIN_LED, PIN_USER, PIN_SDA, PIN_SCL, PIN_UART_TX, PIN_UART_RX};
    CHECK(lines.size() == 19 && PIN_OE == 14 && PIN_E == 21);
    for (int g : {21, 19, 20, 26, 27, 28, 29, 30, 31, 32, 15}) CHECK(!lines.count(g));

    printf("%d checks, %d failed\n", checks, fails);
    return fails != 0;
}
