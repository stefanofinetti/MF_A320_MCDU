// Key matrix, indicator lights and key backlight of the main board (schematic 0.2).
//
// Chain: Pico GP11 (SR_DATA) -> U2 74HC595 -> U3 74HC595 -> U4 TLC5927, shared clock
// (GP10) and latch (GP12). 32 bits per update, shifted MSB first on SPI1:
//   bits  0..7   U2 QA..QH      = matrix columns 0..7
//   bits  8..15  U3 QA..QH      = columns 8, 9 (QC..QH unused)
//   bits 16..31  U4 OUT0..OUT15 = indicators in kIndicatorNames order (OUT7..15 unused)
// One column high at a time; the 8 rows are read on GP13..GP20 with the RP2040's own
// pull-downs (no key diodes: one key at a time, as on the real MCDU).
// Key n of the WinCtrl manual (1..74) sits on row (n-1)/10, column (n-1)%10.
#pragma once
#include <stdint.h>

namespace keys {

constexpr int NUM_KEYS = 74;
constexpr int NUM_INDICATORS = 7;
constexpr int KEY_CLR = 73;  // index of CLR (manual number 74): held at power-up = update mode
constexpr int KEY_BRT = 18;  // BRT (manual number 19): display brightness up, handled locally
constexpr int KEY_DIM = 25;  // DIM (manual number 26): display brightness down

extern const char *const kKeyNames[NUM_KEYS];
extern const char *const kIndicatorNames[NUM_INDICATORS];

// Pins, SPI1 and the chain cleared (all columns low, all indicators off).
void begin();
// True if the key is held now: one direct read of its column, no debounce (start-up).
bool heldNow(int key);
// Scans the matrix when due and prints debounced changes on Serial as
// "KEY <name> DOWN|UP r<row> c<col> n<number>". Returns the key that went down, or -1.
int poll();
bool isDown(int key);  // debounced state from the last scan

void setIndicators(uint8_t mask);       // bit i = kIndicatorNames[i] lit
uint8_t indicators();
void setIndicatorLevel(uint8_t level);  // 0..255, PWM on the TLC5927 /OE
void setKeyBacklight(uint8_t level);    // 0..255, PWM on the key backlight MOSFET
int indicatorIndex(const char *name);   // -1 if unknown
void printPressed();                    // "PRESSED <name> ..." for the keys held now
// Bench: hold one column high (0..9) with the scan stopped, so a meter reads steady
// levels; -1 resumes the scan.
void holdColumn(int col);

}  // namespace keys
