// Hardware configuration: pins and panel options.
#pragma once

// ---- Pins (GP numbers). SCK/MOSI must be an SPI0 pair; GP2/GP3 exist on the Pico and
// on the RP2040-Zero, so the same wiring works on both.
#define PIN_TFT_SCK 2   // display SCL / SCK / CLK
#define PIN_TFT_MOSI 3  // display SDA / SDI / MOSI
#define PIN_TFT_CS 5    // display CS
#define PIN_TFT_DC 6    // display DC / RS / A0
#define PIN_TFT_RST 7   // display RST / RESET
#define PIN_TFT_BL 8    // display BL / LED (PWM). Through a transistor if the module
                        // does not already switch the backlight itself.

// ---- Main board (schematic 0.2): shift-register chain, key rows, PWM outputs.
#define PIN_SR_CLK 10    // SPI1 SCK  -> U2, U3 SRCLK and U4 CLK
#define PIN_SR_DATA 11   // SPI1 TX   -> U2 SER
#define PIN_SR_LATCH 12  // U2, U3 RCLK and U4 LE
#define PIN_ROW0 13      // ROW0..ROW7 on GP13..GP20, internal pull-downs
#define PIN_KEY_BL 21    // key backlight MOSFET Q1 (R4 100k holds it off at boot)
#define PIN_IND_OE 22    // TLC5927 /OE (R2 10k pull-up keeps the indicators dark at boot)

#define CHAIN_SPI_HZ 4000000   // 74HC595 / TLC5927 at 3.3 V, board traces
#define SCAN_SETTLE_US 30      // column high to row read (50k pull-downs discharge the row)
#define SCAN_PERIOD_US 2000    // one whole matrix scan every 2 ms
#define DEBOUNCE_SCANS 3       // a change must hold 3 scans (6 ms) to count

#define INDICATOR_LEVEL_DEFAULT 255  // indicator brightness, 0..255 (PWM on /OE)
#define PWM_HZ 20000                  // display backlight, key backlight, indicator /OE

// Update mode: CLR held while the USB cable goes in reboots the Pico into its USB boot
// loader (RPI-RP2 drive), as the BOOTSEL button would, so the unit is never opened.
#define UPDATE_HOLD_MS 300   // CLR must read held for this long at start-up

// ---- SPI clock. The RP2040 reaches clk_peri/2 = 62.5 MHz; 40 MHz is the safe start with
// 15 cm flying leads. Raise it once the panel is on a short connector.
#define TFT_SPI_HZ 40000000

// ---- Panel orientation and colour order (MADCTL, register 0x36).
// MV (0x20) swaps X/Y for landscape, MX (0x40) / MY (0x80) mirror, BGR (0x08) swaps red/blue.
// 0x28 = landscape, BGR. If the image is mirrored try 0x68, 0xA8 or 0xE8; if red shows as
// blue flip the 0x08 bit. The bridge can test values live: mcdu_bridge.py --madctl 0xE8
#define TFT_MADCTL 0x28

// IPS panels usually need display inversion on (black background shows white without it).
// Live test: mcdu_bridge.py --invert 0
#define TFT_INVERT 0  // measured 2026-11-18: the Tenstar panel shows black with 0

// ---- Start-up. With BOOT_TEST_PAGE 1 the panel lights the test page at power-up
// (bench use). With 0 it stays dark until the bridge says the aircraft is powered.
#define BOOT_TEST_PAGE 1

// Backlight of the test page, 0..255. In service the bridge sets the level.
#define BACKLIGHT_DEFAULT 200

// Display brightness steps for the unit's own BRT / DIM keys (2026-12-22: the Fenix accepts
// BRT / DIM but exposes no brightness value to follow, so the Pico dims the panel itself and
// the bridge also sends the keys to the Fenix). One step per press; held, one more step
// every BRT_REPEAT_MS after BRT_REPEAT_DELAY_MS. The lowest step stays readable: DIM never
// turns the panel off.
#define BRT_LEVELS {6, 10, 16, 24, 36, 52, 74, 104, 146, 200, 255}
#define BRT_REPEAT_DELAY_MS 400
#define BRT_REPEAT_MS 150

// ---- Link timeout: no frame from the bridge for this long (ms) and the panel goes dark
// (bridge closed, PC asleep). The bridge pings every 5 s.
#define LINK_TIMEOUT_MS 15000
