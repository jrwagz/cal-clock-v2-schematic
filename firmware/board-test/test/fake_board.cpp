// SPDX-License-Identifier: CERN-OHL-P-2.0
// A board that is not there: the real rules and the real text of core.hpp, simulated hardware. Speaks on stdin and stdout.
// SIGUSR1 = the RESET button, or power off and on. Arguments:
//   1  how many times faster than real time. Alone: a development board, for devboard.py
//   2  for validate.py, a clock board with U8, current sensor, resistors and panel: the file with the world around it
//      ("load=1.9 panel=2.9 lux=10", read again all the time)
//   3  the file where it notes each picture that lights the panel, with the refresh rate: "T2@200"
#include <csignal>
#include <ctime>
#include <fcntl.h>
#include <map>
#include <string>
#include <unistd.h>
#include "../src/core.hpp"
#include "sim_pins.hpp"

using namespace core;

static volatile sig_atomic_t pressed;
static double speed;
static bool clock_board;
static const char *world_file, *lit_file;
static std::map<std::string, float> world;

static uint32_t ms() {
    timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint32_t)((t.tv_sec % 100000 * 1000.0 + t.tv_nsec / 1e6) * speed);
}
static void look() {
    if (!clock_board) return;
    FILE *f = fopen(world_file, "r");
    if (!f) return;
    std::map<std::string, float> w;
    char name[30];
    float v;
    while (fscanf(f, " %29[^=]=%f", name, &v) == 2) w[name] = v;
    fclose(f);
    if (!w.empty()) world = w;
}
static float of(const char *name, float otherwise = 0) {
    const auto i = world.find(name);
    return i == world.end() ? otherwise : i->second;
}
static void print(const char *s) {
    for (size_t n = of("mute") ? 0 : strlen(s); n;) {
        const ssize_t k = write(1, s, n);
        if (k > 0) s += k, n -= k;
        else usleep(200);
    }
}
static float amps(const Want &w) {
    float a = of("load");
    if (!of("panel")) return a;
    a += of("idle", 0.15f);  // without light, but in every reading
    if (!w.lit) return a;
    if (w.pic == Pic::BLACK) return a + of("black");
    const float share = w.pic == Pic::WHITE ? 1 : w.pic == Pic::CHECKER ? 0.5f : 0.33f;
    a += of("panel") * share * w.level / 64;
    return a > 1.6f ? a + of("surge") : a;
}

static Stored flash;
static Last last;

static Reset boot(Reset why) {
    Control c;
    Guard g;
    LineReader reader;
    char line[1000], start_text[sizeof c.say];
    const uint32_t t0 = ms(), route = why == Reset::POWER ? OE_RESET : of("route") ? (uint32_t)of("route") : OE_HELD;
    look();
    const uint8_t mac[6] = {2, 0, 0, 0, 0, (uint8_t)of("mac", 1)};
    c.st = flash;
    c.real_board = clock_board && !of("no_u8");
    c.u8_id = of("other_u8") ? 0x0081 : 0xC481;
    c.start(why, last, 0);
    strcpy(start_text, c.say);
    last = Last{};
    last.magic = LAST_MAGIC;
    uint32_t beat = 0, step = 0, epoch = 0;
    float buttons = of("button"), mv = 0, knocks = of("knock"), khz = 0;
    uint32_t tone_id = 0, sound_end = 0, tap_id = 0;
    Ear ear;
    c.u9_id = !clock_board || of("no_u9") ? -1 : of("other_u9") ? 0x33 : U9_ID;
    auto info = [&] { info_line(line, sizeof line, c, why, route, mac, clock_board ? 8 : 16, clock_board ? 2 : 8), print(line), stack_line(line, sizeof line, 5000), print(line), print(u9_text(c.u9_id)), print("\r\n"); };
    print("CalClock board test firmware, simulated\r\n");
    info();
    for (bool hung = false, answered = false;;) {
        const uint32_t now = ms() - t0;
        look();
        if (pressed && (!of("late") || answered)) {
            char lost;
            if (of("late"))
                for (usleep((useconds_t)(of("late") * 1000 / speed)); read(0, &lost, 1) == 1;) {}  // without power it hears nothing
            return pressed = 0, Reset::POWER;
        }
        answered = false;
        if (hung && now - beat > 3000) return Reset::WATCHDOG;
        for (; step < now; step++) {
            mv += ((amps(c.want) * MV_PER_A * of("gain", 1) + of("offset")) - mv) * 0.63f;
            const Trip t = g.step(c.want, c.st.cal, true, sim_mv(c.want, clock_board ? mv : 3), step, hung ? beat : step);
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
                answered = pressed;  // "late": the old run answers once more, then so many ms of silence
                break;
            }
        }
        if (of("button") != buttons) buttons = of("button"), c.button(now);
        c.tick(g.avg.mean(), g.avg.full(), now);
        if (c.want.lit && c.want.pic > Pic::BLACK && of("panel") && c.want.epoch != epoch) {
            epoch = c.want.epoch;
            FILE *f = fopen(lit_file, "a");
            fprintf(f, "T%d@%d\n", c.mode, c.refresh);
            fclose(f);
        }
        // The buzzer, as beep() in main.cpp and the counter of the RMT unit do it. "endless": that counter is broken
        if (!c.want.tone_hz) {
            if (ear.sounds && of("shake")) ear.pulse(now);
            ear.tone(false, now);
            if (!of("endless")) sound_end = std::min(sound_end, now);
        } else if (c.want.tone_id != tone_id) {
            const Tone t = tone_of(c.want.tone_hz, c.want.tone_ms);
            tone_id = c.want.tone_id;
            khz = 500.f / t.half_us;
            sound_end = of("endless") ? 0xffffffff : now + t.us() / 1000;
            ear.tone(true, now);
        }
        if (now < sound_end && of("shake")) ear.pulse(now);  // the board shakes with the buzzer
        for (; knocks < of("knock"); knocks++) ear.pulse(now);
        if (c.tap_id != tap_id) tap_id = c.tap_id, ear.taps = ear.during = 0;
        last.mode = c.mode, last.level = c.want.level, last.amps = raw_a(g.avg.mean());
        if (c.say[0]) print(c.say), print("\r\n"), c.say[0] = 0;
        if (c.save) flash = c.st, c.save = false;
        if (c.ask == 'i') info(), print(start_text), print("\r\n");
        if (c.ask == 'p') {
            Pins p;
            p.clk_mhz = c.want.pic == Pic::NONE ? of("leak") : c.mhz;
            p.r1_mhz = c.want.six ? 0.97f : c.want.pic == Pic::CHECKER ? c.mhz / 2.f : 0;
            p.oe_low = c.want.lit ? 100.f * c.want.level / 64 : 0;
            p.inverted = c.phase;
            p.drive = c.drive;
            if (now < sound_end) p.tone_khz = khz, p.tone_high = 50;
            pins_line(line, sizeof line, p), print(line);
        }
        if (c.ask == 'j') {
            SimPins p;
            if (of("loose_R")) p.outside.erase((int)of("loose_R"));  // the GPIO of the line
            if (of("bridge")) p.bridges.insert({(int)of("bridge") / 100, (int)of("bridge") % 100});  // 605 = GPIO6 and GPIO5
            p.u9 = c.u9_id >= 0;
            joints(p, 2, line, sizeof line), print(line);
        }
        c.ask = 0;
        if (c.test == 'h') hung = true;
        if (c.test == 'c') return last.trip = Trip::CRASH, Reset::CRASH;
        if (c.status_due(now)) {
            Shown s;
            s.chip = of("chip", 40);
            s.motion = c.u9_id == U9_ID;
            s.g[0] = of("gx", 0.02f), s.g[1] = of("gy", -0.03f), s.g[2] = of("gz", 0.99f);
            s.taps = ear.taps, s.during = ear.during;
            s.t = now;
            s.mv = g.avg.mean();
            s.lux = c.real_board ? of("lux") : -1;
            s.online = clock_board && c.want.net;
            s.rssi = of("rssi", -30);
            s.channel = of("other_channel") ? 11 : 6;
            s.ap[1] = of("ap");
            status_line(line, sizeof line, c, s, why), print(line);
        }
        usleep((useconds_t)(10000 / speed));
    }
}

int main(int n, char **v) {
    speed = n > 1 ? atof(v[1]) : 1;
    if (n > 3) clock_board = true, world_file = v[2], lit_file = v[3];
    look();
    signal(SIGUSR1, [](int) { pressed = 1; });
    fcntl(0, F_SETFL, O_NONBLOCK);
    for (Reset why = Reset::POWER;;) why = boot(why);
}
