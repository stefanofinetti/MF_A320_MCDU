# Architecture

Working draft, started 2026-11-17. Nothing here is built or tested on hardware yet.
The sections below are dated: a later section overrides an earlier one where they
differ, and the summary at the top is kept current.

## Fixed points

* **Aircraft: Fenix A320 in MSFS 2024.** The unit replaces the iPad that today shows
  the Fenix MCDU in Safari; the iPad stays, for the EFB only.
* **No WinWing / WinCtrl MCDU** (about 200 EUR): avoiding it is the reason for the
  project. Coexistence with one is not a requirement.
* **Display: Tenstar Robot 3.5" IPS TFT, 320 × 480, ST7796S, SPI**, on a blue carrier
  PCB with a 9-pin 2.54 mm header. Already in hand (AliExpress). Used in landscape,
  480 × 320.
* **Controller: Raspberry Pi Pico, original, RP2040.** Two bought 2026-11-17, arriving
  2026-11-18. The RP2350 (Pico 2) was dropped: no original under 20 EUR, and the
  firmware needs no frame buffer.
* **The MCDU text is not in LVars**, so MobiFlight cannot be the bridge. A small
  Python program on the PC reads the Fenix and feeds the Pico over USB serial.
* Everything is hand soldered: generous spacing, no fine-pitch parts.

## Requirements (the user, 2026-11-17)

1. **No flying leads.** The Pico is soldered flat by its castellations on a PCB, which
   also carries the backlight and the keyboard connections.
   * **The Pico sits behind the display**, its USB connector towards the top of the
     MCDU case, so the cable leaves through the top wall with no extra parts. The
     Pico is 51 × 21 mm; the display module 59.15 × 94.84 mm, so it fits in the
     module's shadow. Clearance between the two to be checked against the display's
     back (FPC connectors, header, parts) once the module is measured.
   * **The Pico's underside is flat** (the user), except for the micro-USB connector's
     soldered shell legs: the board needs a slot or keep-out under them, and no
     copper under the Pico's bottom test pads. Start from Raspberry Pi's castellated
     footprint.
   * **A 12 V barrel jack next to the Pico** feeds the backlight line (key legends),
     with all the headroom it needs, like the glareshield's 12 V strings.
   * Following the glareshield rules (not yet confirmed for the MCDU): the Pico and
     the display run from USB 5 V; the 12 V side feeds only the LEDs; the two share
     GND only, nothing can back-feed VBUS.
2. **Two separate brightness controls**, as on the real MCDU (the user, 2026-11-17):
   * **Key backlight** (12 V): the pedestal integral lighting. PWM from a Pico pin on
     a MOSFET, following the pedestal level, most likely `L:N_PED_LIGHTING_PEDESTAL`
     as on the RMP. How it reaches the Pico (bridge or MobiFlight) is open.
   * **Display brightness**: the MCDU's own BRT / DIM keys. The physical keys go to
     the Fenix like every other key, and the panel backlight (BL, GP8 PWM) follows
     the Fenix's MCDU brightness value, so the sim and the hardware always agree.
     The variable is not known yet: look for it in the GraphQL schema. If the Fenix
     does not expose it, the Pico handles BRT / DIM locally.
     **2026-12-22: the Fenix accepts BRT / DIM but exposes no brightness value, so the
     Pico steps the panel itself and the bridge also presses the keys in the Fenix**
     (the user's choice; see *Firmware 0.3 and bridge keys*).

3. **The MCDU is on only when the aircraft is powered** (batteries and/or external
   power). Cold & dark, the display stays dark even when the unit is plugged in
   (the user, 2026-11-17). **Implemented 2026-11-17** (firmware and bridge, built and
   tested on the PC only; `BOOT_TEST_PAGE` stays 1 for the bench test):
   * **Power state from the Fenix.** Primary: an electrical variable read by the
     bridge on the same GraphQL subscription (`--power-ref NAME…`, any non-zero = on);
     the name is to be found with `tools/fenix_probe.py --watch`. Fallback, the
     default until then: an all-blank `mcdu1.display` counts as off.
   * New frames: `T` shows the test page, `O` turns the panel dark. The panel lights
     only on a grid or `T`, after drawing, so an old page never flashes up.
   * Off means backlight 0 and the grid cleared; on means the backlight goes back to
     the BRT/DIM level and the grid is redrawn.
   * **Nothing on the panel without the sim**: the bridge's status pages ("FENIX NOT
     CONNECTED") move to the PC log only; the panel stays dark.
   * **Dark when the bridge stops**: the bridge already pings every 5 s; the firmware
     blanks the panel when no frame arrives for about 15 s (PC asleep, bridge closed,
     sim quit).
   * **Boot dark**: the firmware's start-up test page becomes a `config.h` option
     (`BOOT_TEST_PAGE`, on for the bench, off once installed), and the bridge gets a
     `--test` switch to show it on demand.
   * The key backlight follows the pedestal lighting, which the Fenix already drops
     to 0 cold & dark (to check, as for `N_FCU_LIGHTING`).

## Block diagram

```
 MSFS 2024 + Fenix A320
   │  Fenix GraphQL server, ws://localhost:8083/graphql/
   │  (also serves the iPad's EFB and MCDU pages: several clients at once work)
   ▼
 bridge/mcdu_bridge.py  (PC)
   │  subscription dataRefs(aircraft.mcdu1.display) → XML rows
   │  → 14 × 24 cells [char code, attribute] → binary frame, only on change
   ▼  USB CDC serial
 Raspberry Pi Pico (RP2040)  firmware/
   │  parses frames, redraws only the cells that changed, 20 × 22 px each
   ▼  SPI0, 40 MHz (up to 62.5)
 ST7796S 3.5" IPS 480 × 320
```

Keys (not designed yet, see *Keyboard*) go back the other way.

## Data source: the Fenix GraphQL server (2026-11-17)

Found in MobiFlight's own script for the WinCtrl CDU,
`%LOCALAPPDATA%\MobiFlight\MobiFlight Connector\Scripts\Winwing\fenix_winwing_cdu.py`,
and in third-party projects (FlightPadFMC, msfs-blind-assist). Fenix publishes no
official documentation for it.

* Endpoint `ws://127.0.0.1:8083/graphql` (HTTP on the same path), GraphQL over
  WebSocket, `graphql-transport-ws` (`gql` package, `WebsocketsTransport`). **IPv4
  only**: `localhost` makes Windows try ::1 first (msfs-blind-assist PR #296).
* `Software/tools/fenix_probe.py` (2026-11-17): dumps the schema to
  `tools/fenix_schema.txt`, reads a list of guessed names, and with `--watch` prints
  every change, to find the BRT/DIM, power and pedestal-lighting names in the sim.
* Subscription:
  ```graphql
  subscription OnDataRefChanged($names: [String!]!) {
    dataRefs(names: $names) { name value }
  }
  ```
  with `names = ["aircraft.mcdu1.display", "aircraft.mcdu2.display"]` (CAPT, F/O).
  The Fenix pushes the whole screen whenever it changes.
* `value` is an XML string; each child of the root is one row, its `.text` the row.
  MCDU text is upper case only, so lower-case letters are inline format codes:

  | Code | Meaning |
  |---|---|
  | `s` / `l` | small / large characters from here on |
  | `a` `c` `y` `w` `g` `m` | amber, cyan, yellow, white, green, magenta |

  Every row starts large and white. Symbols arrive as stand-in characters:

  | Fenix | Symbol | Code on the wire |
  |---|---|---|
  | `#` | ☐ box | 0x80 |
  | `¤` | ↑ | 0x81 |
  | `¥` | ↓ | 0x82 |
  | `¢` | → | 0x83 |
  | `£` | ← | 0x84 |
  | `&` | Δ (overfly) | 0x85 |
  | `°` | ° | 0x86 |

* Keys: GraphQL `writeInt` mutations on `system.switches.S_CDU1_KEY_<KEY>`
  (`S_CDU2_…` for the F/O), value 1 = pressed; e.g. `S_CDU1_KEY_LSK1L`
  (FlightPadFMC changelog, msfs-blind-assist `FenixMcduSides.cs`). The mutation text,
  the release value and the other key names are **not confirmed**: from the schema.
* Several clients at once work: the user's iPad already keeps two Safari windows on
  port 8083 (EFB and MCDU).

### Read on the live Fenix (2026-11-18, MSFS 2024)

* **No introspection** (HTTP 400 "Introspection is not allowed", HotChocolate HC0046),
  and no HTTP query returns datarefs (`dataRef` is a namespace type
  `DataReferencesQuery` with unknown fields). **The `dataRefs` subscription works** and
  sends every name's current value on subscribe, then each change: that is how the
  bridge and `fenix_probe.py` read.
* `aircraft.mcdu1.display`: XML `<root>` with a `<title>` child, then `<line>` children;
  lines start large and white, `s`, `g`, `w`… switch size and colour inline, `<` comes
  as `&lt;`. Blank (all spaces) in cold & dark.
* **Power:** `system.switches.S_OH_ELEC_BAT1` / `BAT2` / `S_OH_ELEC_EXT_PWR`, indicator
  `system.indicators.I_OH_ELEC_EXT_PWR_L`. With BAT1 on: `I_CDU1_FAIL` blinks 1 → 0,
  `I_CDU1_FM` → 1, then the MCDU MENU page. **The panel lit with the aircraft and stayed
  dark cold & dark** (requirement 3, blank-screen rule, no `--power-ref` needed).
* **Pedestal lighting knob:** `system.analog.A_PED_LIGHTING_PEDESTAL` (307, then 717
  after the user turned it; range to find). `system.analog.A_MIP_LIGHTING_FLOOD_PEDESTAL`
  = 205 also exists (the flood light).
* **MCDU brightness:** `system.analog.A_CDU1_BRIGHTNESS` / `A_CDU2_BRIGHTNESS` exist
  (255), but **did not move** when the user pressed DIM three times and BRT once.
  No `S_CDU1_KEY_BRT` / `DIM` name answered.
* **Key names that exist** (`system.switches.S_CDU1_KEY_…`): LSK1L, LSK1R, A, 1, DIR,
  MENU, SLASH, SPACE, DOT, MINUS, CLEAR, ARROW_UP, ARROW_DOWN. Not: CLR, OVFY,
  OVERFLY, PLUSMINUS, PLUS_MINUS, BRT, DIM. Writing them (the key press) is not tested.
* **Indicators that exist** (`system.indicators.I_CDU1_…`): FAIL, FM, FM1, FM2, IND,
  RDY, MCDU_MENU.

### HubHop presets (checked 2026-12-14, MobiFlight's local copy of 2026-12-09)

The user asked whether the Fenix variables are on HubHop. They are, as LVars (the
GraphQL `system.switches.` / `system.indicators.` names are the same):

* **Keys:** `L:S_CDU1_KEY_<KEY>`, 1 press / 0 release, for every key. The names that
  were missing above: `OVFLY` (overfly), `MINUS` (the +/− key), `CLEAR`, `SPACE`,
  `ATC_COM`, `FUEL_PRED`, `RAD_NAV`, `SEC_FPLN`, `AIRPORT`, `ARROW_LEFT` / `RIGHT`
  (the slew keys; `ARROW_UP` / `DOWN` as before).
* **BRT / DIM:** `L:S_CDU1_BRIGHTNESS_UP` / `L:S_CDU1_BRIGHTNESS_DOWN`, 1 / 0. This is
  why `S_CDU1_KEY_BRT` / `DIM` never answered: the panel brightness can follow the
  Fenix after all, if a brightness value moves when these are pressed (to check).
* **Indicators:** `L:I_CDU1_FAIL`, `FM`, `FM1`, `FM2`, `IND`, `RDY`, `MCDU_MENU` (and
  `DASH`, not on this panel).
* **Key backlight:** `L:N_PED_LIGHTING_PEDESTAL` (HubHop shows it × 50), the knob
  `L:A_PED_LIGHTING_PEDESTAL` 0..1.
* **The screen text is not there**: LVars are numbers. HubHop's only MCDU outputs are
  V1, V2, VR and FLEX. The display stays on the GraphQL bridge, and with it the keys
  and lights, since one Pico on one USB port cannot also be a MobiFlight board.

### Complete variable list for the firmware and bridge (2026-12-14)

From HubHop (above) and the live Fenix reads. LVar name `L:X` = GraphQL
`system.switches.X` for `S_`, `system.indicators.X` for `I_`, `system.analog.X` for `A_`
(as read on 2026-11-18); the GraphQL namespace of the `N_` value is not known yet.
CAPT side; the F/O side is the same with `CDU2`. **72 keys = 72 variables**: every key
with a legend has one.

| Key (schematic) | Fenix variable |
|---|---|
| LSK1L, LSK2L, LSK3L, LSK4L, LSK5L, LSK6L, LSK1R, LSK2R, LSK3R, LSK4R, LSK5R, LSK6R, DIR, PROG, PERF, INIT, DATA, FPLN, MENU, AIRPORT, DOT, SLASH | `S_CDU1_KEY_<same name>` |
| 0–9, A–Z | `S_CDU1_KEY_0` … `S_CDU1_KEY_9`, `S_CDU1_KEY_A` … `S_CDU1_KEY_Z` |
| RADNAV | `S_CDU1_KEY_RAD_NAV` |
| FUELPRED | `S_CDU1_KEY_FUEL_PRED` |
| SECFPLN | `S_CDU1_KEY_SEC_FPLN` |
| ATCCOMM | `S_CDU1_KEY_ATC_COM` |
| SLEW_LEFT | `S_CDU1_KEY_ARROW_LEFT` |
| SLEW_UP | `S_CDU1_KEY_ARROW_UP` |
| SLEW_RIGHT | `S_CDU1_KEY_ARROW_RIGHT` |
| SLEW_DOWN | `S_CDU1_KEY_ARROW_DOWN` |
| PLUSMINUS | `S_CDU1_KEY_MINUS` |
| SP | `S_CDU1_KEY_SPACE` |
| OVFY | `S_CDU1_KEY_OVFLY` |
| CLR | `S_CDU1_KEY_CLEAR` |
| BRT | `S_CDU1_BRIGHTNESS_UP` |
| DIM | `S_CDU1_BRIGHTNESS_DOWN` |
| BLANK1, BLANK2 | none (blank keys) |

Keys write 1 on press, 0 on release (HubHop presets).

| Function | Variable | Direction | Status |
|---|---|---|---|
| Screen | `aircraft.mcdu1.display` (XML) | read | works (bridge, live) |
| FM1, IND, RDY, FM2, FAIL, FM, MCDU MENU lights | `I_CDU1_FM1`, `I_CDU1_IND`, `I_CDU1_RDY`, `I_CDU1_FM2`, `I_CDU1_FAIL`, `I_CDU1_FM`, `I_CDU1_MCDU_MENU` | read | names exist (live, HubHop) |
| Key backlight | the knob `system.analog.A_PED_LIGHTING_PEDESTAL`, 0..1023 (`N_PED_LIGHTING_PEDESTAL` does not answer on GraphQL) | read | in the bridge since 2026-12-23 |
| Display brightness | none: `A_CDU1_BRIGHTNESS` stayed 255 while the written BRT / DIM dimmed the sim's MCDU (2026-12-22). The Pico handles it | — | local (firmware 0.3) |
| Aircraft powered | blank screen = off (works); or `S_OH_ELEC_BAT1` / `BAT2` / `S_OH_ELEC_EXT_PWR` | read | works |

**Untested:** writing a key through GraphQL. MobiFlight's own WinWing script
(`Scripts/Winwing/fenix_winwing_cdu.py`) only reads the screen; its keys go through
MobiFlight presets (LVars). Test a GraphQL write with `fenix_probe.py` before writing
the key code.

**Fallback if the GraphQL write fails (the user, 2026-12-14): SimConnect, never FSUIPC**
("an old program; this device runs on MSFS 2024"). The bridge writes `L:S_CDU1_KEY_…`
through SimConnect: an `L:` data definition set directly, or calculator code
(`1 (>L:S_CDU1_KEY_MENU)`) through the MobiFlight WASM module's client data area, which is
also SimConnect. Only the bridge changes: the board and the Pico firmware stay as they are
(key events over USB either way).

**The test (written 2026-12-14, not run yet):** `Software/tools/fenix_key_test.py`, checklist
`docs/key_test.html`. Subscribes to the screen and the key and brightness names, tries
the candidate mutations with value 0 on `S_CDU1_KEY_MENU` (harmless), keeps the first one
answered without errors, presses MENU (1, 150 ms, 0) and checks the page changes, holds 1
for 3 s to see whether the Fenix releases it itself, then presses BRIGHTNESS_DOWN x3 and
UP x3 and lists the brightness names that move. Log in `tools/fenix_key_test.log`
(ignored by git).

## Serial protocol (2026-11-17)

Defined in `Software/firmware/src/protocol.h`, the reference for both sides.

* PC → Pico, binary frames: `A5 5A type len_lo len_hi payload checksum`, checksum =
  XOR of type, both length bytes and the payload.
  * `G` grid: 336 cells (14 rows × 24 columns, row by row) × [char code, attribute];
  * `L` backlight 0..255;
  * `C` config: MADCTL, inversion, applied live (for the first power-on);
  * `P` ping → `PONG` (or `MCDU READY <version>` before the first grid).
* Attribute byte: bits 0–2 colour (0 white, 1 cyan, 2 green, 3 amber, 4 magenta,
  5 yellow, 6 red, 7 grey), bit 3 small, bit 4 inverse.
* Pico → PC: text lines (`MCDU READY`, `PONG`, `ERR …`); key events will be added here.
* A full grid is 678 bytes; the Fenix sends only on change, so the link is idle most
  of the time.

## Display (2026-11-17)

From the seller's drawing (portrait). **Measure the part before drawing any case**:
the drawing is a seller's, not a datasheet.

| Item | Value |
|---|---|
| Carrier PCB outline | 59.15 × 94.84 mm, 1.20 thick |
| Overall thickness | 6.3 mm (glass + PCB + parts) |
| TFT glass | 55.26 × 85.00 ± 0.2 mm, 2.40 ± 0.1 thick |
| Active area | 48.96 × 73.44 mm |
| Mounting holes | Ø3.0, four corners (centres to measure) |
| Header | 9 pins, 2.54 mm, 20.32 mm span, short edge |
| Back | 8080 16-bit and 8-bit FPC connectors, IM0–IM2 resistor jumpers (set to SPI) |

* **Measured by the user with a caliper (2026-11-18).** Landscape, seen from the glass,
  the page reading upright (MADCTL 0x28); x from the PCB's left edge, y from its top edge:

  | Item | Measured | Derived (mm) |
  |---|---|---|
  | PCB | 94.82 × 59.17, nothing sticks out | |
  | Glass | left 4.91, right 4.45, top 1.27, bottom 1.27 from the PCB edges | x 4.91 … 90.37 (85.46 wide), y 1.27 … 57.90 (56.63) |
  | **Lit area** | left 3.3, right 8.4, top 3.3, bottom 3.3 from the glass edges | **x 8.21 … 81.97 (73.76), y 4.57 … 54.60 (50.03)**; centre x 45.09, i.e. **2.32 left of the PCB centre**, centred in y |
  | Holes | Ø2.9; edge gaps TL 0.5 / 4.1, TR 1.3 / 4.1, BL 0.7 / 4.1, BR 1.2 / 4.0 | centres TL (1.95, 5.55), TR (92.07, 5.55), BL (2.15, 53.62), BR (92.17, 53.72); beside the glass, on the unlit plastic border |
  | Header | on the **left** edge, pin 1 at the **bottom**; row centre about 1 from the left edge, pin 1 centre 19 from the bottom (pins soldered, read with tolerance) | taken as centred on the short edge: **pin 1 at y 39.75, pin 9 at y 19.43** (x ≈ 1.0–1.3: check against the module before the board goes out) |
  | Thickness | PCB back to glass face 5.3; tallest part on the back 2.5 | |
  | Header pins (soldered pointing back) | 8 long from the PCB back, plastic strip 2.3 | |

  * The lit area is 0.3 mm wider and 1.1 mm taller than the seller's 73.44 × 48.96, and
    the glass 1.4 mm taller than 55.26: the caliper on the plastic border is the likely
    difference. Use the measured values; the window gets 1 mm of margin anyway.
  * LSK data row k centre (see *LSK pitch*): **y = 4.57 + 8.72 + 7.04k = 13.29 + 7.04k mm
    from the module PCB's top edge** (k = 0..5).
  * Stack on a 2.54 female socket (8.5 tall) on the main board: module back at
    +8.5 + 2.3 = 10.8, **glass face at 16.1 mm above the main board**.
* **Header pins, read on the board by the user (2026-11-17).** Display held in
  portrait as in the seller's picture, left to right, pin 1 to pin 9:

  | Pin | Name | Use |
  |---|---|---|
  | 1 | GND | ground |
  | 2 | VCC | supply, 5 V, through the on-board 6206 3.3 V LDO |
  | 3 | SCL | SPI clock |
  | 4 | SDA | SPI data in (MOSI) |
  | 5 | RST | reset |
  | 6 | DC | data / command |
  | 7 | CS | chip select |
  | 8 | BL | backlight |
  | 9 | SDA-O | SPI data out (MISO), not connected |
* **Confirmed on the bench (2026-11-18): MADCTL 0x28 (landscape, BGR) and
  inversion OFF** (`TFT_INVERT 0`; with inversion on the background is white).
* Controller: 320 × 480 is beyond the ST7789V (240 × 320), so ST7796S as listed.
  Confirmed only when the panel shows the start-up page.
* Landscape active area 73.44 × 48.96 mm, aspect 3:2, a little wider and lower than
  the real MCDU screen. The cockpit bezel hides the difference.

### Character grid

* 24 columns × 14 rows, cells **20 × 22 px**, columns edge to edge across 480 px.
  Rows: see *LSK pitch on the 3.5" panel* (uneven since 2026-11-17).
* Colours (RGB): white 255/255/255, cyan 0/215/255, green 30/255/30, amber 255/165/0,
  magenta 255/70/255, yellow 255/255/0, red 255/40/40, grey 150/150/150. Tune on the
  real panel.

### Font

* **B612 Mono** (the open-source cockpit font Airbus commissioned), installed on the
  PC. `Software/tools/make_font.py` rasterises it:
  * 2 bits per pixel (4 anti-aliasing levels), 110 bytes per glyph;
  * codes 0x20–0x86 (ASCII + the 7 symbols), 103 glyphs × 2 sizes = 22.7 KB of flash;
  * large: cap height 16 px; small: 12 px; same baseline;
  * the ☐ box is always drawn by the script, cap-height tall: the font's own is too
    small.
* Outputs `firmware/src/font_data.h`, `bridge/font_data.bin` (for the PC preview) and
  `tools/font_preview.png`.

## Firmware (2026-11-17)

`Software/firmware/`, PlatformIO, the same platform and core as the SF_OVHD Pico build:
`maxgerhardt/platform-raspberrypi`, `board = pico`, `board_build.core = earlephilhower`.

* **No frame buffer.** Each changed cell is rendered into a 20 × 22 × 2-byte buffer and
  pushed to the panel as one window. A full repaint is 336 cells, about 300 KB over
  SPI, roughly 60 ms at 40 MHz; a normal page change redraws a few dozen cells.
* Own minimal ST7796S driver (`st7796.cpp`): reset, command set 2 unlock, 16-bit
  COLMOD, vendor power/gamma values, MADCTL and inversion from `config.h`.
* **Start-up page** shows the corners (TL, TR, BL, BR), every colour, inverse video,
  the small font and the symbols, so the first power-on tells at once whether
  orientation, colour order and inversion are right. `MADCTL` and inversion can be
  changed live from the bridge (`C` frame) before fixing them in `config.h`.
* Build 2026-11-17: RAM 14.4 KB of 264 KB, flash 88 KB of 2 MB. **Not yet run on
  hardware.**

### Pico pins

GP2/GP3 are an SPI0 pair on both the Pico and the RP2040-Zero, so the same wiring
works on either.

| GPIO | Pico pin | Display pin | Notes |
|---|---|---|---|
| GND | 3 (or 8) | 1 GND | |
| VBUS 5 V | 40 | 2 VCC | through the module's regulator, see *Supply* |
| GP2 | 4 | 3 SCL | SPI0 SCK |
| GP3 | 5 | 4 SDA | SPI0 TX |
| GP7 | 10 | 5 RST | |
| GP6 | 9 | 6 DC | |
| GP5 | 7 | 7 CS | |
| GP8 | 11 | 8 BL | PWM 20 kHz; only after the BL current test in *Supply* |
| — | — | 9 SDA-O | not connected |

Free for the keyboard: GP0, GP1, GP4, GP9–GP22, GP26–GP28 (20 pins).

## Supply (2026-11-17)

* **Regulator: marked "6206 3.3 U 2251"** (read by the user, 2026-11-17), in a
  SOT-89 (wide tab on one side, three legs on the other). A 6206-family 3.3 V LDO
  (XC6206 type): 6 V max in, low dropout (about 0.25 V), about 200 mA out.
  * **VCC from the Pico's VBUS (5 V, pin 40).** The panel logic is at 3.3 V, so the
    Pico's signals drive it directly.
  * About 200 mA for the whole module: check the backlight current against it (below).
* **Backlight: an SOT-23 marked "Y1"** near it, which may go to BL (the trace was not
  followed). Y1 is the usual marking of the SS8050 NPN transistor, so BL most likely
  only drives its base and GP8 can drive BL directly. Confirmed by the bench test:
  power the module, multimeter (mA) between BL and 3V3. A few mA = transistor, wire
  BL to GP8; tens of mA = BL feeds the LEDs, and GP8 needs a transistor of ours (an
  RP2040 pin gives about 12 mA at most).
* **BL pin current: 1.0 mA at 3.3 V** (measured 2026-11-18, 0.223 V across 220 ohm).
  BL is the base drive of the Y1 transistor: GP8 drives it directly, no transistor of
  ours. BL floats at 0 V (no pull-up on the module): backlight off until driven.
* Backlight current at full brightness: measure. A 3.5" panel usually takes 60–120 mA.

## Bridge (2026-11-17)

`Software/bridge/mcdu_bridge.py`, Python 3.11, packages `gql[websockets]` (4.4),
`pyserial`, `pillow`, in a venv in `bridge/.venv` (installed 2026-11-17).

Tested 2026-11-17 without hardware and without the sim:
* demo pages parsed and drawn with `--preview` (`Software/tools/demo_init.png`,
  `demo_page2.png`): grid, colours, both sizes and the symbols come out as planned;
* Fenix not running: the connection fails after about 4 s, the status page
  "FENIX NOT CONNECTED" is published and the bridge retries every 3 s;
* a grid frame is 678 bytes.

**Not tested yet:** the Pico link (no board until 2026-11-18) and the real Fenix XML.
The row layout (one root child per row) is taken from MobiFlight's script; check the
first real screens against the iPad.

* Finds the Pico by USB VID 0x2E8A, or `--port COMx`.
* `--side 1|2`: CAPT or F/O MCDU.
* `--demo`: built-in pages in the Fenix XML format, no sim needed; tests the parser,
  the link and the panel.
* `--preview FILE.png`: draws the grid on the PC with the same font tables, no
  hardware needed.
* `--madctl`, `--invert`, `--backlight`: first power-on tuning.
* Shows a status page on the panel when the Fenix is not reachable.

## Reference: WinCtrl MCDU-32 manual (2026-11-17)

`MCDU-32-User Manual V1.0` (WinCtrl, 2024-11), supplied by the user. Its drawings are
vector, so positions can be measured in the PDF (PyMuPDF `get_drawings`).

* **Outline 146 × 228 mm**, 28.5 mm deep (front plate to back). 146 mm = 5.75", the
  ARINC pedestal width.
* Back mounting: 6 × Ø5.1 holes, 136.0 mm apart across, rows 105.0 and 95.0 mm apart.
* Key travel: line select keys 1.0 mm at 5 N ± 1.5; keypad 1.3 mm at 5.5 N ± 1.5.
* **74 keys** (manual numbering, page 10):

  | # | Keys |
  |---|---|
  | 1–6, 7–12 | line select keys, left 1L–6L and right 1R–6R |
  | 13–18 | DIR, PROG, PERF, INIT, DATA, blank |
  | 19, 26 | BRT, DIM (stacked, right of the function rows) |
  | 20–25 | F-PLN, RAD NAV, FUEL PRED, SEC F-PLN, ATC COMM, MCDU MENU |
  | 27, 28 | AIRPORT, blank |
  | 29–32 | slew ←, ↑, →, ↓ |
  | 33–44 | 1–9, `.`, 0, `+/-` (round keys) |
  | 45–74 | A–Z, `/`, SP, OVFY, CLR |

* **Front reference** (the user's photo of the lit Fenix MCDU and the WinCtrl drawing,
  2026-11-18): the indicators show lit letters only on a dark window; the side ones
  (FAIL, FM left, MCDU MENU right) stack upright letters one under the other, MCDU and
  MENU with a gap; lit colours FM1, IND, FM2, FAIL amber, RDY green, FM and MCDU MENU
  white; the LSK tick bars are lit. Look here before asking how the front looks.
* **Indicator lights:** FM1, IND, RDY, a blank one, FM2 above the screen; FAIL and FM
  on the left of the keypad, MCDU MENU on the right. The WinCtrl unit also has a
  light sensor above the screen (not needed here).
* **Scale check needed:** the front view's outline measures 186 × 280 pt, an aspect
  1.50 against 1.56 for 146 × 228, so the drawing is about 4 % off in one direction.
  Check a few key pitches against a photo of a real MCDU or the user's measurements
  before placing keys from it.

### Measured on the manual's drawings (2026-11-17)

`Hardware/tools/mcdu_layout.py` reads the vector front views. The back view (page 7)
is to scale: the 6 holes measure 136 × (105 + 95) mm at one scale, 1.4715 pt/mm on
both axes. **The front views (pages 4 and 10) are not**: their outline is 1.49 high
for 1 wide instead of 228 / 146 = 1.56, so they are stretched per axis to 146 × 228.
They are also not symmetric (left LSKs 3.5–11.5 mm from the left edge, right ones
129–137 mm, i.e. 9 mm from the right edge). Treat every number below as ±1–2 mm
until checked on a real unit or a scaled photo.

| Item | Size (mm) | Pitch (mm) | Notes |
|---|---|---|---|
| Screen window (bezel opening) | about 100 × 77 | — | from x 20 to 120, y 20 to 97: a **5" 4:3** screen |
| Line select keys | about 8 × 6.8 | 11.4 vertical | LSK1 centre at y ≈ 33.4; a short tick bar points from each key to the screen |
| Function keys (DIR … MCDU MENU, AIRPORT, slew) | about 14.3 × 10 | 17.3 across, 11.3 down | DIR centre ≈ (21.7, 115) |
| BRT / DIM | one key about 9 × 15.5, split in two halves | — | right of the function rows |
| Letter keys | about 9.7 × 10 | 13.7 across, 13.6 down | A centre ≈ (63.6, 143) |
| Number keys | round, about Ø9.5 | 13.6 | 1 centre ≈ (19.9, 173) |

Key centres for all 74 keys: `mcdu_layout.py` writes `Hardware/mcdu_keys.csv`. The
letter and number keys come from matched outlines; keys 1–32 (LSKs, function keys,
slew) are drawn as loose lines, so their CSV positions are the number labels of
page 10 and are off by up to about 2.5 mm (LSK1L: label y 35.9, key 33.4). Use the
table above for those until they are measured properly.

### Real A320 MCDU, tape-measure photos (2026-11-18)

Photos found by the user: `http://simpit.de/a320dim/a320co016.jpg` … `co019.jpg`
(http only). Read on the full-size images; the tape lies on the bezel, so the
recessed screen and the keys carry some parallax: **± 2 mm** on absolute positions,
better on differences (pitches).

* **co017** (tape vertical from the top edge, sharp) and **co018** (tape horizontal
  from the left edge, just under the screen, sharp) are the good ones. **co016**
  (horizontal across the keyboard) is soft and in strong perspective: pitches only.
  **co019** is blurred and at an angle: unusable.
* Outline: width about 143–146 (co018 gives 2 × 71.6 from the symmetric LSKs;
  manual 146), height about 224–228 (co017; manual 228). Take the manual's
  146 × 228.

| Item (real MCDU) | Measured | Photo |
|---|---|---|
| Screen opening (black, outer edge), width | **100 mm**, x 21.5 … 121.6 from the left edge | co018 |
| Screen opening, height | **100 mm**, y 6.9 … 106.8 from the top edge | co017 |
| Lit area inside the opening (the lighter dark rectangle) | about 97 × 87 mm, y 16.3 … 103.2 | co017 |
| LSK pitch (vertical) | **11.4 mm** (LSK1 37.5, LSK6 94.4 from the top) | co017 |
| LSK1 / LSK6 against the opening | 30.6 below its top / 12.4 above its bottom | co017 |
| LSK columns (centres) | 8.8 and 134.3 from the left edge; **±62.8 from the screen centre line** | co018 |
| Screen centre line | 71.6 from the left edge (opening and LSKs agree) | co018 |
| Function-key rows (DIR, F-PLN, AIRPORT, NEXT PAGE), centres | about 117, 130, 145, 159 from the top | co017 |
| Letter rows (A … Z), centres | 147 … 214 from the top, **pitch 13.5 mm** | co017 |
| Letter / number columns, pitch | about 14 mm (soft photo; manual 13.6–13.7) | co016 |

* The LSK pitch (11.4) and the letter pitch (13.5–14) agree with the WinCtrl manual's
  measures above, so the manual's key layout can be trusted for pitches.
* The real screen opening is **about 100 × 100 mm** with a lit area of about
  97 × 87, larger than the 100 × 77 read from the manual. Against the 3.5" panel's
  73.4 × 49.0 active area this makes the gap bigger, not smaller (see the next
  section and *Display choice*, still open).

### The 3.5" display against a real-size MCDU (2026-11-17)

* The real screen window is about 100 × 77 mm; the 3.5" panel's active area is
  73.4 × 49.0 mm. At real size it fills about 73 % of the width and 64 % of the
  height of the window.
* **The LSKs cannot line up with the text.** The LSKs sit next to the data lines
  (rows 3, 5, … 13), two text rows apart, 11.4 mm apart. The 3.5" panel's 14 rows are
  3.5 mm apart (22 px of 320 over 49 mm), so two rows are 7 mm: the six data lines
  span 35 mm against the LSKs' 57 mm.
* So with real-size keys a real-size MCDU needs a screen about 80 mm tall for the 14
  rows, i.e. a 5" 4:3 panel (101.6 × 76.2 mm: rows 5.4 mm apart, LSK pairs 10.9 mm
  against 11.4). Decided first to keep the 3.5" and close up the LSKs (next
  section), then, the same day, **a 5" 640 × 480 4:3 panel** (*Display choice*).

### LSK pitch on the 3.5" panel (the user's choice, 2026-11-17)

The user keeps the 3.5" panel (he knew it was smaller, and a 5" 4:3 with the same
features may not exist) and asks for the LSKs as close together as needed to stay in
line with the rows.

* **Rows are no longer evenly spaced.** The firmware (`rowY()`) and the bridge's
  preview (`row_y()`) place: title row at y 0; label k at 22 + 46k and data k at
  46 + 46k px (k = 0..5); scratchpad at 298. The six pairs take the whole height
  between title and scratchpad: **46 px = 7.04 mm per pair, the most a 320 px panel
  allows** with 22 px rows (22 + 6 × 46 + 22 = 320). Even spacing gave 6.7 mm.
* **Data row k (LSK k) centre: 57 + 46k px = 8.72 + 7.04k mm from the top of the
  active area** (0.153 mm/px). The active area's position on the module is still to
  measure; the LSK column is placed from it.
* **LSKs at 7.04 mm pitch** instead of 11.4: caps about 5 mm tall (about 2 mm
  between them), the real 8 mm width. The tick bars between key and screen stay.
* **LSK switch: APEM MJTP1243** (the user, 2026-11-17), the tactile under the
  glareshield's small Korry: `Button_Switch_THT:SW_PUSH_1P1T_6x3.5mm_H4.3_APEM_MJTP1243`,
  body 6 × 3.5 mm, through-hole pads 6.5 mm apart. Laid with the pads along the key's
  width, it takes 3.5 mm of the 7.04 mm pitch: easy to hand solder. In the schematic
  since 2026-11-17 (SW1–SW12).
* The screen window shrinks to the panel (about 75 × 51 mm, with the rows edge to
  edge); the rest of the MCDU (keypad, function keys, outline) stays real size, so
  the area round the screen gets a wider bezel.
* Alternative, not checked: a 4.0" 480 × 320 ST7796S SPI module (same controller,
  same firmware, active area about 84 × 56 mm if it matches the usual ones) would
  give 8.0 mm per pair.

### Display choice: OPEN (2026-11-17)

**Not decided.** The user's idea was to use the 3.5" he already owns; the 5" kit
below makes the unit too complicated (panel between the LSK columns, a 100 × 55 ×
10 mm controller board, depth). He will think about it; nothing is ordered. Until
then the 3.5" with the LSKs at 7.04 mm (above) is the working design: firmware,
bridge and schematic are built for it.

**2026-11-18, after the bench test with the live Fenix (F-PLN page):** the user finds
the 3.5" panel reads "wonderfully well". The LSKs at 7.04 mm will be a bit tight, but
**if no other hardware has to be bought, the 3.5" is acceptable**. Working decision:
keep the 3.5" panel and design the keyboard around it; nothing is ordered.

**2026-11-18, the user (before the test):** the decision waits for the bench test, after seeing the real
Fenix pages on the 3.5" panel. The criterion is **comfortable to use**, not 100 %
realistic: a smaller-than-real screen is fine if it reads well. Do not reopen the
choice before he has seen it.

Option studied, 5" 640 × 480 4:3 ("if I spend money I want the best result": 4:3
like the original, no 16:9):

* **Panel ZJ050NA-08C** (5", 640 × 480, 4:3, TN, replacement for the Innolux
  AT050TN22), active area about 101.6 × 76.2 mm: the real MCDU window. Rows 5.4 mm
  apart, label/data pairs 10.9 mm against the LSKs' 11.4: real-size keys and LSKs.
  No 5" 640 × 480 IPS was found on AliExpress Italy.
* Sold with an HDMI + VGA + AV controller board, on 12 V. **Check the variant when
  ordering:** the listings sell "Only LCD", "Only board" and "LCD with board" at very
  different prices (Yqwsyxl: board 23.09 €, LCD 26.99 €, both 47.99 €).
* Kits found 2026-11-17 on it.aliexpress.com (IVA included, free shipping):
  37.39 € (item 1005010665257175, one variant "lcd driver and LCD", 97.4 % seller),
  44.31 € (1005012146613794, variant "LCD with board", 100 % seller), 47.99 €
  (Yqwsyxl 1005001705777427, variant "LCD with board", 93.8 % seller).
* **What changes:** the Pico drives the board's **VGA input** (PIO, 640 × 480,
  2 bits per colour + H/V sync, about 8 pins, resistor DAC), text rendered on the
  fly from the same grid and font scaled to the new cell size. The ST7796 driver,
  the 9-pin socket and the 5 V display feed go; the bridge and protocol stay. The
  controller board takes 12 V from our jack: F1 and the 12 V budget grow (board
  current to measure). The 3.5" stays for the bench test of the Pico, the link and
  the bridge.

### Keys built like the RMP V5 buttons (the user, 2026-11-17)

The square and round keys (13–74) copy the RMP V5 button, read (not saved) from
`D:\MobiFlight\RMP V5\3D FIles\RMP_Button.FCStd`, VHF1 button (12.5 × 8 mm cap):

| Part | Material | Shape (RMP numbers, Z = 0 at the cap's base) |
|---|---|---|
| Transparent block | clear PLA | cap 12.5 × 8 (R0.5) from Z 0 to 4.2; base to −0.5; **flange 14.5 × 10 (R1.5) from −1 to −0.5**, the stop under the panel; **stem Ø6 from −1 to −6, then Ø4.5 to −12**, which presses the tactile |
| Upper layer | legend layer (black + white, multi-material) | 1.6 mm, Z 4.2 to 5.8, same outline as the cap |
| Casing | black | 0.5 mm wall round the cap (outside 13.5 × 9) from Z 0 to 6, with a 0.5 mm lip to 14.5 × 10 at −0.5: stops light leaking sideways |

* The clear stem and flange carry the backlight up into the cap, so the LEDs sit on
  the board round each stem (the RMP has them on a separate LED board, 0805 LEDs).
* **Switch: APEM MJTP1230 6 × 6 THT**, the RMP's, footprint
  `MCDU:Switch_Tactile_THT_6x6mm_MJTP1230` (copied from RMP V5 `Libraries`, with its
  3D model `1825910-6.STEP`). Pads 1 (0, 0) and 2 (6.5, 0) are one side, 3 (0, 4.5)
  and 4 (6.5, 4.5) the other; the RMP wires signal on 1, GND on 3 and 4. Schematic
  symbol `Switch:SW_MEC_5G` (1, 2 = A; 3, 4 = B): column on 1 and 2, the key's diode
  on 3 and 4.
* It fits every key: letters 13.7 mm pitch, numbers 13.6, function keys 17.3 × 11.3.
  BRT / DIM (two halves of one key about 9 × 15.5) take two switches about 7.75 mm
  apart: 1.75 mm between bodies, to check at layout.
* The MCDU keys are 9.7 × 10 (letters), Ø9.5 (numbers), 14.3 × 10 (function): the
  RMP button is scaled to each, keeping the stem, flange step and wall thicknesses.

### Key caps (the user, 2026-11-17)

* Black caps, white legends on the top surface so they read unlit: printed with the
  0.2 nozzle as on the glareshield, 2 layers of 0.12 mm white on top, clear PLA
  below for the backlight.
* The real backlight is amber; warm white LEDs are used, as on the glareshield
  (amber LEDs come out dark orange). Accepted.

## Unit outline and mounting (the user, 2026-11-18)

* **Use: on the desk**, next to keyboard and mouse. A cockpit build may come one day.
* **Mounting holes as the WinCtrl MCDU-32**: 6 × Ø5.1 at 136 × (105 + 95) mm (back view
  of the manual, page 7), for a future panel mount. Holes 200 mm apart vertically only
  fit the full outline, so **the outline stays 146 × 228 mm**, as the real MCDU and the
  WinCtrl; the 3.5" panel gets a wider bezel round its window.
* **Hole centres** (back view, page 7, read at 110 dpi): x 4.9 and 141.1, y 14.2, 119.2
  and 214.2 from the top edge.
* **Front layout: `Hardware/tools/front_layout.py`** holds every position (keys, lights,
  window, module, holes) and draws `Hardware/front_layout.png` / `.csv` (not committed).
  First version 2026-11-18: module PCB at x 27.91 … 122.73, y 35.06 … 94.23 (lit area
  centred on the unit); window 75.4 × 51.6 (lit area + 0.8); LSK rows y 48.35 … 83.55
  (block centred where the real LSKs are), columns x 10 / 136, caps 8 × 5; keyboard from
  the manual's front view; lights where the WinCtrl front view has them (FM1 … FM2 at
  y 5.4, FAIL / FM upright at x 8.6, MCDU MENU upright at x 135.1). To review with the
  user before any model.
* **Reviewed by the user (2026-11-18):** the **WinCtrl manual is the reference** for the
  key layout (the simpit.de photos show a much older MCDU; WinCtrl may follow the other
  maker's newer unit): numbers 2.8 mm below the K row, AIRPORT / blank, ← ↑, → ↓ as
  drawn. **Function keys 14.3 × 9** (1.9 mm web between rows at the 10.9 pitch). The
  21 mm band under the screen stays, so the holes and the panel layout do not move.
* For the desk: a printed stand (feet or a tilted base) screwed to the same 6 holes,
  so the unit itself stays the cockpit-ready part.
* Waiting for: the display module measurements (`docs/measure_display.html`, local),
  then PCB and case in FreeCAD.

## FreeCAD model, first version (2026-11-18)

`3D Files/MCDU.FCStd`, written by `Hardware/tools/freecad/mcdu_model.py` with FreeCADCmd
(no GUI, no Save As); positions from `front_layout.py`. **Regenerating rewrites the file**;
`keep_gui.py` (copied from the Glareshield) keeps the user's colours and visibility.

* **Params** spreadsheet holds every size (key types, stack, module, switches, board);
  the key and switch bodies read it through expressions.
* **Keys:** one App::Part per type (lsk, func, letter, number, brtdim) in the hidden
  *Masters* group, each with three sketch-based Bodies as the RMP button: black casing
  (0.5 wall, from the panel back face to 6 above the face, 0.5 lip under the panel), clear
  block (cap to 4.2, flange under the lip, stem Ø6 × 5 then Ø4.5 down to the actuator; LSK
  stem Ø3.5) and the 1.6 legend layer. 74 `App::Link`s (`K_<name>`) place them; 74 links
  (`S_<name>`) place the switch placeholders.
* **BRT / DIM:** two halves 9 × 6.8 with a 1.9 web (the first check found them
  overlapping as two 7.75 halves).
* **Z stack** (Z = 0 front face, + towards the user): panel 2.0; display glass 0.3 behind
  the panel; module on its socket (8.5 + 2.3 + 5.3 = 16.1); **board top at Z −18.4**,
  bottom −20.0; Pico flat on the back, down to −22.4 (USB −22.6); the 12 V jack on the
  front of the board at the top right (11 tall, 2.1 under the panel).
* **Front panel, third version (the user's corrections, 2026-11-18).** The second version
  (raised 3 mm frame round a recessed keyboard field, keys 6 proud) had it backwards:
  * **The face is flat**: no recessed keyboard field, no raised frame.
  * **A raised island about 2 mm high under the rectangular function keys** (the two
    function rows with BRT / DIM, and the AIRPORT and slew block under them on the left),
    L-shaped, 1.5 beyond the key holes.
  * **Keys stand low, as on the real MCDU:** function keys and BRT / DIM 1 mm above the
    island (3 above the face); letters and numbers 1.8 above the face (real: 1.5 to 2);
    LSKs 1.5. Each key type has its own height cell (`cap_func`, `cap_let`, `cap_num`,
    `cap_lsk`, `cap_bd`); the legend layer stays 0.2 under the key top, the clear block
    below it, the stems are unchanged.
  * **45° bevel** 1.5 deep round the screen window, in the 2 mm plate.
  * **LSK ticks, lit** (2026-11-19, the user): 1.0 × 17.5 slots through the plate from 1 mm
    past each LSK hole to 1 mm short of the bevel, filled in the same print with white
    on the face (0.24, two 0.12 layers at the 0.2 nozzle: more cuts too much light) and clear behind
    (bodies TickWhite, TickClear). The last 4.9 mm towards the screen lie over the
    display module's PCB, 4 mm behind the plate: that end gets light only from the side
    and along the clear, so expect it a little dimmer; the LSK LED is under the start.
    Export: `export_panel.py` (MCDU_Panel.3mf, four filaments; MCDU_Island.stl). **Indicator
    lights** (2026-11-19, the user): each window filled with clear through the plate
    (unlit it vanishes; white would show), in a 2.5 black frame (LightFrame; FAIL and FM
    share one) in the grey face; behind it a grey tube (LightTubes, wall 2.0, 1.3 on the
    tray side) down to 0.3 from the board, round the window and its LED (RDY's LED sits
    at y 10.5, the tube reaches it), so the amber / green never mixes with the white key
    light in the cavity. The blank light has a tube too and stays dark. **Legends:** the
    letters (B612 Bold, 3.0 high) are cut in a black mask of 0.48 (four 0.12 layers) on the face
    and filled with clear, so only the letters light; the side lights stack their letters
    upright (see Front reference). The blank light's mask is solid. Colours: plate,
    bosses, columns, tubes and island grey-blue (slot 2), frames black (1), tick face
    white (3), tick and window fill clear (4). **Decorative
    light-sensor rings** at (17.2, 5.9) and (128.8, 5.9).
  * **Six front mounting screws (M3, Ø3.4 through the whole unit)** where the WinCtrl front
    view has its screws: (5.4, 3.6), (140.6, 3.6), (5.4, 107), (140.6, 107), (8.6, 200),
    (136.5, 200). For a future panel mount, as on the RMP, not to hold the unit together;
    the heads sit on the face. The top two run in a tray column from the back up to the
    panel (the board is notched there); the other four in a Ø6 panel boss down to the board
    and a Ø6 tray column under it (board hole Ø3.4).
  * Relief view: `Hardware/tools/freecad/export_front_stl.py` then
    `Hardware/tools/stl_heightmap.py` (`Hardware/front_relief.png`, not committed).
* **Front panel holes and bosses:** key holes (casing + 0.3 per side in the plate, + 0.4 in the island: `hole_clr`, `isl_clr`) and light windows;
  eight Ø6 bosses from the panel down to the board for M2.5 screws at
  (25, 22), (121, 22), (20, 100), (126, 100), (8, 140), (131, 140), (55.5, 222.5),
  (112, 222.5) (layout coordinates).
* **Board placeholder:** 141 × 223, holes at the bosses.
* **Legends and dished keys (2026-11-18, the user's print method).** The keys print
  **face up**, from the stem, with supports where needed, as the RMP buttons: the top
  surface is the last thing printed, so the 0.2 nozzle gives clean legends also on a
  curved top.
  * **Square and round keys (letters, numbers, `/`, SP, OVFY, CLR) are dished**: a
    sphere 0.5 deep at the centre (`dish_d`), level with the casing at the inner wall.
    **The rectangular keys (function, BRT / DIM, LSK) are flat**, 0.2 under the casing top.
  * **Layers of the top, following the surface:** a black layer 1.6 (`layer_t`) with the
    legend cut through it; in the legend, **white for the top 0.24** (two 0.12 layers,
    `white_t`) and **clear below it** down to the clear block, so the backlight lights the
    legend and nothing else. The clear block's top follows the dish too.
  * **Text:** B612 Bold (`3D Files/fonts/B612-Bold.ttf`, OFL), the WinCtrl / Fenix legends:
    DIR, PROG, PERF, INIT, DATA, F-PLN, RAD NAV, FUEL PRED, SEC F-PLN, ATC COMM, MCDU MENU,
    AIR PORT, the four arrows, BRT, DIM, letters, digits, `.`, `+/-`, `/`, SP, OVFY with Δ,
    CLR; two blank keys; a 4 × 0.7 white bar on each LSK. Cap height 4.5 on letters and
    digits, 2.1 to 2.6 on the function keys, shrunk to fit where needed.
  * **Structure:** each key is its own App::Part `K_<name>` at its position: links to its
    type's black casing and clear block (the Masters, still driven by Params) and its own
    three bodies `KK_` (black layer), `KW_` (white legend), `KT_` (clear under the legend).
    The dish spheres are computed from Params when the generator runs: re-run it after
    changing `dish_d`, `layer_t`, `white_t` or a key size.
  * Checked: 74 keys, every body valid; the layers of a key do not overlap one another;
    dish depth on key A 0.50 at the centre. The file is about 20 MB (the letter outlines).
  * View with the legends painted: `export_front_stl.py`, then `stl_heightmap.py ...
    --overlay Hardware/front_with_keys_white.stl` (`Hardware/front_legends.png`).
* **Case tray** (added 2026-11-18): 2 mm walls up to the panel's back face, 2 mm back;
  inner back 6.5 below the board, **outer back at Z −28.5, the WinCtrl's depth**.
  * Eight Ø6 tubes stand under the board at the panel bosses: one **M2.5 screw from the
    back** through tube and board into the panel boss's insert clamps tray, board and
    panel together.
  * The six WinCtrl holes: Ø10 bosses inside the tray (0.5 under the board), **M3 heat-set
    inserts pressed in from inside** (OD 4.6 × 5.7, hole Ø4.2 × 5.7: M4 until 2026-11-19, the
    user has no M4 inserts), Ø3.4 clearance through the back: the
    screw pulls the insert against the back, and no insert shows from outside.
  * Top wall openings: micro-USB 12.5 × 9.5 at the Pico (runs 0.55 into the back at the
    wall), Ø12 for the 12 V plug at the jack.
* **Board:** a 15 × 3 notch in the top edge in front of the Pico's USB receptacle, so the
  plug's overmold clears the board (0.3 without it). The Pico sits 3.5 from the board's top
  edge (its receptacle stands 1.3 proud of its end).
* **Plugs** in the check: micro-USB overmold 10.5 × 7.5 and a Ø10 12 V plug body, both
  25 long.
* **Not modelled yet:** legends, LEDs, the desk stand, the panel's finishing (bezel
  details, tick bars, legends round the screen).
* **MJTP1230 (6 × 6) actuator: 5.0 mm above the board**, measured by the user (2026-11-18).

### Real board and display spacers (2026-11-18, the user)

* **The KiCad STEP replaces the placeholders.** `mcdu_model.py` reads
  `Hardware/MCDU_Main/MCDU_Main.step` (export it first: `kicad-cli pcb export step --force
  --user-origin 50x50mm --subst-models -o Hardware/MCDU_Main/MCDU_Main.step
  Hardware/MCDU_Main/MCDU_Main.kicad_pcb`; not committed) into `MainBoard` / `BoardSTEP`,
  its back face moved to Z −20.0. The board, switch, Pico and jack placeholders are gone.
  An imported vendor shape, the one exception to the sketch-body rule: the board is
  designed in KiCad.
* **Display spacers.** The user: the module sat only on its socket, nothing held it
  against the window. Now **4 printed spacers** (`Display/Spacer`, one body from Params,
  three links), Ø5, under the module's four holes, from the board up to the module's back:
  `sock_h + hdr_strip + mod_lift` = 11.1. Each is screwed to the board from the board's
  back with a **plain M2.5 × 8 screw cutting its own thread** (Ø2.2 pilot, 8 deep, through the board's 2.7
  hole) and has a **Ø2.5 × 1.0 peg** in the module's 2.9 hole. They lift the module
  `mod_lift` = 0.3 off the socket, so **the glass rests on the panel's back face round the
  window** (the glass is about 5 larger than the window on each side); the header pins
  stay 5.4 deep in the socket. No nut on the module's front: the right holes are 1.7 from
  the glass. Assembly: screw the spacers to the board, set the module on their pegs and in
  the socket, then fit the board to the panel.

### Desk stand (2026-11-18, the user: "like the WinCtrl")

The WinCtrl manual (pages 12 and 15) has two desktop positions with the same bracket:
**16° (recommended)** and 51° (nearly upright). First drawn at 21° from a misreading of the
bracket drawing on page 6; **set to 16° by the user** (2026-11-18). Ours: two printed side
brackets, `Stand/StandL` and `StandR` (mirror images, one body each, sizes in Params:
`stand_angle` 16, `stand_h0` 5, `stand_t` 5, `stand_flange_w` 15 × `stand_flange_t` 4,
`stand_cheek_x` 10, `stand_foot_w` 15 × `stand_foot_t` 3, `stand_web` 10):

* a **flange** under the unit's back, the whole length, 15 wide from the side, with the
  three **M3 holes** of that side, **countersunk from below** (Ø6.5, 90°, 1.6 deep; M4 until
  2026-11-19): M3 × 10 DIN 7991 screws into the tray's M3 inserts. Fit the brackets with the unit face down, then stand it up;
* a **cheek** 5 thick, 10 in from the unit's side (clear of the screw column), down to the
  desk, a trapezoid with a lightening window (10 web);
* a **foot** on the desk, 20 wide (cheek + 15 inwards), 3 thick, the whole length.

Heights above the desk at 16°: the back 5 at the keyboard end, **the near edge under the
hand about 32** (the unit's 28.5 depth × cos 16° + 5: the same at any angle, and the
WinCtrl's too); the far end 68 at the back, 95 at the front edge (228 × sin 16° = 63 + 5,
then + 27 for the depth). The cables leave the top wall upwards, clear of the brackets.
About 49 cm³ each (about 60 g of PLA at 100 %). Whole-unit check: the flanges sit on the tray's back (intended), no
other contact, nothing else changes. Side view: `Hardware/stand_side.png` (not committed).
Print files (2026-12-24): `export_stand.py` writes `STL Files/MCDU_StandL.stl` and `MCDU_StandR.stl`,
foot on the bed, supports under the flange.

### Clearance check (`mcdu_clearance.py`, 2026-11-18)

With the real board (922 solids, the STEP's parts one by one; the board's own parts
against each other are KiCad's DRC): **no overlap**. Header 0.31 above the socket (the
lift), spacers 0.49 from the glass edge, jack 0.75 from the tray wall, key flanges
0.80–0.90, LSK flanges 1.04, plugs ≥ 1.0 from the tray; contacts as intended (board on
bosses, tubes and spacers; glass on the panel; module on the spacers; stems on the real
switches, 0.035 mm³).

### Clearance check, earlier runs (`mcdu_clearance.py`, 2026-11-18)

Whole unit with the case tray and both plugs (2026-11-18), checked again after the
second and third front panels: 166 solids, every pair within 3 mm measured with `distToShape`; **no
overlap**. The first run of the new front found the front-screw bosses overlapping the
tray walls (286 mm³): the top two columns became tray-only, the others Ø6. Panel bosses
against key stems and switches: 4.7 mm at least.

| Pair | Min (mm) | Note |
|---|---|---|
| display glass – panel back face | 0.30 | designed gap (`glass_gap`) |
| jack – tray top wall | 0.50 | the jack's face sits at the wall by design |
| key – key (function rows, slew, BRT/DIM) | 0.80–0.90 | flanges under the panel at the WinCtrl pitches; the casings are 1.8–1.9 apart, the panel web 1.4–1.5 |
| 12 V plug – tray opening | 1.00 | Ø12 opening |
| LSK – LSK | 1.04 | flanges at the 7.04 pitch |
| USB plug – tray opening | ≥ 1.0 | 12.5 × 9.5 opening |
| module glass – its own back parts / standoffs | 1.2 | inside the module model |
| USB plug – Pico PCB / 12 V plug – board | 1.30 | the board notch clears the USB plug |
| Pico – tray back | 1.50 | |
| jack – panel | 2.1 | |
| switch – switch | 2.70 | BRT / DIM |
| everything else | > 3 | |

Intended contacts checked for overlap (all 0 mm³): key flanges on the panel, stems on
their switches, parts on the board, the module on its socket and standoffs, the tray on
the panel, the tubes on the board, the plugs in their sockets.

**Not ready to print yet:** the model has no LEDs, no diodes or other board parts, and
the THT pins under the board (about 2 mm, 6.5 free) are not modelled; the panel still
needs its finishing.

## Keyboard (not designed)

* 74 keys (above) and 7 indicator LEDs. The user knows the layout's quirks: go
  through it with him.
* GPIO budget: a plain matrix (9 × 9 = 18 pins) plus the display (6) and two PWMs
  already makes 26, the Pico's whole set, with nothing left for the indicators.
  **Proposal:** the matrix columns and the indicator LEDs on one shift-register
  chain (74HC595 / TLC5927, 3 pins), the 8 rows on GPIO inputs: 11 pins for keys and
  lights, 19 in all with the display and the two PWMs. Diodes on every key.
* Two ways to the Fenix: through the bridge (GraphQL writes) or through MobiFlight
  like the other panels. Choose once the GraphQL key names are known.
* The 2024 MCDU attempt (KiCad `MCDU_v1` on a Mega2560, EasyEDA exports
  `A320-MCDU-SMD`) was moved to the Recycle Bin on 2026-11-17 at the user's request:
  this project starts from scratch.

## Main board layout, first version (2026-11-18)

`Hardware/MCDU_Main/MCDU_Main.kicad_pcb`, two layers, 141 × 223 mm, from
`Hardware/tools/pcbgen/mcdu_pcb.py` (pipeline and scripts copied from the Glareshield V2
`tools/pcbgen`, design rules from its FCU board: 0.2 clearance, 0.25 / 0.5 tracks,
0.6 / 0.3 vias):

```
kicad-cli sch export netlist --format kicadsexpr -o MCDU_Main/mcdu.net MCDU_Main/MCDU_Main.kicad_sch
cd tools/pcbgen && KPY mcdu_pcb.py ../../MCDU_Main/mcdu.net ../../MCDU_Main/MCDU_Main.kicad_pcb && cd ../..
KEEP=U sh tools/pcbgen/route_board.sh MCDU_Main/MCDU_Main.kicad_pcb work
KPY tools/pcbgen/rule_area_vias.py MCDU_Main/MCDU_Main.kicad_pcb
KCLI pcb drc --format json --schematic-parity --refill-zones --save-board -o work/drc1.json MCDU_Main/MCDU_Main.kicad_pcb
KPY tools/pcbgen/finish_board.py MCDU_Main/MCDU_Main.kicad_pcb work/drc1.json
KPY tools/pcbgen/min_width.py MCDU_Main/MCDU_Main.kicad_pcb
KPY tools/pcbgen/silk_values.py MCDU_Main/MCDU_Main.kicad_pcb
KPY tools/pcbgen/mcdu_silk.py MCDU_Main/MCDU_Main.kicad_pcb
```
(run from `Hardware`). Freerouting gives a different result each run: a rerun means a
new check; once edited by hand the `.kicad_pcb` is the source.

* **Front:** the 74 tactiles under their keys; one warm white LED per key 5.0 above the
  6 × 6 switch, 6.1 beside the LSK switch (towards the screen), 6.0 right of BRT / DIM;
  the spare 75th LED left of BRT / DIM; the indicator LEDs under their windows (RDY at
  y 10.5, clear of the USB notch and the Pico's USB peg holes); J1 socket at the module's
  header; J2 jack and F1 at the top right.
* **Back:** the Pico (USB in the 15 × 3 notch), U2–U4, column and string resistors and
  caps under the display, where no key pins come through; Q1, Q2 and the 12 V parts by
  the jack.
* **Holes:** Ø2.7 at the eight board screws and the four display standoffs, Ø3.4 at the
  four lower front screws; notches round the two top front-screw columns. **No tracks or
  vias** within 3.6 of a screw hole and 2.8 of a standoff (rule areas): the panel bosses
  and tray tubes press there (Freerouting ignored the Edge.Cuts circles on the first run).
* **Result:** 474 connections, all routed; DRC 0 copper errors, 0 unconnected, schematic
  parity clean. 51 silkscreen warnings left (long key names over the switch outline,
  outlines near the edge): cosmetic. Switch reference and key name sit inside the switch
  body.
* **Whole unit with the real board** (`mcdu_board_check.py`, the KiCad STEP in place of
  the placeholders): no overlap. Contacts are the intended ones (tubes and bosses on the
  board, the module header on J1, the USB plug in the Pico, every stem on its switch with
  0.035 mm³: the model's actuator is 0.05 over the measured 5.0). Next: 12 V plug 1.4,
  Pico to the tray back 1.5, J1 to the module PCB 2.3, top LEDs to the tray 2.6. The
  jack and fuse have no KiCad 3D model: checked through boxes.
* **Open:** indicator LED colours ("colour TBD"); the order list for the parts not in
  stock; a 1:1 print to lay the real parts on before ordering.

## Parts in stock from the Glareshield V2 order (2026-11-18)

The user's real DigiKey cart for the Glareshield (`C:\Users\sfine\Downloads\DigiKey -
Carrello.pdf`, 42 lines, 138.59 €) bought more than `BOM_Glareshield_V2_DigiKey.csv` says:
that csv holds the exact board quantities, the cart the rounded-up ones. **Spare = cart −
Glareshield boards** (usage from `BOM_Glareshield_V2.xlsx`, board sheets × copies). Use
these first; anything else for the MCDU goes on a new DigiKey order.

| Part (DigiKey MPN) | Cart | Glareshield | **Spare** |
|---|---|---|---|
| LED warm white ASMD-CWG7-NX7J2 (1206 pads) | 200 | 140 | **60** |
| MLCC 100 nF 1206 CL31B104KBCNNNC | 50 | 27 | **23** |
| MLCC 1 µF 1206 CL31B105KAHNNNE | 50 | 36 | **14** |
| MLCC 10 µF 25 V 1206 CL31A106KAHNFNE | 50 | 42 | **8** |
| MLCC 4.7 µF / 2.2 µF 1206 | 10 / 10 | 8 / 8 | **2 / 2** |
| R 10k 1206 | 50 | 26 | **24** |
| R 510R 1206 | 50 | 44 | **6** |
| R 620R / 649R / 680R 1206 | 10 / 10 / 10 | 1 / 1 / 4 | **9 / 9 / 6** |
| R 4.7k / 2.2k / 59k 1206 | 25 / 10 / 10 | 19 / 3 / 3 | **6 / 7 / 7** |
| R 1k / 100R / 100k / 560k 1206 | 10 / 10 / 10 / 10 | 7 / 6 / 8 / 9 | **3 / 4 / 2 / 1** |
| AO3400A N-MOSFET SOT-23 | 10 | 6 | **4** |
| AO3401A P-MOSFET SOT-23 | 10 | 3 | **7** |
| TLV75801P LDO SOT-23-5 | 5 | 3 | **2** |
| USBLC6-2SC6 | 10 | 7 | **3** |
| DRV5033AJ Hall switch | 5 | 3 | **2** |
| USB-A vertical 105057 | 5 | 3 | **2** |
| JST B4P-VH header | 10 | 7 | **3** |
| CY7C65632 hub / toggle 100AWSP3T1B4M2RE | 2 / 5 | 1 / 4 | **1 / 1** |
| 4609X SIP-9 10k, 74HC165, B340A (SS34), 1N4148W, BAT43W, SB560, MF-RHT070, 47 µF, 22 µF, 22 pF, G5V-2, crystal, VH housings, B5P-VH | — | — | **0** |

Parts the Glareshield used but did not buy from DigiKey (in hand from earlier projects;
quantities unknown, ask the user): MJTP1243, MF-RHT050, 100 µF / 25 V radial D6.3,
TLC5927, green 1206 LEDs, PJ-102A jacks.

## Main board — schematic 0.3 (2026-11-19): nothing to buy but the board

The user has in hand: 74HC595s, the tactiles (MJTP1230, MJTP1243), TLC5927s (plenty),
MF-RHT050, 120 more warm white LEDs of another batch (good enough here), maybe 510R too.
The four amber indicators (D101, D102, D104, D105: FM1, IND, FM2, FAIL) are the user's
1206 LEDs marked "Yellow", which likely come out more orange than yellow (2026-11-19, his
call: the unit is not meant to be 100 % realistic). Footprint already 1206; the TLC5927
sets their current, so nothing on the board changes. Changes from 0.2:
* **72 backlight LEDs in 24 strings** (was 75 / 25): none under the two blank keys (no
  legend) and no spare. String resistors **from the Glareshield stock: 9 × 620R, 9 × 649R,
  6 × 680R** (5.3 / 5.1 / 4.9 mA at 12 V, ±4 %, the PWM sets the brightness). With 510R
  instead, use the same value on every string.
* **Column resistors 6 × 4.7k + 4 × 2.2k** (stock; the 620/680R went to the strings): with
  the RP2040's ~50k pull-down the row reads 3.0 V or more.
* Cost to build: **the board only, about 46 € from JLCPCB** with shipping and duty (the
  user's quote, 2026-11-18), against 115–145 € for the WinCtrl MCDU-32.
* Board rerouted (469 connections, all routed; DRC clean, nothing unconnected, parity
  clean after `min_width.py` widened four 0.125 mm router neck-downs to 0.15); the STEP in
  the model and the whole-unit check: no overlap.

## Main board — schematic 0.2 (2026-11-18): parts from the Glareshield stock

Changes from 0.1, to use the spares (table above) and save soldering:
* **No key diodes** (74 × 1N4148W gone). The user: on an MCDU two keys are never pressed
  together. Each column has a series resistor instead, R301–R306 680R and R307–R310 620R
  (stock), so two keys of one row pressed together cannot short two 74HC595 outputs
  (3.3 V / 1.3k = 2.5 mA). Three keys at the corners of a rectangle would show a ghost.
* **No SIP-9 (RN1):** the rows use the RP2040's internal pull-downs (about 50k; with
  680R in the column the row reads 3.26 V). The firmware must enable them.
* **R1 (TLC5927 R-EXT) 2.2k** instead of 2k: about 8.6 mA per indicator.
* **Reverse polarity: Q2 AO3401A** in the + line (drain to the fused input, source to
  +12V_BL), gate at half the input through R5 / R6 10k (Vgs −6 V at 12 V) instead of the
  SS34 (none in stock).
* **C3 10 µF and C8, C9 10 µF / 25 V 1206** instead of the 47 µF and 100 µF electrolytics.
* ERC clean (2026-11-18).

## Main board — schematic 0.1 (2026-11-17)

`Hardware/MCDU_Main/MCDU_Main.kicad_sch` (+ `keys.kicad_sch`, `backlight.kicad_sch`),
generated by `Hardware/tools/schgen/mcdu_circuit.py` with a copy of the Glareshield's
`schgen.py`. **Regenerating overwrites it.** ERC clean, 277 parts. One board for now
(display, Pico and keys); splitting it stays open.

```
python mcdu_circuit.py ../../MCDU_Main/MCDU_Main.kicad_sch ../../Libraries/MCDU.kicad_sym
```

| Block | Parts |
|---|---|
| MCU | U1 Raspberry Pi Pico, `Module:RaspberryPi_Pico_SMD_HandSolder` (castellated) |
| Display | J1 1×9 2.54 socket, pinout as the module; VCC = +5V_USB, BL = GP8 |
| Chain | U2, U3 74HC595 (SOIC-16, 3.3 V) → U4 TLC5927 (same footprint as the glareshield) |
| Matrix | 74 keys, 8 rows × 10 columns, 1N4148W (SOD-123) per key, RN1 10k SIP-9 row pull-downs |
| Indicators | D101–D107, one 1206 LED each, anode +5V_USB, sunk by U4; R-EXT 2k ≈ 9.5 mA |
| Key backlight | J2 PJ-102AH 12 V jack, F1 MF-RHT050, D90 SS34 series, C8 100 µF, Q1 AO3400A low side on GP21 |

### Pico pins (supersedes *Pico pins* above for GP9 onwards)

| GPIO | Net | Use |
|---|---|---|
| GP2, GP3, GP5–GP8 | TFT_* | display, as before |
| GP10 / GP11 / GP12 | SR_CLK / SR_DATA / SR_LATCH | chain U2 → U3 → U4 (SPI1 SCK / TX, latch on GPIO) |
| GP13–GP20 | ROW0–ROW7 | matrix rows, contiguous for one mask read |
| GP21 | PWM_KEYS | key backlight MOSFET |
| GP22 | IND_OE | TLC5927 /OE, PWM dimming of the indicators; 10k pull-up keeps them dark at boot |
| GP0, GP1, GP4, GP9, GP26–GP28 | — | free |

* **Matrix:** key n (manual number) on ROW (n−1)//10, COL (n−1)%10. The column is
  driven high by the 74HC595, through the switch and the diode to the row. Ten
  columns use U2 QA–QH and U3 QA–QB; U3 QC–QH are free.
* **Chain order:** the Pico shifts 32 bits per update; the last 8 land in U2. Bit
  layout to fix in the firmware.
* **AGND (Pico pin 33) left open:** no ADC is used, and the KiCad symbol makes AGND
  and GND two power outputs that ERC refuses to join.
* **Switches:** LSKs on APEM MJTP1243, keys 13–74 on APEM MJTP1230 6 × 6 (see *Keys
  built like the RMP V5 buttons*). Keys sheet on A1 since 2026-11-17.
* **Placeholders:** the indicator LED
  colours, and the backlight (25 strings of 3 warm white LEDs, one per key, as the
  glareshield) until the keys are designed.

## Open items

| Item | Who |
|---|---|
| ~~Header pin names, regulator marking~~ done 2026-11-17. BL current test (see *Supply*) | Stefano |
| First power-on: start-up page, MADCTL / inversion / colour order | Stefano, 2026-11-18 |
| Mounting hole centres, real outline of the display module, and where the active area sits on it (places the LSK column) | Stefano |
| GraphQL schema: key variable names, MCDU brightness variable | with the sim running |
| Bridge with the Pico (demo pages on the panel), then with the Fenix running | Stefano, 2026-11-18 |
| Keyboard: key count, matrix, board | together |
| Key backlight: LED type and colour, strings on 12 V, dimming source (`N_PED_LIGHTING_PEDESTAL`?) | together |
| Display brightness: the Fenix's MCDU1 BRT/DIM variable in the GraphQL schema | with the sim running |
| Aircraft power state for requirement 3: a GraphQL variable, or the blank-screen fallback | with the sim running |
| Set `BOOT_TEST_PAGE 0` once the bench test is done; pick the `--power-ref` name | after the bench test |
| One board (display + Pico + keys) or two (display/Pico board + key board)? | Stefano |
| Case and bezel: after the module is measured | together |

## Screws and inserts (2026-11-19, the user: no self-tapping screws, no M4)

Hole sizes are the ones already printed and fitted on the Glareshield
(`MF_A320_Glareshield_V2/docs/architecture.md`: *Bosses, inserts and hardware*, *Panel to
case*, *Hub features on the FCU case*). Printed small holes come out about 0.15 under.

| Screw | Where | Hole | Check (`mcdu_screws.py`) |
|---|---|---|---|
| 8 × M2.5 × 12 cylinder head | tray back → tube → board → panel boss | insert M2.5 Ø3.5 × 3 in a Ø3.35 × 5 hole at the boss end; head in a Ø5 × 1.8 counterbore in the back | 3 in the insert, tip 1.3 short of the hole's bottom |
| 4 × M2.5 × 8 cylinder head (**built with M2 × 5**, 2026-12-14: the Ø2.2 pilot printed about 1.8, too tight for an M2.5; an M2 × 5 gets 3.4 of thread) | board back → display spacer | Ø2.2 × 8, the screw cuts its thread (6.4 of it), as the Glareshield hub | tip 1.6 short of the pilot's end; head between board and tray, clear |
| 6 × M3 × 10 DIN 7991 | stand flange → tray back → mounting boss | insert M3 OD 4.6 × 5.7 in Ø4.2 × 5.7 from inside the tray | 3.7 in the insert, tip 2.0 under the boss top |

* The **counterbores** are new: the first screw check found the two cylinder heads at
  (8, 140) and (131, 140) inside the desk stand flanges (27 and 14 mm³). Flush now.
* The panel bosses (Ø6) had no insert hole drawn until now.
* Whole-unit check after the change: no overlap, closest pairs unchanged (header 0.31,
  spacers 0.49 from the glass, jack 0.75 from the tray, keys 0.80).

## Front panel in two printed parts (2026-11-19, the user)

The one-piece panel had no flat side: face up, the bosses (16 deep) needed support under
the whole plate; face down, the 2 mm island under the rectangular keys needed support under
the whole face, ruining it. Now:

* **`FrontPanel/PanelPlate`**: the flat plate with the bosses, the front screw columns, the
  bevel, the tick slots and the sensor rings. **Prints face down, no support**: checked
  on the solid, the only ceilings over air are the 0.8 ring grooves and the Ø2.35 pin
  holes, all short bridges (the tick slots are filled: TickWhite and TickClear print with
  the plate).
* **`FrontPanel/PanelIsland`**: the L-shaped island, 2 thick, with the 20 rectangular key
  holes. **Prints face down** too (same finish as the plate) and is **glued** on the
  plate's face (CA or a PLA glue, thin, away from the hole edges).
* **Locating pins:** Ø2 × 1.2 on the island's underside into Ø2.35 × 1.5 blind holes in
  the plate's face, hidden under the island. The webs between the keys are 1.5 (largest
  free circle radius 1.3), so pins fit only at the BRT / DIM end, above and below the
  two keys: (115.5, 112.3) and (115.5, 131.9), free radius 1.9. They fix that end; the
  rest is aligned by the keys: glue with a few rectangular keys dry in their holes at the
  far end (DIR, SLEW_DOWN).
* The keys sit 0.30 from the plate's hole walls (`hole_clr`) and 0.40 from the island's (`isl_clr`), 2026-11-19, the user: holes print about 0.15 small (Glareshield), the keys about 0.05 big, so about 0.1 per side is left in the plate; the island's extra 0.1 takes the gluing offset (pins Ø2 in Ø2.35). Webs: 1.3 between function rows in the plate, 1.1 in the island; 1.2 and 1.0 between the arrows.
* Print coupons (`export_print.py`, `export_3mf.py`): plate and island pieces, both face down.

## Round keys: anti-rotation tab and glued frame (2026-12-14)

The printed round number keys turned in their holes: nothing kept the legend upright. The
flange is only 0.2 wider than the panel hole, too little for a notch, so (the user chose
a glued part over reprinting the panel):

* **Tab** on the number key master (casing lip and clear flange, 1.0 thick): `tab_w` 2.0,
  `tab_l` 1.5 beyond the flange, `tab_ang` 225 (down-left in the front view, where the
  gap between keys is 8.7 against 3.1 along the rows). 1.5, not 2: the FM light tube
  is close to the frame's left edge.
* **NumFrame** (body in FrontPanel, `make_num_frame`): `nf_t` 2.5 under the panel back,
  holes round the flanges (`nf_clr` 0.3 + `nf_hole_add` 0.45 for the printed shrink),
  slots `nf_slot_clr` 0.2 each side and `nf_slot_end` 0.3 past the tip. Left edge
  `nf_gap` 0.3 off the FM tube; the bottom-right corner cut `nf_boss_gap` 0.6 off the
  board boss at (55.5, 222.5). Exported by `export_panel.py` as `MCDU_NumFrame.stl`.

## Firmware 0.2: keys, indicators, key backlight, update mode (2026-12-21)

`Software/firmware/src/keys.cpp`, pins in `config.h`, protocol in `protocol.h`.

* **Chain:** 32 bits per update on SPI1 (GP10 SCK, GP11 TX, 4 MHz, MSB first), latch
  pulse on GP12. Bits 0–7 U2 QA–QH = columns 0–7, bits 8–15 U3 (columns 8, 9 on QA, QB),
  bits 16–31 U4 OUT0–OUT15 = indicators FM1, IND, RDY, FM2, FAIL, FM, MENU on OUT0–OUT6.
* **Scan:** one column high at a time, 30 µs settle, rows read at once on GP13–GP20
  (internal pull-downs), whole matrix every 2 ms, a change counts after 3 equal scans.
  Pico → PC: `KEY <name> DOWN|UP r<row> c<col> n<manual number>`; the bench test page
  shows the last key.
* **PWM** 20 kHz for the display backlight, the key backlight (GP21) and the indicator
  dimming (TLC5927 /OE on GP22, inverted). Indicators and key backlight off at boot.
* **New frames:** `I` indicator mask, `D` indicator brightness, `K` key backlight.
  **Text commands** for the bench (any terminal): `HELP`, `KEYS`, `IND <name|ALL> <0|1>`,
  `INDLVL`, `KBL`, `COL <n|OFF>` (one column held high for the meter), `BOOT`.
* **Update without opening the unit** (the user, 2026-12-21: the back cover has many
  screws): `pio run -t upload` reboots the running firmware into the USB boot loader by
  the 1200 baud touch; as a fallback, CLR held while the USB goes in (checked first in
  `setup()`, before the display) shows UPDATE MODE and reboots into the RPI-RP2 drive.
  Only a firmware that hangs before that check would need the BOOTSEL button.


## GraphQL key test (2026-12-22)

`tools/fenix_key_test.py`, run by the user with the Fenix powered:

* **The write that works:** `mutation ($n: String!, $v: Int!) { dataRef { writeInt(name: $n,
  value: $v) } }` over HTTP POST to `http://127.0.0.1:8083/graphql`, answered
  `{"data": {"dataRef": {"writeInt": true}}}`. The first candidate tried; no SimConnect
  fallback needed.
* **MENU pressed (1, 150 ms, 0): the page went from INIT to MCDU MENU in 0.4 s.** The
  subscription never showed `S_CDU1_KEY_MENU` change: the switch value is not echoed, the
  page is the proof.
* **Release:** 1 written alone stays; the Fenix does not put it back to 0. The bridge must
  always write the 0.
* **BRT / DIM:** `S_CDU1_BRIGHTNESS_DOWN` × 3 then `UP` × 3 dimmed the sim's MCDU and brought
  it back (seen by the user), but **no brightness name moved**: `A_CDU1_BRIGHTNESS` stayed
  255, the other guesses do not exist. The panel cannot follow the Fenix's level.
* The screen, power-off, USB and F/O checks of the same session (`docs/fenix_test.html`) were
  ticked by the user; the detailed answers were not sent.

## Firmware 0.3 and bridge keys (2026-12-22)

**Display brightness is local** (the user chose it over a further search for the Fenix
value, which may get a dedicated test later):

* The unit's **BRT / DIM keys step the panel backlight in the Pico**: `BRT_LEVELS` in
  `config.h` (6, 10, 16, 24, 36, 52, 74, 104, 146, 200, 255), one step per press, held one
  more step every 150 ms after 400 ms. DIM stops at 6: the panel never goes off from it.
  The start level is `BACKLIGHT_DEFAULT` 200; a bridge `L` frame (`--backlight`) overrides.
  Each change prints `BRT <level>`.
* The same keys also go to the Fenix as `S_CDUn_BRIGHTNESS_UP` / `DOWN`, so the sim's MCDU
  dims with the unit. The two can drift apart if the brightness is changed in the sim
  itself; the unit's own panel is what counts.
* The level is not saved: every power-up starts at 200.

**Keys to the Fenix (bridge):**

* The bridge reads the Pico's `KEY <name> DOWN|UP` lines and writes 1 / 0 to the switch named
  in *Complete variable list* (`fenix_key()`, `FENIX_KEY_RENAME` in `mcdu_bridge.py`;
  `BLANK1` / `BLANK2` send nothing). One writer thread keeps the order. A refused write is
  logged as `key … refused by the Fenix` with the answer.
* Every key still down is released (0) when the Pico is lost or the bridge stops (Ctrl+C),
  since the Fenix keeps a 1.
* `--no-keys`: screen and lights only. `--side 2` sends to `S_CDU2_…`.
* Only `MENU` is proven on the Fenix; the other 71 names come from HubHop and the
  2026-11-18 reads, to check key by key in the sim.

**Lights:** the bridge adds `system.indicators.I_CDUn_FM1`, `IND`, `RDY`, `FM2`, `FAIL`, `FM`,
`MCDU_MENU` to the screen subscription and sends the `I` mask (any non-zero = lit); all off
when the Fenix is not reachable. Indicator brightness (`D`) and the key backlight (`K`) are
not driven yet: the pedestal lighting range is still to measure.

Built 2026-12-22 (RAM 5.6 %, flash 4.4 %); the bridge tested on the PC against a fake GraphQL
server (all 74 names, order, release on stop, refused writes logged).

**In the sim, 2026-12-22 (the user, `docs/fenix_keys_test.html`): every key works**, all 72
names accepted, no key left pressed after Ctrl+C, the lights follow the Fenix (off cold and
dark, FAIL then FM at power-up). **One gap: a held BRT / DIM steps the unit several times
but the Fenix only once**, since the Fenix steps per press.

**Fix (2026-12-22, bridge only, the user's go):** BRT / DIM go to the Fenix as presses
(1, `PULSE_S` 80 ms, 0), not as held switches: one when the key goes down, then one for each
further `BRT <level>` line the Pico prints while the key is held. Both take the same number
of steps; at the Pico's top or bottom step the press still goes out (no `BRT` line follows),
so pressing again at the end also brings the sim to its end. Checked on the PC against the
fake server (DIM held 4 steps = 4 presses, BRT at the top = 1 press).
**In the sim (the user, 2026-12-22, `docs/brt_hold_test.html`): works.** DIM held now steps
the sim several times; BRT held brings both back up. Left: at the unit's lowest step the sim
is darker than the unit, so the Fenix's scale is not the unit's (darker floor or bigger
steps); not readable from the Fenix, so it stays as it is unless the step count is matched.

## Key backlight in the bridge (2026-12-23)

The user, flying: the key backlight stayed off, though it had worked at the bench. It had only
ever been lit by the `KBL` test command: the firmware starts it at 0 and the bridge never sent a
`K` frame. Bridge only, the firmware stays 0.3:

* Source: `system.analog.A_PED_LIGHTING_PEDESTAL`, read live at 922 with the aircraft powered. Range 0..1023 (HubHop's presets scale the LVar by 1023), mapped
  straight to 0..255. The `N_` lamp level did not answer in any GraphQL namespace tried.
* It is the knob's position and does not say whether the lamps have power, so the bridge sends
  0 while the aircraft is unpowered (same rule as the screen), when the Fenix is not reachable
  and on Ctrl+C. The level is resent after a USB reconnect. A bridge killed without Ctrl+C
  leaves the keys lit: the firmware's 15 s timeout darkens only the panel.
* Checked on the PC with a fake subscription (knob, power off and on, link lost) and read-only
  against the running sim (922 -> 230). **On the unit (the user, 2026-12-23): the keys light and
  follow the knob.** Dark when unpowered and on Ctrl+C: confirmed
  the same day.
* **The knob is polled, every 0.5 s (`PEDESTAL_POLL_S`).** First version on the screen's
  subscription: the keys lit but did not follow the knob (the user). Recorded while the user
  turned it 1023 -> 0 -> 1023: the Fenix pushes nothing for this name, and gives the current
  value only on subscribe. So a short subscription of its own, on the same WebSocket, reads it
  again. Cost measured with the sim running: 7 ms round trip, 1 ms of CPU per read.
* The read's time limit uses `asyncio.timeout`, not `asyncio.wait_for`: on Python 3.11
  `wait_for` swallowed the task's cancel, and the poll outlived a lost link.
* **Started with the sim:** `Software/bridge/start_bridge.bat`, an entry of MSFS Addon Linker's
  program list (it takes one .exe or .bat; `python.exe script.py` in the program field does not
  start). It opens the bridge minimised and does nothing if one is already running. The
  bridge waits for the Fenix by itself, so the start order does not matter.

## Printed parts, second version (2026-12-23, the user)

After the first unit worked: three changes to the printed parts. **The board does not change,
neither outline nor holes, for any reason.** Overrides *Screws and inserts*, *Front panel in two
printed parts* and *Round keys: anti-rotation tab and glued frame* where they differ. Variants
drawn in `docs/print_improvements.html` (local).

* **Board screwed to the panel only.** The same eight M2.5 x 12 go in from the board's back into
  the panel bosses (insert holes now 11.2 deep), heads between board and tray. The tray's eight
  tubes, their holes and counterbores are gone.
* **Tray screwed from the face**, with the six front screws, M3 countersunk (DIN 7991) flush in
  45 degree countersinks (no support face down), into blind M3 inserts (OD 4.6 x 5.7) in the
  tray: four M3 x 25 low, through the board's holes, in 8.5 columns 0.3 under the board; two
  M3 x 10 at the top, in the corner columns. The back shows only the stand's six holes,
  unchanged.
* **Top two screws moved from (5.4, 3.6) to (6.0, 6.0)** and mirrored: at the old place the
  countersink left 0.35 to the top edge, now 2.75. Still in the board's corner notches. They no
  longer match the WinCtrl's front pattern; the user does not care.
* **Plate 3.5 thick** (`pan_t` 2.0 + `pan_back` 1.5, added behind) against backlight bleeding,
  printed with the bottom 2 mm at 100 % infill. **Printed by the user, 2026-12-24: no more
  bleeding.** The user's reference: the Glareshield's face, 2 mm solid, does not
  bleed. 4.5 was proposed and refused as far too much; a thin black layer inside too: he
  knows from his prints that it does not stop the light.
* **Keys, glass and board stay where they were**: pockets up to `pan_t` behind every key flange,
  the glass and the module header, so the printed keys are reused. One trench for the rectangular
  keys (covered by the glued island) and one per LSK column, where no printable wall fits. Open
  channels behind the LSK ticks and inside the light tubes: their clear stays 2 mm.
* The added thickness sits 0.3 inside the tray walls, so it also covers the joint.
* **Round key cage printed with the plate** (`NumCage`, still 2.5 below `pan_t`, 1.0 proud of the
  back). `NumFrame` and its STL are gone. The rectangular keys' island stays a glued part.
* **Fuse F1** stands to Z -4.40 in the board STEP, 0.9 under the plate's back; it can be bent.

## 0/1 power switch (2026-12-30, the user)

The unit had no switch: turning it off meant pulling the USB and the 12 V plugs. Designed for
whoever builds one from this repository; **the user's own unit stays without it, so this is
drawn and checked on the model but not built, and the wiring is not bench tested.** The board does not change.

* **Refused first:** the Glareshield's KCD1 rocker. It does not fit inside anywhere, and a box or
  a bump on the back is ugly and in the way of the stand (the user, who proposed an E-Switch
  toggle instead).
* **Part: E-Switch 100DP1T1B1M1QEH** (DigiKey EG2398-ND), DPDT ON-NONE-ON, bushing 1/4-40, solder
  lugs, silver contacts (5 A at 28 V DC; the gold ones are rated 0.4 VA only, too little for the
  12 V side). Body 12.7 x 11.43 x 8.89 plus 3.94 of lugs.
* **Place:** top wall, centre 20 from the left side (front view), midway between the panel's back
  and the board (Z -10.95). The lever moves along the wall; **I** towards the corner, **0**
  towards the USB, both cut in the wall.
* **Slot, not a hole.** The board stays on the panel and the tray comes on from behind, so a
  switch fixed in a closed hole would hit the board. The tray's wall has a slot 6.8 wide open
  towards the panel: it slides over the bushing, then the nut is tightened from outside. A **tongue
  on the panel** closes the slot (0.3 per side, 0.2 inside both faces of the wall, so the nut
  clamps the wall and not the tongue). The locking ring's tab goes in its own hole beside the slot.
* **What it switches, one pole each:**
  * Pico: in 0 it joins `3V3_EN` (pin 37) to GND (pin 38), which turns the Pico's 3.3 V regulator
    off, and with it the display backlight, the indicators and the USB link;
  * 12 V: in 0 it opens the line to fuse F1, so the key backlight has no supply.
  * **Not a total cut:** in 0 the USB's 5 V still reaches the Pico's input and the display module.
* `MCDU_POWER_SWITCH=0` makes `mcdu_model.py` draw the parts **without** the switch, as on the
  user's unit. Panel and tray go together: a panel with the tongue does not close on a tray
  without the slot.
* New check `mcdu_switch_check.py`: the four wires along their routes, and the tray sliding on
  with board, switch and wires in place.
* **Whole-unit check, 2026-12-30:** no overlap. Switch body to the panel tongue 0.20, to the panel's
  back 1.73, to the board 1.82; tray sliding on: 0.50 to the board, 0.99 and 0.19 to the two Pico
  wires. Everything else as before (closest: tray to light tubes 0.30, header to board part 0.31).
  Screws: no overlap. Lever tip 17.1 out of the wall.
* Print files: `MCDU_Panel.3mf` and `MCDU_Case.stl` now have the switch; the user's printed version is
  kept beside them as `MCDU_Panel-no-switch.3mf` and `MCDU_Case-no-switch.stl` (local, not in git).
