// SPDX-License-Identifier: CERN-OHL-P-2.0
// The display library's own code, on a computer: what does it send to the pins, and what would the panel show?
// Only the chip's part is replaced (Bus_Parallel16 and a few ESP-IDF names). prove.py builds this with the library's sources.
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <map>
#include <set>
#include <vector>

#include "../src/core.hpp"

// ---- the chip's part
#define IRAM_ATTR
#define ESP_LOGI(...) (void)0
#define ESP_LOGW(...) (void)0
#define ESP_LOGE(...) (fprintf(stderr, __VA_ARGS__), exit(3))
#define MALLOC_CAP_INTERNAL 0
#define MALLOC_CAP_DMA 0
#define MALLOC_CAP_SPIRAM 0
#define heap_caps_malloc(n, caps) malloc(n)
#define heap_caps_free free
#define heap_caps_get_free_size(caps) 0
enum gpio_num_t { NO_PIN = -1 };
enum { GPIO_MODE_OUTPUT };
static std::map<int, int> pin_calls;  // every pin that the library touches itself
inline void gpio_reset_pin(gpio_num_t p) { pin_calls[p]++; }
inline void gpio_set_direction(gpio_num_t p, int) { pin_calls[p]++; }
inline void gpio_set_level(gpio_num_t p, int) { pin_calls[p]++; }
inline void esp_rom_delay_us(int) {}
#define DMA_MAX (4096 - 4)
#define PINS_DEFAULT(X) X(R1) X(G1) X(B1) X(R2) X(G2) X(B2) X(A) X(B) X(C) X(D) X(E) X(LAT) X(OE) X(CLK)
enum { R1_PIN_DEFAULT, G1_PIN_DEFAULT, B1_PIN_DEFAULT, R2_PIN_DEFAULT, G2_PIN_DEFAULT, B2_PIN_DEFAULT, A_PIN_DEFAULT, B_PIN_DEFAULT, C_PIN_DEFAULT, D_PIN_DEFAULT, E_PIN_DEFAULT, LAT_PIN_DEFAULT, OE_PIN_DEFAULT, CLK_PIN_DEFAULT };
static std::vector<std::pair<const uint16_t *, size_t>> chain;  // the DMA descriptors
struct Bus_Parallel16 {
    struct config_t {
        uint32_t bus_freq;
        int8_t pin_wr;
        bool invert_pclk;
        int8_t pin_d0, pin_d1, pin_d2, pin_d3, pin_d4, pin_d5, pin_d6, pin_d7, pin_d8, pin_d9, pin_d10, pin_d11, pin_d12, pin_d13, pin_d14, pin_d15;
    } cfg{};
    const config_t &config() const { return cfg; }
    void config(const config_t &c) { cfg = c; }
    bool init() { return true; }
    void release() {}
    void enable_double_dma_desc() {}
    bool allocate_dma_desc_memory(size_t) { return chain.clear(), true; }
    void create_dma_desc_link(void *p, size_t n, bool) { chain.push_back({(const uint16_t *)p, n / 2}); }
    void dma_transfer_start() {}
    void dma_transfer_stop() {}
    void set_dma_output_buffer(int) {}
};
#include "ESP32-HUB75-MatrixPanel-I2S-DMA.cpp"
#include "ESP32-HUB75-MatrixPanel-leddrivers.cpp"

// How it chooses the divider of the 160 MHz: its own lines, cut out by prove.py. First as our build does it (platformio.ini), then without the build flag.
static int lcd_div_num;
#define S3_LCD_DIV_NUM lcd_div_num
static int divider_of(const Bus_Parallel16::config_t &_cfg) {
#include "divider.inc"
    return _div_num;
}
#undef S3_LCD_DIV_NUM
static int divider_without_flag(const Bus_Parallel16::config_t &_cfg) {
#include "divider.inc"
    return _div_num;
}

static int fails = 0, checks = 0;
#define CHECK(x) (checks++, (x) ? 0 : (fails++, printf("FAILED line %d: %s\n", __LINE__, #x)))

struct Panel : MatrixPanel_I2S_DMA {
    using MatrixPanel_I2S_DMA::MatrixPanel_I2S_DMA;
    const Bus_Parallel16::config_t &bus() { return dma_bus.cfg; }
};

// A 1/16 scan panel: shift registers, latch, row decoder. Counts for how many clocks each LED is lit in one frame.
struct Seen {
    long clocks = 0, lit_at_latch = 0, r1_same = 0, oe_open = 0;
    int on[32][64][3] = {};
};
static Seen look() {
    static Seen s;
    s = Seen{};
    uint16_t shift[64] = {}, latched[64] = {};
    int head = 0, last_r1 = -1;
    for (int pass = 0; pass < 2; pass++)  // the first frame only fills the registers
        for (auto [p, n] : chain)
            for (size_t i = 0; i < n; i++) {
                const uint16_t w = p[i];
                if (pass) {
                    s.clocks++;
                    if (!(w & BIT_OE)) {
                        s.oe_open++;
                        if (w & BIT_LAT) s.lit_at_latch++;
                        const int row = w >> 8 & 15;
                        for (int x = 0; x < 64; x++)
                            for (int k = 0; k < 3; k++) s.on[row][x][k] += latched[x] >> k & 1, s.on[row + 16][x][k] += latched[x] >> (k + 3) & 1;
                    }
                    if (head % 64 && (w & 1) == last_r1) s.r1_same++;  // inside a row
                }
                last_r1 = w & 1;
                shift[head++ % 64] = w;
                if (w & BIT_LAT) std::copy(shift, shift + 64, latched), head = 0;
            }
    return s;
}

int main() {
    for (int mhz : {8, 10, 16, 20}) for (int refresh : {60, 200, 500}) {
        const auto speed = (HUB75_I2S_CFG::clk_speed)(mhz * 1000000);  // as in main.cpp
        CHECK(speed == (mhz == 8 ? HUB75_I2S_CFG::HZ_8M : mhz == 10 ? HUB75_I2S_CFG::HZ_10M : mhz == 16 ? HUB75_I2S_CFG::HZ_16M : HUB75_I2S_CFG::HZ_20M));
        HUB75_I2S_CFG::i2s_pins pins = {8, 10, 18, 17, 11, 16, 15, 12, 7, 13, -1, 14, -1, 6};
        Panel p(HUB75_I2S_CFG(64, 32, 1, pins, HUB75_I2S_CFG::SHIFTREG, HUB75_I2S_CFG::TYPE138, false, speed, 0, false, refresh, 8));
        CHECK(p.begin());
        CHECK(p.bus().pin_d7 == -1 && p.bus().pin_d12 == -1 && p.bus().pin_wr == 6 && !p.bus().invert_pclk && pin_calls.empty());
        lcd_div_num = core::divider(mhz);
        CHECK(divider_of(p.bus()) == (mhz == 8 ? 20 : mhz == 10 ? 16 : mhz == 16 ? 10 : 8));
        CHECK(divider_without_flag(p.bus()) == (mhz <= 10 ? 16 : mhz == 16 ? 10 : 7));  // so HZ_8M alone gives 10 MHz
        const int max = core::max_level(mhz);
        CHECK(max == (mhz <= 10 ? 56 : 48));
        if (refresh == 200) {
            std::set<long> steps;  // how many different brightnesses are there really?
            for (int b = 0; b < 256; b++) p.setBrightness8(b), steps.insert(look().oe_open);
            CHECK((int)steps.size() == max + 1);  // and dark
            p.setBrightness8(128);
        }
        // right after begin(): OE pulses at brightness 128, black
        CHECK(look().oe_open > 0);
        double full = 0, before = 0, step = 0;
        for (int level = 0; level <= max; level++) {
            p.setBrightness8(core::brightness(level, max));
            p.fillScreenRGB888(255, 255, 255);
            const Seen s = look();
            const double share = (double)s.oe_open / s.clocks;  // of the time in which a row is lit
            CHECK(level ? share > 0 : s.oe_open == 0);
            CHECK(s.lit_at_latch == 0);
            for (int y = 0; y < 32; y++)
                for (int x = 0; x < 64; x++)
                    for (int k = 0; k < 3; k++)
                        if (s.on[y][x][k] != s.oe_open / 16) CHECK(!"white is not even"), y = 32, x = 64, k = 3;
            step = std::max(step, share - before);
            before = full = share;
            if (level == max) CHECK(mhz * 1e6 / s.clocks >= refresh), printf("%d MHz, %d asked: %.1f pictures per second, white lit for %.1f %% of the time at most, one step %.2f %%\n", mhz, refresh, mhz * 1e6 / s.clocks, full * 100, step * 100);
        }
        CHECK(step < 0.018);
        p.clearScreen();
        for (int y = 0; y < 32; y++)
            for (int x = 0; x < 64; x++)
                if ((x + y) & 1) p.drawPixelRGB888(x, y, 255, 255, 255);
        const Seen s = look();
        bool right = true;
        for (int y = 0; y < 32; y++)
            for (int x = 0; x < 64; x++) right &= (s.on[y][x][0] > 0) == ((x + y) & 1);
        CHECK(right);           // the checkerboard is where it should be
        CHECK(s.r1_same == 0);  // R1 changes at every clock, as M6 needs
        for (int y = 0; y < 32; y++)
            for (int x = 0; x < 64; x++) {
                auto v = [&](int k) { return core::line_lit(k + y / 16 * 3, y % 16, x) ? 255 : 0; };
                p.drawPixelRGB888(x, y, v(0), v(1), v(2));
            }
        const Seen t = look();
        right = true;
        for (int y = 0; y < 32; y++)
            for (int x = 0; x < 64; x++)
                for (int k = 0; k < 3; k++) right &= (t.on[y][x][k] > 0) == core::line_lit(k + y / 16 * 3, y % 16, x);
        CHECK(right);  // "t6 lines" too
        for (auto pic : {core::Pic::CLOCK, core::Pic::THREE})
            for (const core::Ink &ink : core::INKS) {
                p.clearScreen();
                core::draw_face(p, pic, ink);
                const Seen u = look();
                right = true;
                double sum = 0;
                for (int y = 0; y < 32; y++)
                    for (int x = 0; x < 64; x++)
                        for (int k = 0; k < 3; k++) right &= (u.on[y][x][k] > 0) == (core::face_lit(pic, x, y) && ink.rgb[k]), sum += u.on[y][x][k];
                CHECK(right);
                CHECK(std::abs(sum / (u.oe_open / 16.0 * 3 * 2048) / core::face_share(pic, ink) - 1) < 0.03);  // the part of the full white that the picture draws
            }
        p.fillScreenRGB888(255, 0, 0);
        const Seen red = look();
        CHECK(red.on[20][30][0] > 0 && !red.on[20][30][1] && !red.on[20][30][2]);
        p.clearScreen();
        const Seen black = look();
        CHECK(black.oe_open > 0 && !black.on[5][5][0] && !black.on[31][63][2]);
    }
    for (auto chip : {HUB75_I2S_CFG::FM6124, HUB75_I2S_CFG::FM6126A, HUB75_I2S_CFG::ICN2038S, HUB75_I2S_CFG::MBI5124, HUB75_I2S_CFG::DP3246}) {
        pin_calls.clear();
        Panel p(HUB75_I2S_CFG(64, 32, 1, {8, 10, 18, 17, 11, 16, 15, 12, 7, 13, -1, 14, -1, 6}, chip, HUB75_I2S_CFG::TYPE138, false, HUB75_I2S_CFG::HZ_10M, 0, false, 60, 8));
        CHECK(p.begin() && !pin_calls.count(21));  // the chip start never touches the real OE
        printf("chip setting %d: library sets clkphase to %s\n", (int)chip, p.bus().invert_pclk ? "true" : "false");
    }
    printf("%d checks, %d failed\n", checks, fails);
    return fails != 0;
}
