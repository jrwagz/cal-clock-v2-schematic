// SPDX-License-Identifier: CERN-OHL-P-2.0
// The bench program for the Matrix Portal S3: the rules of our own board, tried on five small parts at its pin row, WITHOUT a panel.
// The OE of the program is A4. The OE of the panel connector, GPIO14, stays high in every moment, so this program cannot light a panel.
#pragma once
#define MATRIXPORTAL
#include "pins_matrixportal.h"
#undef PIN_OE
#undef PIN_PANEL_I
#undef PIN_BUZZER
#undef PIN_MOTION_INT
#define PIN_OE 11            // A4
#define PIN_PANEL_I 10       // A3
#define PIN_BUZZER 9         // A2
#define PIN_MOTION_INT 15    // from the LIS3DH, which never uses it
#define PANEL_OE_TOO (1u << 14)
