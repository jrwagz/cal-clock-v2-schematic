// SPDX-License-Identifier: CERN-OHL-P-2.0
#include "oe_high.h"

// The first code of ours that runs after any reset (bootloader_start.c calls it before its own hardware start)
void bootloader_before_init(void)
{
    const uint32_t route = REG_READ(GPIO_FUNC0_OUT_SEL_CFG_REG + 4 * PIN_OE);  // a read only: how did the restart leave OE?
    oe_high();
    buzzer_low();
#ifdef MATRIXPORTAL
    REG_SET_BIT(IO_MUX_GPIO0_REG + 4 * PIN_E, FUN_PD);  // E low, but only by 45 kohm: on our own board this is OE, and its 10 kohm to 3.3 V is stronger
#endif
    REG_WRITE(OE_NOTE_REG, OE_NOTE | (route & 0xfff));
}
