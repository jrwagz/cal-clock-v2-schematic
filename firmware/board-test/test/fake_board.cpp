// SPDX-License-Identifier: CERN-OHL-P-2.0
// A development board that is not there, for devboard.py: the real rules and the real text, simulated hardware.
// Speaks on stdin and stdout. Argument: how many times faster than real time. SIGUSR1 = the RESET button.
#include <csignal>
#include <ctime>
#include <fcntl.h>
#include <unistd.h>
#include "../src/core.hpp"

using namespace core;

static volatile sig_atomic_t pressed;
static double speed;
static uint32_t ms() {
    timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint32_t)((t.tv_sec % 100000 * 1000.0 + t.tv_nsec / 1e6) * speed);
}
static void print(const char *s) {
    for (size_t n = strlen(s); n;) {
        const ssize_t k = write(1, s, n);
        if (k > 0) s += k, n -= k;
        else usleep(200);
    }
}

static Stored flash;
static Last last;

static Reset boot(Reset why) {
    Control c;
    Guard g;
    LineReader reader;
    char line[1000], start_text[sizeof c.say];
    const uint32_t t0 = ms(), route = why == Reset::POWER ? OE_RESET : OE_HELD;
    const uint8_t mac[6] = {2, 0, 0, 0, 0, 1};
    c.st = flash;
    c.start(why, last, 0);
    strcpy(start_text, c.say);
    last = Last{};
    last.magic = LAST_MAGIC;
    uint32_t beat = 0, step = 0;
    auto info = [&] { info_line(line, sizeof line, c, why, route, mac, 16, 8), print(line); };
    print("CalClock board test firmware, fake\r\n");
    info();
    for (bool hung = false;;) {
        const uint32_t now = ms() - t0;
        if (pressed) return pressed = 0, Reset::POWER;
        if (hung && now - beat > 3000) return Reset::WATCHDOG;
        for (; step < now; step++) {
            const Trip t = g.step(c.want, c.st.cal, true, sim_mv(c.want, 3), step, hung ? beat : step);
            if (t == Trip::NONE) continue;
            last.trip = t;
            c.want.lit = false;
            if (!hung) c.tripped(t, raw_a(g.avg.mean()), now), print(c.say), print("\r\n"), c.say[0] = 0;
        }
        if (hung) {
            usleep(500);
            continue;
        }
        beat = now;
        char ch;
        while (read(0, &ch, 1) == 1) {
            const bool done = reader.push(ch);
            const char echo[2] = {ch, 0};
            print(ch == '\r' ? "\r\n" : echo);
            if (done) {
                c.command(reader.line, now);
                break;
            }
        }
        c.tick(g.avg.mean(), g.avg.full(), now);
        last.mode = c.mode, last.level = c.want.level, last.amps = raw_a(g.avg.mean());
        if (c.say[0]) print(c.say), print("\r\n"), c.say[0] = 0;
        if (c.save) flash = c.st, c.save = false;
        if (c.ask == 'i') info(), print(start_text), print("\r\n");
        if (c.ask == 'p') {
            Pins p;
            p.clk_mhz = c.want.pic == Pic::NONE ? 0 : c.mhz;
            p.r1_mhz = c.want.six ? 0.97f : c.want.pic == Pic::CHECKER ? c.mhz / 2.f : 0;
            p.oe_low = c.want.lit ? 100.f * c.want.level / 64 : 0;
            p.inverted = c.phase;
            p.drive = c.drive;
            pins_line(line, sizeof line, p), print(line);
        }
        c.ask = 0;
        if (c.test == 'h') hung = true;
        if (c.test == 'c') return last.trip = Trip::CRASH, Reset::CRASH;
        if (c.status_due(now)) {
            Shown s;
            s.t = now;
            s.mv = g.avg.mean();
            status_line(line, sizeof line, c, s, why), print(line);
        }
        usleep((useconds_t)(10000 / speed));
    }
}

int main(int n, char **v) {
    speed = n > 1 ? atof(v[1]) : 1;
    signal(SIGUSR1, [](int) { pressed = 1; });
    fcntl(0, F_SETFL, O_NONBLOCK);
    for (Reset why = Reset::POWER;;) why = boot(why);
}
