// Minimal ST7796S driver: 16-bit colour over SPI, write-only, rectangle fills and pixel blocks.
#pragma once
#include <Arduino.h>

namespace st7796 {

constexpr uint16_t WIDTH = 480;  // landscape (MADCTL MV set)
constexpr uint16_t HEIGHT = 320;

void begin(uint8_t madctl, bool invert);
void configure(uint8_t madctl, bool invert);  // orientation / inversion without a reset
void fillRect(uint16_t x, uint16_t y, uint16_t w, uint16_t h, uint16_t colour);
// Pixels are RGB565, already big-endian (high byte first), w*h*2 bytes.
void pushBlock(uint16_t x, uint16_t y, uint16_t w, uint16_t h, const uint8_t *pixels);
void backlight(uint8_t level);

constexpr uint16_t rgb(uint8_t r, uint8_t g, uint8_t b) {
  return (uint16_t)(((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3));
}

}  // namespace st7796
