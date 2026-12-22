#include "keys.h"

#include <Arduino.h>
#include <SPI.h>
#include <string.h>

#include "config.h"
#include "hardware/gpio.h"

namespace keys {

// WinCtrl MCDU-32 manual numbering (Hardware/tools/schgen/mcdu_keys.py, the schematic's
// source): index = manual number - 1.
const char *const kKeyNames[NUM_KEYS] = {
    "LSK1L", "LSK2L", "LSK3L", "LSK4L", "LSK5L", "LSK6L",
    "LSK1R", "LSK2R", "LSK3R", "LSK4R", "LSK5R", "LSK6R",
    "DIR", "PROG", "PERF", "INIT", "DATA", "BLANK1", "BRT",
    "FPLN", "RADNAV", "FUELPRED", "SECFPLN", "ATCCOMM", "MENU", "DIM",
    "AIRPORT", "BLANK2", "SLEW_LEFT", "SLEW_UP", "SLEW_RIGHT", "SLEW_DOWN",
    "1", "2", "3", "4", "5", "6", "7", "8", "9", "DOT", "0", "PLUSMINUS",
    "A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M",
    "N", "O", "P", "Q", "R", "S", "T", "U", "V", "W", "X", "Y", "Z",
    "SLASH", "SP", "OVFY", "CLR"};
static_assert(sizeof(kKeyNames) / sizeof(kKeyNames[0]) == NUM_KEYS, "key table");

// U4 OUT0..OUT6, as the schematic (IND_<name> on TLC5927 pins 5..11).
const char *const kIndicatorNames[NUM_INDICATORS] = {"FM1", "IND", "RDY", "FM2",
                                                     "FAIL", "FM", "MENU"};

constexpr int NUM_COLS = 10;
constexpr int NUM_ROWS = 8;
static const SPISettings kChainSpi(CHAIN_SPI_HZ, MSBFIRST, SPI_MODE0);

static uint8_t indMask = 0;
static uint8_t stable[NUM_KEYS];   // debounced state, 0/1
static uint8_t count[NUM_KEYS];    // scans the raw state has differed from stable
static uint32_t lastScanUs = 0;
static int heldCol = -1;

static uint32_t indicatorBits() { return (uint32_t)indMask << 16; }

// Shift 32 bits into U2, U3, U4 and latch them (595 on the rising edge of RCLK, the
// TLC5927 while LE is high).
static void shift(uint32_t word) {
  SPI1.beginTransaction(kChainSpi);
  SPI1.transfer((uint8_t)(word >> 24));
  SPI1.transfer((uint8_t)(word >> 16));
  SPI1.transfer((uint8_t)(word >> 8));
  SPI1.transfer((uint8_t)word);
  SPI1.endTransaction();
  digitalWrite(PIN_SR_LATCH, HIGH);
  delayMicroseconds(1);
  digitalWrite(PIN_SR_LATCH, LOW);
}

static uint8_t readRows() { return (uint8_t)((gpio_get_all() >> PIN_ROW0) & 0xFF); }

// Drive one column high and read the rows after the lines settle.
static uint8_t readColumn(int col) {
  shift(indicatorBits() | (1UL << col));
  delayMicroseconds(SCAN_SETTLE_US);
  return readRows();
}

void begin() {
  // /OE stays an input until the chain holds zeros: R2 (10k) keeps the indicators dark.
  pinMode(PIN_IND_OE, INPUT);
  pinMode(PIN_SR_LATCH, OUTPUT);
  digitalWrite(PIN_SR_LATCH, LOW);
  SPI1.setSCK(PIN_SR_CLK);
  SPI1.setTX(PIN_SR_DATA);
  SPI1.begin();
  for (int r = 0; r < NUM_ROWS; r++) pinMode(PIN_ROW0 + r, INPUT_PULLDOWN);
  shift(0);
  setIndicatorLevel(INDICATOR_LEVEL_DEFAULT);
  setKeyBacklight(0);
  memset(stable, 0, sizeof(stable));
  memset(count, 0, sizeof(count));
}

bool heldNow(int key) {
  const int row = key / NUM_COLS, col = key % NUM_COLS;
  const bool on = (readColumn(col) >> row) & 1;
  shift(indicatorBits());
  return on;
}

int poll() {
  if (heldCol >= 0) return -1;
  const uint32_t now = micros();
  if (now - lastScanUs < SCAN_PERIOD_US) return -1;
  lastScanUs = now;
  int pressed = -1;
  for (int col = 0; col < NUM_COLS; col++) {
    const uint8_t rows = readColumn(col);
    for (int row = 0; row < NUM_ROWS; row++) {
      const int k = row * NUM_COLS + col;
      if (k >= NUM_KEYS) continue;
      const uint8_t raw = (rows >> row) & 1;
      if (raw == stable[k]) {
        count[k] = 0;
        continue;
      }
      if (++count[k] < DEBOUNCE_SCANS) continue;
      stable[k] = raw;
      count[k] = 0;
      Serial.printf("KEY %s %s r%d c%d n%d\n", kKeyNames[k], raw ? "DOWN" : "UP", row, col,
                    k + 1);
      if (raw) pressed = k;
    }
  }
  shift(indicatorBits());  // all columns low between scans
  return pressed;
}

void setIndicators(uint8_t mask) {
  indMask = mask & ((1 << NUM_INDICATORS) - 1);
  shift(indicatorBits() | (heldCol >= 0 ? (1UL << heldCol) : 0));
}

void holdColumn(int col) {
  heldCol = (col >= 0 && col < NUM_COLS) ? col : -1;
  shift(indicatorBits() | (heldCol >= 0 ? (1UL << heldCol) : 0));
}

uint8_t indicators() { return indMask; }

bool isDown(int key) { return key >= 0 && key < NUM_KEYS && stable[key]; }

void setIndicatorLevel(uint8_t level) {
  pinMode(PIN_IND_OE, OUTPUT);
  analogWrite(PIN_IND_OE, 255 - level);  // /OE low = outputs on
}

void setKeyBacklight(uint8_t level) {
  pinMode(PIN_KEY_BL, OUTPUT);
  analogWrite(PIN_KEY_BL, level);
}

int indicatorIndex(const char *name) {
  for (int i = 0; i < NUM_INDICATORS; i++) {
    if (strcasecmp(name, kIndicatorNames[i]) == 0) return i;
  }
  return -1;
}

void printPressed() {
  Serial.print("PRESSED");
  for (int k = 0; k < NUM_KEYS; k++) {
    if (stable[k]) {
      Serial.print(' ');
      Serial.print(kKeyNames[k]);
    }
  }
  Serial.println();
}

}  // namespace keys
