"""MCDU main board, schematic 0.2: Pico, display header, key matrix, indicators, key backlight.

0.2 (2026-11-18): parts from the Glareshield stock (docs/architecture.md, *Parts in stock*).
No key diodes (one key at a time on an MCDU: the user), a 620/680R in series with each
column instead; no SIP-9, the rows use the RP2040's own pull-downs; R-EXT 2.2k; reverse
polarity by an AO3401A instead of the SS34; 10 uF ceramics instead of the electrolytics.

python mcdu_circuit.py ../../MCDU_Main/MCDU_Main.kicad_sch ../../Libraries/MCDU.kicad_sym

Regenerating overwrites the schematic (see the Glareshield V2 tools/schgen/README.md,
whose schgen.py this copies). Design notes: docs/architecture.md.
"""
import sys
import schgen as g
from schgen import place, text, R, C, CP, flag, LED1206

OUT, LIB = sys.argv[1], sys.argv[2]
g.PROJ = "MCDU_Main"
g.LOCAL_LIBS["MCDU"] = LIB

PICO = "Module:RaspberryPi_Pico_SMD_HandSolder"
SOIC16 = "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm"
SOT23 = "Package_TO_SOT_SMD:SOT-23"
SIP9 = "Resistor_THT:R_Array_SIP9"
SOCKET9 = "Connector_PinSocket_2.54mm:PinSocket_1x09_P2.54mm_Vertical"
JACK = "MCDU:Barrel_Jack_5.5mmODx2.1mmID_PJ-102A"   # the PJ-102A in hand: Glareshield GSV2 footprint and 3D model
SOD123 = "Diode_SMD:D_SOD-123"
SMA = "Diode_SMD:D_SMA_Handsoldering"
# Keys 13-74: the RMP V5's 6 x 6 tactile (APEM MJTP1230, footprint copied from RMP V5
# Libraries), under keys built like the RMP buttons (clear stem to the switch). Pads 1-2
# are one side, 3-4 the other (on the RMP: signal on 1, GND on 3 and 4, 2 left open),
# so the symbol is the 4-pin SW_MEC_5G (1, 2 = A; 3, 4 = B).
KEYSW = "MCDU:Switch_Tactile_THT_6x6mm_MJTP1230"
# LSKs: the glareshield's small-Korry tactile, 6 x 3.5 mm body, pads 6.5 mm apart along
# the key's width: 3.5 mm of a 7.04 mm LSK pitch, easy to hand solder (the user, 2026-11-17).
LSKSW = "Button_Switch_THT:SW_PUSH_1P1T_6x3.5mm_H4.3_APEM_MJTP1243"

from mcdu_keys import KEYS, INDICATORS   # WinCtrl manual numbering, Fenix-style names

NCOL, NROW = 10, 8

# ---- 1. MCU -----------------------------------------------------------
text("1 · RASPBERRY PI PICO (RP2040), castellated", 15, 18)
text("Flat on the board, behind the display. Own micro-USB to the PC;", 15, 23, 1.5)
text("VBUS (pin 40) feeds the display and the indicators.", 15, 27, 1.5)
place("MCU_Module:RaspberryPi_Pico", "U1", "Raspberry Pi Pico", PICO, 75, 95, {
    "1": "NC", "2": "NC", "3": "GND", "4": "TFT_SCK", "5": "TFT_MOSI", "6": "NC", "7": "TFT_CS",
    "8": "GND", "9": "TFT_DC", "10": "TFT_RST", "11": "TFT_BL", "12": "NC", "13": "GND",
    "14": "SR_CLK", "15": "SR_DATA", "16": "SR_LATCH", "17": "ROW0", "18": "GND",
    "19": "ROW1", "20": "ROW2", "21": "ROW3", "22": "ROW4", "23": "GND", "24": "ROW5",
    "25": "ROW6", "26": "ROW7", "27": "PWM_KEYS", "28": "GND", "29": "IND_OE", "30": "NC",
    # AGND: the Pico's separate analog ground under GP26-29; no ADC here, so left open
    # (the symbol makes AGND and GND two power outputs, which ERC refuses to join).
    "31": "NC", "32": "NC", "33": "NC", "34": "NC", "35": "NC", "36": "+3V3", "37": "NC",
    "38": "GND", "39": "NC", "40": "+5V_USB"})
C("C1", "10uF", 20, 150, "+3V3")
C("C2", "100nF", 37, 150, "+3V3")
for i, s in enumerate(["GP2/GP3 SPI0 SCK/TX, GP5 CS, GP6 DC, GP7 RST, GP8 BL (PWM) — display",
                       "GP10/11/12 SR_CLK / SR_DATA / SR_LATCH — 2 x 74HC595 + TLC5927 chain",
                       "GP13-GP20 ROW0-ROW7 — key matrix rows, inputs, the RP2040's internal pull-downs",
                       "GP21 PWM key backlight · GP22 TLC5927 /OE (PWM, indicator dimming)",
                       "Free: GP0, GP1, GP4, GP9, GP26-GP28"]):
    text(s, 15, 175 + i * 4, 1.5)

# ---- 2. display -------------------------------------------------------
text("2 · DISPLAY — Tenstar 3.5\" ST7796S SPI module, 9-pin header, on a 1x9 socket", 150, 18)
text("VCC 5 V: the module has its own 6206 3.3 V LDO. BL drives the module's Y1 (SS8050) transistor.", 150, 23, 1.5)
place("Connector_Generic:Conn_01x09", "J1", "TFT 3.5in ST7796S", SOCKET9, 165, 70,
      {"1": "GND", "2": "+5V_USB", "3": "TFT_SCK", "4": "TFT_MOSI", "5": "TFT_RST",
       "6": "TFT_DC", "7": "TFT_CS", "8": "TFT_BL", "9": "NC"},
      desc="Display pins: 1 GND, 2 VCC, 3 SCL, 4 SDA, 5 RST, 6 DC, 7 CS, 8 BL, 9 SDA-O (unused)")
C("C3", "10uF", 200, 70, "+5V_USB")
C("C4", "10uF", 217, 70, "+5V_USB")

# ---- 3. shift-register chain ------------------------------------------
text("3 · CHAIN — Pico → U2 → U3 (matrix columns) → U4 TLC5927 (indicators), shared clock and latch", 150, 110)
text("74HC595 at 3.3 V, /OE low, /SRCLR high. One column high at a time; rows read on GP13-GP20.", 150, 115, 1.5)
text("No key diodes: a 4.7k / 2.2k in each column limits the current if two keys of one row are pressed.", 150, 119, 1.5)
for i, ref in enumerate(["U2", "U3"]):
    x = 170 + i * 75
    q = ["15", "1", "2", "3", "4", "5", "6", "7"]   # QA..QH
    nets = {"8": "GND", "16": "+3V3", "10": "+3V3", "13": "GND", "11": "SR_CLK", "12": "SR_LATCH",
            "14": "SR_DATA" if i == 0 else "SR_CH1", "9": f"SR_CH{i + 1}"}
    for k, pin in enumerate(q):
        col = i * 8 + k
        nets[pin] = f"COLD{col}" if col < NCOL else "NC"
    place("74xx:74HC595", ref, "74HC595", SOIC16, x, 150, nets)
    C(f"C{5 + i}", "100nF", x + 25, 140, "+3V3")
# column resistors, from the stock: six 4.7k and four 2.2k (with the RP2040's ~50k
# pull-down the row reads 3.0 V or more; two outputs shorted through two keys: <= 1.5 mA)
for col in range(NCOL):
    R(f"R{301 + col}", "4.7k" if col < 6 else "2.2k", 170 + (col % 5) * 17, 185 + (col // 5) * 20,
      f"COLD{col}", f"COL{col}")
outs = {str(5 + i): (f"IND_{INDICATORS[i]}" if i < len(INDICATORS) else "NC") for i in range(16)}
place("MCDU:TLC5927IDWR", "U4", "TLC5927", "MCDU:TLC5927_DW24-M", 330, 150, {
    "1": "GND", "2": "SR_CH2", "3": "SR_CLK", "4": "SR_LATCH", "21": "IND_OE", "22": "NC",
    "23": "R_EXT", "24": "+3V3", **outs})
R("R1", "2.2k", 320, 200, "R_EXT", "GND")
C("C7", "100nF", 337, 200, "+3V3")
R("R2", "10k", 354, 200, "+3V3", "IND_OE")
text("TLC5927 at 3.3 V, NO capacitor on R-EXT (OVHD v1 fault). R-EXT 2.2k: about 8.6 mA per LED.", 290, 215, 1.5)
text("/OE pulled up: indicators dark until the firmware drives GP22.", 290, 219, 1.5)

# ---- 4. indicators ----------------------------------------------------
text("4 · INDICATOR LIGHTS — one LED each, anode on +5V_USB, sunk by U4. Colours as the Fenix MCDU.", 400, 18)
# colours read on the Fenix MCDU with the annunciator test (the user, 2026-11-18)
IND_COLOUR = {"FM1": "amber", "IND": "amber", "RDY": "green", "FM2": "amber", "FAIL": "amber",
              "FM": "white", "MENU": "white"}
for i, n in enumerate(INDICATORS):
    place("Device:LED", f"D{101 + i}", f"{n} {IND_COLOUR[n]}", LED1206, 410 + (i % 4) * 38, 45 + (i // 4) * 24,
          {"2": "+5V_USB", "1": f"IND_{n}"})

# ---- 5. key backlight power ------------------------------------------
text("5 · KEY BACKLIGHT — 12 V barrel jack, polyfuse, reverse-polarity P-MOSFET, one low-side MOSFET", 400, 110)
text("12 V feeds only the LED strings; it shares GND with USB and never touches +5V_USB.", 400, 115, 1.5)
place("Connector:Barrel_Jack_Switch", "J2", "12V IN", JACK, 410, 145, {"1": "+12V_IN", "2": "GND", "3": "NC"},
      desc="5.5 x 2.1 mm, centre positive")
place("Device:Polyfuse", "F1", "MF-RHT050", "MCDU:Fuse_Bourns_MF-RHT050", 445, 140, {"1": "+12V_IN", "2": "+12V_F"})
# References: D101-D107 indicators, D201+ backlight (no key diodes since 0.2).
# Reverse polarity: P-MOSFET in the + line, drain to the input, source to the load; its body
# diode conducts first, then the gate at half the input (10k / 10k) turns it fully on.
# Vgs = -6 V at 12 V, inside the AO3401A's +-12 V.
place("Transistor_FET:AO3401A", "Q2", "AO3401A", SOT23, 475, 140, {"1": "RP_G", "2": "+12V_BL", "3": "+12V_F"})
R("R5", "10k", 470, 165, "+12V_BL", "RP_G")
R("R6", "10k", 487, 165, "RP_G", "GND")
C("C8", "10uF/25V", 505, 145, "+12V_BL")
C("C9", "10uF/25V", 522, 145, "+12V_BL")
place("Transistor_FET:AO3400A", "Q1", "AO3400A", SOT23, 540, 175, {"1": "BL_G", "2": "GND", "3": "BL_RET"})
R("R3", "100", 515, 170, "PWM_KEYS", "BL_G")
R("R4", "100k", 560, 185, "BL_G", "GND")
# +5V_USB, +3V3 and GND are driven by the Pico symbol's power outputs: no flags there.
flag("+12V_IN", 560, 140)
flag("+12V_BL", 575, 140)

TITLE = "MF A320 MCDU — main board"

# ---- sub-sheets ------------------------------------------------------
pins_keys = [f"COL{c}" for c in range(NCOL)] + [f"ROW{r}" for r in range(NROW)]
su_keys = g.sheet("Keys", "keys.kicad_sch", 160, 240, 40, 5.08 * (len(pins_keys) + 1), pins_keys, page=2)
su_bl = g.sheet("Backlight", "backlight.kicad_sch", 260, 240, 40, 20, ["+12V_BL", "BL_RET"], page=3)
g.write(OUT, TITLE, paper="A2")

# Keys: key n (manual number 1..74) at row (n-1)//10, column (n-1)%10.
g.start_sub(su_keys, set(pins_keys))
text("KEY MATRIX — 74 keys, 8 rows x 10 columns, key n (WinCtrl manual number) at ROW (n-1)//10, COL (n-1)%10", 15, 18)
text("Column (74HC595, active high, 620/680R) → switch → row (RP2040 pull-down). No diodes: one key at a time. LSKs (SW1-SW12): APEM MJTP1243; SW13-SW74: 6 x 6 MJTP1230 as the RMP V5.", 15, 23, 1.5)
for n, name in enumerate(KEYS, start=1):
    r, c = divmod(n - 1, NCOL)
    x, y = 25 + c * 75, 45 + r * 45
    if name.startswith("LSK"):
        place("Switch:SW_Push", f"SW{n}", name, LSKSW, x, y, {"1": f"COL{c}", "2": f"ROW{r}"},
              desc=f"MCDU key {n}: {name} (APEM MJTP1243, as the small Korry)")
    else:
        place("Switch:SW_MEC_5G", f"SW{n}", name, KEYSW, x, y,
              {"1": f"COL{c}", "2": f"COL{c}", "3": f"ROW{r}", "4": f"ROW{r}"},
              desc=f"MCDU key {n}: {name} (6 x 6 APEM MJTP1230, as the RMP V5 buttons)")
g.write(OUT.replace(OUT.split("/")[-1], "keys.kicad_sch"), TITLE + " — keys", paper="A1", sub=True)

# Backlight: one warm white LED under every key with a legend (not the two blank keys),
# strings of 3; the string resistors from the Glareshield stock (2026-11-18).
g.start_sub(su_bl, {"+12V_BL", "BL_RET"})
NSTR = 24
RSTR = ["620"] * 9 + ["649"] * 9 + ["680"] * 6     # 5.3 / 5.1 / 4.9 mA at 12 V, +-4 %
text("KEY BACKLIGHT: warm white 1206 LEDs, strings of 3 on +12V_BL, 620/649/680R from stock (about 5 mA)", 15, 18)
text("%d strings = %d LEDs: one per key with a legend (the two blank keys have none)." % (NSTR, NSTR * 3), 15, 23, 1.5)
d, r = 201, 201
for s in range(NSTR):
    g.led_string(s + 1, 45 + (s // 9) * 130, 45 + (s % 9) * 22, 3, d, f"R{r}", RSTR[s], top="+12V_BL", tag=f"B{s + 1}")
    d += 3
    r += 1
g.write(OUT.replace(OUT.split("/")[-1], "backlight.kicad_sch"), TITLE + " — key backlight", paper="A3", sub=True)
