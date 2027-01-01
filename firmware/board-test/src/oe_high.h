// SPDX-License-Identifier: CERN-OHL-P-2.0
// Panel off and buzzer silent, with register writes only: safe in the bootloader, in an interrupt and in a crash.
#pragma once
#include "board.h"
#include "soc/gpio_reg.h"
#include "soc/gpio_sig_map.h"
#include "soc/io_mux_reg.h"
#include "soc/rtc_cntl_reg.h"

// A note from the bootloader to the program. ESP-IDF lists this register as "Reserved" and uses 1 to 7 (esp32s3/rom/rtc.h).
#define OE_NOTE_REG RTC_CNTL_STORE0_REG
#define OE_NOTE 0x0e210000u

static inline __attribute__((always_inline)) void oe_high(void)
{
#if PIN_OE > 31
#error "oe_high() writes the registers of GPIO0 to 31"
#endif
    REG_WRITE(GPIO_OUT_W1TS_REG, 1u << PIN_OE | PANEL_OE_TOO);     // the level first,
    REG_WRITE(GPIO_ENABLE_W1TS_REG, 1u << PIN_OE | PANEL_OE_TOO);  // then the driver,
    REG_WRITE(GPIO_FUNC0_OUT_SEL_CFG_REG + 4 * PIN_OE, SIG_GPIO_OUT_IDX | GPIO_FUNC0_OEN_SEL);  // then away from the LCD unit
    PIN_FUNC_SELECT(IO_MUX_GPIO0_REG + 4 * PIN_OE, PIN_FUNC_GPIO);
}

// The same for the buzzer, low: high, its coil takes 0.2 A. R22 holds the line low while nobody drives it.
static inline __attribute__((always_inline)) void buzzer_low(void)
{
#if PIN_BUZZER > 31
#error "buzzer_low() writes the registers of GPIO0 to 31"
#endif
#if PIN_BUZZER >= 0
    REG_WRITE(GPIO_OUT_W1TC_REG, 1u << PIN_BUZZER);
    REG_WRITE(GPIO_ENABLE_W1TS_REG, 1u << PIN_BUZZER);
    REG_WRITE(GPIO_FUNC0_OUT_SEL_CFG_REG + 4 * PIN_BUZZER, SIG_GPIO_OUT_IDX | GPIO_FUNC0_OEN_SEL);  // away from the RMT unit
    PIN_FUNC_SELECT(IO_MUX_GPIO0_REG + 4 * PIN_BUZZER, PIN_FUNC_GPIO);
#endif
}
