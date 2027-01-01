// SPDX-License-Identifier: CERN-OHL-P-2.0
// Which board? MATRIXPORTAL comes from [env:matrixportal...] in platformio.ini, and for the bootloader from its CMakeLists.txt.
#pragma once
#if defined(MATRIXPORTAL_BENCH)
#include "pins_matrixportal_bench.h"
#elif defined(MATRIXPORTAL)
#include "pins_matrixportal.h"
#else
#include "pins.h"
#endif
#ifndef PANEL_OE_TOO
#define PANEL_OE_TOO 0
#endif
