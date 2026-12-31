// SPDX-License-Identifier: CERN-OHL-P-2.0
// Included before every source file (platformio.ini). The library divides 160 MHz by S3_LCD_DIV_NUM.
#pragma once
#ifndef __ASSEMBLER__
#ifdef __cplusplus
extern "C" {
#endif
extern int lcd_div_num;  // 20, 16, 10 or 8 = 8, 10, 16 or 20 MHz
#ifdef __cplusplus
}
#endif
#endif
