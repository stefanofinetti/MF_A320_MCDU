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

A browser checklist of this test, `docs/bench_test.html` (Italian, 2026-11-18), is kept
on the user's PC only, not in git (see `CLAUDE.md`). This section stays the reference.

- [x] **Header pin names** read on the board (2026-11-17), see `architecture.md`,
  *Display*.
- [x] **Regulator:** "6206 3.3", a 3.3 V LDO, so VCC takes 5 V (2026-11-17). A
  transistor marked Y1 (SS8050) sits near it, probably on BL.
- [x] **Headers (2026-11-18).** One Pico gets male headers on its underside for the
  bench; **the other stays bare** for the main board, where it is soldered by its
  castellations (requirement 1). The display gets its 9-pin male header **on the
  back**, pins pointing away from the glass, so it plugs into J1 (a female socket)
  on the board behind it.
- [x] **BL current test: 1.0 mA** (2026-11-18: 0.223 V across 220 ohm between 3V3 and BL;
  the meter's mA range read zero, fuse suspected). BL drives the Y1 transistor: **BL
  goes to GP8**. BL floats at 0 V, so the backlight is off until the Pico drives it.
  Original step:, before wiring BL to the Pico: GND and VCC wired as below,
  multimeter on mA between display pin 8 (BL) and Pico pin 36 (3V3 OUT). The panel
  lights up white. A few mA: the Y1 transistor drives the backlight, wire BL to
  GP8. Tens of mA: leave BL on 3V3 for the test and note it; GP8 will need a
  transistor of ours.
- [ ] Note the module's total current from VBUS with the backlight on: the 6206 gives
  about 200 mA.
- [x] **Wire it.** Display pins as the board is held in portrait, header at the
  top, pin 1 on the left. Pico pins are the physical ones: pin 1 next to the USB
  connector, down the left side, pin 40 opposite pin 1.

  | Display pin | Name | Pico pin | GPIO |
  |---|---|---|---|
  | 1 | GND | 3 (or 8) | GND |
  | 2 | VCC | 40 | VBUS 5 V |
  | 3 | SCL | 4 | GP2 |
  | 4 | SDA | 5 | GP3 |
  | 5 | RST | 10 | GP7 |
  | 6 | DC | 9 | GP6 |
  | 7 | CS | 7 | GP5 |
  | 8 | BL | 11 | GP8 (after the BL test) |
  | 9 | SDA-O | not connected | |

- [x] **Flash the firmware:** hold BOOTSEL, plug the USB cable, and copy
  `Software/firmware/.pio/build/pico/firmware.uf2` onto the `RPI-RP2` drive. The
  Pico restarts on its own.
- [x] **Start-up page checked (2026-11-18):** first shown on a white background;
  `--invert 0` made it right, and MADCTL 0x28 was right at once (corners, text,
  colours). `config.h` now has `TFT_INVERT 0`.
- [x] **Backlight dimming from GP8 works** (2026-11-18, `--test --backlight 30` / `255`),
  after fixing the firmware ('T' reset the level). Total module current not measured:
  the meter's mA fuse is out; BL itself takes 1 mA.
- [x] **Check the start-up page.** Expected:
  - black background, "SF MCDU DISPLAY" at the top;
  - small green **TL** top left, **TR** top right, **BL** bottom left, **BR** bottom
    right;
  - the colour names written in their own colour; "INVERSE" black on green;
  - a row of amber boxes, arrows ↑ ↓ → ←, Δ and 180°;
  - "WAITING FOR BRIDGE" in amber on the last row.
- [x] **If something is wrong**, fix it with the bridge first (live, no reflashing),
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

- [x] Panel tuning, if step 1 needed it, live from the PC:
  `.venv\Scripts\python mcdu_bridge.py --demo --invert 0 --madctl 0xE8` (any of the
  two options), then write the values that work into `config.h` and reflash.
- [x] **Demo on the panel (2026-11-18):** pages and clock right, quality judged perfect by
  the user; the panel goes dark about 15 s after the bridge is stopped (Ctrl+C).
- [x] Demo without the sim: `.venv\Scripts\python mcdu_bridge.py --demo`. The panel
  shows the demo pages and a clock that changes every second.
- [x] **With the sim (2026-11-18, MSFS 2024, Fenix):** dark cold & dark, lit with BAT1;
  MCDU MENU and F-PLN shown with the right rows, colours and symbols. The user: it reads
  "wonderfully well".
- [x] With the sim: load the Fenix, power the aircraft, run
  `.venv\Scripts\python mcdu_bridge.py`. The panel follows the CAPT MCDU; check a
  few pages against the iPad.

## 3. Key print test (2026-11-18)

**Closed 2026-12-24: superseded by the finished unit** (all 74 keys in and working).
The protrusions were not measured one by one.

One key of each type and three pieces of the front panel with the matching holes, before
printing all 74. Checklist for the bench: `docs/print_test.html` (local).

- [x] Open `STL Files/MCDU_Keys-test.3mf` in Bambu Studio (written by
  `Hardware/tools/freecad/export_3mf.py`): 12 objects, each key black / clear / white
  parts on filaments 1 / 4 / 3. Check the filaments were read; keep the orientation
  (face up, stem on the bed); 0.2 nozzle, 0.12 layers at least at the top; tree supports.
- [x] Legends sharp, white solid, dish on A / 8 / OVFY / +/-, flat on the rectangular keys;
  torch under the stem lights only the legend.
- [x] Fit in the panel pieces (casing + 0.2 per side): slides, no side play.
- [x] Protrusion with the flange on the piece's back: letters and numbers 1.8, LSK 1.5,
  function keys 1.0 above the island.

## 4. Round keys: anti-rotation frame (2026-12-14)

**Closed 2026-12-24: the glued frame is superseded** by the cage printed with the panel
(section 8). The tabbed keys stay as described here.

The round number keys turned in their holes (the user). Each now has a tab on its lip and
flange, 2 wide, 1.5 beyond the flange, pointing down-left in the front view (into the
diagonal gap between keys); a frame glued on the back of the panel already printed holds
the tabs in slots (0.2 per side, about ±2 degrees of play). The tab stays in its slot
when the key is pressed (frame 2.5 thick, key travel about 0.3).

- [x] Reprint the twelve round keys: `STL Files/MCDU_Keys-round.3mf` (as the key test:
  face up, stem on the bed, tree supports, 0.2 nozzle, 0.12 layers at the top).
- [x] Print `STL Files/MCDU_NumFrame.stl` (41.4 x 55.2 x 2.5, flat, one colour).
- [x] Panel face down on the bench, the twelve keys in their holes from behind, the frame
  over them with each tab in its slot. Glue the frame along its outer edge only, little
  glue, away from the holes, so no key gets stuck. Check every key still moves freely.
- Clearances (model, 2026-12-14): frame to the FM light tube 0.30, to the board boss at
  (55.5, 222.5) 0.60, to the SLEW key flanges 0.95, to the front screw column 1.30, to the
  case 4.77; tabbed key to the nearest board part 1.30.

## 5. Keyboard bench test, firmware 0.2 (2026-12-21)

U2 and U3 soldered. Checklist: `docs/keys_bench_test.html` (local).
**Passed 2026-12-21 (the user): every step, all 74 keys, the 7 lights, the key
backlight and the CLR update mode.**

- [x] First flash with BOOTSEL (firmware.uf2 on RPI-RP2); later ones closed, with
  `pio run -t upload` or CLR held at power-up.
- [x] `pio device monitor --echo --eol LF`: `HELP` answers.
- [x] Every key prints its own name once per press (74).
- [x] `IND ALL 1`, then each light on its own; `INDLVL` dims them.
- [x] 12 V in, `KBL 255` / `64` / `0`: every key with a legend lights.
- [x] CLR at power-up shows UPDATE MODE and the RPI-RP2 drive.

## 6. In the sim, firmware 0.3 (2026-12-22)

Checklist: `docs/fenix_keys_test.html` (local). Flash firmware 0.3 with the unit closed
(`pio run -t upload`), then the bridge with the Fenix powered.

**Run 2026-12-22 (the user): 25 / 25 steps, everything passed but one point.**

- [x] Firmware 0.3 flashed closed; BRT / DIM step the panel at the bench, repeat when held,
  DIM never turns it off.
- [x] Every key of the unit acts on the Fenix MCDU: page keys, A–Z, digits, `.`, `/`, SP,
  +/-, the 12 LSKs, the four arrows, OVFY, CLR (pressed and held); no `refused` line; the
  blank keys do nothing.
- [x] Nothing stays pressed after Ctrl+C with a key held.
- [x] BRT / DIM pressed: the unit's panel and the sim's MCDU step together.
- [x] **DIM held: the unit steps down several times, the sim only once.** The Fenix steps
  once per press, not while held. Bridge fixed the same day (one press per step); to check
  again: `docs/brt_hold_test.html` (local). **Checked 2026-12-22: the sim now steps with the
  unit while held**; at the unit's lowest step the sim is darker.
- [x] Lights: all off with the aircraft unpowered; FAIL then FM at power-up, as in the sim.

## 7. Key backlight in the sim (2026-12-23)

Checklist: `docs/key_backlight_test.html` (local). Bridge update only, 12 V plugged in.

- [x] Aircraft powered: the keys light and follow the pedestal integral lighting knob
  (2026-12-23, the user).
- [x] Knob at zero, aircraft unpowered, bridge stopped with Ctrl+C: keys dark (2026-12-23).
- [x] MSFS Addon Linker: program entry on `Software/bridge/start_bridge.bat`; the bridge starts
  with the sim (2026-12-23, the user).

## 8. Printed parts, second version (2026-12-23)

New front panel and tray, everything else reused (keys, island, spacers, board, stand).
Screws: 8 x M2.5 x 12 (the ones in use), 4 x M3 x 25 and 2 x M3 x 10 countersunk DIN 7991;
inserts: 8 x M2.5 in the panel, 6 x M3 for the front screws and 6 x M3 for the stand in the tray.

- [x] Panel (`STL Files/MCDU_Panel.3mf`) face down, no support, bottom 2 mm at 100 % infill
  (printed 2026-12-24: no light bleeding).
- [x] Tray (`STL Files/MCDU_Case.stl`) back on the bed, no support.
- [x] Inserts: M2.5 in the eight panel bosses; M3 in the tray, all from the open side.
- [x] Glue the island on the face. Keys in, board on the bosses, eight M2.5 x 12 from the
  board's back. The unit can be tested here with the back open.
- [x] Tray on, six countersunk screws from the face: M3 x 25 in the four low holes, M3 x 10 in
  the two top ones. **Never an M3 x 25 at the top.**
- [x] Backlight on in the dark: no light through the face; look between the LSKs.

All assembled, 2026-12-24 (the user).

## 9. 0/1 power switch (2026-12-30, optional, never built yet)

For a new unit; the user's own has none. Reasons in `architecture.md`, *0/1 power switch*. Needs the
panel and the tray **both** with the switch, an E-Switch 100DP1T1B1M1QEH, thin wire: AWG 30 (0.8
over the insulation) for the Pico, AWG 28 (1.2) for the 12 V.

The lugs are two rows of three. **The middle lug of a row is joined to the outer lug on the side
opposite to the lever.** Check with the multimeter before soldering.

- [ ] **Try the idea first**, USB in, unit running: join Pico pins 37 and 38 with tweezers for a
  moment. Display and lights must go off, and come back when released. If not, stop here.
- [ ] Everything unplugged. **Pico row** (the row nearer the board): middle lug to Pico pin 38
  (GND), the outer lug on the **I** side to pin 37 (3V3_EN). Both pins are on the board's back. The
  wires pass from front to back in the board's top corner notch by the switch; tape them to the
  board there, against the notch's inner corner, so the tray's corner column (about 1 mm away)
  does not catch them.
- [ ] **12 V row** (the row nearer the panel): lift the leg of fuse F1 out of its hole on the jack
  side (F1 pad 1, `+12V_IN`), the other leg stays. Middle lug to the freed hole, the outer lug on
  the **0** side to the lifted leg; insulate that joint. The wires run on the board's front,
  between the indicator tubes and the display.
- [ ] Meter, nothing plugged in: in 0, pins 37 and 38 joined and the 12 V row open; in I the
  opposite.
- [ ] Nut loose, switch hanging in front of the tongue, ring's tab towards I. Slide the tray on, the wall between
  the switch's body and the ring; tab in its hole, six front screws, then the nut.
- [ ] USB and 12 V in: 0 dark, I everything back and the bridge reconnects.
- To open the unit again: loosen the nut, then the six screws. Nothing to unsolder.

## Open points

- Keyboard: key count, matrix, board.
- Case and bezel: after the display module is measured.
- Supply and backlight drive: after step 1.
