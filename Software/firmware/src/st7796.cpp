#include "st7796.h"

#include <SPI.h>

#include "config.h"

namespace st7796 {

static const SPISettings kSpi(TFT_SPI_HZ, MSBFIRST, SPI_MODE0);

static inline void csLow() { digitalWrite(PIN_TFT_CS, LOW); }
static inline void csHigh() { digitalWrite(PIN_TFT_CS, HIGH); }

static void command(uint8_t cmd, const uint8_t *data = nullptr, size_t len = 0) {
  SPI.beginTransaction(kSpi);
  csLow();
  digitalWrite(PIN_TFT_DC, LOW);
  SPI.transfer(cmd);
  if (len) {
    digitalWrite(PIN_TFT_DC, HIGH);
    for (size_t i = 0; i < len; i++) SPI.transfer(data[i]);
  }
  csHigh();
  SPI.endTransaction();
}

static void command1(uint8_t cmd, uint8_t value) { command(cmd, &value, 1); }

// Set the drawing window and leave the panel waiting for pixel data (RAMWR, DC high, CS low).
static void openWindow(uint16_t x, uint16_t y, uint16_t w, uint16_t h) {
  const uint16_t x1 = x + w - 1, y1 = y + h - 1;
  const uint8_t ca[4] = {(uint8_t)(x >> 8), (uint8_t)x, (uint8_t)(x1 >> 8), (uint8_t)x1};
  const uint8_t ra[4] = {(uint8_t)(y >> 8), (uint8_t)y, (uint8_t)(y1 >> 8), (uint8_t)y1};
  command(0x2A, ca, 4);  // CASET
  command(0x2B, ra, 4);  // RASET
  SPI.beginTransaction(kSpi);
  csLow();
  digitalWrite(PIN_TFT_DC, LOW);
  SPI.transfer(0x2C);  // RAMWR
  digitalWrite(PIN_TFT_DC, HIGH);
}

static void closeWindow() {
  csHigh();
  SPI.endTransaction();
}

void configure(uint8_t madctl, bool invert) {
  command1(0x36, madctl);         // MADCTL
  command(invert ? 0x21 : 0x20);  // INVON / INVOFF
}

void begin(uint8_t madctl, bool invert) {
  pinMode(PIN_TFT_CS, OUTPUT);
  pinMode(PIN_TFT_DC, OUTPUT);
  pinMode(PIN_TFT_RST, OUTPUT);
  csHigh();

  SPI.setSCK(PIN_TFT_SCK);
  SPI.setTX(PIN_TFT_MOSI);
  SPI.begin();

  digitalWrite(PIN_TFT_RST, HIGH);
  delay(5);
  digitalWrite(PIN_TFT_RST, LOW);
  delay(20);
  digitalWrite(PIN_TFT_RST, HIGH);
  delay(150);

  command(0x01);  // SWRESET
  delay(150);
  command(0x11);  // SLPOUT
  delay(150);
  command1(0xF0, 0xC3);  // CSCON: enable command set 2, part 1
  command1(0xF0, 0x96);  // CSCON: enable command set 2, part 2
  command1(0x3A, 0x55);  // COLMOD: 16 bit/pixel
  command1(0xB4, 0x01);  // DIC: 1-dot inversion
  {
    const uint8_t dfc[3] = {0x80, 0x02, 0x3B};  // DFC: source/gate scan direction, 480 lines
    command(0xB6, dfc, 3);
  }
  {
    const uint8_t doca[8] = {0x40, 0x8A, 0x00, 0x00, 0x29, 0x19, 0xA5, 0x33};
    command(0xE8, doca, 8);  // display output ctrl adjust (vendor default)
  }
  command1(0xC1, 0x06);  // PWR2
  command1(0xC2, 0xA7);  // PWR3
  command1(0xC5, 0x18);  // VCOM
  {
    const uint8_t pgc[14] = {0xF0, 0x09, 0x0B, 0x06, 0x04, 0x15, 0x2F,
                             0x54, 0x42, 0x3C, 0x17, 0x14, 0x18, 0x1B};
    const uint8_t ngc[14] = {0xE0, 0x09, 0x0B, 0x06, 0x04, 0x03, 0x2B,
                             0x43, 0x42, 0x3B, 0x16, 0x14, 0x17, 0x1B};
    command(0xE0, pgc, 14);  // positive gamma
    command(0xE1, ngc, 14);  // negative gamma
  }
  command1(0xF0, 0x3C);  // CSCON: disable command set 2
  command1(0xF0, 0x69);
  configure(madctl, invert);
  fillRect(0, 0, WIDTH, HEIGHT, 0x0000);
  command(0x29);  // DISPON
  delay(20);

  analogWriteRange(255);
  analogWriteFreq(20000);  // above hearing range, no visible flicker
}

void fillRect(uint16_t x, uint16_t y, uint16_t w, uint16_t h, uint16_t colour) {
  static uint8_t line[WIDTH * 2];
  for (uint16_t i = 0; i < w; i++) {
    line[2 * i] = colour >> 8;
    line[2 * i + 1] = colour & 0xFF;
  }
  openWindow(x, y, w, h);
  for (uint16_t row = 0; row < h; row++) SPI.transfer(line, nullptr, w * 2);
  closeWindow();
}

void pushBlock(uint16_t x, uint16_t y, uint16_t w, uint16_t h, const uint8_t *pixels) {
  openWindow(x, y, w, h);
  SPI.transfer(pixels, nullptr, (size_t)w * h * 2);
  closeWindow();
}

void backlight(uint8_t level) {
  pinMode(PIN_TFT_BL, OUTPUT);
  analogWrite(PIN_TFT_BL, level);
}

}  // namespace st7796
