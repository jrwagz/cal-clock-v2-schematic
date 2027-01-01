// SPDX-License-Identifier: CERN-OHL-P-2.0
// Board test firmware: the hardware side. What is allowed and when is in core.hpp.
#include <cstdarg>

#include "ESP32-HUB75-MatrixPanel-I2S-DMA.h"
#include "core.hpp"
#include "driver/i2c_master.h"
#include "driver/pulse_cnt.h"
#include "driver/rmt_tx.h"
#include "driver/temperature_sensor.h"
#include "driver/uart.h"
#include "driver/usb_serial_jtag.h"
#include "esp_adc/adc_cali_scheme.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_brownout.h"
#include "esp_efuse.h"
#include "esp_efuse_table.h"
#include "esp_event.h"
#include "esp_flash.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_private/gpio.h"
#include "esp_task_wdt.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "lwip/sockets.h"
#include "nvs_flash.h"
#include "oe_high.h"
#include "soc/gpio_struct.h"

using namespace core;

int lcd_div_num = 16;

#ifdef MATRIXPORTAL
constexpr bool ON_PORTAL = true;
#else
constexpr bool ON_PORTAL = false;
#endif

// ---- OE. The display library never gets this pin: it is told "no OE", and we connect its OE signal ourselves.
static const int LINES[] = {PIN_R1, PIN_G1, PIN_B1, PIN_R2, PIN_G2, PIN_B2, PIN_A, PIN_B, PIN_C, PIN_D, PIN_LAT, PIN_CLK};
static portMUX_TYPE mux = portMUX_INITIALIZER_UNLOCKED;
static Trip tripped = Trip::NONE;  // under mux
RTC_NOINIT_ATTR static Last last;  // survives a restart

// The bootloader has already done this. Again here, before Wi-Fi, USB and the display, in case the bootloader is an old one.
__attribute__((constructor)) static void first() { oe_high(), buzzer_low(); }

extern "C" {
void __real_esp_panic_handler(void *info);
void __real_esp_restart_noos(void);
void IRAM_ATTR __wrap_esp_panic_handler(void *info) {
    oe_high();
    buzzer_low();
    if (last.magic == LAST_MAGIC && last.trip == Trip::NONE) last.trip = Trip::CRASH;
    __real_esp_panic_handler(info);
}
// A software restart stops the DMA but leaves the pins with the LCD unit (system_internal.c): one row would stay lit
void IRAM_ATTR __wrap_esp_restart_noos(void) {
    oe_high();
    buzzer_low();
    __real_esp_restart_noos();
}
void IRAM_ATTR esp_task_wdt_isr_user_handler(void) { oe_high(), buzzer_low(); }
}
static void IRAM_ATTR on_brownout() { oe_high(), buzzer_low(); }

static_assert(BIT_OE == 1 << 7);  // the library's OE is data line 7 of the LCD unit
static bool light_on() {
    portENTER_CRITICAL(&mux);
    const bool ok = tripped == Trip::NONE;
    if (ok) esp_rom_gpio_connect_out_signal(PIN_OE, LCD_DATA_OUT0_IDX + 7, false, false);
    portEXIT_CRITICAL(&mux);
    return ok;
}

// ---- Serial line: UART0 at TP8 and TP9, and the same over the chip's own USB if a computer is there
static void print(const char *format, ...) __attribute__((format(printf, 1, 2)));
static void print(const char *format, ...) {
    static char s[1000];
    va_list a;
    va_start(a, format);
    const int n = vsnprintf(s, sizeof s, format, a);
    va_end(a);
    const int len = std::min(n, (int)sizeof s - 1);
    uart_write_bytes(UART_NUM_0, s, len);
    if (usb_serial_jtag_is_connected()) usb_serial_jtag_write_bytes(s, len, 0);  // never waits: a computer that does not read loses text
}
static uint32_t ms() { return (uint32_t)(esp_timer_get_time() / 1000); }

// ---- The guard: reads GPIO9 every ms, above everything else
static Want shared;    // under mux
static Cal shared_cal;  // under mux
static volatile uint32_t main_beat;
static Guard guard;
static float now_mv;  // average over 100 ms, under mux
static bool now_fresh;
static double sum_mv;  // for the line per second, under mux
static int n_mv;
static adc_oneshot_unit_handle_t adc;
static adc_cali_handle_t cali_i;

static adc_cali_handle_t adc_pin(int pin, adc_atten_t atten) {
    adc_unit_t unit;
    adc_channel_t ch;
    ESP_ERROR_CHECK(adc_oneshot_io_to_channel(pin, &unit, &ch));
    assert(unit == ADC_UNIT_1);  // ADC2 does not work beside Wi-Fi
    adc_oneshot_chan_cfg_t cfg = {};
    cfg.atten = atten;
    cfg.bitwidth = ADC_BITWIDTH_12;
    ESP_ERROR_CHECK(adc_oneshot_config_channel(adc, ch, &cfg));
    adc_cali_curve_fitting_config_t c = {};
    c.unit_id = ADC_UNIT_1;
    c.chan = ch;
    c.atten = atten;
    c.bitwidth = ADC_BITWIDTH_12;
    adc_cali_handle_t h = nullptr;
    ESP_ERROR_CHECK(adc_cali_create_scheme_curve_fitting(&c, &h));
    return h;
}

static bool adc_mv(int pin, adc_cali_handle_t cali, int &mv) {
    int raw;
    return adc_oneshot_read(adc, (adc_channel_t)(pin - 1), &raw) == ESP_OK && adc_cali_raw_to_voltage(cali, raw, &mv) == ESP_OK;
}

static void guard_task(void *) {
    ESP_ERROR_CHECK(esp_task_wdt_add(nullptr));
    TickType_t t = xTaskGetTickCount();
    for (;;) {
        int mv = 0;
        const bool ok = PIN_PANEL_I < 0 || adc_mv(PIN_PANEL_I, cali_i, mv);  // without a sensor only the hang is watched
        portENTER_CRITICAL(&mux);
        const Want w = shared;
        const Cal cal = shared_cal;
        portEXIT_CRITICAL(&mux);
        const float used = sim_mv(w, mv);
        const Trip trip = guard.step(w, cal, ok, used, ms(), main_beat);
        portENTER_CRITICAL(&mux);
        if (trip != Trip::NONE) {
            oe_high();
            if (tripped == Trip::NONE) tripped = last.trip = trip;
        }
        now_mv = guard.avg.mean();
        now_fresh = guard.avg.full();
        if (ok) sum_mv += used, n_mv++;
        portEXIT_CRITICAL(&mux);
        esp_task_wdt_reset();
        vTaskDelayUntil(&t, 1);
    }
}

// ---- T7: six lines from one register write, 1 MHz, on CPU 1. Interrupts make short pauses.
static volatile bool six;
static void IRAM_ATTR six_task(void *) {
    constexpr uint32_t mask = 1u << PIN_R1 % 32 | 1u << PIN_G1 % 32 | 1u << PIN_B1 % 32 | 1u << PIN_R2 % 32 | 1u << PIN_G2 % 32 | 1u << PIN_B2 % 32;
    constexpr int bank = PIN_R1 / 32;
    static_assert(PIN_G1 / 32 == bank && PIN_B1 / 32 == bank && PIN_R2 / 32 == bank && PIN_G2 / 32 == bank && PIN_B2 / 32 == bank);
    constexpr uint32_t HALF = CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ / 2;  // 0.5 us
    for (;;) {
        uint32_t t = esp_cpu_get_cycle_count();
        auto wait = [&] {
            t += HALF;
            while ((int32_t)(esp_cpu_get_cycle_count() - t) < 0) {}
            if (esp_cpu_get_cycle_count() - t > HALF) t = esp_cpu_get_cycle_count();  // late: do not catch up
        };
        while (six) {
            if (bank) GPIO.out1_w1ts.val = mask;
            else GPIO.out_w1ts = mask;
            wait();
            if (bank) GPIO.out1_w1tc.val = mask;
            else GPIO.out_w1tc = mask;
            wait();
        }
        vTaskDelay(5);
    }
}

// ---- Panel
static MatrixPanel_I2S_DMA *panel;

static void lines_low(int drive) {
    for (int pin : LINES) {
        const gpio_num_t p = (gpio_num_t)pin;
        gpio_set_level(p, 0);
        gpio_func_sel(p, PIN_FUNC_GPIO);
        gpio_set_direction(p, GPIO_MODE_OUTPUT);
        esp_rom_gpio_connect_out_signal(pin, SIG_GPIO_OUT_IDX, false, false);
        gpio_set_drive_capability(p, (gpio_drive_cap_t)drive);
    }
}

static void panel_off(int drive) {
    oe_high();
    if (six) six = false, vTaskDelay(10);
    delete panel;
    panel = nullptr;
    lines_low(drive);
}

static bool panel_on(const Control &c) {
    static const HUB75_I2S_CFG::shift_driver chips[CHIPS] = {HUB75_I2S_CFG::SHIFTREG, HUB75_I2S_CFG::FM6124,  HUB75_I2S_CFG::FM6126A,
                                                             HUB75_I2S_CFG::ICN2038S, HUB75_I2S_CFG::MBI5124, HUB75_I2S_CFG::DP3246};
    lcd_div_num = divider(c.mhz);
    const auto speed = (HUB75_I2S_CFG::clk_speed)(c.mhz * 1000000);  // for its refresh rate and the pause at the latch; the divider makes the clock
    const HUB75_I2S_CFG::i2s_pins pins = {PIN_R1, PIN_G1, PIN_B1, PIN_R2, PIN_G2, PIN_B2, PIN_A, PIN_B, PIN_C, PIN_D, -1, PIN_LAT, -1 /* OE */, PIN_CLK};
    const HUB75_I2S_CFG cfg(64, 32, 1, pins, chips[c.st.chip], HUB75_I2S_CFG::TYPE138, false, speed, 0, c.phase, c.refresh, 8);
    panel = new MatrixPanel_I2S_DMA(cfg);
    if (!panel->begin()) return false;
    panel->setBrightness8(0);
    switch (c.want.pic) {
        case Pic::WHITE: panel->fillScreenRGB888(255, 255, 255); break;
        case Pic::RED: panel->fillScreenRGB888(255, 0, 0); break;
        case Pic::GREEN: panel->fillScreenRGB888(0, 255, 0); break;
        case Pic::BLUE: panel->fillScreenRGB888(0, 0, 255); break;
        case Pic::CHECKER:
            for (int y = 0; y < 32; y++)
                for (int x = 0; x < 64; x++)
                    if ((x + y) & 1) panel->drawPixelRGB888(x, y, 255, 255, 255);
            break;
        case Pic::LINES:
            for (int y = 0; y < 32; y++)
                for (int x = 0; x < 64; x++) {
                    auto v = [&](int k) { return line_lit(k + y / 16 * 3, y % 16, x) ? 255 : 0; };
                    panel->drawPixelRGB888(x, y, v(0), v(1), v(2));
                }
            break;
        case Pic::CLOCK:
        case Pic::THREE: draw_face(*panel, c.want.pic, INKS[c.want.ink]); break;
        default: break;  // begin() has made it black
    }
    // The library sets strength 3, and some chip settings change clkphase: what was asked for wins
    for (int pin : LINES) gpio_set_drive_capability((gpio_num_t)pin, (gpio_drive_cap_t)c.drive);
    gpio_set_drive_capability((gpio_num_t)PIN_OE, (gpio_drive_cap_t)c.drive);
    esp_rom_gpio_connect_out_signal(PIN_CLK, LCD_PCLK_IDX, c.phase, false);
    vTaskDelay(pdMS_TO_TICKS(40));  // at least two whole pictures at 60 Hz, still dark
    return true;
}

// ---- D2
static rmt_channel_handle_t led_channel;
static rmt_encoder_handle_t led_encoder;
static void led(uint8_t v) {  // white; 0 = off
    static rmt_symbol_word_t bits[24];
    for (int i = 0; i < 24; i++) {
        const bool one = v >> (7 - i % 8) & 1;
        bits[i].level0 = 1;
        bits[i].duration0 = one ? 9 : 3;  // 0.1 us each
        bits[i].level1 = 0;
        bits[i].duration1 = one ? 3 : 9;
    }
    rmt_transmit_config_t cfg = {};  // the line stays low afterwards
    rmt_transmit(led_channel, led_encoder, bits, sizeof bits, &cfg);
    rmt_tx_wait_all_done(led_channel, 100);
}
static void led_start() {
    rmt_tx_channel_config_t c = {};
    c.gpio_num = (gpio_num_t)PIN_LED;
    c.clk_src = RMT_CLK_SRC_DEFAULT;
    c.resolution_hz = 10000000;
    c.mem_block_symbols = 48;
    c.trans_queue_depth = 1;
    ESP_ERROR_CHECK(rmt_new_tx_channel(&c, &led_channel));
    rmt_copy_encoder_config_t e = {};
    ESP_ERROR_CHECK(rmt_new_copy_encoder(&e, &led_encoder));
    ESP_ERROR_CHECK(rmt_enable(led_channel));
    led(0);
}

// ---- BZ1. The pin belongs to the RMT unit only while a tone runs; otherwise it is a plain output, low.
static Ear ear;
static rmt_channel_handle_t beep_channel;
static rmt_encoder_handle_t beep_encoder;
static uint32_t beep_route;
static void beep_off() {
    buzzer_low();
    rmt_disable(beep_channel);
    rmt_enable(beep_channel);
}
static void beep(const Tone &t) {
    static rmt_symbol_word_t waves[TONE_WAVES];
    beep_off();  // the piece before has ended, or is replaced
    for (auto &w : waves) w.level0 = 1, w.duration0 = t.half_us, w.level1 = 0, w.duration1 = t.half_us;
    rmt_transmit_config_t cfg = {};  // low afterwards
    static_assert(TONE_WAVES < 48 && TONE_PIECE_MS * TONE_MAX_HZ / 1000 / TONE_WAVES < 1023);  // so the counter in the hardware ends it (rmt_ll.h), without an interrupt
    cfg.loop_count = (int)t.repeats;
    if (rmt_transmit(beep_channel, beep_encoder, waves, sizeof waves, &cfg) == ESP_OK) REG_WRITE(GPIO_FUNC0_OUT_SEL_CFG_REG + 4 * PIN_BUZZER, beep_route);
}
static void beep_start() {
    rmt_tx_channel_config_t c = {};
    c.gpio_num = (gpio_num_t)PIN_BUZZER;
    c.clk_src = RMT_CLK_SRC_DEFAULT;
    c.resolution_hz = 1000000;
    c.mem_block_symbols = 48;
    c.trans_queue_depth = 1;
    ESP_ERROR_CHECK(rmt_new_tx_channel(&c, &beep_channel));
    beep_route = REG_READ(GPIO_FUNC0_OUT_SEL_CFG_REG + 4 * PIN_BUZZER);
    buzzer_low();
    gpio_input_enable((gpio_num_t)PIN_BUZZER);  // "pins" reads it back
    rmt_copy_encoder_config_t e = {};
    ESP_ERROR_CHECK(rmt_new_copy_encoder(&e, &beep_encoder));
    ESP_ERROR_CHECK(rmt_enable(beep_channel));
}

// ---- U8, once per second
static i2c_master_dev_handle_t veml, u9;
static bool veml_write(uint8_t reg, uint16_t v) {
    const uint8_t b[] = {reg, (uint8_t)v, (uint8_t)(v >> 8)};
    return i2c_master_transmit(veml, b, 3, 20) == ESP_OK;
}
static bool veml_read(uint8_t reg, uint16_t &v) {
    uint8_t b[2];
    if (i2c_master_transmit_receive(veml, &reg, 1, b, 2, 20) != ESP_OK) return false;
    v = b[0] | b[1] << 8;
    return true;
}
static void veml_start() {
    esp_log_level_set("i2c.master", ESP_LOG_NONE);  // "no answer" is no error here, and its text would cut our lines
    i2c_master_bus_config_t b = {};
    b.i2c_port = I2C_NUM_0;
    b.sda_io_num = (gpio_num_t)PIN_SDA;
    b.scl_io_num = (gpio_num_t)PIN_SCL;
    b.clk_source = I2C_CLK_SRC_DEFAULT;
    b.glitch_ignore_cnt = 7;
    b.flags.enable_internal_pullup = true;  // for a development board without the 5.1 k resistors
    static i2c_master_bus_handle_t bus;
    ESP_ERROR_CHECK(i2c_new_master_bus(&b, &bus));
    i2c_device_config_t d = {};
    d.device_address = U8_ADDRESS;
    d.scl_speed_hz = 100000;
    ESP_ERROR_CHECK(i2c_master_bus_add_device(bus, &d, &veml));
    d.device_address = U9_ADDRESS;
    ESP_ERROR_CHECK(i2c_master_bus_add_device(bus, &d, &u9));
}
static float read_lux() {  // -1: no answer; otherwise the last good value
    static int range = -1, wait = 0;
    static float value = 0;
    uint16_t counts;
    if (range < 0 || !veml_read(4, counts)) {
        range = veml_write(0, LUX[2].conf) ? 2 : -1;  // also after the sensor was away
        wait = 2;
        return -1;
    }
    if (wait && wait--) return value;  // the first reading after a change still has the old range
    value = lux(range, counts);
    const int next = next_range(range, counts);
    if (next != range && veml_write(0, LUX[next].conf)) range = next, wait = 2;
    return value;
}

// ---- U9, once per second. Its taps come over MOTION_INT, not over the bus.
static bool u9_read(uint8_t reg, uint8_t *to, size_t n) { return i2c_master_transmit_receive(u9, &reg, 1, to, n, 20) == ESP_OK; }
static bool u9_write(const Reg &r) { return i2c_master_transmit(u9, &r.reg, 2, 20) == ESP_OK; }
static int u9_identity() {
    uint8_t id;
    return u9_read(U9_WHO_AM_I, &id, 1) ? id : -1;
}
static bool u9_start(int tap) {
    static_assert(sizeof(Reg) == 2);
    Reg setup[U9_REGS];
    u9_setup(tap, setup);
    for (const Reg &r : setup)
        if (!u9_write(r)) return false;
    return u9_write(U9_GO[0]) && u9_write(U9_GO[1]);
}
static void IRAM_ATTR on_motion(void *) { ear.pulse(ms()); }
static bool read_g(Control &c, float *g) {  // also after the sensor was away
    static bool ready = false;
    static uint32_t tap_id;
    uint8_t b[6];
    if (!ready || tap_id != c.tap_id) {
        ready = (c.u9_id = u9_identity()) == U9_ID && u9_start(c.tap);
        tap_id = c.tap_id;
        ear.taps = 0;
        ear.during = 0;
        return false;  // the first reading comes in a second
    }
    if (!u9_read(U9_OUT_X_L, b, 6)) return ready = false;
    u9_g(b, g);
    return true;
}

// ---- "pins": what the pads really do, counted by the chip's pulse counters. CLK edges while OE is low / all = share of light.
static Pins measure() {
    pcnt_unit_handle_t unit[3];
    const int edge[3] = {PIN_CLK, PIN_R1, PIN_CLK};
    int count[3] = {};
    pcnt_channel_handle_t ch[3];
    for (int i = 0; i < 3; i++) {
        pcnt_unit_config_t u = {};
        u.low_limit = -32768;
        u.high_limit = 32767;
        ESP_ERROR_CHECK(pcnt_new_unit(&u, &unit[i]));
        pcnt_chan_config_t c = {};
        c.edge_gpio_num = edge[i];
        c.level_gpio_num = i == 2 ? PIN_OE : -1;  // switches on an input and a pull-up, as R5; the output stays
        ESP_ERROR_CHECK(pcnt_new_channel(unit[i], &c, &ch[i]));
        ESP_ERROR_CHECK(pcnt_channel_set_edge_action(ch[i], PCNT_CHANNEL_EDGE_ACTION_INCREASE, PCNT_CHANNEL_EDGE_ACTION_HOLD));
        ESP_ERROR_CHECK(pcnt_channel_set_level_action(ch[i], i == 2 ? PCNT_CHANNEL_LEVEL_ACTION_HOLD : PCNT_CHANNEL_LEVEL_ACTION_KEEP, PCNT_CHANNEL_LEVEL_ACTION_KEEP));
        ESP_ERROR_CHECK(pcnt_unit_enable(unit[i]));
        ESP_ERROR_CHECK(pcnt_unit_clear_count(unit[i]));
    }
    static portMUX_TYPE still = portMUX_INITIALIZER_UNLOCKED;
    int64_t us = 0;
    int sum[3] = {};
    for (int piece = 0; piece < 30; piece++) {  // 30 x 0.4 ms, spread over more than two pictures; a counter ends at 32767
        for (auto u : unit) pcnt_unit_clear_count(u);
        portENTER_CRITICAL(&still);  // nothing may come between start and stop
        const int64_t t0 = esp_timer_get_time();
        for (auto u : unit) pcnt_unit_start(u);
        esp_rom_delay_us(400);
        for (auto u : unit) pcnt_unit_stop(u);
        us += esp_timer_get_time() - t0;
        portEXIT_CRITICAL(&still);
        for (int i = 0; i < 3; i++) pcnt_unit_get_count(unit[i], &count[i]), sum[i] += count[i];
        vTaskDelay(1);
    }
    const bool low = !gpio_get_level((gpio_num_t)PIN_OE);
    for (int i = 0; i < 3; i++) {
        pcnt_unit_disable(unit[i]);
        pcnt_del_channel(ch[i]);
        pcnt_del_unit(unit[i]);
    }
    Pins p;
    p.clk_mhz = (float)sum[0] / us;
    p.r1_mhz = (float)sum[1] / us;
    p.oe_low = sum[0] > 100 ? 100.f * sum[2] / sum[0] : low ? 100 : 0;
    int edges = 0, high = 0, all = 0;
    bool was = true;
    const int64_t t1 = esp_timer_get_time();
    while (PIN_BUZZER >= 0 && esp_timer_get_time() - t1 < 20000) {
        const bool now = gpio_get_level((gpio_num_t)PIN_BUZZER);
        edges += now && !was;
        high += now, all++;
        was = now;
    }
    p.tone_khz = edges / 20.f;
    p.tone_high = PIN_BUZZER >= 0 ? 100.f * high / all : 0;
    p.inverted = GPIO.func_out_sel_cfg[PIN_CLK].inv_sel;
    gpio_drive_cap_t d;
    gpio_get_drive_capability((gpio_num_t)PIN_CLK, &d);
    p.drive = (int)d;
    return p;
}

// ---- "joints": the pins as core.hpp wants them, by their registers, so that each one gets back exactly what it had
class RealPins {
    static constexpr int MOST = ALL_JOINTS + 1;
    struct Old {
        int gpio;
        uint32_t mux, route, pad;
        bool on, high;
    } old[MOST];
    int n = 0;
    Control &c;
    static uint32_t mux_of(int g) { return IO_MUX_GPIO0_REG + 4 * g; }
    static uint32_t bit(int g) { return 1u << (g & 31); }
    static bool get(int g, uint32_t reg, uint32_t reg1) { return REG_READ(g < 32 ? reg : reg1) & bit(g); }
    static void put(int g, uint32_t reg, uint32_t reg1) { REG_WRITE(g < 32 ? reg : reg1, bit(g)); }
    static void on(int g, bool yes) { yes ? put(g, GPIO_ENABLE_W1TS_REG, GPIO_ENABLE1_W1TS_REG) : put(g, GPIO_ENABLE_W1TC_REG, GPIO_ENABLE1_W1TC_REG); }
    static void high(int g, bool yes) { yes ? put(g, GPIO_OUT_W1TS_REG, GPIO_OUT1_W1TS_REG) : put(g, GPIO_OUT_W1TC_REG, GPIO_OUT1_W1TC_REG); }

  public:
    explicit RealPins(Control &control) : c(control) {}
    ~RealPins() {
        while (n--) {
            const Old &o = old[n];
            on(o.gpio, false);
            high(o.gpio, o.high);
            REG_WRITE(GPIO_PIN0_REG + 4 * o.gpio, o.pad);
            REG_WRITE(mux_of(o.gpio), o.mux);
            REG_WRITE(GPIO_FUNC0_OUT_SEL_CFG_REG + 4 * o.gpio, o.route);
            on(o.gpio, o.on);
        }
    }
    void pull(int g, bool up) {
        assert(g != PIN_OE && g != PIN_BUZZER && g != PIN_UART_TX && g != PIN_UART_RX && g != PIN_PANEL_I && g != 19 && g != 20);
        bool known = false;
        for (int i = 0; i < n; i++) known |= old[i].gpio == g;
        if (!known) {
            assert(n < MOST);
            old[n++] = {g, REG_READ(mux_of(g)), REG_READ(GPIO_FUNC0_OUT_SEL_CFG_REG + 4 * g), REG_READ(GPIO_PIN0_REG + 4 * g), get(g, GPIO_ENABLE_REG, GPIO_ENABLE1_REG), get(g, GPIO_OUT_REG, GPIO_OUT1_REG)};
        }
        on(g, false);
        REG_WRITE(GPIO_FUNC0_OUT_SEL_CFG_REG + 4 * g, SIG_GPIO_OUT_IDX | GPIO_FUNC0_OEN_SEL);  // its driver belongs to the enable bit alone
        uint32_t m = REG_READ(mux_of(g)) & ~(FUN_PU | FUN_PD | (MCU_SEL_V << MCU_SEL_S) | (FUN_DRV_V << FUN_DRV_S));  // lowest strength
        REG_WRITE(mux_of(g), m | FUN_IE | (up ? FUN_PU : FUN_PD) | (PIN_FUNC_GPIO << MCU_SEL_S));
        high(g, false);
    }
    void low(int g) { on(g, true); }  // after pull(): the level is low, only the driver is off
    bool read(int g) {
        esp_rom_delay_us(20);  // 45 kohm and 100 pF: 4.5 us
        return get(g, GPIO_IN_REG, GPIO_IN1_REG);
    }
    bool u9_release() {
        for (int i = 0; i < n; i++)
            if (old[i].gpio == PIN_SDA || old[i].gpio == PIN_SCL) {
                REG_WRITE(mux_of(old[i].gpio), old[i].mux);
                REG_WRITE(GPIO_PIN0_REG + 4 * old[i].gpio, old[i].pad);
                high(old[i].gpio, old[i].high);
                REG_WRITE(GPIO_FUNC0_OUT_SEL_CFG_REG + 4 * old[i].gpio, old[i].route);
                on(old[i].gpio, old[i].on);
            }
        if (c.u9_id < 0) return true;  // nobody holds the line
        c.tap_id++;  // the next line of the status sets U9 up again, with count 0. A restart does it too
        return u9_write(U9_RELEASED);
    }
};

// ---- Wi-Fi, in its own task, because its start blocks for longer than the guard allows
struct Radio {
    Tx tx = Tx::OFF;
    bool net = false;
    int channel = 0;
    char ssid[33] = "", pass[65] = "", log[300] = "";
    uint32_t log_id = 0;
};
static Radio radio;  // under mux
static volatile bool online, net_wanted;
static volatile uint32_t gateway;

static void on_wifi(void *, esp_event_base_t base, int32_t id, void *data) {
    if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        gateway = ((ip_event_got_ip_t *)data)->ip_info.gw.addr;
        online = true;
    } else if (base == WIFI_EVENT && (id == WIFI_EVENT_STA_START || id == WIFI_EVENT_STA_DISCONNECTED)) {
        online = false;
        if (net_wanted) esp_wifi_connect();
    }
}

static void wifi_start(const Radio &r) {
    static bool once;
    if (!once) {
        once = true;
        ESP_ERROR_CHECK(esp_netif_init());
        ESP_ERROR_CHECK(esp_event_loop_create_default());
        esp_netif_create_default_wifi_sta();
        wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
        cfg.nvs_enable = 0;  // the password is stored once, by us
        ESP_ERROR_CHECK(esp_wifi_init(&cfg));
        ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, on_wifi, nullptr));
        ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, on_wifi, nullptr));
        ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
        ESP_ERROR_CHECK(esp_wifi_config_80211_tx_rate(WIFI_IF_STA, WIFI_PHY_RATE_1M_L));  // the rate with the highest current
    }
    // T9: one channel only. Otherwise the start values of ESP-IDF. The line per second shows the channel that it is really on
    const wifi_country_t where = {"01", (uint8_t)(r.channel ? r.channel : 1), (uint8_t)(r.channel ? 1 : 11), 0, r.channel ? WIFI_COUNTRY_POLICY_MANUAL : WIFI_COUNTRY_POLICY_AUTO};
    esp_wifi_set_country(&where);
    net_wanted = r.net && r.ssid[0];
    if (net_wanted) {
        wifi_config_t c = {};
        memcpy(c.sta.ssid, r.ssid, 32);
        memcpy(c.sta.password, r.pass, 64);
        ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &c));
    }
    ESP_ERROR_CHECK(esp_wifi_start());
    esp_wifi_set_ps(WIFI_PS_NONE);
    esp_wifi_set_max_tx_power(84);  // 21 dBm asked for; the chip takes what the rate allows
}

static void radio_task(void *) {
    // A vendor action frame to everybody: needs no network, and receivers ignore it
    static uint8_t frame[1400] = {0xd0, 0, 0, 0, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0, 0, 0, 0, 0, 0, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0, 0, 127, 0x18, 0xfe, 0x34, 0xff};
    esp_read_mac(frame + 10, ESP_MAC_WIFI_STA);
    memset(frame + 29, 0x55, sizeof frame - 29);
    bool on = false, net = false;
    int sock = -1, channel = 0;
    uint32_t sent = 0, log_id = 0;
    for (;;) {
        portENTER_CRITICAL(&mux);
        const Radio r = radio;
        portEXIT_CRITICAL(&mux);
        const bool need = r.net || r.tx != Tx::OFF;
        if (on && (!need || net != r.net || channel != r.channel)) {
            net_wanted = false;
            online = false;
            esp_wifi_stop();
            on = false;
        }
        if (need && !on) {
            wifi_start(r);
            on = true;
            net = r.net;
            channel = r.channel;
        }
        if (online && since(ms(), sent) >= 1000) {  // T5, T9: 1 kB per second to the router, and the log line to everybody at port 4210
            sent = ms();
            if (sock < 0) {
                sock = socket(AF_INET, SOCK_DGRAM, 0);
                const int yes = 1;
                setsockopt(sock, SOL_SOCKET, SO_BROADCAST, &yes, sizeof yes);
            }
            sockaddr_in to = {};
            to.sin_family = AF_INET;
            to.sin_port = htons(9);  // "discard"
            to.sin_addr.s_addr = gateway;
            sendto(sock, frame + 29, 1000, 0, (sockaddr *)&to, sizeof to);
            if (r.log_id != log_id) {
                log_id = r.log_id;
                to.sin_port = htons(4210);
                to.sin_addr.s_addr = htonl(INADDR_BROADCAST);
                sendto(sock, r.log, strlen(r.log), 0, (sockaddr *)&to, sizeof to);
            }
        }
        if (r.tx == Tx::BURST) {
            esp_wifi_80211_tx(WIFI_IF_STA, frame, 100, true);  // 192 us + 104 bytes at 1 Mbit/s = 1.02 ms
            vTaskDelay(pdMS_TO_TICKS(11));
        } else if (r.tx == Tx::FULL) {  // core.hpp ends it after 30 s
            while (esp_wifi_80211_tx(WIFI_IF_STA, frame, sizeof frame, true) == ESP_OK) {}  // until its queue is full
            vTaskDelay(1);
        } else {
            vTaskDelay(pdMS_TO_TICKS(20));
        }
    }
}

// ---- Start and main loop
static Reset reset_reason() {
    switch (esp_reset_reason()) {
        case ESP_RST_POWERON:
        case ESP_RST_EXT: return Reset::POWER;
        case ESP_RST_USB:
        case ESP_RST_JTAG: return Reset::USB;
        case ESP_RST_SW: return Reset::SOFTWARE;
        case ESP_RST_PANIC:
        case ESP_RST_CPU_LOCKUP: return Reset::CRASH;
        case ESP_RST_INT_WDT:
        case ESP_RST_TASK_WDT:
        case ESP_RST_WDT: return Reset::WATCHDOG;
        case ESP_RST_BROWNOUT:
        case ESP_RST_PWR_GLITCH: return Reset::BROWNOUT;
        default: return Reset::OTHER;
    }
}

static nvs_handle_t nvs;
static Control c;

static uint32_t oe_route;  // from the bootloader
static_assert((SIG_GPIO_OUT_IDX | GPIO_FUNC0_OEN_SEL) == OE_HELD && LCD_DATA_OUT0_IDX + 7 == OE_LCD);

static const int8_t PSRAM_MB[8] = {0, 8, 2, 16, 4, -1, -1, -1};  // only read from the fuses, not tested
static void info() {
    uint8_t mac[6], cap = 0;
    uint32_t flash = 0;
    esp_read_mac(mac, ESP_MAC_WIFI_STA);
    esp_flash_get_physical_size(nullptr, &flash);
    esp_efuse_read_field_blob(ESP_EFUSE_PSRAM_CAP, &cap, 3);
    char line[300];
    info_line(line, sizeof line, c, reset_reason(), oe_route, mac, (unsigned)(flash >> 20), PSRAM_MB[cap & 7]);
    print("%s", line);
    stack_line(line, sizeof line, uxTaskGetStackHighWaterMark(nullptr));
    print("%s", line);
    if (*u9_text(c.u9_id)) print("%s\r\n", u9_text(c.u9_id));
}

static void publish() {
    static Sim sim = Sim::OFF;
    if (PIN_PANEL_I >= 0 && c.want.sim != sim) {
        sim = c.want.sim;
        gpio_pulldown_en((gpio_num_t)PIN_PANEL_I);  // an open pin must read 0, not anything
    }
    portENTER_CRITICAL(&mux);
    shared = c.want;
    shared_cal = c.st.cal;
    radio.tx = c.want.tx;
    radio.net = c.want.net;
    radio.channel = c.want.channel;
    memcpy(radio.ssid, c.st.ssid, sizeof radio.ssid);
    memcpy(radio.pass, c.st.pass, sizeof radio.pass);
    portEXIT_CRITICAL(&mux);
}

static void apply() {  // bring the hardware to c.want
    static uint32_t epoch = 0;
    static bool lit = false, led_on = false;
    static int level = 0;
    if (!c.want.lit) {
        oe_high();
        lit = false;
    }
    if (c.want.epoch != epoch) {
        oe_high();
        lit = false;
        level = 0;
        const Want w = c.want;
        c.want.lit = false;  // for the guard, while the display is built again
        publish();
        panel_off(c.drive);
        epoch = w.epoch;
        c.want = w;
        if (w.pic != Pic::NONE && !panel_on(c)) {
            c.command("t0", ms());
            snprintf(c.say, sizeof c.say, "DARK: the display library did not start.");
            return;  // the next turn takes the panel down
        }
        six = w.six;
        c.want.changed = ms();
    }
    static uint32_t tone = 0;
    if (!c.want.tone_hz) {
        if (ear.sounds) beep_off();
        ear.tone(false, ms());
    } else if (c.want.tone_id != tone) {
        ear.tone(true, ms());  // first deaf, then loud
        beep(tone_of(c.want.tone_hz, c.want.tone_ms));
        tone = c.want.tone_id;
    }
    if (c.want.led != led_on) {
        led_on = c.want.led;
        led(led_on ? 64 : 0);
    }
    if (panel && c.want.level != level) {
        level = c.want.level;
        panel->setBrightness8(brightness(level, max_level(c.mhz)));
    }
    publish();
    if (c.want.lit && !lit) lit = light_on();
}

static void status(uint32_t now, temperature_sensor_handle_t temp) {
    portENTER_CRITICAL(&mux);
    const float mv = n_mv ? sum_mv / n_mv : 0;
    sum_mv = n_mv = 0;
    portEXIT_CRITICAL(&mux);
    float chip = 0;
    temperature_sensor_get_celsius(temp, &chip);
    wifi_ap_record_t ap = {};
    int rssi = 0;
    const bool heard = online && esp_wifi_sta_get_ap_info(&ap) == ESP_OK && esp_wifi_sta_get_rssi(&rssi) == ESP_OK;
    const float lx = read_lux();
    char line[300];
    Shown shown;
    shown.t = now;
    shown.mv = mv;
    shown.lux = lx;
    shown.chip = chip;
    shown.online = heard;
    shown.motion = !ON_PORTAL && read_g(c, shown.g);
    shown.taps = ear.taps;
    shown.during = ear.during;
    shown.rssi = rssi;
    shown.channel = ap.primary;
    memcpy(shown.ap, ap.bssid + 4, 2);
    status_line(line, sizeof line, c, shown, reset_reason());
    print("%s", line);
    portENTER_CRITICAL(&mux);
    memcpy(radio.log, line, sizeof line);
    radio.log_id++;
    portEXIT_CRITICAL(&mux);
}

// ESP-IDF's own warnings go to the UART only, as before. The console would also write them into the middle of our lines on USB.
static FILE *log_to;
static int log_uart(const char *format, va_list a) { return vfprintf(log_to, format, a); }

// ---- Which board is this? The Matrix Portal S3 has a motion sensor LIS3DH at 0x19 on GPIO16 and 17. On our board these are two colour
// lines, which may move while OE is high. GPIO14 and 21 are OE and E on one board, LAT and OE on the other: nothing drives them new before this.
static bool lis3dh() {
    esp_log_level_set("i2c.master", ESP_LOG_NONE);
    i2c_master_bus_config_t b = {};
    b.i2c_port = I2C_NUM_0;
    b.sda_io_num = GPIO_NUM_16;
    b.scl_io_num = GPIO_NUM_17;
    b.clk_source = I2C_CLK_SRC_DEFAULT;
    b.glitch_ignore_cnt = 7;
    b.flags.enable_internal_pullup = true;
    i2c_master_bus_handle_t bus;
    i2c_master_dev_handle_t dev;
    ESP_ERROR_CHECK(i2c_new_master_bus(&b, &bus));
    i2c_device_config_t d = {};
    d.device_address = 0x19;
    d.scl_speed_hz = 100000;
    ESP_ERROR_CHECK(i2c_master_bus_add_device(bus, &d, &dev));
    const uint8_t who_am_i = 0x0f;
    uint8_t id = 0;
    bool yes = false;
    for (int i = 0; i < 3 && !yes; i++) yes = i2c_master_transmit_receive(dev, &who_am_i, 1, &id, 1, 20) == ESP_OK && id == 0x33;
    ESP_ERROR_CHECK(i2c_master_bus_rm_device(dev));
    ESP_ERROR_CHECK(i2c_del_master_bus(bus));
    return yes;
}
// Nothing more starts: no display, no radio, no command
[[noreturn]] static void wrong_board() {
    for (;;) {
        print("WRONG BOARD: %s. Nothing is driven, and no command works. %s\r\n",
              ON_PORTAL ? "this program is for the Adafruit Matrix Portal S3, and its motion sensor does not answer" : "this is an Adafruit Matrix Portal S3, and the program is for the clock board",
              ON_PORTAL ? "For the clock board: ./build.sh upload" : "Load: ./build.sh matrixportal upload PORT");
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}

extern "C" void app_main(void) {
    log_to = fopen("/dev/uart/0", "w");
    assert(log_to);
    setvbuf(log_to, nullptr, _IOLBF, 128);
    esp_log_set_vprintf(log_uart);
    const bool right = lis3dh() == ON_PORTAL;
    if (ON_PORTAL && right) {
        gpio_set_level(GPIO_NUM_21, 0);  // PIN_E: ground in the panel
        gpio_set_direction(GPIO_NUM_21, GPIO_MODE_OUTPUT);
    } else if (ON_PORTAL) {  // not our OE, then: let go of it
        gpio_reset_pin((gpio_num_t)PIN_OE);
        if (PANEL_OE_TOO) gpio_reset_pin(GPIO_NUM_14);
    } else if (!right) {
        gpio_set_level((gpio_num_t)PIN_OE, 0);  // there it is address line E, ground in the panel; the 10 k at GPIO14 keeps the panel dark
    }
    if (right) lines_low(c.drive);
    ESP_ERROR_CHECK(esp_brownout_register_callback(on_brownout));

    const uart_config_t uart = {.baud_rate = 115200, .data_bits = UART_DATA_8_BITS, .parity = UART_PARITY_DISABLE, .stop_bits = UART_STOP_BITS_1, .flow_ctrl = UART_HW_FLOWCTRL_DISABLE,
                                .rx_flow_ctrl_thresh = 0, .source_clk = UART_SCLK_DEFAULT, .flags = {}};
    ESP_ERROR_CHECK(uart_driver_install(UART_NUM_0, 512, 4096, 0, nullptr, 0));
    ESP_ERROR_CHECK(uart_param_config(UART_NUM_0, &uart));
    ESP_ERROR_CHECK(uart_set_pin(UART_NUM_0, PIN_UART_TX, PIN_UART_RX, -1, -1));
    gpio_pullup_en((gpio_num_t)PIN_UART_RX);  // nothing connected must not look like typing

    usb_serial_jtag_driver_config_t usb = {.tx_buffer_size = 4096, .rx_buffer_size = 512};
    ESP_ERROR_CHECK(usb_serial_jtag_driver_install(&usb));
    if (!right) wrong_board();

    if (nvs_flash_init() != ESP_OK) {
        nvs_flash_erase();
        ESP_ERROR_CHECK(nvs_flash_init());
    }
    ESP_ERROR_CHECK(nvs_open("calclock", NVS_READWRITE, &nvs));
    Stored s;
    size_t size = sizeof s;
    if (nvs_get_blob(nvs, "stored", &s, &size) == ESP_OK && size == sizeof s && stored_ok(s)) c.st = s;

    const adc_oneshot_unit_init_cfg_t unit = {.unit_id = ADC_UNIT_1, .clk_src = ADC_RTC_CLK_SRC_DEFAULT, .ulp_mode = ADC_ULP_MODE_DISABLE};
    ESP_ERROR_CHECK(adc_oneshot_new_unit(&unit, &adc));
    if (PIN_PANEL_I >= 0) cali_i = adc_pin(PIN_PANEL_I, ADC_ATTEN_DB_12);
    gpio_set_direction((gpio_num_t)PIN_USER, GPIO_MODE_INPUT);  // R8 pulls it up
    gpio_pullup_en((gpio_num_t)PIN_USER);                      // for a development board without R8
    led_start();
    veml_start();
    c.real_board = veml_read(7, c.u8_id) && !ON_PORTAL;  // U8. Not a breakout board of this sensor
    if (!ON_PORTAL) c.u9_id = u9_identity();
    if (PIN_MOTION_INT >= 0) {
        gpio_set_direction((gpio_num_t)PIN_MOTION_INT, GPIO_MODE_INPUT);
        gpio_pulldown_en((gpio_num_t)PIN_MOTION_INT);  // a board without U9: an open pin must not look like taps
        gpio_set_intr_type((gpio_num_t)PIN_MOTION_INT, GPIO_INTR_POSEDGE);
        ESP_ERROR_CHECK(gpio_install_isr_service(0));
        ESP_ERROR_CHECK(gpio_isr_handler_add((gpio_num_t)PIN_MOTION_INT, on_motion, nullptr));
    }
    if (PIN_BUZZER >= 0) beep_start();
    temperature_sensor_handle_t temp;
    const temperature_sensor_config_t range = TEMPERATURE_SENSOR_CONFIG_DEFAULT(20, 100);
    ESP_ERROR_CHECK(temperature_sensor_install(&range, &temp));
    ESP_ERROR_CHECK(temperature_sensor_enable(temp));

    c.start(reset_reason(), last, ms());
    static char start_text[sizeof c.say];
    memcpy(start_text, c.say, sizeof start_text);
    last = Last{};
    last.magic = LAST_MAGIC;
    print("\r\n\r\nCalClock board test firmware %s, " __DATE__ "\r\n", VERSION);
#ifdef PROGRAM
    print("Made for the ADAFRUIT MATRIX PORTAL S3, and its motion sensor answers. Program: " PROGRAM "\r\n");
#endif
    info();

    main_beat = ms();
    ESP_ERROR_CHECK(esp_task_wdt_add(nullptr));
    xTaskCreatePinnedToCore(guard_task, "guard", 4096, nullptr, configMAX_PRIORITIES - 1, nullptr, 0);
    xTaskCreatePinnedToCore(six_task, "six", 2048, nullptr, 1, nullptr, 1);
    xTaskCreatePinnedToCore(radio_task, "radio", 6144, nullptr, 1, nullptr, 1);

    LineReader reader[2];
    Button button;
    for (;;) {
        uint32_t now = ms();
        main_beat = now;
        esp_task_wdt_reset();

        portENTER_CRITICAL(&mux);
        const Trip trip = tripped;
        const float mv = now_mv;
        const bool fresh = now_fresh;
        portEXIT_CRITICAL(&mux);
        if (trip != Trip::NONE) {
            c.tripped(trip, raw_a(mv), now);
            apply();  // dark, and the guard knows it
            print("%s\r\n", c.say);  // now: a command in the same turn would overwrite it
            c.say[0] = 0;
            portENTER_CRITICAL(&mux);
            tripped = Trip::NONE;
            portEXIT_CRITICAL(&mux);
        }

        for (int port = 0; port < 2; port++) {
            uint8_t ch;
            while ((port ? usb_serial_jtag_read_bytes(&ch, 1, 0) : uart_read_bytes(UART_NUM_0, &ch, 1, 0)) == 1) {
                const bool done = reader[port].push((char)ch);
                if (ch == '\r' || ch == '\n') print("\r\n");
                else if (ch == 8 || ch == 127) print("\b \b");
                else print("%c", reader[port].secret() ? '*' : ch);
                if (done) {
                    c.command(reader[port].line, now);
                    last.trip = Trip::NONE;
                    port = 2;  // carry it out before the next line
                    break;
                }
            }
        }
        if (button.step(!gpio_get_level((gpio_num_t)PIN_USER))) {
            c.button(now);
            last.trip = Trip::NONE;
        }
        c.tick(mv, fresh, now);
        apply();
        last.mode = c.mode;
        last.level = c.want.level;
        last.amps = raw_a(mv);

        if (c.say[0]) {
            print("%s\r\n", c.say);
            c.say[0] = 0;
        }
        if (c.save) {  // only settings do this, and they have made the panel dark
            c.save = false;
            const bool ok = nvs_set_blob(nvs, "stored", &c.st, sizeof c.st) == ESP_OK && nvs_commit(nvs) == ESP_OK;
            if (!ok) print("NOT STORED: the flash memory refused it.\r\n");
        }
        if (c.ask == 'i') {
            info();
            print("%s\r\n", start_text);
        }
        if (c.ask == 'p') {
            char line[120];
            pins_line(line, sizeof line, measure());
            print("%s", line);
        }
        if (c.ask == 'j') {
            char line[700];
            uint8_t cap = 0;
            esp_efuse_read_field_blob(ESP_EFUSE_PSRAM_CAP, &cap, 3);
            {
                RealPins pins(c);
                joints(pins, PSRAM_MB[cap & 7], line, sizeof line);
            }
            led(0);  // D2 may have taken our steps for a colour
            print("%s", line);
        }
        c.ask = 0;
        if (c.test == 'h') for (;;) {}
        if (c.test == 'c') abort();
        if (c.status_due(now)) status(now, temp);
        vTaskDelay(pdMS_TO_TICKS(10));
    }
}
