// SPDX-License-Identifier: CERN-OHL-P-2.0
// Adafruit Matrix Portal S3 (product 5778), for tests of a panel before our own board is there. From Adafruit's schematic
// (github.com/adafruit/Adafruit-MatrixPortal-S3-PCB) and the Arduino variant adafruit_matrixportal_esp32s3.
#pragma once
#define PIN_R1 42
#define PIN_G1 41
#define PIN_B1 40
#define PIN_R2 38
#define PIN_G2 39
#define PIN_B2 37
#define PIN_A 45
#define PIN_B 36
#define PIN_C 48
#define PIN_D 35
#define PIN_E 21         // over a solder jumper to contact 8 or 16, which are ground in our panel: never high. OE on OUR board: never driven before we know where we are
#define PIN_CLK 2
#define PIN_LAT 47
#define PIN_OE 14
#define PIN_LED 4        // its NeoPixel, only to switch it off
#define PIN_USER 6       // UP
#define PIN_SDA 16
#define PIN_SCL 17
#define PIN_UART_TX 18   // TX and RX of its pin row
#define PIN_UART_RX 8
#define PIN_PANEL_I -1   // no current sensor
#define PIN_MOTION_INT -1
#define PIN_BUZZER -1
