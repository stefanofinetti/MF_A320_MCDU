# MCDU assembly

A living document. Steps are added while the parts are designed, and each one is
checked when the unit is actually built. Unchecked steps are the plan, not
experience. Design details and the reasons behind them are in `architecture.md`.

## Parts

| Part | For | Status |
|---|---|---|
| Tenstar Robot 3.5" IPS TFT 320 × 480, ST7796S, SPI, 9-pin header | the screen | in hand |
| Raspberry Pi Pico (RP2040), original | controller | 2 bought 2026-11-17, arriving 2026-11-18 |
| Micro-USB cable, data capable | Pico ↔ PC | |
| 9 female-female Dupont leads, about 15 cm | bench test | |
| Keyboard switches, keycaps, diodes | the keys | not designed yet |
| Case, bezel, screws | | not designed yet |

## 1. Bench test of the display

The firmware is built (`Software/firmware`), but it has never run on hardware. This
step checks the panel, the wiring and the firmware settings before anything is drawn
around them.

- [ ] **Read the header pin names** on the display board and write them in
  `architecture.md` (*Display*). Look also for a small 3.3 V regulator (SOT-23,
  3 or 5 pins) near the header, and for a transistor on the BL line.
- [ ] **Wire it** (Pico pin numbers are the physical pins, counted from pin 1 by the
  USB connector, down the left side):

  | Display | Pico pin | GPIO |
  |---|---|---|
  | GND | 3 (or 8) | GND |
  | VCC | 40 (VBUS, 5 V) **if the module has a regulator**, otherwise 36 (3V3 OUT) | |
  | SCL / SCK | 4 | GP2 |
  | SDA / SDI | 5 | GP3 |
  | CS | 7 | GP5 |
  | DC / RS | 9 | GP6 |
  | RST | 10 | GP7 |
  | BL / LED | 11 | GP8 |
  | SDO / MISO | not connected | |

- [ ] **Flash the firmware:** hold BOOTSEL, plug the USB cable, and copy
  `Software/firmware/.pio/build/pico/firmware.uf2` onto the `RPI-RP2` drive. The
  Pico restarts on its own.
- [ ] **Check the start-up page.** Expected:
  - black background, "SF MCDU DISPLAY" at the top;
  - small green **TL** top left, **TR** top right, **BL** bottom left, **BR** bottom
    right;
  - the colour names written in their own colour; "INVERSE" black on green;
  - a row of amber boxes, arrows ↑ ↓ → ←, Δ and 180°;
  - "WAITING FOR BRIDGE" in amber on the last row.
- [ ] **If something is wrong**, fix it with the bridge first (live, no reflashing),
  then write the right value in `firmware/src/config.h`:

  | What you see | Fix |
  |---|---|
  | White background, colours look like a negative | inversion: `--invert 0` → `TFT_INVERT 0` |
  | Text mirrored or upside down, corners swapped | `--madctl 0x68`, `0xA8` or `0xE8` → `TFT_MADCTL` |
  | Red and blue swapped (CYAN shows yellowish, AMBER blue) | flip bit 0x08 of MADCTL |
  | Portrait, text cut off | MADCTL without 0x20: add it back |
  | Nothing at all, backlight on | check SCK/SDA/CS/DC/RST wiring; try `TFT_SPI_HZ 20000000` |
  | Backlight off | BL straight to 3V3 for a moment: if it lights, GP8 needs a transistor |

- [ ] Measure the backlight current at full brightness and write it in
  `architecture.md` (*Supply*).

## 2. Bridge on the PC

The venv in `Software/bridge/.venv` is already installed (2026-11-17). To rebuild it:
`python -m venv .venv` then `.venv\Scripts\pip install -r requirements.txt`.

- [ ] Panel tuning, if step 1 needed it, live from the PC:
  `.venv\Scripts\python mcdu_bridge.py --demo --invert 0 --madctl 0xE8` (any of the
  two options), then write the values that work into `config.h` and reflash.
- [ ] Demo without the sim: `.venv\Scripts\python mcdu_bridge.py --demo`. The panel
  shows the demo pages and a clock that changes every second.
- [ ] With the sim: load the Fenix, power the aircraft, run
  `.venv\Scripts\python mcdu_bridge.py`. The panel follows the CAPT MCDU; check a
  few pages against the iPad.

## Open points

- Keyboard: key count, matrix, board.
- Case and bezel: after the display module is measured.
- Supply and backlight drive: after step 1.
