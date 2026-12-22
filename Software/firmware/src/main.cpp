// MCDU display: receives the 14 x 24 MCDU character grid from bridge/mcdu_bridge.py over
// USB serial and draws it on a 480 x 320 ST7796S panel. Only cells that changed are redrawn,
// so no frame buffer is needed (each cell is a 20 x 22 px block pushed straight to the panel).
#include <Arduino.h>

#include "config.h"
#include "font_data.h"
#include "keys.h"
#include "protocol.h"
#include "st7796.h"

static_assert(MCDU_COLS * FONT_CELL_W <= st7796::WIDTH, "grid wider than the panel");
static_assert(MCDU_ROWS * FONT_CELL_H <= st7796::HEIGHT, "grid taller than the panel");

// Columns fill the 480 px width. Rows are not evenly spaced: the six label/data pairs
// that face the line select keys are spread as far apart as the panel allows, 46 px
// (7.04 mm) per pair, so the LSKs can sit as close to their real 11.4 mm pitch as a
// 3.5" panel gets (docs/architecture.md, "LSK pitch on the 3.5" panel"):
//   row 0 title y 0 | label k at 22 + 46k, data k at 46 + 46k (k = 0..5) | row 13 at 298
static constexpr uint16_t GRID_X0 = (st7796::WIDTH - MCDU_COLS * FONT_CELL_W) / 2;
static constexpr uint16_t LSK_PAIR_PX = 46;
static_assert(2 * FONT_CELL_H + 6 * LSK_PAIR_PX <= st7796::HEIGHT, "rows do not fit");

static uint16_t rowY(int row) {
  if (row == 0) return 0;
  if (row == MCDU_ROWS - 1) return st7796::HEIGHT - FONT_CELL_H;
  const int k = (row - 1) / 2;  // pair 0..5
  return FONT_CELL_H + k * LSK_PAIR_PX + ((row - 1) % 2 ? LSK_PAIR_PX - FONT_CELL_H : 0);
}

// Airbus MCDU colours, indexed by McduColour.
static const uint8_t kPalette[8][3] = {
    {255, 255, 255},  // white
    {0, 215, 255},    // cyan
    {30, 255, 30},    // green
    {255, 165, 0},    // amber
    {255, 70, 255},   // magenta
    {255, 255, 0},    // yellow
    {255, 40, 40},    // red
    {150, 150, 150},  // grey
};

// RGB565 for each colour, normal / inverse, and anti-aliasing level 0..3.
static uint16_t shades[8][2][4];

static uint8_t shown[MCDU_CELLS * 2];  // what the panel shows now
static uint8_t wanted[MCDU_CELLS * 2];  // last grid received

static uint8_t madctl = TFT_MADCTL;
static bool invert = TFT_INVERT;
static bool gridReceived = false;

// Power state (requirement 3): dark unless the bridge sends a grid or the test page.
static bool lit = false;
static uint8_t level = BACKLIGHT_DEFAULT;  // last 'L' from the bridge
static bool linkSeen = false;              // the timeout applies once the bridge has spoken
static uint32_t lastFrameMs = 0;

static void buildShades() {
  for (int c = 0; c < 8; c++) {
    for (int lvl = 0; lvl < 4; lvl++) {
      const uint8_t *p = kPalette[c];
      const int n = lvl, inv = 3 - lvl;
      shades[c][0][lvl] = st7796::rgb(p[0] * n / 3, p[1] * n / 3, p[2] * n / 3);
      shades[c][1][lvl] = st7796::rgb(p[0] * inv / 3, p[1] * inv / 3, p[2] * inv / 3);
    }
  }
}

static void drawCell(int index) {
  static uint8_t pixels[FONT_CELL_W * FONT_CELL_H * 2];
  uint8_t code = wanted[index * 2];
  const uint8_t attr = wanted[index * 2 + 1];
  if (code < FONT_FIRST || code > FONT_LAST) code = '?';

  const uint8_t *glyph =
      ((attr & ATTR_SMALL) ? font_small : font_large) + (code - FONT_FIRST) * FONT_GLYPH_BYTES;
  const uint16_t *shade = shades[attr & ATTR_COLOUR_MASK][(attr & ATTR_INVERSE) ? 1 : 0];

  uint8_t *out = pixels;
  for (int i = 0; i < FONT_GLYPH_BYTES; i++) {
    const uint8_t b = glyph[i];
    for (int shift = 6; shift >= 0; shift -= 2) {
      const uint16_t px = shade[(b >> shift) & 0x03];
      *out++ = px >> 8;
      *out++ = px & 0xFF;
    }
  }
  const int row = index / MCDU_COLS, col = index % MCDU_COLS;
  st7796::pushBlock(GRID_X0 + col * FONT_CELL_W, rowY(row), FONT_CELL_W,
                    FONT_CELL_H, pixels);
  shown[index * 2] = wanted[index * 2];
  shown[index * 2 + 1] = attr;
}

static void redrawChanged(bool all) {
  for (int i = 0; i < MCDU_CELLS; i++) {
    if (all || shown[i * 2] != wanted[i * 2] || shown[i * 2 + 1] != wanted[i * 2 + 1]) {
      drawCell(i);
    }
  }
}

// ---- Start-up page: colours, both sizes and the symbols, so the first power-on shows
// at a glance whether orientation, colour order and inversion are right.
static void putText(int row, int col, const char *text, uint8_t attr) {
  for (; *text && col < MCDU_COLS; text++, col++) {
    wanted[(row * MCDU_COLS + col) * 2] = (uint8_t)*text;
    wanted[(row * MCDU_COLS + col) * 2 + 1] = attr;
  }
}

static void startupPage() {
  for (int i = 0; i < MCDU_CELLS; i++) {
    wanted[i * 2] = ' ';
    wanted[i * 2 + 1] = COL_WHITE;
  }
  putText(0, 5, "SF MCDU DISPLAY", COL_WHITE);
  putText(1, 0, "FIRMWARE " FIRMWARE_VERSION, COL_WHITE | ATTR_SMALL);
  putText(2, 0, "WHITE CYAN GREEN", COL_WHITE);
  putText(2, 6, "CYAN", COL_CYAN);
  putText(2, 11, "GREEN", COL_GREEN);
  putText(3, 0, "AMBER MAGENTA YELLOW", COL_AMBER);
  putText(3, 6, "MAGENTA", COL_MAGENTA);
  putText(3, 14, "YELLOW", COL_YELLOW);
  putText(4, 0, "RED", COL_RED);
  putText(4, 4, "GREY", COL_GREY);
  putText(4, 9, "INVERSE", COL_GREEN | ATTR_INVERSE);
  putText(5, 0, "SMALL FONT 0123456789", COL_CYAN | ATTR_SMALL);
  const char symbols[] = {'\x80', '\x80', '\x80', ' ', '\x81', '\x82', ' ', '\x83', ' ',
                          '\x84', ' ', '\x85', ' ', '1', '8', '0', '\x86', 0};
  putText(6, 0, symbols, COL_AMBER);
  putText(7, 0, "<LEFT", COL_WHITE);
  putText(7, 18, "RIGHT>", COL_WHITE);
  putText(13, 3, "WAITING FOR BRIDGE", COL_AMBER);  // cols 3..20, clear of BL and BR
  putText(0, 0, "TL", COL_GREEN | ATTR_SMALL);
  putText(0, 22, "TR", COL_GREEN | ATTR_SMALL);
  putText(13, 0, "BL", COL_GREEN | ATTR_SMALL);
  putText(13, 22, "BR", COL_GREEN | ATTR_SMALL);
}

static void light() {
  if (!lit) {
    st7796::backlight(level);
    lit = true;
  }
}

// Backlight off first, then clear, so nothing old shows when it comes back on.
static void goDark() {
  st7796::backlight(0);
  lit = false;
  for (int i = 0; i < MCDU_CELLS; i++) {
    wanted[i * 2] = ' ';
    wanted[i * 2 + 1] = COL_WHITE;
  }
  redrawChanged(false);
  gridReceived = false;
}

// ---- Serial frame parser (see protocol.h).
enum class Rx { Sync1, Sync2, Type, LenLo, LenHi, Payload, Checksum };
static Rx rxState = Rx::Sync1;
static uint8_t rxType, rxSum;
static uint16_t rxLen, rxPos;
static uint8_t rxBuf[FRAME_MAX_PAYLOAD];

static void handleFrame() {
  linkSeen = true;
  lastFrameMs = millis();
  switch (rxType) {
    case 'G':
      if (rxLen != MCDU_CELLS * 2) {
        Serial.println("ERR grid length");
        return;
      }
      memcpy(wanted, rxBuf, sizeof(wanted));
      gridReceived = true;
      redrawChanged(false);
      light();  // after drawing, so the old page never flashes up
      break;
    case 'L':
      if (rxLen == 1) {
        level = rxBuf[0];
        if (lit) st7796::backlight(level);
      }
      break;
    case 'T':
      startupPage();
      redrawChanged(false);
      st7796::backlight(level);  // keep the bridge's 'L' level (sent just before)
      lit = true;
      break;
    case 'O':
      goDark();
      break;
    case 'C':
      if (rxLen == 2) {
        madctl = rxBuf[0];
        invert = rxBuf[1] != 0;
        st7796::configure(madctl, invert);
        st7796::fillRect(0, 0, st7796::WIDTH, st7796::HEIGHT, 0x0000);
        redrawChanged(true);
      }
      break;
    case 'P':
      Serial.println(gridReceived ? "PONG" : "MCDU READY " FIRMWARE_VERSION);
      break;
    case 'I':
      if (rxLen == 1) keys::setIndicators(rxBuf[0]);
      break;
    case 'D':
      if (rxLen == 1) keys::setIndicatorLevel(rxBuf[0]);
      break;
    case 'K':
      if (rxLen == 1) keys::setKeyBacklight(rxBuf[0]);
      break;
    default:
      Serial.println("ERR unknown frame type");
  }
}

// ---- Text commands for the bench (any serial terminal), outside binary frames:
//   HELP | KEYS | IND <name|ALL> <0|1> | INDLVL <0..255> | KBL <0..255> | COL <n|OFF> | BOOT
static char line[48];
static int lineLen = 0;

static void textCommand(char *cmd) {
  char *a = strtok(cmd, " ");
  if (!a) return;
  char *b = strtok(nullptr, " ");
  char *c = strtok(nullptr, " ");
  if (!strcasecmp(a, "HELP")) {
    Serial.println("CMDS: KEYS | IND <FM1|IND|RDY|FM2|FAIL|FM|MENU|ALL> <0|1> | "
                   "INDLVL <0..255> | KBL <0..255> | COL <0..9|OFF> | BOOT");
  } else if (!strcasecmp(a, "KEYS")) {
    keys::printPressed();
  } else if (!strcasecmp(a, "IND") && b && c) {
    const bool on = atoi(c) != 0;
    uint8_t mask = keys::indicators();
    if (!strcasecmp(b, "ALL")) {
      mask = on ? 0x7F : 0;
    } else {
      const int i = keys::indicatorIndex(b);
      if (i < 0) {
        Serial.println("ERR unknown indicator");
        return;
      }
      mask = on ? (mask | (1 << i)) : (mask & ~(1 << i));
    }
    keys::setIndicators(mask);
    Serial.printf("OK IND 0x%02X\n", mask);
  } else if (!strcasecmp(a, "INDLVL") && b) {
    keys::setIndicatorLevel((uint8_t)constrain(atoi(b), 0, 255));
    Serial.println("OK");
  } else if (!strcasecmp(a, "KBL") && b) {
    keys::setKeyBacklight((uint8_t)constrain(atoi(b), 0, 255));
    Serial.println("OK");
  } else if (!strcasecmp(a, "COL") && b) {
    if (!strcasecmp(b, "OFF")) {
      keys::holdColumn(-1);
      Serial.println("OK scan running");
    } else {
      keys::holdColumn(atoi(b));
      Serial.printf("OK column %d held high, scan stopped (COL OFF resumes)\n", atoi(b));
    }
  } else if (!strcasecmp(a, "BOOT")) {
    Serial.println("OK BOOTLOADER");
    Serial.flush();
    delay(100);
    rp2040.rebootToBootloader();
  } else {
    Serial.println("ERR unknown command (HELP)");
  }
}

static void textByte(uint8_t b) {
  if (b == '\r' || b == '\n') {
    if (lineLen) {
      line[lineLen] = 0;
      textCommand(line);
      lineLen = 0;
    }
  } else if (b >= 0x20 && b < 0x7F && lineLen < (int)sizeof(line) - 1) {
    line[lineLen++] = (char)b;
  }
}

static void rxByte(uint8_t b) {
  switch (rxState) {
    case Rx::Sync1:
      if (b == FRAME_SYNC1) {
        rxState = Rx::Sync2;
      } else {
        textByte(b);
      }
      break;
    case Rx::Sync2:
      rxState = (b == FRAME_SYNC2) ? Rx::Type : (b == FRAME_SYNC1 ? Rx::Sync2 : Rx::Sync1);
      break;
    case Rx::Type:
      rxType = b;
      rxSum = b;
      rxState = Rx::LenLo;
      break;
    case Rx::LenLo:
      rxLen = b;
      rxSum ^= b;
      rxState = Rx::LenHi;
      break;
    case Rx::LenHi:
      rxLen |= (uint16_t)b << 8;
      rxSum ^= b;
      rxPos = 0;
      if (rxLen > FRAME_MAX_PAYLOAD) {
        Serial.println("ERR frame too long");
        rxState = Rx::Sync1;
      } else {
        rxState = rxLen ? Rx::Payload : Rx::Checksum;
      }
      break;
    case Rx::Payload:
      rxBuf[rxPos++] = b;
      rxSum ^= b;
      if (rxPos == rxLen) rxState = Rx::Checksum;
      break;
    case Rx::Checksum:
      if (b == rxSum) {
        handleFrame();
      } else {
        Serial.println("ERR checksum");
      }
      rxState = Rx::Sync1;
      break;
  }
}

// Update mode: CLR held at power-up reboots into the USB boot loader. Checked before
// anything else, so a firmware that hangs later still lets the unit be reflashed closed.
static void checkUpdateMode() {
  for (uint32_t t0 = millis(); millis() - t0 < UPDATE_HOLD_MS; delay(10)) {
    if (!keys::heldNow(keys::KEY_CLR)) return;
  }
  st7796::begin(madctl, invert);
  buildShades();
  for (int i = 0; i < MCDU_CELLS; i++) {
    wanted[i * 2] = ' ';
    wanted[i * 2 + 1] = COL_WHITE;
  }
  putText(6, 6, "UPDATE MODE", COL_AMBER);
  putText(8, 1, "COPY firmware.uf2 TO", COL_WHITE | ATTR_SMALL);
  putText(9, 1, "THE RPI-RP2 DRIVE", COL_WHITE | ATTR_SMALL);
  redrawChanged(true);
  st7796::backlight(BACKLIGHT_DEFAULT);
  delay(1500);
  rp2040.rebootToBootloader();
}

// Bench: the test page shows the last key pressed (until the bridge sends a grid).
static void showKey(int k) {
  if (gridReceived || !lit) return;
  char text[MCDU_COLS + 1];
  snprintf(text, sizeof(text), "KEY %-20s", keys::kKeyNames[k]);
  putText(10, 0, text, COL_GREEN);
  redrawChanged(false);
}

// ---- Display brightness from the unit's own BRT / DIM keys (config.h, BRT_LEVELS). The
// keys also go to the bridge as KEY lines, which presses them in the Fenix too.
static const uint8_t kBrtLevels[] = BRT_LEVELS;
static constexpr int kBrtSteps = sizeof(kBrtLevels) / sizeof(kBrtLevels[0]);

static void brightnessStep(bool up) {
  uint8_t next = level;
  if (up) {
    for (int i = 0; i < kBrtSteps; i++) {
      if (kBrtLevels[i] > level) {
        next = kBrtLevels[i];
        break;
      }
    }
  } else {
    for (int i = kBrtSteps - 1; i >= 0; i--) {
      if (kBrtLevels[i] < level) {
        next = kBrtLevels[i];
        break;
      }
    }
  }
  if (next == level) return;  // already at the top or bottom step
  level = next;
  if (lit) st7796::backlight(level);
  Serial.printf("BRT %d\n", level);
}

// pressed: the key that went down in this loop, or -1. Held keys repeat.
static void brightnessKeys(int pressed) {
  static int held = -1;
  static uint32_t nextMs = 0;
  if (pressed == keys::KEY_BRT || pressed == keys::KEY_DIM) {
    held = pressed;
    brightnessStep(held == keys::KEY_BRT);
    nextMs = millis() + BRT_REPEAT_DELAY_MS;
  } else if (held >= 0) {
    if (!keys::isDown(held)) {
      held = -1;
    } else if ((int32_t)(millis() - nextMs) >= 0) {
      brightnessStep(held == keys::KEY_BRT);
      nextMs += BRT_REPEAT_MS;
    }
  }
}

void setup() {
  analogWriteFreq(PWM_HZ);
  keys::begin();
  checkUpdateMode();
  Serial.begin(115200);  // USB CDC: the baud rate is ignored
  buildShades();
  st7796::begin(madctl, invert);
  st7796::backlight(0);
#if BOOT_TEST_PAGE
  startupPage();
  redrawChanged(true);
  light();
#else
  goDark();
#endif
  Serial.println("MCDU READY " FIRMWARE_VERSION);
}

void loop() {
  int n = Serial.available();
  while (n-- > 0) rxByte((uint8_t)Serial.read());
  const int k = keys::poll();
  if (k >= 0) showKey(k);
  brightnessKeys(k);
  if (linkSeen && lit && millis() - lastFrameMs > LINK_TIMEOUT_MS) goDark();
}
