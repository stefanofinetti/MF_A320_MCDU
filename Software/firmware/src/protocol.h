// Serial protocol between bridge/mcdu_bridge.py (PC) and this firmware, over USB CDC.
//
// PC -> device, binary frames:
//   0xA5 0x5A  type  len_lo len_hi  payload[len]  checksum
//   checksum = XOR of type, len_lo, len_hi and every payload byte.
//
//   'G' grid      336 cells (14 rows x 24 columns, row by row) x 2 bytes:
//                 [char code][attribute]
//   'L' backlight 1 byte, 0..255
//   'C' config    2 bytes: MADCTL value, inversion (0/1); applied live, not saved
//   'P' ping      no payload; the device answers "PONG"
//   'T' test page no payload; shows the start-up test page at BACKLIGHT_DEFAULT
//   'O' off       no payload; backlight 0 and the grid cleared (aircraft unpowered)
//   'I' indicators 1 byte mask, bit i lit: 0 FM1, 1 IND, 2 RDY, 3 FM2, 4 FAIL, 5 FM, 6 MENU
//   'D' indicator brightness 1 byte, 0..255 (PWM on the TLC5927 /OE)
//   'K' key backlight 1 byte, 0..255
//
// The panel lights only on a 'G' grid (with the last 'L' level) or a 'T'. After
// LINK_TIMEOUT_MS without any frame it goes dark as on 'O'.
//
// Device -> PC: text lines ending in '\n'
//   "MCDU READY <version>"   at start-up and in answer to a ping before any grid
//   "PONG"
//   "ERR <text>"             bad frame (checksum, length, unknown type)
//   "KEY <name> DOWN|UP r<row> c<col> n<number>"   debounced key change; names as
//                            keys.cpp (WinCtrl manual order, Fenix-style: MENU, LSK1L...)
//   "BRT <level>"            the unit's BRT / DIM keys changed the panel backlight (0..255);
//                            a later 'L' frame overrides it
//
// Text commands (bench, any terminal), bytes outside frames, one per line:
//   HELP, KEYS, IND <name|ALL> <0|1>, INDLVL <0..255>, KBL <0..255>, COL <0..9|OFF> (hold
//   one column high for the meter, scan stopped), BOOT (USB boot loader)
//
// Char codes: 0x20..0x7E ASCII, 0x80 box, 0x81 up arrow, 0x82 down arrow, 0x83 right arrow,
// 0x84 left arrow, 0x85 delta, 0x86 degree. Anything else draws as '?'.
//
// Attribute: bits 0..2 colour, bit 3 small font, bit 4 inverse video.
#pragma once
#include <stdint.h>

#define MCDU_ROWS 14
#define MCDU_COLS 24
#define MCDU_CELLS (MCDU_ROWS * MCDU_COLS)

#define FRAME_SYNC1 0xA5
#define FRAME_SYNC2 0x5A
#define FRAME_MAX_PAYLOAD (MCDU_CELLS * 2)

enum McduColour : uint8_t {
  COL_WHITE = 0,
  COL_CYAN = 1,
  COL_GREEN = 2,
  COL_AMBER = 3,
  COL_MAGENTA = 4,
  COL_YELLOW = 5,
  COL_RED = 6,
  COL_GREY = 7,
};

#define ATTR_COLOUR_MASK 0x07
#define ATTR_SMALL 0x08
#define ATTR_INVERSE 0x10

#define FIRMWARE_VERSION "0.3"
